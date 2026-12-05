# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check batch routing and public outcomes without a service."""

import asyncio
import ast
import json
import time
from collections import UserDict
from copy import deepcopy
from pathlib import Path
from types import MappingProxyType
from unittest.mock import MagicMock

import pytest

from azure.core import MatchConditions
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._backend.cosmos_adapter import CosmosAdapter
from azure.cosmos._backend.errors import BindingProtocolError
from azure.cosmos._backend.operations import OP_TO_BINDING_FUNCTION_NAME
from azure.cosmos._cosmos_responses import CosmosList
from azure.cosmos._helpers._client_context import CosmosClientContext, ClientOperationDefaults
from azure.cosmos.aio._backend.cosmos_adapter import AsyncCosmosAdapter
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos.container import ContainerProxy
from azure.cosmos.exceptions import CosmosBatchOperationError, CosmosHttpResponseError


class BatchBackend(CosmosAdapter):
    name = "rust"

    def __init__(self):
        self.send = MagicMock(
            return_value=BackendResponse(
                200,
                headers={"x-ms-request-charge": "2.0", "x-ms-session-token": "0:1"},
                body=b'[{"statusCode":201,"resourceBody":{"id":"a","pk":"bank"}}]',
            )
        )

    def execute(self, prepared, *, deadline=None):
        return self.send(prepared, deadline=deadline)


class AsyncBatchBackend(AsyncCosmosAdapter):
    name = "rust"

    def __init__(self):
        self.send = BatchBackend().send

    async def execute(self, prepared, *, deadline=None):
        return self.send(prepared, deadline=deadline)


@pytest.fixture(name="batch_client", params=["sync", "async"])
def _batch_client_fixture(request):
    asynchronous = request.param == "async"
    backend = AsyncBatchBackend() if asynchronous else BatchBackend()
    connection = MagicMock()
    connection.Batch.side_effect = AssertionError("Legacy batch must not run")
    context = CosmosClientContext(
        backend,
        defaults=ClientOperationDefaults(
            priority="High", throughput_bucket=7, operation_timeout_seconds=15
        ),
    )
    cls = AsyncContainerProxy if asynchronous else ContainerProxy
    container = cls(connection, "dbs/db", "orders", _client_context=context)
    container._get_properties_with_options = MagicMock(
        side_effect=AssertionError("Legacy metadata must not run")
    )

    def call(operations=None, partition_key="bank", **kwargs):
        operations = (
            operations
            if operations is not None
            else [("create", ({"id": "a", "pk": "bank"},))]
        )
        result = container.execute_item_batch(operations, partition_key, **kwargs)
        return asyncio.run(result) if asynchronous else result

    yield call, backend, context
    connection.Batch.assert_not_called()
    container._get_properties_with_options.assert_not_called()


@pytest.mark.parametrize("mapping", [UserDict, MappingProxyType])
def test_batch_accepts_mapping_item_bodies_rust(batch_client, mapping):
    call, backend, _ = batch_client
    expected = {"id": "a", "pk": "bank"}
    body = mapping(expected.copy())
    call([("create", (body,)), ("upsert", (body,)), ("replace", ("a", body))])
    entries = json.loads(backend.send.call_args.args[0].body_bytes)
    assert [entry["resourceBody"] for entry in entries] == [expected] * 3
    assert body == expected


@pytest.mark.parametrize("entry", [
    ("create", ([1, 2],)),
    ("upsert", ("order",)),
    ("replace", ("b", None)),
    ("replace", ("b", '{"id":"b","pk":"bank"}')),
])
def test_wrong_batch_body_type_rejects_entire_batch_rust(batch_client, entry):
    """A good first entry does not hide a bad second one, and nothing is sent.

    Batch replace does not accept encoded JSON text, unlike ``replace_item``.
    """
    call, backend, _ = batch_client
    with pytest.raises(TypeError) as error:
        call([("create", ({"id": "a", "pk": "bank"},)), entry])
    assert str(error.value) == f"{entry[0]} body at batch index 1 must be a mapping."
    backend.send.assert_not_called()


