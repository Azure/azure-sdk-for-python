# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock, call

import pytest

from azure.cosmos import exceptions
from azure.cosmos._backend.client_config import _prepare_fault_injection_rules
from azure.cosmos._backend import binding_adapter as sync_binding
from azure.cosmos.aio._backend import binding_adapter as async_binding
from fault_injection._delayed_create import assert_control, assert_failure, assert_route, create_rule
from config import fault_resources as fixtures
from config import diagnostics


@pytest.mark.parametrize("inject", [True, False])
def test_rule_preserves_exact_delay_probability_and_unlimited_failures_rust(inject):
    rule = create_rule("named-rule", "owned-container", inject)
    prepared, = _prepare_fault_injection_rules([rule])
    assert prepared.id == "named-rule"
    assert prepared.container_id == "owned-container"
    assert prepared.operation_type == "CreateItem"
    assert prepared.status_code == 502
    assert prepared.delay_ms == 10000
    assert prepared.probability == (1.0 if inject else 0.0)
    assert prepared.hit_limit is None
    assert prepared.enabled is True


@pytest.mark.parametrize("elapsed", [0, 9.99, 10.0, float("nan"), float("inf")])
def test_failure_rejects_missing_or_invalid_delay_rust(elapsed):
    with pytest.raises(AssertionError, match="delay"):
        assert_failure(exceptions.CosmosHttpResponseError(502), elapsed, 1)


@pytest.mark.parametrize("error", [None, RuntimeError("wrong type"), exceptions.CosmosHttpResponseError(503)])
def test_failure_rejects_success_or_wrong_error_rust(error):
    with pytest.raises(AssertionError):
        assert_failure(error, 10.1, 1)


@pytest.mark.parametrize("hits", [0, -1])
def test_failure_rejects_unapplied_fault_rust(hits):
    with pytest.raises(AssertionError, match="did not apply"):
        assert_failure(exceptions.CosmosHttpResponseError(502), 10.1, hits)


@pytest.mark.parametrize("hits", [1, 3])
def test_failure_accepts_applied_delay_without_inventing_retry_count_rust(hits):
    assert_failure(exceptions.CosmosHttpResponseError(502), 10.1, hits)


@pytest.mark.parametrize("target", ["returned", "stored"])
@pytest.mark.parametrize("field", ["id", "pk", "name", "key"])
@pytest.mark.parametrize("missing", [False, True])
def test_control_detects_missing_or_changed_customer_fields_rust(target, field, missing):
    item = {"id": "order", "pk": "customer", "name": "sample document", "key": "value"}
    responses = {"returned": dict(item), "stored": dict(item)}
    if missing:
        responses[target].pop(field)
    else:
        responses[target][field] = "wrong"
    with pytest.raises((AssertionError, KeyError)):
        assert_control(responses["returned"], responses["stored"], item, 0)


def test_control_rejects_applied_fault_and_accepts_service_fields_rust():
    item = {"id": "order", "pk": "customer"}
    with pytest.raises(AssertionError, match="applied"):
        assert_control(item, item, item, 1)
    assert_control({**item, "_etag": "a"}, {**item, "_etag": "b"}, item, 0)


@pytest.mark.parametrize("backend,binding_delta", [
    ("rust", 0), ("rust", 2), ("core-python", 1),
])
def test_route_rejects_wrong_binding_count_rust(backend, binding_delta):
    with pytest.raises(AssertionError):
        assert_route(7, 7 + binding_delta, backend)


@pytest.mark.parametrize("backend,binding_delta", [("rust", 1), ("core-python", 0)])
def test_route_accepts_expected_binding_count_rust(backend, binding_delta):
    assert_route(7, 7 + binding_delta, backend)


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True])
async def test_hit_count_acquires_owned_handle_and_forwards_rule_id_rust(monkeypatch, asynchronous):
    adapter_type = async_binding.AsyncBindingAdapter if asynchronous else sync_binding.BindingAdapter
    adapter = adapter_type("https://fault.example", master_key="key")
    acquire = (AsyncMock if asynchronous else Mock)(return_value="owned-handle")
    counter = Mock(return_value=3)
    monkeypatch.setattr(adapter, "_ensure_driver_handle", acquire)
    monkeypatch.setattr("azure.cosmos._rust", SimpleNamespace(_debug_fault_injection_rule_hit_count=counter))
    try:
        if asynchronous:
            assert await diagnostics.fault_rule_hit_count_async(adapter, "named-rule") == 3
            acquire.assert_awaited_once_with()
        else:
            assert diagnostics.fault_rule_hit_count(adapter, "named-rule") == 3
            acquire.assert_called_once_with()
        counter.assert_called_once_with("owned-handle", "named-rule")
    finally:
        if asynchronous:
            await adapter.close()
        else:
            adapter.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["acquisition", "counter", "missing_binding", "closed"])
