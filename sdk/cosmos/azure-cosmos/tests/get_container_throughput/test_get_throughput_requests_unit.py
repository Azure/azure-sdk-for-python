# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Offline tests for reading throughput: option checks, the request built and how the response is read."""

from __future__ import annotations
import inspect
from common.typed_requests import partition_key_header_text
from common.typed_requests import wire_headers, settings_options, settings_from_options

from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from azure.cosmos._helpers._client_context import CosmosClientContext
from azure.cosmos._backend.operations import OP_GET_THROUGHPUT, OP_TO_BINDING_FUNCTION_NAME
from azure.cosmos._helpers._request_settings import (
    HEADERS_THE_DRIVER_REGENERATES,
    HEADERS_THE_DRIVER_WOULD_SILENTLY_OVERWRITE,
)
from azure.cosmos._helpers._request_throughput import build_get_throughput_request, build_replace_throughput_request
from azure.cosmos._helpers._throughput_requests import (
    are_throughput_options_supported,
    parse_get_throughput_payload,
    build_get_throughput_from_context,
)

_OFFER_QUERY = {
    "query": "SELECT * FROM root r WHERE r.resource=@link",
    "parameters": [{"name": "@link", "value": "dbs/db/colls/coll/"}],
}


@pytest.mark.parametrize("suffix", ["", "_async"])
@pytest.mark.parametrize("remaining", [None, 0.25, 2])
@pytest.mark.parametrize("include_attempts", [False, True])
def test_get_throughput_rejects_string_handle(suffix, remaining, include_attempts):
    """A string passed in place of a client handle is rejected."""
    from azure.cosmos import _rust

    prepared = build_get_throughput_request(
        resource_link="dbs/db", offer_query=_OFFER_QUERY, request_options={}, default_headers={}
    )
    binding = getattr(_rust, "get_throughput" + suffix)
    assert inspect.signature(binding).parameters["timeout_seconds"].default is None
    assert inspect.signature(binding).parameters["include_attempts"].default is False
    with pytest.raises(TypeError, match="_DriverHandle"):
        binding("unregistered-offer-test", prepared, timeout_seconds=remaining, include_attempts=include_attempts)


@pytest.mark.parametrize("suffix", ["", "_async"])
@pytest.mark.parametrize("remaining", [0, -1, float("inf"), float("nan")])
def test_get_throughput_checks_handle_before_remaining_timeout(suffix, remaining):
    """An invalid client handle is reported before an invalid remaining timeout."""
    from azure.cosmos import _rust

    prepared = build_get_throughput_request(
        resource_link="dbs/db", offer_query=_OFFER_QUERY, request_options={}, default_headers={}
    )
    with pytest.raises(TypeError, match="_DriverHandle"):
        getattr(_rust, "get_throughput" + suffix)("unregistered-offer-test", prepared, timeout_seconds=remaining)


@pytest.mark.parametrize(
    "options,kwargs,expected",
    [
        ({}, {}, True),
        ({}, {"unknown": 1}, False),
        ({"availabilityStrategy": True}, {}, False),
    ],
)
def test_offer_read_gate(options, kwargs, expected):
    """Offer reads reject unknown keywords and unsupported availability strategies."""
    assert are_throughput_options_supported(options=options, kwargs=kwargs) is expected


@pytest.mark.parametrize("header", sorted(HEADERS_THE_DRIVER_WOULD_SILENTLY_OVERWRITE))
def test_offer_read_refuses_customer_overrides(header):
    """Setting a header that the SDK always sets itself makes the throughput read unsupported.

    This way the caller's value is never silently replaced. The header is given in
    upper case to check that header names are compared without regard to case.
    """
    assert not are_throughput_options_supported(
        options={"initialHeaders": {header.upper(): "custom"}},
        kwargs={},
    )


def test_header_policies_remain_distinct():
    """Check which headers are refused, which are replaced, and which are passed through.

    ``accept``, ``cache-control``, ``user-agent`` and ``x-ms-version`` cannot be set
    by the caller; setting one makes the call unsupported.
    ``authorization``, ``content-type`` and ``x-ms-date`` are always regenerated for
    each request. The activity id and session token are in neither list, so the
    caller's values are sent unchanged.
    """
    assert HEADERS_THE_DRIVER_WOULD_SILENTLY_OVERWRITE == {
        "accept",
        "cache-control",
        "user-agent",
        "x-ms-version",
    }
    assert HEADERS_THE_DRIVER_REGENERATES - HEADERS_THE_DRIVER_WOULD_SILENTLY_OVERWRITE == {
        "authorization",
        "content-type",
        "x-ms-date",
    }
    assert not {"x-ms-activity-id", "x-ms-session-token"} & HEADERS_THE_DRIVER_REGENERATES