def test_native_batch_request_and_result_rust(batch_client):
    call, backend, context = batch_client
    hook = MagicMock()
    before = time.monotonic()
    result = call(response_hook=hook, session_token="0:1")
    prepared = backend.send.call_args.args[0]
    assert OP_TO_BINDING_FUNCTION_NAME[prepared.op] == "execute_item_batch"
    assert prepared.container_link == "dbs/db/colls/orders"
    assert prepared.partition_key.values == ("bank",)
    assert json.loads(prepared.body_bytes) == [
        {"operationType": "Create", "resourceBody": {"id": "a", "pk": "bank"}}
    ]
    assert before < backend.send.call_args.kwargs["deadline"] <= time.monotonic() + 15
    assert isinstance(result, CosmosList)
    assert result[0]["resourceBody"]["id"] == "a"
    assert result.get_response_headers()["x-ms-request-charge"] == "2.0"
    assert context.response_state.last_response_headers["x-ms-session-token"] == "0:1"
    hook.assert_called_once()


@pytest.mark.parametrize(
    "operations, index",
    [
        ([("delete_item", ("a",))], 0),
        ([("read", ("a",)), ("delete_item", ("b",))], 1),
        ([("read", ("a",)), ("replace", ("b",))], 1),
        ([("read", ("a",)), ("delete", ("b", "extra"))], 1),
    ],
)
def test_invalid_batch_entry_fails_before_dispatch_rust(batch_client, operations, index):
    call, backend, _ = batch_client
    with pytest.raises(ValueError, match=rf"batch index {index}\b"):
        call(operations)
    backend.send.assert_not_called()


@pytest.mark.parametrize("entry", [("read",), ()])
def test_batch_entry_missing_field_raises_value_error_rust(batch_client, entry):
    call, backend, _ = batch_client
    with pytest.raises(ValueError, match=r"Operation 0 in batch is missing a field"):
        call([entry])
    backend.send.assert_not_called()


def test_batch_operation_name_must_be_string_rust(batch_client):
    call, backend, _ = batch_client
    with pytest.raises(TypeError, match=r"batch index 0 must be a string"):
        call([(1, ("a",))])
    backend.send.assert_not_called()


def test_extra_batch_field_is_not_silently_discarded_rust(batch_client):
    call, backend, _ = batch_client
    with pytest.raises(ValueError, match=r"Too many fields at batch index 1\b"):
        call([("read", ("a",)), ("delete", ("b",), {}, {"if_match_etag": "expected-version"})])
    backend.send.assert_not_called()


@pytest.mark.parametrize("kwargs", [
    {"etag": "old"},
    {"match_condition": MatchConditions.IfNotModified},
    {"match_condition": MatchConditions.IfModified},
])
def test_batch_level_condition_is_rejected_before_sending_rust(batch_client, kwargs):
    """A batch does not support a condition for the whole batch, so any condition
    fails before a request is sent, even an incomplete one."""
    call, backend, _ = batch_client
    with pytest.raises(TypeError, match=r"execute_item_batch\(\) does not support If-(None-)?Match conditions"):
        call(**kwargs)
    backend.send.assert_not_called()


def test_unknown_batch_keyword_does_not_send_rust(batch_client):
    call, backend, _ = batch_client
    with pytest.raises(TypeError, match="unrecognized_option"):
        call(unrecognized_option=1)
    backend.send.assert_not_called()


@pytest.mark.parametrize("option", ["if_match_etags", "filter_predicate"])
def test_unsupported_delete_option_rejects_entire_batch_rust(batch_client, option):
    call, backend, _ = batch_client
    with pytest.raises(TypeError) as error:
        call([("read", ("a",)), ("delete", ("b",), {option: "condition"})])
    assert str(error.value) == f"Unsupported option {option!r} for delete at batch index 1."
    backend.send.assert_not_called()


