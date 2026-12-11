# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Offline database, container, throughput and metadata feed contracts."""

import asyncio
import json
import logging
import sys
import time
import warnings
from collections import UserDict
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from azure.core import MatchConditions
from azure.cosmos import PartitionKey, ThroughputProperties
from azure.cosmos._backend.request_settings import _request_settings_schema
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
        (client.create_database, (db.id,)), (client.create_database_if_not_exists, (db.id,)),
        (db.read, ()), (client.delete_database, (db.id,)),
        (client.list_databases, ()), (client.query_databases, ("SELECT * FROM c",)),
        (db.create_container, definition), (db.create_container_if_not_exists, definition),
        (container.read, ()), (db.replace_container, definition), (db.delete_container, (container.id,)),
        (db.list_containers, ()), (db.query_containers, ("SELECT * FROM c",)),
        (db.get_throughput, ()), (db.replace_throughput, (800,)),
        (container.get_throughput, ()), (container.replace_throughput, (800,)),
    ):
        with pytest.raises(TypeError, match=option):
            case.call(operation(*args, **{option: None}))
    assert not case.requests


def test_create_read_and_delete_database(case):
    case.reply(DATABASE, status=201)
    hook = Mock()
    proxy, properties = case.call(case.client.create_database(
        DATABASE["id"], return_properties=True, offer_throughput=800, response_hook=hook,
    ))
    assert proxy.id == DATABASE["id"] and properties == DATABASE
    assert properties.get_response_headers()["etag"] == '"v1"'
    assert json.loads(case.requests[0][0].body_bytes) == {"id": DATABASE["id"]}
    hook.assert_called_once()
    case.reply(DATABASE)
    assert case.call(proxy.read()) == DATABASE
    case.reply(status=204)
    assert case.call(case.client.delete_database(proxy)) is None
    assert case.operations == ["create_database", "read_database", "delete_database"]


def test_container_crud_preserves_payload_and_properties(case):
    case.reply(CONTAINER, status=201)
    proxy = case.call(case.database.create_container(CONTAINER["id"], partition_key=PartitionKey("/pk")))
    create = json.loads(case.requests[-1][0].body_bytes)
    assert create["id"] == proxy.id and create["partitionKey"]["paths"] == ["/pk"]
    case.reply(CONTAINER)
    assert case.call(proxy.read()) == CONTAINER
    replaced = {**CONTAINER, "defaultTtl": 60}
    case.reply(replaced)
    _, properties = case.call(case.database.replace_container(
        proxy, PartitionKey("/pk"), default_ttl=60, return_properties=True,
    ))
    assert properties == replaced and json.loads(case.requests[-1][0].body_bytes)["defaultTtl"] == 60
    case.reply(status=204)
    assert case.call(case.database.delete_container(proxy)) is None
    assert case.operations == ["create_container", "read_container", "replace_container", "delete_container"]


@pytest.mark.parametrize("initial", [{}, {"x-ms-cosmos-throughput-bucket": "3"}])
def test_zero_throughput_bucket_overrides_client_default_and_initial_header(case, initial):
    header = "x-ms-cosmos-throughput-bucket"
    case.connection.default_headers[header] = 7
    case.reply(CONTAINER)
    case.call(case.container.read(throughput_bucket=0, initial_headers=initial))
    (prepared, _), = case.requests
    assert prepared.settings.throughput_bucket == 0
    assert header not in prepared.headers


@pytest.mark.parametrize("kind", ["database", "container"])
def test_if_not_exists_reads_existing_resource_on_conflict(case, kind):
    case.reply({"message": "not found"}, status=404)
    case.reply({"message": "already exists"}, status=409)
    properties = DATABASE if kind == "database" else CONTAINER
    case.reply(properties)
    if kind == "database":
        op = case.client.create_database_if_not_exists(properties["id"], return_properties=True)
    else:
        op = case.database.create_container_if_not_exists(
            properties["id"], partition_key=PartitionKey("/pk"), return_properties=True,
        )
    proxy, actual = case.call(op)
    assert proxy.id == properties["id"] and actual == properties
    assert case.operations == ["read_" + kind, "create_" + kind, "read_" + kind]


