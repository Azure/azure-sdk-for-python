# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check single-item write requests as a local test server receives them."""

import asyncio
from contextlib import contextmanager, nullcontext
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import subprocess
from threading import Event, Thread
from time import sleep
from uuid import uuid4

import pytest

from common.local_cosmos_server import partition_range_response
from common.sdk_subprocess import sdk_python_command

COLL = "/dbs/db/colls/coll"
ITEM = COLL + "/docs/utf8-item"
PK_HEADER = "x-ms-documentdb-partitionkey"
PK = "日本"
CREATE = "create café 日本 🎉"
UPSERT = "upsert مرحبا 日本 🚀"  # cspell:disable-line
REPLACE = "replace नमस्ते 日本 🌍"  # cspell:disable-line
PATCH = "patch שלום 日本 🎊"  # cspell:disable-line
PREDICATE = "FROM c WHERE c.pk = '日本'"
# cspell:ignore AQAAAAEAAAA


@contextmanager
def _serve_region(handler):
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            worker.join()


@pytest.fixture
def item_server():
    """Run a local server that answers metadata requests and records each item write.

    Set ``state["fail"]`` to a status code to make every item write fail with it.
    """
    state = {"writes": [], "reads": [], "fail": None, "lookups": 0,
             "key": {"paths": ["/pk"], "kind": "Hash", "version": 2}}

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, value, headers=None):
            payload = b"" if status == 304 else json.dumps(value).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            for name, header in (headers or {}).items():
                self.send_header(name, header)
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):
            path = self.path.rstrip("/")
            if not path:
                location = {"name": "East US", "databaseAccountEndpoint": endpoint}
                readers = [location]
                if "west" in state:
                    readers.append({"name": "West US", "databaseAccountEndpoint": state["west"]})
                self.reply(200, {
                    "id": "test", "_rid": "AQAAAA==", "_self": "",
                    "writableLocations": [location], "readableLocations": readers,
                    "enableMultipleWriteLocations": False,
                    "userConsistencyPolicy": {"defaultConsistencyLevel": "Session"},
                })
            elif path == COLL:
                state["lookups"] += 1
                if "hold_reply" in state and state["lookups"] == 1:
                    # Leave less than the driver's one-second minimum so the binding expires first.
                    sleep(0.25)
                replaced = state.get("recreate") and state["writes"]
                rid = "AQAAAAIAAAA=" if replaced else "AQAAAAEAAAA="
                key = dict(state["key"], paths=["/new"]) if replaced else state["key"]
                self.reply(200, {
                    "id": "coll", "_rid": rid, "_self": f"dbs/AQAAAA==/colls/{rid}/",
                    "_etag": '"container"', "_ts": 1,
                    **({"partitionKey": key} if key is not None else {}),
                })
            elif path.endswith("/pkranges"):
                self.reply(*partition_range_response(self.headers))
            elif path == ITEM:
                state["reads"].append(self.headers.get(PK_HEADER))
                state["read_endpoint"] = f"http://127.0.0.1:{self.server.server_port}"
                item = state.get("stored", {
                    "id": "utf8-item", "pk": PK, "count": 1, "_etag": '"item-etag"', "_ts": 1,
                })
                self.reply(200, item, {"etag": item["_etag"]})
            else:
                self.send_error(404)

        def write(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            headers = {name.lower(): value for name, value in self.headers.items()}
            state["writes"].append((self.command, self.path.rstrip("/"), body, headers))
            if state["fail"]:
                # A short retry delay keeps throttled cases fast.
                self.reply(state["fail"], {"code": "Injected", "message": "Injected test error."},
                           {"x-ms-retry-after-ms": "10"})
            elif "hold_reply" in state and len(state["writes"]) == 1:
                if self.command == "PUT":
                    state["stored"] = dict(json.loads(body), _etag='"committed"', _ts=2)
                state["hold_reply"].wait(10)
                self.close_connection = True
            elif state.get("recreate") and state["lookups"] == 1 and len(state["writes"]) > 1:
                # The new container uses another partition key path, so the old key doesn't match.
                self.reply(400, {"code": "BadRequest", "message": "Partition key mismatch."},
                           {"x-ms-substatus": "1001"})
            elif self.command == "PATCH":
                self.reply(200, {"id": "utf8-item", "pk": PK})
            else:
                self.reply(201 if self.command == "POST" else 200, json.loads(body))

        do_POST = do_PUT = do_PATCH = do_DELETE = write

        def log_message(self, *_args):
            pass

    with _serve_region(Handler) as endpoint:
        state["serve_west"] = lambda: _serve_region(Handler)
        try:
            yield endpoint, state
        finally:
            if "hold_reply" in state:
                state["hold_reply"].set()


def _run_client(scenario, surface, endpoint, settings=None):
    # Connection settings are read once per process, and the local server only
    # speaks HTTP/1.1, so each case runs the client in a new process.
    result = subprocess.run(
        sdk_python_command(
            "import sys; from common.test_item_writes_wire import _main; _main(*sys.argv[1:])",
            scenario, surface, endpoint, json.dumps(settings or {}),
        ),
        env={
            **os.environ,
            "AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED": "false",
            "NO_PROXY": "127.0.0.1",
        },
        capture_output=True, text=True, timeout=60, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("surface", ["sync", "async"])
@pytest.mark.parametrize("operation", ["create_item", "upsert_item", "replace_item"])
@pytest.mark.parametrize("recreate", [True, False], ids=["replaced", "unchanged"])
def test_invalid_cached_key_checks_container_identity_once(item_server, surface, operation, recreate):
    endpoint, state = item_server
    state["key"]["paths"] = ["/old"]
    state["recreate"] = recreate
    _run_client("invalid-key", surface, endpoint, {"operation": operation, "recreate": recreate})
    assert state["lookups"] == 2
    keys = [json.loads(headers[PK_HEADER]) for _, _, _, headers in state["writes"]]
    assert keys == ([["warmup"], ["A"]] if recreate else [["warmup"]])


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("surface", ["sync", "async"])
def test_customer_partition_key_path_can_change_after_recreation(item_server, surface):
    endpoint, state = item_server
    state["key"]["paths"] = ["/_partitionKey"]
    state["recreate"] = True
    _run_client("invalid-key", surface, endpoint,
                {"operation": "create_item", "recreate": True, "old_field": "_partitionKey"})
    assert [json.loads(headers[PK_HEADER]) for _, _, _, headers in state["writes"]] == [["warmup"], ["A"]]


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("surface", ["sync", "async"])
@pytest.mark.parametrize("operation", ["create_item", "upsert_item", "replace_item"])
def test_non_ascii_partition_key_is_read_again_after_recreation(item_server, surface, operation):
    """When the service rejects the old key, the retry uses the new path and keeps the text unchanged."""
    endpoint, state = item_server
    state["key"]["paths"] = ["/old"]
    state["recreate"] = True
    _run_client("invalid-key", surface, endpoint,
                {"operation": operation, "recreate": True, "old_value": "A", "new_value": PK, "compact": True})
    assert [json.loads(headers[PK_HEADER]) for _, _, _, headers in state["writes"]] == [["warmup"], ["A"], [PK]]
    _, rejected, retried = [body for _, _, body, _ in state["writes"]]
    assert retried == rejected
    assert PK.encode("utf-8") in retried


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("surface", ["sync", "async"])
@pytest.mark.parametrize("key", [
    {"paths": ["/_partitionKey"], "systemKey": True},
    {"paths": []},
    None,
    {"paths": ["/_partitionKey"]},
], ids=["system", "no-paths", "no-definition", "customer"])
def test_point_operations_distinguish_system_and_customer_keys(item_server, surface, key):
    endpoint, state = item_server
    state["key"] = {**state["key"], **key} if key is not None else None
    if not key or not key["paths"] or key.get("systemKey"):
        _run_client("no-definition" if key is None else "partitionless", surface, endpoint)
        assert not state["reads"] and not state["writes"]
    else:
        _run_client("customer-key", surface, endpoint)
        assert state["reads"] == ["[{}]"]
        assert [headers[PK_HEADER] for _, _, _, headers in state["writes"]] == ["[{}]"]


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("surface", ["sync", "async"])
def test_compact_utf8_item_writes_send_raw_utf8(item_server, surface):
    endpoint, state = item_server
    _run_client("compact", surface, endpoint)

    writes = [(method, path) for method, path, _, _ in state["writes"]]
    assert writes == [("POST", COLL + "/docs"), ("POST", COLL + "/docs"),
                      ("PUT", ITEM), ("PATCH", ITEM), ("PATCH", ITEM)]
    expected = [CREATE, UPSERT, REPLACE, PATCH, PREDICATE]
    for (_, _, body, headers), text in zip(state["writes"], expected):
        decoded = body.decode("utf-8")
        assert text in decoded
        assert "\\u65e5" not in decoded
        # The partition key header stays ASCII even when the body is raw UTF-8.
        assert headers[PK_HEADER] == '["\\u65e5\\u672c"]'


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("surface", ["sync", "async"])
def test_item_writes_escape_non_ascii_by_default(item_server, surface):
    endpoint, state = item_server
    _run_client("default", surface, endpoint)

    (_, _, body, _), = state["writes"]
    assert "日本" not in body.decode("utf-8")
    assert "\\u65e5" in body.decode("utf-8")


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("surface", ["sync", "async"])
def test_failed_item_write_is_not_applied_twice(item_server, surface):
    endpoint, state = item_server
    state["fail"] = 502
    _run_client("error", surface, endpoint)

    # A write may be sent again after a 502, but only when sending it again
    # cannot change the result. Group the requests by what was sent.
    sent = []
    for method, path, body, headers in state["writes"]:
        request = (method, path, body, headers.get("if-match"))
        if not sent or sent[-1] != request:
            sent.append(request)
    assert [(method, path) for method, path, _, _ in sent] == [
        ("POST", COLL + "/docs"), ("PUT", ITEM), ("PATCH", ITEM), ("PUT", ITEM)]

    # An increment is not sent as a patch request. The SDK reads the item,
    # adds one to the value it read, and saves the item only if it has not
    # changed since the read. Every attempt saves the same value, so the
    # increment is applied at most once.
    _, _, increment_body, if_match = sent[-1]
    assert json.loads(increment_body)["count"] == 2
    assert if_match == '"item-etag"'


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("surface", ["sync", "async"])
@pytest.mark.parametrize("settings,attempts", [
    ({}, 10),
    ({"retry_throttle_total": 2}, 3),
    ({"retry_throttle_total": 0}, 1),
], ids=["default", "two-retries", "no-retries"])
def test_throttled_item_write_uses_client_retry_settings(item_server, surface, settings, attempts):
    endpoint, state = item_server
    state["fail"] = 429
    _run_client("throttle", surface, endpoint, settings)

    # One first attempt plus the configured number of retries.
    assert len(state["writes"]) == attempts


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("surface", ["sync", "async"])
def test_retried_compact_utf8_write_sends_same_bytes(item_server, surface):
    endpoint, state = item_server
    state["fail"] = 429
    _run_client("throttle", surface, endpoint, {"enable_compact_utf8_item_writes": True, "retry_throttle_total": 2})

    expected = json.dumps({"id": "utf8-item", "pk": PK}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    assert [body for _, _, body, _ in state["writes"]] == [expected] * 3
    # Content-Length counts bytes. It would be smaller if it counted characters.
    assert [headers["content-length"] for _, _, _, headers in state["writes"]] == [str(len(expected))] * 3


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("surface", ["sync", "async"])
@pytest.mark.parametrize("operation", ["create_item", "upsert_item", "replace_item"])
def test_item_write_sends_custom_content_type(item_server, surface, operation):
    _check_content_type(item_server, surface, operation, "application/vnd.contoso+json", "application/vnd.contoso+json")


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("surface", ["sync", "async"])
@pytest.mark.parametrize("content_type,expected", [
    (None, "application/json-patch+json"),
    ("application/vnd.contoso.patch+json", "application/vnd.contoso.patch+json"),
], ids=["default", "custom"])
@pytest.mark.parametrize("compact", [False, True], ids=["compact-off", "compact-on"])
@pytest.mark.skip(reason="driver-gap: the driver always sends application/json_patch+json for a patch")
def test_patch_content_type(item_server, surface, content_type, expected, compact):
    _check_content_type(item_server, surface, "patch_item", content_type, expected, compact)


def _check_content_type(item_server, surface, operation, content_type, expected, compact=False):
    endpoint, state = item_server
    _run_client("content-type", surface, endpoint,
                {"operation": operation, "content_type": content_type, "compact": compact})
    assert [headers["content-type"] for _, _, _, headers in state["writes"]] == [expected]


def _compact_writes(container):
    item = {"id": "utf8-item", "pk": PK, "content": CREATE}
    yield container.create_item(dict(item))
    yield container.upsert_item({**item, "content": UPSERT})
    yield container.replace_item(item["id"], {**item, "content": REPLACE})
    operations = [{"op": "set", "path": "/content", "value": PATCH}]
    yield container.patch_item(item["id"], partition_key=PK, patch_operations=operations)
    yield container.patch_item(item["id"], partition_key=PK, patch_operations=operations,
                               filter_predicate=PREDICATE)


def _failing_writes(container):
    """Return a function for each write; each one is expected to fail."""
    item = {"id": "utf8-item", "pk": PK}
    return [
        lambda: container.create_item(dict(item)),
        lambda: container.replace_item(item["id"], dict(item)),
        lambda: container.patch_item(item["id"], partition_key=PK,
                                     patch_operations=[{"op": "set", "path": "/content", "value": PATCH}]),
        lambda: container.patch_item(item["id"], partition_key=PK,
                                     patch_operations=[{"op": "incr", "path": "/count", "value": 1}]),
    ]


def _missing_key_operations(container, scenario):
    from azure.cosmos.exceptions import CosmosHttpResponseError
    from azure.cosmos.partition_key import NonePartitionKeyValue

    for operation in (
        lambda: container.read_item("utf8-item", partition_key=NonePartitionKeyValue),
        lambda: container.create_item({"id": "utf8-item"}),
    ):
        if scenario == "customer-key":
            yield operation, nullcontext()
        else:
            error = CosmosHttpResponseError if scenario == "no-definition" else ValueError
            yield operation, pytest.raises(error, match="does not support partitionless containers")


async def _run_async(scenario, endpoint, settings):
    from azure.cosmos.aio import CosmosClient
    from azure.cosmos.exceptions import CosmosHttpResponseError

    async with CosmosClient(endpoint, "ZmFrZQ==", **settings) as client:
        container = client.get_database_client("db").get_container_client("coll")
        if scenario in ("partitionless", "no-definition", "customer-key"):
            for operation, expectation in _missing_key_operations(container, scenario):
                with expectation:
                    await operation()
        elif scenario == "default":
            await container.create_item({"id": "utf8-item", "pk": PK, "content": CREATE})
        elif scenario == "throttle":
            with pytest.raises(CosmosHttpResponseError) as error:
                await container.create_item({"id": "utf8-item", "pk": PK})
            assert error.value.status_code == 429
        elif scenario == "error":
            for write in _failing_writes(container):
                with pytest.raises(CosmosHttpResponseError) as error:
                    await write()
                assert error.value.status_code == 502
        else:
            for pending in _compact_writes(container):
                await pending


def _run_sync(scenario, endpoint, settings):
    from azure.cosmos import CosmosClient
    from azure.cosmos.exceptions import CosmosHttpResponseError

    with CosmosClient(endpoint, "ZmFrZQ==", **settings) as client:
        container = client.get_database_client("db").get_container_client("coll")
        if scenario in ("partitionless", "no-definition", "customer-key"):
            for operation, expectation in _missing_key_operations(container, scenario):
                with expectation:
                    operation()
        elif scenario == "default":
            container.create_item({"id": "utf8-item", "pk": PK, "content": CREATE})
        elif scenario == "throttle":
            with pytest.raises(CosmosHttpResponseError) as error:
                container.create_item({"id": "utf8-item", "pk": PK})
            assert error.value.status_code == 429
        elif scenario == "error":
            for write in _failing_writes(container):
                with pytest.raises(CosmosHttpResponseError) as error:
                    write()
                assert error.value.status_code == 502
        else:
            for _ in _compact_writes(container):
                pass


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("surface", ["sync", "async"])
@pytest.mark.parametrize("timeout", [1, 10])
def test_first_increment_with_write_region_excluded(item_server, surface, timeout):
    endpoint, state = item_server
    with state["serve_west"]() as west:
        state["west"] = west
        _run_client("excluded-writer", surface, endpoint, {"timeout": timeout})
    assert state["read_endpoint"] == west
    (method, _, body, _), = state["writes"]
    assert method == "PUT"
    stored = json.loads(body)
    assert stored["count"] == 2 and stored["_azsdkPatchTracking"]


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("surface", ["sync", "async"])
@pytest.mark.parametrize("strategy", ["Auto", "ClientSide", "ServerSide"])
def test_patch_binding_deadline(item_server, surface, strategy):
    _check_patch_deadline(item_server, surface, strategy, supplied=True)


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("surface", ["sync", "async"])
@pytest.mark.skip(reason="driver-gap: the driver does not expose its generated ID before the binding deadline")
def test_patch_binding_deadline_generated_id(item_server, surface):
    _check_patch_deadline(item_server, surface, "Auto", supplied=False)


def _check_patch_deadline(item_server, surface, strategy, supplied):
    endpoint, state = item_server
    state["hold_reply"] = Event()
    _run_client("patch-deadline", surface, endpoint, {"strategy": strategy, "supplied": supplied})
    assert len(state["writes"]) == 1
    if strategy == "ServerSide":
        assert state["writes"][0][0] == "PATCH"
    else:
        assert state["stored"]["count"] == 2
        assert state["stored"]["_azsdkPatchTracking"]
        assert len(state["reads"]) >= 2


async def _patch_deadline(container, surface, strategy, supplied):
    from azure.cosmos.exceptions import CosmosClientTimeoutError

    async def increment(tracking_id, timeout):
        result = container.patch_item(
            "utf8-item", PK, [{"op": "incr", "path": "/count", "value": 1}],
            patch_strategy=strategy, patch_tracking_id=tracking_id, timeout=timeout,
        )
        return await result if surface == "async" else result

    original = uuid4() if supplied else None
    with pytest.raises(CosmosClientTimeoutError) as lost:
        await increment(original, 1)
    cause = lost.value.__cause__
    assert "deadline expired before the driver returned diagnostics" in str(cause), repr(cause)
    effective = lost.value.patch_tracking_id
    if strategy == "ServerSide":
        assert effective is None
        return
    assert effective and (not supplied or effective == str(original))
    replay = await increment(effective, 10)
    assert replay.patch_tracking_id == effective


async def _excluded_writer(container, surface, timeout):
    from azure.core.exceptions import ServiceResponseError

    async def increment(**kwargs):
        result = container.patch_item(
            "utf8-item", PK, [{"op": "incr", "path": "/count", "value": 1}],
            excluded_locations=["East US"], timeout=timeout, **kwargs,
        )
        return await result if surface == "async" else result

    # West US cannot disprove an earlier commit for an ID supplied by the app.
    supplied = uuid4()
    with pytest.raises(ServiceResponseError) as refused:
        await increment(patch_tracking_id=supplied)
    assert refused.value.patch_tracking_id == str(supplied)
    result = await increment()
    assert result.patch_tracking_id and result.patch_tracking_id != str(supplied)


async def _run_scenario(surface, endpoint, scenario, **options):
    from contextlib import AsyncExitStack
    from azure.cosmos import CosmosClient
    from azure.cosmos.aio import CosmosClient as AsyncClient

    settings = {"timeout": 10, "enable_compact_utf8_item_writes": options.pop("compact", False)}
    async with AsyncExitStack() as stack:
        if surface == "async":
            client = await stack.enter_async_context(AsyncClient(endpoint, "ZmFrZQ==", **settings))
        else:
            client = stack.enter_context(CosmosClient(endpoint, "ZmFrZQ==", **settings))
        container = client.get_database_client("db").get_container_client("coll")
        if scenario == "excluded-writer":
            return await _excluded_writer(container, surface, **options)
        if scenario == "patch-deadline":
            return await _patch_deadline(container, surface, **options)
        operation = options["operation"]
        if scenario == "content-type":
            item = {"id": "utf8-item", "pk": PK}
            args = {"replace_item": ("utf8-item", item),
                    "patch_item": ("utf8-item", PK, [{"op": "set", "path": "/content", "value": PATCH}])}
            result = getattr(container, operation)(*args.get(operation, (item,)), content_type=options["content_type"])
            return await result if surface == "async" else result
        recreate = options["recreate"]
        old_field = options.get("old_field", "old")
        first = container.create_item({"id": "1", old_field: "warmup"})
        if surface == "async":
            await first
        item = {"id": "2", old_field: options.get("old_value", []), "new": options.get("new_value", "A")}
        args = ("2", item) if operation == "replace_item" else (item,)
        with nullcontext() if recreate else pytest.raises(ValueError, match=r"unsupported partition key value: \[\]"):
            result = getattr(container, operation)(*args)
            if surface == "async":
                await result


def _main(scenario, surface, endpoint, extra):
    if scenario in ("invalid-key", "patch-deadline", "excluded-writer", "content-type"):
        return asyncio.run(_run_scenario(surface, endpoint, scenario, **json.loads(extra)))
    settings = {"timeout": 10, "enable_compact_utf8_item_writes": scenario == "compact", **json.loads(extra)}
    if surface == "async":
        asyncio.run(_run_async(scenario, endpoint, settings))
    else:
        _run_sync(scenario, endpoint, settings)