def test_shared_batch_options_keep_condition_on_each_delete_rust(batch_client):
    call, backend, _ = batch_client
    options = {"if_match_etag": "expected-version"}
    call([("delete", ("a",), options), ("delete", ("b",), options)])
    body = json.loads(backend.send.call_args.args[0].body_bytes)
    assert body == [
        {"operationType": "Delete", "id": "a", "ifMatch": "expected-version"},
        {"operationType": "Delete", "id": "b", "ifMatch": "expected-version"},
    ]
    assert options == {"if_match_etag": "expected-version"}


def test_conditions_patch_and_caller_snapshot_rust(batch_client):
    call, backend, _ = batch_client
    operations = [
        ("replace", ("a", {"id": "a"}), {"if_match_etag": "etag"}),
        ("delete", ("b",), {"if_match_etag": "other"}),
        (
            "patch",
            ("a", [{"op": "incr", "path": "/balance", "value": 1}]),
            {"filter_predicate": "from c where c.balance = 0"},
        ),
    ]
    original = deepcopy(operations)
    call(operations, partition_key=["bank", "branch"])
    prepared = backend.send.call_args.args[0]
    body = json.loads(prepared.body_bytes)
    assert body[0]["ifMatch"] == "etag"
    assert body[1]["ifMatch"] == "other"
    assert body[2]["resourceBody"]["condition"] == "from c where c.balance = 0"
    assert operations == original
    assert prepared.partition_key.values == ("bank", "branch")


_ENTRIES = {
    "create": ("create", ({"id": "a"},)),
    "upsert": ("upsert", ({"id": "a"},)),
    "read": ("read", ("a",)),
    "delete": ("delete", ("a",)),
    "replace": ("replace", ("a", {"id": "a"})),
    "patch": ("patch", ("a", [{"op": "add", "path": "/x", "value": 1}])),
}


@pytest.mark.parametrize("entry", list(_ENTRIES))
@pytest.mark.parametrize("etag", ["*", "etag", None])
def test_if_none_match_etag_is_rejected_on_every_entry_before_sending_rust(batch_client, entry, etag):
    """``if_none_match_etag`` raises ``TypeError`` on every batch entry, for any value.

    The service backend doesn't check If-None-Match inside a batch, so an ``upsert``
    with ``"*"`` would still overwrite an existing item. Nothing is sent.
    """
    call, backend, _ = batch_client
    name, args = _ENTRIES[entry]
    with pytest.raises(TypeError, match=r"^if_none_match_etag is not supported at batch index 1"):
        call([("read", ("z",)), (name, args, {"if_none_match_etag": etag})])
    backend.send.assert_not_called()


@pytest.mark.parametrize("entry", ["create", "read"])
@pytest.mark.parametrize("etag", ["etag", None])
def test_if_match_etag_is_rejected_on_create_and_read_before_sending_rust(batch_client, entry, etag):
    """if_match_etag on a create or read batch entry raises ``TypeError``.

    The service backend doesn't check If-Match on these entries, so the condition
    would be ignored. Any value, including None, is rejected and nothing is sent.
    """
    call, backend, _ = batch_client
    name, args = _ENTRIES[entry]
    with pytest.raises(TypeError, match=rf"^if_match_etag is not supported on {entry} at batch index 0"):
        call([(name, args, {"if_match_etag": etag})])
    backend.send.assert_not_called()


@pytest.mark.parametrize("entry", ["upsert", "replace", "patch", "delete"])
def test_if_match_etag_is_sent_on_checked_entries_rust(batch_client, entry):
    call, backend, _ = batch_client
    name, args = _ENTRIES[entry]
    call([(name, args, {"if_match_etag": "etag"})])
    assert json.loads(backend.send.call_args.args[0].body_bytes)[0]["ifMatch"] == "etag"


