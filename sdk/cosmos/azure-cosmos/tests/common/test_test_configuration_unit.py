# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Checks for the shared test setup.

Covers how test clients are created, how the shared test databases and containers
are created and cleaned up, and which tests are collected by default.
"""

import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock, call

import pytest

from azure.cosmos import exceptions
from common._operation_checks import assert_gateway_v2_read
from common.sdk_subprocess import sdk_python_command
from config import clients, resources
from config.settings import TestSettings, check_gateway_v2_account


ROOT = Path(__file__).resolve().parents[2]


GATEWAY_V2_TARGET = "https://gateway-v2-account.documents.azure.com:443/"


@pytest.mark.parametrize("account_host, target, key", [
    (None, GATEWAY_V2_TARGET, "dummy"),
    (GATEWAY_V2_TARGET, "", "dummy"),
    (GATEWAY_V2_TARGET, GATEWAY_V2_TARGET, ""),
    ("https://other-account.documents.azure.com:443/", GATEWAY_V2_TARGET, "dummy"),
    ("https://gateway-v2-account.documents.azure.com.example.org/", GATEWAY_V2_TARGET, "dummy"),
    ("https://localhost:8081/", "https://localhost:8081/", "dummy"),
    ("https://127.0.0.2/", "https://127.0.0.2/", "dummy"),
    ("https://[::1]/", "https://[::1]/", "dummy"),
    ("https://gateway-v2-account.documents.azure.com:abc/", "https://gateway-v2-account.documents.azure.com:abc/", "dummy"),
    ("https://gateway-v2-account.documents.azure.com:8081/", "https://gateway-v2-account.documents.azure.com:8081/", "dummy"),
    ("http://gateway-v2-account.documents.azure.com/", "http://gateway-v2-account.documents.azure.com/", "dummy"),
    ("https://gateway-v2-account.documents.azure.com/dbs", "https://gateway-v2-account.documents.azure.com/dbs", "dummy"),
])
def test_gateway_v2_rejects_missing_or_wrong_target(monkeypatch, account_host, target, key):
    if account_host is None:
        monkeypatch.delenv("ACCOUNT_HOST", raising=False)
    else:
        monkeypatch.setenv("ACCOUNT_HOST", account_host)
    monkeypatch.setenv("COSMOS_GATEWAY_V2_ACCOUNT_HOST", target)
    monkeypatch.setenv("ACCOUNT_KEY", key)
    with pytest.raises(ValueError, match="Gateway V2 live tests require"):
        check_gateway_v2_account(account_host or "https://localhost:8081/")


def test_gateway_v2_accepts_the_named_target(monkeypatch):
    monkeypatch.setenv("ACCOUNT_HOST", GATEWAY_V2_TARGET)
    monkeypatch.setenv("COSMOS_GATEWAY_V2_ACCOUNT_HOST", GATEWAY_V2_TARGET)
    monkeypatch.setenv("ACCOUNT_KEY", "dummy")
    check_gateway_v2_account(GATEWAY_V2_TARGET)


def _requests(*routes):
    return [{"pipeline": pipeline, "transport": transport} for pipeline, transport in routes]


@pytest.mark.parametrize("routes", [
    [],
    [("metadata", "gateway")],
    [("data_plane", "gateway")],
    [("data_plane", "gateway_v2"), ("data_plane", "gateway")],
])
def test_gateway_v2_rejects_unproven_read(routes):
    with pytest.raises(AssertionError, match="data-plane|transports"):
        assert_gateway_v2_read(_requests(*routes))


def test_gateway_v2_allows_metadata_lookup_before_read():
    assert_gateway_v2_read(_requests(("metadata", "gateway"), ("data_plane", "gateway_v2")))


@pytest.mark.parametrize("async_mode", [False, True])
@pytest.mark.parametrize("auth", ["key", "aad"])
@pytest.mark.parametrize("endpoint", [None, "https://regional.example.invalid/"])
def test_client_factory_uses_current_path_and_chosen_auth(monkeypatch, async_mode, auth, endpoint):
    """The data client factories use the current request path and the chosen auth.

    Key auth passes the account key; AAD auth passes a credential. An explicit
    endpoint replaces the configured one. No database is created.
    """
    settings = SimpleNamespace(
        host="https://account.example.invalid/", masterKey="test-key", data_auth_mode=auth, is_emulator=False
    )
    credential = object()
    credential_factory = Mock(return_value=credential)
    monkeypatch.setattr(clients, "_aad_credential", credential_factory)
    constructor = Mock()
    monkeypatch.setattr(clients, "AsyncCosmosClient" if async_mode else "CosmosClient", constructor)
    factory = clients.create_data_client_async_for_endpoint if async_mode else clients.create_data_client_for_endpoint
    result = factory(endpoint, settings=settings, no_response_on_write=True)
    constructor.assert_called_once_with(
        endpoint or settings.host,
        credential if auth == "aad" else "test-key",
        no_response_on_write=True,
    )
    assert result is constructor.return_value
    result.create_database.assert_not_called()
    if auth == "aad":
        credential_factory.assert_called_once_with(async_mode)
    else:
        credential_factory.assert_not_called()


@pytest.mark.parametrize("async_mode", [False, True])
def test_emulator_uses_key_even_in_aad_mode(monkeypatch, async_mode):
    """Against the emulator, the data client uses the key even in AAD mode."""
    settings = SimpleNamespace(host="local", masterKey="test-key", data_auth_mode="aad", is_emulator=True)
    credentials = Mock(side_effect=AssertionError("must not acquire an AAD credential"))
    monkeypatch.setattr(clients, "_aad_credential", credentials)
    constructor = Mock()
    monkeypatch.setattr(clients, "AsyncCosmosClient" if async_mode else "CosmosClient", constructor)
    factory = clients.create_data_client_async if async_mode else clients.create_data_client
    factory(settings=settings)
    constructor.assert_called_once_with("local", "test-key")


def test_setup_uses_key_auth_and_never_falls_back(monkeypatch):
    """The setup client always uses the key and raises client creation errors as is."""
    constructor = Mock(side_effect=RuntimeError("client unavailable"))
    monkeypatch.setattr(clients, "CosmosClient", constructor)
    settings = SimpleNamespace(host="local", masterKey="test-key", data_auth_mode="aad")
    with pytest.raises(RuntimeError, match="client unavailable"):
        clients.create_setup_client(settings=settings)
    constructor.assert_called_once_with("local", "test-key")


def test_invalid_authentication_mode_is_not_silently_key_auth():
    """An unknown COSMOS_TEST_DATA_AUTH_MODE raises an error instead of using the key.
    """
    settings = SimpleNamespace(data_auth_mode="unknown")
    with pytest.raises(ValueError, match="Unknown COSMOS_TEST_DATA_AUTH_MODE"):
        clients.create_data_client_for_endpoint("local", settings=settings)


@pytest.mark.parametrize("helper,id_name,throughput_name,paths", [
    ("create_single_partition_container_if_not_exist", "TEST_SINGLE_PARTITION_CONTAINER_ID",
     "THROUGHPUT_FOR_1_PARTITION", ["/pk"]),
    ("create_multi_partition_container_if_not_exist", "TEST_MULTI_PARTITION_CONTAINER_ID",
     "THROUGHPUT_FOR_5_PARTITIONS", ["/pk"]),
    ("create_single_partition_prefix_pk_container_if_not_exist", "TEST_SINGLE_PARTITION_PREFIX_PK_CONTAINER_ID",
     "THROUGHPUT_FOR_1_PARTITION", ["/pk1", "/pk2"]),
    ("create_multi_partition_prefix_pk_container_if_not_exist", "TEST_MULTI_PARTITION_PREFIX_PK_CONTAINER_ID",
     "THROUGHPUT_FOR_5_PARTITIONS", ["/pk1", "/pk2"]),
])
def test_resource_helpers_use_supplied_client_and_shared_settings(helper, id_name, throughput_name, paths):
    """Each container helper uses the given client and the shared ids and throughput."""
    client = Mock()
    database = resources.create_database_if_not_exist(client)
    result = getattr(resources, helper)(database)
    client.create_database.assert_called_once_with(
        TestSettings.TEST_DATABASE_ID, offer_throughput=TestSettings.THROUGHPUT_FOR_1_PARTITION
    )
    create = database.create_container
    assert create.call_args.kwargs["id"] == getattr(TestSettings, id_name)
    assert create.call_args.kwargs["offer_throughput"] == getattr(TestSettings, throughput_name)
    assert create.call_args.kwargs["partition_key"]["paths"] == paths
    assert result is create.return_value


def test_shared_container_setup_checks_existing_partition_key():
    client = Mock()
    database = client.get_database_client.return_value
    container = database.get_container_client.return_value
    client.create_database.side_effect = exceptions.CosmosResourceExistsError(message="database exists")
    database.create_container.side_effect = exceptions.CosmosResourceExistsError(message="container exists")
    container.read.return_value = {"partitionKey": {"paths": ["/" + TestSettings.TEST_CONTAINER_PARTITION_KEY]}}
    assert resources.create_database_if_not_exist(client) is database
    assert resources.create_single_partition_container_if_not_exist(database) is container
    container.read.return_value = {"partitionKey": {"paths": ["/other"]}}
    with pytest.raises(ValueError, match="Unexpected partition key"):
        resources.create_single_partition_container_if_not_exist(database)


@pytest.mark.parametrize("sub_status,ready,reads", [(1013, True, 2), (1013, False, 10), (0, False, 1)])
def test_shared_container_conflict_retries_only_in_progress_reads(monkeypatch, sub_status, ready, reads):
    database = Mock()
    database.create_container.side_effect = exceptions.CosmosResourceExistsError(status_code=409, message="exists")
    container = database.get_container_client.return_value
    error = exceptions.CosmosResourceNotFoundError(status_code=404, sub_status=sub_status, message="not ready")
    container.read.side_effect = [error, {"partitionKey": {"paths": ["/pk"]}}] if ready else error
    sleep = Mock()
    monkeypatch.setattr(resources.time, "sleep", sleep)
    if ready:
        assert resources.create_single_partition_container_if_not_exist(database) is container
    else:
        with pytest.raises(exceptions.CosmosResourceNotFoundError) as caught:
            resources.create_single_partition_container_if_not_exist(database)
        assert caught.value is error
    database.create_container.assert_called_once()
    assert container.read.call_count == reads
    assert sleep.call_count == reads - 1


@pytest.mark.parametrize("status", [400, 401, 403, 404, 409])
def test_setup_retries_do_not_hide_permanent_errors(monkeypatch, status):
    """Setup calls do not retry errors that will not go away, such as 404 or 409."""
    error = exceptions.CosmosHttpResponseError(status_code=status, message="test")
    operation = Mock(side_effect=error)
    sleep = Mock()
    monkeypatch.setattr(resources.time, "sleep", sleep)
    with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
        resources.retry_control_plane(operation)
    assert caught.value is error
    operation.assert_called_once_with()
    sleep.assert_not_called()


def test_transient_setup_retry_is_bounded(monkeypatch):
    """Setup calls retry temporary errors such as 429 only up to the attempt limit."""
    error = exceptions.CosmosHttpResponseError(status_code=429, message="test")
    monkeypatch.setattr(resources, "CONTROL_PLANE_MAX_ATTEMPTS", 3)
    sleep = Mock()
    monkeypatch.setattr(resources.time, "sleep", sleep)
    operation = Mock(side_effect=error)
    with pytest.raises(exceptions.CosmosHttpResponseError):
        resources.retry_control_plane(operation)
    assert operation.call_count == 3
    assert sleep.call_count == 2


@pytest.mark.parametrize("status,sub_status,failures,expected_attempts", [
    (403, 5302, 1, 3), (403, 5302, 16, 16), (401, 0, 1, 1), (403, 5300, 1, 1),
    (404, 1013, 1, 3), (404, 1002, 1, 1),
])
def test_aad_readiness_checks_both_regions_and_only_retries_setup_transients(
    monkeypatch, status, sub_status, failures, expected_attempts
):
    monkeypatch.setattr(resources, "account_regions", lambda: (["a", "b"], ["a", "b"]))
    factory = Mock(return_value=MagicMock())
    monkeypatch.setattr(clients, "create_data_client", factory)
    monkeypatch.setattr(resources.CosmosRuntime, "create", Mock())
    error = exceptions.CosmosHttpResponseError(status_code=status, sub_status=sub_status, message="test")
    probe = Mock(side_effect=[error] * failures + [None, None])
    monkeypatch.setattr(resources, "check_aad_reads", probe)
    elapsed = 0

    def sleep(seconds):
        nonlocal elapsed
        elapsed += seconds

    monkeypatch.setattr(resources, "time", SimpleNamespace(monotonic=lambda: elapsed, sleep=sleep))
    if expected_attempts == 3:
        resources.wait_for_aad_reads()
        assert [(call.kwargs["preferred_locations"], call.kwargs["excluded_locations"])
                for call in factory.call_args_list] == [(["a"], ["b"]), (["b"], ["a"])]
    else:
        with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
            resources.wait_for_aad_reads()
        assert caught.value is error
    assert probe.call_count == expected_attempts


@pytest.mark.parametrize("auth,emulator,expected", [("aad", False, 1), ("aad", True, 0), ("key", False, 0)])
def test_container_readiness_uses_data_client_on_exact_container(monkeypatch, auth, emulator, expected):
    monkeypatch.setattr(resources, "TestSettings", SimpleNamespace(data_auth_mode=auth, is_emulator=emulator))
    factory = MagicMock()
    monkeypatch.setattr(clients, "create_data_client", factory)
    monkeypatch.setattr(resources.CosmosRuntime, "create", Mock())
    resources.wait_for_container_aad("new-db", "new-container", key=["a", "b"], change_feed=True)
    assert factory.call_count == expected
    if expected:
        client = factory.return_value.__enter__.return_value
        client.get_database_client.assert_called_once_with("new-db")
        db = client.get_database_client.return_value
        db.get_container_client.assert_called_once_with("new-container")
        container = db.get_container_client.return_value
        container.read_item.assert_called_once_with("aad-readiness", partition_key=["a", "b"])
        container.query_items_change_feed.assert_called_once_with(
            partition_key=["a", "b"], start_time="Beginning", max_item_count=1)
        container.query_items.assert_not_called()


def test_multi_partition_change_feed_readiness_resumes_in_each_region(monkeypatch):
    monkeypatch.setattr(resources, "TestSettings", SimpleNamespace(data_auth_mode="aad", is_emulator=False))
    monkeypatch.setattr(resources, "account_regions", lambda: (["a"], ["a", "b"]))
    factory = MagicMock()
    monkeypatch.setattr(clients, "create_data_client", factory)
    monkeypatch.setattr(resources.CosmosRuntime, "create", Mock())
    client = factory.return_value.__enter__.return_value
    container = client.get_database_client.return_value.get_container_client.return_value
    feed = container.query_items_change_feed.return_value
    feed.get_response_headers.return_value = {"x-ms-continuation": "resume"}

    resources.wait_for_container_aad("db", "c", multi_partition_change_feed=True)

    assert [(c.kwargs["preferred_locations"], c.kwargs["excluded_locations"])
            for c in factory.call_args_list] == [(["a"], ["b"]), (["b"], ["a"])]
    assert container.query_items_change_feed.call_args_list == [
        call(start_time="Beginning"), call(continuation="resume"),
    ] * 2


def test_container_readiness_probes_each_target_region(monkeypatch):
    monkeypatch.setattr(resources, "TestSettings", SimpleNamespace(data_auth_mode="aad", is_emulator=False))
    factory = MagicMock()
    monkeypatch.setattr(clients, "create_data_client", factory)
    monkeypatch.setattr(resources.CosmosRuntime, "create", Mock())
    resources.wait_for_container_aad("db", "c", regions=["a", "b", "c"], targets=["a", "b", "a"])
    assert [(call.kwargs["preferred_locations"], call.kwargs["excluded_locations"])
            for call in factory.call_args_list] == [(["a"], ["b", "c"]), (["b"], ["a", "c"])]


@pytest.mark.parametrize("writes,reads,status,sub_status,expected_regions", [
    (["a"], ["a", "b"], 404, 1013, [(["a"], ["b"]), (["b"], ["a"])]),
    (["a", "b"], ["a", "b"], 401, 5007, [(["a"], ["b"]), (["b"], ["a"])]),
    (["a"], ["a"], 404, 1013, []),
])
def test_shared_containers_wait_for_every_account_region(monkeypatch, writes, reads, status, sub_status,
                                                         expected_regions):
    """Each region is read on its own until a new shared container stops returning a not-ready error."""
    monkeypatch.setattr(resources, "account_regions", lambda: (writes, reads))
    factory = MagicMock()
    monkeypatch.setattr(clients, "create_data_client", factory)
    monkeypatch.setattr(resources.CosmosRuntime, "create", Mock())
    monkeypatch.setattr(resources.TestSettings, "is_emulator", False)
    not_ready = exceptions.CosmosHttpResponseError(status_code=status, sub_status=sub_status, message="test")
    probe = Mock(side_effect=[not_ready] + [None] * 8)
    monkeypatch.setattr(resources, "check_aad_reads", probe)
    monkeypatch.setattr(resources, "time", SimpleNamespace(monotonic=lambda: 0, sleep=Mock()))
    resources.wait_for_shared_containers_in_regions()
    assert [(call.kwargs["preferred_locations"], call.kwargs["excluded_locations"])
            for call in factory.call_args_list] == expected_regions
    if expected_regions:
        # One retry, then 4 containers in each of the 2 regions.
        assert probe.call_count == 9
        assert probe.call_args_list[-1].kwargs["key"] == ["aad-readiness", "aad-readiness"]
    else:
        probe.assert_not_called()


def test_shared_containers_wait_works_without_test_probes(monkeypatch):
    """Customer wheels have no test probes; setup reads the regions from the account instead."""
    from azure.cosmos import _rust

    monkeypatch.delattr(_rust, "_debug_cached_account_regions", raising=False)
    account = {"writableLocations": [{"name": "East US", "databaseAccountEndpoint": "https://e"}],
               "readableLocations": [{"name": "East US", "databaseAccountEndpoint": "https://e"},
                                     {"name": "West US", "databaseAccountEndpoint": "https://w"}]}
    read = Mock(return_value=account)
    monkeypatch.setattr(resources, "read_account", read)
    factory = MagicMock()
    monkeypatch.setattr(clients, "create_data_client", factory)
    monkeypatch.setattr(resources.CosmosRuntime, "create", Mock())
    monkeypatch.setattr(resources.TestSettings, "is_emulator", False)
    monkeypatch.setattr(resources, "check_aad_reads", Mock())
    resources.wait_for_shared_containers_in_regions()
    read.assert_called_once_with(resources.TestSettings.host, resources.TestSettings.masterKey)
    assert [(call.kwargs["preferred_locations"], call.kwargs["excluded_locations"])
            for call in factory.call_args_list] == [(["East US"], ["West US"]), (["West US"], ["East US"])]


def test_shared_containers_wait_does_not_hide_other_errors(monkeypatch):
    monkeypatch.setattr(resources, "account_regions", lambda: (["a"], ["a", "b"]))
    monkeypatch.setattr(clients, "create_data_client", MagicMock())
    monkeypatch.setattr(resources.CosmosRuntime, "create", Mock())
    monkeypatch.setattr(resources.TestSettings, "is_emulator", False)
    error = exceptions.CosmosHttpResponseError(status_code=404, sub_status=1002, message="test")
    probe = Mock(side_effect=error)
    monkeypatch.setattr(resources, "check_aad_reads", probe)
    with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
        resources.wait_for_shared_containers_in_regions()
    assert caught.value is error
    assert probe.call_count == 1


@pytest.mark.parametrize("status", [404, 403])
def test_cleanup_ignores_only_already_deleted_database(status):
    """Cleanup ignores a database that is already gone (404) but raises other errors."""
    client = Mock()
    client.delete_database.side_effect = exceptions.CosmosHttpResponseError(status_code=status, message="test")
    if status == 404:
        resources.try_delete_database_with_id(client, "owned-db")
    else:
        with pytest.raises(exceptions.CosmosHttpResponseError):
            resources.try_delete_database_with_id(client, "owned-db")
    client.delete_database.assert_called_once_with("owned-db")


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("delete_status", [404, 403])
def test_point_response_cleanup_after_lost_create_response(monkeypatch, asynchronous, delete_status):
    from upsert_item.aio.test_cosmos_responses_async import TestCosmosResponsesAsync
    from upsert_item.sync.test_cosmos_responses import TestCosmosResponses

    case = TestCosmosResponsesAsync if asynchronous else TestCosmosResponses
    client = AsyncMock() if asynchronous else Mock()
    factory = "create_setup_client_async" if asynchronous else "create_setup_client"
    monkeypatch.setattr(clients, factory, lambda: client)
    monkeypatch.setattr(resources, "_control_plane_backoff", lambda *_: 0)
    client.create_database.side_effect = TimeoutError("lost create response")
    client.delete_database.side_effect = [
        exceptions.CosmosHttpResponseError(status_code=408, message="lost delete response"),
        exceptions.CosmosHttpResponseError(status_code=delete_status, message="delete retry"),
    ]

    result = unittest.TestResult()
    unittest.defaultTestLoader.loadTestsFromTestCase(case).run(result)

    database_id = client.create_database.call_args.args[0]
    assert client.delete_database.call_args_list == [call(database_id), call(database_id)]
    client.close.assert_called_once_with()
    assert len(result.errors) == (1 if delete_status == 404 else 2)
    assert "lost create response" in result.errors[0][1]
    if delete_status == 403:
        assert "delete retry" in result.errors[1][1]


@pytest.fixture
def setup_module_under_test():
    """Load a fresh copy of tests/conftest.py so its setup hooks can be called
    directly.
    """
    spec = importlib.util.spec_from_file_location("_configuration_setup", ROOT / "tests" / "conftest.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("failure", [None, "database", "container", "cleanup"])
def test_setup_cleanup_closes_client_even_after_partial_failure(monkeypatch, setup_module_under_test, failure):
    """The setup client is always closed, even if setup or cleanup fails part way.

    Cleanup tries to delete the shared database whenever a setup client was created,
    because deleting a database that does not exist is ignored.
    """
    setup = setup_module_under_test
    client = Mock()
    client_type = Mock(return_value=client)
    monkeypatch.setattr(setup, "CosmosSyncClient", client_type)
    fake_config = Mock(data_auth_mode="key", is_emulator=True)
    monkeypatch.setattr(setup, "test_config", SimpleNamespace(TestConfig=fake_config))
    monkeypatch.setattr(setup, "resources", Mock())
    session = SimpleNamespace(
        config=SimpleNamespace(option=SimpleNamespace(collectonly=False, continue_on_collection_errors=False)),
        testsfailed=0, items=[SimpleNamespace(path=Path("test_live.py"), get_closest_marker=Mock(return_value=None))],
    )
    if failure in ("database", "container"):
        failing_call = (
            fake_config.create_database_if_not_exist if failure == "database"
            else fake_config.create_multi_partition_container_if_not_exist
        )
        failing_call.side_effect = RuntimeError(f"{failure} failed")
        with pytest.raises(RuntimeError, match=f"{failure} failed"):
            setup.pytest_collection_finish(session)
    else:
        setup.pytest_collection_finish(session)
    client_type.assert_called_once_with(fake_config.host, fake_config.masterKey)
    assert setup.cosmos_sync_client is client
    if failure == "cleanup":
        fake_config.try_delete_database.side_effect = RuntimeError("cleanup failed")
        with pytest.raises(RuntimeError, match="cleanup failed"):
            setup.pytest_sessionfinish(session, 1)
    else:
        setup.pytest_sessionfinish(session, 0)
    fake_config.try_delete_database.assert_called_once_with(client)
    client.close.assert_called_once_with()
    assert setup.cosmos_sync_client is None
    setup.pytest_sessionfinish(session, 0)
    client.close.assert_called_once_with()


@pytest.mark.parametrize("host, expected", [
    ("https://localhost:8081", True),
    ("https://127.0.0.1:8181/", True),
    ("https://localhost.example.org:8081/", False),
    ("https://localhost:8081/dbs", False),
])
def test_account_host_selects_emulator_setup(monkeypatch, host, expected):
    monkeypatch.setenv("ACCOUNT_HOST", host)
    spec = importlib.util.spec_from_file_location("_test_settings", ROOT / "tests" / "config" / "settings.py")
    settings = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(settings)
    assert settings.TestSettings.is_emulator is expected


def test_settings_import_does_not_load_sdk_or_create_credentials(tmp_path):
    """Importing the shared test settings does not import the SDK."""
    code = """