@pytest.mark.parametrize("eventually_ready", [True, False])
def test_container_create_in_progress_rereads_only_within_retry_limit(case, monkeypatch, eventually_ready):
    sleeper = AsyncMock() if case.asynchronous else Mock()
    monkeypatch.setattr(asyncio if case.asynchronous else time, "sleep", sleeper)
    case.reply(status=404)
    case.reply(status=409)
    code = SubStatusCodes.CONTAINER_CREATE_IN_PROGRESS
    for _ in range(1 if eventually_ready else 10):
        case.reply(status=404, substatus=code, headers={"x-ms-substatus": str(code)})
    hook = Mock()
    if eventually_ready:
        case.reply(CONTAINER)
        proxy = case.call(case.database.create_container_if_not_exists("orders", PartitionKey("/pk"), response_hook=hook))
        assert proxy.id == "orders"
        hook.assert_called_once()
        assert sleeper.call_count == 1
    else:
        with pytest.raises(CosmosResourceNotFoundError) as caught:
            case.call(case.database.create_container_if_not_exists("orders", PartitionKey("/pk"), response_hook=hook))
        assert caught.value.sub_status == code
        hook.assert_not_called()
        assert sleeper.call_count == 9
    assert case.operations.count("create_container") == 1 and not case.replies


def test_missing_database_race_winner_raises_final_error_without_another_create(case):
    for status in (404, 409, 404):
        case.reply(status=status, headers={"x-ms-activity-id": f"step-{len(case.replies)}"})
    hook = Mock()
    with pytest.raises(CosmosResourceNotFoundError) as caught:
        case.call(case.client.create_database_if_not_exists("sales", response_hook=hook))
    assert caught.value.headers["x-ms-activity-id"] == "step-2"
    assert case.operations == ["read_database", "create_database", "read_database"]
    hook.assert_not_called()


def _advance_on_setup(case, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])
    acquired = case.backend._acquire.return_value

    def acquire(*args):
        now[0] += 1
        return acquired

    case.backend._acquire.side_effect = acquire


def test_if_not_exists_limits_each_attempt_to_time_left(case, monkeypatch):
    _advance_on_setup(case, monkeypatch)
    case.reply(status=404)
    case.reply(status=409)
    case.reply(DATABASE)
    assert case.call(case.client.create_database_if_not_exists("sales", timeout=5)).id == "sales"
    assert [remaining for _, remaining in case.requests] == [4, 3, 2]


@pytest.mark.parametrize("operation", ["create_database", "read_database"])
def test_management_timeout_includes_copying_options(case, monkeypatch, operation):
    now = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])

    class SlowHeaders(dict):
        def __deepcopy__(self, _memo):
            now[0] += 3
            return dict(self)

    options = {"timeout": 1, "request_options": {"initialHeaders": SlowHeaders({"x-custom": "value"})}}
    case.reply(DATABASE)
    with pytest.raises(CosmosClientTimeoutError):
        case.call(case.client.create_database("sales", **options) if operation == "create_database"
                  else case.database.read(**options))
    assert not case.requests


def test_explicit_none_uses_client_timeout_instead_of_nested_timeout(case, monkeypatch):
    case = ResourceCase(case.asynchronous, timeout=5)
    _advance_on_setup(case, monkeypatch)
    case.reply(DATABASE)
    case.call(case.database.read(timeout=None, request_options={"timeout": 12}))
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


def test_not_modified_read_keeps_metadata_and_reports_empty_body_to_hook(case):
    case.reply(CONTAINER)
    case.call(case.container.read())
    cache = case.connection._container_properties_cache
    before = cache[case.container.container_link].copy()
    hook = Mock()
    case.reply(status=304)
    result = case.call(case.container.read(etag='"v1"', match_condition=MatchConditions.IfModified,
                                          response_hook=hook))
    assert result == {} and result.get_response_headers()["etag"] == '"v1"'
    assert hook.call_args.args[1] is None
    assert cache[case.container.container_link] == before


def test_conditional_container_delete_preserves_etag_and_input_options(case):
    options = {"initialHeaders": {"x-trace": "from-caller"}}
    case.reply(status=204)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        case.call(case.database.delete_container(
            case.container, request_options=options, etag='"v1"', match_condition=MatchConditions.IfNotModified,
        ))
    (prepared, _), = case.requests
    assert prepared.settings.item.if_match == '"v1"'
    assert options == {"initialHeaders": {"x-trace": "from-caller"}}
    assert not [w for w in caught if issubclass(w.category, DeprecationWarning)]


