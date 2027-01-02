# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Offline checks for the regional routing test helpers; no emulator needed.

They test the helpers only and do not prove that requests reach a region.
"""
import copy
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from azure.core.exceptions import ServiceResponseError
from azure.cosmos import _rust, exceptions
from _fault_evidence import assert_fields, capture_attempts, data_plane_attempts
from fault_injection._delayed_create import assert_client_rejects_rules, checked_rules
from fault_injection import _regional_routing
from fault_injection._regional_routing import (
    READ_REGION, REGIONAL_ROUTING_CASES, WRITE_REGION, assert_destination, assert_guard,
    emulator_endpoints, mock_account, rules, topology,
)


@pytest.mark.parametrize("exit_code", [1, 2])
def test_worker_failure_preserves_child_output_in_assertion(monkeypatch, exit_code):
    node_name = "test_swr_mrr_succeeds[guard]"
    request = SimpleNamespace(
        config=SimpleNamespace(getoption=lambda option, default=None: False),
        node=SimpleNamespace(path=Path(__file__).resolve(), name=node_name),
    )
    run = Mock(return_value=SimpleNamespace(
        returncode=exit_code,
        stdout="FAILED: child operation assertion",
        stderr="Traceback: child setup exception",
    ))
    monkeypatch.setattr(_regional_routing.subprocess, "run", run)
    with pytest.raises(AssertionError) as failure:
        _regional_routing.isolate(request, ("fault_create_test", SimpleNamespace(id="orders_test")))
    message = str(failure.value)
    assert f"Isolated regional routing worker failed with exit {exit_code}" in message
    assert node_name in message
    assert "--- worker stdout ---\nFAILED: child operation assertion" in message
    assert "--- worker stderr ---\nTraceback: child setup exception" in message
    run.assert_called_once()


@pytest.mark.parametrize("summary_line", [
    "ERROR test_regional.py::test_routing - RuntimeError: container setup failed",
    "FAILED test_regional.py::test_routing - AssertionError: wrong destination",
])
def test_worker_failure_summary_precedes_long_output(monkeypatch, summary_line):
    request = SimpleNamespace(
        config=SimpleNamespace(getoption=lambda option, default=None: False),
        node=SimpleNamespace(path=Path(__file__).resolve(), name="test_worker"),
    )
    output = "fixture traceback\n" * 100 + summary_line + "\n"
    run = Mock(return_value=SimpleNamespace(
        returncode=1, stdout=output, stderr="worker stderr detail",
    ))
    monkeypatch.setattr(_regional_routing.subprocess, "run", run)
    with pytest.raises(AssertionError) as failure:
        _regional_routing.isolate(request, ("fault_create_test", SimpleNamespace(id="orders_test")))
    message = str(failure.value)
    assert f"--- worker failure summary ---\n{summary_line}\n" in message
    assert message.index(summary_line) < message.index("--- worker stdout ---")
    assert output in message
    assert "worker stderr detail" in message
    command = run.call_args.args[0]
    assert "-vv" in command
    assert "-q" not in command
    assert "--no-header" in command
    assert "--tb=short" in command
    assert "--color=no" in command
    assert "-rfE" in command


def test_worker_success_and_child_branch_remain_unchanged(monkeypatch):
    run = Mock(return_value=SimpleNamespace(returncode=0, stdout="", stderr=""))
    monkeypatch.setattr(_regional_routing.subprocess, "run", run)
    request = SimpleNamespace(
        config=SimpleNamespace(getoption=lambda option, default=None: False),
        node=SimpleNamespace(path=Path(__file__).resolve(), name="test_worker"),
    )
    target = ("fault_create_test", SimpleNamespace(id="orders_test"))
    assert _regional_routing.isolate(request, target) is True
    run.assert_called_once()
    run.reset_mock()
    request.config.getoption = lambda option, default=None: True
    assert _regional_routing.isolate(request, target) is False
    run.assert_not_called()


@pytest.mark.parametrize("sdk_location", ["installed", "source"])
def test_worker_preserves_parent_sdk_import(tmp_path, monkeypatch, sdk_location):
    source = tmp_path / "source checkout"
    installed = tmp_path / "installed sdk"
    tests = source / "tests" / "fault_injection"
    tests.mkdir(parents=True)
    for location in (source, installed):
        sdk = location / "worker_sdk"
        sdk.mkdir(parents=True)
        (sdk / "__init__.py").write_text("", encoding="utf-8")
    selected = installed if sdk_location == "installed" else source
    # CI adds the checkout to sys.path after importing the wheel. The checkout has no native extension.
    shadow = source / "azure" / "cosmos"
    shadow.mkdir(parents=True)
    (shadow.parent / "__init__.py").write_text("", encoding="utf-8")
    (shadow / "__init__.py").write_text("", encoding="utf-8")
    module = selected / "worker_sdk" / "_ext.py"
    module.write_text("", encoding="utf-8")
    (tests / "conftest.py").write_text(
        'def pytest_addoption(parser):\n'
        '    parser.addoption("--regional-routing-worker", action="store_true")\n',
        encoding="utf-8",
    )
    test = tests / "test_import.py"
    test.write_text(
        'def test_import():\n'
        '    from pathlib import Path\n'
        '    from worker_sdk import _ext\n'
        '    from azure.cosmos import _rust\n'
        f'    assert Path(_rust.__file__).samefile({_rust.__file__!r})\n'
        f'    assert Path(_ext.__file__).samefile({str(module)!r})\n',
        encoding="utf-8",
    )
    if selected != source:
        monkeypatch.syspath_prepend(str(source))
    monkeypatch.syspath_prepend(str(selected))
    monkeypatch.setattr(_regional_routing, "__file__", str(tests / "_regional_routing.py"))
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    monkeypatch.setenv("PYTEST_ADDOPTS", "-p no:cacheprovider")
    request = SimpleNamespace(
        config=SimpleNamespace(getoption=lambda option, default=None: False),
        node=SimpleNamespace(path=test, name="test_import"),
    )
    assert _regional_routing.isolate(
        request, ("fault_create_test", SimpleNamespace(id="orders_test"))
    ) is True


def test_regional_cases_select_only_enabled_scenarios():
    assert [(case.values, case.id) for case in REGIONAL_ROUTING_CASES] == [
        (("routing",), "routing"),
        (("guard",), "guard"),
        (("guard-disabled",), "guard-disabled"),
    ]
    assert all(not case.marks for case in REGIONAL_ROUTING_CASES)


@pytest.mark.parametrize("endpoint", [
    "", "https://account.documents.azure.com/", "http://localhost:8081/",
    "https://localhost.example/", "https://user:password@localhost:8081/",
    "https://localhost:8081/dbs", "https://localhost:8081/?x=1", "https://localhost:8081/#x",
])
def test_regional_routing_rejects_non_emulator_endpoint_before_provisioning(endpoint):
    with pytest.raises(ValueError, match="Regional routing tests require"):
        emulator_endpoints(endpoint)


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1"])
@pytest.mark.parametrize("path", ["", "/"])
def test_regional_routing_uses_two_aliases_on_the_configured_emulator_port(host, path):
    assert emulator_endpoints(f"https://{host}:8181{path}") == (
        "https://127.0.0.1:8181/", "https://localhost:8181/")


@pytest.mark.parametrize("guard", [False, True])
def test_topology_preserves_account_fields_without_mutating_the_source(guard):
    original = {"id": "test", "consistencyPolicy": {"defaultConsistencyLevel": "Session"},
                "thinClientReadableLocations": [{"name": "old"}]}
    before = copy.deepcopy(original)
    result = topology(original, "https://127.0.0.1:8081/", "https://localhost:8081/", guard)
    assert original == before
    assert result["consistencyPolicy"] == original["consistencyPolicy"]
    assert result["writableLocations"][0]["name"] == ("West US" if guard else "East US")
    assert [region["name"] for region in result["readableLocations"]] == ["East US", "West US"]
    assert result["enableMultipleWriteLocations"] is False
    assert "thinClientReadableLocations" not in result
    result["consistencyPolicy"]["defaultConsistencyLevel"] = "Eventual"
    assert original == before


@pytest.mark.parametrize("inject", [True, False])
def test_rule_body_and_write_forbidden_contract_survive_preparation(inject):
    configured = rules("guard", "orders", {"id": "account"}, inject)
    metadata, guard = checked_rules(configured)
    assert metadata["operation_type"] == "MetadataReadDatabaseAccount"
    assert metadata["status_code"] == 200
    assert json.loads(bytes(metadata["response_body"])) == {"id": "account"}
    assert metadata["probability"] == 1.0
    assert guard["operation_type"] == "CreateItem"
    assert (guard["status_code"], guard["sub_status"], guard["region"]) == (403, 3, "West US")
    assert guard["container_id"] == "orders"
    assert guard["probability"] == (1.0 if inject else 0.0)
    assert guard["hit_limit"] is None


def test_mock_account_document_parses_and_always_refreshes():
    account = json.loads(rules("rule", "orders", topology(
        mock_account(), "https://127.0.0.1:8081/", "https://localhost:8081/", False))[0]["response_body"])
    # The SDK needs these three fields; the others have defaults.
    assert {"_self", "id", "_rid"} <= account.keys()
    # A repeated etag would make the SDK skip the fake account refresh.
    assert "_etag" not in account
    assert [region["name"] for region in account["readableLocations"]] == [WRITE_REGION, READ_REGION]


@pytest.mark.parametrize("body", [None, "", {}, [], bytearray(b"{}"), True])
def test_response_body_requires_immutable_bytes(body):
    rule = rules("guard", "orders", {})[0]
    rule["response_body"] = body
    with pytest.raises(ValueError, match="response_body"):
        checked_rules([rule])


def test_transport_error_cannot_carry_an_http_response_body():
    assert_client_rejects_rules([{
        "id": "bad", "operation_type": "ReadItem",
        "error_type": "ConnectionError", "response_body": b"{}",
    }], "response_body")


@pytest.mark.parametrize("records", [
    [], [{"endpoint": "https://127.0.0.1:8081/", "status": 200}],
    [{"endpoint": "https://localhost:8181/", "status": 200}],
    [{"endpoint": "https://localhost:8081/", "status": 429}],
    [{"endpoint": "https://127.0.0.1:8081/", "status": 403},
     {"endpoint": "https://localhost:8081/", "status": 200}],
])
def test_final_success_cannot_hide_wrong_or_missing_attempt_evidence(records):
    with pytest.raises(AssertionError):
        assert_destination(records, "https://localhost:8081/", 200)


def payload():
    return {"activity_id": "operation-id", "request_count": 1, "retained_request_count": 1,
            "requests": [{"pipeline": "data_plane", "endpoint": "https://localhost:8081/",
                          "status": 403, "sub_status": 3,
                          "evaluations": [{"rule_id": "guard", "applied": True}]}]}


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("operation", ["create_item", "upsert_item", "read_item"])
@pytest.mark.parametrize("fails", [False, True])
async def test_attempt_capture_ignores_other_clients(
    monkeypatch, asynchronous, operation, fails,
):
    from azure.cosmos import _rust

    class TransportError(Exception):
        pass

    error = TransportError("controlled transport failure")
    error._cosmos_fault_diagnostics = payload()
    measured_handle, other_handle = object(), object()
    response = object()
    suffix = "_async" if asynchronous else ""

    def execute(handle, request, **kwargs):
        if fails:
            raise error
        return (response, payload()) if kwargs.get("include_fault_diagnostics") else response

    function = (AsyncMock if asynchronous else Mock)(side_effect=execute)
    monkeypatch.setattr(_rust, operation + suffix, function)
    untouched = getattr(_rust, "patch_item" + suffix)
    records = []
    capture_attempts(monkeypatch, records, asynchronous, measured_handle)
    selected = getattr(_rust, operation + suffix)

    async def call(handle):
        if asynchronous:
            return await selected(handle, "request")
        return selected(handle, "request")

    for handle in (other_handle, measured_handle):
        if fails:
            with pytest.raises(TransportError) as caught:
                await call(handle)
            assert caught.value is error
        else:
            assert await call(handle) is response
        if handle is other_handle:
            assert records == []
            assert function.call_args.kwargs == {}
        else:
            assert records == payload()["requests"]
            assert function.call_args.kwargs == {"include_fault_diagnostics": True}
    assert getattr(_rust, "patch_item" + suffix) is untouched


@pytest.mark.parametrize("change", [
    {"activity_id": None}, {"request_count": 2}, {"retained_request_count": 0}, {"requests": []},
    {"requests": [{"pipeline": "metadata"}]},
])
def test_missing_truncated_or_metadata_only_diagnostics_fail(change):
    with pytest.raises(AssertionError):
        data_plane_attempts({**payload(), **change})


def test_guard_requires_rejection_named_application_and_matching_destination():
    error = exceptions.CosmosHttpResponseError(503, message="guard", sub_status=20311)
    wire_status = exceptions.CosmosHttpResponseError(403, message="guard", sub_status=3)
    records = data_plane_attempts(payload())
    assert_guard(error, records, "https://localhost:8081/", 1, "guard")
    for error_value, hits, name in [
        (None, 1, "guard"), (error, 0, "guard"), (error, 1, "other"), (wire_status, 1, "guard"),
    ]:
        with pytest.raises(AssertionError):
            assert_guard(error_value, records, "https://localhost:8081/", hits, name)


def test_write_forbidden_reported_as_transport_error_is_rejected():
    with pytest.raises(AssertionError, match="Guard did not reject"):
        assert_guard(ServiceResponseError("503/20311"), data_plane_attempts(payload()),
                     "https://localhost:8081/", 1, "guard")


@pytest.mark.parametrize("actual", [None, {}, {"id": "wrong"}, {"id": "order", "total": 0}])
def test_correct_region_does_not_replace_customer_field_checks(actual):
    with pytest.raises(AssertionError):
        assert_fields(actual, {"id": "order", "total": 125.5})
