# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Standalone sync/async read_items contracts over Rust's typed page boundary."""

import asyncio
import inspect
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from azure.cosmos import CosmosList, _operation_deadline
from azure.cosmos._helpers import _read_items
from azure.cosmos._helpers._read_items import partition_key_identity
from azure.cosmos.exceptions import CosmosClientTimeoutError, CosmosHttpResponseError
from azure.cosmos.partition_key import NonePartitionKeyValue, NullPartitionKeyValue, _Undefined

from ._helpers import make_proxy, page


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def mode(request):
    asynchronous = request.param
    return SimpleNamespace(
        asynchronous=asynchronous,
        make=lambda *args, **kwargs: make_proxy(asynchronous, *args, **kwargs),
        run=lambda result: asyncio.run(result) if inspect.isawaitable(result) else result,
        mock=AsyncMock if asynchronous else MagicMock,
    )


def test_order_duplicates_missing_and_empty_pages_rust(mode):
    pairs = [("same", "a"), ("other", "a"), ("same", "b"), ("same", "a"), ("missing", "b")]
    proxy, backend = mode.make([
        page([{"id": "same", "pk": "b", "nested": [1]}], 2, more=True, diagnostics="first"),
        page([], 0.5, more=True, diagnostics="empty"),
        page([{"id": "other", "pk": "a"}, {"id": "same", "pk": "a", "nested": [2]}],
             3, diagnostics="last"),
    ])
    hook = MagicMock()
    result = mode.run(proxy.read_items(pairs, response_hook=hook))
    assert [(row["id"], row["pk"]) for row in result] == pairs[:-1]
    assert result[0] is not result[3] and result[0]["nested"] is not result[3]["nested"]
    assert result.get_response_headers() == {"x-ms-request-charge": "5.5"}
    hook.assert_called_once()
    assert len(backend.calls) == backend.closed == 3
    assert all(call.cursor is backend.calls[0].cursor for call in backend.calls)
    assert all(call.continuation is None for call in backend.calls)


@pytest.mark.parametrize("kind", ["none", "mutating", "false-valued", "raising", "timeout"])
def test_hook_isolated_once_and_never_replayed_rust(mode, kind):
    calls = []
    error = TimeoutError("customer callback") if kind == "timeout" else RuntimeError("customer callback")

    class Hook:
        def __bool__(self):
            return kind != "false-valued"

        def __call__(self, headers, body):
            calls.append(1)
            assert body.get_response_headers() is not headers
            headers["x-ms-request-charge"] = "changed"
            body.get_response_headers()["test"] = "changed"
            body[0]["nested"].append(99)
            body.clear()
            if kind in ("raising", "timeout"):
                raise error

    proxy, backend = mode.make([page([{"id": "a", "pk": "p", "nested": [1]}], 2)])
    hook = None if kind == "none" else Hook()
    if kind in ("raising", "timeout"):
        with pytest.raises(type(error)) as caught:
            mode.run(proxy.read_items([("a", "p")], response_hook=hook, timeout=5))
        assert caught.value is error
    else:
        result = mode.run(proxy.read_items([("a", "p")], response_hook=hook))
        assert result == [{"id": "a", "pk": "p", "nested": [1]}]
        assert result.get_response_headers() == {"x-ms-request-charge": "2.0"}
    assert len(calls) == (0 if kind == "none" else 1)
    assert len(backend.calls) == backend.closed == 1


@pytest.mark.parametrize("pairs", [[], [("a", "p")]], ids=["empty", "nonempty"])
def test_async_response_hook_rejected_before_backend_work_rust(mode, pairs):
    proxy, backend = mode.make()
    hook = AsyncMock()
    with pytest.raises(TypeError, match="read_items response_hook must be synchronous"):
        mode.run(proxy.read_items(pairs, response_hook=hook))
    hook.assert_not_called()
    backend.get_container_metadata.assert_not_called()
    assert not backend.calls


@pytest.mark.parametrize("kwargs", [{"no_response": True}, {"feed_options": {"responsePayloadOnWriteDisabled": None}}])
def test_no_response_error_names_public_option_rust(mode, kwargs):
    proxy, backend = mode.make()
    with pytest.raises(TypeError, match=r"read_items\(\) does not support the 'no_response' option") as error:
        mode.run(proxy.read_items([("a", "p")], **kwargs))
    assert "responsePayloadOnWriteDisabled" not in str(error.value)
    backend.get_container_metadata.assert_not_called()
    assert not backend.calls


