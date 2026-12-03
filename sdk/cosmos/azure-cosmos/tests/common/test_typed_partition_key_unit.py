# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Checks how a caller's partition key is turned into one typed record.

The record keeps these cases apart, because each one reaches different items:

- real key values the caller gave; - a container with no partition key; - an empty
list; - no key at all, which means search every partition; - take the key from the
item body.

Many tests also check that values come through unchanged: unusual text, numbers that
must not be rounded or changed to another type, and the saved continuation text that
callers store and pass back later.
"""

from collections import UserDict
from dataclasses import FrozenInstanceError, replace
from types import SimpleNamespace
import json
import os
import subprocess

import pytest

from common.local_cosmos_server import local_cosmos_server
from common.sdk_subprocess import sdk_python_command
from azure.cosmos import ConnectionPoolOptions, CosmosClient, CosmosRuntime
from azure.cosmos._backend.contracts import PreparedRequest, PreparedPageRequest
from azure.cosmos._backend.partition_key_input import (
    BindingPartitionKey,
    UNDEFINED_PARTITION_KEY,
)
from azure.cosmos._backend.request_settings import RequestSettings
from azure.cosmos._helpers._client_context import ClientOperationDefaults
from azure.cosmos._helpers._item_operations import build_item_request, normalize_item_arguments
from azure.cosmos._helpers._partition_key import (
    normalize_partition_key,
    normalize_feed_range_partition_key,
    query_partition_key_components,
    serialize_partition_key_for_continuation,
    parse_customer_partition_key_header,
)
from azure.cosmos._helpers._request_item import build_read_item_request
from azure.cosmos.partition_key import _Empty, _Undefined, NonePartitionKeyValue


@pytest.mark.parametrize(
    "value,kind,values",
    [
        ("customer-17", "components", ("customer-17",)),
        (True, "components", (True,)),
        (0, "components", (0,)),
        (None, "components", (None,)),
        (_Undefined(), "components", (UNDEFINED_PARTITION_KEY,)),
        (_Empty(), "empty_sentinel", ()),
        (NonePartitionKeyValue, "empty_sentinel", ()),
        ([], "empty_sequence", ()),
        ((), "empty_sequence", ()),
        (["tenant", _Undefined()], "components", ("tenant", None)),
    ],
)
def test_point_key_inputs_keep_their_meaning_rust(value, kind, values):
    """Each accepted key input keeps its own meaning.

    A container with no partition key and an empty list are different requests, and
    None is a real key value.

    The last case is kept on purpose for compatibility: a missing-path marker on its
    own stays a missing path, but inside a list it becomes None.
    """
    assert normalize_partition_key(value) == BindingPartitionKey(kind, values)


@pytest.mark.parametrize("operation", ["create_item", "upsert_item", "replace_item"])
@pytest.mark.parametrize(
    "options,expected",
    [
        ({}, BindingPartitionKey("extract")),
        ({"partitionKey": None}, BindingPartitionKey("components", (None,))),
        ({"partitionKey": False}, BindingPartitionKey("components", (False,))),
        ({"partitionKey": 0}, BindingPartitionKey("components", (0,))),
        ({"partitionKey": ""}, BindingPartitionKey("components", ("",))),
    ],
)
def test_write_key_presence_not_truthiness_selects_extraction_rust(operation, options, expected):
    """Writes take the key from the item body only when no key is given.

    Falsy keys such as None, False, 0 and "" are real keys and are kept.
    """
    arguments = {
        "container_link": "dbs/db/colls/orders",
        "body": {"id": "order-42", "customerId": "customer-17"},
        "request_options": options,
    }
    if operation == "replace_item":
        arguments["item_id"] = "order-42"
    args, normalized_options = normalize_item_arguments(operation, arguments)
    prepared = build_item_request(operation, args, normalized_options, ClientOperationDefaults())
    assert prepared.partition_key == expected


@pytest.mark.parametrize(
    "value,expected",
    [
        ("customer-17", BindingPartitionKey("components", ("customer-17",))),
        (None, BindingPartitionKey("components", (None,))),
        (_Undefined(), BindingPartitionKey("components", (UNDEFINED_PARTITION_KEY,))),
        (_Empty(), BindingPartitionKey("empty_sentinel")),
        ([], BindingPartitionKey("empty_sequence")),
        ((), BindingPartitionKey("empty_sequence")),
        ([None], BindingPartitionKey("components", (None,))),
        ([NonePartitionKeyValue], BindingPartitionKey("components", (UNDEFINED_PARTITION_KEY,))),
        ([_Undefined()], BindingPartitionKey("components", (UNDEFINED_PARTITION_KEY,))),
        ([{}], BindingPartitionKey("components", (UNDEFINED_PARTITION_KEY,))),
        (UserDict(), BindingPartitionKey("components", (UNDEFINED_PARTITION_KEY,))),
        (["tenant", UserDict()], BindingPartitionKey("components", ("tenant", UNDEFINED_PARTITION_KEY))),
        (
            ("customer-17", NonePartitionKeyValue, None),
            BindingPartitionKey("components", ("customer-17", UNDEFINED_PARTITION_KEY, None)),
        ),
    ],
)
def test_feed_range_normalization_preserves_missing_components_rust(value, expected):
    """Feed range keys keep missing-path markers, including inside a list."""
    assert normalize_feed_range_partition_key(value) == expected


def test_query_components_do_not_erase_undefined_rust():
    """Query keys keep "path is missing" apart from "value is None".

    Unlike point operations, a query keeps a missing-path marker inside a list,
    because the two match different items. In continuation text a missing path is
    written as {} and None as null.
    """
    key = query_partition_key_components(["tenant", _Undefined(), None])
    assert key.values == ("tenant", UNDEFINED_PARTITION_KEY, None)
    assert serialize_partition_key_for_continuation(key) == '["tenant",{},null]'


def test_component_snapshots_and_identity_are_immutable_and_type_sensitive_rust():
    """The key copies the caller's list, cannot be changed, and keeps value types
    apart.

    True and 1, 0.0 and -0.0, and 1 and 1.0 are equal in Python but are different
    keys to the service.
    """
    values = ["tenant", 7]
    key = normalize_partition_key(values)
    values[0] = "changed"
    assert key.values == ("tenant", 7)
    with pytest.raises(FrozenInstanceError):
        key.values = ()
    assert normalize_partition_key(True) != normalize_partition_key(1)
    assert normalize_partition_key(-0.0) != normalize_partition_key(0.0)
    assert normalize_partition_key(1) != normalize_partition_key(1.0)


def test_scalar_subclasses_keep_their_underlying_values_rust():
    """Subclasses of str, int and float are read for their real value.

    Each class here overrides __str__, __int__ or __float__ to return a wrong value.
    The key must use the real value instead.
    """
    class Text(str):
        def __str__(self):
            return "wrong"

    class Number(int):
        def __int__(self):
            return 999

    class Real(float):
        def __float__(self):
            return 999.0

    assert normalize_partition_key(Text("tenant")).values == ("tenant",)
    assert normalize_partition_key(Text("\ud83d\ude00")).values == ("\U0001f600",)
    assert normalize_partition_key(Number(7)).values == (7,)
    assert normalize_partition_key(Real(1.25)).values == (1.25,)


@pytest.mark.parametrize(
    "value,expected",
    [
        ("tenant", "tenant"),
        ("\u4e2d\U0001f600", "\u4e2d\U0001f600"),
        ("\ud800\udc00", "\U00010000"),
        ("\ud83d\ude00", "\U0001f600"),
        ("\udbff\udfff", "\U0010ffff"),
        ("a\ud83d\ude00\ud800\udc00z", "a\U0001f600\U00010000z"),
        ("\ud800", "\ud800"),
        ("\udc00", "\udc00"),
        ("\udc00\ud800", "\udc00\ud800"),
    ],
)
def test_unicode_keys_and_continuation_text_are_stable_rust(value, expected):
    """Unicode text gives one key however it arrived, and continuation text is
    unchanged.

    A character outside the basic range can arrive as one character or as a
    surrogate pair; both give the same key. An unpaired surrogate is kept as is. The
    continuation text matches json.dumps of the caller's list, so saved continuation
    text still works. The caller's list is not changed.
    """
    assert normalize_partition_key(value).values == (expected,)
    components = ["tenant", value, None]
    for key in (
        normalize_partition_key(components),
        query_partition_key_components(components),
    ):
        assert key.values == ("tenant", expected, None)
        assert serialize_partition_key_for_continuation(key) == json.dumps(
            components, separators=(",", ":"), allow_nan=False
        )
    assert components == ["tenant", value, None]


@pytest.mark.parametrize("key_shape", ["scalar", "hierarchical", "query"])
@pytest.mark.parametrize("async_mode", [False, True])
@pytest.mark.asyncio
async def test_extension_accepts_unicode_key_from_value_and_old_header_rust(key_shape, async_mode):
    """The compiled extension accepts a Unicode key built from the value or from old
    header text.

    The call uses a fake client handle. The extension reads the key before the
    handle, so a TypeError about "_DriverHandle" shows the key was accepted. Single,
    multi-part and query keys are checked, for sync and async.
    """
    extension = pytest.importorskip("azure.cosmos._rust")
    value = "\ud83d\ude00"
    components = ["tenant", value, None]
    if key_shape == "scalar":
        key = normalize_partition_key(value)
        old_header_values = json.loads(r'["\ud83d\ude00"]')
    else:
        key = (
            normalize_partition_key(components)
            if key_shape == "hierarchical"
            else query_partition_key_components(components)
        )
        old_header_values = json.loads(r'["tenant","\ud83d\ude00",null]')
    request = build_read_item_request(
        container_link="dbs/d/colls/c",
        item_id="item",
        partition_key_value=value,
        container_rid=None,
        request_options={},
    )
    method = extension.read_item_async if async_mode else extension.read_item
    # Both keys must be accepted before the fake handle is rejected.
    for typed_key in (key, normalize_partition_key(old_header_values)):
        with pytest.raises(TypeError, match="_DriverHandle"):
            result = method(
                "unicode-partition-key-test-unused-handle",
                replace(request, partition_key=typed_key),
            )
            if async_mode:
                await result


def test_change_feed_does_not_turn_the_empty_sentinel_into_null_rust():
    """A change feed on a container with no partition key keeps that meaning.

    It must not become a key of None, which would read a different set of changes.
    """
    from azure.cosmos._helpers._change_feed import _normalize_change_feed_settings

    assert (
        _normalize_change_feed_settings({"partition_key": _Empty()})["partition_key"].kind
        == "empty_sentinel"
    )


@pytest.mark.parametrize(
    "value",
    [
        float("nan"),
        float("inf"),
        10**500,
        {"invalid": 1},
        [1, 2, 3, 4],
        b"bytes",
        [[1]],
        Ellipsis,
        [Ellipsis],
    ],
)
def test_invalid_public_components_fail_explicitly_rust(value):
    """Values that cannot be a partition key raise an error right away.

    This covers NaN, infinity, integers that are too large, more than three key
    parts, and types that are not keys (a non-empty dict, bytes, a nested list, and
    Ellipsis).
    """
    with pytest.raises((ValueError, TypeError)):
        normalize_partition_key(value)


@pytest.mark.parametrize(
    "kind,values",
    [
        ("unknown", ()),
        ("components", ()),
        ("components", ["a"]),
        ("cross_partition", ("a",)),
        ("extract", (None,)),
        ("components", ({},)),
    ],
)
def test_invalid_private_shapes_are_rejected_rust(kind, values):
    """The key record cannot be built in a state that makes no sense.

    This covers an unknown kind, a values kind with no values, a list instead of a
    tuple, values on a kind that has none, and an empty dict where the missing-path
    marker belongs.
    """
    with pytest.raises((ValueError, TypeError)):
        BindingPartitionKey(kind, values)


@pytest.mark.parametrize(
    "value,expected",
    [("customer-17", "customer-17"), ("\ud83d\ude00", "\U0001f600")],
)
def test_read_preparation_does_not_encode_or_decode_partition_json_rust(
    monkeypatch, value, expected
):
    """Preparing a read never converts the key to or from JSON text.

    json.dumps and json.loads are replaced with functions that fail if called. The
    finished request holds only the typed key, with no text copy of it.
    """
    def forbidden(*args, **kwargs):
        raise AssertionError("Internal partition-key JSON conversion")

    monkeypatch.setattr(json, "dumps", forbidden)
    monkeypatch.setattr(json, "loads", forbidden)
    prepared = build_read_item_request(
        container_link="dbs/d/colls/c",
        item_id="item",
        partition_key_value=value,
        container_rid=None,
        request_options={},
    )
    assert prepared.partition_key == BindingPartitionKey("components", (expected,))
    assert not hasattr(prepared, "partition_key_header")


def test_customer_header_is_decoded_only_at_the_external_input_boundary_rust():
    """A partition key header set by the caller is read from JSON text.

    null, true and {} (missing path) are kept. An empty list means search every
    partition.
    """
    assert parse_customer_partition_key_header("[null,true,{}]") == BindingPartitionKey(
        "components", (None, True, UNDEFINED_PARTITION_KEY)
    )
    assert parse_customer_partition_key_header("[]").kind == "cross_partition"


@pytest.mark.parametrize("resource", ["databases", "containers"])
def test_unused_raw_headers_are_not_parsed_rust(resource):
    """Listing databases or containers ignores an item partition key, even if it is invalid JSON."""
    from azure.cosmos._metadata_feed_requests import build_list_containers_page, build_list_databases_page

    headers = {"x-ms-documentdb-partitionkey": "invalid-json"}
    if resource == "databases":
        request = build_list_databases_page(options={}, req_headers=headers)
    else:
        request = build_list_containers_page(path="dbs/d/colls", options={}, req_headers=headers)
    assert request.partition_key == BindingPartitionKey("cross_partition")
    assert "x-ms-documentdb-partitionkey" not in request.headers


@pytest.mark.parametrize(
    "method",
    [
        "create_item",
        "upsert_item",
        "replace_item",
        "read_item",
        "delete_item",
        "patch_item",
        "feed_range_from_partition_key",
    ],
)
@pytest.mark.parametrize("async_mode", [False, True])
def test_extension_rejects_untyped_key_parts_before_sending_rust(method, async_mode):
    """The compiled extension rejects a key part it does not recognize.

    The request is a stand-in whose key holds an empty dict. The extension must
    raise a TypeError instead of guessing, before it uses the fake client handle.
    """
    extension = pytest.importorskip("azure.cosmos._rust")
    request = SimpleNamespace(
        protocol_version=PreparedRequest.protocol_version,
        op=method,
        container_link="dbs/d/colls/c",
        partition_key=SimpleNamespace(kind="components", values=({},)),
        headers={},
        settings=RequestSettings(),
        body_bytes=b'{"id":"item"}',
        item_id="item",
    )
    with pytest.raises(TypeError, match="Unsupported partition-key component"):
        getattr(extension, method + ("_async" if async_mode else ""))(
            "unused-handle", request
        )


@pytest.mark.parametrize("async_mode", [False, True])
def test_query_cursor_rejects_untyped_key_before_sending_rust(async_mode):
    with local_cosmos_server() as server:
        subprocess.run(
            sdk_python_command(
                "from common.test_typed_partition_key_unit import _check_cursor_key; "
                "_check_cursor_key(sys.argv[1], sys.argv[2] == 'True')",
                server.endpoint, str(async_mode),
            ),
            env={**os.environ, "AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED": "false"},
            check=True, timeout=30,
        )
        assert all(request.path == "/" for request in server.requests)


def _check_cursor_key(endpoint, async_mode):
    from azure.cosmos import _rust

    runtime = CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=False))
    with CosmosClient(endpoint, "ZmFrZQ==", runtime=runtime) as client:
        handle = client._adapter._ensure_driver_handle()
        request = SimpleNamespace(
            protocol_version=PreparedRequest.protocol_version, op="query_items",
            container_link="dbs/d/colls/c", body_bytes=b'{"query":{"query":"SELECT * FROM c"}}',
            partition_key=SimpleNamespace(kind="components", values=({},)),
            headers={}, settings=RequestSettings(),
        )
        fetch = _rust.fetch_page_with_cursor_async if async_mode else _rust.fetch_page_with_cursor
        with pytest.raises(TypeError, match="Unsupported partition-key component"):
            fetch(handle, request, _rust._ItemFeedCursor())


@pytest.mark.parametrize(
    "method",
    [
        "read_item",
        "read_feed_ranges",
        "is_feed_range_subset",
        "feed_range_from_partition_key",
    ],
)
@pytest.mark.parametrize("async_mode", [False, True])
def test_old_request_version_is_rejected_before_reading_key_text_rust(
    method, async_mode
):
    """A request with an older version number is rejected before its key text is read.

    The stand-in request carries an older version and a key as JSON text. The
    extension must fail on the version alone, for sync and async.
    """
    extension = pytest.importorskip("azure.cosmos._rust")
    request = SimpleNamespace(
        protocol_version=2,
        container_link="dbs/d/colls/c",
        partition_key_header='["tenant"]',
        headers={},
        settings=RequestSettings(),
        item_id="item",
    )
    with pytest.raises(ValueError, match="protocol version"):
        getattr(extension, method + ("_async" if async_mode else ""))(
            "unused-handle", request
        )


def test_prepared_records_require_typed_keys_rust():
    """Prepared point and page requests refuse a partition key given as JSON text."""
    with pytest.raises(TypeError, match="BindingPartitionKey"):
        PreparedRequest("read_item", "dbs/d/colls/c", b"", '["tenant"]')
    with pytest.raises(TypeError, match="BindingPartitionKey"):
        PreparedPageRequest("query_items", "dbs/d/colls/c", partition_key='["tenant"]')


@pytest.mark.parametrize(
    "op,payload",
    [
        (
            "query_items",
            {"query": {"query": "SELECT * FROM c"}, "allow_cross_partition": True},
        ),
        (
            "query_items_change_feed", {"mode": "LatestVersion", "start": "Now"},
        ),
        ("read_all_items", {}),
    ],
)
@pytest.mark.parametrize("async_mode", [False, True])
def test_feed_readers_check_client_handle_before_request_body_rust(
    op, payload, async_mode
):
    """Feed readers in the compiled extension check the client handle first.

    The request body holds a key as text, which is not allowed, but the call must
    fail on the fake client handle before the body is checked.
    """
    extension = pytest.importorskip("azure.cosmos._rust")
    request = PreparedRequest(
        op,
        "dbs/d/colls/c",
        json.dumps({**payload, "partition_key": '["tenant"]'}).encode(),
        BindingPartitionKey("cross_partition"),
    )
    method = (
        extension.fetch_page_with_cursor_async if async_mode else extension.fetch_page_with_cursor
    )
    with pytest.raises(TypeError, match="_DriverHandle"):
        method("unused-handle", request, extension._ItemFeedCursor())


@pytest.mark.parametrize(
    "value,kind",
    [
        (_Empty(), "empty_sentinel"),
        ([], "empty_sequence"),
        (_Undefined(), "components"),
        (None, "components"),
    ],
)
def test_feed_range_request_keeps_key_kind_rust(value, kind):
    """A feed range request keeps the kind of key the caller gave.

    A container with no partition key, an empty list and a real value stay apart. A
    missing path and None are both real values here. The request has no body.
    """
    from azure.cosmos._feed_range_requests import (
        build_partition_key_range_request,
    )

    request = build_partition_key_range_request(
        container_link="dbs/d/colls/c",
        partition_key_value=value,
    )
    assert request.partition_key.kind == kind
    assert request.body_bytes == b""
