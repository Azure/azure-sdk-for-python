# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Check shared database/container read behavior and database replacement routing.

Supported reads go through the Rust driver; unsupported read inputs raise an
error before anything is sent. The tests also protect response hooks,
typed missing-offer errors, database-specific headers, and the current sync and
async option behavior. Customers need reliable throughput values and errors
they can handle by type.
"""
from __future__ import annotations

import asyncio
from copy import deepcopy
import dataclasses
import json
from types import SimpleNamespace
from typing import Any, Dict, List

import pytest

from azure.core.utils import CaseInsensitiveDict
from azure.cosmos._cosmos_responses import CosmosDict, CosmosList
from azure.cosmos._helpers._client_context import ClientOperationDefaults, CosmosClientContext
from azure.cosmos import ThroughputProperties, exceptions
from azure.cosmos._constants import _Constants as Constants
from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._backend.cosmos_adapter import CosmosAdapter
from azure.cosmos.aio._backend.cosmos_adapter import AsyncCosmosAdapter
from azure.cosmos.aio._database import DatabaseProxy as AsyncDatabaseProxy
from azure.cosmos.database import DatabaseProxy as SyncDatabaseProxy
from azure.cosmos.container import ContainerProxy as SyncContainerProxy
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy

_AVAILABILITY_ERROR = r"^availability_strategy is supported only on read_item, read_items, and query_items\.$"


class _ReadBackend(CosmosAdapter):
    name = "rust"

    def __init__(self) -> None:
        self.requests = []
        self.offers = [_offer(4000)]
        self.status = 200

    def execute(self, prepared, *, deadline=None):
        self.requests.append(prepared)
        body = (
            prepared.body_bytes if prepared.op == "replace_throughput"
            else json.dumps({"Offers": self.offers}).encode()
        )
        return BackendResponse(
            status_code=self.status,
            headers={"x-ms-request-charge": "2.5", "etag": "offer-etag"},
            body=body,
        )


class _AsyncReadBackend(AsyncCosmosAdapter):
    name = "rust"

    def __init__(self, recording) -> None:
        self.recording = recording

    async def execute(self, prepared, *, deadline=None):
        return self.recording.execute(prepared, deadline=deadline)


@pytest.fixture(params=["sync", "async", "container-sync", "container-async"])
def database_read(request):
    recording = _ReadBackend()
    metadata = []
    is_container = request.param.startswith("container-")
    properties = (
        {"_self": "dbs/db/colls/coll/", "_rid": "collRid"}
        if is_container else {"_self": "dbs/db/", "_rid": "dbRid"}
    )
    if request.param in ("async", "container-async"):
        database = _async_database(_AsyncReadBackend(recording))

        async def get_properties(*, deadline=None):
            metadata.append(True)
            return properties

        def invoke(**kwargs):
            return asyncio.run(database.get_throughput(**kwargs))
    else:
        database = _sync_database(recording)

        def get_properties(*, deadline=None):
            metadata.append(True)
            return properties

        def invoke(**kwargs):
            return database.get_throughput(**kwargs)

    if is_container:
        proxy = AsyncContainerProxy if request.param == "container-async" else SyncContainerProxy
        container = proxy.__new__(proxy)
        container._client_context = database._client_context
        container._response_state = database._response_state
        container.container_link = "dbs/db/colls/coll"
        container.read = get_properties
        database = container
    database._get_properties = get_properties
    return invoke, database, recording, metadata


def test_database_read_retains_its_own_headers_rust(database_read):
    invoke, database, recording, _ = database_read
    result = invoke()
    headers = result.get_response_headers()
    assert headers["etag"] == "offer-etag"
    assert float(headers["x-ms-request-charge"]) == 2.5
    headers.clear()
    database._client_context.response_state.last_response_headers = {"etag": "another-operation"}
    assert result.get_response_headers()["etag"] == "offer-etag"
    assert result.offer_throughput == 4000
    assert len(recording.requests) == 1


def test_database_read_hook_cannot_change_result_rust(database_read):
    invoke, database, _, _ = database_read
    calls = []

    def hook(headers, offers):
        calls.append(offers[0]["content"]["offerThroughput"])
        headers.clear()
        offers[0]["content"]["offerThroughput"] = 999
        offers.clear()
        database._client_context.response_state.last_response_headers = {"etag": "another-operation"}

    result = invoke(response_hook=hook)
    assert calls == [4000]
    assert result.offer_throughput == 4000
    assert result.properties["content"]["offerThroughput"] == 4000
    assert result.get_response_headers()["etag"] == "offer-etag"


@pytest.mark.parametrize("hook", [False, 0, "", "not-callable", {}])
def test_database_read_rejects_invalid_hook_before_requests_rust(database_read, hook):
    invoke, _, recording, metadata = database_read
    with pytest.raises(TypeError, match="response_hook must be callable or None"):
        invoke(response_hook=hook)
    assert not metadata
    assert not recording.requests


def test_database_read_invokes_false_valued_callable_rust(database_read):
    invoke, _, _, _ = database_read

    class Hook:
        calls = 0

        def __bool__(self):
            return False

        def __call__(self, headers, offers):
            self.calls += 1

    hook = Hook()
    invoke(response_hook=hook)
    assert hook.calls == 1


def test_database_read_does_not_replay_hook_failure_rust(database_read):
    invoke, _, recording, _ = database_read
    error = RuntimeError("callback failed")

    def hook(headers, offers):
        raise error

    with pytest.raises(RuntimeError) as caught:
        invoke(response_hook=hook)
    assert caught.value is error
    assert len(recording.requests) == 1


@pytest.mark.parametrize("alias", ["request_options", "feed_options"])
def test_database_read_preserves_customer_options_rust(database_read, alias):
    invoke, _, recording, _ = database_read
    options = {"initialHeaders": {"x-customer": "kept"}}
    initial_headers = {"x-customer": "override"}
    original = deepcopy((options, initial_headers))
    invoke(**{alias: options}, initial_headers=initial_headers)
    assert (options, initial_headers) == original
    assert recording.requests[0].headers["x-customer"] == "override"


@pytest.mark.parametrize("alias", ["request_options", "feed_options"])
@pytest.mark.parametrize("value", [None, [], False, "options"])
def test_database_read_rejects_invalid_options_before_requests_rust(database_read, alias, value):
    invoke, _, recording, metadata = database_read
    with pytest.raises(TypeError, match=f"{alias} must be a mapping"):
        invoke(**{alias: value})
    assert not metadata
    assert not recording.requests


def test_database_read_missing_offer_does_not_call_hook_rust(database_read):
    invoke, _, recording, _ = database_read
    recording.offers = []
    calls = []
    with pytest.raises(exceptions.CosmosResourceNotFoundError):
        invoke(response_hook=lambda *_: calls.append(True))
    assert not calls
    assert len(recording.requests) == 1


def test_database_read_service_failure_keeps_headers_and_skips_hook_rust(database_read):
    invoke, _, recording, _ = database_read
    recording.status = 403
    calls = []
    options = {"initialHeaders": {"x-customer": "kept"}}
    original = deepcopy(options)
    with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
        invoke(request_options=options, response_hook=lambda *_: calls.append(True))
    assert caught.value.status_code == 403
    assert caught.value.headers["etag"] == "offer-etag"
    assert not calls
    assert len(recording.requests) == 1
    assert options == original


@pytest.mark.parametrize("kwargs", [
    {"connection_timeout": 2},
    {"availability_strategy": {"type": "hedging"}},
    {"unknown_option": True},
    {"timeout": 0.5},
])
def test_database_read_rejects_unsupported_inputs_before_sending_rust(database_read, kwargs):
    invoke, _, recording, metadata = database_read
    original = deepcopy(kwargs)
    hooks = []
    error, message = (
        (ValueError, "timeout must be") if "timeout" in kwargs
        else (TypeError, _AVAILABILITY_ERROR) if "availability_strategy" in kwargs
        else (TypeError, "throughput read does not support")
    )
    with pytest.raises(error, match=message):
        invoke(response_hook=lambda *_: hooks.append(True), **kwargs)
    assert kwargs == original
    assert not hooks
    assert not metadata
    assert not recording.requests


@pytest.mark.parametrize("header", ["Accept", "Cache-Control", "User-Agent", "x-ms-version"])
@pytest.mark.parametrize("operation", ["read", "replace"])
def test_standard_initial_headers_are_passed_on_rust(database_read, operation, header):
    """Standard headers such as ``User-Agent`` or ``x-ms-version`` in
    ``initial_headers`` are passed on with the throughput requests instead of
    being rejected.
    """
    invoke, proxy, recording, _ = database_read
    if operation == "read":
        invoke(request_options={"initialHeaders": {header: "custom"}})
        expected_ops = 1
    else:
        result = proxy.replace_throughput(500, initial_headers={header: "custom"})
        if isinstance(proxy, (AsyncDatabaseProxy, AsyncContainerProxy)):
            asyncio.run(result)
        expected_ops = 2
    assert len(recording.requests) == expected_ops
    assert all(request.headers[header.lower()] == "custom" for request in recording.requests)


@pytest.mark.parametrize("database_read", ["container-sync", "container-async"], indirect=True)
def test_container_read_rejects_async_hook_before_requests_rust(database_read):
    invoke, _, recording, metadata = database_read

    async def hook(headers, offers):
        pytest.fail("An async hook must not be invoked")

    with pytest.raises(TypeError, match="response_hook must be synchronous"):
        invoke(response_hook=hook)
    assert not metadata
    assert not recording.requests


def test_database_read_rejects_unknown_nested_option_before_requests_rust(database_read):
    invoke, _, recording, metadata = database_read
    with pytest.raises((TypeError, ValueError)):
        invoke(request_options={"unknown_option": True})
    assert not metadata
    assert not recording.requests


def test_database_read_preserves_autoscale_fields_rust(database_read):
    invoke, _, recording, _ = database_read
    recording.offers[0]["content"] = {
        "offerAutopilotSettings": {
            "maxThroughput": 10000,
            "autoUpgradePolicy": {"throughputPolicy": {"incrementPercent": 10}},
        }
    }
    def hook(headers, offers):
        offers[0]["content"]["offerAutopilotSettings"]["maxThroughput"] = 999

    result = invoke(response_hook=hook)
    assert result.offer_throughput is None
    assert result.auto_scale_max_throughput == 10000
    assert result.auto_scale_increment_percent == 10
    assert result.get_response_headers()["etag"] == "offer-etag"


@pytest.fixture
def throughput_replace(database_read):
    _, proxy, recording, metadata = database_read

    def invoke(throughput=500, **kwargs):
        result = proxy.replace_throughput(throughput, **kwargs)
        if isinstance(proxy, (AsyncDatabaseProxy, AsyncContainerProxy)):
            return asyncio.run(result)
        return result

    return invoke, proxy, recording, metadata


@pytest.mark.parametrize("kwargs", [
    {"unsupported_keyword": True},
    {"availability_strategy": object()},
    {"timeout": -1},
    {"timeout": 0},
    {"timeout": 0.5},
])
def test_replacement_rejects_unsupported_inputs_before_metadata_rust(throughput_replace, kwargs):

    invoke, _, recording, metadata = throughput_replace
    error, message = (
        (ValueError, "timeout must be") if "timeout" in kwargs
        else (TypeError, _AVAILABILITY_ERROR) if "availability_strategy" in kwargs
        else (TypeError, "throughput replacement does not support")
    )
    with pytest.raises(error, match=message):
        invoke(**kwargs)
    assert not metadata
    assert not recording.requests


@pytest.mark.parametrize("kwargs", [
    {"raw_request_hook": None},
    {"raw_response_hook": None},
    {"transport": object()},
])
def test_replacement_rejects_removed_options_before_requests_rust(throughput_replace, kwargs):
    invoke, _, recording, metadata = throughput_replace
    with pytest.raises(TypeError):
        invoke(**kwargs)
    assert not metadata
    assert not recording.requests


def test_replacement_rejects_async_hook_before_requests_rust(throughput_replace):
    invoke, _, recording, metadata = throughput_replace

    async def hook(headers, offer):
        pytest.fail("An async hook must not be invoked")

    with pytest.raises(TypeError, match="response_hook must be synchronous"):
        invoke(response_hook=hook)
    assert not metadata
    assert not recording.requests


@pytest.mark.parametrize("hook", [False, 0, "", {}, "not-callable"])
def test_replacement_rejects_invalid_hook_before_metadata_rust(throughput_replace, hook):
    invoke, _, recording, metadata = throughput_replace
    with pytest.raises(TypeError, match="response_hook must be callable or None"):
        invoke(response_hook=hook)
    assert not metadata
    assert not recording.requests


@pytest.mark.parametrize("autoscale", [
    {"auto_scale_max_throughput": 10000},
    {"auto_scale_increment_percent": 0},
    {"auto_scale_max_throughput": 10000, "auto_scale_increment_percent": 10},
])
def test_replacement_rejects_mixed_settings_before_metadata_rust(throughput_replace, autoscale):
    from azure.cosmos import ThroughputProperties

    invoke, _, recording, metadata = throughput_replace
    with pytest.raises(ValueError, match="Manual and autoscale"):
        invoke(ThroughputProperties(offer_throughput=500, **autoscale))
    assert not metadata
    assert not recording.requests


@pytest.mark.parametrize("autoscale", [True, False])
@pytest.mark.parametrize("requested, message", [
    (ThroughputProperties(auto_scale_increment_percent=25), "needs auto_scale_max_throughput"),
    (ThroughputProperties(auto_scale_increment_percent=0), "needs auto_scale_max_throughput"),
    (ThroughputProperties(), "must set offer_throughput or auto_scale_max_throughput"),
])
def test_replacement_that_would_change_nothing_is_rejected_before_metadata_rust(
    throughput_replace, autoscale, requested, message
):
    """A replacement must set a manual value or a maximum autoscale throughput.

    An increment percent on its own, or no setting at all, would write the current
    offer back unchanged and report success. Both are rejected before the offer is
    read, whatever mode the resource uses.
    """
    invoke, _, recording, metadata = throughput_replace
    if autoscale:
        recording.offers[0]["content"]["offerAutopilotSettings"] = {
            "maxThroughput": 4000, "autoUpgradePolicy": {"throughputPolicy": {"incrementPercent": 10}},
        }
    with pytest.raises(ValueError, match=message):
        invoke(requested)
    assert not metadata
    assert not recording.requests


@pytest.mark.parametrize("value", [None, "500", {}, 500.5, True, False])
def test_replacement_rejects_invalid_type_before_metadata_rust(throughput_replace, value):
    invoke, _, recording, metadata = throughput_replace
    with pytest.raises(TypeError, match="offer_throughput must be"):
        invoke(value)
    assert not metadata
    assert not recording.requests


@pytest.mark.parametrize("autoscale,requested,expected", [
    (True, 500, "uses autoscale throughput"),
    (True, ThroughputProperties(offer_throughput=500), "uses autoscale throughput"),
    (False, ThroughputProperties(auto_scale_max_throughput=5000), "uses manual throughput"),
])
def test_replacement_mode_mismatch_does_not_write_or_call_hook_rust(throughput_replace, autoscale, requested, expected):
    invoke, _, recording, _ = throughput_replace
    if autoscale:
        recording.offers[0]["content"]["offerAutopilotSettings"] = {"maxThroughput": 4000}
    with pytest.raises(ValueError, match=expected):
        invoke(requested, response_hook=lambda *_: pytest.fail("No write occurred"))
    assert [request.op for request in recording.requests] == ["get_throughput"]


@pytest.mark.parametrize("kwargs, name", [
    ({"priority": "Low"}, "priority"),
    ({"priority": None}, "priority"),
    ({"throughput_bucket": 1}, "throughput_bucket"),
    ({"throughput_bucket": None}, "throughput_bucket"),
    ({"request_options": {"priorityLevel": "Low"}}, "priority"),
    ({"request_options": {"priority": "High"}}, "priority"),
    ({"feed_options": {"throughputBucket": 2}}, "throughput_bucket"),
])
def test_replacement_rejects_priority_and_throughput_bucket_before_metadata_rust(throughput_replace, kwargs, name):
    """Priority and throughput bucket are rejected on a throughput change.

    These settings do not apply to a throughput change, so they raise TypeError
    before anything is read or sent. This keeps the customer app from believing
    the change used them, and matches get_throughput.
    """
    invoke, _, recording, metadata = throughput_replace
    with pytest.raises(TypeError, match=rf"^replace_throughput\(\) does not support the '{name}' option\.$"):
        invoke(**kwargs)
    assert not metadata
    assert not recording.requests


def test_replacement_ignores_client_priority_and_throughput_bucket_defaults_rust(throughput_replace):
    """A client created with priority and a throughput bucket can still change throughput."""
    invoke, proxy, recording, _ = throughput_replace
    proxy._client_context = dataclasses.replace(
        proxy._client_context, defaults=ClientOperationDefaults(priority="Low", throughput_bucket=3)
    )
    assert invoke(500).offer_throughput == 500
    assert [request.op for request in recording.requests] == ["get_throughput", "replace_throughput"]


def test_replacement_missing_offer_does_not_write_or_call_hook_rust(throughput_replace):
    invoke, proxy, recording, _ = throughput_replace
    recording.offers = []
    hooks = []
    with pytest.raises(exceptions.CosmosResourceNotFoundError) as caught:
        invoke(response_hook=lambda *_: hooks.append(True))
    assert caught.value.status_code == 404
    if isinstance(proxy, (SyncContainerProxy, AsyncContainerProxy)):
        assert caught.value.sub_status == 10004
    assert [request.op for request in recording.requests] == ["get_throughput"]
    assert not hooks


@pytest.mark.parametrize("alias", ["request_options", "feed_options"])
def test_replacement_owns_payload_options_and_response_rust(throughput_replace, alias):
    invoke, proxy, recording, _ = throughput_replace
    options = {"initialHeaders": {"x-customer": "kept"}}
    original = deepcopy((recording.offers, options))

    class Hook:
        calls = 0

        def __bool__(self):
            return False

        def __call__(self, headers, offer):
            self.calls += 1
            assert offer["content"]["offerThroughput"] == 500
            offer["content"]["offerThroughput"] = 999
            headers.clear()
            proxy._client_context.response_state.last_response_headers = {"etag": "another-request"}

    hook = Hook()
    result = invoke(response_hook=hook, **{alias: options})
    assert hook.calls == 1
    assert result.offer_throughput == 500
    assert result.properties["content"]["offerThroughput"] == 500
    assert result.get_response_headers()["etag"] == "offer-etag"
    assert (recording.offers, options) == original
    assert [request.op for request in recording.requests] == ["get_throughput", "replace_throughput"]
    assert all(request.headers["x-customer"] == "kept" for request in recording.requests)
    assert json.loads(recording.requests[-1].body_bytes)["content"]["offerThroughput"] == 500


@pytest.mark.parametrize("increment", [0, 10])
def test_replacement_preserves_autoscale_result_and_zero_increment_rust(throughput_replace, increment):
    from azure.cosmos import ThroughputProperties

    invoke, _, recording, _ = throughput_replace
    recording.offers[0]["content"] = {"offerAutopilotSettings": {"maxThroughput": 5000}}
    original = deepcopy(recording.offers)
    result = invoke(ThroughputProperties(
        auto_scale_max_throughput=10000, auto_scale_increment_percent=increment,
    ))
    assert result.offer_throughput is None
    assert result.auto_scale_max_throughput == 10000
    assert result.auto_scale_increment_percent == increment
    assert recording.offers == original


def test_replacement_does_not_replay_hook_failure_rust(throughput_replace):
    invoke, _, recording, _ = throughput_replace
    error = RuntimeError("callback failed")

    def hook(*_):
        raise error

    with pytest.raises(RuntimeError) as caught:
        invoke(response_hook=hook)
    assert caught.value is error
    assert len(recording.requests) == 2


@pytest.mark.parametrize("failed_leg", ["get_throughput", "replace_throughput"])
def test_replacement_preserves_service_error_without_replay_rust(throughput_replace, failed_leg):
    invoke, _, recording, _ = throughput_replace
    execute = recording.execute
    hooks = []

    def fail(prepared, **kwargs):
        recording.status = 403 if prepared.op == failed_leg else 200
        return execute(prepared, **kwargs)

    recording.execute = fail
    with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
        invoke(response_hook=lambda *_: hooks.append(True))
    assert caught.value.status_code == 403
    assert caught.value.headers["etag"] == "offer-etag"
    assert len(recording.requests) == (1 if failed_leg == "get_throughput" else 2)
    assert not hooks


@pytest.mark.parametrize("proxy", [
    SyncDatabaseProxy, AsyncDatabaseProxy, SyncContainerProxy, AsyncContainerProxy,
])
def test_public_throughput_surface_has_no_offer_aliases_rust(proxy):
    assert callable(proxy.get_throughput)
    assert callable(proxy.replace_throughput)
    instance = proxy.__new__(proxy)
    for name in ("read_offer", "replace_offer"):
        assert not hasattr(proxy, name)
        with pytest.raises(AttributeError):
            getattr(instance, name)


def _offer(throughput: int = 400) -> Dict[str, Any]:
    """Return a minimal canned offer document at the given throughput."""
    return {
        "id": "off-1",
        "_rid": "AAAAAA==",
        "_self": "offers/AAAAAA==/",
        "content": {"offerThroughput": throughput},
    }


class _Backend:
    """Stand-in backend that records which operations ran and returns canned offers."""

    name = "rust"

    def __init__(self, offers: List[Dict[str, Any]] | None = None) -> None:
        """Initialise with an optional list of canned offer documents to return."""
        self.calls: List[str] = []
        self.eligibility: List[bool] = []
        self.offers = [_offer()] if offers is None else offers

    def run_operation(self, *, routing: Any, **_kwargs: Any) -> Any:
        """Validate support and return a canned offer result."""
        self.calls.append(routing.op)
        self.eligibility.append(routing.supported)
        routing.raise_if_unsupported()
        return (CosmosList(self.offers, response_headers=CaseInsensitiveDict()) if routing.op == "get_throughput"
                else CosmosDict(_offer(500), response_headers=CaseInsensitiveDict()))


class _AsyncBackend(_Backend):
    """Async variant of ``_Backend`` for exercising the ``await``-able code paths."""

    async def run_operation(self, *, routing: Any, **_kwargs: Any) -> Any:
        """Validate support and return a canned offer result."""
        self.calls.append(routing.op)
        self.eligibility.append(routing.supported)
        routing.raise_if_unsupported()
        return (CosmosList(self.offers, response_headers=CaseInsensitiveDict()) if routing.op == "get_throughput"
                else CosmosDict(_offer(500), response_headers=CaseInsensitiveDict()))


def _sync_database(backend: Any) -> SyncDatabaseProxy:
    """Build a minimal ``SyncDatabaseProxy`` wired to the given backend stub."""
    database = SyncDatabaseProxy.__new__(SyncDatabaseProxy)
    database.database_link = "dbs/db"
    database._get_properties = lambda: {"_self": "dbs/db/", "_rid": "dbRid"}
    database._response_state = SimpleNamespace(
        _adapter=backend,
        default_headers={},
        last_response_headers={},
    )
    database._client_context = CosmosClientContext(backend)
    return database


def _async_database(backend: Any) -> AsyncDatabaseProxy:
    """Build a minimal ``AsyncDatabaseProxy`` wired to the given backend stub."""
    database = AsyncDatabaseProxy.__new__(AsyncDatabaseProxy)
    database.database_link = "dbs/db"

    async def _properties() -> Dict[str, Any]:
        """Return canned database properties for the stub."""
        return {"_self": "dbs/db/", "_rid": "dbRid"}

    database._get_properties = _properties
    database._response_state = SimpleNamespace(
        _adapter=backend,
        default_headers={},
        last_response_headers={},
    )
    database._client_context = CosmosClientContext(backend)
    return database


# --- the option a database offer must not carry ---------------------------


def test_database_read_sends_no_intended_collection_rid_rust(monkeypatch: pytest.MonkeyPatch) -> None:
    """A database throughput read does not send a container-only header."""
    seen: Dict[str, Any] = {}

    def _gate(*, options: Dict[str, Any], kwargs: Dict[str, Any]) -> bool:
        """Intercept the eligibility check and record the options dict."""
        seen["options"] = dict(options)
        return True

    monkeypatch.setattr(
        "azure.cosmos._helpers._database_throughput.are_throughput_options_supported", _gate
    )
    database = _sync_database(_Backend())

    database.get_throughput()

    assert Constants.ContainerRID not in seen["options"]


def test_container_read_still_sends_the_intended_collection_rid_rust(monkeypatch: pytest.MonkeyPatch) -> None:
    """A container throughput read still sends its required container ID."""
    from azure.cosmos.container import ContainerProxy

    seen: Dict[str, Any] = {}

    def _gate(*, options: Dict[str, Any], kwargs: Dict[str, Any]) -> bool:
        """Intercept the eligibility check and record the options dict."""
        seen["options"] = options
        return True

    monkeypatch.setattr(
        "azure.cosmos._helpers._container_throughput.are_throughput_options_supported", _gate
    )
    container = ContainerProxy.__new__(ContainerProxy)
    container.container_link = "dbs/db/colls/coll"
    container._get_properties = lambda: {"_self": "dbs/db/colls/coll", "_rid": "collRid"}
    container._client_context = CosmosClientContext(_Backend())

    container.get_throughput()

    assert seen["options"][Constants.ContainerRID] == "collRid"


# --- Rust route -----------------------------------------------------------


def test_sync_get_throughput_routes_to_rust(monkeypatch: pytest.MonkeyPatch) -> None:
    """A supported sync read uses Rust and does not call the Python query path."""
    monkeypatch.setattr(
        "azure.cosmos._helpers._database_throughput.are_throughput_options_supported",
        lambda **_kwargs: True,
    )

    backend = _Backend()
    database = _sync_database(backend)
    hooks: List[Any] = []

    result = database.get_throughput(response_hook=lambda headers, body: hooks.append(body))

    assert result.offer_throughput == 400
    assert backend.calls == ["get_throughput"]
    assert len(hooks) == 1


def test_sync_replace_throughput_routes_both_legs_to_rust(monkeypatch: pytest.MonkeyPatch) -> None:
    """A supported sync replacement uses Rust for its read and write."""
    monkeypatch.setattr(
        "azure.cosmos._helpers._database_throughput.are_throughput_options_supported",
        lambda **_kwargs: True,
    )
    backend = _Backend()
    database = _sync_database(backend)

    result = database.replace_throughput(500)

    assert result.offer_throughput == 500
    assert backend.calls == ["get_throughput", "replace_throughput"]
    assert backend.eligibility == [True, True]


def test_async_get_throughput_routes_to_rust(monkeypatch: pytest.MonkeyPatch) -> None:
    """A supported async read uses Rust and does not call the Python query path."""
    monkeypatch.setattr(
        "azure.cosmos._helpers._database_throughput.are_throughput_options_supported",
        lambda **_kwargs: True,
    )
    backend = _AsyncBackend()
    database = _async_database(backend)

    result = asyncio.run(database.get_throughput())

    assert result.offer_throughput == 400
    assert backend.calls == ["get_throughput"]


def test_async_replace_throughput_routes_both_legs_to_rust(monkeypatch: pytest.MonkeyPatch) -> None:
    """A supported async replacement uses Rust for its read and write."""
    monkeypatch.setattr(
        "azure.cosmos._helpers._database_throughput.are_throughput_options_supported",
        lambda **_kwargs: True,
    )
    backend = _AsyncBackend()
    database = _async_database(backend)

    result = asyncio.run(database.replace_throughput(500))

    assert result.offer_throughput == 500
    assert backend.calls == ["get_throughput", "replace_throughput"]


# --- a database with no provisioned throughput ----------------------------


def test_sync_get_throughput_raises_when_no_offer_exists_rust(monkeypatch: pytest.MonkeyPatch) -> None:
    """Missing database throughput raises a typed error instead of ``IndexError``."""
    monkeypatch.setattr(
        "azure.cosmos._helpers._database_throughput.are_throughput_options_supported",
        lambda **_kwargs: True,
    )
    database = _sync_database(_Backend(offers=[]))

    with pytest.raises(exceptions.CosmosResourceNotFoundError) as caught:
        database.get_throughput()

    assert "Could not find ThroughputProperties for database dbs/db" in caught.value.message


def test_sync_replace_throughput_raises_when_no_offer_exists_rust(monkeypatch: pytest.MonkeyPatch) -> None:
    """Missing offer stops the replacement before it attempts a write."""
    monkeypatch.setattr(
        "azure.cosmos._helpers._database_throughput.are_throughput_options_supported",
        lambda **_kwargs: True,
    )
    backend = _Backend(offers=[])
    database = _sync_database(backend)

    with pytest.raises(exceptions.CosmosResourceNotFoundError):
        database.replace_throughput(500)

    # No write occurs when there is no offer to update.
    assert backend.calls == ["get_throughput"]


def test_async_replace_throughput_uses_consistent_not_found_wording_rust(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Both replacement variants name the missing throughput resource."""
    monkeypatch.setattr(
        "azure.cosmos._helpers._database_throughput.are_throughput_options_supported",
        lambda **_kwargs: True,
    )
    database = _async_database(_AsyncBackend(offers=[]))

    with pytest.raises(exceptions.CosmosResourceNotFoundError) as caught:
        asyncio.run(database.replace_throughput(500))

    assert "Could not find ThroughputProperties for database dbs/db" in caught.value.message


# --- async-specific regression cases --------------------------------------


def test_async_get_throughput_raises_when_no_offer_exists_rust(monkeypatch: pytest.MonkeyPatch) -> None:
    """An async read uses the stable typed error and message for no throughput."""
    monkeypatch.setattr(
        "azure.cosmos._helpers._database_throughput.are_throughput_options_supported",
        lambda **_kwargs: True,
    )
    database = _async_database(_AsyncBackend(offers=[]))

    with pytest.raises(exceptions.CosmosResourceNotFoundError) as caught:
        asyncio.run(database.get_throughput())

    assert "Could not find ThroughputProperties for database dbs/db" in caught.value.message


def test_async_replace_throughput_raises_before_writing_an_offer_rust(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An async replacement does not write when no throughput offer exists."""
    monkeypatch.setattr(
        "azure.cosmos._helpers._database_throughput.are_throughput_options_supported",
        lambda **_kwargs: True,
    )
    backend = _AsyncBackend(offers=[])
    database = _async_database(backend)

    with pytest.raises(exceptions.CosmosResourceNotFoundError):
        asyncio.run(database.replace_throughput(500))

    assert backend.calls == ["get_throughput"]