def test_empty_input_skips_backend_and_hook_rust(mode):
    proxy, backend = mode.make()
    hook = MagicMock()
    result = mode.run(proxy.read_items([], response_hook=hook))
    assert isinstance(result, CosmosList) and result == []
    assert result.get_response_headers() == {}
    hook.assert_not_called()
    backend.get_container_metadata.assert_not_called()
    backend.create_item_feed_cursor.assert_not_called()
    assert not backend.calls


def test_all_requested_items_missing_still_calls_hook_rust(mode):
    proxy, _ = mode.make([page([], 2)])
    hook = MagicMock()
    result = mode.run(proxy.read_items([("missing", "p")], response_hook=hook))
    assert result == []
    hook.assert_called_once_with({"x-ms-request-charge": "2.0"}, [])


def test_empty_partition_key_rejected_before_backend_work_rust(mode):
    proxy, backend = mode.make()
    hook = MagicMock()
    with pytest.raises(
        ValueError,
        match=r"^read_items requires a full partition key, not an empty component list\.$",
    ):
        mode.run(proxy.read_items([("a", [])], response_hook=hook))
    backend.get_container_metadata.assert_not_called()
    backend.create_item_feed_cursor.assert_not_called()
    assert not backend.calls
    hook.assert_not_called()


@pytest.mark.parametrize("items,kwargs,error", [
    (None, {}, TypeError), ("ab", {}, TypeError), ([("a",)], {}, TypeError),
    ([("a", "p", "extra")], {}, TypeError), ([(3, "p")], {}, TypeError),
    ([("", "p")], {}, ValueError), ([("a/b", "p")], {}, ValueError),
    ([("a", {"bad": 1})], {}, TypeError),
    ([("a", float("nan"))], {}, ValueError), ([("a", float("inf"))], {}, ValueError),
    ([("a", [object()])], {}, TypeError),
    ([], {"max_concurrency": 0}, TypeError), ([], {"max_concurrency": 1}, TypeError),
    ([], {"max_concurrency": None}, TypeError), ([], {"executor": None}, TypeError),
    ([], {"response_hook": False}, TypeError), ([], {"timeout": 0.5}, ValueError),
    ([], {"timeout": float("nan")}, ValueError), ([], {"timeout": True}, TypeError),
    ([], {"continuation": "token"}, TypeError), ([], {"max_item_count": 0}, ValueError),
    ([], {"max_integrated_cache_staleness_in_ms": False}, TypeError),
    ([], {"max_integrated_cache_staleness_in_ms": -1}, ValueError),
    ([], {"request_options": {"maxIntegratedCacheStaleness": -1}}, ValueError),
    ([], {"initial_headers": {"x-ms-continuation": "token"}}, TypeError),
    ([], {"request_options": {"maxConcurrency": 1}}, TypeError),
    ([("a", "p")], {"initial_headers": {"If-Match": "version"}}, TypeError),
    ([("a", "p")], {"feed_options": {"initialHeaders": {"X-MS-DocumentDB-PopulateQueryMetrics": "true"}}}, TypeError),
    ([("a", "p")], {"request_options": {"raw_response_hook": None}}, TypeError),
    ([("a", "p")], {"feed_options": {"availabilityStrategy": {"threshold_steps_ms": 10}},
                    "availability_strategy": False}, TypeError),
])
def test_validation_precedes_container_lookup_even_for_empty_input_rust(mode, items, kwargs, error):
    proxy, backend = mode.make()
    with pytest.raises(error):
        mode.run(proxy.read_items(items, **kwargs))
    backend.get_container_metadata.assert_not_called()
    assert not backend.calls


@pytest.mark.parametrize("header", ["Accept", "Cache-Control", "User-Agent", "x-ms-version"])
def test_standard_initial_headers_are_passed_on_rust(mode, header):
    """Standard headers such as ``User-Agent`` or ``x-ms-version`` in
    ``initial_headers`` are passed on with the request instead of being rejected.
    """
    proxy, backend = mode.make()
    mode.run(proxy.read_items([("a", "p")], initial_headers={header: "custom"}))
    assert len(backend.calls) == 1
    headers = {name.lower(): value for name, value in backend.calls[0].headers.items()}
    assert headers[header.lower()] == "custom"


