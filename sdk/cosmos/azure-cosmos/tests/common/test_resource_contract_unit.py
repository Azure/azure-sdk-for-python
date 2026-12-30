# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Offline database, container, throughput and metadata feed contracts."""

import asyncio
import json
import sys
import time
import warnings
from collections import UserDict
from threading import Event
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from azure.core import MatchConditions
from azure.core.exceptions import AzureError, DecodeError, ServiceRequestError, ServiceResponseError
from azure.core.polling import AsyncLROPoller, LROPoller
from azure.cosmos import PartitionKey, ThroughputProperties
from azure.cosmos._backend.request_settings import _request_settings_schema
from azure.cosmos._diagnostic_logging import DiagnosticLogging
from azure.cosmos.documents import ConnectionPolicy
from azure.cosmos.exceptions import CosmosClientTimeoutError, CosmosHttpResponseError, CosmosResourceNotFoundError
from azure.cosmos.http_constants import SubStatusCodes
import _item_feed_fixture
from _resource_fixture import CONTAINER, DATABASE, OFFER, ResourceCase

recording = _item_feed_fixture.recording


recording = _item_feed_fixture.recording


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def case(request):
    return ResourceCase(request.param)


@pytest.mark.parametrize("option", ["session_token", "no_response", "retry_write", "unknown_option"])
def test_management_operations_reject_unsupported_keywords_before_dispatch(case, option):
    client, db, container = case.client, case.database, case.container
    definition = (container.id, PartitionKey("/pk"))
    for operation, args in (
        (client.create_database, (db.id,)),
        (db.read, ()), (client.delete_database, (db.id,)),
        (client.list_databases, ()), (client.query_databases, ("SELECT * FROM c",)),
        (db.create_container, definition),
        (container.read, ()), (db.replace_container, definition), (db.delete_container, (container.id,)),
        (db.list_containers, ()), (db.query_containers, ("SELECT * FROM c",)),
        (db.get_throughput, ()), (db.begin_replace_throughput, (800,)),
        (container.get_throughput, ()), (container.begin_replace_throughput, (800,)),
    ):
        with pytest.raises(TypeError, match=option):
            case.call(operation(*args, **{option: None}))
    assert not case.requests


def test_container_operations_reject_explicit_rid_before_dispatch(case):
    headers = {"X-Ms-Cosmos-Intended-Collection-Rid": "AQAAAAIAAAA="}
    for operation, args, suggests_etag in (
        (case.container.read, (), False),
        (case.database.replace_container, (case.container.id, PartitionKey("/pk")), True),
        (case.database.delete_container, (case.container.id,), True),
    ):
        with pytest.raises(TypeError, match="x-ms-cosmos-intended-collection-rid is not supported") as caught:
            case.call(operation(*args, initial_headers=headers))
        assert ("MatchConditions.IfNotModified" in str(caught.value)) is suggests_etag
    assert not case.requests


@pytest.mark.parametrize("cached", [False, True], ids=["new-client", "container-already-read"])
def test_throughput_calls_reject_explicit_rid_before_dispatch(case, cached):
    """The result is the same whether or not the client has already read the container."""
    if cached:
        case.reply(CONTAINER)
        case.call(case.container.read())
    sent = len(case.requests)
    headers = {"X-Ms-Cosmos-Intended-Collection-Rid": "AQAAAAIAAAA="}
    for operation, args in ((case.container.get_throughput, ()), (case.container.begin_replace_throughput, (800,))):
        with pytest.raises(TypeError, match="x-ms-cosmos-intended-collection-rid is not supported"):
            case.call(operation(*args, initial_headers=headers))
    assert len(case.requests) == sent


@pytest.mark.parametrize("kind", ["database", "container"])
def test_invalid_resource_id_identifies_character_before_create(case, kind):
    with pytest.raises(ValueError, match=rf"The {kind} ID is not valid because it contains '/'"):
        if kind == "database":
            case.call(case.client.create_database("sales/"))
        else:
            case.call(case.database.create_container("orders/", PartitionKey("/pk")))
    assert not case.requests


@pytest.mark.parametrize("kind", ["database", "container"])
def test_create_sends_ru_per_minute_settings(case, kind):
    case.reply(DATABASE if kind == "database" else CONTAINER, status=201)
    options = {"offer_enable_ru_per_minute_throughput": True, "disable_ru_per_minute_usage": False}
    if kind == "database":
        case.call(case.client.create_database(DATABASE["id"], **options))
    else:
        case.call(case.database.create_container(CONTAINER["id"], PartitionKey("/pk"), **options))
    (create, _), = case.requests
    assert create.settings.resource.enable_ru_per_minute is True
    assert create.settings.resource.disable_ru_per_minute is False


def test_create_read_and_delete_database(case):
    case.reply(DATABASE, status=201)
    proxy, properties = case.call(case.client.create_database(
        DATABASE["id"], return_properties=True, offer_throughput=800,
    ))
    assert proxy.id == DATABASE["id"] and properties == DATABASE
    assert properties.get_response_headers()["etag"] == '"v1"'
    assert json.loads(case.requests[0][0].body_bytes) == {"id": DATABASE["id"]}
    case.reply(DATABASE)
    assert case.call(proxy.read()) == DATABASE
    case.reply(status=204, headers={"x-ms-activity-id": "deleted"})
    deleted = case.call(case.client.delete_database(proxy))
    assert deleted == {} and deleted.get_response_headers()["x-ms-activity-id"] == "deleted"
    assert case.operations == ["create_database", "read_database", "delete_database"]
    assert all(request.target_id == DATABASE["id"] for request, _ in case.requests[1:])


def test_database_read_keeps_malformed_response(case):
    case.replies.append((200, 0, {"x-ms-request-charge": "1.25"}, b'{"id":', None))
    with pytest.raises(DecodeError) as caught:
        case.call(case.database.read())
    assert caught.value.response.headers["x-ms-request-charge"] == "1.25"
    assert isinstance(caught.value.__cause__, json.JSONDecodeError)


def test_container_crud_preserves_payload_and_properties(case):
    case.reply(CONTAINER, status=201)
    proxy = case.call(case.database.create_container(CONTAINER["id"], partition_key=PartitionKey("/pk")))
    request = case.requests[-1][0]
    assert request.container_link == f"dbs/{case.database.id}"
    assert request.target_id is None
    create = json.loads(request.body_bytes)
    assert create["id"] == proxy.id and create["partitionKey"]["paths"] == ["/pk"]
    case.reply(CONTAINER)
    assert case.call(proxy.read()) == CONTAINER
    replaced = {**CONTAINER, "defaultTtl": 60}
    case.reply(replaced)
    _, properties = case.call(case.database.replace_container(
        proxy, PartitionKey("/pk"), default_ttl=60, return_properties=True,
    ))
    assert properties == replaced and json.loads(case.requests[-1][0].body_bytes)["defaultTtl"] == 60
    case.reply(status=204, headers={"x-ms-activity-id": "deleted"})
    deleted = case.call(case.database.delete_container(proxy))
    assert deleted == {} and deleted.get_response_headers()["x-ms-activity-id"] == "deleted"
    assert case.operations == ["create_container", "read_container", "replace_container", "delete_container"]


@pytest.mark.parametrize("operation", ["create_container", "read", "replace_container"])
def test_changing_returned_properties_does_not_change_cached_partition_key(case, operation):
    """Editing the properties a call returns must not change the partition key paths the client has saved."""
    case.reply(json.loads(json.dumps(CONTAINER)), status=201 if operation == "create_container" else 200)
    if operation == "read":
        properties = case.call(case.container.read())
    else:
        _, properties = case.call(getattr(case.database, operation)(
            CONTAINER["id"], PartitionKey("/pk"), return_properties=True,
        ))
    properties["partitionKey"]["paths"].append("/other")
    properties["partitionKey"]["kind"] = "MultiHash"
    cached = case.connection._container_properties_cache[case.container.container_link]["partitionKey"]
    assert cached == {"paths": ["/pk"], "kind": "Hash", "version": 2}


@pytest.mark.parametrize("initial", [{}, {"x-ms-cosmos-throughput-bucket": "3"}])
def test_zero_throughput_bucket_overrides_client_default_and_initial_header(case, initial):
    header = "x-ms-cosmos-throughput-bucket"
    case.connection.default_headers[header] = 7
    case.reply(CONTAINER)
    case.call(case.container.read(throughput_bucket=0, initial_headers=initial))
    (prepared, _), = case.requests
    assert prepared.settings.throughput_bucket == 0
    assert header not in prepared.headers


def test_replace_container_preserves_system_partition_key_from_read(case):
    key = {"paths": ["/_partitionKey"], "kind": "Hash", "systemKey": True}
    case.reply({**CONTAINER, "partitionKey": key})
    properties = case.call(case.container.read())
    case.reply({**CONTAINER, "partitionKey": key, "defaultTtl": 60})
    case.call(case.database.replace_container(case.container, properties["partitionKey"], default_ttl=60))
    assert json.loads(case.requests[-1][0].body_bytes)["partitionKey"] == key


@pytest.mark.parametrize("method", ["create_container", "replace_container"])
@pytest.mark.parametrize("partition_key,error,message", [
    (None, TypeError, "partition_key cannot be None"),
    ("/customerId", TypeError, "partition_key must be a PartitionKey object"),
    (["/customerId"], TypeError, "partition_key must be a PartitionKey object"),
    ({"kind": "Hash"}, ValueError, "partition_key must list at least one path"),
    ({"paths": "/customerId"}, ValueError, "partition_key must list at least one path"),
    ({"paths": []}, ValueError, "partition_key must list at least one path"),
], ids=["none", "string", "list", "no-paths", "string-paths", "empty-paths"])
def test_invalid_partition_key_is_rejected_before_any_request(case, method, partition_key, error, message):
    with pytest.raises(error, match=message) as caught:
        case.call(getattr(case.database, method)("orders", partition_key=partition_key))
    assert 'PartitionKey(path="/customerId")' in str(caught.value)
    assert not case.requests