def test_empty_container_create_reads_back_properties_without_resending_create_settings(case, monkeypatch):
    _advance_on_setup(case, monkeypatch)
    case.reply(status=201)
    case.reply(CONTAINER)
    hook = Mock()
    _, props = case.call(case.database.create_container(
        CONTAINER["id"], PartitionKey("/pk"), return_properties=True, offer_throughput=800,
        timeout=5, initial_headers={"x-trace": "abcd"}, response_hook=hook,
    ))
    assert props == CONTAINER and case.operations == ["create_container", "read_container"]
    create, read = case.requests
    assert [create[1], read[1]] == [4, 3]
    assert create[0].settings.resource.offer_throughput == 800
    assert read[0].settings.resource.offer_throughput is None
    assert [p.headers.get("x-trace") for p, _ in case.requests] == ["abcd", "abcd"]
    hook.assert_called_once()


@pytest.mark.parametrize("operation", ["read_database", "delete_database", "read_container", "create_container",
                                       "create_container_if_not_exists", "replace_container", "delete_container"])
@pytest.mark.parametrize("options,expected", [
    ({"request_options": {"timeout": 12}}, 12),
    ({"timeout": 8, "request_options": {"timeout": 12}}, 8),
    ({"feed_options": {"timeout": 4}}, 4),
])
def test_nested_timeout_controls_request_and_remaining_deadline(case, operation, options, expected, monkeypatch):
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


@pytest.mark.parametrize("kind", ["database", "container"])
@pytest.mark.parametrize("operation", ["read", "get_throughput", "replace_throughput"])
@pytest.mark.parametrize("diagnostics", [False, True], ids=["per-call-debug", "client-info"])
def test_per_call_logger_gets_one_line_then_client_settings_resume(case, kind, operation, diagnostics, caplog):
    default = logging.getLogger("cosmos.test.resource.client")
    override = logging.getLogger("cosmos.test.resource.override")
    caplog.set_level(logging.DEBUG)
    case = ResourceCase(case.asynchronous, logger=default, enable_diagnostics_logging=diagnostics)
    proxy, properties = (case.database, DATABASE) if kind == "database" else (case.container, CONTAINER)
    case.reply(properties)
    if operation != "read":
        case.reply({"Offers": [OFFER]})
    args = ()
    if operation == "replace_throughput":
        case.reply(OFFER)
        args = (800,)
    case.call(getattr(proxy, operation)(*args, logger=override, logging_enable=not diagnostics))
    case.reply(properties)
    case.call(proxy.read())
    logs = [(r.name, r.levelno, r.operation_type) for r in caplog.records if hasattr(r, "operation_type")]
    name = "read_" + kind if operation == "read" else operation
    expected = [(override.name, logging.INFO if diagnostics else logging.DEBUG, name)]
    if diagnostics:
        expected.append((default.name, logging.INFO, "read_" + kind))
    assert logs == expected


@pytest.mark.parametrize("kind", ["databases", "containers"])
@pytest.mark.parametrize("query", [False, True], ids=["list", "query"])
def test_metadata_pagers_are_lazy_independent_and_resume_from_service_token(case, kind, query):
    owner = case.client if kind == "databases" else case.database
    field = "Databases" if kind == "databases" else "DocumentCollections"
    operation = ("query_" if query else "list_") + kind
    hook = Mock()
    parameters = [{"name": "@id", "value": "a"}]
    args = {"query": "SELECT * FROM r WHERE r.id = @id", "parameters": parameters} if query else {}
    feed = getattr(owner, operation)(**args, max_item_count=1, response_hook=hook)
    first, second = feed.by_page(), feed.by_page(continuation_token="resume")
    assert not case.requests
    for pager, token, rows in [(first, "next", [{"id": "a"}]), (second, None, [{"id": "b"}]),
                               (first, None, [{"id": "c"}])]:
        case.reply({field: rows}, headers={"x-ms-continuation": token} if token else {})
        assert case.page(pager) == rows
        assert pager.continuation_token == token
    assert hook.call_count == 3 and case.operations == [operation] * 3
    assert [p.settings.query.continuation for p, _ in case.requests] == [None, "resume", "next"]
    for prepared, _ in case.requests:
        assert prepared.settings.query.max_item_count == 1
        if query:
            assert json.loads(prepared.body_bytes) == args
        else:
            assert not prepared.body_bytes


def test_scalar_projection_and_hook_cannot_overwrite_continuation(case):
    def hook(headers, pager):
        headers.clear()
        case.connection.last_response_headers = {"x-ms-continuation": "not-the-service-token"}

    pages = case.database.query_containers(query="SELECT VALUE r.id FROM r", response_hook=hook).by_page()
    case.reply({"DocumentCollections": ["str", 2, None]}, headers={"x-ms-continuation": "next"})
    assert case.page(pages) == ["str", 2, None]
    assert pages.continuation_token == "next"
    case.reply({"DocumentCollections": []})
    with pytest.raises(StopAsyncIteration if case.asynchronous else StopIteration):
        case.page(pages)
    assert pages.continuation_token is None