def test_generator_of_operations_is_sent_like_a_list_rust(batch_client):
    """Any iterable of entries is accepted, so a generator works like a list.

    The SDK copies the entries before reading them; a generator can't be copied
    directly, so it is read into a list first. The caller's options stay unchanged.
    """
    call, backend, _ = batch_client
    options = {"if_match_etag": "etag"}
    call(("upsert", ({"id": str(i)},), options) for i in range(3))
    body = json.loads(backend.send.call_args.args[0].body_bytes)
    assert [entry["resourceBody"]["id"] for entry in body] == ["0", "1", "2"]
    assert all(entry["ifMatch"] == "etag" for entry in body)
    assert options == {"if_match_etag": "etag"}


@pytest.mark.parametrize("etag, error", [
    (None, TypeError), (False, TypeError), (0, TypeError), ("", ValueError), ("  ", ValueError),
])
def test_etag_that_is_not_a_usable_string_is_rejected_before_sending_rust(batch_client, etag, error):
    """An entry's ETag must be a non-empty string.

    Any other value could be sent as something that is not a real ETag, so an entry
    the app meant to protect would not be checked as intended. ``None`` is rejected
    too: it often comes from ``item.get("_etag")``, and dropping the condition would
    run the entry unchecked. The whole batch is rejected and nothing is sent.
    """
    call, backend, _ = batch_client
    operations = [("read", ("a",)), ("delete", ("b",), {"if_match_etag": etag})]
    with pytest.raises(error, match="if_match_etag at batch index 1"):
        call(operations)
    backend.send.assert_not_called()


@pytest.mark.parametrize("form", ["request_options", "initial_headers"])
def test_call_priority_and_bucket_beat_the_client_defaults_rust(batch_client, form):
    """A priority or throughput bucket given on the call wins over the client's defaults.

    This holds whether the call gives them as headers in ``initial_headers`` or as
    keys in ``request_options``. The client's defaults are High and 7.
    """
    call, backend, _ = batch_client
    call(**{form: {"x-ms-cosmos-priority-level": "Low", "x-ms-cosmos-throughput-bucket": 3}})
    headers = {name.lower(): value for name, value in backend.send.call_args.args[0].headers.items()}
    assert headers["x-ms-cosmos-priority-level"] == "Low"
    assert headers["x-ms-cosmos-throughput-bucket"] == "3"


@pytest.mark.parametrize(
    "operations, escaped",
    [
        ([("read", ("caf\u00e9",)), ("delete", ("caf\u00e9",))], True),
        (
            [
                ("read", ("caf\u00e9",)),
                ("upsert", ({"id": "caf\u00e9", "pk": "bank"},)),
            ],
            False,
        ),
    ],
)
def test_compact_utf8_batch_escapes_only_bodyless_batches_rust(operations, escaped):
    """Compact UTF-8 applies only when a batch carries an item body, as in legacy."""
    backend = BatchBackend()
    context = CosmosClientContext(
        backend, defaults=ClientOperationDefaults(enable_compact_utf8_item_writes=True)
    )
    container = ContainerProxy(MagicMock(), "dbs/db", "orders", _client_context=context)
    container.execute_item_batch(operations, "bank")
    body = backend.send.call_args.args[0].body_bytes
    assert (b"caf\\u00e9" in body) is escaped
    assert ("caf\u00e9".encode("utf-8") in body) is not escaped


@pytest.mark.parametrize("status", [400, 404, 409, 412])
def test_atomic_error_contract_rust(batch_client, status):
    call, backend, context = batch_client
    results = [{"statusCode": 424}, {"statusCode": status}, {"statusCode": 424}]
    backend.send.return_value = BackendResponse(
        207, body=json.dumps(results).encode(), headers={"x-ms-request-charge": "3.0"}
    )
    hook = MagicMock()
    with pytest.raises(CosmosBatchOperationError) as caught:
        call(response_hook=hook)
    assert caught.value.error_index == 1
    assert caught.value.status_code == status
    assert caught.value.operation_responses == results
    assert context.response_state.last_response_headers["x-ms-request-charge"] == "3.0"
    hook.assert_not_called()
    backend.send.assert_called_once()