import sys
from config.settings import TestSettings
assert 'azure.cosmos' not in sys.modules
assert 'devtools_testutils.azure_recorded_testcase' not in sys.modules
assert TestSettings.TEST_DATABASE_ID
"""
    environment = dict(os.environ, PYTHONPATH=str(ROOT / "tests"))
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=tmp_path, env=environment,
        capture_output=True, text=True, timeout=30, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_sdk_subprocess_preserves_package_with_shadowing_checkout(tmp_path):
    """Child processes import the installed SDK even if another azure/cosmos is on the
    path.
    """
    import azure.cosmos
    from azure.cosmos import _rust

    shadow = tmp_path / "azure" / "cosmos"
    shadow.mkdir(parents=True)
    (shadow / "__init__.py").write_text(
        "raise AssertionError('Subprocess imported the shadow SDK')\n", encoding="utf-8"
    )
    code = """
from pathlib import Path
import azure.cosmos
from azure.cosmos import _rust
from common import sdk_subprocess
assert Path(azure.cosmos.__file__).resolve() == Path(sys.argv[1])
assert Path(_rust.__file__).resolve() == Path(sys.argv[2])
assert Path(sdk_subprocess.__file__).resolve() == Path(sys.argv[3])
"""
    result = subprocess.run(
        sdk_python_command(
            code, str(Path(azure.cosmos.__file__).resolve()), str(Path(_rust.__file__).resolve()),
            str(Path(__file__).with_name("sdk_subprocess.py").resolve()),
        ),
        cwd=tmp_path, env=dict(os.environ, PYTHONPATH=str(tmp_path)),
        capture_output=True, text=True, timeout=30, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("asynchronous", [False, True])
def test_configured_aad_failure_does_not_fall_back_to_key(monkeypatch, asynchronous):
    monkeypatch.setattr(clients.TestSettings, "data_auth_mode", "aad")
    monkeypatch.setattr(clients.TestSettings, "is_emulator", False)
    monkeypatch.setattr(clients, "_aad_credential", Mock(side_effect=RuntimeError("AAD prerequisite unavailable")))
    constructor = Mock()
    monkeypatch.setattr(clients, "AsyncCosmosClient" if asynchronous else "CosmosClient", constructor)
    factory = clients.create_data_client_async if asynchronous else clients.create_data_client
    with pytest.raises(RuntimeError, match="AAD prerequisite unavailable"):
        factory()
    constructor.assert_not_called()