@pytest.mark.parametrize("asynchronous", [False, True])
async def test_hit_count_does_not_hide_errors_rust(monkeypatch, failure, asynchronous):
    adapter_type = async_binding.AsyncBindingAdapter if asynchronous else sync_binding.BindingAdapter
    adapter = adapter_type("https://fault.example", master_key="key")
    counter = Mock(return_value=0)
    monkeypatch.setattr("azure.cosmos._rust", SimpleNamespace(_debug_fault_injection_rule_hit_count=counter))
    expected = RuntimeError
    if failure == "missing_binding":
        monkeypatch.setattr("azure.cosmos._rust", None)
        expected = NotImplementedError
    elif failure == "closed":
        if asynchronous:
            await adapter.close()
        else:
            adapter.close()
    else:
        acquire = AsyncMock if asynchronous else Mock
        monkeypatch.setattr(
            adapter, "_ensure_driver_handle",
            acquire(side_effect=RuntimeError("acquisition failed")) if failure == "acquisition"
            else acquire(return_value="owned-handle"),
        )
        if failure == "counter":
            counter.side_effect = RuntimeError("unknown rule")
    try:
        with pytest.raises(expected):
            if asynchronous:
                await diagnostics.fault_rule_hit_count_async(adapter, "named-rule")
            else:
                diagnostics.fault_rule_hit_count(adapter, "named-rule")
        if failure != "counter":
            counter.assert_not_called()
    finally:
        if asynchronous:
            await adapter.close()
        else:
            adapter.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True])
async def test_hit_count_without_test_probes_fails_before_driver_acquisition_rust(monkeypatch, asynchronous):
    module = async_binding if asynchronous else sync_binding
    adapter_type = module.AsyncBindingAdapter if asynchronous else module.BindingAdapter
    adapter = adapter_type("https://fault.example", master_key="key")
    acquire = AsyncMock() if asynchronous else Mock()
    monkeypatch.setattr(adapter, "_ensure_driver_handle", acquire)
    monkeypatch.setattr("azure.cosmos._rust", SimpleNamespace())
    try:
        with pytest.raises(NotImplementedError, match="--features test-probes"):
            if asynchronous:
                await diagnostics.fault_rule_hit_count_async(adapter, "named-rule")
            else:
                diagnostics.fault_rule_hit_count(adapter, "named-rule")
        acquire.assert_not_called()
    finally:
        if asynchronous:
            await adapter.close()
        else:
            adapter.close()


@pytest.fixture
def fake_setup(monkeypatch):
    client = MagicMock()
    client.__enter__.return_value = client
    client.get_database_client.return_value.read.side_effect = exceptions.CosmosResourceNotFoundError(404)
    monkeypatch.setattr(fixtures.clients, "create_fault_setup_client", Mock(return_value=client))
    monkeypatch.setenv("ACCOUNT_HOST", "https://fault.example")
    monkeypatch.setenv("ACCOUNT_KEY", "fake-key")
    monkeypatch.setattr(fixtures.resources, "create_owned_database", Mock(return_value=Mock()))
    monkeypatch.setattr(fixtures.resources, "create_owned_container", Mock(return_value=Mock()))
    monkeypatch.setattr(fixtures.resources, "CONTROL_PLANE_MAX_ATTEMPTS", 2)
    monkeypatch.setattr(fixtures.resources.time, "sleep", Mock())
    monkeypatch.setattr(fixtures.uuid, "uuid4", Mock(side_effect=[
        SimpleNamespace(hex=f"{index:032x}") for index in range(4)
    ]))
    request = SimpleNamespace(node=SimpleNamespace(nodeid="controlled-case"))
    return client, fixtures.owned_target.__wrapped__(request)


def test_fixture_cleans_owned_database_after_assertion_failure_rust(fake_setup):
    client, fixture = fake_setup
    database_id, _ = next(fixture)
    with pytest.raises(AssertionError, match="case failed"):
        fixture.throw(AssertionError("case failed"))
    client.delete_database.assert_called_once_with(database_id)
    assert client.get_database_client.return_value.read.call_count == 2
    client.__exit__.assert_called_once()


