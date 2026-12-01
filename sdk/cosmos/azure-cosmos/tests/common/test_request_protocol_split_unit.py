# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Unit tests for the exact shape of the request the SDK passes to the compiled
extension (no network).

The SDK builds each request in Python, and the compiled extension sends it. This
file checks what that request may contain: request headers and a fixed set of named
settings, nothing else.

The rules checked here all protect against a setting being silently ignored. An
option the SDK does not recognize raises an error instead of becoming a header.
Settings the extension needs are named fields, not hidden in headers. Values that
only the Python side uses, such as the time limit or the raw item body, are not
passed at all.

Some tests call the installed module's functions directly with a handle that is not
valid. The request is checked before the handle, so the error shows what the module
accepts. These tests are skipped when the compiled extension is not installed.
"""
from common.typed_requests import key_from_header_text, partition_key_header_text
from common.typed_requests import wire_headers, settings_options, settings_from_options
from copy import deepcopy
import inspect
from dataclasses import replace
from itertools import permutations

import pytest

from azure.cosmos._backend.contracts import PreparedRequest, PreparedPageRequest
from azure.cosmos._backend.binding_adapter import build_binding_request_from_page as sync_page
from azure.cosmos.aio._backend.binding_adapter import build_binding_request_from_page as async_page
from azure.cosmos._helpers import _request_item
from azure.cosmos._helpers._document import serialize_document
from common.typed_requests import split_and_read_back as prepare_request_headers
from azure.cosmos._helpers._request_settings import build_request_headers_and_settings
from azure.cosmos._backend.request_settings import RequestSettings
from common.test_connection_free_items_unit import FakeSender, AsyncFakeSender, invoke
from azure.cosmos._helpers._item_operations import ItemHelper
from azure.cosmos.aio._helpers._item_operations import AsyncItemHelper


@pytest.mark.parametrize("async_mode", [False, True])
@pytest.mark.parametrize("op", ["create_item", "read_item", "delete_item", "upsert_item", "replace_item", "patch_item"])
def test_every_point_operation_has_only_headers_and_explicit_options_rust(async_mode, op):
    """Each single-item operation builds a request that holds only headers and named
    settings, and leaves the caller's options unchanged.

    All six operations run with the sync and async clients. A customer header stays
    a header. Whether to return the written item, which regions to avoid, and the
    availability strategy become named settings, because the client acts on them
    itself instead of sending them to the service.

    The partition key is passed in its prepared form, no container metadata is read,
    and the caller's options object is unchanged afterwards so it can be reused for
    the next call.
    """
    sender = AsyncFakeSender() if async_mode else FakeSender()
    options = {
        "partitionKey": "p",
        "initialHeaders": {"x-customer": "value"},
    }
    if op not in ("create_item", "read_item"):
        options["disableAutomaticIdGeneration"] = True
    before = deepcopy(options)
    response_options = {} if op == "read_item" else {"no_response": False}
    invoke((AsyncItemHelper if async_mode else ItemHelper)(sender), op,
           request_options=options, **response_options,
           excluded_locations=["West US"],
           availability_strategy=False)
    request = sender.events[-1]
    assert wire_headers(request) == {
        "x-customer": "value",
    }
    expected_settings = {
        "excludedLocations": ["West US"],
        "availabilityStrategy": "disabled",
    }
    if op != "read_item":
        expected_settings["responsePayloadOnWriteDisabled"] = False
    assert settings_options(request) == expected_settings
    assert partition_key_header_text(request) == '["p"]'
    assert sender.events.count("metadata") == 0
    assert options == before


@pytest.mark.parametrize("operation", ["create_item", "upsert_item", "replace_item", "patch_item"])
def test_write_builders_require_snapshots_and_normalized_options_rust(operation):
    """The request builders for write operations require an already-serialized body and
    already-prepared options, and do not accept the raw forms.

    Each builder must take the serialized body and the options, both required with
    no default. The raw body, the patch operations, a catch-all ``**kwargs``, and
    the two flags that control serialization must not be parameters.

    This keeps serialization in one place. If a builder could also accept the raw
    body, it would have to serialize it too, and there could be two different
    answers to what the customer's item looks like when sent. Requiring the values
    instead of giving them defaults means a caller cannot leave out the prepared
    body by mistake.
    """
    parameters = inspect.signature(getattr(_request_item, f"build_{operation}_request")).parameters
    snapshot = "body_bytes" if operation == "patch_item" else "document"
    assert {snapshot, "request_options"} <= parameters.keys()
    assert not {"body", "patch_operations", "kwargs", "compact_utf8", "enable_automatic_id_generation"} & parameters.keys()
    for name in (snapshot, "request_options"):
        assert parameters[name].default is inspect.Parameter.empty


@pytest.mark.parametrize("adapter", [sync_page, async_page])
def test_page_adapter_preserves_separate_options_without_a_deadline_rust(adapter):
    """Turning a page request into a send request moves the paging values into headers,
    copies the settings, and does not store a time limit.

    The continuation token and the page size become headers, because that is how the
    service receives them. The named settings are equal but are a separate object,
    so the send step cannot change something the pager still holds and alter what
    the next page asks for.

    Neither object stores a time limit. The remaining time is passed separately for
    each page, because it shrinks from page to page. Storing it on the request would
    give every page the first page's remaining time, so a long listing would never
    time out.

    Both the sync and async adapters are checked, because they are written
    separately.
    """
    page = PreparedPageRequest(
        op="read_all_items", container_link="dbs/d/colls/c",
        headers={"x-customer": "value"}, settings=settings_from_options({"excludedLocations": ["West US"]}),
        continuation="token", max_item_count=2,
    )
    request = adapter(page)
    assert wire_headers(request) == {"x-customer": "value", "x-ms-continuation": "token", "x-ms-max-item-count": "2"}
    assert settings_options(request) == settings_options(page)
    assert settings_options(request) is not settings_options(page)
    assert not hasattr(request, "deadline")
    assert not hasattr(page, "deadline")


def test_unknown_options_do_not_become_headers_or_vanish_rust():
    """An option the SDK does not recognize raises an error naming it, instead of being
    sent as a header or dropped.

    Sending it as a header or dropping it would both let the call succeed while the
    customer's instruction had no effect. Naming the option in the error makes the
    cause easy to find, which is usually a spelling mistake or an option from a
    newer SDK version.
    """
    with pytest.raises(TypeError, match="unknownFutureOption"):
        build_request_headers_and_settings({"unknownFutureOption": True, "partitionKey": "p", "timeout": 2})


@pytest.mark.parametrize("condition_type,header", [
    ("IfMatch", "if-match"), ("IfNoneMatch", "if-none-match"),
])
@pytest.mark.parametrize("header_case", [str.lower, str.upper, str.title])
@pytest.mark.parametrize("source_order", list(permutations(("initial", "access", "direct"))))
@pytest.mark.parametrize("through_builder", [False, True])
def test_conditional_header_sources_resolve_case_insensitively_in_input_order_rust(
    condition_type, header, header_case, source_order, through_builder
):
    """A conditional header can be given three ways. Whichever comes last in the
    caller's options wins, and only one of them is sent.

    The three ways are: inside ``initialHeaders``, as an ``accessCondition``, and as
    the header written directly in the options. Both ``if-match`` and ``if-none-
    match`` are covered, with three spellings of the header name, all six orderings,
    and both directly and through the replace-item request builder.

    Header names are compared without regard to case, because customers copy names
    in whatever case they find them. A later value wins, which is the usual meaning
    of setting the same thing twice.

    Exactly one header is sent. Two would be dangerous: conditional headers decide
    whether a write happens at all, so a request carrying both an old and a new
    value could overwrite something the customer was protecting. The caller's
    options are unchanged.
    """
    sources = {
        "initial": ("initialHeaders", {header_case(header): '"initial"'}),
        "access": ("accessCondition", {"type": condition_type, "condition": "*"}),
        "direct": (header_case(header), '"expected-etag"'),
    }
    options = dict(sources[source] for source in source_order)
    before = deepcopy(options)
    if through_builder:
        request = _request_item.build_replace_item_request(
            container_link="dbs/Contoso/colls/Orders",
            document=serialize_document(
                {"id": "order-42", "customerId": "customer-17"}, operation="replace_item"
            ),
            item_id="order-42", partition_key_value="customer-17",
            container_rid="rid", request_options=options,
        )
        headers = wire_headers(request)
        assert settings_options(request) == {}
    else:
        headers, request_options = prepare_request_headers(options)
        assert request_options == {}
    expected = {"initial": '"initial"', "access": "*", "direct": '"expected-etag"'}[source_order[-1]]
    assert [(key, value) for key, value in headers.items() if key.lower() == header] == [(header, expected)]
    assert options == before


@pytest.mark.parametrize("method", [
    "create_item", "read_item", "delete_item", "upsert_item", "replace_item", "patch_item",
    "create_database", "read_database", "delete_database",
    "read_container", "delete_container", "replace_container",
    "list_databases", "list_containers", "get_throughput", "replace_throughput",
])
@pytest.mark.parametrize("async_mode", [False, True])
def test_installed_module_rejects_bad_timeout_for_every_operation_rust(monkeypatch, method, async_mode):
    """Every function in the installed module checks the named settings and rejects a
    bad one before doing any work.

    Sixteen operations are covered with the sync and async functions: items,
    databases, containers, listings, and throughput. Each is given a timeout of True
    instead of a number and raises ``TypeError`` naming ``timeout_seconds``.

    True is chosen on purpose: Python treats it as the number 1, so it is the value
    most likely to slip through a loose check and become a one-second timeout nobody
    asked for. Covering all sixteen matters, because the functions read their
    settings in different groups, and a group that skipped the check would accept
    the value only for its own operations.
    """
    module = pytest.importorskip("azure.cosmos._rust")
    monkeypatch.setenv("COSMOS_WIRE_STRICT", "1")
    request = PreparedRequest(
        op=method, container_link="dbs/d" if method == "list_containers" else "dbs/d/colls/c", item_id="item",
        body_bytes=b'{"id":"item"}', partition_key=key_from_header_text('["p"]'),
        headers={"x-customer": "value"},
    )
    settings = RequestSettings()
    object.__setattr__(settings, "timeout_seconds", True)
    request = replace(request, settings=settings)
    entrypoint = getattr(module, method + ("_async" if async_mode else ""))
    with pytest.raises(TypeError, match="timeout_seconds"):
        entrypoint("unused-handle", request)


@pytest.mark.parametrize("consumed", ["partitionKey", "disableAutomaticIdGeneration"])
def test_options_used_before_request_are_not_request_settings_rust(monkeypatch, consumed):
    """Options the SDK uses up before building the request are not accepted as request
    settings.

    The partition key and the automatic id generation switch are both used in
    Python: the partition key is resolved into the request, and the switch decides
    whether an id is added before the body is serialized. Neither has any meaning
    after that.

    Accepting them as settings would create a second way to set something that does
    nothing. Someone would eventually use it, and it would be silently ignored.
    """
    with pytest.raises(TypeError, match=consumed):
        RequestSettings(**{consumed: True})


def test_installed_module_rejects_old_request_shape_rust(monkeypatch):
    """A request in the older shape raises an error instead of being partly understood.

    The older request object carried a version number and had no named settings. An
    object shaped like it, with a valid address and partition key, raises
    ``TypeError`` identifying the incompatible Rust extension rather than an invalid
    driver handle. Accepting it would send the request with every named setting
    unset, including the timeout, region preferences, and response preference.
    """
    module = pytest.importorskip("azure.cosmos._rust")
    from types import SimpleNamespace
    old = SimpleNamespace(op="read_item", container_link="dbs/d/colls/c", protocol_version=3, partition_key=key_from_header_text('["p"]'), headers={}, item_id="item")
    with pytest.raises(TypeError, match="does not match this version of the SDK|Incompatible request protocol") as caught:
        module.read_item("unused-handle", old)
    assert "azure.cosmos._rust" in str(caught.value)


@pytest.mark.parametrize("runtime_kwargs", [{}, {"runtime": None}])
def test_installed_module_client_handle_functions_and_arguments_rust(runtime_kwargs):
    """The installed module has exactly one function to create a client handle and one
    to release it, each with a fixed argument list.

    The older pair of client functions is gone, so there is only one way to create a
    client handle. The create function's arguments are checked in order, and every
    one except the account endpoint defaults to None. Asking for a handle with
    neither a key nor a credential raises ``ValueError``, instead of creating one
    that cannot sign in and fails later on a real request. Leaving out the runtime
    and passing None for it behave the same.

    Releasing requires a real handle object; a plain string raises ``TypeError``.
    """
    module = pytest.importorskip("azure.cosmos._rust")
    assert not hasattr(module, "init_client")
    assert not hasattr(module, "close_client")
    acquire = inspect.signature(module.acquire_driver_handle).parameters
    assert tuple(acquire) == ("endpoint", "master_key", "config", "credential", "runtime")
    assert acquire["endpoint"].default is inspect.Parameter.empty
    assert all(acquire[name].default is None for name in ("master_key", "config", "credential", "runtime"))
    assert tuple(inspect.signature(module.release_driver_handle).parameters) == ("driver_handle",)
    with pytest.raises(ValueError, match="acquire_driver_handle requires either"):
        module.acquire_driver_handle(
            endpoint="https://unused.invalid", master_key=None, config=None, credential=None,
            **runtime_kwargs,
        )
    with pytest.raises(TypeError, match="_DriverHandle"):
        module.release_driver_handle(driver_handle="unused-protocol-test-handle")