def test_create_container_accepts_paths_given_as_tuple(case):
    paths = ("/customerId", "/branchId")
    case.reply({**CONTAINER, "partitionKey": PartitionKey(list(paths))}, status=201)
    proxy = case.call(case.database.create_container("orders", PartitionKey(paths)))
    assert proxy.id == "orders"
    assert case.operations == ["create_container"]


def _advance_on_setup(case, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])
    acquired = case.backend._acquire.return_value

    def acquire(*args):
        now[0] += 1
        return acquired

    case.backend._acquire.side_effect = acquire


@pytest.mark.parametrize("operation", ["create_database", "read_database"])
def test_management_timeout_includes_copying_options(case, monkeypatch, operation):
    now = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])

    class SlowHeaders(dict):
        def items(self):
            now[0] += 3
            return super().items()

    options = {"timeout": 1, "initial_headers": SlowHeaders({"x-custom": "value"})}
    case.reply(DATABASE)
    with pytest.raises(CosmosClientTimeoutError):
        case.call(case.client.create_database("sales", **options) if operation == "create_database"
                  else case.database.read(**options))
    assert not case.requests


def _delay_reply(case, operation, monkeypatch):
    binding, _ = case.backend._acquire.return_value
    send = getattr(binding, operation + ("_async" if case.asynchronous else ""))

    def reply_after_deadline(*args, **kwargs):
        response = case._dispatch(*args, **kwargs)
        monkeypatch.setattr("azure.cosmos._backend.item_client.time", SimpleNamespace(monotonic=lambda: float("inf")))
        return response

    send.side_effect = reply_after_deadline


@pytest.mark.parametrize("operation, args, status, body", [
    ("create_database", (DATABASE["id"],), 201, DATABASE),
    ("delete_database", (DATABASE["id"],), 204, None),
    ("create_container", (CONTAINER["id"], PartitionKey("/pk")), 201, CONTAINER),
    ("replace_container", (CONTAINER["id"], PartitionKey("/pk")), 200, CONTAINER),
    ("delete_container", (CONTAINER["id"],), 204, None),
])
def test_acknowledged_resource_write_returns_result_after_the_time_limit(
    case, monkeypatch, operation, args, status, body
):
    _delay_reply(case, operation, monkeypatch)
    case.reply(body, status=status)
    write = getattr(case.client if operation.endswith("_database") else case.database, operation)
    if body is None:
        result = case.call(write(*args, timeout=1))
        assert result == {}
    else:
        _, result = case.call(write(*args, return_properties=True, timeout=1))
        assert result == body
    assert result.get_response_headers()["etag"] == '"v1"'
    assert case.operations == [operation]
    assert 0 < case.requests[0][1] <= 1


@pytest.mark.parametrize("kind", ["database", "container"])
def test_acknowledged_throughput_replacement_returns_result_after_the_time_limit(case, monkeypatch, kind):
    _delay_reply(case, "replace_throughput", monkeypatch)
    proxy, props = (case.database, DATABASE) if kind == "database" else (case.container, CONTAINER)
    case.reply(props)
    case.reply({"Offers": [OFFER]})
    case.reply({**OFFER, "content": {"offerThroughput": 1200}})
    poller = case.call(proxy.begin_replace_throughput(1200, timeout=1))
    result = case.call(poller.result())
    assert result.offer_throughput == 1200
    assert result.get_response_headers()["etag"] == '"v1"'
    assert case.operations == ["read_" + kind, "get_throughput", "replace_throughput"]


def test_resource_write_without_acknowledgment_preserves_timeout(case):
    binding, _ = case.backend._acquire.return_value
    send = binding.create_database_async if case.asynchronous else binding.create_database
    send.side_effect = TimeoutError("no reply")
    with pytest.raises(CosmosClientTimeoutError) as caught:
        case.call(case.client.create_database(DATABASE["id"], timeout=1))
    assert caught.value.__cause__ is send.side_effect
    send.assert_called_once()


def test_resource_read_after_the_time_limit_still_times_out(case, monkeypatch):
    _delay_reply(case, "read_database", monkeypatch)
    case.reply(DATABASE)
    with pytest.raises(CosmosClientTimeoutError):
        case.call(case.database.read(timeout=1))


def test_explicit_none_uses_client_timeout(case, monkeypatch):
    case = ResourceCase(case.asynchronous, timeout=5)
    _advance_on_setup(case, monkeypatch)
    case.reply(DATABASE)
    case.call(case.database.read(timeout=None))
    (prepared, remaining), = case.requests
    assert prepared.settings.timeout_seconds == 5 and remaining == 4


@pytest.mark.parametrize("operation", ["create_container", "replace_container"])
def test_gsi_source_lookup_and_write_share_deadline(case, operation, monkeypatch):
    _advance_on_setup(case, monkeypatch)
    case.reply(CONTAINER)
    case.reply({**CONTAINER, "id": "index"})
    gsi = {"sourceCollectionId": CONTAINER["id"]}
    proxy = case.call(getattr(case.database, operation)(
        "index", PartitionKey("/pk"), global_secondary_index=gsi, timeout=5,
    ))
    assert proxy.id == "index"
    assert case.operations == ["read_container", operation]
    assert [remaining for _, remaining in case.requests] == [4, 3]
    definition = json.loads(case.requests[1][0].body_bytes)["globalSecondaryIndexDefinition"]
    assert definition["sourceCollectionRid"] == CONTAINER["_rid"]
    assert "sourceCollectionRid" not in gsi


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("defaults", [{}, {"priority": "Low", "throughput_bucket": 7}], ids=["call", "client"])
async def test_container_read_sends_throughput_controls_on_classic_gateway(asynchronous, defaults):
    from _failover_test_gateway import failover_gateway
    from azure.cosmos import CosmosClient
    from azure.cosmos.aio import CosmosClient as AsyncClient

    headers = []
    with failover_gateway(200, regions=("East US",), container_headers=headers,
                          fail_partition_ranges=True) as (options, _, _):
        client = (AsyncClient if asynchronous else CosmosClient)(**options, **defaults)
        if asynchronous:
            await client.__aenter__()
        try:
            container = client.get_database_client("db").get_container_client("coll")
            for settings in ({}, {"priority": "High"}, {"throughput_bucket": 0},
                             {"priority": "Low", "throughput_bucket": 7}):
                headers.clear()
                result = container.read(initial_headers={"x-test-read": "yes"}, **settings)
                assert (await result if asynchronous else result)["id"] == "coll"
                read, = [h for h in headers if h.get("x-test-read") == "yes"]
                expected = {**defaults, **settings}
                assert read.get("x-ms-cosmos-priority-level") == expected.get("priority")
                bucket = expected.get("throughput_bucket")
                assert read.get("x-ms-cosmos-throughput-bucket") == (None if bucket is None else str(bucket))
        finally:
            if asynchronous:
                await client.close()
            else:
                client.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("client_excluded,request_excluded,expected", [
    (["East US"], None, "West US"),
    (["East US"], ["West US"], "East US"),
    (["West US"], ["East US"], "West US"),
    (["East US"], [], "East US"),
    ([], ["East US"], "West US"),
])
async def test_container_read_uses_request_excluded_regions(asynchronous, client_excluded, request_excluded, expected):
    """Regions excluded on the request replace the client's list. They are not added to it."""
    from _failover_test_gateway import failover_gateway
    from azure.cosmos import CosmosClient
    from azure.cosmos.aio import CosmosClient as AsyncClient

    regions = []
    with failover_gateway(200, container_reads=regions) as (options, _, _):
        client = (AsyncClient if asynchronous else CosmosClient)(**options, excluded_locations=client_excluded)
        if asynchronous:
            await client.__aenter__()
        try:
            container = client.get_database_client("db").get_container_client("coll")
            settings = {} if request_excluded is None else {"excluded_locations": request_excluded}
            result = container.read(**settings)
            assert (await result if asynchronous else result)["id"] == "coll"
            assert regions and set(regions) == {expected}
        finally:
            if asynchronous:
                await client.close()
            else:
                client.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_container_read_excluded_regions_apply_to_one_call(asynchronous):
    """After a call that sets its own excluded regions, the next call uses the client's list again."""
    from _failover_test_gateway import failover_gateway
    from azure.cosmos import CosmosClient
    from azure.cosmos.aio import CosmosClient as AsyncClient

    regions = []
    with failover_gateway(200, container_reads=regions) as (options, _, _):
        client = (AsyncClient if asynchronous else CosmosClient)(**options, excluded_locations=["East US"])
        if asynchronous:
            await client.__aenter__()
        try:
            container = client.get_database_client("db").get_container_client("coll")
            for settings, expected in (({}, "West US"), ({"excluded_locations": ["West US"]}, "East US"),
                                       ({}, "West US")):
                regions.clear()
                result = container.read(**settings)
                assert (await result if asynchronous else result)["id"] == "coll"
                assert regions and set(regions) == {expected}
        finally:
            if asynchronous:
                await client.close()
            else:
                client.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("option,quota,statistics", [
    ("populate_quota_info", "True", None),
    ("populate_partition_key_range_statistics", None, "True"),
], ids=["quota-only", "statistics-only"])
async def test_container_read_sends_only_requested_metadata_header(asynchronous, option, quota, statistics):
    from _failover_test_gateway import failover_gateway
    from azure.cosmos import CosmosClient
    from azure.cosmos.aio import CosmosClient as AsyncClient

    headers = []
    with failover_gateway(200, regions=("East US",), container_headers=headers) as (options, _, _):
        client = (AsyncClient if asynchronous else CosmosClient)(**options)
        if asynchronous:
            await client.__aenter__()
        try:
            container = client.get_database_client("db").get_container_client("coll")
            result = container.read(initial_headers={"x-test-read": "yes"}, **{option: True})
            assert (await result if asynchronous else result)["id"] == "coll"
            read, = [h for h in headers if h.get("x-test-read") == "yes"]
            assert read.get("x-ms-documentdb-populatequotainfo") == quota
            assert read.get("x-ms-documentdb-populatepartitionstatistics") == statistics
        finally:
            if asynchronous:
                await client.close()
            else:
                client.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
