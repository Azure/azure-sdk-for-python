# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Core sync flows against the in-memory emulator.

The real ``CosmosClient`` runs end to end;
only the network is replaced by an in-process fake account.
"""

import base64
import json
import logging
from uuid import uuid4

import pytest

from azure.core import MatchConditions
from azure.core.exceptions import ServiceRequestError, ServiceResponseError
from azure.cosmos import CosmosClient, PartitionKey, _diagnostic_logging, _rust
from azure.cosmos.exceptions import (
    CosmosAccessConditionFailedError,
    CosmosBatchOperationError,
    CosmosClientTimeoutError,
    CosmosHttpResponseError,
    CosmosResourceExistsError,
    CosmosResourceNotFoundError,
)
from fault_injection._throttle_retry import throttle_rule
from in_memory_emulator._emulator import (
    ENDPOINT, KEY, batch_response_modes, create_runtime, requires_emulator, write_response_modes,
)

pytestmark = requires_emulator


@pytest.fixture
def client(request):
    with CosmosClient(ENDPOINT, credential=KEY, runtime=create_runtime(), **getattr(request, "param", {})) as cosmos_client:
        yield cosmos_client


@pytest.fixture
def container(client):
    database = client.create_database("db")
    return database.create_container("orders", PartitionKey(path="/pk"))


def _seed(container):
    for item_id, pk, total in (("1", "a", 10), ("2", "a", 20), ("3", "b", 30)):
        container.create_item({"id": item_id, "pk": pk, "total": total})


def test_native_attempt_data_follows_operation_override(client, container, monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger="azure.cosmos")
    backend = client.client_connection.item_client
    send = backend._send_raw
    captured = []

    def observe(*args, **kwargs):
        response = send(*args, **kwargs)
        captured.append(response[4][2] is not None)
        return response

    monkeypatch.setattr(backend, "_send_raw", observe)
    for enabled in (None, True, False):
        with pytest.raises(CosmosResourceNotFoundError) as caught:
            container.read_item("missing", "a", enable_diagnostics_logging=enabled)
        assert caught.value.diagnostics.request_count == 1
    assert captured == [False, True, False]
    record, = caplog.records
    assert len(record.attempts) == 1 and not record.detail_incomplete


@pytest.mark.parametrize("elapsed", [0.1, 1.0])
def test_recovered_read_only_warns_if_slow(monkeypatch, caplog, elapsed):
    monkeypatch.setenv("COSMOS_ENABLE_FAULT_INJECTION", "1")
    rule = throttle_rule("private-rule", "orders", True)
    rule.update(hit_limit=1, response_headers={"x-ms-retry-after-ms": "10"})
    caplog.set_level(logging.WARNING, logger="azure.cosmos")
    with CosmosClient(ENDPOINT, credential=KEY, runtime=create_runtime(), _fault_injection_rules=[rule]) as client:
        container = client.create_database("db").create_container("orders", PartitionKey(path="/pk"))
        container.create_item({"id": "private-item", "pk": "private-key"})
        times = iter([0.0])
        monkeypatch.setattr(_diagnostic_logging, "monotonic", lambda: next(times, elapsed))
        result = container.read_item("private-item", "private-key", enable_diagnostics_logging=True)
    assert result.diagnostics.request_count == 2
    assert result.diagnostics.duration_ms == elapsed * 1000
    if elapsed < 1:
        assert not caplog.records
        return
    record, = caplog.records
    assert record.levelno == logging.WARNING and record.status_code == 200
    assert record.throttled and not record.failed_over and record.regions_contacted == ["eastus"]
    assert record.request_count == result.diagnostics.request_count == 2
    assert record.request_charge == 1 and record.attempts_omitted == 0
    initial, retry = record.attempts
    assert "region=eastus kind=initial status=429" in initial
    assert "start_offset_ms=0 " in initial
    assert "start_offset_ms=-" not in retry
    assert "region=eastus kind=operation_retry status=200" in retry
    assert "duration_ms=" in retry and "ru=1" in retry
    assert "private-" not in caplog.text and "inmem.emulator.local" not in caplog.text
    assert "https://" not in caplog.text and KEY not in caplog.text


def test_start_up_failure_logs_attempt_for_first_operation(monkeypatch, caplog):
    monkeypatch.setenv("COSMOS_ENABLE_FAULT_INJECTION", "1")
    rule = {"id": "account-lookup", "operation_type": "MetadataReadDatabaseAccount", "status_code": 503}
    caplog.set_level(logging.INFO, logger="azure.cosmos")
    with CosmosClient(ENDPOINT, credential=KEY, runtime=create_runtime(), _fault_injection_rules=[rule]) as client:
        with pytest.raises(CosmosHttpResponseError) as caught:
            client.create_database("db", enable_diagnostics_logging=True)
        # The client never finished starting, so the failure came from the account lookup.
        assert client.client_connection.item_client._handle is None
    assert caught.value.status_code == 503
    record, = caplog.records
    assert record.levelno == logging.ERROR and record.operation_type == "create_database"
    assert record.status_code == 503 and record.request_count == 1 and not record.detail_incomplete
    attempt, = record.attempts
    assert "kind=initial status=503" in attempt


@pytest.mark.parametrize("fault, error", [
    ({"error_type": "ConnectionError"}, ServiceRequestError),
    ({"error_type": "ResponseTimeout"}, ServiceResponseError),
    ({"delay_ms": 3000}, CosmosClientTimeoutError),
], ids=["connection-error", "response-timeout", "client-timeout"])
def test_failed_read_without_response_logs_attempts(monkeypatch, caplog, fault, error):
    monkeypatch.setenv("COSMOS_ENABLE_FAULT_INJECTION", "1")
    rule = {"id": "read-fault", "operation_type": "ReadItem", "container_id": "orders", **fault}
    caplog.set_level(logging.INFO, logger="azure.cosmos")
    with CosmosClient(ENDPOINT, credential=KEY, runtime=create_runtime(), _fault_injection_rules=[rule]) as client:
        container = client.create_database("db").create_container("orders", PartitionKey(path="/pk"))
        container.create_item({"id": "1", "pk": "a"})
        with pytest.raises(error) as caught:
            container.read_item("1", "a", timeout=1, enable_diagnostics_logging=True)
    record, = caplog.records
    assert record.levelno == logging.ERROR and record.error_type == error.__name__
    assert record.status_code is None and not record.detail_incomplete
    assert record.request_count == caught.value.diagnostics.request_count == len(record.attempts)
    assert record.regions_contacted == ["eastus"]
    assert "region=eastus kind=initial" in record.attempts[0]


def test_database_lifecycle(client):
    client.create_database("db1")
    assert client.get_database_client("db1").read()["id"] == "db1"
    with pytest.raises(CosmosResourceExistsError):
        client.create_database("db1")
    assert client.create_database_if_not_exists("db1").id == "db1"
    client.create_database("db2")
    assert sorted(d["id"] for d in client.list_databases()) == ["db1", "db2"]
    found = client.query_databases("SELECT * FROM r WHERE r.id = @id", parameters=[{"name": "@id", "value": "db2"}])
    assert [d["id"] for d in found] == ["db2"]

    client.delete_database("db1")
    with pytest.raises(CosmosResourceNotFoundError):
        client.get_database_client("db1").read()
    assert [d["id"] for d in client.list_databases()] == ["db2"]


def test_container_lifecycle(client):
    database = client.create_database("db")
    database.create_container("c1", PartitionKey(path="/pk"))
    properties = database.get_container_client("c1").read()
    assert properties["id"] == "c1"
    assert properties["partitionKey"]["paths"] == ["/pk"]
    with pytest.raises(CosmosResourceExistsError):
        database.create_container("c1", PartitionKey(path="/pk"))
    assert database.create_container_if_not_exists("c1", PartitionKey(path="/pk")).id == "c1"
    database.create_container("c2", PartitionKey(path="/pk"))
    assert sorted(c["id"] for c in database.list_containers()) == ["c1", "c2"]
    found = database.query_containers("SELECT * FROM r WHERE r.id = @id", parameters=[{"name": "@id", "value": "c2"}])
    assert [c["id"] for c in found] == ["c2"]

    database.delete_container("c1")
    with pytest.raises(CosmosResourceNotFoundError):
        database.get_container_client("c1").read()
    assert [c["id"] for c in database.list_containers()] == ["c2"]


@write_response_modes
def test_item_crud(container, call_options, body, patch_body):
    created = container.create_item({"id": "1", "pk": "a", "total": 10}, **call_options)
    assert created.get_response_headers()["etag"]
    assert created["total"] == 10 if body else created == {}
    with pytest.raises(CosmosResourceExistsError):
        container.create_item({"id": "1", "pk": "a", "total": 99})
    assert container.read_item("1", partition_key="a")["total"] == 10

    replaced = container.replace_item("1", {"id": "1", "pk": "a", "total": 11}, **call_options)
    upserted = container.upsert_item({"id": "1", "pk": "a", "total": 12}, **call_options)
    inserted = container.upsert_item({"id": "2", "pk": "a", "total": 5}, **call_options)
    for result, total in ((replaced, 11), (upserted, 12), (inserted, 5)):
        assert result.get_response_headers()["etag"]
        assert result["total"] == total if body else result == {}
    patched = container.patch_item(
        "1", partition_key="a", patch_operations=[{"op": "incr", "path": "/total", "value": 3}], **call_options
    )
    assert patched.get_response_headers()["etag"]
    assert patched["total"] == 15 if patch_body else patched == {}
    assert container.read_item("1", "a")["total"] == 15
    server_patch = container.patch_item("1", "a", [{"op": "set", "path": "/total", "value": 20}],
                                        patch_strategy="ServerSide", **call_options)
    assert server_patch["total"] == 20 if patch_body else server_patch == {}

    container.delete_item("1", partition_key="a")
    with pytest.raises(CosmosResourceNotFoundError):
        container.read_item("1", partition_key="a")
    with pytest.raises(CosmosResourceNotFoundError):
        container.delete_item("1", partition_key="a")


def test_same_id_in_different_partitions_are_separate_items(container):
    container.create_item({"id": "1", "pk": "a", "total": 1})
    container.create_item({"id": "1", "pk": "b", "total": 2})
    assert container.read_item("1", partition_key="a")["total"] == 1
    assert container.read_item("1", partition_key="b")["total"] == 2


def test_replace_with_stale_etag_fails(container):
    etag = container.create_item({"id": "1", "pk": "a", "total": 1}).get_response_headers()["etag"]
    container.replace_item("1", {"id": "1", "pk": "a", "total": 2})
    with pytest.raises(CosmosAccessConditionFailedError):
        container.replace_item(
            "1", {"id": "1", "pk": "a", "total": 3}, etag=etag, match_condition=MatchConditions.IfNotModified
        )
    assert container.read_item("1", partition_key="a")["total"] == 2


def test_queries(container):
    _seed(container)
    in_partition = container.query_items(
        "SELECT * FROM c WHERE c.total > @min", parameters=[{"name": "@min", "value": 10}], partition_key="a"
    )
    assert [d["id"] for d in in_partition] == ["2"]
    everything = container.query_items("SELECT * FROM c")
    assert sorted(d["id"] for d in everything) == ["1", "2", "3"]
    totals = container.query_items("SELECT VALUE c.total FROM c", partition_key="a")
    assert sorted(totals) == [10, 20]


@pytest.mark.parametrize("strategy,tracked", [("ServerSide", False), ("ClientSide", True), ("Auto", True)])
def test_patch_strategy_controls_increment(container, strategy, tracked):
    container.create_item({"id": "1", "pk": "a", "total": 0})
    container.patch_item("1", "a", [{"op": "incr", "path": "/total", "value": 1}], patch_strategy=strategy)
    stored = container.read_item("1", "a")
    assert stored["total"] == 1
    assert ("_azsdkPatchTracking" in stored) == tracked


@pytest.mark.parametrize("caller_id", [False, True])
def test_retry_increment_after_losing_committed_response(container, monkeypatch, caller_id):
    container.create_item({"id": "1", "pk": "a", "total": 10})
    increment = [{"op": "incr", "path": "/total", "value": 1}]
    supplied = uuid4() if caller_id else None
    patch = _rust.patch_item

    def lose_acknowledgment(*args, **kwargs):
        # Commit in the emulator, but deliver only a driver timeout and its tracking ID to the SDK.
        *_, tracking_id = patch(*args, **kwargs)
        error = TimeoutError("Patch acknowledgment lost")
        error.patch_tracking_id = tracking_id
        raise error

    with monkeypatch.context() as scoped:
        scoped.setattr(_rust, "patch_item", lose_acknowledgment)
        with pytest.raises(CosmosClientTimeoutError) as lost:
            container.patch_item("1", "a", increment, patch_tracking_id=supplied, timeout=10)
    effective = lost.value.patch_tracking_id
    assert effective and (not caller_id or effective == str(supplied))
    assert container.read_item("1", "a")["total"] == 11
    replay = container.patch_item("1", "a", increment, patch_tracking_id=effective, no_response=True)
    assert replay == {} and replay.patch_tracking_id == effective
    assert container.read_item("1", "a")["total"] == 11
    assert container.patch_item("1", "a", increment, patch_tracking_id=uuid4())["total"] == 12


def test_filtered_increment_defaults_to_service_but_respects_explicit_auto(container):
    container.create_item({"id": "1", "pk": "a", "total": 0})
    operations = [{"op": "incr", "path": "/total", "value": 1}]
    predicate = "from c where c.total = 0"
    with pytest.raises(CosmosHttpResponseError, match="server-side"):
        container.patch_item("1", "a", operations, filter_predicate=predicate, patch_strategy="Auto")
    assert container.patch_item("1", "a", operations, filter_predicate=predicate)["total"] == 1


def test_patch_operations(container):
    container.create_item({"id": "1", "pk": "a", "total": 10, "old": 1, "tags": ["x"], "from": "m"})
    patched = container.patch_item(
        "1",
        partition_key="a",
        patch_operations=[
            {"op": "add", "path": "/added", "value": True},
            {"op": "set", "path": "/total", "value": 20},
            {"op": "replace", "path": "/tags/0", "value": "y"},
            {"op": "remove", "path": "/old"},
            {"op": "move", "from": "/from", "path": "/to"},
        ],
    )
    assert patched["added"] is True and patched["total"] == 20 and patched["tags"] == ["y"]
    assert "old" not in patched and "from" not in patched and patched["to"] == "m"

    with pytest.raises(CosmosAccessConditionFailedError):
        container.patch_item(
            "1",
            partition_key="a",
            patch_operations=[{"op": "set", "path": "/total", "value": 0}],
            filter_predicate="from c where c.total = 999",
        )
    assert container.read_item("1", partition_key="a")["total"] == 20
    matched = container.patch_item(
        "1",
        partition_key="a",
        patch_operations=[{"op": "set", "path": "/total", "value": 30}],
        filter_predicate="from c where c.total = 20",
    )
    assert matched["total"] == 30


@batch_response_modes
def test_mixed_batch_content(container, call_options, write_body):
    item = {"id": "1", "pk": "a", "total": 10}
    results = container.execute_item_batch(
        [("create", (item,)), ("read", ("1",)), ("delete", ("1",))], "a", **call_options)
    assert [row["statusCode"] for row in results] == [201, 200, 204]
    assert results[0]["resourceBody"]["total"] == 10 if write_body else not results[0].get("resourceBody")
    assert results[1]["resourceBody"]["total"] == 10
    assert not results[2].get("resourceBody")
    assert results.get_response_headers()["x-ms-request-charge"]


def test_transactional_batch(container):
    container.create_item({"id": "1", "pk": "a", "total": 1})
    results = container.execute_item_batch(
        [
            ("create", ({"id": "2", "pk": "a", "total": 2},)),
            ("upsert", ({"id": "1", "pk": "a", "total": 10},)),
            ("read", ("1",)),
        ],
        partition_key="a",
    )
    assert [r["statusCode"] for r in results] == [201, 200, 200]
    assert results[2]["resourceBody"]["total"] == 10

    # The duplicate create fails, so the whole batch is rolled back.
    with pytest.raises(CosmosBatchOperationError) as error:
        container.execute_item_batch(
            [("create", ({"id": "3", "pk": "a"},)), ("create", ({"id": "2", "pk": "a"},))],
            partition_key="a",
        )
    assert error.value.error_index == 1
    with pytest.raises(CosmosResourceNotFoundError):
        container.read_item("3", partition_key="a")


def test_read_items(container):
    _seed(container)
    container.create_item({"id": "1", "pk": "b"})
    found = container.read_items([("1", "a"), ("1", "b"), ("missing", "a"), ("2", "b"), ("1", "a")])
    assert sorted((d["id"], d["pk"]) for d in found) == [("1", "a"), ("1", "b")]


def test_query_pages_and_continuation(container):
    for i in range(5):
        container.create_item({"id": str(i), "pk": "a"})
    query = "SELECT * FROM c ORDER BY c.id"
    pages = container.query_items(query, partition_key="a", max_item_count=2).by_page()
    assert [d["id"] for d in next(pages)] == ["0", "1"]
    token = pages.continuation_token
    assert token

    resumed = container.query_items(query, partition_key="a", max_item_count=2).by_page(token)
    assert [[d["id"] for d in page] for page in resumed] == [["2", "3"], ["4"]]


def test_cross_partition_query_operators(container):
    for i in range(6):
        container.create_item({"id": str(i), "pk": "a" if i < 3 else "b", "n": i})
    ordered = container.query_items("SELECT * FROM c ORDER BY c.n DESC")
    assert [d["n"] for d in ordered] == [5, 4, 3, 2, 1, 0]
    count = container.query_items("SELECT VALUE COUNT(1) FROM c")
    assert list(count) == [6]
    window = container.query_items("SELECT * FROM c ORDER BY c.n OFFSET 1 LIMIT 2")
    assert [d["n"] for d in window] == [1, 2]


def test_buffered_query_window_counts_skipped_rows_and_is_per_call(container):
    _seed(container)
    sql = "SELECT DISTINCT VALUE c.id FROM c OFFSET 1 LIMIT 2"
    with pytest.raises(ValueError, match="ClientBufferedQueryRequiresFiniteWindow"):
        list(container.query_items(sql, max_buffered_query_window=2))
    assert len(list(container.query_items(sql, max_buffered_query_window=3))) == 2
    with pytest.raises(ValueError, match="ClientBufferedQueryRequiresFiniteWindow"):
        list(container.query_items(sql, max_buffered_query_window=0))
    assert len(list(container.query_items(sql))) == 2


def test_replace_container(client):
    database = client.create_database("db")
    container = database.create_container("c", PartitionKey(path="/pk"))
    assert "defaultTtl" not in container.read()
    database.replace_container(container, PartitionKey(path="/pk"), default_ttl=100)
    assert container.read()["defaultTtl"] == 100


def test_delete_all_items_by_partition_key(container):
    _seed(container)
    container.delete_all_items_by_partition_key("a")
    assert [d["id"] for d in container.query_items("SELECT * FROM c")] == ["3"]


@pytest.mark.parametrize("by_page", [False, True])
@pytest.mark.parametrize("mode", ["LatestVersion", "AllVersionsAndDeletes"])
@pytest.mark.parametrize("key", [None, False, 0, "", "earlier-etag", "python-wrapper"])
def test_change_feed_rejects_non_driver_bookmarks(container, by_page, mode, key):
    token = base64.b64encode(json.dumps({
        "v": "v2", "containerRid": "rid", "mode": mode, "startFrom": {"Type": "Now"},
        "continuation": {"v": "v2", "rid": "rid", "PK": key, "continuation": [{
            "token": '"1"', "range": {"min": "", "max": "FF", "isMinInclusive": True, "isMaxInclusive": False},
        }]},
    }).encode()).decode()
    if key == "earlier-etag":
        token = '"42"'
    elif key == "python-wrapper":
        token = "cf1." + token
    with pytest.raises(ValueError, match="Use a token returned by the change feed"):
        pager = container.query_items_change_feed(mode=mode, partition_key=key, continuation=None if by_page else token)
        next(pager.by_page(token if by_page else None))


@pytest.mark.parametrize("mode", ["LatestVersion", "AllVersionsAndDeletes"])
def test_change_feed_bookmark_stays_at_the_page_where_it_was_saved(container, mode):
    def ids(page):
        return [row["current"]["id"] for row in page]

    scope = {"mode": mode, "partition_key": "a"}
    feed = container.query_items_change_feed(**scope)
    pages = feed.by_page()
    assert not list(next(pages))
    empty = pages.continuation_token
    container.create_item({"id": "1", "pk": "a"})
    assert ids(next(pages)) == ["1"]
    first = pages.continuation_token
    container.create_item({"id": "2", "pk": "a"})
    assert ids(next(pages)) == ["2"]
    second = pages.continuation_token
    assert second == feed.get_response_headers()["x-ms-continuation"]
    assert len({empty, first, second}) == 3
    assert ids(next(container.query_items_change_feed(**scope, continuation=first).by_page())) == ["2"]
    assert ids(next(container.query_items_change_feed(**scope).by_page(second))) == []
    with pytest.raises(CosmosHttpResponseError):
        next(container.query_items_change_feed(**scope, continuation=first + "!!!!").by_page())


def test_change_feed_polls_across_partitions_after_empty_page(container):
    ranges = list(container.read_feed_ranges())
    assert len(ranges) > 1
    with pytest.raises(CosmosHttpResponseError, match="max_fan_out") as error:
        next(container.query_items_change_feed(max_fan_out=1).by_page())
    assert error.value.status_code == 400
    pages = container.query_items_change_feed(start_time="Beginning").by_page()
    assert list(next(pages)) == []
    container.create_item({"id": "42", "pk": "a"})
    assert [item["current"]["id"] for _ in ranges for item in next(pages)] == ["42"]
    assert [row["current"]["id"] for row in container.query_items_change_feed(start_time="Beginning")] == ["42"]


def test_change_feed_bookmark_cannot_skip_changes_on_another_key(container):
    for item_id in ["b1", "a1", "b2"]:
        container.create_item({"id": item_id, "pk": item_id[0]})
    pages = container.query_items_change_feed(start_time="Beginning", partition_key="a").by_page()
    assert [row["current"]["id"] for row in next(pages)] == ["a1"]
    token = pages.continuation_token
    with pytest.raises(ValueError, match="scope"):
        container.query_items_change_feed(continuation=token, partition_key="b")
    container.create_item({"id": "a2", "pk": "a"})
    assert [row["current"]["id"] for row in container.query_items_change_feed(continuation=token)] == ["a2"]


def test_change_feed_for_partition_key(container):
    _seed(container)
    pages = container.query_items_change_feed(partition_key="a", start_time="Beginning").by_page()
    changes = list(next(pages))
    assert sorted(change["current"]["id"] for change in changes) == ["1", "2"]
    assert all("crts" in change["metadata"] for change in changes)
    assert list(next(pages)) == []
    token = pages.continuation_token

    container.create_item({"id": "4", "pk": "a"})
    container.create_item({"id": "5", "pk": "b"})
    assert [d["current"]["id"] for d in next(pages)] == ["4"]
    newer = container.query_items_change_feed(partition_key="a", continuation=token)
    assert [d["current"]["id"] for d in newer] == ["4"]


def test_feed_ranges(container):
    _seed(container)
    ranges = list(container.read_feed_ranges())
    assert ranges
    per_range = [d["id"] for r in ranges for d in container.query_items("SELECT * FROM c", feed_range=r)]
    assert sorted(per_range) == ["1", "2", "3"]


def test_hierarchical_partition_key(client):
    database = client.create_database("db")
    container = database.create_container("c", PartitionKey(path=["/tenant", "/user"], kind="MultiHash"))
    container.create_item({"id": "1", "tenant": "t1", "user": "u1"})
    container.create_item({"id": "2", "tenant": "t1", "user": "u2"})
    container.create_item({"id": "3", "tenant": "t2", "user": "u1"})
    assert container.read_item("1", partition_key=["t1", "u1"])["user"] == "u1"
    # A prefix of the key selects every item under that tenant.
    tenant = container.query_items("SELECT * FROM c", partition_key=["t1"])
    assert sorted(d["id"] for d in tenant) == ["1", "2"]
    for key, expected in [(["t1"], ["1", "2"]), (["t1", "u1"], ["1"])]:
        feed_range = container.feed_range_from_partition_key(key)
        items = container.query_items("SELECT * FROM c", feed_range=feed_range)
        assert sorted(item["id"] for item in items) == expected