def test_metadata_hook_failure_keeps_previous_token_and_stops_pager(case):
    hook = Mock()
    pages = case.client.list_databases(response_hook=hook).by_page()
    case.reply({"Databases": [DATABASE]}, headers={"x-ms-continuation": "next"})
    assert case.page(pages) == [DATABASE]
    hook.side_effect = ValueError("from hook")
    case.reply({"Databases": [{"id": "last"}]})
    with pytest.raises(ValueError, match="from hook"):
        case.page(pages)
    assert pages.continuation_token == "next"
    with pytest.raises(RuntimeError):
        case.page(pages)
    assert len(case.requests) == 2


def test_metadata_empty_page_with_same_token_stops_instead_of_looping(case):
    pages = case.database.list_containers().by_page(continuation_token="stuck")
    case.reply({"DocumentCollections": []}, headers={"x-ms-continuation": "stuck"})
    with pytest.raises(RuntimeError):
        case.page(pages)
    assert len(case.requests) == 1


@pytest.mark.parametrize("signal", [StopIteration, StopAsyncIteration])
def test_listing_hook_cannot_signal_end_of_results(case, signal):
    error = signal("hook failed")
    pages = case.client.list_databases(response_hook=Mock(side_effect=error)).by_page()
    case.reply({"Databases": [DATABASE]})
    with pytest.raises(RuntimeError, match="iteration-stop") as raised:
        case.page(pages)
    assert raised.value.__cause__ is error
    assert case.operations == ["list_databases"]


@pytest.mark.parametrize("scope", ["operation", "page"])
@pytest.mark.parametrize("kind", ["databases", "containers"])
def test_metadata_timeout_scope_controls_whether_setup_counts(case, monkeypatch, scope, kind):
    now = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])

    class SlowHeaders(dict):
        def __deepcopy__(self, _memo):
            now[0] += 3
            return dict(self)

    listing, field, row = ((case.client.list_databases, "Databases", DATABASE) if kind == "databases"
                           else (case.database.list_containers, "DocumentCollections", CONTAINER))
    pages = listing(request_options={
        "timeout": 1, "timeoutScope": scope, "initialHeaders": SlowHeaders({"x-custom": "value"}),
    }).by_page()
    case.reply({field: [row]})
    if scope == "operation":
        with pytest.raises(CosmosClientTimeoutError):
            case.page(pages)
        assert not case.requests
    else:
        assert case.page(pages) == [row]
        assert case.requests[0][1] == 1


@pytest.mark.parametrize("query", [None, "SELECT * FROM c"])
@pytest.mark.parametrize("options", [
    {"content_type": None},
    {"request_options": {"contentType": "text/plain"}},
    {"feed_options": {"contentType": "text/plain"}},
    {"request_options": {}, "feed_options": {"content_type": False}},
])
@pytest.mark.parametrize("kind", ["databases", "containers"])
def test_resource_query_rejects_content_type_before_iteration(case, query, options, kind):
    query_resources = case.client.query_databases if kind == "databases" else case.database.query_containers
    with pytest.raises(TypeError, match="content_type"):
        query_resources(query, **options)
    assert not case.requests


@pytest.mark.parametrize("option", ["availability_strategy", "availabilityStrategy"])
def test_metadata_feeds_reject_shadowed_availability_strategy(case, option):
    for feed, args in ((case.client.query_databases, (None,)), (case.database.query_containers, ("SELECT * FROM c",)),
                       (case.client.list_databases, ()), (case.database.list_containers, ())):
        with pytest.raises(TypeError, match="availability_strategy"):
            feed(*args, request_options={}, feed_options={option: None})
    case.backend._acquire.assert_not_called()


def test_metadata_query_rejects_timeout_that_rounds_up_to_limit(case):
    for query_resources in (case.client.query_databases, case.database.query_containers):
        with pytest.raises(ValueError, match="timeout"):
            query_resources("SELECT * FROM c", timeout=2**64 - 1)
    case.backend._acquire.assert_not_called()