async def test_container_read_reports_partition_merge_support(asynchronous):
    """The header is a number in which each bit is one feature. The lowest bit means partition merge."""
    from _failover_test_gateway import failover_gateway
    from azure.cosmos import CosmosClient
    from azure.cosmos.aio import CosmosClient as AsyncClient

    headers = []
    with failover_gateway(200, regions=("East US",), container_headers=headers) as (options, _, _):
        client = (AsyncClient if asynchronous else CosmosClient)(**options)
        if asynchronous:
            await client.__aenter__()
        try:
            result = client.get_database_client("db").get_container_client("coll").read()
            assert (await result if asynchronous else result)["id"] == "coll"
            assert headers
            assert all(int(sent["x-ms-cosmos-sdk-supportedcapabilities"]) & 1 for sent in headers)
        finally:
            if asynchronous:
                await client.close()
            else:
                client.close()


def test_container_read_rejects_result_after_refresh_exhausts_timeout(case, monkeypatch):
    now = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])

    def refresh(_link, _rid, options):
        now[0] = options["_resource_deadline"]
        return False

    if case.asynchronous:
        monkeypatch.setattr(case.backend, "refresh_recreated_container_async", AsyncMock(side_effect=refresh))
    else:
        monkeypatch.setattr(case.backend, "refresh_recreated_container", refresh)
    case.reply(CONTAINER)
    with pytest.raises(CosmosClientTimeoutError):
        case.call(case.container.read(timeout=5))


def test_not_modified_read_keeps_metadata_and_returns_empty_result(case):
    case.reply(CONTAINER)
    case.call(case.container.read())
    cache = case.connection._container_properties_cache
    before = cache[case.container.container_link].copy()
    case.reply(status=304)
    result = case.call(case.container.read(etag='"v1"', match_condition=MatchConditions.IfModified))
    assert result == {} and result.get_response_headers()["etag"] == '"v1"'
    assert cache[case.container.container_link] == before


def test_conditional_container_delete_preserves_etag_and_input_options(case):
    options = {"initialHeaders": {"x-trace": "from-caller"}}
    case.reply(status=204)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        case.call(case.database.delete_container(
            case.container, initial_headers=options["initialHeaders"], etag='"v1"', match_condition=MatchConditions.IfNotModified,
        ))
    (prepared, _), = case.requests
    assert prepared.settings.item.if_match == '"v1"'
    assert options == {"initialHeaders": {"x-trace": "from-caller"}}
    assert not [w for w in caught if issubclass(w.category, DeprecationWarning)]


def test_empty_container_create_reads_back_properties_without_resending_create_settings(case, monkeypatch):
    _advance_on_setup(case, monkeypatch)
    case.reply(status=201)
    case.reply(CONTAINER)
    _, props = case.call(case.database.create_container(
        CONTAINER["id"], PartitionKey("/pk"), return_properties=True, offer_throughput=800,
        timeout=5, initial_headers={"x-trace": "abcd"},
    ))
    assert props == CONTAINER and case.operations == ["create_container", "read_container"]
    create, read = case.requests
    assert [create[1], read[1]] == [4, 3]
    assert create[0].settings.resource.offer_throughput == 800
    assert read[0].settings.resource.offer_throughput is None
    assert [p.headers.get("x-trace") for p, _ in case.requests] == ["abcd", "abcd"]


@pytest.mark.parametrize("operation", ["read_database", "delete_database", "read_container", "create_container",
                                       "replace_container", "delete_container"])
@pytest.mark.parametrize("options,expected", [
    ({"timeout": 12}, 12),
])
def test_timeout_controls_request_and_remaining_deadline(case, operation, options, expected, monkeypatch):
    _advance_on_setup(case, monkeypatch)
    case.reply(DATABASE if operation.endswith("database") else CONTAINER,
               status=204 if operation.startswith("delete") else 200)
    if operation == "read_database":
        result = case.database.read(**options)
    elif operation == "read_container":
        result = case.container.read(**options)
    elif operation == "delete_database":
        result = case.client.delete_database(DATABASE["id"], **options)
    elif operation == "delete_container":
        result = case.database.delete_container(CONTAINER["id"], **options)
    else:
        result = getattr(case.database, operation)(CONTAINER["id"], PartitionKey("/pk"), **options)
    case.call(result)
    (prepared, remaining), = case.requests
    assert prepared.settings.timeout_seconds == expected
    assert remaining == expected - 1


@pytest.mark.parametrize("kind", ["databases", "containers"])
@pytest.mark.parametrize("query", [False, True], ids=["list", "query"])
def test_metadata_pagers_are_lazy_independent_and_resume_from_service_token(case, kind, query):
    owner = case.client if kind == "databases" else case.database
    field = "Databases" if kind == "databases" else "DocumentCollections"
    operation = ("query_" if query else "list_") + kind
    parameters = [{"name": "@id", "value": "a"}]
    args = {"query": "SELECT * FROM r WHERE r.id = @id", "parameters": parameters} if query else {}
    feed = getattr(owner, operation)(**args, max_item_count=1)
    first, second = feed.by_page(), feed.by_page(continuation_token="resume")
    assert not case.requests
    for pager, token, rows in [(first, "next", [{"id": "a"}]), (second, None, [{"id": "b"}]),
                               (first, None, [{"id": "c"}])]:
        case.reply({field: rows}, headers={"x-ms-continuation": token} if token else {})
        assert case.page(pager) == rows
        assert pager.continuation_token == token
    assert case.operations == [operation] * 3
    assert [p.settings.query.continuation for p, _ in case.requests] == [None, "resume", "next"]
    for prepared, _ in case.requests:
        assert prepared.settings.query.max_item_count == 1
        if query:
            assert json.loads(prepared.body_bytes) == args
        else:
            assert not prepared.body_bytes


def test_scalar_projection_and_returned_headers_cannot_overwrite_continuation(case):
    feed = case.database.query_containers(query="SELECT VALUE r.id FROM r")
    pages = feed.by_page()
    case.reply({"DocumentCollections": ["str", 2, None]}, headers={"x-ms-continuation": "next"})
    assert case.page(pages) == ["str", 2, None]
    headers = feed.get_response_headers()
    assert headers["x-ms-continuation"] == "next"
    headers.clear()
    case.connection.last_response_headers = {"x-ms-continuation": "not-the-service-token"}
    assert pages.continuation_token == "next"
    assert feed.get_response_headers()["x-ms-continuation"] == "next"
    case.reply({"DocumentCollections": []})
    with pytest.raises(StopAsyncIteration if case.asynchronous else StopIteration):
        case.page(pages)
    assert pages.continuation_token is None


def test_metadata_empty_page_with_same_token_stops_instead_of_looping(case):
    pages = case.database.list_containers().by_page(continuation_token="stuck")
    case.reply({"DocumentCollections": []}, headers={"x-ms-continuation": "stuck"})
    with pytest.raises(RuntimeError):
        case.page(pages)
    assert len(case.requests) == 1


@pytest.mark.parametrize("kind", ["databases", "containers"])
def test_metadata_page_timeout_excludes_pager_setup(case, monkeypatch, kind):
    now = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])

    class SlowHeaders(dict):
        def items(self):
            now[0] += 3
            return super().items()

    listing, field, row = ((case.client.list_databases, "Databases", DATABASE) if kind == "databases"
                           else (case.database.list_containers, "DocumentCollections", CONTAINER))
    pages = listing(timeout=1, initial_headers=SlowHeaders({"x-custom": "value"})).by_page()
    case.reply({field: [row]})
    assert case.page(pages) == [row]
    assert case.requests[0][1] == 1


@pytest.mark.parametrize("query", [None, "SELECT * FROM c"])
@pytest.mark.parametrize("options", [
    {"content_type": None},
    {"content_type": "text/plain"},
])
@pytest.mark.parametrize("kind", ["databases", "containers"])
def test_resource_query_rejects_content_type_before_iteration(case, query, options, kind):
    query_resources = case.client.query_databases if kind == "databases" else case.database.query_containers
    with pytest.raises(TypeError, match="content_type"):
        query_resources(query, **options)
    assert not case.requests


@pytest.mark.parametrize("option", ["availability_strategy", "availabilityStrategy"])
def test_metadata_feeds_reject_availability_strategy(case, option):
    for feed, args in ((case.client.query_databases, (None,)), (case.database.query_containers, ("SELECT * FROM c",)),
                       (case.client.list_databases, ()), (case.database.list_containers, ())):
        with pytest.raises(TypeError, match=option):
            feed(*args, **{option: None})
    case.backend._acquire.assert_not_called()


@pytest.mark.parametrize("value", [None, False, True, {"threshold_ms": 100}])
def test_database_read_rejects_availability_strategy(case, value):
    """A database read is never sent to a second region, so the option is refused instead of ignored."""
    with pytest.raises(TypeError, match="availability_strategy"):
        case.call(case.database.read(availability_strategy=value))
    assert not case.requests


@pytest.mark.parametrize("timeout,expected", [(0, 1), (0.25, 0.25)])
def test_resource_read_and_listing_keep_short_timeout(case, monkeypatch, timeout, expected):
    """A fraction of a second is used as given. Zero means one second."""
    monkeypatch.setattr(time, "monotonic", lambda: 100.0)
    case.reply(DATABASE)
    case.call(case.database.read(timeout=timeout))
    case.reply({"Databases": [DATABASE]})
    case.page(case.client.list_databases(timeout=timeout).by_page())
    assert [remaining for _, remaining in case.requests] == [expected, expected]