@pytest.mark.parametrize("resource_link", ["dbs/db", "/dbs/db/colls/coll/"])
def test_offer_read_preparation_resolves_header_conflicts(resource_link):
    """Building a throughput read picks the right value for each header and leaves the inputs unchanged.

    - The throughput bucket is set in the client defaults, the initial headers and
      the options; the value from the options wins.
    - The activity id from the initial headers wins over the client default.
    - Headers that are regenerated for each request are dropped.
    - A custom header such as ``X-Custom`` is kept.
    - A session-token header is kept, but the ``sessionToken`` option is ignored,
      because session tokens do not apply to throughput settings.

    The link is checked with and without leading and trailing slashes. The
    partition key is empty because throughput settings have no partition key.
    """
    defaults = {
        **{name.upper(): "SDK default" for name in HEADERS_THE_DRIVER_REGENERATES},
        "x-app-default": "retained",
        "x-ms-cosmos-throughput-bucket": "1",
        "x-ms-activity-id": "default-activity",
    }
    options = {
        "containerRID": "owner-rid",
        "excludedLocations": ["West US"],
        "timeout": 7,
        "throughputBucket": 3,
        "sessionToken": "master-resources-ignore-this",
        "initialHeaders": {
            "X-MS-ACTIVITY-ID": "caller-activity",
            "X-MS-SESSION-TOKEN": "raw-session",
            "X-Custom": "retained",
            "X-MS-COSMOS-THROUGHPUT-BUCKET": "2",
        },
    }
    original = deepcopy((defaults, options, _OFFER_QUERY))
    connection = SimpleNamespace(default_headers=defaults)
    kwargs = dict(client_context=connection, resource_link=resource_link, offer_query=_OFFER_QUERY, options=options)
    prepared = build_get_throughput_from_context(**kwargs)
    assert (defaults, options, _OFFER_QUERY) == original
    assert prepared.op == OP_GET_THROUGHPUT == OP_TO_BINDING_FUNCTION_NAME[OP_GET_THROUGHPUT]
    assert prepared.container_link == resource_link.strip("/")
    assert partition_key_header_text(prepared) == "[]"
    assert prepared.item_id is None
    assert json.loads(prepared.body_bytes) == _OFFER_QUERY
    assert wire_headers(prepared) == {
        "x-app-default": "retained",
        "x-ms-cosmos-throughput-bucket": "3",
        "x-ms-activity-id": "caller-activity",
        "x-ms-session-token": "raw-session",
        "x-custom": "retained",
        "x-ms-cosmos-intended-collection-rid": "owner-rid",
    }
    assert settings_options(prepared) == {"excludedLocations": ["West US"], "timeout_seconds": 7}


def test_offer_builder_does_not_generate_activity_or_session_headers():
    """With no options or default headers, the built request has no headers.

    In particular, no activity id or session token is added here; those are added
    when the request is sent.
    """
    prepared = build_get_throughput_request(
        resource_link="dbs/db",
        offer_query=_OFFER_QUERY,
        request_options={},
        default_headers={},
    )
    assert wire_headers(prepared) == {}


@pytest.mark.parametrize("initial_headers", [[], False, "header"])
def test_offer_builder_rejects_invalid_initial_headers(initial_headers):
    """Initial headers that are not a mapping raise a TypeError.

    An empty list, ``False`` and a plain string are each rejected. A string must
    not be read one character at a time as if it were a list of headers.
    """
    with pytest.raises(TypeError, match="initial_headers must be a mapping"):
        build_get_throughput_request(
            resource_link="dbs/db", offer_query=_OFFER_QUERY,
            request_options={"initialHeaders": initial_headers}, default_headers={},
        )


@pytest.mark.parametrize(
    "payload, message",
    [
        ({}, "did not contain a valid list of offers"),
        ({"Offers": {}}, "did not contain a valid list of offers"),
        ({"Offers": ["invalid"]}, "invalid offer at index 0"),
    ],
)
def test_offer_parser_rejects_malformed_payload(payload, message):
    """Distinguish a missing or invalid list from an invalid offer in the list."""
    with pytest.raises(ValueError, match=message):
        parse_get_throughput_payload(payload)


@pytest.mark.parametrize("offers", [[], [{"id": "offer", "content": {"offerThroughput": 400}}]])
def test_offer_parser_preserves_records(offers):
    """Valid throughput records are returned unchanged.

    An empty list is a valid answer and is not treated as an error.
    """
    assert parse_get_throughput_payload({"Offers": offers}) == offers


def test_offer_headers_belong_to_response_not_later_client_diagnostics():
    """A throughput result keeps its own headers after the client makes another request,
    and changing the returned copy does not change the result.
    """
    from types import SimpleNamespace
    from azure.cosmos._backend.contracts import BackendResponse
    from azure.cosmos._helpers._throughput_requests import process_get_throughput_response, offer_response_headers

    context = CosmosClientContext(None)
    result = process_get_throughput_response(
        BackendResponse(status_code=200, headers={"etag": "offer-response"}, body=b'{"Offers":[]}'),
        client_context=context,
    )
    context.response_state.last_response_headers = {"etag": "another-operation"}
    headers = offer_response_headers(result)
    assert headers["etag"] == "offer-response"
    headers.clear()
    assert result.get_response_headers()["etag"] == "offer-response"
    assert context.response_state.last_response_headers["etag"] == "another-operation"


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("replace_throughput", [False, True])
def test_throughput_calls_reject_string_handles_after_request_parsing(monkeypatch, is_async, replace_throughput):
    """A throughput read or replace with a string instead of a client handle is rejected.

    The request itself is checked first, so a valid request still reaches the
    handle check. Runs against the compiled extension for both sync and async calls.
    """
    binding = pytest.importorskip("azure.cosmos._rust")
    monkeypatch.setenv("COSMOS_WIRE_STRICT", "1")
    kwargs = {
        "resource_link": "dbs/db",
        "request_options": {
            "initialHeaders": {"x-customer": "value", "x-ms-activity-id": "caller"},
            "timeout": 3,
            "excludedLocations": ["West US"],
        },
        "default_headers": {"User-Agent": "SDK default"},
    }
    if replace_throughput:
        prepared = build_replace_throughput_request(
            offer_body={"_self": "offers/offer-rid/", "content": {"offerThroughput": 500}},
            **kwargs,
        )
    else:
        prepared = build_get_throughput_request(offer_query=_OFFER_QUERY, **kwargs)
    entrypoint = getattr(binding, prepared.op + ("_async" if is_async else ""))
    with pytest.raises(TypeError, match="_DriverHandle"):
        entrypoint("unused-direct-offer-test-handle", prepared)