def test_database_listing_still_accepts_content_type(case):
    case.reply({"Databases": [DATABASE]})
    pages = case.client.list_databases(content_type="application/json").by_page()
    assert case.page(pages) == [DATABASE]
    assert case.requests[0][0].settings.resource.content_type == "application/json"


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
    ({"feed_options": {"maxItemCount": -2}}, ValueError),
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
    pages = case.client.list_databases(feed_options=options).by_page()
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
    hook = Mock()
    result = case.call(proxy.replace_throughput(1200, response_hook=hook))
    assert result.offer_throughput == 1200 and result.get_response_headers()["etag"] == "replaced"
    assert case.operations == ["read_" + kind, "get_throughput", "replace_throughput"]
    assert json.loads(case.requests[1][0].body_bytes)["parameters"][0]["value"] == props["_self"]
    replacement = case.requests[2][0]
    assert replacement.item_id == OFFER["id"]
    assert json.loads(replacement.body_bytes) == {**OFFER, "content": {"offerThroughput": 1200}}
    hook.assert_called_once()


@pytest.mark.parametrize("kind", ["database", "container"])
def test_replace_throughput_expired_budget_prevents_write(case, kind, monkeypatch):
    _advance_on_setup(case, monkeypatch)
    proxy, props = (case.database, DATABASE) if kind == "database" else (case.container, CONTAINER)
    case.reply(props)
    case.reply({"Offers": [OFFER]})
    hook = Mock()
    with pytest.raises(CosmosClientTimeoutError):
        case.call(proxy.replace_throughput(1000, timeout=3, response_hook=hook))
    assert case.operations == ["read_" + kind, "get_throughput"]
    assert [remaining for _, remaining in case.requests] == [2, 1]
    hook.assert_not_called()


@pytest.mark.parametrize("kind", ["database", "container"])
@pytest.mark.parametrize("options", [{"request_options": {"sessionToken": "token"}}, {"max_item_count": 1},
                                     {"read_consistency_strategy": "Session"}, {"priority": "Low"},
                                     {"feed_options": {"throughputBucket": 7}}])
def test_invalid_throughput_options_fail_before_metadata_lookup(case, kind, options):
    proxy = case.database if kind == "database" else case.container
    with pytest.raises(TypeError):
        case.call(proxy.get_throughput(**options))
    assert not case.requests


def test_async_hook_rejected_before_resource_request(case):
    async def hook(*args):
        raise AssertionError("an unsupported hook must not be called")

    with pytest.raises(TypeError):
        case.call(case.database.read(response_hook=hook))
    assert not case.requests


@pytest.mark.parametrize("changed", [True, False])
def test_missing_offer_refreshes_container_identity_at_most_once(case, changed, caplog):
    new = {**CONTAINER, "_rid": "new", "_self": "dbs/db/colls/new/"} if changed else CONTAINER
    case.reply(CONTAINER)
    case.reply({"Offers": []})
    case.reply(new)
    hook = Mock()
    if changed:
        logger = logging.getLogger("cosmos.test.resource.recovered")
        caplog.set_level(logging.DEBUG, logger=logger.name)
        case.reply({"Offers": [OFFER]})
        result = case.call(case.container.get_throughput(response_hook=hook, logger=logger, logging_enable=True))
        assert result.offer_throughput == 800
        hook.assert_called_once()
        assert [(r.operation_type, r.levelno) for r in caplog.records if r.name == logger.name] == [
            ("get_throughput", logging.DEBUG)]
    else:
        with pytest.raises(CosmosResourceNotFoundError) as caught:
            case.call(case.container.get_throughput(response_hook=hook))
        assert caught.value.sub_status == SubStatusCodes.THROUGHPUT_OFFER_NOT_FOUND
        hook.assert_not_called()
    queries = [json.loads(p.body_bytes)["parameters"][0]["value"] for p, _ in case.requests
               if p.op == "get_throughput"]
    assert queries == ([CONTAINER["_self"], new["_self"]] if changed else [CONTAINER["_self"]])
    assert case.operations.count("read_container") == 2


@pytest.mark.parametrize("status,substatus", [(400, SubStatusCodes.COLLECTION_RID_MISMATCH),
                                             (404, SubStatusCodes.THROUGHPUT_OFFER_NOT_FOUND)])
def test_offer_lookup_refreshes_after_stale_resource_status(case, status, substatus):
    new = {**CONTAINER, "_rid": "new", "_self": "dbs/db/colls/new/"}
    case.reply(CONTAINER)
    case.reply({"message": "stale resource"}, status=status, substatus=substatus,
               headers={"x-ms-substatus": str(substatus)})
    case.reply(new)
    case.reply({"Offers": [OFFER]})
    case.reply({**OFFER, "content": {"offerThroughput": 1200}})
    assert case.call(case.container.replace_throughput(1200)).offer_throughput == 1200
    queries = [p for p, _ in case.requests if p.op == "get_throughput"]
    assert [json.loads(p.body_bytes)["parameters"][0]["value"] for p in queries] == [CONTAINER["_self"], new["_self"]]
    assert case.operations.count("replace_throughput") == 1
    assert case.requests[-1][0].settings.resource.container_rid == new["_rid"]