def test_metadata_query_rejects_timeout_that_rounds_up_to_limit(case):
    for query_resources in (case.client.query_databases, case.database.query_containers):
        with pytest.raises(ValueError, match="timeout"):
            query_resources("SELECT * FROM c", timeout=2**64 - 1)
    case.backend._acquire.assert_not_called()


@pytest.mark.parametrize("content_type", [None, "application/json"])
def test_resource_listing_rejects_content_type_before_iteration(case, content_type):
    for listing in (case.client.list_databases, case.database.list_containers):
        with pytest.raises(TypeError, match="content_type"):
            listing(content_type=content_type)
    assert not case.requests


@pytest.mark.parametrize("query,parameters,error", [
    (None, [], ValueError), ("  ", None, ValueError), (False, None, TypeError),
    ({"query": "SELECT * FROM r", "parameters": []}, [], ValueError),
    ("SELECT * FROM r", [{"name": "id", "value": 1}], ValueError),
    ("SELECT * FROM r", [{"name": "@id"}], ValueError),
])
def test_invalid_metadata_query_rejected_without_fetching_all_rows(case, query, parameters, error):
    for query_resources in (case.client.query_databases, case.database.query_containers):
        message = query_resources.__name__ if query in ("  ", False) else None
        with pytest.raises(error, match=message):
            query_resources(query, parameters=parameters)
    case.backend._acquire.assert_not_called()


@pytest.mark.parametrize("options,error", [
    ({"max_item_count": True}, TypeError),
    ({"max_item_count": 0}, ValueError),
    ({"max_item_count": -2}, ValueError),
    ({"initial_headers": {"x-ms-max-item-count": str(2**31)}}, ValueError),
])
def test_invalid_metadata_page_size_is_rejected_before_iteration(case, options, error):
    for listing in (case.client.list_databases, case.database.list_containers):
        with pytest.raises(error):
            listing(**options)
    case.backend._acquire.assert_not_called()


def test_metadata_timeout_defaults_to_a_fresh_budget_for_each_page(case, monkeypatch):
    _advance_on_setup(case, monkeypatch)
    options = {"timeout": 3}
    pages = case.client.list_databases(**options).by_page()
    options["timeout"] = 20
    case.reply({"Databases": [DATABASE]}, headers={"x-ms-continuation": "last"})
    case.reply({"Databases": [{"id": "last"}]})
    assert case.page(pages) == [DATABASE]
    assert case.page(pages) == [{"id": "last"}]
    assert [remaining for _, remaining in case.requests] == [2, 2]


