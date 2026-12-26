# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
# cspell:ignore markexpr
"""Unit coverage for the rule that a test run only creates live Azure resources when it
is actually going to use them.

Before any test runs, the shared setup can create a database and several containers in a
real Cosmos account. That is needed for the tests that talk to a service, and pure waste
for the ones that do not: it costs money, it needs credentials, and it means a developer
with no account cannot run the offline tests at all.

The rule is that setup is skipped when the run is only listing tests, when it has already
given up, when it collected nothing, or when everything collected is an offline unit or customer-wheel test.
This file checks each of those, and checks that a run which does need resources still
gets them, in the right order.
"""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


@pytest.fixture
def setup_module_under_test():
    """Load the shared setup file as a module so its hook can be called directly.

    It is loaded from its path rather than imported by name because pytest has already
    loaded it as the run's own configuration. Loading a fresh copy means this test can
    replace pieces of it and read its state without disturbing the run in progress.
    """
    path = Path(__file__).resolve().parents[1] / "conftest.py"
    spec = importlib.util.spec_from_file_location("_cosmos_setup_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _session(
    collect_only=False, failures=0, names=("test_crud.py",), continue_on_errors=False, customer_wheel_names=(),
):
    """Build a stand-in for a pytest run, holding only the four things the hook reads.

    The default is a run that does need resources: nothing has failed, it is not just
    listing, and the one file collected is not an offline unit test. Each test varies one
    thing from there.
    """
    return SimpleNamespace(
        config=SimpleNamespace(option=SimpleNamespace(
            collectonly=collect_only, continue_on_collection_errors=continue_on_errors,
        )),
        testsfailed=failures,
        items=[
            SimpleNamespace(
                path=Path(name),
                get_closest_marker=Mock(
                    return_value=pytest.mark.cosmosCustomerWheel.mark if name in customer_wheel_names else None
                ),
            )
            for name in names
        ],
    )


def _stub_live_setup(setup, monkeypatch, client):
    """Replace the client, test configuration and shared resources used by the setup hook.

    Returns one mock that records the configuration calls as ``config.*`` and the
    shared resource calls as ``resources.*``, in the order they were made.
    """
    calls = Mock()
    calls.config.data_auth_mode = "key"
    calls.config.is_emulator = True
    monkeypatch.setattr(setup, "CosmosSyncClient", Mock(return_value=client))
    monkeypatch.setattr(setup, "test_config", SimpleNamespace(TestConfig=calls.config))
    monkeypatch.setattr(setup, "resources", calls.resources)
    return calls


@pytest.mark.parametrize("writes,reads,expected", [
    (["Central US", "East US 2"], ["East US 2", "Central US"], "East US 2"),
    (["Central US"], ["West US 3", "centralus"], "West US 3"),
])
def test_routing_regions_are_ready_before_import(setup_module_under_test, monkeypatch, writes, reads, expected):
    setup = setup_module_under_test
    session = _session()
    session.config.option.markexpr = "cosmosCircuitBreaker"
    monkeypatch.setattr(setup, "TestSettings", SimpleNamespace())
    monkeypatch.setattr(setup.resources, "account_regions", lambda: (writes, reads))
    setup.pytest_collection(session)
    assert (setup.TestSettings.WRITE_LOCATION, setup.TestSettings.READ_LOCATION) == ("Central US", expected)


@pytest.mark.parametrize("marker,collect_only", [("cosmosMultiRegion", True), ("", False), ("cosmosQuery", False)])
def test_collection_skips_unneeded_region_discovery(setup_module_under_test, monkeypatch, marker, collect_only):
    session = _session(collect_only=collect_only)
    session.config.option.markexpr = marker
    discovery = Mock(side_effect=AssertionError("unexpected account request"))
    monkeypatch.setattr(setup_module_under_test.resources, "account_regions", discovery)
    setup_module_under_test.pytest_collection(session)
    discovery.assert_not_called()