@pytest.mark.parametrize("status", [400, 413, 429, 503])
def test_request_error_is_not_replayed_rust(batch_client, status):
    call, backend, _ = batch_client
    backend.send.return_value = BackendResponse(status, body=b'{"message":"rejected"}')
    with pytest.raises(CosmosHttpResponseError) as caught:
        call()
    assert caught.value.status_code == status
    backend.send.assert_called_once()


def test_oversized_batch_retains_error_code_and_raw_response_rust(batch_client):
    call, backend, context = batch_client
    body = b'{"Errors":["Request size is too large"]}'
    backend.send.return_value = BackendResponse(
        413,
        body=body,
        headers={"x-ms-activity-id": "batch-too-large", "x-ms-request-charge": "2.5"},
    )
    hook = MagicMock()
    with pytest.raises(CosmosHttpResponseError) as caught:
        call(response_hook=hook)
    assert caught.value.status_code == 413
    assert caught.value.message.startswith("(RequestEntityTooLarge)")
    assert caught.value.error.code == "RequestEntityTooLarge"
    assert caught.value.response.body() == body
    assert caught.value.response.text() == body.decode("utf-8")
    assert caught.value.http_error_message == body.decode("utf-8")
    assert (
        context.response_state.last_response_headers["x-ms-activity-id"]
        == "batch-too-large"
    )
    hook.assert_not_called()
    backend.send.assert_called_once()


def test_hook_failure_is_not_replayed_rust(batch_client):
    call, backend, _ = batch_client
    with pytest.raises(RuntimeError, match="hook failed"):
        call(response_hook=MagicMock(side_effect=RuntimeError("hook failed")))
    backend.send.assert_called_once()


@pytest.mark.parametrize(
    "options,error,name", [
        ({"retry_write": 0}, TypeError, "retry_write"),
        ({"connection_timeout": 2}, TypeError, "connection_timeout"),
        ({"populate_query_metrics": None}, TypeError, "populate_query_metrics"),
        ({"request_options": {"populateQueryMetrics": True}}, TypeError, "populate_query_metrics"),
        (
            {"request_options": {}, "feed_options": {"populate_query_metrics": False}},
            TypeError, "populate_query_metrics",
        ),
        ({"max_item_count": 1}, TypeError, "max_item_count"),
        ({"max_item_count": False}, TypeError, "max_item_count"),
        ({"max_item_count": None}, TypeError, "max_item_count"),
        ({"request_options": {"maxItemCount": None}}, TypeError, "max_item_count"),
        ({"request_options": {}, "feed_options": {"max_item_count": 1}}, TypeError, "max_item_count"),
        ({"availability_strategy": True}, TypeError, "availability_strategy"),
        ({"request_options": {"availabilityStrategy": {"threshold_ms": 10}}}, TypeError, "availability_strategy"),
        ({"feed_options": {"retry_total": 1}}, TypeError, "retry_total"),
        ({"request_options": {"raw_request_hook": None}}, TypeError, "raw_request_hook"),
        ({"raw_response_hook": None}, TypeError, "raw_response_hook"),
        ({"post_trigger_include": ["trigger"]}, TypeError, "trigger"),
        ({"timeout": 0}, ValueError, "timeout"),
    ]
)
def test_unsupported_options_fail_before_dispatch_rust(batch_client, options, error, name):
    call, backend, _ = batch_client
    with pytest.raises(error, match=name):
        call(**options)
    backend.send.assert_not_called()


@pytest.mark.parametrize("header", ["Accept", "Cache-Control", "User-Agent", "x-ms-version"])
def test_standard_initial_headers_are_passed_on_rust(batch_client, header):
    """Standard headers such as ``User-Agent`` or ``x-ms-version`` in
    ``initial_headers`` are passed on with the batch instead of being rejected.
    """
    call, backend, _ = batch_client
    result = call(initial_headers={header: "custom"})
    assert result[0]["resourceBody"]["id"] == "a"
    backend.send.assert_called_once()
    headers = {name.lower(): value for name, value in backend.send.call_args.args[0].headers.items()}
    assert headers[header.lower()] == "custom"