def test_cancelled_metadata_page_stops_inflight_work_and_cannot_be_reused():
    case = ResourceCase(True)
    binding, _ = case.backend._acquire.return_value

    async def verify():
        entered, stopped = asyncio.Event(), asyncio.Event()

        async def stalled(*args, **kwargs):
            try:
                entered.set()
                await asyncio.Future()
            finally:
                stopped.set()

        binding.list_containers_async.side_effect = stalled
        pages = case.database.list_containers().by_page()
        task = asyncio.create_task(pages.__anext__())
        await asyncio.wait_for(entered.wait(), 2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert stopped.is_set() and pages.continuation_token is None
        with pytest.raises(RuntimeError):
            await pages.__anext__()
        binding.list_containers_async.assert_awaited_once()

    asyncio.run(verify())


@pytest.mark.parametrize("kind", ["database", "container"])
def test_replace_throughput_targets_offer_for_resource_self_link(case, kind):
    proxy, props = (case.database, DATABASE) if kind == "database" else (case.container, CONTAINER)
    case.reply(props)
    case.reply({"Offers": [OFFER]})
    case.reply({**OFFER, "content": {"offerThroughput": 1200}}, headers={"etag": "replaced"})
    poller = case.call(proxy.begin_replace_throughput(1200))
    result = case.call(poller.result())
    assert result.offer_throughput == 1200 and result.get_response_headers()["etag"] == "replaced"
    assert case.operations == ["read_" + kind, "get_throughput", "replace_throughput"]
    assert json.loads(case.requests[1][0].body_bytes)["parameters"][0]["value"] == props["_self"]
    replacement = case.requests[2][0]
    assert replacement.target_id == OFFER["id"]
    assert json.loads(replacement.body_bytes) == {**OFFER, "content": {"offerThroughput": 1200}}


@pytest.mark.parametrize("kind", ["database", "container"])
def test_replace_throughput_expired_budget_prevents_write(case, kind, monkeypatch):
    _advance_on_setup(case, monkeypatch)
    proxy, props = (case.database, DATABASE) if kind == "database" else (case.container, CONTAINER)
    case.reply(props)
    case.reply({"Offers": [OFFER]})
    with pytest.raises(CosmosClientTimeoutError):
        case.call(proxy.begin_replace_throughput(1000, timeout=3))
    assert case.operations == ["read_" + kind, "get_throughput"]
    assert [remaining for _, remaining in case.requests] == [2, 1]


@pytest.mark.parametrize("kind", ["database", "container"])
def test_get_throughput_inherits_client_controls(case, kind):
    case.connection.default_headers.update({
        "x-ms-cosmos-priority-level": "Low",
        "x-ms-cosmos-throughput-bucket": 0,
    })
    case.reply(DATABASE if kind == "database" else CONTAINER)
    case.reply({"Offers": [OFFER]})
    case.reply(OFFER)
    case.call(getattr(case, kind).get_throughput())
    assert case.operations == ["read_" + kind, "get_throughput", "read_offer"]
    for prepared, _ in case.requests[1:]:
        assert prepared.settings.priority == "Low"
        assert prepared.settings.throughput_bucket == 0


@pytest.mark.parametrize("kind", ["database", "container"])
@pytest.mark.parametrize("pending", [True, False])
def test_get_throughput_reads_the_current_value_and_pending_change(case, kind, pending):
    """The query only finds the setting. The value and pending status come from reading it directly."""
    seen = []
    case.connection._diagnostic_logging = DiagnosticLogging(None, seen.append)
    case.reply(DATABASE if kind == "database" else CONTAINER, headers={"x-ms-request-charge": "1"})
    case.reply({"Offers": [OFFER]}, headers={"x-ms-request-charge": "2"})
    case.reply({**OFFER, "content": {"offerThroughput": 900}}, headers={
        "x-ms-request-charge": "4", "etag": "current",
        **({"x-ms-offer-replace-pending": "true"} if pending else {}),
    })
    result = case.call(getattr(case, kind).get_throughput())
    assert result.offer_throughput == 900
    assert result.is_replace_pending is pending
    assert result.get_response_headers()["x-ms-request-charge"] == "7"
    assert result.get_response_headers()["etag"] == "current"
    assert case.requests[-1][0].op == "read_offer" and case.requests[-1][0].target_id == OFFER["id"]
    assert [(d.operation_name, d.request_count, d.request_charge) for d in seen] == [("get_throughput", 3, 7)]


@pytest.mark.parametrize("kind", ["database", "container"])
def test_get_throughput_shares_one_timeout_across_every_read(case, kind, monkeypatch):
    _advance_on_setup(case, monkeypatch)
    properties = DATABASE if kind == "database" else CONTAINER
    case.reply(properties)
    case.reply({"Offers": [OFFER]})
    case.reply(OFFER)
    assert case.call(getattr(case, kind).get_throughput(timeout=4)).offer_throughput == 800
    assert [remaining for _, remaining in case.requests] == [3, 2, 1]

    case.requests.clear()
    case.reply({"Offers": [OFFER]})
    with pytest.raises(CosmosClientTimeoutError):
        case.call(getattr(case, kind).get_throughput(timeout=2))
    assert case.operations == ["get_throughput"]


@pytest.mark.parametrize("kind", ["database", "container"])
def test_get_throughput_reports_a_failed_direct_read(case, kind):
    case.reply(DATABASE if kind == "database" else CONTAINER, headers={"x-ms-request-charge": "1"})
    case.reply({"Offers": [OFFER]}, headers={"x-ms-request-charge": "2"})
    case.reply({"message": "busy"}, status=503, headers={"x-ms-request-charge": "4"})
    with pytest.raises(CosmosHttpResponseError) as caught:
        case.call(getattr(case, kind).get_throughput())
    assert caught.value.status_code == 503
    assert caught.value.headers["x-ms-request-charge"] == "7"
    assert caught.value.diagnostics.request_count == 3


@pytest.mark.parametrize("kind", ["database", "container"])
@pytest.mark.parametrize("options", [{"request_options": {"sessionToken": "token"}}, {"max_item_count": 1},
                                     {"read_consistency_strategy": "Session"}, {"priority": "Low"},
                                     {"feed_options": {"throughputBucket": 7}}])
def test_invalid_throughput_options_fail_before_metadata_lookup(case, kind, options):
    proxy = case.database if kind == "database" else case.container
    with pytest.raises(TypeError):
        case.call(proxy.get_throughput(**options))
    assert not case.requests


@pytest.mark.parametrize("kind", ["database", "container"])
@pytest.mark.parametrize("offer,headers", [
    (400, {"X-MS-Cosmos-Offer-Autopilot-Settings": '{"maxThroughput":4000}'}),
    (ThroughputProperties(auto_scale_max_throughput=4000), {"X-MS-Offer-Throughput": "400"}),
    (None, {"x-ms-offer-throughput": "400", "x-ms-cosmos-offer-autopilot-settings": '{"maxThroughput":4000}'}),
])
def test_create_rejects_conflicting_throughput_headers(case, kind, offer, headers):
    options = {"offer_throughput": offer, "initial_headers": headers}
    with pytest.raises(ValueError, match="Specify manual throughput or autoscale, not both"):
        if kind == "database":
            case.call(case.client.create_database("sales", **options))
        else:
            case.call(case.database.create_container("orders", PartitionKey("/pk"), **options))
    assert not case.requests


@pytest.mark.parametrize("kind", ["database", "container"])
@pytest.mark.parametrize("field", ["offer_throughput", "auto_scale_max_throughput", "auto_scale_increment_percent"])
@pytest.mark.parametrize("value", [True, False, "700", 700.0])
def test_throughput_fields_require_integers_before_dispatch(case, kind, field, value):
    settings = {field: value}
    if field == "auto_scale_increment_percent":
        settings["auto_scale_max_throughput"] = 8000
    throughput = ThroughputProperties(**settings)
    with pytest.raises(TypeError, match=field):
        case.call(getattr(case, kind).begin_replace_throughput(throughput))
    with pytest.raises(TypeError, match=field):
        if kind == "database":
            case.call(case.client.create_database("sales", offer_throughput=throughput))
        else:
            case.call(case.database.create_container("orders", PartitionKey("/pk"), offer_throughput=throughput))
    assert not case.requests


@pytest.mark.parametrize("kind", ["database", "container"])
def test_replacement_validation_names_public_method_and_argument(case, kind):
    owner = getattr(case, kind)
    with pytest.raises(TypeError, match=r"^begin_replace_throughput\(\) does not support If-Match"):
        case.call(owner.begin_replace_throughput(900, initial_headers={"If-Match": "etag"}))
    with pytest.raises(TypeError, match="^throughput must be"):
        case.call(owner.begin_replace_throughput(True))
    assert not case.requests


@pytest.mark.parametrize("changed", [True, False])
def test_missing_offer_refreshes_container_identity_at_most_once(case, changed):
    new = {**CONTAINER, "_rid": "new", "_self": "dbs/db/colls/new/"} if changed else CONTAINER
    case.reply(CONTAINER)
    case.reply({"Offers": []})
    case.reply(new)
    if changed:
        case.reply({"Offers": [OFFER]})
        case.reply(OFFER, headers={"x-ms-activity-id": "recovered"})
        result = case.call(case.container.get_throughput())
        assert result.offer_throughput == 800
        assert result.get_response_headers()["x-ms-activity-id"] == "recovered"
    else:
        assert case.call(case.container.get_throughput()) is None
    queries = [json.loads(p.body_bytes)["parameters"][0]["value"] for p, _ in case.requests
               if p.op == "get_throughput"]
    assert queries == ([CONTAINER["_self"], new["_self"]] if changed else [CONTAINER["_self"]])
    assert case.operations.count("read_container") == 2


@pytest.mark.parametrize("kind", ["database", "container"])
def test_no_offer_is_not_a_missing_resource(case, kind):
    owner = getattr(case, kind)
    properties = DATABASE if kind == "database" else CONTAINER
    case.reply(properties)
    case.reply({"Offers": []})
    if kind == "container":
        case.reply(properties)
    assert case.call(owner.get_throughput()) is None
    case.reply({"Offers": []})
    case.reply(properties)
    with pytest.raises(CosmosResourceNotFoundError) as caught:
        case.call(owner.begin_replace_throughput(900))
    if kind == "container":
        assert "no dedicated throughput" in str(caught.value)
        assert "database.begin_replace_throughput()" in str(caught.value)
    else:
        assert "no shared throughput" in str(caught.value)
        assert "container.begin_replace_throughput()" in str(caught.value)
    assert (caught.value.status_code, caught.value.sub_status) == (404, 20301)
    assert caught.value.diagnostics.sub_status_code == 20301
    assert "replace_throughput" not in case.operations
    case.reply({"Offers": []})
    case.reply({"message": "deleted"}, status=404)
    with pytest.raises(CosmosResourceNotFoundError, match="deleted"):
        case.call(owner.get_throughput())


@pytest.mark.asyncio
@pytest.mark.parametrize("poll_status", [200, 403])
async def test_async_polling_preserves_submission_diagnostics(monkeypatch, poll_status):
    case = ResourceCase(asynchronous=True)
    monkeypatch.setattr("azure.cosmos._helpers._resource_throughput._POLL_INTERVAL", 0)
    reports = []

    def capture(report):
        reports.append((report, str(report)))

    case.connection._diagnostic_logging = DiagnosticLogging(None, capture)
    case.reply(DATABASE, headers={"x-ms-request-charge": "0.5"})
    case.reply({"Offers": [OFFER]}, headers={"x-ms-request-charge": "0.5"})
    case.reply(status=202, headers={"x-ms-request-charge": "1"})
    case.reply(OFFER if poll_status == 200 else {"message": "denied"}, status=poll_status,
               headers={"x-ms-request-charge": "3"})
    poller = await case.database.begin_replace_throughput(800)
    if poll_status == 200:
        result = await poller.result()
        assert result.get_response_headers()["x-ms-request-charge"] == "5.0"
        assert result.diagnostics.request_count == 4
    else:
        with pytest.raises(CosmosHttpResponseError) as caught:
            await poller.result()
        assert caught.value.headers["x-ms-request-charge"] == "5.0"
        assert caught.value.diagnostics.request_count == 4
    (submission, original), (check, _) = reports
    assert submission.status_code == 202 and submission.request_count == 3
    assert json.loads(original)["summary"]["ru"] == 2
    assert str(submission) == original
    assert (check.operation_name, check.status_code, check.request_count, check.request_charge) == (
        "read_offer", poll_status, 1, 3,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("lookup,poll,total", [("1", "2", 5), ("1", "0", 3), ("1", None, None), (None, "2", None)])
async def test_poller_requires_every_charge_for_a_total(case, monkeypatch, lookup, poll, total):
    monkeypatch.setattr("azure.cosmos._helpers._resource_throughput._POLL_INTERVAL", 0)
    header = "x-ms-request-charge"
    seen = []
    case.connection._diagnostic_logging = DiagnosticLogging(None, seen.append)
    case.reply(DATABASE, headers={header: "1"})
    case.reply({"Offers": [OFFER]}, headers={header: lookup} if lookup is not None else {})
    case.reply(status=202, headers={header: "1"})
    case.reply(OFFER, headers={header: poll} if poll is not None else {})
    begin = case.database.begin_replace_throughput(800)
    poller = await begin if case.asynchronous else begin
    result = await poller.result() if case.asynchronous else poller.result()
    assert result.diagnostics.request_charge == total
    for headers in (result.get_response_headers(), poller.get_response_headers()):
        assert headers.get(header) == (str(total) if total is not None else None)
    assert sorted((event.operation_name, event.request_charge) for event in seen) == [
        ("begin_replace_throughput", 3 if lookup is not None else None),
        ("read_offer", float(poll) if poll is not None else None),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["database", "container"])
@pytest.mark.parametrize("status", [200, 202])
async def test_background_poller_only_reads_the_original_offer(case, kind, monkeypatch, status):
    monkeypatch.setattr("azure.cosmos._helpers._resource_throughput._POLL_INTERVAL", 0.01)
    case.connection.default_headers.update({
        "x-ms-cosmos-priority-level": "Low",
        "x-ms-cosmos-throughput-bucket": 2,
    })
    seen = []
    case.connection._diagnostic_logging = DiagnosticLogging(None, seen.append)
    owner = getattr(case, kind)
    charge = {"x-ms-request-charge": "1.25"}
    case.reply(DATABASE if kind == "database" else CONTAINER, headers=charge)
    case.reply({"Offers": [OFFER]}, headers=charge)
    if status == 202:
        case.reply(status=202, headers=charge)
    else:
        case.reply(OFFER, headers={**charge, "x-ms-offer-replace-pending": "True"})
    case.reply(OFFER, headers={**charge, "x-ms-offer-replace-pending": "True"})
    case.reply({**OFFER, "content": {"offerThroughput": 900}}, headers={**charge, "etag": "final"})
    begin = owner.begin_replace_throughput(900)
    poller = await begin if case.asynchronous else begin
    assert isinstance(poller, AsyncLROPoller if case.asynchronous else LROPoller)
    completed = Event()
    poller.add_done_callback(lambda method: completed.set())
    for _ in range(200):
        if poller.done() and completed.is_set():
            break
        await asyncio.sleep(0.01)
    assert completed.is_set() and poller.done() and poller.status() == "Succeeded"
    result = await poller.result() if case.asynchronous else poller.result()
    assert poller.get_response_headers() == result.get_response_headers()
    assert result.offer_throughput == 900 and not result.is_replace_pending
    assert result.get_response_headers()["etag"] == "final"
    assert result.get_response_headers()["x-ms-request-charge"] == "6.25"
    assert result.diagnostics.request_count == 5
    assert result.diagnostics.request_charge == 6.25
    assert sorted((d.operation_name, d.request_count, d.request_charge) for d in seen) == [
        ("begin_replace_throughput", 3, 3.75), ("read_offer", 1, 1.25), ("read_offer", 1, 1.25)
    ]
    assert case.operations[-3:] == ["replace_throughput", "read_offer", "read_offer"]
    assert all((p.settings.priority, p.settings.throughput_bucket) == ("Low", 2) for p, _ in case.requests[-3:])
    assert all(p.target_id == OFFER["id"] and not p.body_bytes for p, _ in case.requests[-2:])


@pytest.mark.asyncio
async def test_wait_timeout_does_not_cancel_polling_or_reuse_submission_deadline(case, monkeypatch):
    monkeypatch.setattr("azure.cosmos._helpers._resource_throughput._POLL_INTERVAL", 0.01)
    release = Event()
    binding, _ = case.backend._acquire.return_value

    def read(*args, **kwargs):
        assert release.wait(3)
        return case._dispatch(*args, **kwargs)

    async def read_async(*args, **kwargs):
        await asyncio.to_thread(release.wait, 3)
        return read(*args, **kwargs)

    binding.read_offer.side_effect = read
    binding.read_offer_async.side_effect = read_async
    def accepted_after_deadline(*args, **kwargs):
        response = case._dispatch(*args, **kwargs)
        clock = SimpleNamespace(monotonic=lambda: time.monotonic() + 5)
        monkeypatch.setattr("azure.cosmos._backend.item_client.time", clock)
        monkeypatch.setattr("azure.cosmos._backend._resource_request.time", clock)
        return response

    submit = binding.replace_throughput_async if case.asynchronous else binding.replace_throughput
    submit.side_effect = accepted_after_deadline
    case.reply(DATABASE, headers={"x-ms-request-charge": "0"})
    case.reply({"Offers": [OFFER]}, headers={"x-ms-request-charge": "0"})
    case.reply(status=202, headers={"x-ms-request-charge": "3"})
    case.reply(OFFER)
    begin = case.database.begin_replace_throughput(800, timeout=1)
    poller = await begin if case.asynchronous else begin
    assert poller.status() == "InProgress"
    try:
        if case.asynchronous:
            await poller.wait(timeout=0)
        else:
            poller.wait(timeout=0)
        assert not poller.done()
        with pytest.raises(CosmosClientTimeoutError, match="pending") as caught:
            if case.asynchronous:
                await poller.result(timeout=0)
            else:
                poller.result(timeout=0)
    finally:
        release.set()
    assert caught.value.headers["x-ms-request-charge"] == "3"
    assert caught.value.continuation_token == poller.continuation_token()
    result = await poller.result(timeout=2) if case.asynchronous else poller.result(timeout=2)
    assert result.offer_throughput == 800 and poller.done()
    assert case.operations == ["read_database", "get_throughput", "replace_throughput", "read_offer"]


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["database", "container"])
async def test_poller_reports_failed_read_and_cumulative_charge(case, monkeypatch, kind):
    monkeypatch.setattr("azure.cosmos._helpers._resource_throughput._POLL_INTERVAL", 0)
    seen = []
    case.connection._diagnostic_logging = DiagnosticLogging(None, seen.append)
    activity = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
    case.reply(DATABASE if kind == "database" else CONTAINER, headers={"x-ms-request-charge": "1"})
    case.reply({"Offers": [OFFER]}, headers={"x-ms-request-charge": "2"})
    case.reply(status=202, headers={"x-ms-request-charge": "3"})
    case.reply({"message": "denied"}, status=403, substatus=3,
               headers={"x-ms-request-charge": "1", "x-ms-activity-id": activity})
    begin = getattr(case, kind).begin_replace_throughput(900)
    poller = await begin if case.asynchronous else begin
    with pytest.raises(CosmosHttpResponseError) as caught:
        if case.asynchronous:
            await poller.result(timeout=2)
        else:
            poller.result(timeout=2)
    assert poller.done() and poller.status() == "Failed"
    assert caught.value.status_code == 403
    assert caught.value.headers["x-ms-request-charge"] == "7"
    # The sync poller can finish a read before the submission callback runs.
    assert sorted((d.operation_name, d.request_charge, d.status_code) for d in seen) == [
        ("begin_replace_throughput", 6, 202), ("read_offer", 1, 403)
    ]
    details = caught.value.diagnostics
    assert details.operation_name == "begin_replace_throughput"
    assert details.request_count == 4
    assert details.request_charge == 7
    assert (details.status_code, details.sub_status_code, details.activity_id) == (403, 3, activity)
    assert caught.value.continuation_token == poller.continuation_token()
    assert case.operations.count("replace_throughput") == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("timeout", [False, True])
async def test_failed_poll_without_response_does_not_reuse_submission(case, monkeypatch, timeout):
    monkeypatch.setattr("azure.cosmos._helpers._resource_throughput._POLL_INTERVAL", 0)
    binding, _ = case.backend._acquire.return_value
    failure = TimeoutError("timed out") if timeout else binding._DriverTransportError("disconnected")
    if timeout:
        failure._cosmos_request_count = 2
    read = binding.read_offer_async if case.asynchronous else binding.read_offer
    read.side_effect = failure
    case.reply(DATABASE, headers={"x-ms-request-charge": "0"})
    case.reply({"Offers": [OFFER]}, headers={"x-ms-request-charge": "0"})
    case.reply(status=202, headers={"x-ms-request-charge": "3", "x-ms-activity-id": "submission"})
    begin = case.database.begin_replace_throughput(900, timeout=5)
    poller = await begin if case.asynchronous else begin
    with pytest.raises(CosmosClientTimeoutError if timeout else ServiceResponseError) as caught:
        if case.asynchronous:
            await poller.result(timeout=2)
        else:
            poller.result(timeout=2)
    assert caught.value.headers["x-ms-request-charge"] == "3"
    details = caught.value.diagnostics
    assert details.request_count == (5 if timeout else 3)
    assert (details.status_code, details.sub_status_code, details.activity_id) == (None, None, None)
    assert caught.value.continuation_token == poller.continuation_token()
    read.assert_called_once()


@pytest.mark.asyncio
async def test_failed_poll_with_a_credential_error_counts_every_request(case, monkeypatch):
    """The credential's own error reaches the application, with diagnostics for the whole change."""
    monkeypatch.setattr("azure.cosmos._helpers._resource_throughput._POLL_INTERVAL", 0)
    binding, _ = case.backend._acquire.return_value
    failure = ServiceRequestError("the sign-in service is unreachable")
    failure._cosmos_credential_error, failure._cosmos_request_count = True, 2
    read = binding.read_offer_async if case.asynchronous else binding.read_offer
    read.side_effect = failure
    case.reply(DATABASE, headers={"x-ms-request-charge": "0"})
    case.reply({"Offers": [OFFER]}, headers={"x-ms-request-charge": "0"})
    case.reply(status=202, headers={"x-ms-request-charge": "3"})
    begin = case.database.begin_replace_throughput(900, timeout=5)
    poller = await begin if case.asynchronous else begin
    with pytest.raises(ServiceRequestError) as caught:
        if case.asynchronous:
            await poller.result(timeout=2)
        else:
            poller.result(timeout=2)
    assert caught.value is failure and not hasattr(failure, "headers")
    details = failure.diagnostics
    assert (details.operation_name, details.request_count) == ("begin_replace_throughput", 5)


@pytest.mark.asyncio
@pytest.mark.parametrize("kind,properties", [("database", DATABASE), ("container", CONTAINER)])
async def test_resume_throughput_poller_on_new_client(case, kind, properties):
    offer = {**OFFER, "resource": properties["_self"]}
    case.reply(properties)
    case.reply({"Offers": [offer]})
    case.reply(offer)
    begin = getattr(case, kind).begin_replace_throughput(800)
    poller = await begin if case.asynchronous else begin
    assert poller.done() and poller.status() == "Succeeded"
    token = poller.continuation_token()
    resumed = ResourceCase(case.asynchronous)
    resumed.reply(properties, headers={"x-ms-request-charge": "1"})
    resumed.reply({"Offers": [offer]}, headers={"x-ms-request-charge": "3"})
    resumed.reply(offer, headers={"x-ms-request-charge": "2"})
    begin = getattr(resumed, kind).begin_replace_throughput(continuation_token=token)
    poller = await begin if case.asynchronous else begin
    result = await poller.result(timeout=2) if case.asynchronous else poller.result(timeout=2)
    assert result.offer_throughput == 800
    assert result.get_response_headers()["x-ms-request-charge"] == "6"
    assert result.diagnostics.request_count == 3
    assert resumed.operations == [f"read_{kind}", "get_throughput", "read_offer"]
    assert resumed.requests[-1][0].target_id == OFFER["id"]


def _autoscale_content(increment):
    return {"offerAutopilotSettings": {
        "maxThroughput": 4000, "autoUpgradePolicy": {"throughputPolicy": {"incrementPercent": increment}},
    }}


@pytest.mark.asyncio
@pytest.mark.parametrize("requested,initial,current", [
    (800, {"offerThroughput": 800}, {"offerThroughput": 900}),
    (ThroughputProperties(auto_scale_max_throughput=4000),
     {"offerAutopilotSettings": {"maxThroughput": 4000}}, {"offerAutopilotSettings": {"maxThroughput": 5000}}),
    (ThroughputProperties(auto_scale_max_throughput=4000, auto_scale_increment_percent=0),
     _autoscale_content(0), _autoscale_content(10)),
])
async def test_resume_rejects_superseded_throughput(case, requested, initial, current):
    offer = {**OFFER, "resource": DATABASE["_self"], "content": initial}
    case.reply(DATABASE)
    case.reply({"Offers": [offer]})
    case.reply(offer)
    begin = case.database.begin_replace_throughput(requested)
    original = await begin if case.asynchronous else begin
    changed = {**offer, "content": current}
    charge = {"x-ms-request-charge": "1"}
    case.reply(DATABASE, headers=charge)
    case.reply({"Offers": [changed]}, headers=charge)
    case.reply(changed, headers=charge)
    begin = case.database.begin_replace_throughput(continuation_token=original.continuation_token())
    resumed = await begin if case.asynchronous else begin
    with pytest.raises(AzureError, match="requested throughput change") as caught:
        if case.asynchronous:
            await resumed.result(timeout=2)
        else:
            resumed.result(timeout=2)
    assert resumed.status() == "Failed"
    assert caught.value.diagnostics.request_charge == 3
    assert caught.value.diagnostics.request_count == 3
    assert case.operations.count("replace_throughput") == 1


@pytest.mark.parametrize("kind,properties", [("database", DATABASE), ("container", CONTAINER)])
def test_resume_rejects_other_account_or_resource_before_dispatch(case, kind, properties):
    case.reply(properties)
    case.reply({"Offers": [OFFER]})
    case.reply(OFFER)
    token = case.call(getattr(case, kind).begin_replace_throughput(800)).continuation_token()
    resumed = ResourceCase(case.asynchronous)
    other = resumed.database.get_container_client("other")
    for proxy in (other, resumed.database if kind == "container" else resumed.container):
        with pytest.raises(ValueError, match="account or resource"):
            resumed.call(proxy.begin_replace_throughput(continuation_token=token))
    resumed.connection.url_connection = "https://other.documents.azure.com/"
    with pytest.raises(ValueError, match="account or resource"):
        resumed.call(getattr(resumed, kind).begin_replace_throughput(continuation_token=token))
    assert not resumed.requests


@pytest.mark.parametrize("offer", [
    {**OFFER, "_self": "offers/new/", "resource": "dbs/new/"},
    {**OFFER, "resource": DATABASE["_self"]},
])
def test_resume_rejects_recreated_database_before_polling(case, offer):
    case.reply(DATABASE)
    case.reply({"Offers": [OFFER]})
    case.reply(OFFER)
    token = case.call(case.database.begin_replace_throughput(800)).continuation_token()
    case.reply({**DATABASE, "_rid": "new", "_self": "dbs/new/"})
    case.reply({"Offers": [offer]})
    with pytest.raises(ValueError, match="current (offer|resource)"):
        case.call(case.database.begin_replace_throughput(continuation_token=token))
    assert case.operations[-2:] == ["read_database", "get_throughput"]


@pytest.mark.parametrize("throughput,token", [
    (None, ""), (None, "dbs/db/"), (None, OFFER["_self"]), (800, OFFER["_self"]),
])
def test_invalid_throughput_resume_never_submits(case, throughput, token):
    with pytest.raises(ValueError):
        case.call(case.database.begin_replace_throughput(throughput, continuation_token=token))
    assert not case.requests


def test_replacement_error_includes_recovery_cost(case):
    charge = {"x-ms-request-charge": "1"}
    case.reply(CONTAINER, headers=charge)
    case.reply({"Offers": []}, headers=charge)
    case.reply({**CONTAINER, "_rid": "new", "_self": "dbs/db/colls/new/"}, headers=charge)
    case.reply({"Offers": [OFFER]}, headers=charge)
    case.reply({"message": "denied"}, status=403, headers={**charge, "x-ms-activity-id": "last"})
    with pytest.raises(CosmosHttpResponseError, match="denied") as caught:
        case.call(case.container.begin_replace_throughput(900))
    assert caught.value.status_code == 403
    assert caught.value.headers["x-ms-activity-id"] == "last"
    assert caught.value.headers["x-ms-request-charge"] == "5"
    assert caught.value.diagnostics.request_count == 5


@pytest.mark.parametrize("replace", [False, True])
def test_offer_lookup_propagates_legacy_404_without_refresh(case, replace):
    case.reply(CONTAINER)
    case.reply({"message": "offer not configured"}, status=404, substatus=10004,
               headers={"x-ms-substatus": "10004"})
    with pytest.raises(CosmosResourceNotFoundError, match="offer not configured") as caught:
        if replace:
            case.call(case.container.begin_replace_throughput(1200))
        else:
            case.call(case.container.get_throughput())
    assert (caught.value.status_code, caught.value.sub_status) == (404, 10004)
    assert case.operations == ["read_container", "get_throughput"]


def test_offer_lookup_refreshes_after_stale_resource_status(case):
    substatus = SubStatusCodes.COLLECTION_RID_MISMATCH
    new = {**CONTAINER, "_rid": "new", "_self": "dbs/db/colls/new/"}
    case.reply(CONTAINER)
    case.reply({"message": "stale resource"}, status=400, substatus=substatus,
               headers={"x-ms-substatus": str(substatus)})
    case.reply(new)
    case.reply({"Offers": [OFFER]})
    case.reply({**OFFER, "content": {"offerThroughput": 1200}})
    poller = case.call(case.container.begin_replace_throughput(1200))
    assert case.call(poller.result()).offer_throughput == 1200
    queries = [p for p, _ in case.requests if p.op == "get_throughput"]
    assert [json.loads(p.body_bytes)["parameters"][0]["value"] for p in queries] == [CONTAINER["_self"], new["_self"]]
    assert case.operations.count("replace_throughput") == 1
    assert case.requests[-1][0].settings.resource.container_rid == new["_rid"]


def test_offer_error_keeps_its_activity_id_after_metadata_refresh(case):
    lookup = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
    refresh = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
    case.reply(CONTAINER)
    case.reply({"message": "stale resource"}, status=400, substatus=SubStatusCodes.COLLECTION_RID_MISMATCH,
               headers={"x-ms-activity-id": lookup, "x-ms-request-duration-ms": "3"})
    case.reply(CONTAINER, headers={"x-ms-activity-id": refresh, "x-ms-request-duration-ms": "7"})
    with pytest.raises(CosmosHttpResponseError) as caught:
        case.call(case.container.get_throughput())
    details = caught.value.diagnostics
    assert details.activity_id == caught.value.headers["x-ms-activity-id"] == lookup
    report = json.loads(str(details))
    summary = report["summary"]
    assert (summary["status"], summary["activity_id"]) == (400, lookup)
    assert (summary["last_response_status"], summary["last_response_activity_id"]) == (200, refresh)
    assert report["timing"]["server_duration_ms"] == 3


def test_resource_failure_preserves_service_error(case):
    case.reply({"message": "forbidden"}, status=403, headers={"x-ms-activity-id": "forbidden-id"})
    with pytest.raises(CosmosHttpResponseError) as caught:
        case.call(case.database.read())
    assert caught.value.status_code == 403
    assert caught.value.headers["x-ms-activity-id"] == "forbidden-id"


@pytest.mark.parametrize("failure,operations,status", [
    ("lookup", ["read_container", "get_throughput"], 403),
    ("refresh", ["read_container", "get_throughput", "read_container"], 404),
    ("retry", ["read_container", "get_throughput", "read_container", "get_throughput"], 403),
])
def test_offer_recovery_propagates_final_failure_without_writing(case, failure, operations, status):
    case.reply(CONTAINER)
    if failure != "lookup":
        case.reply({"Offers": []})
    if failure == "retry":
        case.reply({**CONTAINER, "_rid": "new", "_self": "dbs/db/colls/new/"})
    case.reply({"message": "final failure"}, status=status, headers={"x-ms-activity-id": "last"})
    with pytest.raises(CosmosHttpResponseError) as caught:
        case.call(case.container.begin_replace_throughput(900))
    assert caught.value.status_code == status and caught.value.headers["x-ms-activity-id"] == "last"
    assert case.operations == operations


@pytest.mark.parametrize("kind", ["database", "container"])
def test_cold_offer_lookup_uses_client_timeout_and_stops_after_metadata_times_out(case, kind):
    case = ResourceCase(case.asynchronous, timeout=5)
    owner = case.container if kind == "container" else case.database
    binding, _ = case.backend._acquire.return_value
    read = getattr(binding, f"read_{kind}" + ("_async" if case.asynchronous else ""))
    timeout = TimeoutError("metadata timed out")
    read.side_effect = timeout
    with pytest.raises(CosmosClientTimeoutError) as caught:
        case.call(owner.get_throughput())
    assert caught.value.__cause__ is timeout
    assert read.call_args.args[1].settings.timeout_seconds == 5
    assert 0 < read.call_args.kwargs["timeout_seconds"] <= 5
    case.backend._acquire.assert_called_once()


def test_offer_lookup_timeout_raises_client_timeout(case):
    case.reply(DATABASE, headers={"x-ms-request-charge": "1.25"})
    binding, _ = case.backend._acquire.return_value
    lookup = getattr(binding, "get_throughput_async" if case.asynchronous else "get_throughput")
    timeout = TimeoutError("offer lookup timed out")
    timeout._cosmos_offer_metrics = ("2.5", 2)
    timeout._cosmos_request_count = 2
    lookup.side_effect = timeout
    with pytest.raises(CosmosClientTimeoutError) as caught:
        case.call(case.database.get_throughput(timeout=1))
    assert caught.value.__cause__ is timeout
    assert caught.value.headers["x-ms-request-charge"] == "3.75"
    assert caught.value.diagnostics.request_count == 3


def test_metadata_lock_wait_can_exhaust_throughput_deadline_before_dispatch(case, monkeypatch):
    now = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])

    def acquire(*args, **kwargs):
        now[0] += 2
        return True

    lock = Mock()
    lock.acquire = (AsyncMock if case.asynchronous else Mock)(side_effect=acquire)
    zero_requests = case.backend._acquire
    monkeypatch.setattr(case.backend, "metadata_lock", lambda *args: lock)
    with pytest.raises(CosmosClientTimeoutError):
        case.call(case.container.begin_replace_throughput(1000, timeout=1))
    lock.acquire.assert_called_once()
    lock.release.assert_called_once()
    zero_requests.assert_not_called()


