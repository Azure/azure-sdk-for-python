# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Check the headers that request preparation builds from each option.

Each option is run through the SDK's request preparation, and the result is read
back as the headers the service would receive. The expected header names and values
are written out in full rather than computed, so any change to them makes a test
fail.
"""
from __future__ import annotations

from typing import Any, Dict, Mapping

import pytest

from azure.cosmos._helpers._request_settings import OPTION_HEADER_NAMES, OPTION_FIELDS
from common.typed_requests import flatten_options_to_headers


# Option keys that are not checked as headers here, and why:
#
#   * ``sessionToken`` -- the SDK removes it from every request except item
#     requests, so whether the header is sent depends on the operation.
#   * ``responsePayloadOnWriteDisabled`` -- a request setting that tells the
#     service not to return the item after a write; it has no header name in
#     the option table.
#   * ``excludedLocations`` / ``availabilityStrategy`` -- region routing
#     settings used by the client; they are not headers.
#   * ``timeout`` -- a client-side time limit, not a header.
#   * ``utf8DecodingMode`` -- controls how the client decodes the response; it
#     is not sent to the service.
#   * ``initialHeaders`` -- the customer's own headers, sent as given.
_STRUCTURALLY_EXCLUDED_KEYS = frozenset({
    "read_consistency_strategy",  # Typed setting; the driver owns its wire representation.
    "sessionToken",
    "responsePayloadOnWriteDisabled",
    "excludedLocations",
    "availabilityStrategy",
    "timeout",
    "utf8DecodingMode",
    "initialHeaders",
})


def _option_headers(options: Mapping[str, Any]) -> Dict[str, str]:
    """Return the prepared headers as strings, the form sent to the service."""
    return {name: str(value) for name, value in flatten_options_to_headers(options).items()}


# ---------------------------------------------------------------------------
# A set option produces one header with the expected name and value.
# ---------------------------------------------------------------------------

# (option key, value a customer could pass, expected header name, expected value)
_TRUTHY_CASES = [
    ("indexingDirective", "Include", "x-ms-indexing-directive", "Include"),
    ("maxItemCount", 100, "x-ms-max-item-count", "100"),
    ("priorityLevel", "High", "x-ms-cosmos-priority-level", "High"),
    ("throughputBucket", 2, "x-ms-cosmos-throughput-bucket", "2"),
    ("containerRID", "RID==", "x-ms-cosmos-intended-collection-rid", "RID=="),
    ("maxIntegratedCacheStaleness", 5000, "x-ms-dedicatedgateway-max-age", "5000"),
    ("offerThroughput", 400, "x-ms-offer-throughput", "400"),
    ("autoUpgradePolicy", '{"maxThroughput":4000}',
     "x-ms-cosmos-offer-autopilot-settings", '{"maxThroughput":4000}'),
    ("continuation", "token-1", "x-ms-continuation", "token-1"),
    ("contentType", "application/query+json", "content-type", "application/query+json"),
    ("correlatedActivityId", "corr-1", "x-ms-cosmos-correlated-activityid", "corr-1"),
    ("disableRUPerMinuteUsage", True, "x-ms-documentdb-disable-ru-per-minute-usage", "True"),
    ("enableCrossPartitionQuery", True, "x-ms-documentdb-query-enablecrosspartition", "True"),
    ("enableScanInQuery", True, "x-ms-documentdb-query-enable-scan", "True"),
    ("enableScriptLogging", True, "x-ms-documentdb-script-enable-logging", "True"),
    ("isQueryPlanRequest", True, "x-ms-cosmos-is-query-plan-request", "True"),
    ("offerEnableRUPerMinuteThroughput", True,
     "x-ms-offer-is-ru-per-minute-throughput-enabled", "True"),
    ("offerType", "S1", "x-ms-offer-type", "S1"),
    ("populateIndexMetrics", True, "x-ms-cosmos-populateindexmetrics", "True"),
    ("populatePartitionKeyRangeStatistics", True,
     "x-ms-documentdb-populatepartitionstatistics", "True"),
    ("populateQueryAdvice", True, "x-ms-cosmos-populatequeryadvice", "True"),
    ("populateQueryMetrics", True, "x-ms-documentdb-populatequerymetrics", "True"),
    ("populateQuotaInfo", True, "x-ms-documentdb-populatequotainfo", "True"),
    ("queryVersion", "1.0", "x-ms-cosmos-query-version", "1.0"),
    ("responseContinuationTokenLimitInKb", 8,
     "x-ms-documentdb-responsecontinuationtokenlimitinkb", "8"),
    ("supportedQueryFeatures", "OrderBy", "x-ms-cosmos-supported-query-features", "OrderBy"),
]


@pytest.mark.parametrize(
    "option_key,option_value,header_name,header_value", _TRUTHY_CASES,
    ids=[f"{case[0]}-{index}" for index, case in enumerate(_TRUTHY_CASES)],
)
def test_set_option_produces_expected_header_rust(option_key, option_value, header_name, header_value):
    """A set option produces exactly one header with the expected name and value.

    This catches a wrong header name (say ``x-ms-max-items`` instead of
    ``x-ms-max-item-count``) and a wrongly formatted value.
    """
    assert _option_headers({option_key: option_value}) == {header_name: header_value}


# ---------------------------------------------------------------------------
# An empty or false option sends no header at all.
# ---------------------------------------------------------------------------

# For example, ``indexing_directive=IndexingDirective.Default`` is ``0`` and
# ``throughput_bucket=0`` is not a real bucket; both must send nothing rather
# than a header carrying ``"0"``.
_FALSY_CASES = [
    ("indexingDirective", 0),
    ("throughputBucket", 0),
    ("maxItemCount", 0),
    ("maxIntegratedCacheStaleness", 0),
    ("offerThroughput", 0),
    ("responseContinuationTokenLimitInKb", 0),
    ("continuation", ""),
    ("priorityLevel", ""),
    ("contentType", ""),
    ("correlatedActivityId", ""),
    ("queryVersion", ""),
    ("supportedQueryFeatures", ""),
    ("offerType", ""),
    ("autoUpgradePolicy", ""),
    ("containerRID", ""),
    ("disableRUPerMinuteUsage", False),
    ("enableCrossPartitionQuery", False),
    ("enableScanInQuery", False),
    ("enableScriptLogging", False),
    ("isQueryPlanRequest", False),
    ("offerEnableRUPerMinuteThroughput", False),
    ("populateIndexMetrics", False),
    ("populatePartitionKeyRangeStatistics", False),
    ("populateQueryAdvice", False),
    ("populateQueryMetrics", False),
    ("populateQuotaInfo", False),
]


@pytest.mark.parametrize(
    "option_key,option_value", _FALSY_CASES,
    ids=[f"{key}-{index}" for index, (key, _) in enumerate(_FALSY_CASES)],
)
def test_empty_option_sends_no_header_rust(option_key, option_value):
    """An empty or false option sends no header."""
    assert _option_headers({option_key: option_value}) == {}


@pytest.mark.parametrize(
    "option_key,option_value", _FALSY_CASES,
    ids=[f"{key}-{index}" for index, (key, _) in enumerate(_FALSY_CASES)],
)
@pytest.mark.parametrize("raw_first", [True, False], ids=["raw-first", "named-first"])
def test_false_option_beats_a_raw_header_for_the_same_setting_rust(option_key, option_value, raw_first):
    """An option set to False turns its setting off. A raw header for the same
    setting, in initialHeaders or as an options key, cannot turn it back on,
    whichever comes first. Other empty values, such as 0 or "", and None count as
    not set, so the raw header is still sent.
    """
    header = OPTION_HEADER_NAMES[option_key]
    raw_forms = [{"initialHeaders": {header: "1"}}]
    if header.startswith("x-ms-"):
        raw_forms.append({header: "1"})
    for raw in raw_forms:
        named = {option_key: option_value}
        expected = {} if option_value is False else {header: "1"}
        assert _option_headers({**raw, **named} if raw_first else {**named, **raw}) == expected
        unset = {option_key: None}
        assert _option_headers({**raw, **unset} if raw_first else {**unset, **raw}) == {header: "1"}


def test_no_options_send_no_headers_rust():
    """No options means no option headers."""
    assert _option_headers({}) == {}


@pytest.mark.parametrize("mode", ["Strict", "Lossy"])
def test_utf8_decoding_mode_sends_no_header_rust(mode):
    """The UTF-8 decoding mode controls how the client decodes the response, so it
    sends no header.
    """
    assert _option_headers({"utf8DecodingMode": mode}) == {}


# ---------------------------------------------------------------------------
# Conditions and combinations.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "condition_type,expected_header",
    [("IfMatch", "if-match"), ("IfNoneMatch", "if-none-match")],
)
def test_access_condition_becomes_conditional_header_rust(condition_type, expected_header):
    """``etag`` / ``match_condition`` become ``If-Match`` / ``If-None-Match``."""
    options = {"accessCondition": {"type": condition_type, "condition": "etag-1"}}
    assert _option_headers(options) == {expected_header: "etag-1"}


def test_many_options_at_once_produce_every_header_rust():
    """A realistic multi-option call produces every expected header.

    Each option can pass on its own while the combination goes wrong, for
    example if a later option overwrote an earlier one. This is the shape of a
    real ``create_item`` with an etag and routing hints.
    """
    assert _option_headers({
        "indexingDirective": "Include",
        "maxItemCount": 50,
        "priorityLevel": "Low",
        "accessCondition": {"type": "IfMatch", "condition": "etag-9"},
        "enableCrossPartitionQuery": True,
        "containerRID": "RID==",
        "correlatedActivityId": "corr-42",
    }) == {
        "x-ms-indexing-directive": "Include",
        "x-ms-max-item-count": "50",
        "x-ms-cosmos-priority-level": "Low",
        "if-match": "etag-9",
        "x-ms-documentdb-query-enablecrosspartition": "True",
        "x-ms-cosmos-intended-collection-rid": "RID==",
        "x-ms-cosmos-correlated-activityid": "corr-42",
    }


# ---------------------------------------------------------------------------
# Keep this file's coverage complete as options are added or removed.
# ---------------------------------------------------------------------------


def test_every_option_key_is_covered_or_explicitly_excluded_rust():
    """A new option key must get a case here or a listed reason to skip it."""
    covered = {case[0] for case in _TRUTHY_CASES}
    uncovered = sorted(OPTION_FIELDS.keys() - covered - _STRUCTURALLY_EXCLUDED_KEYS)
    assert not uncovered, (
        "These option keys are in OPTION_FIELDS but this file never checks "
        f"their header: {uncovered}. Add a case to _TRUTHY_CASES (and to "
        "_FALSY_CASES if an empty value should send nothing), or add the key "
        "to _STRUCTURALLY_EXCLUDED_KEYS with a reason."
    )


def test_excluded_keys_are_still_real_keys_rust():
    """The exclusion list can't keep naming keys that no longer exist."""
    stale = sorted(_STRUCTURALLY_EXCLUDED_KEYS - (OPTION_FIELDS.keys() | {"initialHeaders"}))
    assert not stale, (
        f"_STRUCTURALLY_EXCLUDED_KEYS names keys that are no longer in "
        f"OPTION_FIELDS: {stale}. Remove them."
    )


def test_header_name_table_contains_required_entries_rust():
    """The option-to-header table has the expected entries and none for the removed
    trigger options.
    """
    mapping = {key.lower(): value for key, value in OPTION_HEADER_NAMES.items()}
    assert len(mapping) > 20
    assert mapping["maxitemcount"] == "x-ms-max-item-count"
    assert "pretriggerinclude" not in mapping
    assert "posttriggerinclude" not in mapping
    assert mapping["offerenableruperminutethroughput"] == (
        "x-ms-offer-is-ru-per-minute-throughput-enabled"
    )


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