def test_resource_failure_preserves_service_error_and_skips_response_hook(case):
    case.reply({"message": "forbidden"}, status=403, headers={"x-ms-activity-id": "forbidden-id"})
    hook = Mock()
    with pytest.raises(CosmosHttpResponseError) as caught:
        case.call(case.database.read(response_hook=hook))
    assert caught.value.status_code == 403
    assert caught.value.headers["x-ms-activity-id"] == "forbidden-id"
    hook.assert_not_called()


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
    hook = Mock()
    with pytest.raises(CosmosHttpResponseError) as caught:
        case.call(case.container.replace_throughput(900, response_hook=hook))
    assert caught.value.status_code == status and caught.value.headers["x-ms-activity-id"] == "last"
    assert case.operations == operations
    hook.assert_not_called()


@pytest.mark.parametrize("replace", [False, True])
def test_customer_throughput_hook_failure_is_not_a_recovery_signal(case, replace):
    case.reply(CONTAINER)
    case.reply({"Offers": [OFFER]})
    error = CosmosResourceNotFoundError(status_code=404, sub_status=SubStatusCodes.THROUGHPUT_OFFER_NOT_FOUND)
    hook = Mock(side_effect=error)
    if replace:
        case.reply(OFFER)
    with pytest.raises(CosmosResourceNotFoundError) as caught:
        case.call(case.container.replace_throughput(800, response_hook=hook) if replace
                  else case.container.get_throughput(response_hook=hook))
    assert caught.value is error
    assert case.operations == ["read_container", "get_throughput"] + (["replace_throughput"] if replace else [])
    hook.assert_called_once()


@pytest.mark.parametrize("kind", ["database", "container"])
def test_cold_offer_lookup_uses_client_timeout_and_stops_after_metadata_times_out(case, kind):
    case = ResourceCase(case.asynchronous, timeout=5)
    owner = case.container if kind == "container" else case.database
    binding, _ = case.backend._acquire.return_value
    read = getattr(binding, f"read_{kind}" + ("_async" if case.asynchronous else ""))
    timeout = TimeoutError("metadata timed out")
    read.side_effect = timeout
    hook = Mock()
    with pytest.raises(CosmosClientTimeoutError) as caught:
        case.call(owner.get_throughput(response_hook=hook))
    assert caught.value.__cause__ is timeout
    assert read.call_args.args[1].settings.timeout_seconds == 5
    assert 0 < read.call_args.kwargs["timeout_seconds"] <= 5
    case.backend._acquire.assert_called_once()
    hook.assert_not_called()


def test_offer_lookup_timeout_raises_client_timeout(case):
    case.reply(DATABASE)
    binding, _ = case.backend._acquire.return_value
    lookup = getattr(binding, "get_throughput_async" if case.asynchronous else "get_throughput")
    timeout = TimeoutError("offer lookup timed out")
    lookup.side_effect = timeout
    with pytest.raises(CosmosClientTimeoutError) as caught:
        case.call(case.database.get_throughput(timeout=1))
    assert caught.value.__cause__ is timeout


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
    hook = Mock()
    with pytest.raises(CosmosClientTimeoutError):
        case.call(case.container.replace_throughput(1000, timeout=1, response_hook=hook))
    lock.acquire.assert_called_once()
    lock.release.assert_called_once()
    zero_requests.assert_not_called()
    hook.assert_not_called()


@pytest.mark.parametrize("kind", ["database", "container"])
def test_conditional_read_gives_hook_isolated_headers_and_none_for_304(case, kind):
    owner = case.container if kind == "container" else case.database
    case.reply(status=304, headers={"x-ms-activity-id": "conditional"})

    def hook(headers, body):
        assert body is None and headers["ETag"] == '"v1"'
        headers.clear()

    result = case.call(owner.read(etag='"v1"', match_condition=MatchConditions.IfModified, response_hook=hook))
    assert result == {} and result.get_response_headers()["x-ms-activity-id"] == "conditional"
    assert case.requests[0][0].settings.item.if_none_match == '"v1"'