@pytest.mark.parametrize("kwargs,expected", [
    ({"max_integrated_cache_staleness_in_ms": 500}, 500),
    ({"feed_options": {"maxIntegratedCacheStaleness": 500}}, 500),
    ({"max_integrated_cache_staleness_in_ms": 0}, None),
    ({"max_integrated_cache_staleness_in_ms": None}, None),
    ({}, None),
])
def test_cache_staleness_reaches_every_page_rust(mode, kwargs, expected):
    """The cache limit is sent on every page; ``0`` and ``None`` send no limit, as for ``read_item``."""
    proxy, backend = mode.make([page([], more=True), page([{"id": "a", "pk": "p"}])])
    mode.run(proxy.read_items([("a", "p")], **kwargs))
    assert len(backend.calls) == 2
    assert [call.settings.item.max_staleness_ms for call in backend.calls] == [expected, expected]
    assert all("x-ms-dedicatedgateway-max-age" not in call.headers for call in backend.calls)


def test_input_keys_snapshot_before_container_lookup_rust(mode):
    pairs = [("a", ["tenant", None])]
    proxy, backend = mode.make(paths=("/tenant", "/user"), kind="MultiHash")
    metadata = backend.get_container_metadata.return_value

    def mutate(*args, **kwargs):
        pairs[0][1][0] = "changed"
        return metadata

    backend.get_container_metadata.side_effect = mutate
    mode.run(proxy.read_items(pairs))
    assert backend.calls[0].read_many_items[0].partition_key.values == ("tenant", None)


@pytest.mark.parametrize("partition_key", [None, NonePartitionKeyValue, NullPartitionKeyValue])
def test_null_or_absent_key_looks_up_container_before_paging_rust(mode, partition_key):
    """The container's partition key details are looked up once, before the first page is fetched."""
    document = {"id": "item"}
    if partition_key is not NonePartitionKeyValue:
        document["pk"] = None
    order = []

    def respond():
        order.append("page")
        return page([document])

    proxy, backend = mode.make([respond])
    metadata = backend.get_container_metadata.return_value

    def resolve(link, *, deadline, op):
        assert link == proxy.container_link
        assert op == "read_items"
        assert not backend.calls
        backend.create_item_feed_cursor.assert_not_called()
        assert deadline is not None
        order.append("metadata")
        return metadata

    backend.get_container_metadata.side_effect = resolve
    assert mode.run(proxy.read_items([("item", partition_key)], timeout=20)) == [document]
    assert order == ["metadata", "page"]
    backend.get_container_metadata.assert_called_once()
    backend.create_item_feed_cursor.assert_called_once()
    assert len(backend.calls) == backend.closed == 1
    prepared = backend.calls[0]
    assert prepared.op == "read_items"
    assert prepared.container_link == proxy.container_link
    assert prepared.cursor is not None
    assert len(prepared.read_many_items) == 1
    selection = prepared.read_many_items[0]
    assert selection.item_id == "item"
    assert selection.partition_key.kind == "components"
    assert selection.partition_key.values == ((Ellipsis,) if partition_key is NonePartitionKeyValue else (None,))
    assert backend.deadlines == [backend.get_container_metadata.call_args.kwargs["deadline"]]
    assert 0 < prepared.settings.timeout_seconds <= 20


@pytest.mark.parametrize("path,row", [
    ("/tenant/id", {"tenant": {"id": "p"}}),
    ('/"tenant/id"', {"tenant/id": "p"}),
    ("/a-b", {"a-b": "p"}),
    ("/na\u00efve", {"na\u00efve": "p"}),
])
def test_partition_paths_match_returned_documents_rust(mode, path, row):
    document = {"id": "a", **row}
    proxy, backend = mode.make([page([document])], paths=(path,))
    assert mode.run(proxy.read_items([("a", "p")])) == [document]
    assert backend.calls[0].read_many_items[0].partition_key.values == ("p",)


def test_hierarchical_null_undefined_and_duplicate_identity_rust(mode):
    proxy, backend = mode.make([
        page([{"id": "same", "tenant": "t"}, {"id": "same", "tenant": "t", "user": None}])
    ], paths=("/tenant", "/user"), kind="MultiHash")
    result = mode.run(proxy.read_items([
        ("same", ["t", None]), ("same", ["t", NonePartitionKeyValue]), ("same", ["t", None]),
    ]))
    assert len(result) == 3 and result[0]["user"] is None and "user" not in result[1]
    assert result[0] is not result[2]
    assert backend.calls[0].read_many_items[1].partition_key.values == ("t", Ellipsis)


