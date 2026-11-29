# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Unit tests for how item calls are prepared and what reused helpers keep (no
network).

Three things are checked:

* Each item call is prepared only once. Preparing twice could restart the timeout
  from a later moment or apply defaults twice.
* Items are addressed correctly. On the old request path, a string id is turned into
  a link built from the container address. On the current request path, the id is
  sent as is. For an item given as a mapping, both paths use the item's own `_self`
  address.
* A helper that is reused across calls keeps nothing from any one call and does not
  keep the container alive.
"""

import asyncio
import gc
import inspect
import threading
import weakref
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from unittest.mock import AsyncMock, MagicMock

import pytest
from azure.core.utils import CaseInsensitiveDict

from azure.cosmos import CosmosDict
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._helpers import _item_prep, _response_parse
from azure.cosmos._helpers._client_context import CosmosClientContext, ClientOperationDefaults
from azure.cosmos._helpers._item_operations import ItemHelper, normalize_item_arguments
from azure.cosmos._helpers._legacy_item_operations import (
    LegacyItemHelper,
    prepare_legacy_item_arguments,
)
from azure.cosmos.aio._helpers._item_operations import AsyncItemHelper
from azure.cosmos.aio._helpers._legacy_item_operations import AsyncLegacyItemHelper
from azure.cosmos.container import ContainerProxy
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos._backend import binding_adapter as sync_adapter_module
from azure.cosmos.aio._backend import binding_adapter as async_adapter_module
from common.test_connection_free_items_unit import FakeSender, AsyncFakeSender
from create_item.test_create_item_contract_unit import point_create
from read_item.test_read_item_contract_unit import point_read


def finish(value):
    """Run a call to completion whether it is async or not.

    This lets one test body cover both the sync and async clients.
    """
    return asyncio.run(value) if inspect.isawaitable(value) else value


@pytest.mark.parametrize("timeout", [None, 2.0])
def test_create_prepares_once_even_without_a_timeout_rust(
    point_create, monkeypatch, timeout
):
    """Create works out its deadline exactly once, with or without a timeout.

    The deadline step is counted and must run once. It is told the operation name,
    it does not receive an internal deadline value left over from an earlier step,
    and the caller's options are not changed.
    """
    prepare = MagicMock(wraps=_item_prep.prepare_item_deadline)
    monkeypatch.setattr(_item_prep, "prepare_item_deadline", prepare)
    options = {"initialHeaders": {"x-app": "original"}}
    point_create.call({"id": "item"}, timeout=timeout, request_options=options)
    prepare.assert_called_once()
    assert prepare.call_args.args[1] == "create_item"
    assert "_item_operation_deadline" not in prepare.call_args.args[0]
    assert options == {"initialHeaders": {"x-app": "original"}}


@pytest.mark.parametrize(
    "helper_type",
    [ItemHelper, AsyncItemHelper, LegacyItemHelper, AsyncLegacyItemHelper],
)
def test_create_helper_requires_the_deadline_by_name_rust(helper_type):
    """Every item helper requires the deadline as a named argument with no default.

    All four helpers are covered: sync and async, on both request paths. The
    deadline may be None, but it must be passed, and leaving it out raises
    TypeError. Without this, a caller that forgot to pass the remaining time would
    quietly send a request with no deadline.
    """
    parameter = inspect.signature(helper_type.create_item).parameters["deadline"]
    assert parameter.kind is inspect.Parameter.KEYWORD_ONLY
    assert parameter.default is inspect.Parameter.empty
    with pytest.raises(TypeError, match="deadline"):
        helper_type.create_item(
            None, container_link="dbs/d/colls/c", body={"id": "item"}
        )


@pytest.mark.parametrize(
    "normalize", [normalize_item_arguments, prepare_legacy_item_arguments]
)
@pytest.mark.parametrize("deadline", [None, 101.0])
def test_create_uses_the_given_deadline_not_a_leftover_value_rust(normalize, deadline):
    """Create uses the deadline it is given, not an internal deadline value left in the
    arguments.

    On the current request path, a leftover `_item_operation_deadline` argument is
    rejected with TypeError. On the old request path it is dropped. In both cases
    the prepared request uses the deadline passed in, and the leftover value is not
    kept in the options.
    """
    arguments = {"container_link": "dbs/d/colls/c", "body": {"id": "item"}}
    if normalize is normalize_item_arguments:
        with pytest.raises(TypeError, match="_item_operation_deadline"):
            normalize(
                "create_item", {**arguments, "_item_operation_deadline": 999.0}, deadline=deadline,
            )
    else:
        arguments["_item_operation_deadline"] = 999.0
    args, _ = normalize(
        "create_item",
        arguments,
        deadline=deadline,
    )
    assert args["deadline"] == deadline
    assert "_item_operation_deadline" not in args["kwargs"]


@pytest.mark.parametrize("async_mode", [False, True])
def test_helper_does_not_repeat_public_create_preparation_rust(monkeypatch, async_mode):
    """The helper does not redo the preparation that the public create method already
    did.

    The public preparation step is replaced with one that fails if called. A create
    through the helper still succeeds and sends exactly one request. Repeating
    preparation would usually not raise an error. Instead it would apply defaults
    twice and restart the timeout from a later moment, so the call could run longer
    than the customer asked.
    """
    forbidden = MagicMock(
        side_effect=AssertionError("helper repeated public preparation")
    )
    monkeypatch.setattr(_item_prep, "prepare_create_item_kwargs", forbidden)
    sender = AsyncFakeSender() if async_mode else FakeSender()
    helper = (AsyncItemHelper if async_mode else ItemHelper)(sender)
    finish(
        helper.create_item(
            container_link="dbs/d/colls/c", body={"id": "item"}, deadline=None
        )
    )
    forbidden.assert_not_called()
    assert len(sender.events) == 1


@pytest.mark.parametrize("async_mode", [False, True])
def test_helper_is_reused_until_settings_change_and_does_not_keep_container_alive_rust(async_mode, monkeypatch):
    """A container reuses one item helper until the client settings change, and the
    helper does not keep the container alive.

    Two creates go through the same helper, which is built only once. Replacing the
    client settings with different defaults builds a new helper that uses the new
    defaults. Finally, the container is deleted while both helpers are still
    referenced, and the test confirms the container is garbage collected.
    """
    sender = AsyncFakeSender() if async_mode else FakeSender()
    proxy_type = AsyncContainerProxy if async_mode else ContainerProxy
    helper_type = AsyncItemHelper if async_mode else ItemHelper
    construct = MagicMock(wraps=helper_type)
    monkeypatch.setattr(inspect.getmodule(proxy_type), helper_type.__name__, construct)
    context = CosmosClientContext(sender)
    proxy = proxy_type(None, "dbs/d", "c", _client_context=context)
    helper = proxy._get_item_helper()
    finish(proxy.create_item({"id": "one"}))
    finish(proxy.create_item({"id": "two"}))
    assert proxy._get_item_helper() is helper
    construct.assert_called_once_with(sender, context.defaults, context.response_state)
    assert len(sender.events) == 2
    assert not hasattr(proxy, "_create_item_helper")

    proxy._client_context = replace(
        context, defaults=ClientOperationDefaults(no_response_on_write=True)
    )
    replacement = proxy._get_item_helper()
    assert replacement is not helper
    assert replacement._defaults.no_response_on_write is True
    assert proxy._get_item_helper() is replacement
    assert construct.call_count == 2
    construct.assert_called_with(
        sender, proxy._client_context.defaults, proxy._client_context.response_state
    )
    reference = weakref.ref(proxy)
    del proxy
    gc.collect()
    assert reference() is None


def test_old_request_path_helpers_are_not_cached_rust(point_read):
    """On the old request path, a new helper is built for each call and nothing is
    cached.

    The old-path helper holds a callback tied to its container, so caching it on the
    container would create a reference loop between them. On the current request
    path this test checks nothing.
    """
    if point_read.current_path:
        return
    first = point_read.proxy._get_item_helper()
    second = point_read.proxy._get_item_helper()
    assert first is not second
    assert point_read.proxy._item_helper_cache is None


@pytest.mark.parametrize("async_mode", [False, True])
def test_cached_helper_keeps_concurrent_request_and_result_state_local_rust(async_mode):
    """Two creates running at the same time through one shared helper keep their own
    bodies, results and headers.

    The two calls overlap: on threads they wait for each other at a barrier, and on
    the event loop they take turns. Each call gets back its own item and its own
    headers. A response hook that edits what it receives runs for both calls, and
    neither call's result shows those edits. If the helper stored anything per call,
    one customer's item could be returned for another customer's request under load.
    The helper is still the same object afterwards, so reuse still works.
    """
    sender = AsyncFakeSender() if async_mode else FakeSender()
    barrier = threading.Barrier(2)

    def reply(prepared):
        return BackendResponse(201, 0, {"etag": prepared.item_id}, prepared.body_bytes)

    def execute(prepared, *, deadline=None):
        barrier.wait(timeout=5)
        return reply(prepared)

    async def execute_async(prepared, *, deadline=None):
        await asyncio.sleep(0)
        return reply(prepared)

    sender.execute = execute_async if async_mode else execute
    proxy = (AsyncContainerProxy if async_mode else ContainerProxy)(
        None, "dbs/d", "c", _client_context=CosmosClientContext(sender)
    )
    helper = proxy._get_item_helper()
    documents = [{"id": name, "nested": [name]} for name in ("first", "second")]

    def hook(headers, body):
        body["nested"].append("hook")
        headers["etag"] = "hook"

    async def run():
        return await asyncio.gather(
            *(proxy.create_item(body, response_hook=hook) for body in documents)
        )

    if async_mode:
        results = asyncio.run(run())
    else:
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(proxy.create_item, body, response_hook=hook)
                for body in documents
            ]
            results = [future.result(timeout=10) for future in futures]
    assert results == documents
    assert [result.get_response_headers()["etag"] for result in results] == [
        "first",
        "second",
    ]
    assert proxy._get_item_helper() is helper


def call_target(proxy, operation, item, **kwargs):
    """Call an item operation with the extra arguments that operation needs.

    Replace needs a new body and patch needs a list of changes, while read and
    delete need neither. Keeping this in one place lets the tests below loop over
    all four operations.
    """
    if operation == "replace_item":
        return finish(
            proxy.replace_item(item, {"id": "different-body-id", "pk": "p"}, **kwargs)
        )
    if operation == "patch_item":
        return finish(
            proxy.patch_item(
                item, "p", [{"op": "set", "path": "/n", "value": 1}], **kwargs
            )
        )
    return finish(getattr(proxy, operation)(item, "p", **kwargs))


@pytest.mark.parametrize("operation,target_kind", [
    (operation, target_kind)
    for operation in ("read_item", "delete_item", "replace_item", "patch_item")
    for target_kind in ("id", "mapping", "address-only")
    if operation != "replace_item" or target_kind != "address-only"
])
def test_links_are_built_only_on_old_request_path_and_mapping_fields_are_read_once_rust(
    point_read, monkeypatch, operation, target_kind
):
    """Only the old request path builds an item link, and the fields of an item given
    as a mapping are read only once.

    Four operations are covered. The item is given as a string id, as a mapping with
    an `id` and a `_self` address, or as a mapping with only `_self` (not for
    replace, which needs both).

    * On the old request path, a string id is turned into a link from the container
      address and the id. A mapping's `_self` address is used as the link.
    * On the current request path, no link is built. A string id is sent as the item
      id, and a mapping's `_self` address is sent as is.
    * Read, delete and patch read only `_self` from a mapping. Replace reads `_self`
      and then `id`.

    Field reads are counted because a mapping may compute its values, so reading a
    field twice could give different answers. The test also checks that the
    container no longer has its old link-building method.
    """
    context = point_read
    async_mode = inspect.iscoroutinefunction(context.proxy.read_item)
    mock = AsyncMock if async_mode else MagicMock
    formatted = []
    lookups = []
    mapping = target_kind != "id"
    resource_address = "dbs/rid/colls/rid/docs/opaque"
    item_fields = {"_self": resource_address}
    if target_kind != "address-only":
        item_fields["id"] = "target"

    class ItemId(str):
        def __format__(self, specification):
            formatted.append(self)
            return str.__format__(self, specification)

    class Reference(Mapping):
        def __getitem__(self, key):
            lookups.append(key)
            return item_fields[key]

        def __iter__(self):
            return iter(item_fields)

        def __len__(self):
            return len(item_fields)

    capture = mock(return_value=(200, 0, {}, b"{}", None))
    if context.current_path:
        module = async_adapter_module if async_mode else sync_adapter_module
        monkeypatch.setattr(
            module._rust_module,
            operation + ("_async" if async_mode else ""),
            capture,
            raising=False,
        )
    else:
        capture = mock(return_value=CosmosDict({}, response_headers={}))
        monkeypatch.setattr(
            context.connection,
            {
                "read_item": "ReadItem",
                "delete_item": "DeleteItem",
                "replace_item": "ReplaceItem",
                "patch_item": "PatchItem",
            }[operation],
            capture,
        )
    call_target(context.proxy, operation, Reference() if mapping else ItemId("target"))
    capture.assert_called_once()
    assert not hasattr(context.proxy, "_get_document_link")
    if mapping:
        assert lookups == (["_self", "id"] if operation == "replace_item" else ["_self"])
    assert len(formatted) == (0 if context.current_path or mapping else 1)
    if context.current_path:
        prepared = capture.call_args.args[1]
        assert prepared.item_id == (None if mapping and operation != "replace_item" else "target")
        assert prepared.item_self_link == (resource_address if mapping else None)
        assert prepared.container_link == context.proxy.container_link
    else:
        expected = (
            resource_address
            if mapping
            else context.proxy.container_link + "/docs/target"
        )
        assert capture.call_args.kwargs["document_link"] == expected


@pytest.mark.parametrize(
    "operation,item,missing",
    [
        (operation, item, missing)
        for operation in ("read_item", "delete_item", "replace_item", "patch_item")
        for item, missing in (({"id": "target"}, "_self"), ({"_self": "opaque"}, "id"))
        if operation == "replace_item" or missing == "_self"
    ],
)
def test_mapping_validation_still_precedes_item_io_rust(
    point_read, operation, item, missing
):
    """An item mapping that is missing a required field is rejected before anything is
    sent.

    The KeyError names the missing field. Read, delete and patch need only `_self`;
    replace needs both `_self` and `id`. No request is sent on either request path.
    """
    with pytest.raises(KeyError) as raised:
        call_target(point_read.proxy, operation, item)
    assert raised.value.args == (missing,)
    assert point_read.events == []
    assert point_read.compiled_calls == 0


def test_current_request_path_does_not_build_an_item_link_rust():
    """Preparing a read on the current request path does not build an old-style item
    link.

    No `document_link` is created, and the `_item_self_link` value passed in is
    taken out of the remaining options.
    """
    args, _ = normalize_item_arguments(
        "read_item",
        {
            "container_link": "dbs/d/colls/c",
            "item_id": "item",
            "_item_self_link": "opaque",
            "request_options": {"partitionKey": "p"},
        },
    )
    assert "document_link" not in args
    assert "_item_self_link" not in args["kwargs"]


@pytest.mark.parametrize(
    "operation", ["read_item", "delete_item", "replace_item", "patch_item"]
)
@pytest.mark.parametrize("key", ["document_link", "_item_self_link"])
def test_keyword_arguments_cannot_override_the_item_target_rust(point_read, operation, key):
    """An item address cannot be passed as an extra keyword argument to send a call to
    a different item.

    Both `document_link` and `_item_self_link` are rejected for read, delete,
    replace and patch with a TypeError about item addressing, and nothing is sent.
    Without this, a caller could name one item but have the call act on another.
    """
    with pytest.raises(TypeError, match="addressing"):
        call_target(
            point_read.proxy,
            operation,
            "target",
            **{key: "dbs/other/colls/other/docs/other"}
        )
    assert point_read.events == []


@pytest.mark.parametrize("has_hook", [False, True])
@pytest.mark.parametrize("empty", [False, True])
def test_completion_copies_only_nonempty_hook_bodies_rust(monkeypatch, has_hook, empty):
    """The response hook gets its own copy of the result, and the copy is made only
    when the body is not empty.

    The hook receives a separate body and separate headers. Its edits (adding
    fields, changing nested values, changing the etag) do not change the result the
    caller gets back. The body is copied only when there is a hook and the body is
    not empty. The result in this test always reports itself as false, even when it
    has content, so the check must use the body's size, not its truth value.
    """
    copy = MagicMock(wraps=_response_parse.deepcopy)
    monkeypatch.setattr(_response_parse, "deepcopy", copy)

    class FalseyResult(CosmosDict):
        def __bool__(self):
            return False

    result = FalseyResult(
        {} if empty else {"nested": [1]},
        response_headers=CaseInsensitiveDict({"etag": "original"}),
    )

    def hook(headers, body):
        assert body is not result
        headers["etag"] = "callback"
        assert body.get_response_headers()["etag"] == "original"
        body.get_response_headers()["etag"] = "body"
        if not empty:
            body["nested"].append(2)
        body["added"] = True

    assert (
        _response_parse.complete_item_response(result, hook if has_hook else None, None)
        is result
    )
    assert copy.call_count == int(has_hook and not empty)
    assert dict(result) == ({} if empty else {"nested": [1]})
    assert result.get_response_headers()["etag"] == "original"
