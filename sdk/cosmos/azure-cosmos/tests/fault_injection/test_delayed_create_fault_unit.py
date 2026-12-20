# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
import json
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, call

import pytest

from azure.cosmos import CosmosClient, exceptions
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from fault_injection._delayed_create import assert_control, assert_failure, assert_route, checked_rules, create_rule
from config import fault_resources as fixtures
from config import diagnostics
from config.clients import create_test_client


def test_fault_client_requires_explicit_opt_in(monkeypatch):
    monkeypatch.delenv("COSMOS_ENABLE_FAULT_INJECTION", raising=False)
    factory = Mock()
    with pytest.raises(TypeError, match="COSMOS_ENABLE_FAULT_INJECTION=1"):
        create_test_client(factory, fault_rules=[])
    factory.assert_not_called()


@pytest.mark.parametrize("inject", [True, False])
def test_rule_preserves_exact_delay_probability_and_unlimited_failures(inject):
    rule = create_rule("named-rule", "owned-container", inject)
    prepared, = checked_rules([rule])
    assert prepared["id"] == "named-rule"
    assert prepared["container_id"] == "owned-container"
    assert prepared["operation_type"] == "CreateItem"
    assert prepared["status_code"] == 502
    assert prepared["delay_ms"] == 10000
    assert prepared["probability"] == (1.0 if inject else 0.0)
    assert prepared["hit_limit"] is None
    assert "enabled" not in prepared


@pytest.mark.parametrize("elapsed", [0, 9.99, 10.0, float("nan"), float("inf")])
def test_failure_rejects_missing_or_invalid_delay(elapsed):
    with pytest.raises(AssertionError, match="delay"):
        assert_failure(exceptions.CosmosHttpResponseError(502), elapsed, 1)


@pytest.mark.parametrize("error", [None, RuntimeError("wrong type"), exceptions.CosmosHttpResponseError(503)])
def test_failure_rejects_success_or_wrong_error(error):
    with pytest.raises(AssertionError):
        assert_failure(error, 10.1, 1)


@pytest.mark.parametrize("hits", [0, -1])
def test_failure_rejects_unapplied_fault(hits):
    with pytest.raises(AssertionError, match="did not apply"):
        assert_failure(exceptions.CosmosHttpResponseError(502), 10.1, hits)


@pytest.mark.parametrize("hits", [1, 3])
def test_failure_accepts_applied_delay_without_inventing_retry_count(hits):
    assert_failure(exceptions.CosmosHttpResponseError(502), 10.1, hits)


@pytest.mark.parametrize("target", ["returned", "stored"])
@pytest.mark.parametrize("field", ["id", "pk", "name", "key"])
@pytest.mark.parametrize("missing", [False, True])
def test_control_detects_missing_or_changed_item_fields(target, field, missing):
    item = {"id": "order", "pk": "customer", "name": "sample document", "key": "value"}
    responses = {"returned": dict(item), "stored": dict(item)}
    if missing:
        responses[target].pop(field)
    else:
        responses[target][field] = "wrong"
    with pytest.raises((AssertionError, KeyError)):
        assert_control(responses["returned"], responses["stored"], item, 0)


def test_control_rejects_applied_fault_and_accepts_service_fields():
    item = {"id": "order", "pk": "customer"}
    with pytest.raises(AssertionError, match="applied"):
        assert_control(item, item, item, 1)
    assert_control({**item, "_etag": "a"}, {**item, "_etag": "b"}, item, 0)


@pytest.mark.parametrize("delta", [0, 2])
def test_route_rejects_wrong_operation_count(delta):
    with pytest.raises(AssertionError):
        assert_route(7, 7 + delta)


def test_route_accepts_expected_operation_count():
    assert_route(7, 8)


class FakeClient:
    """Stands in for a client; records whether the test read its connection."""

    def __init__(self, handle):
        self.handle = handle
        self.connection_reads = 0

    @property
    def client_connection(self):
        self.connection_reads += 1
        return SimpleNamespace(item_client=SimpleNamespace(_handle=self.handle))