@pytest.mark.parametrize("kind", ["database", "container"])
def test_conditional_read_returns_empty_result_with_headers_for_304(case, kind):
    owner = case.container if kind == "container" else case.database
    case.reply(status=304, headers={"x-ms-activity-id": "conditional"})
    result = case.call(owner.read(etag='"v1"', match_condition=MatchConditions.IfModified))
    assert result == {} and result.get_response_headers()["x-ms-activity-id"] == "conditional"
    assert result.get_response_headers()["etag"] == '"v1"'
    assert case.requests[0][0].settings.item.if_none_match == '"v1"'


def test_conflicting_condition_sources_rejected_before_io(case):
    with pytest.raises((TypeError, ValueError)):
        case.call(case.database.delete_container(
            case.container, etag='"v1"', match_condition=MatchConditions.IfNotModified,
            initial_headers={"IF-MATCH": '"v2"'},
        ))
    case.backend._acquire.assert_not_called()


@pytest.mark.parametrize("options,error", [
    ({"etag": '"v1"'}, ValueError),
    ({"match_condition": MatchConditions.IfModified}, ValueError),
    ({"etag": "", "match_condition": MatchConditions.IfModified}, ValueError),
    ({"etag": '"v1"', "match_condition": "invalid"}, TypeError),
])
def test_invalid_database_read_guards_fail_before_dispatch(case, options, error):
    with pytest.raises(error):
        case.call(case.database.read(**options))
    case.backend._acquire.assert_not_called()


