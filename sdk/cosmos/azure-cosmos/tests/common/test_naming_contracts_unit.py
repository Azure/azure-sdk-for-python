# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Tests that internal names match what the code does.

* Old names, leftover forwarding files, and aliases for renamed items no longer
  exist, so they cannot be used again by mistake.
* The sync and async code take the same arguments with the same types.
* Each step does only its own job. For example, turning an item into bytes never
  creates an ID, and checking options never changes them.
"""

import ast
import asyncio
import inspect
import json
import logging
import threading
from dataclasses import fields, replace
from pathlib import Path
from types import SimpleNamespace
from typing import Callable, get_type_hints
from unittest.mock import AsyncMock, MagicMock

import pytest
from azure.core.utils import CaseInsensitiveDict

from azure.cosmos._backend import binding_adapter as sync_adapter_module
from azure.cosmos._backend import _binding_adapter_shared as shared_adapter_module
from azure.cosmos._backend import contracts as backend_contracts
from azure.cosmos._backend import _binding_conversions as binding_conversions
from azure.cosmos._backend import operations as backend_operations
from azure.cosmos._backend import request_settings as backend_request_settings
from azure.cosmos.aio._backend import binding_adapter as async_adapter_module
from azure.cosmos._backend.contracts import (
    BackendResponse,
    PreparedPageRequest,
    PreparedRequest,
)
from azure.cosmos._backend.cosmos_adapter import CosmosAdapter
from azure.cosmos.aio._backend.cosmos_adapter import AsyncCosmosAdapter
from azure.cosmos._backend.errors import (
    BindingProtocolError,
    PagePreflightError,
    UnsupportedQueryError,
)
from azure.cosmos._backend.partition_key_input import BindingPartitionKey
from azure.cosmos._backend.request_settings import RequestSettings
from azure.cosmos._backend.operations import (
    RETAINED_PAGE_BINDING_FUNCTION_NAMES,
    OP_TO_BINDING_FUNCTION_NAME,
    STATELESS_PAGE_BINDING_FUNCTION_NAMES,
    get_page_binding_function_name,
)
from azure.cosmos._helpers import _item_prep, _response_parse
from azure.cosmos._helpers import _item_arguments, _partition_key, _query_items, _read_all_items
from azure.cosmos._helpers._change_feed import ChangeFeedPageState
from azure.cosmos.aio._helpers._query_items import AsyncQueryPageIterator
from azure.cosmos import _operation_deadline
from azure.cosmos import _metadata_feed_requests as page_helpers
from azure.cosmos._helpers._document import serialize_document
from azure.cosmos._helpers._client_context import ClientLastResponseHeaders, CosmosClientContext
from azure.cosmos._helpers._response_parse import (
    process_backend_response,
)
from azure.cosmos._helpers._item_operations import (
    normalize_item_arguments,
    validate_item_options,
)
from azure.cosmos.exceptions import (
    CosmosClientTimeoutError,
    CosmosResourceNotFoundError,
)


@pytest.mark.parametrize(
    "module,current,retired",
    [
        (sync_adapter_module, "BindingAdapter", "RustBinding"),
        (async_adapter_module, "AsyncBindingAdapter", "AsyncRustBinding"),
        (shared_adapter_module, "BindingAdapterShared", "RustBindingShared"),
        (sync_adapter_module, "BindingAdapter", "RustBackend"),
        (async_adapter_module, "AsyncBindingAdapter", "AsyncRustBackend"),
        (shared_adapter_module, "BindingAdapterShared", "RustBackendShared"),
    ],
)
def test_binding_adapter_class_names_have_no_retired_aliases_rust(module, current, retired):
    """The adapter classes keep their current names, and their older names no longer
    exist.
    """
    adapter_type = getattr(module, current)
    assert inspect.isclass(adapter_type)
    assert adapter_type.__name__ == current
    assert not hasattr(module, retired)


@pytest.mark.parametrize(
    "module,adapter_type,expected_module",
    [
        (sync_adapter_module, sync_adapter_module.BindingAdapter, "azure.cosmos._backend.binding_adapter"),
        (async_adapter_module, async_adapter_module.AsyncBindingAdapter, "azure.cosmos.aio._backend.binding_adapter"),
    ],
)
def test_binding_adapter_modules_match_their_role_rust(module, adapter_type, expected_module):
    """The sync and async adapter classes live in `binding_adapter.py`, and the files
    under their older names are gone.
    """
    assert module.__name__ == expected_module
    assert adapter_type.__module__ == expected_module
    assert Path(module.__file__).name == "binding_adapter.py"
    assert not Path(module.__file__).with_name("binding.py").exists()
    assert not Path(module.__file__).with_name("rust_backend.py").exists()


def test_shared_adapter_module_identifies_which_implementations_share_it_rust():
    """The code shared by the sync and async adapters lives in
    `_binding_adapter_shared.py`, and the files under its older names are gone.
    """
    expected_module = "azure.cosmos._backend._binding_adapter_shared"
    assert shared_adapter_module.__name__ == expected_module
    assert shared_adapter_module.BindingAdapterShared.__module__ == expected_module
    assert Path(shared_adapter_module.__file__).name == "_binding_adapter_shared.py"
    assert not Path(shared_adapter_module.__file__).with_name("_shared.py").exists()
    assert not Path(shared_adapter_module.__file__).with_name("_rust_backend_shared.py").exists()


def test_client_context_field_is_named_adapter_rust():
    """The client context stores its adapter in a field called `adapter`. The older
    field name no longer exists and is rejected as an argument.
    """
    assert [field.name for field in fields(CosmosClientContext)] == [
        "adapter", "defaults", "response_state", "telemetry_handlers", "diagnostic_logging", "tracing_attributes",
        "container_metadata", "default_headers",
    ]
    adapter = MagicMock(spec=CosmosAdapter)
    context = CosmosClientContext(adapter=adapter)
    assert context.adapter is adapter
    assert context.telemetry_handlers == ()
    assert not hasattr(context, "backend")
    with pytest.raises(TypeError, match="backend"):
        CosmosClientContext(backend=adapter)


@pytest.mark.parametrize(
    "current,retired",
    [
        ("PreparedPageRequest", "PreparedQuery"),
        ("BackendPage", "QueryPage"),
    ],
)
def test_page_contracts_have_no_query_only_aliases_rust(current, retired):
    """The page request and page record types are used by every paged operation, not
    only queries. Their older query-only names no longer exist.
    """
    contract_type = getattr(backend_contracts, current)
    assert inspect.isclass(contract_type)
    assert contract_type.__name__ == current
    assert not hasattr(backend_contracts, retired)


@pytest.mark.parametrize(
    "current,retired",
    [
        ("build_list_databases_page", "build_list_databases_prepared_query"),
        ("build_query_databases_page", "build_query_databases_prepared_query"),
        ("build_list_containers_page", "build_list_containers_prepared_query"),
        ("build_query_containers_page", "build_query_containers_prepared_query"),
        ("_build_prepared_page_request", "_build_feed_request"),
    ],
)
def test_page_request_builders_name_the_record_they_return_rust(current, retired):
    """Each page request builder returns a `PreparedPageRequest`, and its older name no
    longer exists.
    """
    builder = getattr(page_helpers, current)
    assert callable(builder)
    assert get_type_hints(builder)["return"] is PreparedPageRequest
    assert not hasattr(page_helpers, retired)


@pytest.mark.parametrize(
    "module,current,retired",
    [
        (shared_adapter_module, "page_binding_call_errors", "page_dispatch_errors"),
        (binding_conversions, "page_binding_call_arguments", "page_dispatch_arguments"),
        (binding_conversions, "build_backend_page", "build_query_page"),
        (backend_request_settings, "binding_settings_contract_error", "native_settings_contract_error"),
        (backend_operations, "get_page_binding_function_name", "get_page_binding_method"),
        (backend_operations, "OP_TO_BINDING_FUNCTION_NAME", "OP_TO_BINDING_METHOD"),
        (backend_operations, "STATELESS_PAGE_BINDING_FUNCTION_NAMES", "STATELESS_QUERY_TO_BINDING_METHOD"),
        (backend_operations, "RETAINED_PAGE_BINDING_FUNCTION_NAMES", "CURSOR_QUERY_TO_BINDING_METHOD"),
    ],
)
def test_internal_helpers_have_no_retired_aliases_rust(module, current, retired):
    """Several internal helpers were renamed. Each one has its current name, and its
    older name no longer exists.
    """
    assert hasattr(module, current)
    assert not hasattr(module, retired)


@pytest.mark.parametrize(
    "current,retired",
    [
        ("_acquire_driver_handle", "_build_driver_handle"),
        ("_driver_acquisition_finished", "_driver_initialization_finished"),
    ],
)
def test_async_client_handle_helpers_have_no_retired_names_rust(current, retired):
    """The async adapter's helpers for getting its client handle keep their current
    names. The older names suggested that a new handle was built each time, and they
    no longer exist.
    """
    assert callable(getattr(async_adapter_module.AsyncBindingAdapter, current))
    assert not hasattr(async_adapter_module.AsyncBindingAdapter, retired)


def test_item_argument_module_has_no_retired_file_name_rust():
    """The module that sorts out item arguments is `_item_arguments.py`. The file under
    its older name is gone.
    """
    assert _item_arguments.__name__ == "azure.cosmos._helpers._item_arguments"
    assert Path(_item_arguments.__file__).name == "_item_arguments.py"
    assert not Path(_item_arguments.__file__).with_name("_item_dispatch.py").exists()


@pytest.mark.parametrize(
    "module,current,retired",
    [
        (_read_all_items, "validate_read_all_continuation_token", "validate_bookmark"),
        (_partition_key, "serialize_partition_key_for_continuation", "partition_key_bookmark_value"),
        (_response_parse, "ResponseHeaderAccumulator", "ReadItemsHeaders"),
        (ChangeFeedPageState, "encode_continuation_token", "bookmark"),
    ],
)
def test_helper_names_use_continuation_and_response_terms_rust(module, current, retired):
    """Helper names use the terms "continuation token" and "response headers". The
    older names no longer exist.
    """
    assert callable(getattr(module, current))
    assert not hasattr(module, retired)


@pytest.mark.parametrize("iterator_type", [_query_items.QueryPageIterator, AsyncQueryPageIterator])
def test_query_iterator_exposes_last_delivered_continuation_not_pending_progress_rust(iterator_type):
    """A query pager reports the continuation token of the last page it delivered, not
    the token of a page it is still fetching.
    """
    config = SimpleNamespace(operation="query_items", decode=lambda token: token)
    iterator = iterator_type(config, CaseInsensitiveDict(), continuation_token="saved-token")
    assert iterator.state.last_delivered_continuation_token == "saved-token"
    assert not hasattr(iterator.state, "bookmark")
    iterator.state.token = "pending-token"
    assert iterator.continuation_token == "saved-token"
    iterator.state.last_delivered_continuation_token = "delivered-token"
    assert iterator.continuation_token == "delivered-token"


def test_response_header_accumulator_combines_charges_and_keeps_latest_headers_rust():
    """When results come from several requests, the header collector adds up the
    request charges, joins the diagnostics, and keeps the latest value of every
    other header.
    """
    headers = _response_parse.ResponseHeaderAccumulator()
    headers({"x-ms-request-charge": "1.0", "x-ms-cosmos-sdk-diagnostics": "first", "etag": "old"}, None)
    headers({"x-ms-request-charge": "2.0", "x-ms-cosmos-sdk-diagnostics": "second", "etag": "new"}, None)
    assert headers.headers["x-ms-request-charge"] == "3.0"
    assert headers.headers["x-ms-cosmos-sdk-diagnostics"] == "first; second"
    assert headers.headers["etag"] == "new"


@pytest.mark.parametrize(
    "method,request_type",
    [
        ("run_operation", PreparedRequest),
        ("run_page_operation", PreparedPageRequest),
    ],
)
def test_sync_and_async_use_the_same_typed_builder_rust(method, request_type):
    """The sync and async adapters take a request builder of the same declared type,
    named `build_request`. The older name `prepare_request` is gone, and
    `process_response` is still there.
    """
    for adapter in (CosmosAdapter, AsyncCosmosAdapter):
        function = getattr(adapter, method)
        assert get_type_hints(function)["build_request"] == Callable[[], request_type]
        assert "prepare_request" not in inspect.signature(function).parameters
        assert "process_response" in inspect.signature(function).parameters


def test_single_requests_have_one_send_method_and_take_deadline_per_call_rust():
    """Single requests have one send method, `execute`, with declared request and reply
    types. The separate item method is gone.

    The time limit is a keyword argument on each call and defaults to none. It is
    not stored on the request types.
    """
    for adapter in (CosmosAdapter, AsyncCosmosAdapter):
        assert not hasattr(adapter, "run_item_operation")
        hints = get_type_hints(adapter.execute)
        assert hints["prepared"] is PreparedRequest
        assert hints["return"] is BackendResponse
        for method in (adapter.execute, adapter.execute_pages):
            parameter = inspect.signature(method).parameters["deadline"]
            assert parameter.kind is inspect.Parameter.KEYWORD_ONLY
            assert parameter.default is None
    for contract in (PreparedRequest, PreparedPageRequest):
        assert "deadline" not in {field.name for field in fields(contract)}


def test_retired_helpers_have_no_forwarding_modules_rust():
    """Ten replaced helper files are gone, so old imports cannot keep working through a
    file that only forwards to the new one. Three files that might look like
    leftovers are still in use and must stay.
    """
    directory = Path(_item_prep.__file__).parent
    for name in (
        "_body_wire",
        "_format_ru",
        "_create_item",
        "_read_item",
        "_patch_item",
        "_item_operation",
        "_auto_id",
        "_options",
        "_request_headers",
        "_legacy_partition_key",
        "_container_rid",
    ):
        assert not (directory / f"{name}.py").exists()
    for name in ("_paths", "_resource_validation"):
        assert (directory / f"{name}.py").exists()


def test_old_python_request_path_modules_are_gone_rust():
    """All requests go through Rust, so the files for the old Python request path must
    not come back.
    """
    package = Path(_item_prep.__file__).parent.parent
    for relative in (
        "_backend/legacy.py",
        "aio/_backend/legacy.py",
        "_helpers/_legacy_item_operations.py",
        "aio/_helpers/_legacy_item_operations.py",
        "_change_feed/composite_continuation_token.py",
        "_change_feed/feed_range_composite_continuation_token.py",
    ):
        assert not (package / relative).exists(), relative


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def adapter_setup(request, monkeypatch):
    """Build a sync or async adapter whose clock, client setup, and installed-module
    calls are all fake.

    Time moves only when the test says so. Client setup can be made to take time, so
    a test can check that setup time counts against the caller's time limit.
    """
    async_mode = request.param
    module = async_adapter_module if async_mode else sync_adapter_module
    adapter_type = module.AsyncBindingAdapter if async_mode else module.BindingAdapter
    adapter = object.__new__(adapter_type)
    adapter._client_config = None
    state = SimpleNamespace(now=100.0, setup_delay=0.0, async_mode=async_mode)

    def fake_get_handle(*, deadline=None):
        state.handle_deadline = deadline
        state.now += state.setup_delay
        return "handle"

    mock = AsyncMock if async_mode else MagicMock
    state.send = mock(return_value=(200, 0, {}, b"{}", None))
    state.get_handle = mock(side_effect=fake_get_handle)
    monkeypatch.setattr(adapter, "_ensure_driver_handle", state.get_handle)
    monkeypatch.setattr(
        _operation_deadline, "time", SimpleNamespace(monotonic=lambda: state.now)
    )
    monkeypatch.setattr(
        module,
        "_rust_module",
        SimpleNamespace(
            read_item=state.send,
            read_item_async=state.send,
            create_item=state.send,
            create_item_async=state.send,
            fetch_page_with_cursor=state.send,
            fetch_page_with_cursor_async=state.send,
            _ItemFeedCursor=lambda: SimpleNamespace(),
        ),
    )

    def run(prepared, *, deadline=None):
        async def collect():
            if isinstance(prepared, PreparedPageRequest):
                return [
                    page
                    async for page in adapter.execute_pages(prepared, deadline=deadline)
                ]
            return await adapter.execute(prepared, deadline=deadline)

        if async_mode:
            return asyncio.run(collect())
        if isinstance(prepared, PreparedPageRequest):
            return list(adapter.execute_pages(prepared, deadline=deadline))
        return adapter.execute(prepared, deadline=deadline)

    state.run = run
    return state


def point_request():
    """Build a plain single-item read, the simplest request these tests can send."""
    return PreparedRequest(
        op="read_item",
        container_link="dbs/d/colls/c",
        item_id="item",
        body_bytes=b"",
        partition_key=BindingPartitionKey("components", ("p",)),
    )


@pytest.mark.parametrize("paged", [False, True])
@pytest.mark.parametrize(
    "setup_delay,expires", [(0.75, False), (1.0, True), (2.0, True)]
)
def test_setup_time_counts_against_the_timeout_rust(
    adapter_setup, paged, setup_delay, expires
):
    """Time spent on client setup counts against the caller's time limit.

    The caller allows one second, and setup takes 0.75, 1, or 2 seconds. In the
    first case the remaining 0.25 seconds is passed on with the request. In the
    other two the call raises a timeout error without sending anything. Client setup
    runs once in every case, for single and paged calls.

    The request that is sent does not carry a time limit of its own. The sync client
    also passes the time limit to client setup; the async client does not.
    """
    prepared = (
        PreparedPageRequest(
            op="read_all_items",
            container_link="dbs/d/colls/c",
            cursor=SimpleNamespace(has_more=False, continuation_supported=False),
        )
        if paged
        else point_request()
    )
    adapter_setup.setup_delay = setup_delay
    if expires:
        with pytest.raises(CosmosClientTimeoutError):
            adapter_setup.run(prepared, deadline=101.0)
        adapter_setup.send.assert_not_called()
    else:
        adapter_setup.run(prepared, deadline=101.0)
        assert adapter_setup.send.call_args.kwargs["timeout_seconds"] == 0.25
        assert not hasattr(adapter_setup.send.call_args.args[1], "deadline")
    adapter_setup.get_handle.assert_called_once()
    assert adapter_setup.handle_deadline == (None if adapter_setup.async_mode else 101.0)


def test_missing_request_is_rejected_before_client_setup_rust(adapter_setup):
    """Passing `None` instead of a request raises `TypeError` before client setup and
    before anything is sent.
    """
    with pytest.raises(TypeError, match="PreparedRequest"):
        adapter_setup.run(None)
    adapter_setup.get_handle.assert_not_called()
    adapter_setup.send.assert_not_called()


def test_empty_reply_reports_missing_response_rust(adapter_setup):
    """A missing response is reported without exposing the internal operation name."""
    adapter_setup.send.return_value = None
    with pytest.raises(BindingProtocolError) as failure:
        adapter_setup.run(point_request())
    assert str(failure.value) == "No response was returned for this request."
    adapter_setup.send.assert_called_once()


@pytest.mark.parametrize("deadline", [None, 101.0])
def test_timeout_is_reported_as_sdk_timeout_only_when_caller_set_one_rust(adapter_setup, deadline):
    """A lower-level timeout is reported as the SDK's timeout error only when the
    caller set a time limit, and the original error is kept as the cause. With no
    time limit, the original error is raised unchanged.
    """
    error = TimeoutError("timed out")
    adapter_setup.send.side_effect = error
    with pytest.raises(
        TimeoutError if deadline is None else CosmosClientTimeoutError
    ) as raised:
        adapter_setup.run(point_request(), deadline=deadline)
    if deadline is None:
        assert raised.value is error
    else:
        assert raised.value.__cause__ is error


def test_no_response_write_still_returns_a_response_record_rust(adapter_setup):
    """A write that asks for no response body still returns a response record, with an
    empty body and the headers that came back.
    """
    adapter_setup.send.return_value = (201, 0, {"etag": "written"}, b"", None)
    result = adapter_setup.run(
        replace(
            point_request(),
            op="create_item",
            body_bytes=b'{"id":"item","pk":"p"}',
            settings=RequestSettings(no_response=True),
        )
    )
    assert isinstance(result, BackendResponse)
    assert result.body == b""
    assert result.headers["etag"] == "written"


def test_serializer_never_generates_ids_rust(monkeypatch):
    """Turning an item into bytes never generates an ID, and has no option to do so.
    The bytes match the item. Creating an ID is the job of the code that handles the
    operation.
    """
    generate = MagicMock(side_effect=AssertionError("serializer generated an ID"))
    monkeypatch.setattr("azure.cosmos._helpers._document.uuid.uuid4", generate)
    source = {"nested": {"value": 1}}
    result = serialize_document(source, operation="create_item")
    assert result.body_id is None
    assert json.loads(result.body_bytes) == source
    assert "generate_id" not in inspect.signature(serialize_document).parameters
    generate.assert_not_called()


def test_processing_preserves_original_response_headers_and_body_rust():
    """Reading a reply does not change its headers, not even to add diagnostics, and
    changing the parsed result does not change the original bytes. Header values are
    returned as strings.
    """
    headers = CaseInsensitiveDict({"x-ms-request-charge": 2.5})
    response = BackendResponse(
        200, 0, headers, b'{"nested":{"value":1}}', {"region": "west"}
    )
    parsed = process_backend_response(response)
    assert headers["x-ms-request-charge"] == 2.5
    assert "x-ms-cosmos-sdk-diagnostics" not in headers
    assert parsed.get_response_headers()["x-ms-request-charge"] == "2.5"
    parsed["nested"]["value"] = 2
    assert response.body == b'{"nested":{"value":1}}'


@pytest.mark.parametrize(
    "status,body,error",
    [
        (404, b'{"message":"missing"}', CosmosResourceNotFoundError),
        (200, b"not JSON", json.JSONDecodeError),
    ],
)
def test_headers_are_saved_before_errors_and_hook_is_not_called_rust(status, body, error):
    """When a reply is an error, or cannot be read as JSON, its headers are saved on
    the client before the error is raised. The response hook is not called, because
    it is only for successful replies.
    """
    response = BackendResponse(status, 0, {"etag": "current"}, body)
    state = ClientLastResponseHeaders()
    hook = MagicMock()
    with pytest.raises(error):
        process_backend_response(response, response_state=state, response_hook=hook)
    assert state.last_response_headers["etag"] == "current"
    hook.assert_not_called()


def test_completion_checks_timeout_without_hook_and_has_no_old_names_rust(
    monkeypatch,
):
    """Finishing a call checks the time limit even when there is no hook. The older
    name for this step, and a copy of it in another file, no longer exist.
    """
    result = process_backend_response(BackendResponse(200, 0, {}, b"{}"))
    check = MagicMock(side_effect=CosmosClientTimeoutError())
    monkeypatch.setattr(_response_parse, "remaining_timeout", check)
    with pytest.raises(CosmosClientTimeoutError):
        _response_parse.complete_item_response(result, None, 10.0)
    check.assert_called_once_with(10.0)
    assert not hasattr(_item_prep, "finish_read_item")
    assert not hasattr(_item_prep, "complete_item_response")


def test_patch_argument_cleanup_changes_options_but_validation_does_not_rust():
    """Sorting out patch arguments turns the `If-Match` header into a write condition,
    without changing the caller's dictionary. Validating the options afterwards
    changes nothing.
    """
    source = {
        "container_link": "dbs/d/colls/c",
        "item_id": "item",
        "patch_operations": [{"op": "set", "path": "/value", "value": 1}],
        "request_options": {
            "partitionKey": "p",
            "initialHeaders": {"If-Match": "etag"},
        },
    }
    args, options = normalize_item_arguments("patch_item", source)
    assert source["request_options"]["initialHeaders"] == {"If-Match": "etag"}
    assert options["accessCondition"] == {"type": "IfMatch", "condition": "etag"}
    before = json.dumps(options, sort_keys=True)
    assert validate_item_options(args, options) is None
    assert json.dumps(options, sort_keys=True) == before


ALL_PAGE_OPS = sorted(
    STATELESS_PAGE_BINDING_FUNCTION_NAMES.keys() | RETAINED_PAGE_BINDING_FUNCTION_NAMES.keys()
)


@pytest.mark.parametrize("async_mode", [False, True])
@pytest.mark.parametrize("uses_cursor", [False, True])
@pytest.mark.parametrize("op", ALL_PAGE_OPS)
def test_page_call_is_chosen_once_by_operation_and_cursor_mode_rust(
    monkeypatch, caplog, async_mode, uses_cursor, op
):
    """For every paged operation, sync and async, with and without a cursor, the
    installed-module function is chosen once.

    If the operation has no function for that mode, the call raises
    `PagePreflightError` before client setup. Otherwise exactly one call is made and
    the chosen function name is logged.

    With a cursor, the call gets that same cursor object, and running again does not
    create a new one. Without a cursor, the call gets only the client handle and the
    request.
    """
    module = async_adapter_module if async_mode else sync_adapter_module
    adapter_type = module.AsyncBindingAdapter if async_mode else module.BindingAdapter
    adapter = object.__new__(adapter_type)
    adapter._client_config = None
    handle = (
        AsyncMock(return_value="handle")
        if async_mode
        else MagicMock(return_value="handle")
    )
    monkeypatch.setattr(adapter, "_ensure_driver_handle", handle)
    cursor = SimpleNamespace(has_more=False, continuation_supported=True)
    cursor_factory = MagicMock(return_value=cursor)
    methods = (
        RETAINED_PAGE_BINDING_FUNCTION_NAMES
        if uses_cursor
        else STATELESS_PAGE_BINDING_FUNCTION_NAMES
    )
    expected = methods.get(op)
    calls = []

    def fake_page_call(*args, **kwargs):
        calls.append((args, kwargs))
        return 200, 0, {}, b"{}", None

    async def fake_page_call_async(*args, **kwargs):
        return fake_page_call(*args, **kwargs)

    exports = {"_ItemFeedCursor": cursor_factory}
    if expected is not None:
        exports[expected + ("_async" if async_mode else "")] = (
            fake_page_call_async if async_mode else fake_page_call
        )
    monkeypatch.setattr(module, "_rust_module", SimpleNamespace(**exports))
    prepared = PreparedPageRequest(
        op=op,
        container_link="dbs/d/colls/c",
        query="SELECT * FROM c",
        change_feed={},
        cursor=cursor if uses_cursor else None,
    )

    async def collect():
        return [page async for page in adapter.execute_pages(prepared)]

    def run():
        return (
            asyncio.run(collect())
            if async_mode
            else list(adapter.execute_pages(prepared))
        )

    caplog.set_level(logging.DEBUG, logger=module.__name__)
    assert get_page_binding_function_name(op, uses_cursor=uses_cursor) == expected
    if expected is None:
        with pytest.raises(PagePreflightError):
            run()
        handle.assert_not_called()
        cursor_factory.assert_not_called()
        return
    assert len(run()) == 1
    assert len(calls) == 1
    assert f"binding_function={expected}" + ("_async" if async_mode else "") in caplog.text
    if uses_cursor:
        assert calls[0][0][2] is cursor
        assert prepared.cursor is cursor
        assert "timeout_seconds" in calls[0][1]
        assert len(run()) == 1
        cursor_factory.assert_not_called()
    else:
        assert len(calls[0][0]) == 2
        assert calls[0][1] == {}
        cursor_factory.assert_not_called()


def test_installed_module_page_functions_have_no_old_names_rust():
    """The installed module has one cursor type and one pair of page functions that
    take it. The older per-operation names no longer exist.

    This runs against the installed module, so an out-of-date build is caught here.
    """
    installed = pytest.importorskip("azure.cosmos._rust")
    assert hasattr(installed, "_ItemFeedCursor")
    assert installed._ItemFeedCursor().can_retry_setup is True
    for name in ("fetch_page_with_cursor", "fetch_page_with_cursor_async"):
        assert "cursor" in inspect.signature(getattr(installed, name)).parameters
    for old in (
        "ItemFeedCursor",
        "ReadAllItemsCursor",
        "read_all_items_page",
        "read_all_items_page_async",
        "query_items_change_feed",
        "query_items_change_feed_async",
    ):
        assert not hasattr(installed, old)


@pytest.mark.parametrize("async_mode", [False, True])
@pytest.mark.parametrize("uses_cursor", [False, True], ids=["container-query", "item-cursor"])
@pytest.mark.parametrize("export_state", ["missing", "none", "non-callable"])
def test_invalid_page_function_fails_before_client_setup_rust(
    monkeypatch, async_mode, uses_cursor, export_state
):
    """An unavailable page function raises RuntimeError before setup and recommends reinstalling the package."""
    module = async_adapter_module if async_mode else sync_adapter_module
    adapter_type = module.AsyncBindingAdapter if async_mode else module.BindingAdapter
    adapter = object.__new__(adapter_type)
    adapter._client_config = None
    must_not_run = MagicMock(
        side_effect=AssertionError("client setup or single-page call must not run")
    )
    monkeypatch.setattr(adapter, "_ensure_driver_handle", must_not_run)
    fake_module = SimpleNamespace()
    export_name = ("fetch_page_with_cursor" if uses_cursor else "query_containers") + (
        "_async" if async_mode else ""
    )
    if export_state != "missing":
        setattr(fake_module, export_name, None if export_state == "none" else 42)
    monkeypatch.setattr(module, "_rust_module", fake_module)
    prepared = PreparedPageRequest(
        op="query_items" if uses_cursor else "query_containers",
        container_link="dbs/d/colls/c" if uses_cursor else "dbs/d",
        query="SELECT * FROM c",
        cursor=SimpleNamespace(has_more=False, continuation_supported=True) if uses_cursor else None,
    )

    async def collect():
        return [page async for page in adapter.execute_pages(prepared)]

    with pytest.raises(RuntimeError) as failure:
        asyncio.run(collect()) if async_mode else list(adapter.execute_pages(prepared))
    assert str(failure.value) == (
        "The installed azure-cosmos package cannot fetch pages for this operation. "
        "Reinstall the package and try again."
    )
    assert not isinstance(failure.value, PagePreflightError)
    must_not_run.assert_not_called()


def test_query_execution_and_protocol_errors_are_not_page_preflight_errors_rust():
    """`UnsupportedQueryError` and `BindingProtocolError` are not kinds of
    `PagePreflightError`, and `BindingProtocolError` is not an HTTP response error.
    So code that handles one kind of error does not catch the others by mistake.
    """
    assert not issubclass(UnsupportedQueryError, PagePreflightError)
    assert not issubclass(BindingProtocolError, PagePreflightError)
    from azure.core.exceptions import HttpResponseError
    assert not issubclass(BindingProtocolError, HttpResponseError)


def test_installed_module_debug_and_internal_functions_are_private_rust():
    """Debug counters and internal functions in the installed module have names that
    start with an underscore. They have no public names.
    """
    installed = pytest.importorskip("azure.cosmos._rust")
    for name in ("operation_count", "attempt_count", "retry_count", "fault_injection_rule_hit_count"):
        assert not hasattr(installed, name)
        assert callable(getattr(installed, "_debug_" + name))
    for name in (
        "request_settings_schema", "runtime_configuration", "DriverTransportError",
        "DriverResponseError", "UnsupportedQueryFeatureError",
    ):
        assert not hasattr(installed, name)
        assert callable(getattr(installed, "_" + name))


def _stub_parameters(function):
    """Return (name, kind, default) for each parameter a stub function declares."""
    args = function.args
    positional = args.posonlyargs + args.args
    if positional and positional[0].arg == "self":
        positional = positional[1:]
    missing = len(positional) - len(args.defaults)
    defaults = [inspect.Parameter.empty] * missing + [ast.literal_eval(d) for d in args.defaults]
    declared = [
        (arg.arg, inspect.Parameter.POSITIONAL_OR_KEYWORD, default)
        for arg, default in zip(positional, defaults)
    ]
    declared += [
        (arg.arg, inspect.Parameter.KEYWORD_ONLY,
         inspect.Parameter.empty if default is None else ast.literal_eval(default))
        for arg, default in zip(args.kwonlyargs, args.kw_defaults)
    ]
    return declared


def _runtime_parameters(callable_object):
    """Return (name, kind, default) for each parameter of a live function or class."""
    return [
        (p.name, p.kind, p.default)
        for p in inspect.signature(callable_object).parameters.values()
    ]


def test_type_stub_matches_the_installed_rust_module_rust():
    """The type stub `_rust.pyi` declares exactly what the installed module exports,
    with the same parameter names, kinds, and defaults, class properties, and
    constructors.

    Editors and type checkers rely on the stub, so a mismatch would pass type checks
    and fail only when called. Debug functions and a few test-only parameters exist
    only in test builds, so they are allowed only there.
    """
    installed = pytest.importorskip("azure.cosmos._rust")
    stub_path = Path(installed.__file__).with_name("_rust.pyi")
    stub = ast.parse(stub_path.read_text(encoding="utf-8"))
    test_build_only = {
        "_AsyncOperationProbe",
        "_debug_operation_count", "_debug_attempt_count", "_debug_retry_count",
        "_debug_fault_injection_rule_hit_count", "_debug_set_fault_injection_rule_enabled",
        "_debug_cached_account_regions",
    }
    is_test_build = hasattr(installed, "_AsyncOperationProbe")
    for name in test_build_only:
        assert hasattr(installed, name) == is_test_build, name
    declared_names = {
        node.name for node in stub.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))
    } | {
        node.target.id for node in stub.body
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
    }
    runtime_names = {name for name in vars(installed) if not name.startswith("__")}
    runtime_names |= {
        name for name in ("__version__", "__python_commit__", "__rust_driver_commit__") if hasattr(installed, name)
    }
    missing_from_stub = sorted(runtime_names - declared_names)
    missing_from_module = sorted(declared_names - runtime_names - test_build_only)
    assert not missing_from_stub, f"module exports missing from _rust.pyi: {missing_from_stub}"
    assert not missing_from_module, f"_rust.pyi declares missing exports: {missing_from_module}"
    checked = 0
    for node in stub.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in test_build_only and not is_test_build:
            continue
        if isinstance(node, ast.FunctionDef):
            assert node.name != "__getattr__", "_rust.pyi must not hide undeclared exports"
            expected = _stub_parameters(node)
            if is_test_build and node.name in (
                "create_item", "create_item_async", "upsert_item", "upsert_item_async", "read_item", "read_item_async",
            ):
                expected.append(("include_fault_diagnostics", inspect.Parameter.KEYWORD_ONLY, False))
            if is_test_build and node.name == "read_item_async":
                expected.append(("_debug_lifecycle", inspect.Parameter.KEYWORD_ONLY, None))
            assert _runtime_parameters(getattr(installed, node.name)) == expected, node.name
            checked += 1
        elif isinstance(node, ast.ClassDef):
            if node.name in test_build_only and not hasattr(installed, node.name):
                continue
            assert hasattr(installed, node.name), f"stub declares missing class {node.name}"
            runtime_class = getattr(installed, node.name)
            methods = [m for m in node.body if isinstance(m, ast.FunctionDef)]
            stub_properties = {
                m.name for m in methods
                if any(isinstance(d, ast.Name) and d.id == "property" for d in m.decorator_list)
            }
            runtime_properties = {
                name for name, value in vars(runtime_class).items()
                if type(value).__name__ == "getset_descriptor" and not name.startswith("__")
            }
            assert stub_properties == runtime_properties, node.name
            for method in methods:
                if method.name == "__init__":
                    assert _runtime_parameters(runtime_class) == _stub_parameters(method), node.name
            checked += 1
    assert checked >= 10, "stub parsing found too few declarations; the check is not running"


@pytest.mark.parametrize("async_mode", [False, True])
@pytest.mark.parametrize("method", sorted(set(OP_TO_BINDING_FUNCTION_NAME.values()) | set(STATELESS_PAGE_BINDING_FUNCTION_NAMES.values())))
def test_installed_module_rejects_request_for_another_operation_rust(method, async_mode):
    """Each installed-module function rejects a request that was built for another
    operation, before doing any work.
    """
    installed = pytest.importorskip("azure.cosmos._rust")
    request = PreparedRequest(
        op="not-the-called-operation",
        container_link="",
        body_bytes=b"",
        partition_key=BindingPartitionKey("cross_partition"),
    )
    before = installed._debug_operation_count()
    with pytest.raises(ValueError, match="op does not match"):
        getattr(installed, method + ("_async" if async_mode else ""))("unregistered", request)
    assert installed._debug_operation_count() == before


@pytest.mark.parametrize("async_mode", [False, True])
def test_client_handle_release_logs_do_not_show_handle_or_error_details_rust(monkeypatch, caplog, async_mode):
    """If releasing the client handle fails while the client closes, the log does not
    show the handle value or the error text, which may contain sensitive details.
    """
    handle = "https://sensitive.invalid/credential-fingerprint"
    module = async_adapter_module if async_mode else sync_adapter_module
    monkeypatch.setattr(
        module,
        "_rust_module",
        SimpleNamespace(release_driver_handle=MagicMock(side_effect=RuntimeError(handle))),
    )
    caplog.set_level(logging.DEBUG, logger=shared_adapter_module.__name__)
    assert module.release_driver_handle_quietly is shared_adapter_module.release_driver_handle_quietly
    adapter_type = module.AsyncBindingAdapter if async_mode else module.BindingAdapter
    adapter = object.__new__(adapter_type)
    adapter._driver_handle_lock = threading.Lock()
    adapter._driver_handle = handle
    adapter._token_credential = None
    if async_mode:
        adapter._close_lock = threading.Lock()
        adapter._close_future = None
        asyncio.run(adapter.close())
    else:
        adapter.close()
    assert "releasing the driver handle" in caplog.text
    assert handle not in caplog.text
    assert "credential-fingerprint" not in caplog.text
    assert all(record.exc_info is None for record in caplog.records)


def test_wrong_handle_type_error_does_not_show_the_handle_rust():
    """Passing a string instead of a client handle raises `TypeError`, and the message
    does not include the string.
    """
    installed = pytest.importorskip("azure.cosmos._rust")
    handle = "https://sensitive.invalid/credential-fingerprint"
    request = PreparedRequest(
        op="read_item",
        container_link="dbs/d/colls/c",
        body_bytes=b"",
        item_id="i",
        partition_key=BindingPartitionKey("components", ("p",)),
    )
    with pytest.raises(TypeError, match="_DriverHandle") as caught:
        installed.read_item(handle, request)
    assert handle not in str(caught.value)
    assert "credential-fingerprint" not in str(caught.value)
