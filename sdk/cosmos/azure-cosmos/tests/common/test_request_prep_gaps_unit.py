# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Unit tests for two request settings (no network).

* **Client-level ``no_response_on_write``.** A client created with
  ``no_response_on_write=True`` must ask the service not to return the item after a
  write, even when the call itself does not pass ``no_response``. A value passed on
  the call always wins over the client setting.

* **Per-request consistency level.** A ``consistencyLevel`` passed in
  ``request_options`` must be sent as the ``x-ms-consistency-level`` header, not as
  a header named ``consistencyLevel``.
"""
from __future__ import annotations
import pytest

from common.typed_requests import wire_headers, settings_options, settings_from_options

from azure.cosmos.http_constants import HttpHeaders
from azure.cosmos._helpers._request_settings import apply_no_response_on_write_default
from common.typed_requests import flatten_options_to_headers
from common.request_preparation import (
    prepare_create_item_request,
    prepare_patch_item_request,
    prepare_replace_item_request,
    prepare_upsert_item_request,
)

# The option key that asks the service not to return the item after a write.
_NO_RESPONSE_KEY = "responsePayloadOnWriteDisabled"


# ---------------------------------------------------------------------------
# consistencyLevel -> x-ms-consistency-level
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("level", ["Eventual", "ConsistentPrefix", "Session", "BoundedStaleness", "Strong"])
def test_consistency_level_becomes_wire_header_rust(level):
    """A ``consistencyLevel`` option is sent as the ``x-ms-consistency-level`` header,
    and no header named ``consistencyLevel`` is sent.
    """
    headers = flatten_options_to_headers({"consistencyLevel": level})
    assert headers[HttpHeaders.ConsistencyLevel] == level
    assert "consistencyLevel" not in headers


def test_consistency_level_falsy_emits_no_header_rust():
    """An empty or None consistency level sends no header."""
    assert HttpHeaders.ConsistencyLevel not in flatten_options_to_headers({"consistencyLevel": ""})
    assert HttpHeaders.ConsistencyLevel not in flatten_options_to_headers({"consistencyLevel": None})


@pytest.mark.parametrize("level", ["Eventual", "ConsistentPrefix", "Session", "BoundedStaleness", "Strong"])
def test_consistency_level_reaches_wire_through_request_options_on_create_rust(level):
    """A consistency level passed in ``request_options`` on an item create is sent as
    the ``x-ms-consistency-level`` header.
    """
    prepared = prepare_create_item_request(
        container_link="dbs/d/colls/orders",
        body={"id": "order-1", "pk": "a"},
        partition_key_value="a",
        container_rid="RID==",
        kwargs={"request_options": {"consistencyLevel": level}},
    )
    _ = prepared.item_id
    assert wire_headers(prepared)[HttpHeaders.ConsistencyLevel] == level
    assert "consistencyLevel" not in wire_headers(prepared)


# ---------------------------------------------------------------------------
# Internal option keys must never become headers
# ---------------------------------------------------------------------------


def test_internal_option_keys_are_not_emitted_as_headers_rust():
    """Option keys that the SDK uses internally are not sent as headers, while the
    customer's real options are.

    The internal keys are ``operationStartTime``, ``timeoutScope``, ``timeout``, and
    ``retry_write``. For example, ``retry_write`` is a retry setting that the SDK
    reads itself; it is not meant to be sent to the service.

    ``enableCrossPartitionQuery`` is a real option, not an internal key, so it is
    still sent as ``x-ms-documentdb-query-enablecrosspartition``. The session token,
    priority level, and consistency level are also still sent.
    """
    options = {
        "operationStartTime": 1784323061.0,
        "timeoutScope": "operation",
        "timeout": 5,
        "retry_write": 3,
        # Real customer options that must still reach the wire.
        "enableCrossPartitionQuery": True,
        "sessionToken": "0:-1#5",
        "priorityLevel": "High",
        "consistencyLevel": "Session",
    }
    headers = flatten_options_to_headers(options)
    for internal_key in (
        "operationStartTime",
        "timeoutScope",
        "timeout",
        "retry_write",
    ):
        assert internal_key not in headers
    assert headers["x-ms-documentdb-query-enablecrosspartition"] == "True"
    assert headers["x-ms-session-token"] == "0:-1#5"
    assert headers["x-ms-cosmos-priority-level"] == "High"
    assert headers[HttpHeaders.ConsistencyLevel] == "Session"


def test_container_rid_is_truthy_gated_rust():
    """An empty or None container id sends no header.

    The ``x-ms-cosmos-intended-collection-rid`` header names the container a request
    is meant for. A request with no container, such as a database read, must not
    send the header with an empty value, because an empty value is not the same as
    no value.
    """
    assert "containerRID" not in flatten_options_to_headers({"containerRID": ""})
    assert "containerRID" not in flatten_options_to_headers({"containerRID": None})
    assert flatten_options_to_headers({"containerRID": "rid1"})["x-ms-cosmos-intended-collection-rid"] == "rid1"


# ---------------------------------------------------------------------------
# apply_no_response_on_write_default helper
# ---------------------------------------------------------------------------


def test_default_fallback_sets_option_when_absent_rust():
    """When the call passes no value, a True client setting asks the service not to
    return the item.
    """
    options = {}
    apply_no_response_on_write_default(options, True)
    assert options[_NO_RESPONSE_KEY] is True


def test_default_false_leaves_options_untouched_rust():
    """A False client setting (the usual case) adds nothing to the options."""
    options = {}
    apply_no_response_on_write_default(options, False)
    assert _NO_RESPONSE_KEY not in options


def test_percall_value_wins_over_default_rust():
    """A value passed on the call is never replaced by the client setting, including an
    explicit False that asks for the item to be returned.
    """
    options_false = {_NO_RESPONSE_KEY: False}
    apply_no_response_on_write_default(options_false, True)
    assert options_false[_NO_RESPONSE_KEY] is False

    options_true = {_NO_RESPONSE_KEY: True}
    apply_no_response_on_write_default(options_true, False)
    assert options_true[_NO_RESPONSE_KEY] is True


# ---------------------------------------------------------------------------
# The client setting is used by every write request builder
# ---------------------------------------------------------------------------


def _create_options(*, default, kwargs):
    """Return the prepared settings for an item create request."""
    prepared = prepare_create_item_request(
        container_link="dbs/d/colls/orders",
        body={"id": "o", "pk": "a"},
        partition_key_value="a",
        container_rid="RID==",
        no_response_on_write_default=default,
        kwargs=kwargs,
    )
    _ = prepared.item_id
    return settings_options(prepared)


def _upsert_options(*, default, kwargs):
    """Return the prepared settings for an item upsert request."""
    return settings_options(prepare_upsert_item_request(
        container_link="dbs/d/colls/orders",
        body={"id": "o", "pk": "a"},
        partition_key_value="a",
        container_rid="RID==",
        no_response_on_write_default=default,
        kwargs=kwargs,
    ))


def _replace_options(*, default, kwargs):
    """Return the prepared settings for an item replace request."""
    return settings_options(prepare_replace_item_request(
        container_link="dbs/d/colls/orders",
        body={"id": "o", "pk": "a"},
        item_id="o",
        partition_key_value="a",
        container_rid="RID==",
        no_response_on_write_default=default,
        kwargs=kwargs,
    ))


def _patch_options(*, default, kwargs):
    """Return the prepared settings for an item patch request."""
    return settings_options(prepare_patch_item_request(
        container_link="dbs/d/colls/orders",
        item_id="o",
        patch_operations=[{"op": "set", "path": "/total", "value": 1}],
        partition_key_value="a",
        container_rid="RID==",
        no_response_on_write_default=default,
        kwargs=kwargs,
    ))


_BUILDERS = (_create_options, _upsert_options, _replace_options, _patch_options)


def test_client_default_suppresses_response_on_every_write_builder_rust():
    """Create, upsert, replace, and patch all use a True client setting when the call
    passes no ``no_response``.
    """
    for make_options in _BUILDERS:
        options = make_options(default=True, kwargs={})
        assert options.get(_NO_RESPONSE_KEY) is True, make_options.__name__


def test_no_default_leaves_option_unset_on_every_write_builder_rust():
    """When the client setting is off and the call passes no value, create, upsert,
    replace, and patch leave the option unset.

    Only the prepared settings are checked; no request is sent.
    """
    for make_options in _BUILDERS:
        options = make_options(default=False, kwargs={})
        assert _NO_RESPONSE_KEY not in options, make_options.__name__


def test_percall_no_response_false_beats_client_default_on_every_write_builder_rust():
    """A call that passes ``no_response=False`` keeps the option False, even when the
    client setting is True.

    Only the prepared settings are checked; no request is sent.
    """
    for make_options in _BUILDERS:
        options = make_options(default=True, kwargs={"no_response": False})
        assert options.get(_NO_RESPONSE_KEY) is False, make_options.__name__