def test_database_read_rejects_single_region_string_before_dispatch(case):
    with pytest.raises(TypeError, match=r'pass excluded_locations=\["East US"\]'):
        case.call(case.database.read(excluded_locations="East US"))
    case.backend._acquire.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("phase", ["read_database", "get_throughput", "replace_throughput"])
async def test_cancelling_throughput_workflow_waits_for_current_phase(phase):
    case = ResourceCase(True)
    phases = ["read_database", "get_throughput", "replace_throughput"]
    before = phases[:phases.index(phase)]
    for op in before:
        case.reply(DATABASE if op == "read_database" else {"Offers": [OFFER]})
    entered, cleaned = asyncio.Event(), asyncio.Event()

    async def stalled(*args, **kwargs):
        try:
            entered.set()
            await asyncio.Future()
        finally:
            cleaned.set()

    binding, _ = case.backend._acquire.return_value
    getattr(binding, phase + "_async").side_effect = stalled
    task = asyncio.create_task(case.database.begin_replace_throughput(900))
    try:
        await asyncio.wait_for(entered.wait(), 5)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert cleaned.is_set() and case.operations == before
    for op in phases:
        assert getattr(binding, op + "_async").await_count == int(op in before or op == phase)


@pytest.mark.parametrize("query", [False, True])
def test_internal_empty_page_keeps_deadline_but_next_public_page_starts_fresh(case, query, monkeypatch):
    _advance_on_setup(case, monkeypatch)
    pager = (case.database.query_containers("SELECT * FROM r", timeout=4)
             if query else case.database.list_containers(timeout=4))
    pages = pager.by_page()
    for token, rows in [("p1", []), ("p2", [CONTAINER]), (None, [{"id": "last"}])]:
        case.reply({"DocumentCollections": rows}, headers={"x-ms-continuation": token} if token else {})
    assert case.page(pages) == [CONTAINER]
    assert case.page(pages) == [{"id": "last"}]
    assert [remaining for _, remaining in case.requests] == [3, 2, 3]
    assert [p.settings.query.continuation for p, _ in case.requests] == [None, "p1", "p2"]


