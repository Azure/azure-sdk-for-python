# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Helpers that read a prepared request back as flat headers and options.

Many tests check a flat dict of headers and a flat dict of options. A prepared
request keeps most of these values in typed fields instead. These helpers read a
real prepared request and rebuild the flat view, so those tests can keep their
checks. They only read requests; nothing here is passed back into SDK code.
"""
from dataclasses import replace
import json

from azure.cosmos._backend.contracts import PreparedRequest, PreparedPageRequest
from azure.cosmos._backend.request_settings import RequestSettings, HedgingSettings
from azure.cosmos._backend.partition_key_input import BindingPartitionKey, UNDEFINED_PARTITION_KEY
from azure.cosmos._helpers._request_settings import build_request_headers_and_settings, _HEADER_FIELDS


def wire_headers(request):
    """Return every header the request would send, including those held in typed
    fields.

    Values kept in typed fields are added back under their header names. Objects
    that are not prepared requests are returned with their headers unchanged.
    """
    if not isinstance(request, (PreparedRequest, PreparedPageRequest)):
        return request.headers
    result = dict(request.headers)
    settings = request.settings
    for wire, (group, field) in _HEADER_FIELDS.items():
        obj = getattr(settings, group) if group else settings
        value = getattr(obj, field)
        if value is not None:
            result[wire] = ",".join(value) if isinstance(value, tuple) else str(value)
    if settings.query.is_query is not None:
        result["x-ms-documentdb-isquery"] = str(settings.query.is_query).lower()
    return result


def settings_options(request):
    """Return the settings that are not headers, under their option names.

    Only values that were set appear, so a test can tell "not set" apart from a set
    value. Hedging is shown as "disabled" or "enabled:<threshold_ms>".
    """
    if not isinstance(request, (PreparedRequest, PreparedPageRequest)):
        return request.request_options
    settings = request.settings
    result = {}
    for field, key in (
        ("no_response", "responsePayloadOnWriteDisabled"),
        ("excluded_locations", "excludedLocations"),
        ("timeout_seconds", "timeout_seconds"),
    ):
        value = getattr(settings, field)
        if value is not None:
            result[key] = list(value) if isinstance(value, tuple) else value
    if settings.hedging is not None:
        result["availabilityStrategy"] = (
            f"enabled:{settings.hedging.threshold_ms}" if settings.hedging.enabled else "disabled"
        )
    return result


def settings_from_options(options):
    """Build request settings from a flat dict of test options.

    Two test spellings are translated first: timeout_seconds becomes timeout, and
    availabilityStrategy can be "disabled" or "enabled:<threshold_ms>". This is for
    tests only.
    """
    options = dict(options)
    if "timeout_seconds" in options:
        options["timeout"] = options.pop("timeout_seconds")
    hedge = options.pop("availabilityStrategy", None)
    _, settings = build_request_headers_and_settings(options)
    if hedge is not None:
        if hedge == "disabled":
            settings = replace(settings, hedging=HedgingSettings(False))
        elif isinstance(hedge, str) and hedge.startswith("enabled:"):
            settings = replace(settings, hedging=HedgingSettings(True, int(hedge.split(":")[1])))
        else:
            raise ValueError("Invalid availabilityStrategy test value")
    return settings


def split_and_read_back(options):
    """Split options into headers and settings with the SDK code, then flatten them
    again.

    Returns (headers, options). A test that gets back what it put in shows that
    nothing was lost in the split.
    """
    headers, settings = build_request_headers_and_settings(options)
    request = PreparedRequest("test", "", b"", BindingPartitionKey("cross_partition"), headers=headers, settings=settings)
    return wire_headers(request), settings_options(request)


def flatten_options_to_headers(options):
    """Return only the headers from split_and_read_back."""
    return split_and_read_back(options)[0]


def key_from_header_text(header, *, extract=True, feed_range=False):
    """Build a typed partition key from partition key header text, for tests only.

    None means take the key from the item when extract is True, and search every
    partition otherwise. "" means search every partition. "[]" means a container
    with no partition key when feed_range is True, and search every partition
    otherwise. "[[]]" means an empty list, and {} inside the list means a missing
    path.
    """
    if header is None:
        return BindingPartitionKey("extract" if extract else "cross_partition")
    if header == "":
        return BindingPartitionKey("cross_partition")
    values = json.loads(header)
    if not values:
        return BindingPartitionKey("empty_sentinel" if feed_range else "cross_partition")
    if values == [[]]:
        return BindingPartitionKey("empty_sequence")
    return BindingPartitionKey("components", tuple(
        UNDEFINED_PARTITION_KEY if value == {} else value for value in values
    ))


def partition_key_header_text(request):
    """Write a request's partition key as header text, the reverse of
    key_from_header_text.

    Take-from-item gives None. Search-every-partition and no-partition-key both give
    "[]", so this is only safe when the test already knows which one it meant. An
    empty list gives "[[]]". Other keys are written as compact JSON. Objects without
    a typed key return their partition_key_header.
    """
    key = getattr(request, "partition_key", None)
    if not isinstance(key, BindingPartitionKey):
        return request.partition_key_header
    if key.kind == "extract":
        return None
    if key.kind in ("cross_partition", "empty_sentinel"):
        return "[]"
    if key.kind == "empty_sequence":
        return "[[]]"
    return json.dumps(
        [{} if value is UNDEFINED_PARTITION_KEY else value for value in key.values],
        separators=(",", ":"), ensure_ascii=True,
    )