def test_conflicting_condition_sources_rejected_before_io(case):
    with pytest.raises((TypeError, ValueError)):
        case.call(case.database.delete_container(
            case.container, etag='"v1"', match_condition=MatchConditions.IfNotModified,
            request_options={"initialHeaders": {"IF-MATCH": '"v2"'}},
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


@pytest.mark.asyncio
@pytest.mark.parametrize("phase", ["read_database", "get_throughput", "replace_throughput"])
async def test_cancelling_throughput_workflow_waits_for_current_phase_and_skips_hook(phase):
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
    hook = Mock()
    task = asyncio.create_task(case.database.replace_throughput(900, response_hook=hook))
    try:
        await asyncio.wait_for(entered.wait(), 5)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert cleaned.is_set() and case.operations == before
    for op in phases:
        assert getattr(binding, op + "_async").await_count == int(op in before or op == phase)
    hook.assert_not_called()


@pytest.mark.parametrize("query", [False, True])
def test_internal_empty_page_keeps_deadline_but_next_public_page_starts_fresh(case, query, monkeypatch):
    _advance_on_setup(case, monkeypatch)
    hooks = Mock()
    pager = (case.database.query_containers("SELECT * FROM r", timeout=4, response_hook=hooks)
             if query else case.database.list_containers(timeout=4, response_hook=hooks))
    pages = pager.by_page()
    for token, rows in [("p1", []), ("p2", [CONTAINER]), (None, [{"id": "last"}])]:
        case.reply({"DocumentCollections": rows}, headers={"x-ms-continuation": token} if token else {})
    assert case.page(pages) == [CONTAINER]
    assert case.page(pages) == [{"id": "last"}]
    assert [remaining for _, remaining in case.requests] == [3, 2, 3]
    assert [p.settings.query.continuation for p, _ in case.requests] == [None, "p1", "p2"]
    assert hooks.call_count == 3


@pytest.mark.parametrize("status", [401, 429])
def test_metadata_feed_final_driver_error_preserves_token_and_sends_no_second_request(case, status):
    hook = Mock()
    pages = case.client.list_databases(response_hook=hook).by_page(continuation_token="saved")
    case.reply({"message": "service denied the page"}, status=status, headers={"x-ms-activity-id": "failed"})
    with pytest.raises(CosmosHttpResponseError) as caught:
        case.page(pages)
    assert caught.value.status_code == status and caught.value.headers["x-ms-activity-id"] == "failed"
    assert pages.continuation_token == "saved"
    with pytest.raises(RuntimeError):
        case.page(pages)
    assert case.operations == ["list_databases"]
    hook.assert_not_called()


def test_metadata_query_snapshots_parameters_and_routing_options_before_iteration(case):
    regions = ["West US"]
    parameters = [{"name": "@id", "value": "original"}]
    options = {"excludedLocations": regions, "priorityLevel": "Low", "read_consistency_strategy": "LatestCommitted"}
    pages = case.database.query_containers(
        "SELECT * FROM r WHERE r.id = @id", parameters=parameters,
        feed_options=options,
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
    hook = Mock()
    pager = getattr(owner, operation)(response_hook=hook, tracing_options={"enabled": True})
    exporter.clear()
    with trace.get_tracer("test").start_as_current_span("caller") as caller:
        pages = pager.by_page()
        case.reply({field: []}, headers={"x-ms-continuation": "next"})
        case.reply({field: [{"id": "last"}]})
        assert case.page(pages) == [{"id": "last"}]
    span_name = ("CosmosClient" if kind == "databases" else "DatabaseProxy") + "." + operation + ".fetch"
    fetches = [span for span in exporter.get_finished_spans() if span.name == span_name]
    assert len(fetches) == hook.call_count == 2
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


def test_concurrent_create_if_absent_has_one_winner_and_one_final_hook_per_caller(case):
    workers = 8
    counts = {"read_container": 0, "create_container": 0}
    lock, thread_gate = Lock(), Barrier(workers)
    hooks = [Mock() for _ in range(workers)]
    binding, _ = case.backend._acquire.return_value

    def arrive(op):
        with lock:
            counts[op] += 1
            return counts[op]

    def response(op, ix):
        status = (404 if ix <= workers else 200) if op == "read_container" else (201 if ix == 1 else 409)
        body = CONTAINER if status < 400 else {"message": "missing" if status == 404 else "already created"}
        return status, 0, {"x-ms-activity-id": f"{op}-{ix}"}, json.dumps(body).encode(), None

    def invoke(hook):
        return case.database.create_container_if_not_exists(
            "orders", PartitionKey("/pk"), return_properties=True, response_hook=hook,
        )

    async def concurrent_async():
        gate = asyncio.Event()

        async def send(handle, prepared, **kwargs):
            op, ix = prepared.op, arrive(prepared.op)
            if op == "read_container" and ix <= workers:
                if ix == workers:
                    gate.set()
                await asyncio.wait_for(gate.wait(), 5)
            return response(op, ix)

        binding.read_container_async.side_effect = binding.create_container_async.side_effect = send
        return await asyncio.gather(*(invoke(hook) for hook in hooks))

    def send_sync(handle, prepared, **kwargs):
        op, ix = prepared.op, arrive(prepared.op)
        if op == "read_container" and ix <= workers:
            thread_gate.wait(5)
        return response(op, ix)

    if case.asynchronous:
        results = asyncio.run(concurrent_async())
    else:
        binding.read_container.side_effect = binding.create_container.side_effect = send_sync
        with ThreadPoolExecutor(workers) as pool:
            results = list(pool.map(invoke, hooks))
    assert counts == {"read_container": 2 * workers - 1, "create_container": workers}
    for (proxy, properties), hook in zip(results, hooks):
        assert proxy.id == properties["id"] == "orders"
        assert properties["_rid"] == CONTAINER["_rid"] and properties["partitionKey"]["paths"] == ["/pk"]
        hook.assert_called_once()
        headers, body = hook.call_args.args
        assert body == properties and headers["x-ms-activity-id"] == properties.get_response_headers()["x-ms-activity-id"]


def test_stale_rid_error_after_offer_write_is_never_replayed(case):
    case.reply(CONTAINER)
    case.reply({"Offers": [OFFER]})
    code = SubStatusCodes.COLLECTION_RID_MISMATCH
    case.reply({"message": "stale after write"}, status=400, substatus=code, headers={"x-ms-substatus": str(code)})
    hook = Mock()
    with pytest.raises(CosmosHttpResponseError) as caught:
        case.call(case.container.replace_throughput(1000, response_hook=hook))
    assert caught.value.sub_status == code
    assert case.operations == ["read_container", "get_throughput", "replace_throughput"]
    hook.assert_not_called()


def test_autoscale_replacement_preserves_zero_increment_and_never_switches_modes(case):
    original = {**OFFER, "content": {"offerAutopilotSettings": {"maxThroughput": 4000}}}
    expected = {**OFFER, "content": {"offerAutopilotSettings": {
        "maxThroughput": 8000, "autoUpgradePolicy": {"throughputPolicy": {"incrementPercent": 0}},
    }}}
    case.reply(DATABASE)
    case.reply({"Offers": [original]})
    case.reply(expected)
    result = case.call(case.database.replace_throughput(
        ThroughputProperties(auto_scale_max_throughput=8000, auto_scale_increment_percent=0),
    ))
    assert result.auto_scale_max_throughput == 8000 and result.auto_scale_increment_percent == 0
    assert json.loads(case.requests[-1][0].body_bytes) == expected

    case.reply({"Offers": [expected]})
    hook = Mock()
    with pytest.raises(ValueError, match="autoscale"):
        case.call(case.database.replace_throughput(1000, response_hook=hook))
    assert case.operations.count("replace_throughput") == 1
    hook.assert_not_called()


def test_false_valued_replace_hook_cannot_change_cached_partition_key_or_result(case):
    seen = []

    class Hook:
        def __bool__(self):
            return False

        def __call__(self, headers, body):
            seen.append(body["id"])
            headers.clear()
            body["partitionKey"]["paths"].clear()

    case.reply(CONTAINER)
    proxy, result = case.call(case.database.replace_container(
        case.container, PartitionKey("/pk"), return_properties=True, response_hook=Hook(),
    ))
    assert seen == [CONTAINER["id"]] and result == CONTAINER
    assert result.get_response_headers()["etag"] == '"v1"'
    assert case.connection._container_properties_cache[proxy.container_link]["partitionKey"]["paths"] == ["/pk"]


def test_callback_not_found_is_not_treated_as_another_create_race(case):
    hook_error = CosmosResourceNotFoundError(status_code=404, message="callback failed")
    case.reply(status=404)
    case.reply(CONTAINER, status=201)
    with pytest.raises(CosmosResourceNotFoundError) as caught:
        case.call(case.database.create_container_if_not_exists(
            "orders", PartitionKey("/pk"), response_hook=Mock(side_effect=hook_error),
        ))
    assert caught.value is hook_error
    assert case.operations == ["read_container", "create_container"]