def test_typed_keys_are_distinct_and_numeric_keys_match_rust(mode):
    keys = [True, 1, False, 0, None, NonePartitionKeyValue]
    rows = [{"id": "same", "pk": key} for key in keys[:-1]] + [{"id": "same"}]
    proxy, backend = mode.make([page(list(reversed(rows)))])
    assert mode.run(proxy.read_items([("same", key) for key in keys])) == rows
    assert len(backend.calls[0].read_many_items) == 6
    assert partition_key_identity(True) != partition_key_identity(1)
    assert partition_key_identity(False) != partition_key_identity(0)
    assert partition_key_identity(1) == partition_key_identity(1.0)
    assert partition_key_identity(None) == partition_key_identity(NullPartitionKeyValue)
    assert partition_key_identity({}) == partition_key_identity(_Undefined())


def test_incomplete_full_key_fails_before_page_is_sent_rust(mode):
    proxy, backend = mode.make(paths=("/tenant", "/user"), kind="MultiHash")
    with pytest.raises(ValueError, match="every component"):
        mode.run(proxy.read_items([("a", ["tenant"])]))
    assert not backend.calls


def test_wrong_partition_response_is_not_accepted_by_id_rust(mode):
    proxy, _ = mode.make([page([{"id": "same", "pk": "wrong"}])])
    with pytest.raises(CosmosHttpResponseError, match="outside the requested"):
        mode.run(proxy.read_items([("same", "a")]))


@pytest.mark.parametrize("stage", ["metadata", "first-page", "second-page"])
def test_one_deadline_includes_container_lookup_and_every_page_rust(mode, monkeypatch, stage):
    clock = SimpleNamespace(monotonic=lambda: clock.now, now=100.0)
    monkeypatch.setattr(_read_items, "time", clock)
    monkeypatch.setattr(_operation_deadline, "time", clock)
    calls = []

    def response():
        calls.append(1)
        clock.now += 6 if stage == "first-page" or len(calls) == 2 else 1
        return page([{"id": "a", "pk": "p"}], 2, more=True)

    proxy, backend = mode.make([response, response])
    metadata = backend.get_container_metadata.return_value

    def resolve(_link, *, deadline, op):
        assert deadline == 105
        assert op == "read_items"
        clock.now += 6 if stage == "metadata" else 1
        return metadata

    backend.get_container_metadata.side_effect = resolve
    hook = MagicMock()
    with pytest.raises(CosmosClientTimeoutError):
        mode.run(proxy.read_items([("a", "p")], timeout=5, response_hook=hook))
    assert len(backend.calls) == {"metadata": 0, "first-page": 1, "second-page": 2}[stage]
    assert all(deadline == 105 for deadline in backend.deadlines)
    if backend.calls:
        assert backend.calls[0].settings.timeout_seconds == 4
    if len(backend.calls) == 2:
        assert backend.calls[1].settings.timeout_seconds == 3
    hook.assert_not_called()


@pytest.mark.parametrize("stage", ["metadata", "first-page", "later-page"])
def test_failures_never_return_partial_success_or_replay_rust(mode, stage):
    error = CosmosHttpResponseError(status_code=503, message="routing or service failure")
    responses = [error] if stage != "later-page" else [page([{"id": "a", "pk": "p"}], 2, more=True), error]
    proxy, backend = mode.make(responses)
    if stage == "metadata":
        backend.get_container_metadata.side_effect = error
    hook = MagicMock()
    with pytest.raises(CosmosHttpResponseError) as caught:
        mode.run(proxy.read_items([("a", "p"), ("b", "p")], response_hook=hook))
    assert caught.value is error
    assert len(backend.calls) == {"metadata": 0, "first-page": 1, "later-page": 2}[stage]
    assert backend.closed == len(backend.calls)
    hook.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("cancel", [False, True])
async def test_async_cancellation_and_timeout_drain_inflight_fetch_rust(cancel):
    proxy, backend = make_proxy(True)
    entered, cleaned = asyncio.Event(), asyncio.Event()
    calls = []

    async def execute(_prepared, **kwargs):
        calls.append(1)
        entered.set()
        try:
            await asyncio.Event().wait()
            yield page()
        finally:
            cleaned.set()

    backend.execute_pages = execute
    task = asyncio.create_task(proxy.read_items(
        [("a", "p")], _item_operation_deadline=None if cancel else time.monotonic() + 0.05
    ))
    await asyncio.wait_for(entered.wait(), 2)
    if cancel:
        task.cancel()
    with pytest.raises(asyncio.CancelledError if cancel else CosmosClientTimeoutError):
        await task
    assert cleaned.is_set() and calls == [1]