async def hit_count(client, asynchronous):
    if asynchronous:
        return await diagnostics.fault_rule_hit_count_async(client, "named-rule")
    return diagnostics.fault_rule_hit_count(client, "named-rule")


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True])
async def test_hit_count_uses_owned_handle_and_forwards_rule_id(monkeypatch, asynchronous):
    client = FakeClient("owned-handle")
    counter = Mock(return_value=3)
    monkeypatch.setattr("azure.cosmos._rust", SimpleNamespace(_debug_fault_injection_rule_hit_count=counter))
    assert await hit_count(client, asynchronous) == 3
    assert client.connection_reads == 1
    counter.assert_called_once_with("owned-handle", "named-rule")


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["acquisition", "counter", "missing_module", "closed"])
@pytest.mark.parametrize("asynchronous", [False, True])
async def test_hit_count_does_not_hide_errors(monkeypatch, failure, asynchronous):
    counter = Mock(return_value=0)
    monkeypatch.setattr("azure.cosmos._rust", SimpleNamespace(_debug_fault_injection_rule_hit_count=counter))
    client, expected = FakeClient("owned-handle"), RuntimeError
    if failure == "acquisition":
        client, expected = FakeClient(None), AssertionError
    elif failure == "counter":
        counter.side_effect = RuntimeError("unknown rule")
    elif failure == "missing_module":
        monkeypatch.setattr("azure.cosmos._rust", None)
        expected = NotImplementedError
    else:
        expected = AssertionError
        if asynchronous:
            client = AsyncCosmosClient("https://127.0.0.1:9/", "a2V5")
            await client.close()
        else:
            client = CosmosClient("https://127.0.0.1:9/", "a2V5")
            client.close()
    with pytest.raises(expected):
        await hit_count(client, asynchronous)
    if failure != "counter":
        counter.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True])
async def test_hit_count_without_test_probes_fails_before_reading_the_connection(monkeypatch, asynchronous):
    client = FakeClient("owned-handle")
    monkeypatch.setattr("azure.cosmos._rust", SimpleNamespace())
    with pytest.raises(NotImplementedError, match="--features test-probes"):
        await hit_count(client, asynchronous)
    assert client.connection_reads == 0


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


def test_fixture_cleans_owned_database_after_assertion_failure(fake_setup):
    client, fixture = fake_setup
    database_id, _ = next(fixture)
    with pytest.raises(AssertionError, match="case failed"):
        fixture.throw(AssertionError("case failed"))
    client.delete_database.assert_called_once_with(database_id)
    assert client.get_database_client.return_value.read.call_count == 2
    client.__exit__.assert_called_once()


def test_fixture_does_not_delete_resource_when_create_conflicts(fake_setup):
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
def test_fixture_uses_fresh_names_after_conflicts_and_cleans_only_owned_database(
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


def test_fixture_does_not_retry_container_conflict(fake_setup):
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


def test_fixture_surfaces_cleanup_failure(fake_setup):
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
def test_fixture_cleans_ambiguous_setup_failure(fake_setup, error):
    client, fixture = fake_setup
    fixtures.resources.create_owned_database.side_effect = error
    client.delete_database.side_effect = exceptions.CosmosResourceNotFoundError(404)
    with pytest.raises(type(error)) as caught:
        next(fixture)
    assert caught.value is error
    fixtures.resources.create_owned_database.assert_called_once()
    client.delete_database.assert_called_once()
    assert client.get_database_client.return_value.read.call_count == 2


def test_fixture_does_not_hide_unexpected_disappearance_of_owned_database(fake_setup):
    client, fixture = fake_setup
    next(fixture)
    client.delete_database.side_effect = exceptions.CosmosResourceNotFoundError(404)
    with pytest.raises(exceptions.CosmosResourceNotFoundError):
        fixture.close()
    client.__exit__.assert_called_once()
