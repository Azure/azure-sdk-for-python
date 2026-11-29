# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Offline tests for container metadata and the response headers the client saves.

Container metadata is the container's resource ID and its partition key definition.
The SDK uses it to work out an item's partition key value.

No requests are sent. The calls the SDK makes to look up metadata and to run item
operations are replaced with fakes. When a test counts calls, it counts calls to
these fakes, not network requests.
"""
from common.typed_requests import partition_key_header_text

import asyncio
import inspect
from dataclasses import FrozenInstanceError
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from azure.core.exceptions import ServiceResponseError
from azure.core.utils import CaseInsensitiveDict

from azure.cosmos._backend import binding_adapter as sync_adapter
from azure.cosmos.aio._backend import binding_adapter as async_adapter
from azure.cosmos._backend._binding_conversions import build_container_metadata
from azure.cosmos._backend.contracts import ContainerMetadata
from azure.cosmos._backend.errors import BindingProtocolError
from azure.cosmos._helpers._client_context import ClientLastResponseHeaders
from azure.cosmos._helpers._pk_extract import extract_partition_key_value
from azure.cosmos._helpers._item_operations import ItemHelper
from azure.cosmos.aio._helpers._item_operations import AsyncItemHelper
from azure.cosmos.exceptions import CosmosHttpResponseError, CosmosResourceNotFoundError
from azure.cosmos.partition_key import _Empty, _Undefined


@pytest.mark.parametrize(
    "raw",
    [
        None,
        (),
        (200, 0, {}, b'{"_rid":"rid"}'),
        ("", ("/pk",), "Hash", None),
        (12, (), None, None),
        ("rid", ["/pk"], "Hash", None),
        ("rid", (1,), "Hash", None),
        ("rid", ("",), "Hash", None),
        ("rid", (), "Hash", None),
        ("rid", ("/pk",), None, None),
        ("rid", ("/pk",), "unknown", None),
        ("rid", ("/pk",), "Hash", 1),
    ],
)
def test_invalid_metadata_is_rejected_rust(raw):
    """Badly formed container metadata is rejected with an error.

    The 12 cases are: no value, an empty tuple, a tuple shaped like a response, an
    empty resource ID, a resource ID that is not text, paths given as a list instead
    of a tuple, a path that is a number, an empty path, a kind with no paths, paths
    with no kind, an unknown kind, and a system-key flag that is not ``True``,
    ``False`` or ``None``.

    None of them is partly accepted.
    """
    with pytest.raises(BindingProtocolError):
        build_container_metadata(raw)


@pytest.mark.parametrize("kind", ["Hash", "MultiHash", "Range"])
@pytest.mark.parametrize("system_key", [None, False, True])
def test_metadata_keeps_kind_and_system_key_and_cannot_be_changed_rust(kind, system_key):
    """All three partition key kinds and all three system-key values (``True``,
    ``False`` and ``None``) are kept unchanged.

    ``None`` means the flag is unknown, and it is not turned into ``False``. The
    result is read-only, so changing a field raises an error.
    """
    result = build_container_metadata(("rid", ("/pk",), kind, system_key))
    assert result == ContainerMetadata("rid", ("/pk",), kind, system_key)
    with pytest.raises(FrozenInstanceError):
        result.rid = "changed"


@pytest.mark.parametrize(
    "kind,paths,body,expected",
    [
        ("Hash", ("/pk",), {"pk": "customerA"}, "customerA"),
        ("Hash", ("/address/city",), {"address": {"city": "Seattle"}}, "Seattle"),
        ("MultiHash", ("/a", "/b"), {"a": "x", "b": "y"}, ["x", "y"]),
        ("MultiHash", ("/a", "/b"), {"a": "x"}, ["x", None]),
        ("MultiHash", ("/pk",), {"pk": "x"}, ["x"]),
        ("Range", ("/pk",), {"pk": "x"}, "x"),
    ],
)
def test_extraction_uses_kind_not_path_count_rust(kind, paths, body, expected):
    """The shape of the partition key value depends on the kind, not on the number of
    paths.

    A ``MultiHash`` container always gives a list, even when it has only one path.
    ``Hash`` and ``Range`` containers give a single value.

    A nested path such as ``/address/city`` reads the value inside the nested
    object. When a ``MultiHash`` item is missing one value, that position holds
    ``None``, so the list keeps its length.
    """
    assert (
        extract_partition_key_value(ContainerMetadata("rid", paths, kind), body)
        == expected
    )


@pytest.mark.parametrize(
    "flag,expected", [(True, _Empty), (False, _Undefined), (None, _Undefined)]
)
def test_missing_partition_key_value_depends_on_system_key_rust(flag, expected):
    """An item with no partition key value gives "empty" or "undefined", depending on
    the system-key flag.

    With ``True`` the result is "empty". With ``False``, or when the flag is unknown
    (``None``), the result is "undefined". The two are sent to the service in
    different forms.
    """
    metadata = ContainerMetadata("rid", ("/pk",), "Hash", flag)
    assert isinstance(extract_partition_key_value(metadata, {"id": "item"}), expected)


def test_container_without_partition_key_definition_gives_empty_rust():
    """A container with no partition key definition gives "empty", even when the item
    has a ``pk`` field.

    With no paths there is nothing to read, so the field is ignored.
    """
    metadata = build_container_metadata(("rid", (), None, None))
    assert isinstance(extract_partition_key_value(metadata, {"pk": "ignored"}), _Empty)


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def metadata_case(request, monkeypatch):
    """Real sync and async adapters and item helpers, with the SDK's lower-level calls
    replaced by fakes.

    Both fake calls check that the saved response headers are still the earlier ones
    before they return or raise. The fake ``create_item`` call can raise an error
    set by the test, either a lookup error or a write error. No request is sent.
    """
    asynchronous = request.param
    module = async_adapter if asynchronous else sync_adapter
    state = ClientLastResponseHeaders(
        CaseInsensitiveDict({"etag": "previous", "x-ms-request-charge": "7"})
    )
    original_headers = state.last_response_headers
    context = SimpleNamespace(
        raw=("rid", ("/pk",), "Hash", None),
        asynchronous=asynchronous,
        state=state,
        original_headers=original_headers,
        metadata_error=None,
        write_error=None,
    )

    def metadata(*_args, **_kwargs):
        assert state.last_response_headers is original_headers
        if context.metadata_error is not None:
            raise context.metadata_error
        return context.raw

    def create(_handle, prepared, **_kwargs):
        context.prepared = prepared
        assert state.last_response_headers is original_headers
        if context.metadata_error is not None:
            raise context.metadata_error
        if context.write_error is not None:
            raise context.write_error
        return (
            201,
            0,
            {"etag": "item", "x-ms-request-charge": "3"},
            b'{"id":"item"}',
            None,
        )

    wrap = AsyncMock if asynchronous else MagicMock
    fake_module = SimpleNamespace()
    getter = wrap(side_effect=metadata)
    setattr(
        fake_module,
        "get_container_metadata_async" if asynchronous else "get_container_metadata",
        getter,
    )
    setattr(
        fake_module,
        "create_item_async" if asynchronous else "create_item",
        wrap(side_effect=create),
    )
    context.item_call = getattr(
        fake_module, "create_item_async" if asynchronous else "create_item"
    )
    monkeypatch.setattr(module, "_rust_module", fake_module)
    adapter = (async_adapter.AsyncBindingAdapter if asynchronous else sync_adapter.BindingAdapter)(
        "https://metadata.invalid",
        master_key="ZmFrZQ==",
    )
    monkeypatch.setattr(adapter, "_ensure_driver_handle", wrap(return_value="handle"))
    helper = (AsyncItemHelper if asynchronous else ItemHelper)(
        adapter, response_state=state
    )

    def run(value):
        return asyncio.run(value) if inspect.isawaitable(value) else value

    context.get = lambda: run(adapter.get_container_metadata("dbs/db/colls/c"))
    from common.request_preparation import call_create_item_helper
    context.create = lambda **kwargs: run(
        call_create_item_helper(
            helper,
            container_link="dbs/db/colls/c",
            body={"id": "item", "pk": "key"},
            **kwargs,
        )
    )
    context.run, context.helper, context.adapter, context.getter, context.module = (
        run,
        helper,
        adapter,
        getter,
        module,
    )
    yield context
    run(adapter.close())


def test_metadata_lookup_skips_response_parsing_rust(metadata_case, monkeypatch):
    """Looking up metadata does not go through response handling and does not change
    the saved response headers.

    Response parsing, response building and ``json.loads`` are replaced with
    functions that fail if called. The lookup still returns the metadata. The saved
    headers stay the same because the customer did not make a request.
    """
    def forbidden(*_args, **_kwargs):
        raise AssertionError("Metadata is not a document response")

    monkeypatch.setattr(
        "azure.cosmos._helpers._response_parse.process_backend_response", forbidden
    )
    monkeypatch.setattr(
        "azure.cosmos._backend._binding_conversions.build_backend_response", forbidden
    )
    monkeypatch.setattr("json.loads", forbidden)
    assert metadata_case.get() == ContainerMetadata("rid", ("/pk",), "Hash")
    assert metadata_case.state.last_response_headers is metadata_case.original_headers


def test_each_metadata_lookup_asks_again_rust(
    metadata_case,
):
    """Each metadata lookup makes a new call instead of reusing an earlier answer.

    The fake answer is changed between two lookups, as if the container had been
    deleted and created again. The second lookup returns the new resource ID, and
    the fake was called twice.
    """
    assert metadata_case.get().rid == "rid"
    metadata_case.raw = ("recreated-rid", ("/tenant",), "Hash", None)
    assert metadata_case.get().rid == "recreated-rid"
    assert metadata_case.getter.call_count == 2


def test_point_operation_makes_one_item_call_and_saves_its_headers_rust(
    metadata_case,
):
    """A point operation makes one item call and saves that call's response headers.

    The separate metadata lookup is not called. The request has no container
    resource ID header and no partition key, because the key is left to be taken
    from the item body. The saved headers come from the item response.
    """
    metadata_case.create()
    assert metadata_case.getter.call_count == 0
    assert metadata_case.item_call.call_count == 1
    assert "x-ms-cosmos-intended-collection-rid" not in metadata_case.prepared.headers
    assert partition_key_header_text(metadata_case.prepared) is None
    assert metadata_case.state.last_response_headers["etag"] == "item"


@pytest.mark.parametrize(
    "key,header",
    [
        ("explicit", '["explicit"]'),
        (None, "[null]"),
        (_Undefined(), "[{}]"),
        (_Empty(), "[]"),
    ],
)
def test_explicit_key_overrides_extraction_rust(metadata_case, key, header):
    """A partition key passed by the customer is used as given, and no metadata lookup
    is made.

    Four values are covered, and each is sent in its own form: a normal value,
    ``None``, "undefined" and "empty". ``None`` is a real partition key value (JSON
    ``null``). "Undefined" and "empty" are the two ways of saying the item has no
    value.
    """
    metadata_case.create(request_options={"partitionKey": key})
    assert partition_key_header_text(metadata_case.prepared) == header
    assert metadata_case.getter.call_count == 0


@pytest.mark.parametrize(
    "op",
    [
        "create_item",
        "upsert_item",
        "replace_item",
        "read_item",
        "delete_item",
        "patch_item",
    ],
)
def test_each_point_operation_makes_only_its_item_call_rust(
    metadata_case, op, monkeypatch
):
    """Each point operation makes one item call and no separate metadata lookup.

    The count is of calls to the fake, not of network requests.
    """
    case = metadata_case
    method = op + ("_async" if case.asynchronous else "")
    monkeypatch.setattr(case.module._rust_module, method, case.item_call, raising=False)
    arguments = {"container_link": "dbs/db/colls/c"}
    if op != "create_item":
        arguments["item_id"] = "item"
    if op in ("create_item", "upsert_item", "replace_item"):
        arguments["body"] = {"id": "item", "pk": "key"}
    else:
        arguments["request_options"] = {"partitionKey": "key"}
    if op == "patch_item":
        arguments["patch_operations"] = [{"op": "incr", "path": "/n", "value": 1}]
    from common.request_preparation import call_item_helper
    case.run(call_item_helper(case.helper, op, **arguments))
    case.item_call.assert_called_once()
    case.getter.assert_not_called()
    assert "x-ms-cosmos-intended-collection-rid" not in case.prepared.headers


@pytest.mark.parametrize("status", [400, 404, 429])
def test_container_lookup_errors_keep_details_and_previous_headers_rust(metadata_case, status):
    """A lookup error during an item call keeps its details and leaves the saved
    headers unchanged.

    For status 400, 404 and 429, the error raised has the right type, status,
    substatus, message, ``etag``, retry-after header and diagnostics. The saved
    response headers are still the earlier ones, and the response hook is not
    called.
    """
    raw = (
        status,
        1002,
        {
            "etag": "metadata-error",
            "x-ms-retry-after-ms": "25",
            "x-ms-request-charge": "1",
        },
        b'{"message":"lookup failed"}',
        '{"request_count":1}',
    )
    metadata_case.metadata_error = metadata_case.module._DRIVER_RESPONSE_ERROR(raw)
    expected = CosmosResourceNotFoundError if status == 404 else CosmosHttpResponseError
    hook = MagicMock()
    with pytest.raises(expected) as raised:
        metadata_case.create(response_hook=hook)
    error = raised.value
    assert error.status_code == status
    assert error.sub_status == 1002
    assert "lookup failed" in str(error)
    assert error.response.headers["etag"] == "metadata-error"
    assert error.response.headers["x-ms-retry-after-ms"] == "25"
    assert (
        error.response.headers["x-ms-cosmos-sdk-diagnostics"] == '{"request_count":1}'
    )
    assert metadata_case.state.last_response_headers is metadata_case.original_headers
    hook.assert_not_called()
    metadata_case.item_call.assert_called_once()
    metadata_case.getter.assert_not_called()


@pytest.mark.parametrize("phase", ["metadata", "write"])
def test_transport_failure_does_not_clear_previous_headers_rust(metadata_case, phase):
    """A connection error leaves the saved response headers unchanged.

    The fake raises the same error whether it is set as a lookup error or as a write
    error, and it becomes ``ServiceResponseError``. No real request is sent.
    """
    error = metadata_case.module._DRIVER_TRANSPORT_ERROR("transport failed")
    if phase == "metadata":
        metadata_case.metadata_error = error
    else:
        metadata_case.write_error = error
    with pytest.raises(ServiceResponseError):
        metadata_case.create()
    assert metadata_case.state.last_response_headers is metadata_case.original_headers


def test_cancelled_write_stops_the_call_and_keeps_headers_rust(metadata_case):
    """Cancelling a write that is still running stops the call and leaves the saved
    headers unchanged.

    The fake write waits forever and is then cancelled. The test checks three
    things: the caller gets ``asyncio.CancelledError``, the waiting call is stopped,
    and the saved response headers are still the earlier ones.

    This applies to the async client only; the sync case is skipped.
    """
    if not metadata_case.asynchronous:
        pytest.skip("Async cancellation contract")

    async def run():
        started, stopped = asyncio.Event(), asyncio.Event()

        async def pending(*_args, **_kwargs):
            started.set()
            try:
                await asyncio.Future()
            finally:
                stopped.set()

        metadata_case.item_call.side_effect = pending
        from common.request_preparation import call_create_item_helper
        task = asyncio.create_task(
            call_create_item_helper(
                metadata_case.helper,
                container_link="dbs/db/colls/c",
                body={"id": "item", "pk": "key"},
                timeout=1,
            )
        )
        await asyncio.wait_for(started.wait(), 1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert stopped.is_set()
        assert (
            metadata_case.state.last_response_headers is metadata_case.original_headers
        )

    asyncio.run(run())
