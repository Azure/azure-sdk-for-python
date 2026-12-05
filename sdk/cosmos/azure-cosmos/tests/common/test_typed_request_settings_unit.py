# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Checks the typed settings that are sent with each request.

Options such as a session token, a timeout or regions to skip are stored as named
fields with fixed types. These tests check that:

- a bad value raises an error in Python, before anything is sent, and the error
names the option; - an unknown option raises an error instead of being ignored; -
Python and the compiled extension agree on the list of fields. If they do not, the
error appears when the current request path is first used, not when the package is
imported.
"""
from collections.abc import Mapping
from dataclasses import FrozenInstanceError, MISSING, fields, replace
from functools import lru_cache
from itertools import combinations
import math
from types import SimpleNamespace
from typing import Literal, Union, get_args, get_origin, get_type_hints
from unittest.mock import MagicMock

import pytest

from common.typed_requests import key_from_header_text
from azure.cosmos._backend.contracts import (
    PreparedRequest, PreparedPageRequest, PreparedClientConfig, PreparedFaultInjectionRule,
)
from azure.cosmos._backend.request_settings import (
    RequestSettings, ItemSettings, QuerySettings, ResourceSettings, HedgingSettings,
    binding_settings_contract_error, _request_settings_schema,
)
from azure.cosmos._backend.binding_adapter import build_binding_request_from_page as sync_page
from azure.cosmos.aio._backend.binding_adapter import build_binding_request_from_page as async_page
from azure.cosmos._helpers._request_settings import (
    OPTION_FIELDS, OPTION_HEADER_NAMES, build_request_headers_and_settings,
)


_SETTINGS_TYPES = (
    RequestSettings, ItemSettings, QuerySettings, ResourceSettings, HedgingSettings,
    PreparedClientConfig, PreparedFaultInjectionRule,
)


def _required_settings_values(cls):
    if cls is HedgingSettings:
        return {"enabled": False}
    if cls is PreparedFaultInjectionRule:
        return {"id": "rule", "operation_type": "ReadItem", "status_code": 500}
    return {}


def _reflective_matches(value, annotation):
    """Return whether value fits the type hint, used by the reference checks below."""
    origin, args = get_origin(annotation), get_args(annotation)
    if origin is Union:
        return any(_reflective_matches(value, arg) for arg in args)
    if origin is Literal:
        return any(type(value) is type(choice) and value == choice for choice in args)
    if origin is tuple:
        return isinstance(value, tuple) and all(_reflective_matches(item, args[0]) for item in value)
    if origin is Mapping:
        return isinstance(value, Mapping) and all(
            _reflective_matches(key, args[0]) and _reflective_matches(item, args[1])
            for key, item in value.items()
        )
    if annotation is float:
        return type(value) is int or (type(value) is float and math.isfinite(value))
    if annotation in (bool, int, str, type(None)):
        return type(value) is annotation
    return isinstance(value, annotation)


@lru_cache
def _reference_annotations(cls):
    return get_type_hints(cls)


def _reflective_settings_values(cls, kwargs):
    """Reference version of the settings checks, built from the type hints.

    Tests compare the real checks against this to make sure they give the same
    results and the same error messages.
    """
    values = dict(kwargs)
    for member in fields(cls):
        if member.name not in values:
            values[member.name] = (
                member.default_factory() if member.default is MISSING else member.default
            )
    if cls is PreparedClientConfig:
        for name in ("preferred_locations", "excluded_locations", "fault_injection_rules"):
            if not isinstance(values[name], (list, tuple)):
                raise TypeError(f"PreparedClientConfig.{name} must be a list or tuple")
            values[name] = tuple(values[name])
    annotations = _reference_annotations(cls)
    for name, annotation in ((member.name, annotations[member.name]) for member in fields(cls)):
        if cls in (RequestSettings, PreparedClientConfig) and name == "read_consistency_strategy":
            value = values[name]
            if value is not None:
                if not isinstance(value, str):
                    raise TypeError("read_consistency_strategy must be a string or None.")
                if value not in ("Default", "Eventual", "Session", "LatestCommitted", "GlobalStrong"):
                    raise ValueError(
                        "read_consistency_strategy must be one of Default, Eventual, Session, "
                        "LatestCommitted, GlobalStrong, or None."
                    )
            continue
        # utf8_decoding_mode only allows fixed values, so it is checked directly.
        if cls in (RequestSettings, PreparedClientConfig) and name == "utf8_decoding_mode":
            value = values[name]
            if value is not None:
                if type(value) is not str:
                    raise TypeError("utf8_decoding_mode must be a string or None.")
                if value not in ("Strict", "Lossy"):
                    raise ValueError("utf8_decoding_mode must be 'Strict' or 'Lossy'.")
        if not _reflective_matches(values[name], annotation):
            raise TypeError(f"{cls.__name__}.{name} has an invalid value type")
    if cls is HedgingSettings:
        threshold = values["threshold_ms"]
        if values["enabled"]:
            if threshold is None or not 0 < threshold < 2**64:
                raise ValueError("Enabled hedging requires a positive u64 threshold_ms")
        elif threshold is not None:
            raise ValueError("Disabled hedging must not specify threshold_ms")
    if cls is RequestSettings:
        timeout, bucket = values["timeout_seconds"], values["throughput_bucket"]
        if timeout is not None and not 0 < timeout < 2**64:
            raise ValueError("timeout_seconds must be finite, positive and less than 2**64")
        if bucket is not None and not 0 <= bucket < 2**32:
            raise ValueError("throughput_bucket must be an unsigned 32-bit integer")
    if cls is QuerySettings:
        maximum = values["max_buffered_query_window"]
        if maximum is not None and not 0 <= maximum < 2**64:
            raise ValueError("max_buffered_query_window must be a nonnegative u64")
    return values


class _IntSubclass(int):
    pass


class _FloatSubclass(float):
    pass


class _StringSubclass(str):
    pass


class _TupleSubclass(tuple):
    pass


_VALIDATION_VALUES = (
    None, False, True, -1, 0, 1, 2**32 - 1, 2**32, 2**64 - 1, 2**64, 10**500,
    -0.5, 0.0, 0.5, float("nan"), float("inf"), float("-inf"), "",
    "High", "Low", "Urgent", "Strict", "Lossy", (), ("value",), ("value", 1), [], ["value"], {},
    _IntSubclass(1), _FloatSubclass(0.5), _StringSubclass("High"),
    _TupleSubclass(("value",)), (_StringSubclass("value"),),
    ItemSettings(), QuerySettings(), ResourceSettings(), HedgingSettings(False),
    HedgingSettings(True, 500), SimpleNamespace(),
    (PreparedFaultInjectionRule("rule", "ReadItem", 500),),
)


@pytest.mark.parametrize("cls,field_name", [
    (cls, member.name) for cls in _SETTINGS_TYPES for member in fields(cls)
])
@pytest.mark.parametrize("value", _VALIDATION_VALUES, ids=lambda value: type(value).__name__)
def test_settings_checks_match_type_hint_reference_rust(cls, field_name, value):
    """Every settings field accepts and rejects the same values as the reference
    checks.

    Priority, session token and fault rule response headers have their own clearer messages.
    """
    kwargs = {**_required_settings_values(cls), field_name: value}
    try:
        expected = _reflective_settings_values(cls, kwargs)
    except (TypeError, ValueError) as error:
        expected_error = type(error)
        expected_message = str(error)
        if cls is RequestSettings and field_name == "priority":
            # Priority now names the public option and separates bad values from wrong types.
            expected_error = ValueError if _reflective_matches(value, str) else TypeError
            expected_message = (
                "priority must be 'High' or 'Low'."
                if _reflective_matches(value, str) else "priority must be a string or None."
            )
        if cls is RequestSettings and field_name == "session_token":
            # The session token error names the public option and the wrong type.
            expected_message = f"session_token must be a string, not {type(value).__name__}."
        if cls is PreparedFaultInjectionRule and field_name == "response_headers":
            # Header snapshot validation has its own message, but the same type contract.
            expected_message = "Prepared headers must be a mapping of strings to strings"
        with pytest.raises(expected_error) as caught:
            cls(**kwargs)
        assert str(caught.value) == expected_message
    else:
        actual = cls(**kwargs)
        assert {member.name: getattr(actual, member.name) for member in fields(cls)} == expected


@pytest.mark.parametrize("cls", _SETTINGS_TYPES)
def test_settings_construction_does_not_inspect_annotations_or_fields_rust(monkeypatch, cls):
    """Building settings does not read type hints or dataclass fields at run time."""
    import dataclasses
    import typing
    from azure.cosmos._backend import request_settings

    def unexpected(*args, **kwargs):
        pytest.fail("Settings construction must not use reflection")

    for name in ("get_type_hints", "get_origin", "get_args"):
        monkeypatch.setattr(typing, name, unexpected)
    monkeypatch.setattr(dataclasses, "fields", unexpected)
    monkeypatch.setattr(request_settings, "fields", unexpected)
    cls(**_required_settings_values(cls))


@pytest.mark.parametrize("kwargs,field_name", [
    ({"priority": 123, "throughput_bucket": True}, "priority"),
    ({"throughput_bucket": -1, "session_token": 3}, "session_token"),
    ({"timeout_seconds": 0, "item": None}, "item"),
])
def test_field_type_errors_still_precede_range_errors_rust(kwargs, field_name):
    """A wrong type is reported before an out-of-range value on another field."""
    with pytest.raises(TypeError) as caught:
        RequestSettings(**kwargs)
    expected_message = {
        "priority": "priority must be a string or None.",
        "session_token": "session_token must be a string, not int.",
    }.get(field_name, f"RequestSettings.{field_name} has an invalid value type")
    assert str(caught.value) == expected_message


@pytest.mark.parametrize("cls,first,second", [
    (cls, first.name, second.name)
    for cls in _SETTINGS_TYPES for first, second in combinations(fields(cls), 2)
])
def test_multiple_invalid_fields_preserve_error_order_rust(cls, first, second):
    """With two bad fields, the error names the same field as the reference checks."""
    kwargs = {**_required_settings_values(cls), first: object(), second: object()}
    with pytest.raises(TypeError) as expected:
        _reflective_settings_values(cls, kwargs)
    with pytest.raises(TypeError) as actual:
        cls(**kwargs)
    public_messages = {
        "priority": "priority must be a string or None.",
        "session_token": "session_token must be a string, not object.",
    }
    expected_message = (
        public_messages[first]
        if cls is RequestSettings and first in public_messages else str(expected.value)
    )
    assert str(actual.value) == expected_message


@pytest.mark.parametrize("async_mode", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("priority,error_type,message", [
    ("Bad", ValueError, "priority must be 'High' or 'Low'."),
    ("Medium", ValueError, "priority must be 'High' or 'Low'."),
    (123, TypeError, "priority must be a string or None."),
])
def test_invalid_priority_names_public_option_before_client_setup_rust(
    monkeypatch, async_mode, priority, error_type, message,
):
    """An invalid per-call priority raises an error that names the option, before
    any work starts.

    Client setup does not start and no request is sent. A client-level priority
    is checked when the client is created.
    """
    import asyncio
    from azure.cosmos import CosmosClient, _rust
    from azure.cosmos.aio import CosmosClient as AsyncCosmosClient

    fake_setup = MagicMock(side_effect=AssertionError("Invalid priority must not start client setup"))
    send = MagicMock(side_effect=AssertionError("Invalid priority must not send a request"))
    monkeypatch.setattr(_rust, "acquire_driver_handle", fake_setup)
    monkeypatch.setattr(_rust, "read_item_async" if async_mode else "read_item", send)
    options = {"priority": priority}
    client_type = AsyncCosmosClient if async_mode else CosmosClient
    client = client_type("https://priority.invalid", "ZmFrZQ==")
    container = client.get_database_client("sales").get_container_client("orders")

    async def read_async():
        try:
            await container.read_item("order-42", partition_key="A", **options)
        finally:
            await client.close()

    with pytest.raises(error_type) as caught:
        if async_mode:
            asyncio.run(read_async())
        else:
            try:
                container.read_item("order-42", partition_key="A", **options)
            finally:
                client.close()
    assert str(caught.value) == message
    fake_setup.assert_not_called()
    send.assert_not_called()


@pytest.mark.parametrize("enabled", [False, True])
@pytest.mark.parametrize("threshold", [None, True, -1, 0, 1, 2**64 - 1, 2**64])
def test_hedging_range_and_type_checks_match_reference_rust(enabled, threshold):
    """Hedging settings accept and reject the same values as the reference checks."""
    kwargs = {"enabled": enabled, "threshold_ms": threshold}
    try:
        expected = _reflective_settings_values(HedgingSettings, kwargs)
    except (TypeError, ValueError) as error:
        with pytest.raises(type(error)) as caught:
            HedgingSettings(**kwargs)
        assert str(caught.value) == str(error)
    else:
        actual = HedgingSettings(**kwargs)
        assert (actual.enabled, actual.threshold_ms) == (expected["enabled"], expected["threshold_ms"])


def test_settings_are_validated_and_immutable_rust():
    """Settings cannot be changed after they are built, and reject unknown names.

    A field left unset reads back as None, which is different from an empty tuple.
    """
    settings = RequestSettings(no_response=False, excluded_locations=())
    assert settings.no_response is False
    assert settings.excluded_locations == ()
    assert RequestSettings().excluded_locations is None
    with pytest.raises(FrozenInstanceError):
        settings.no_response = True
    with pytest.raises(TypeError):
        RequestSettings(unrecognized_option=True)


def test_mutable_inputs_are_snapshotted_rust():
    """A list the caller passes in is copied, so later changes to it do not affect the
    request.
    """
    exclusions = ["West US"]
    _, settings = build_request_headers_and_settings({"excludedLocations": exclusions})
    exclusions.clear()
    assert settings.excluded_locations == ("West US",)


@pytest.mark.parametrize("async_mode", [False, True])
def test_incompatible_settings_layout_fails_before_client_setup_rust(monkeypatch, async_mode):
    """A settings mismatch with the compiled extension is reported before client setup.

    Client setup changes settings for the whole process, so the error must come
    first. No client handle is kept. Checked for sync and async.
    """
    import asyncio
    from azure.cosmos._backend import binding_adapter as sync_adapter
    from azure.cosmos.aio._backend import binding_adapter as async_adapter

    module = async_adapter if async_mode else sync_adapter
    monkeypatch.setattr(module, "_REQUEST_CONTRACT_ERROR", "Rebuild for typed settings")
    adapter_type = module.AsyncBindingAdapter if async_mode else module.BindingAdapter
    adapter = adapter_type("https://unused.invalid", master_key="ZmFrZQ==")

    async def check_async():
        try:
            with pytest.raises(RuntimeError, match="Rebuild"):
                await adapter._ensure_driver_handle()
            assert adapter._driver_handle is None
        finally:
            await adapter.close()

    if async_mode:
        asyncio.run(check_async())
    else:
        try:
            with pytest.raises(RuntimeError, match="Rebuild"):
                adapter._ensure_driver_handle()
            assert adapter._driver_handle is None
        finally:
            adapter.close()


def test_missing_settings_layout_does_not_block_imports_rust():
    """An out-of-date compiled extension does not stop the package from importing.

    A child process loads the extension, removes the function that lists its
    settings fields, then imports both clients. The import works and the error is
    saved for when the current request path is used. A child process is used because
    the removal cannot be undone.
    """
    import subprocess
    import sys

    extension = pytest.importorskip("azure.cosmos._rust")
    result = subprocess.run(
        [sys.executable, "-c", """
