# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Tests for fault rules, a test-only option that makes requests fail on purpose.

A fault rule can delay a request, return a chosen error, or fail only some calls.
These tests check that rules are read correctly and that any rule that is not quite
right is rejected. A rule that was silently ignored would inject no faults, so a
test relying on it would pass without testing anything.
"""
import pytest

from azure.cosmos import CosmosClient
from azure.cosmos._backend.client_config import _prepare_fault_injection_rules
from azure.cosmos._backend.constants import FAULT_INJECTION_ENV_VAR
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient


def _rule(**overrides):
    """Build a valid rule, with any field replaced by the caller."""
    return {"id": "test-fault", "operation_type": "CreateItem", "status_code": 502, **overrides}


@pytest.mark.parametrize("switch", [None, "", "0", "true"])
def test_rules_need_the_test_only_switch(monkeypatch, switch):
    """Fault rules are a test-only option. Unless the test switch is exactly "1", any
    rules, even an empty list, raise TypeError, and both clients refuse them when
    created. Passing None always works. With the switch on, the rules are prepared.
    """
    if switch is None:
        monkeypatch.delenv(FAULT_INJECTION_ENV_VAR, raising=False)
    else:
        monkeypatch.setenv(FAULT_INJECTION_ENV_VAR, switch)
    assert _prepare_fault_injection_rules(None) == ()
    for rules in ([_rule()], []):
        with pytest.raises(TypeError):
            _prepare_fault_injection_rules(rules)
    for client_type in (CosmosClient, AsyncCosmosClient):
        with pytest.raises(TypeError):
            client_type(
                "https://example.documents.azure.com:443/", "a2V5",
                _fault_injection_rules=[_rule()],
            )
    monkeypatch.setenv(FAULT_INJECTION_ENV_VAR, "1")
    (prepared,) = _prepare_fault_injection_rules([_rule()])
    assert prepared.id == "test-fault"


def test_all_operations_requires_an_explicit_selector_and_preserves_filters():
    """operation_type "All" is accepted, the other fields are kept, and the caller's
    rule is not changed. operation_type is required and must match a supported name
    exactly, so "all" and unknown names are rejected.
    """
    rule = _rule(operation_type="All", enabled=False, container_id="orders", delay_ms=5000)
    before = dict(rule)
    (prepared,) = _prepare_fault_injection_rules([rule])
    assert prepared.operation_type == "All"
    assert prepared.enabled is False
    assert prepared.container_id == "orders"
    assert prepared.delay_ms == 5000
    assert rule == before
    for invalid in (None, "", "all", "ReadDatabases"):
        with pytest.raises(ValueError, match="operation_type"):
            _prepare_fault_injection_rules([_rule(operation_type=invalid)])
    del rule["operation_type"]
    with pytest.raises(ValueError, match="operation_type"):
        _prepare_fault_injection_rules([rule])


@pytest.mark.parametrize("rules", [None, [], ()])
def test_absent_or_empty_rule_sequence_disables_injection(rules):
    """None, an empty list and an empty tuple all mean no faults."""
    assert _prepare_fault_injection_rules(rules) == ()


@pytest.mark.parametrize("rules", [{}, "", b"", bytearray(), False, 0, 1, set()])
def test_invalid_collection_is_rejected_even_when_empty(rules):
    """Values that are not a list of rules are rejected, even when they are empty or
    false. A mapping, text, bytes, a number or a set is a mistake in how the option
    was passed, not a request for no faults.
    """
    with pytest.raises(ValueError, match="sequence of rule mappings"):
        _prepare_fault_injection_rules(rules)


@pytest.mark.parametrize("field", ["error_kind", "hit_limt", 42])  # cspell:disable-line
def test_unknown_rule_fields_do_not_silently_change_the_test(field):
    """An unknown field name is rejected, including a misspelling of a real field name.
    Ignoring a misspelled field would leave the real field at its default, so the
    rule would do less than intended.
    """
    with pytest.raises(ValueError, match="unsupported fields"):
        _prepare_fault_injection_rules([{**_rule(), field: "ConnectionError"}])


@pytest.mark.parametrize(
    "field, value",
    [
        ("delay_ms", -1), ("delay_ms", True), ("delay_ms", 2**64),
        ("hit_limit", -1), ("hit_limit", True), ("hit_limit", 2**32),
        ("probability", True), ("probability", -1), ("probability", 2),
        ("probability", float("nan")), ("probability", float("inf")),
        ("probability", 10**1000),
        ("operation_type", []), ("operation_type", "ExecuteStoredProcedure"),
    ],
)
def test_invalid_values_raise_value_error_naming_the_field(field, value):
    """Invalid values raise ValueError that names the field.

    * delay_ms and hit_limit must be whole numbers within their allowed range, and
      True is not accepted as a number.
    * probability must be a number from 0 to 1, so True, negative numbers, numbers
      above 1, NaN and infinity are rejected.
    * operation_type must be a supported name.
    """
    with pytest.raises(ValueError, match=field):
        _prepare_fault_injection_rules([_rule(**{field: value})])


def test_largest_integer_values_are_kept_without_changing_inputs():
    """The largest allowed delay_ms and hit_limit are kept exactly, and the caller's
    rule is not changed.
    """
    rule = _rule(delay_ms=2**64 - 1, hit_limit=2**32 - 1)
    before = dict(rule)
    prepared, = _prepare_fault_injection_rules([rule])
    assert prepared.delay_ms == 2**64 - 1
    assert prepared.hit_limit == 2**32 - 1
    assert rule == before


@pytest.mark.parametrize("extra", [
    {"delay_ms": 0}, {"sub_status": 1}, {"response_body": b"body"}, {"response_headers": {"x-test": "value"}},
])
def test_delay_only_rule_requires_delay_and_no_synthetic_response(extra):
    with pytest.raises(ValueError):
        _prepare_fault_injection_rules([_rule(status_code=None, delay_ms=50) | extra])


@pytest.mark.parametrize("error_type", ["ConnectionError", "ResponseTimeout", "ResponseTimeoutAfterService"])
def test_transport_fault_has_no_synthetic_response(error_type):
    """A connection error or timeout rule has no status code, body or headers, and the
    caller's rule is not changed.
    """
    rule = {"id": "transport", "operation_type": "ReadItem", "error_type": error_type}
    before = dict(rule)
    prepared, = _prepare_fault_injection_rules([rule])
    assert prepared.error_type == error_type
    assert prepared.status_code is None
    assert prepared.response_body == b""
    assert prepared.response_headers == {}
    assert rule == before
    assert "status_code" not in rule


@pytest.mark.parametrize("error_type", ["ConnectionError", "ResponseTimeout", "ResponseTimeoutAfterService"])
@pytest.mark.parametrize("extra", [
    {"status_code": 502}, {"sub_status": 1}, {"response_body": b"body"},
    {"response_headers": {"x-ms-retry-after-ms": "1000"}},
    {"error_type": "UnknownTransportError"},
    {"error_type": ""}, {"error_type": []}, {"error_type": True},
])
def test_transport_fault_rejects_ambiguous_or_unsupported_rules(error_type, extra):
    """A connection error or timeout rule cannot also set a status code, sub-status,
    body or headers, and error_type must be one of the supported names.
    """
    rule = {"id": "transport", "operation_type": "ReadItem", "error_type": error_type, **extra}
    with pytest.raises(ValueError, match="error_type"):
        _prepare_fault_injection_rules([rule])


def test_zero_and_false_are_values_not_missing_options():
    """Zero and False are real values, not missing ones. A delay, hit limit or
    probability of 0 and enabled=False are kept as given.
    """
    prepared, = _prepare_fault_injection_rules([
        _rule(delay_ms=0, hit_limit=0, probability=0, enabled=False),
    ])
    assert prepared.delay_ms == 0
    assert prepared.hit_limit == 0
    assert prepared.probability == 0.0
    assert prepared.enabled is False


def test_response_headers_are_normalized_copied_and_frozen():
    """Response header names are changed to lowercase. The prepared rule keeps its own
    copy of the headers, and that copy cannot be changed.
    """
    headers = {"X-MS-Retry-After-MS": "1000", "x-test": ""}
    rule = _rule(response_headers=headers)
    prepared, = _prepare_fault_injection_rules([rule])
    assert headers == {"X-MS-Retry-After-MS": "1000", "x-test": ""}
    assert dict(prepared.response_headers) == {"x-ms-retry-after-ms": "1000", "x-test": ""}
    headers["X-MS-Retry-After-MS"] = "5000"
    assert prepared.response_headers["x-ms-retry-after-ms"] == "1000"
    with pytest.raises(TypeError):
        prepared.response_headers["x-ms-retry-after-ms"] = "5000"


@pytest.mark.parametrize("headers", [
    None, [], "", {1: "1000"}, {"x-test": 1000}, {"": "value"},
    {"bad name": "value"}, {"bad:header": "value"}, {"x-test": "bad\r\nvalue"},
    {"x-test": "\x00"}, {"x-test": "\x7f"}, {"x-test": "1", "X-Test": "2"},
    {"X-MS-Substatus": "1"},
])
def test_response_headers_reject_invalid_or_ambiguous_values(headers):
    """Response headers must be a mapping of valid header names to text values without
    control characters. Names that differ only in letter case, and an x-ms-substatus
    header, are rejected.
    """
    with pytest.raises(ValueError, match="response_headers"):
        _prepare_fault_injection_rules([_rule(response_headers=headers)])


def test_rule_defaults_and_duplicate_detection_are_preserved():
    """A minimal rule has no hit limit, a probability of 1, is enabled, and has no sub-
    status or delay. Two rules with the same id are rejected.
    """
    prepared, = _prepare_fault_injection_rules([_rule()])
    assert prepared.hit_limit is None
    assert prepared.probability == 1.0
    assert prepared.enabled is True
    assert prepared.sub_status == prepared.delay_ms == 0
    with pytest.raises(ValueError, match="duplicate"):
        _prepare_fault_injection_rules([_rule(), _rule()])