@pytest.mark.parametrize("status", [401, 429])
def test_metadata_feed_final_driver_error_preserves_token_and_sends_no_second_request(case, status):
    pages = case.client.list_databases().by_page(continuation_token="saved")
    case.reply({"message": "service denied the page"}, status=status, headers={"x-ms-activity-id": "failed"})
    with pytest.raises(CosmosHttpResponseError) as caught:
        case.page(pages)
    assert caught.value.status_code == status and caught.value.headers["x-ms-activity-id"] == "failed"
    assert pages.continuation_token == "saved"
    with pytest.raises(RuntimeError):
        case.page(pages)
    assert case.operations == ["list_databases"]


def test_metadata_query_snapshots_parameters_and_routing_options_before_iteration(case):
    regions = ["West US"]
    parameters = [{"name": "@id", "value": "original"}]
    options = {"excluded_locations": regions, "priority": "Low", "read_consistency_strategy": "LatestCommitted"}
    pages = case.database.query_containers(
        "SELECT * FROM r WHERE r.id = @id", parameters=parameters,
        **options,
        initial_headers={"x-trace-id": "caller"},
    ).by_page()
    regions[:] = ["East US"]
    parameters[0]["value"] = "changed"
    options["read_consistency_strategy"] = "Default"
    case.reply({"DocumentCollections": [CONTAINER]}, headers={"x-ms-continuation": "last"})
    case.reply({"DocumentCollections": [CONTAINER]})
    assert case.page(pages) == [CONTAINER]
    assert case.page(pages) == [CONTAINER]
    for prepared, _ in case.requests:
        assert prepared.headers["x-trace-id"] == "caller"
        assert prepared.settings.excluded_locations == ("West US",) and prepared.settings.priority == "Low"
        assert prepared.settings.read_consistency_strategy == "LatestCommitted"
        assert json.loads(prepared.body_bytes)["parameters"] == [{"name": "@id", "value": "original"}]


@pytest.mark.parametrize("kind", ["databases", "containers"])
def test_metadata_fetch_spans_belong_to_the_caller_and_cover_each_page(case, recording, kind):
    """An empty first page and a second page with results each get their own fetch span, under the caller's span."""
    trace, _, exporter = recording
    owner, field = (case.client, "Databases") if kind == "databases" else (case.database, "DocumentCollections")
    operation = "list_" + kind
    pager = getattr(owner, operation)(tracing_options={"enabled": True})
    exporter.clear()
    with trace.get_tracer("test").start_as_current_span("caller") as caller:
        pages = pager.by_page()
        case.reply({field: []}, headers={"x-ms-continuation": "next"})
        case.reply({field: [{"id": "last"}]})
        assert case.page(pages) == [{"id": "last"}]
    span_name = ("CosmosClient" if kind == "databases" else "DatabaseProxy") + "." + operation + ".fetch"
    fetches = [span for span in exporter.get_finished_spans() if span.name == span_name]
    assert len(fetches) == 2
    assert all(span.parent == caller.context for span in fetches)


@pytest.mark.parametrize("kind", ["database", "container"])
def test_proxy_getter_preserves_id_and_uses_calling_connection_without_io(case, kind):
    other = ResourceCase(case.asynchronous)
    if kind == "database":
        getter, original = case.client.get_database_client, other.database
    else:
        getter = case.database.get_container_client
        original = other.client.get_database_client("other").get_container_client("orders")
    rebound = getter(original)
    assert rebound is not original and rebound.id == original.id
    assert rebound.client_connection is case.connection and original.client_connection is other.connection
    if kind == "container":
        assert rebound.container_link == "dbs/sales/colls/orders"
        assert original.container_link == "dbs/other/colls/orders"
    for value in (0, False, "00123"):
        properties = UserDict(id=value)
        assert getter(properties).id == str(value)
        assert properties == {"id": value}
    for invalid, error in [("", ValueError), ({"id": None}, ValueError), ({}, KeyError), (None, TypeError)]:
        with pytest.raises(error):
            getter(invalid)
    opposite = ResourceCase(not case.asynchronous)
    with pytest.raises(TypeError):
        getter(opposite.database if kind == "database" else opposite.container)
    for client in (case, other, opposite):
        client.backend._acquire.assert_not_called()


@pytest.mark.parametrize("auth", ["account-key", "token-credential"])
def test_management_listing_opens_driver_with_configured_credential_and_regions(case, monkeypatch, auth):
    binding, _ = case.backend._acquire.return_value
    del case.backend._acquire
    binding._request_settings_schema = _request_settings_schema
    monkeypatch.setitem(sys.modules, "azure.cosmos._rust", binding)
    scope = "https://cosmos.example.invalid/.default"
    token = object()
    credential = SimpleNamespace(get_token=(AsyncMock if case.asynchronous else Mock)(return_value=token))
    connection = case.connection
    connection.url_connection = "https://example.invalid/"
    connection.master_key = "ZmFrZQ==" if auth == "account-key" else None
    connection.aad_credentials = credential if auth == "token-credential" else None
    connection.connection_policy = policy = ConnectionPolicy()
    policy.PreferredLocations, policy.ExcludedLocations = ["East US", "West US"], ["West US"]
    connection.availability_strategy = None
    handle = object()

    def open_driver(endpoint, key, settings, *credentials):
        assert endpoint == connection.url_connection and key == connection.master_key
        assert settings.preferred_locations == ("East US", "West US") and settings.excluded_locations == ("West US",)
        if auth == "account-key":
            assert credentials == ()
        else:
            selected, = credentials
            actual = selected._start_token_request(scope).result(5) if case.asynchronous else selected.get_token(scope)
            assert actual is token
        return handle

    binding.acquire_driver_handle = Mock(side_effect=open_driver)
    binding.release_driver_handle = Mock()
    case.reply({"Databases": [DATABASE]})
    try:
        assert case.page(case.client.list_databases().by_page()) == [DATABASE]
    finally:
        case.backend.close()
    binding.acquire_driver_handle.assert_called_once()
    binding.release_driver_handle.assert_called_once_with(handle)
    if auth == "token-credential":
        credential.get_token.assert_called_once_with(scope)


def test_stale_rid_error_after_offer_write_is_never_replayed(case):
    case.reply(CONTAINER)
    case.reply({"Offers": [OFFER]})
    code = SubStatusCodes.COLLECTION_RID_MISMATCH
    case.reply({"message": "stale after write"}, status=400, substatus=code, headers={"x-ms-substatus": str(code)})
    with pytest.raises(CosmosHttpResponseError) as caught:
        case.call(case.container.begin_replace_throughput(1000))
    assert caught.value.sub_status == code
    assert case.operations == ["read_container", "get_throughput", "replace_throughput"]


def test_autoscale_replacement_preserves_zero_increment_and_never_switches_modes(case):
    original = {**OFFER, "content": {"offerAutopilotSettings": {"maxThroughput": 4000}}}
    expected = {**OFFER, "content": {"offerAutopilotSettings": {
        "maxThroughput": 8000, "autoUpgradePolicy": {"throughputPolicy": {"incrementPercent": 0}},
    }}}
    case.reply(DATABASE)
    case.reply({"Offers": [original]})
    case.reply(expected)
    poller = case.call(case.database.begin_replace_throughput(
        ThroughputProperties(auto_scale_max_throughput=8000, auto_scale_increment_percent=0),
    ))
    result = case.call(poller.result())
    assert result.auto_scale_max_throughput == 8000 and result.auto_scale_increment_percent == 0
    assert json.loads(case.requests[-1][0].body_bytes) == expected

    case.reply({"Offers": [expected]})
    with pytest.raises(ValueError, match="autoscale"):
        case.call(case.database.begin_replace_throughput(1000))
    assert case.operations.count("replace_throughput") == 1