import importlib.util
import sys
spec = importlib.util.spec_from_file_location("azure.cosmos._rust", sys.argv[1])
extension = importlib.util.module_from_spec(spec)
spec.loader.exec_module(extension)
del extension._request_settings_schema
sys.modules["azure.cosmos._rust"] = extension
from azure.cosmos import CosmosClient
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos._backend import binding_adapter as sync_adapter
from azure.cosmos.aio._backend import binding_adapter as async_adapter
assert "Reinstall the package" in sync_adapter._REQUEST_CONTRACT_ERROR
assert sync_adapter._REQUEST_CONTRACT_ERROR == async_adapter._REQUEST_CONTRACT_ERROR
""", extension.__file__],
        check=False, capture_output=True, text=True, timeout=15,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("kwargs", [
    {"priority": "Urgent"}, {"throughput_bucket": True}, {"throughput_bucket": -1},
    {"no_response": "false"}, {"timeout_seconds": True}, {"timeout_seconds": float("nan")},
    {"timeout_seconds": 0}, {"excluded_locations": []}, {"excluded_locations": (1,)},
    {"session_token": 42}, {"timeout_seconds": 10**500},
])
def test_invalid_values_fail_before_sending_rust(kwargs):
    """Each bad value raises an error in Python, before anything is sent.

    Cases include a word that is not allowed, True where a number is expected, a
    number where text is expected, a zero or NaN timeout, a value too large, an
    empty list where None was meant, and a list holding the wrong type.
    """
    with pytest.raises((TypeError, ValueError)):
        RequestSettings(**kwargs)


@pytest.mark.parametrize("strict", ["0", "1"])
def test_unknown_options_are_never_silently_dropped_rust(monkeypatch, strict):
    """An unknown option always raises an error that names it.

    The test sets COSMOS_WIRE_STRICT to 0 and 1 to show the result does not depend
    on it. The SDK no longer reads that variable.
    """
    monkeypatch.setenv("COSMOS_WIRE_STRICT", strict)
    with pytest.raises(TypeError, match="Unknown request option"):
        build_request_headers_and_settings({"misspelled_option": 1})


@pytest.mark.parametrize("value,expected", [
    (None, None), (False, HedgingSettings(False)), (True, HedgingSettings(True, 500)),
    (SimpleNamespace(threshold_ms=250), HedgingSettings(True, 250)),
])
def test_hedging_retains_inherit_disabled_and_enabled_rust(value, expected):
    """The availability strategy option keeps three choices: not set, off, and on.

    Not set uses the client setting. False turns it off for this call. True, or an
    object with threshold_ms, turns it on. No header is added.
    """
    headers, settings = build_request_headers_and_settings({"availabilityStrategy": value})
    assert settings.hedging == expected
    assert headers == {}


def test_customer_headers_and_typed_service_values_remain_separate_rust():
    """Caller headers stay headers, and options the SDK knows become typed fields.

    Only the caller's own header is left, in lower case. The write condition becomes
    a plain string. An empty region list stays an empty tuple, not None.
    """
    headers, settings = build_request_headers_and_settings({
        "initialHeaders": {"X-Customer": "value", "IF-MATCH": "old"},
        "accessCondition": {"type": "IfMatch", "condition": "current"},
        "throughputBucket": 7,
        "excludedLocations": [], "responsePayloadOnWriteDisabled": False, "sessionToken": "session",
    })
    assert headers == {"x-customer": "value"}
    assert settings.item == ItemSettings(if_match="current")
    assert settings.throughput_bucket == 7
    assert settings.no_response is False
    assert settings.excluded_locations == ()
    assert settings.session_token == "session"


@pytest.mark.parametrize("initial_first", [False, True])
def test_access_condition_wins_over_a_raw_condition_header_in_either_order_rust(initial_first):
    """The accessCondition option wins over an If-Match header for the same condition.

    Both orders are checked. The header is dropped, so only one value is sent.
    """
    values = [
        ("accessCondition", {"type": "IfMatch", "condition": "typed"}),
        ("initialHeaders", {"IF-MATCH": "raw"}),
    ]
    headers, settings = build_request_headers_and_settings(dict(reversed(values) if initial_first else values))
    assert headers == {}
    assert settings.item.if_match == "typed"


@pytest.mark.parametrize("header, field", [
    ("x-ms-session-token", "session_token"), ("x-ms-activity-id", "activity_id"),
])
def test_last_raw_key_wins_when_the_same_header_is_given_in_different_cases_rust(header, field):
    """Raw header keys in the options follow the same rule as headers: the last one wins."""
    headers, settings = build_request_headers_and_settings({header: "first", header.upper(): "last"})
    assert headers == {}
    assert getattr(settings, field) == "last"


@pytest.mark.parametrize("order", [
    ("sessionToken", "x-ms-session-token", "X-MS-SESSION-TOKEN"),
    ("x-ms-session-token", "sessionToken", "X-MS-SESSION-TOKEN"),
    ("x-ms-session-token", "X-MS-SESSION-TOKEN", "sessionToken"),
])
def test_session_token_option_wins_over_raw_keys_in_any_order_rust(order):
    """The session_token option wins over raw session-token keys, wherever it comes in the options."""
    options = {key: ("named" if key == "sessionToken" else f"raw {index}") for index, key in enumerate(order)}
    headers, settings = build_request_headers_and_settings(options)
    assert headers == {}
    assert settings.session_token == "named"


@pytest.mark.parametrize("condition", [None, 42, False])
def test_invalid_condition_is_not_silently_omitted_rust(condition):
    """A write condition that is not a string raises an error instead of being dropped.

    Dropping it would turn a conditional write into a normal write.
    """
    with pytest.raises(TypeError, match="string condition"):
        build_request_headers_and_settings({"accessCondition": {"type": "IfMatch", "condition": condition}})
    with pytest.raises(TypeError, match="string condition"):
        build_request_headers_and_settings({"accessCondition": {"type": "IfMatch"}})


@pytest.mark.parametrize("wire,field", [
    ("x-ms-activity-id", "activity_id"), ("x-ms-session-token", "session_token"),
])
@pytest.mark.parametrize("initial_first", [False, True])
def test_explicit_activity_and_session_win_over_nested_headers_rust(wire, field, initial_first):
    """A directly passed activity id or session token wins over the same header.

    Both orders are checked. No loose header is left.
    """
    values = [(wire, "explicit"), ("initialHeaders", {wire.upper(): "nested"})]
    headers, settings = build_request_headers_and_settings(dict(reversed(values) if initial_first else values))
    assert headers == {}
    assert getattr(settings, field) == "explicit"


_NAMED_OPTION_VALUES = {
    "priorityLevel": "Low",
    "disableRUPerMinuteUsage": True, "enableCrossPartitionQuery": True, "enableScanInQuery": True,
    "enableScriptLogging": True, "isQueryPlanRequest": True, "offerEnableRUPerMinuteThroughput": True,
    "populateIndexMetrics": True, "populatePartitionKeyRangeStatistics": True,
    "populateQueryAdvice": True, "populateQueryMetrics": True, "populateQuotaInfo": True,
    "indexingDirective": 5, "maxItemCount": 5, "throughputBucket": 5, "maxIntegratedCacheStaleness": 5,
    "offerThroughput": 5, "responseContinuationTokenLimitInKb": 5,
}


@pytest.mark.parametrize("option, in_initial_headers", [
    (option, in_initial_headers)
    for option in sorted(OPTION_HEADER_NAMES)
    for in_initial_headers in (True, False)
    if in_initial_headers or OPTION_HEADER_NAMES[option].startswith("x-ms-")
])
@pytest.mark.parametrize("header_first", [False, True])
def test_named_option_wins_over_the_same_header_in_either_order_rust(option, in_initial_headers, header_first):
    """An option set by name beats the same header, whatever the order.

    The header is checked inside initialHeaders and, for x-ms- headers, as a
    plain options key. It is dropped, so the request carries only the named value.
    """
    value = _NAMED_OPTION_VALUES.get(option, "named")
    header = OPTION_HEADER_NAMES[option]
    raw = ("initialHeaders", {header.upper(): "raw"}) if in_initial_headers else (header, "raw")
    values = [(option, value), raw]
    headers, settings = build_request_headers_and_settings(dict(reversed(values) if header_first else values))
    group, field = OPTION_FIELDS[option]
    assert header not in headers
    assert getattr(settings if group == "" else getattr(settings, group), field) == value


@pytest.mark.parametrize("header_first", [False, True])
def test_named_option_set_to_none_leaves_the_header_rust(header_first):
    """An option set to None is not set, so the header in initialHeaders is kept."""
    values = [("maxItemCount", None), ("initialHeaders", {"x-ms-max-item-count": "7"})]
    headers, settings = build_request_headers_and_settings(dict(reversed(values) if header_first else values))
    assert headers == {"x-ms-max-item-count": "7"}
    assert settings.query.max_item_count is None


@pytest.mark.parametrize("adapter", [sync_page, async_page])
def test_page_adapter_keeps_typed_settings_without_an_invocation_deadline_rust(adapter):
    """Building a request from a page copies the settings and leaves the page
    unchanged.

    Continuation and page size move into the query settings, and the caller's header
    is kept. The request has no deadline or raw options, because a page can be
    fetched many times. Checked for sync and async.
    """
    settings = RequestSettings(timeout_seconds=0.25, query=QuerySettings(enable_scan=True))
    page = PreparedPageRequest(
        op="read_all_items", container_link="dbs/d/colls/c", settings=settings,
        continuation="token", max_item_count=0, headers={"x-app": "caller"},
    )
    request = adapter(page)
    assert request.headers == {"x-app": "caller"}
    assert request.settings == replace(settings, query=replace(settings.query, continuation="token", max_item_count=0))
    assert not hasattr(request, "deadline")
    assert not hasattr(request, "request_options")
    assert page.settings is settings


def test_extension_settings_fields_match_python_rust():
    """Python and the compiled extension list the same settings fields.

    The test also checks that the comparison catches a module with no field list and
    a module with an extra field.
    """
    extension = pytest.importorskip("azure.cosmos._rust")
    assert binding_settings_contract_error(extension) is None
    expected = _request_settings_schema()
    actual = extension._request_settings_schema()
    assert {k: set(v) for k, v in actual.items()} == {k: set(v) for k, v in expected.items()}
    assert binding_settings_contract_error(SimpleNamespace()) is not None
    expected["RequestSettings"] += ("new_unconsumed_field",)
    assert binding_settings_contract_error(SimpleNamespace(_request_settings_schema=lambda: expected)) is not None


@pytest.mark.parametrize("method", [
    "create_item", "read_item", "replace_item", "upsert_item", "delete_item", "patch_item",
    "create_database", "read_database", "delete_database", "create_container", "read_container",
    "delete_container", "replace_container", "get_throughput", "replace_throughput", "list_databases", "list_containers",
])
@pytest.mark.parametrize("is_async", [False, True])
def test_every_extension_call_rejects_old_settings_version_rust(method, is_async):
    """Every request call in the compiled extension rejects an old settings version.

    The request claims settings version 1. Each of the 17 calls must fail with a
    "protocol version" error before it uses the fake client handle. Checked for sync
    and async.
    """
    extension = pytest.importorskip("azure.cosmos._rust")
    request = PreparedRequest(
        method, "dbs/d" if method == "list_containers" else "dbs/d/colls/c",
        b'{"id":"i"}', key_from_header_text('["p"]'), item_id="i",
    )
    # Bypass the frozen record to hand the extension an old settings version.
    object.__setattr__(request, "settings", SimpleNamespace(protocol_version=1))
    with pytest.raises(ValueError, match="protocol version"):
        getattr(extension, method + ("_async" if is_async else ""))("unused-typed-settings-handle", request)