def test_fixture_does_not_delete_resource_when_create_conflicts_rust(fake_setup):
    client, fixture = fake_setup
    error = exceptions.CosmosResourceExistsError(409)
    fixtures.resources.create_owned_database.side_effect = error
    with pytest.raises(exceptions.CosmosResourceExistsError) as caught:
        next(fixture)
    assert caught.value is error
    assert fixtures.resources.create_owned_database.call_count == 3
    assert client.get_database_client.return_value.read.call_count == 3
    fixtures.resources.create_owned_container.assert_not_called()
    client.delete_database.assert_not_called()
    client.__exit__.assert_called_once()


@pytest.mark.parametrize("conflicts", [1, 2])
@pytest.mark.parametrize("test_fails", [False, True])
def test_fixture_uses_fresh_names_after_conflicts_and_cleans_only_owned_database_rust(
    fake_setup, capsys, conflicts, test_fails,
):
    client, fixture = fake_setup
    database = Mock()
    error = exceptions.CosmosResourceExistsError(409)
    error.headers.update({"x-ms-activity-id": "create-conflict", "authorization": "must-not-be-logged"})
    fixtures.resources.create_owned_database.side_effect = [error] * conflicts + [database]

    database_id, container = next(fixture)
    names = [f"fault_create_{index:032x}" for index in range(1, conflicts + 2)]
    assert database_id == names[-1]
    assert fixtures.resources.create_owned_database.call_args_list == [call(client, id=name) for name in names]
    assert client.get_database_client.call_args_list == [call(name) for name in names]
    fixtures.resources.create_owned_container.assert_called_once_with(
        database, id=f"orders_{0:032x}", partition_key=fixtures.PartitionKey("/pk"),
    )
    assert container is fixtures.resources.create_owned_container.return_value
    client.delete_database.assert_not_called()
    if test_fails:
        with pytest.raises(AssertionError, match="case failed"):
            fixture.throw(AssertionError("case failed"))
    else:
        with pytest.raises(StopIteration):
            next(fixture)
    client.delete_database.assert_called_once_with(database_id)
    assert client.get_database_client.call_args_list == [call(name) for name in names] + [call(database_id)]
    client.__exit__.assert_called_once()
    output = capsys.readouterr().out
    events = [json.loads(line.removeprefix("FAULT_EVIDENCE ")) for line in output.splitlines()]
    conflict_events = [event for event in events if event["kind"] == "ownership_conflict"]
    assert [event["database_id"] for event in conflict_events] == names[:-1]
    assert [event["attempt"] for event in conflict_events] == list(range(1, conflicts + 1))
    assert all(event["status"] == 409 and event["activity_id"] == "create-conflict" for event in conflict_events)
    assert "must-not-be-logged" not in output


def test_fixture_does_not_retry_container_conflict_rust(fake_setup):
    client, fixture = fake_setup
    error = exceptions.CosmosResourceExistsError(409)
    fixtures.resources.create_owned_container.side_effect = error
    with pytest.raises(exceptions.CosmosResourceExistsError) as caught:
        next(fixture)
    assert caught.value is error
    fixtures.resources.create_owned_database.assert_called_once()
    fixtures.resources.create_owned_container.assert_called_once()
    database_id = fixtures.resources.create_owned_database.call_args.kwargs["id"]
    client.delete_database.assert_called_once_with(database_id)
    client.__exit__.assert_called_once()


def test_fixture_surfaces_cleanup_failure_rust(fake_setup):
    client, fixture = fake_setup
    next(fixture)
    client.delete_database.side_effect = exceptions.CosmosHttpResponseError(500)
    with pytest.raises(exceptions.CosmosHttpResponseError) as error:
        fixture.close()
    assert error.value.status_code == 500
    client.__exit__.assert_called_once()


@pytest.mark.parametrize("error", [
    RuntimeError("setup failed"),
    exceptions.CosmosHttpResponseError(403),
    exceptions.CosmosHttpResponseError(500),
])
def test_fixture_cleans_ambiguous_setup_failure_rust(fake_setup, error):
    client, fixture = fake_setup
    fixtures.resources.create_owned_database.side_effect = error
    client.delete_database.side_effect = exceptions.CosmosResourceNotFoundError(404)
    with pytest.raises(type(error)) as caught:
        next(fixture)
    assert caught.value is error
    fixtures.resources.create_owned_database.assert_called_once()
    client.delete_database.assert_called_once()
    assert client.get_database_client.return_value.read.call_count == 2


def test_fixture_does_not_hide_unexpected_disappearance_of_owned_database_rust(fake_setup):
    client, fixture = fake_setup
    next(fixture)
    client.delete_database.side_effect = exceptions.CosmosResourceNotFoundError(404)
    with pytest.raises(exceptions.CosmosResourceNotFoundError):
        fixture.close()
    client.__exit__.assert_called_once()