@pytest.mark.parametrize(
    "session",
    [
        _session(collect_only=True),
        _session(failures=1),
        _session(names=()),
        _session(names=("test_fault_rules_unit.py", "test_test_configuration_unit.py")),
        _session(names=("test_customer_wheel.py",), customer_wheel_names=("test_customer_wheel.py",)),
        _session(
            names=("test_fault_rules_unit.py", "test_customer_wheel.py"),
            customer_wheel_names=("test_customer_wheel.py",),
        ),
    ],
)
def test_nonexecuting_runs_do_not_create_live_resources(setup_module_under_test, monkeypatch, session):
    """Runs that do not run tests, or run only offline tests, must not touch an account.

    Listing tests without running them, a run that has already given up, a run that
    collected nothing, and a run containing only unit or customer-wheel tests. The
    last is the one developers feel every day -- it is what lets the whole offline suite
    run with no account and no emulator.

    The client class is replaced with one that fails the test if it is created at all,
    so this proves nothing was attempted rather than that nothing succeeded. No client
    must be kept either, so the cleanup at the end of the run does not try to delete a
    database that was never created.
    """
    setup = Mock(side_effect=AssertionError("must not contact a Cosmos account"))
    monkeypatch.setattr(setup_module_under_test, "CosmosSyncClient", setup)
    setup_module_under_test.pytest_collection_finish(session)
    setup.assert_not_called()
    assert setup_module_under_test.cosmos_sync_client is None


@pytest.mark.parametrize("session", [
    _session(),
    _session(failures=1, continue_on_errors=True),
    _session(names=("test_customer_wheel.py",)),
    _session(
        names=("test_fault_rules_unit.py", "test_customer_wheel.py", "test_crud.py"),
        customer_wheel_names=("test_customer_wheel.py",),
    ),
])
def test_live_run_still_creates_shared_resources(setup_module_under_test, monkeypatch, session):
    """A run that needs resources creates them in order, using one client.

    The order matters: the database is made before its containers, and the
    wait for every region to serve the containers comes after them. Every call
    has to use the same client, since
    a second one would mean a second connection to the same account.

    The second case is the exception to the rule above. A run that hit collection errors
    normally stops, but if the developer explicitly asked to carry on, the tests that can
    still run need their resources.
    """
    client = object()
    calls = _stub_live_setup(setup_module_under_test, monkeypatch, client)
    setup_module_under_test.pytest_collection_finish(session)
    assert [call[0] for call in calls.method_calls] == [
        "config.get_account_info",
        "config.create_database_if_not_exist",
        "config.create_single_partition_container_if_not_exist",
        "config.create_multi_partition_container_if_not_exist",
        "config.create_single_partition_prefix_pk_container_if_not_exist",
        "config.create_multi_partition_prefix_pk_container_if_not_exist",
        "resources.wait_for_shared_containers_in_regions",
    ]
    assert calls.method_calls[0].args == ()
    assert calls.method_calls[1].args == (client,)
    database = calls.config.create_database_if_not_exist.return_value
    assert all(call.args == (database,) for call in calls.method_calls[2:-1])
    assert calls.method_calls[-1].args == ()
    assert setup_module_under_test.cosmos_sync_client is client


@pytest.mark.parametrize("marker,point_read_only", [
    ("cosmosAADCircuitBreakerMultiRegion", True), ("cosmosAADCircuitBreaker", False), ("cosmosAADQuery", None),
])
def test_aad_readiness_matches_selected_lane(setup_module_under_test, monkeypatch, marker, point_read_only):
    setup = setup_module_under_test
    calls = _stub_live_setup(setup, monkeypatch, object())
    calls.config.data_auth_mode = "aad"
    calls.config.is_emulator = False
    session = _session()
    session.config.option.markexpr = marker
    setup.pytest_collection_finish(session)
    if point_read_only is None:
        setup.resources.wait_for_aad_reads.assert_not_called()
    else:
        setup.resources.wait_for_aad_reads.assert_called_once_with(point_read_only=point_read_only)