@pytest.mark.parametrize("body", [b"{}", b"[{}]", b'[{"statusCode":424}]'])
def test_invalid_response_is_not_replayed_rust(batch_client, body):
    call, backend, _ = batch_client
    backend.send.return_value = BackendResponse(200, body=body)
    with pytest.raises(BindingProtocolError):
        call()
    backend.send.assert_called_once()


@pytest.mark.parametrize(
    "status",
    [-1, -400, 0, 100, 199, 600, 999, None, True, False, "201", "-1", 201.5, [], {}],
)
@pytest.mark.parametrize("position", [0, 1])
def test_invalid_operation_status_never_returns_success_rust(
    batch_client, status, position
):
    call, backend, context = batch_client
    results = [{"statusCode": 201}, {"statusCode": 204}]
    results[position]["statusCode"] = status
    backend.send.return_value = BackendResponse(
        200,
        body=json.dumps(results).encode(),
        headers={"x-ms-activity-id": "invalid-batch-status"},
    )
    hook = MagicMock()
    with pytest.raises(
        BindingProtocolError, match=f"invalid statusCode at index {position}"
    ):
        call(response_hook=hook)
    assert (
        context.response_state.last_response_headers["x-ms-activity-id"]
        == "invalid-batch-status"
    )
    hook.assert_not_called()
    backend.send.assert_called_once()


def test_invalid_status_is_not_disguised_as_an_operation_error_rust(batch_client):
    call, backend, _ = batch_client
    backend.send.return_value = BackendResponse(
        207, body=b'[{"statusCode":424},{"statusCode":400},{"statusCode":-1}]'
    )
    with pytest.raises(BindingProtocolError, match="invalid statusCode at index 2"):
        call()
    backend.send.assert_called_once()


@pytest.mark.parametrize("count", [1, 3])
def test_whole_batch_rejected_with_minus_one_raises_public_400_rust(batch_client, count):
    """When the service refuses the whole batch, it can reply 200 with statusCode -1
    on every entry. A malformed ``session_token`` is one cause.

    The app gets a catchable 400 with the reply headers, not an internal error,
    and the hook isn't called.
    """
    call, backend, context = batch_client
    backend.send.return_value = BackendResponse(
        200,
        body=json.dumps([{"statusCode": -1, "requestCharge": 0}] * count).encode(),
        headers={"x-ms-activity-id": "rejected-batch"},
    )
    hook = MagicMock()
    with pytest.raises(CosmosHttpResponseError) as caught:
        call(response_hook=hook)
    assert type(caught.value) is CosmosHttpResponseError
    assert caught.value.status_code == 400
    assert "rejected the whole transactional batch" in str(caught.value)
    assert caught.value.headers["x-ms-activity-id"] == "rejected-batch"
    assert context.response_state.last_response_headers["x-ms-activity-id"] == "rejected-batch"
    hook.assert_not_called()
    backend.send.assert_called_once()


@pytest.mark.parametrize("status", [200, 201, 204, 304])
def test_valid_operation_status_preserves_result_and_hook_rust(batch_client, status):
    call, backend, _ = batch_client
    results = [{"statusCode": status}]
    backend.send.return_value = BackendResponse(200, body=json.dumps(results).encode())
    hook = MagicMock()
    assert call(response_hook=hook) == results
    hook.assert_called_once()
    backend.send.assert_called_once()


def test_telemetry_test_names_have_rust_suffix_rust():
    path = Path(__file__).with_name("test_batch_telemetry_unit.py")
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = [
        node.name
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
    ]
    assert len(names) == 9
    assert all(name.endswith("_rust") for name in names)
