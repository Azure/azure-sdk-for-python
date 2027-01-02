# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Unit tests for the connection settings given when a client is created.

A caller can give these settings in two ways: as fields on a connection
policy, or as keywords on ``CosmosClient``. Both ways must give the same
result. When both give the same setting, the keyword wins.

These tests check three rules:

- Zero is a real value. It must not be treated as "not set".
- The caller's connection policy is never changed, because they may use it
  for another client.
- A setting the client cannot apply is refused with ``TypeError`` when the
  client is created, instead of being ignored.

Terms used in this file:

- connection policy: a ``ConnectionPolicy`` object that groups settings such
  as preferred regions and retry limits.
- effective settings: the regions and throttle retry limits the client uses
  for its operations.
- throttled: the service replied 429 (too many requests) and the SDK waits
  before retrying.
- throttled retry count: how many times the SDK retries a throttled request
  (``retry_throttle_total``, or ``RetryOptions.MaxRetryAttemptCount``).
- throttled wait limit: how many seconds the SDK normally spends waiting to
  retry throttled requests (``throttle_retry_wait_threshold_seconds``, or
  ``RetryOptions.MaxWaitTimeInSeconds``).

Every test runs against both the sync and async client. No test contacts a
Cosmos DB account.
"""
import asyncio
from copy import copy, deepcopy
import inspect
from unittest.mock import MagicMock

import pytest

import azure.cosmos.cosmos_client as sync_client
import azure.cosmos.aio._cosmos_client as async_client
from azure.cosmos._availability_strategy_config import CrossRegionHedgingStrategy
from azure.cosmos._connection_policy import reject_removed_options, resolve_connection_policy_kwargs
from azure.cosmos._retry_options import RetryOptions
from azure.cosmos.documents import ConnectionMode, ConnectionPolicy

CONNECTION_STRING = "AccountEndpoint=https://policy.invalid;AccountKey=ZmFrZQ==;"


@pytest.fixture(params=[sync_client, async_client], ids=["sync", "async"])
def client_module(request):
    """Run each test with the sync client module and then the async one."""
    return request.param


@pytest.fixture
def construct_client(client_module):
    """Create clients with a fake account and key to inspect their settings.

    Every client is closed at the end of the test, so it does not hold resources
    for the rest of the run.
    """
    clients = []

    def construct(*, from_connection_string=False, **kwargs):
        if from_connection_string:
            client = client_module.CosmosClient.from_connection_string(CONNECTION_STRING, **kwargs)
        else:
            client = client_module.CosmosClient("https://policy.invalid", "ZmFrZQ==", **kwargs)
        clients.append(client)
        return client

    yield construct
    for client in clients:
        result = client.close()
        if inspect.isawaitable(result):
            asyncio.run(result)


@pytest.fixture
def setup_spies(client_module, monkeypatch):
    """Replace the client setup steps with mocks, so a test can check none of them ran."""
    spies = MagicMock()
    monkeypatch.setattr(client_module, "ItemOperationClient", spies.item_client)
    monkeypatch.setattr(client_module, "CosmosClientConnection", spies.connection)
    monkeypatch.setattr(client_module, "build_connection_policy", spies.build_policy)
    return spies


def assert_no_setup(spies):
    spies.item_client.assert_not_called()
    spies.connection.assert_not_called()
    spies.build_policy.assert_not_called()


def construct(client_module, from_connection_string, **kwargs):
    if from_connection_string:
        return client_module.CosmosClient.from_connection_string(CONNECTION_STRING, **kwargs)
    return client_module.CosmosClient("https://policy.invalid", "ZmFrZQ==", **kwargs)


def effective_settings(client):
    """Return the regions and throttle retry limits the client uses for its operations."""
    connection = client.client_connection
    policy = connection.connection_policy
    item_client = connection.item_client
    # pylint: disable=protected-access
    count = item_client._throttle_count
    wait = item_client._throttle_wait
    return {
        "preferred_locations": tuple(policy.PreferredLocations or ()),
        "excluded_locations": tuple(policy.ExcludedLocations or ()),
        "throttling_max_retry_count": policy.RetryOptions.MaxRetryAttemptCount if count is None else count,
        "throttling_max_retry_wait_time_seconds": policy.RetryOptions.MaxWaitTimeInSeconds if wait is None else wait,
    }


def configured_policy():
    """Return a connection policy where every setting differs from its default.

    The SDK treats a value equal to the default as "not set". If this policy used
    default values, a test could pass even when a setting was lost.
    """
    policy = ConnectionPolicy()
    policy.PreferredLocations = ["West US", "East US"]
    policy.ExcludedLocations = ["Central US"]
    policy.RetryOptions = RetryOptions(max_retry_attempt_count=3, max_wait_time_in_seconds=12)
    return policy


def test_policy_and_keywords_give_same_settings(construct_client):
    """A connection policy and the matching keywords give the same settings."""
    policy_client = construct_client(connection_policy=configured_policy())
    keyword_client = construct_client(
        preferred_locations=["West US", "East US"], excluded_locations=["Central US"],
        retry_throttle_total=3, throttle_retry_wait_threshold_seconds=12,
    )
    assert effective_settings(policy_client) == effective_settings(keyword_client) == {
        "preferred_locations": ("West US", "East US"), "excluded_locations": ("Central US",),
        "throttling_max_retry_count": 3, "throttling_max_retry_wait_time_seconds": 12,
    }


@pytest.mark.parametrize("gateway", [ConnectionMode.Gateway, "Gateway"])
def test_explicit_gateway_overrides_policy_without_changing_it(construct_client, gateway):
    policy = ConnectionPolicy()
    policy.ConnectionMode = 1
    with pytest.raises(ValueError, match="connection_mode"):
        construct_client(connection_policy=policy)
    client = construct_client(connection_policy=policy, connection_mode=gateway)
    assert client.client_connection.connection_policy.ConnectionMode == gateway
    assert policy.ConnectionMode == 1


@pytest.mark.parametrize("from_string", [False, True], ids=["direct", "connection_string"])
@pytest.mark.parametrize("extra", [{}, {"connection_policy": {}}])
def test_unknown_constructor_keyword(client_module, setup_spies, from_string, extra):
    """A misspelled keyword is refused instead of being ignored."""
    # cspell:ignore locatons
    with pytest.raises(TypeError, match=r"CosmosClient\(\) got an unexpected keyword argument 'preferred_locatons'"):
        construct(client_module, from_string, preferred_locatons=None, **extra)
    assert_no_setup(setup_spies)


@pytest.mark.parametrize("from_connection_string", [False, True])
@pytest.mark.parametrize("grouped", [False, True], ids=["keyword-option", "policy-field"])
@pytest.mark.parametrize("option,attribute", [
    ("enable_endpoint_discovery", "EnableEndpointDiscovery"),
    ("multiple_write_locations", "UseMultipleWriteLocations"),
])
@pytest.mark.parametrize("value", [True, False, None, "unused"])
def test_routing_options_are_refused_before_client_starts(
    client_module, setup_spies, from_connection_string, grouped, option, attribute, value,
):
    """``enable_endpoint_discovery`` and ``multiple_write_locations`` are refused.

    They are refused whether given as keywords or as policy fields, with any
    value, even ``None``. The SDK picks regions from the account's settings.
    The error must come before any client setup, and the caller's policy must
    not change.
    """
    policy = ConnectionPolicy()
    if grouped:
        setattr(policy, attribute, value)
        kwargs = {"connection_policy": policy}
        rejected_name = rf"connection_policy\.{attribute}"
    else:
        kwargs = {option: value}
        rejected_name = option
    policy_before = dict(vars(policy))
    with pytest.raises(TypeError, match=rejected_name + " is not supported by this SDK"):
        construct(client_module, from_connection_string, **kwargs)
    assert_no_setup(setup_spies)
    assert vars(policy) == policy_before


@pytest.mark.parametrize("from_connection_string", [False, True])
@pytest.mark.parametrize("expiry", [None, 60])
def test_constructor_rejects_resource_token_expiry(client_module, setup_spies, from_connection_string, expiry):
    """``resource_token_expiry_seconds`` is refused because permissions are not supported."""
    with pytest.raises(TypeError, match="resource_token_expiry_seconds"):
        construct(client_module, from_connection_string, resource_token_expiry_seconds=expiry)
    assert_no_setup(setup_spies)


@pytest.mark.parametrize("attribute,default", [
    ("EnableEndpointDiscovery", True), ("UseMultipleWriteLocations", False),
])
@pytest.mark.parametrize("duplicate", [copy, deepcopy])
def test_routing_field_set_to_default_is_refused_even_in_copy(
    construct_client, attribute, default, duplicate,
):
    """Setting a routing field on a policy is refused even when the value equals the default.

    The SDK checks whether the field was set, not its value. A copy made with
    ``copy`` or ``deepcopy`` keeps the field, so the copy is refused too.
    """
    policy = ConnectionPolicy()
    setattr(policy, attribute, default)
    with pytest.raises(TypeError, match=attribute):
        construct_client(connection_policy=duplicate(policy))


@pytest.mark.parametrize("attribute,value", [
    ("EnableEndpointDiscovery", True), ("EnableEndpointDiscovery", False),
    ("UseMultipleWriteLocations", False), ("UseMultipleWriteLocations", True),
])
def test_routing_field_set_by_policy_subclass_is_refused(construct_client, attribute, value):
    """A routing field set as a class attribute on a ``ConnectionPolicy`` subclass is refused too."""
    policy = type("RoutingPolicy", (ConnectionPolicy,), {attribute: value})()
    with pytest.raises(TypeError, match=attribute):
        construct_client(connection_policy=policy)


def test_policy_can_be_reused_without_modification(construct_client):
    """A caller can give the same unmodified policy to a second client."""
    policy = configured_policy()
    policy_before = dict(vars(policy))
    first = construct_client(connection_policy=policy)
    client = construct_client(connection_policy=policy)
    assert effective_settings(first) == effective_settings(client)
    assert effective_settings(client)["preferred_locations"] == ("West US", "East US")
    assert effective_settings(client)["excluded_locations"] == ("Central US",)
    assert vars(policy) == policy_before


def test_default_policy_can_build_two_clients(construct_client):
    """Each client gets its own policy without restoring removed retry settings."""
    policy = ConnectionPolicy()
    first = construct_client(connection_policy=policy)
    second = construct_client(connection_policy=policy)
    first_policy = first.client_connection.connection_policy
    second_policy = second.client_connection.connection_policy
    assert first_policy is not policy and second_policy is not policy
    for current in (policy, first_policy, second_policy):
        assert not hasattr(current, "ConnectionRetryConfiguration")
        assert not hasattr(current, "RetryNonIdempotentWrites")


@pytest.mark.parametrize("from_connection_string", [False, True])
@pytest.mark.parametrize(
    "grouped,value",
    [
        (False, None),
        (False, 0),
        (False, 500),
        (False, False),
        (False, "500"),
        (True, None),
        (True, 0),
        (True, 500),
        (True, False),
        (True, "500"),
    ],
)
def test_fixed_throttled_retry_wait_is_refused(
    client_module, setup_spies, from_connection_string, grouped, value
):
    """Reject fixed waits before client setup, even when explicitly set to None."""
    policy = configured_policy()
    if grouped:
        policy.RetryOptions.FixedRetryIntervalInMilliseconds = value
        kwargs = {"connection_policy": policy}
    else:
        kwargs = {"retry_fixed_interval": value}
    retry_options_before = dict(vars(policy.RetryOptions))
    with pytest.raises(TypeError, match="Fixed throttle retry intervals are not supported by this SDK"):
        construct(client_module, from_connection_string, **kwargs)
    assert_no_setup(setup_spies)
    assert vars(policy.RetryOptions) == retry_options_before


def test_removed_fixed_interval_cannot_be_mistaken_for_max_wait():
    with pytest.raises(TypeError, match="fixed_retry_interval_in_milliseconds"):
        RetryOptions(fixed_retry_interval_in_milliseconds=500)
    with pytest.raises(TypeError):
        RetryOptions(3, 500)


@pytest.mark.parametrize("from_connection_string", [False, True])
@pytest.mark.parametrize("keyword", [
    "retry_connect", "retry_read", "connection_retry_policy", "retry_mode", "retry_backoff_factor",
    "retry_total", "retry_backoff_max", "retry_status", "retry_on_status_codes", "retry_write", "retry_options",
])
@pytest.mark.parametrize("value", [None, 0, 2, False, "2", MagicMock()])
def test_connection_retry_keywords_are_refused(
    client_module, setup_spies, from_connection_string, keyword, value
):
    """These retry keywords are refused with any value, even ``None``.

    The SDK chooses its own retries and has no matching setting for any of them.
    Use the throttled retry count and throttled wait limit keywords instead. The
    error must come before any client setup.
    """
    with pytest.raises(TypeError, match=keyword + " is not supported by this SDK; omit this keyword"):
        construct(client_module, from_connection_string, **{keyword: value})
    assert_no_setup(setup_spies)


@pytest.mark.parametrize("from_connection_string", [False, True])
@pytest.mark.parametrize("attribute", [
    "RetryNonIdempotentWrites", "ConnectionRetryConfiguration", "DBAConnectionTimeout",
    "MaxBackoff", "RequestTimeout",
])
@pytest.mark.parametrize("value", [None, 0, False, 5])
def test_client_refuses_removed_policy_settings(
    client_module, setup_spies, from_connection_string, attribute, value,
):
    """Reject the override before client setup without modifying the caller's policy."""
    policy = ConnectionPolicy()
    assert not hasattr(policy, attribute)
    setattr(policy, attribute, value)
    with pytest.raises(TypeError, match=rf"connection_policy\.{attribute}"):
        construct(client_module, from_connection_string, connection_policy=policy)
    assert_no_setup(setup_spies)
    assert getattr(policy, attribute) is value


def test_connection_string_keeps_policy_settings(construct_client):
    """Creating a client with ``from_connection_string`` keeps the policy's settings."""
    client = construct_client(from_connection_string=True, connection_policy=configured_policy())
    assert effective_settings(client)["preferred_locations"] == ("West US", "East US")
    assert effective_settings(client)["throttling_max_retry_count"] == 3


@pytest.mark.parametrize("from_connection_string", [False, True])
@pytest.mark.parametrize("keyword,value,error", [
    ("connection_mode", "Direct", ValueError),
    ("connection_mode", False, ValueError),
    ("connection_mode", 1, ValueError),
    ("session_capturing_disabled", 1, TypeError),
    ("session_capturing_disabled", "false", TypeError),
    ("retry_throttle_total", True, TypeError),
    ("retry_throttle_total", 1.5, TypeError),
    ("retry_throttle_total", -1, ValueError),
    ("retry_throttle_total", 2**32, ValueError),
    ("throttle_retry_wait_threshold_seconds", False, TypeError),
    ("throttle_retry_wait_threshold_seconds", "2", TypeError),
    ("throttle_retry_wait_threshold_seconds", -0.5, ValueError),
    ("throttle_retry_wait_threshold_seconds", float("nan"), ValueError),
    ("throttle_retry_wait_threshold_seconds", float("inf"), ValueError),
    ("throttle_retry_wait_threshold_seconds", 2**64 - 1, ValueError),
])
def test_invalid_connection_settings_fail_before_setup(
    client_module, setup_spies, from_connection_string, keyword, value, error
):
    with pytest.raises(error, match=keyword):
        construct(client_module, from_connection_string, **{keyword: value})
    assert_no_setup(setup_spies)


def test_throttle_validation_applies_to_effective_policy_values():
    policy = ConnectionPolicy()
    policy.RetryOptions = RetryOptions(max_retry_attempt_count=True, max_wait_time_in_seconds=-1)
    options = {"connection_policy": policy}
    with pytest.raises(TypeError, match=r"connection_policy\.RetryOptions\.MaxRetryAttemptCount"):
        resolve_connection_policy_kwargs(options)
    options["retry_throttle_total"] = 0
    with pytest.raises(ValueError, match=r"connection_policy\.RetryOptions\.MaxWaitTimeInSeconds"):
        resolve_connection_policy_kwargs(options)
    options["throttle_retry_wait_threshold_seconds"] = 0
    assert resolve_connection_policy_kwargs(options) == options


@pytest.mark.parametrize("from_connection_string", [False, True])
@pytest.mark.parametrize("seconds", [0, 0.5, 2.5, 10.0, None])
def test_throttled_wait_limit_is_used(construct_client, from_connection_string, seconds):
    """The throttled wait limit keyword is used by the client.

    ``0`` stays ``0``. ``None`` means not set, so the policy's value of 12 is
    used. The throttled retry count keyword (5) is checked too.
    """
    client = construct_client(
        from_connection_string=from_connection_string,
        connection_policy=configured_policy(),
        retry_throttle_total=5,
        throttle_retry_wait_threshold_seconds=seconds,
    )
    expected = 12 if seconds is None else seconds
    assert effective_settings(client)["throttling_max_retry_count"] == 5
    assert effective_settings(client)["throttling_max_retry_wait_time_seconds"] == expected


@pytest.mark.parametrize("from_connection_string", [False, True])
@pytest.mark.parametrize(
    "options",
    [
        {"retry_throttle_backoff_max": None},
        {"retry_throttle_backoff_max": 2.5},
        {"retry_throttle_backoff_max": 0, "throttle_retry_wait_threshold_seconds": 1},
        {"request_options": {"retry_throttle_backoff_max": None}},
        {"feed_options": {"retry_throttle_backoff_max": None}},
        {"options": {"retry_throttle_backoff_max": None}},
    ],
)
def test_old_throttled_wait_keyword_name_is_refused(
    client_module, setup_spies, from_connection_string, options,
):
    """The old keyword ``retry_throttle_backoff_max`` is refused, and the message gives the new name.

    The old one is refused with any value, even ``None``, and also when it is
    inside ``request_options``, ``feed_options`` or ``options``. The error must
    come before any client setup.
    """
    with pytest.raises(
        TypeError,
        match="retry_throttle_backoff_max has been renamed; use throttle_retry_wait_threshold_seconds",
    ) as caught:
        construct(client_module, from_connection_string, **options)
    assert "30 seconds by default" in str(caught.value)
    assert "0 sets the threshold to zero" in str(caught.value)
    assert_no_setup(setup_spies)


def test_policy_zero_retry_limits_are_kept(construct_client):
    """A policy with a throttled retry count and wait limit of ``0`` keeps both zeros."""
    policy = ConnectionPolicy()
    policy.RetryOptions = RetryOptions(max_retry_attempt_count=0, max_wait_time_in_seconds=0)
    client = construct_client(connection_policy=policy)
    assert effective_settings(client)["throttling_max_retry_count"] == 0
    assert effective_settings(client)["throttling_max_retry_wait_time_seconds"] == 0


@pytest.mark.parametrize("overrides,count,wait", [
    ({"retry_throttle_total": 2**32 - 1, "throttle_retry_wait_threshold_seconds": 2**32}, 2**32 - 1, 2**32),
    ({"retry_throttle_total": 0, "throttle_retry_wait_threshold_seconds": 0}, 0, 0),
    ({"retry_throttle_total": 7, "throttle_retry_wait_threshold_seconds": 20}, 7, 20),
    ({"retry_throttle_total": None, "throttle_retry_wait_threshold_seconds": None}, 3, 12),
])
def test_retry_keywords_win_over_policy_including_zero(construct_client, overrides, count, wait):
    """The throttled retry count and wait limit keywords win over the policy, even when they are ``0``.

    ``None`` means not set, so the policy's values (3 and 12) are used.
    """
    client = construct_client(connection_policy=configured_policy(), **overrides)
    assert effective_settings(client)["throttling_max_retry_count"] == count
    assert effective_settings(client)["throttling_max_retry_wait_time_seconds"] == wait


@pytest.mark.parametrize("from_connection_string", [False, True])
@pytest.mark.parametrize("option", ["preferred_locations", "excluded_locations"])
@pytest.mark.parametrize("value", ["East US", "EastUS", "", b"East US", {"East US"}])
def test_region_setting_rejects_text_and_sets_at_construction(construct_client, from_connection_string, option, value):
    with pytest.raises(TypeError, match=option) as error:
        construct_client(from_connection_string=from_connection_string, **{option: value})
    assert f'{option}=["East US"]' in str(error.value)


@pytest.mark.parametrize("option,field", [
    ("preferred_locations", "PreferredLocations"),
    ("excluded_locations", "ExcludedLocations"),
])
@pytest.mark.parametrize("entry,error", [
    (None, TypeError), (b"East US", TypeError), ("", ValueError), ("  ", ValueError),
])
def test_region_entries_checked_only_when_used(construct_client, option, field, entry, error):
    policy = ConnectionPolicy()
    setattr(policy, field, ["East US", entry])
    with pytest.raises(error, match=rf"{option}\[1\]"):
        construct_client(connection_policy=policy)
    client = construct_client(connection_policy=policy, **{option: ("West US",)})
    assert effective_settings(client)[option] == ("West US",)
    assert getattr(policy, field) == ["East US", entry]


def test_explicit_none_overrides_invalid_policy_regions(construct_client):
    policy = ConnectionPolicy()
    policy.PreferredLocations = "West US"
    policy.ExcludedLocations = "EastUS"
    with pytest.raises(TypeError, match="preferred_locations"):
        construct_client(connection_policy=policy)
    with pytest.raises(TypeError, match="excluded_locations"):
        construct_client(connection_policy=policy, preferred_locations=None)
    client = construct_client(connection_policy=policy, preferred_locations=None, excluded_locations=None)
    assert effective_settings(client)["preferred_locations"] == ()
    assert effective_settings(client)["excluded_locations"] == ()


@pytest.mark.parametrize("locations", [[], ["North Europe"]])
def test_region_keywords_win_over_policy_even_when_empty(construct_client, locations):
    """Region keywords win over the policy, even when the keyword is an empty list.

    An empty list means the caller wants no regions in that list, so it must not
    fall back to the policy's regions.
    """
    client = construct_client(
        connection_policy=configured_policy(), preferred_locations=locations, excluded_locations=[],
    )
    assert effective_settings(client)["preferred_locations"] == tuple(locations)
    assert effective_settings(client)["excluded_locations"] == ()


@pytest.mark.parametrize("from_connection_string", [False, True])
@pytest.mark.parametrize(
    "option",
    ["proxy_config", "proxies", "ssl_config", "connection_verify", "connection_cert", "transport"],
)
@pytest.mark.parametrize("value", [None, True, False, {}, "alpha-bank-ca.pem"])
def test_removed_network_options_are_refused(
    client_module, setup_spies, from_connection_string, option, value,
):
    """Proxy, secure connection (TLS) and transport options are no longer accepted.

    They are refused with any value, even ``None``, and the error says the option
    has been removed. The error must come before any client setup.
    """
    with pytest.raises(TypeError, match=rf"{option} has been removed"):
        construct(client_module, from_connection_string, **{option: value})
    assert_no_setup(setup_spies)


@pytest.mark.parametrize("nested", ["request_options", "feed_options", "options"])
@pytest.mark.parametrize(
    "option",
    ["proxy_config", "proxies", "ssl_config", "connection_verify", "connection_cert", "transport"],
)
def test_removed_network_options_inside_option_dicts_are_refused(nested, option):
    """The removed network options are refused even inside ``request_options``, ``feed_options`` or ``options``."""
    with pytest.raises(TypeError, match=rf"{option} has been removed"):
        reject_removed_options({nested: {option: None}})


@pytest.mark.parametrize("from_connection_string", [False, True])
@pytest.mark.parametrize("option", ["raw_request_hook", "raw_response_hook"])
@pytest.mark.parametrize("value", [None, False, lambda _message: None])
def test_removed_raw_hooks_are_refused(
    client_module, setup_spies, from_connection_string, option, value,
):
    """``raw_request_hook`` and ``raw_response_hook`` are refused with any value, even ``None``."""
    with pytest.raises(TypeError, match=rf"{option} has been removed"):
        construct(client_module, from_connection_string, **{option: value})
    assert_no_setup(setup_spies)


@pytest.mark.parametrize("from_connection_string", [False, True])
@pytest.mark.parametrize("value", [None, 5])
def test_read_timeout_is_refused(client_module, setup_spies, from_connection_string, value):
    """The error distinguishes per-attempt limits from the whole operation timeout."""
    with pytest.raises(TypeError, match="read_timeout has been removed") as exc:
        construct(client_module, from_connection_string, read_timeout=value)
    message = str(exc.value)
    assert "no direct replacement" in message
    assert "one HTTP attempt" in message
    assert "data_http_request_timeout for data requests" in message
    assert "metadata_http_request_timeout for metadata requests" in message
    assert "runtime's ConnectionPoolOptions" in message
    assert "timeout to limit the whole operation" in message
    assert_no_setup(setup_spies)


@pytest.mark.parametrize("from_connection_string", [False, True])
@pytest.mark.parametrize("attribute", [
    "ReadTimeout", "RecoveryReadTimeout", "DBAReadTimeout",
    "ProxyConfiguration", "SSLConfiguration", "DisableSSLVerification",
])
@pytest.mark.parametrize("value", [None, False, object()])
def test_removed_policy_fields_are_refused(
    client_module, setup_spies, from_connection_string, attribute, value,
):
    """A policy that has any of the removed fields is refused, whatever the value, even ``None``.

    The error must come before any client setup, and the caller's policy must
    keep its value.
    """
    policy = ConnectionPolicy()
    setattr(policy, attribute, value)
    with pytest.raises(TypeError, match=rf"connection_policy\.{attribute} has been removed"):
        construct(client_module, from_connection_string, connection_policy=policy)
    assert_no_setup(setup_spies)
    assert getattr(policy, attribute) is value


@pytest.mark.parametrize("from_connection_string", [False, True])
@pytest.mark.parametrize("strategy,error", [
    ({"threshhold_ms": 150}, TypeError),
    ({"threshold_ms": 150, "unknown": 1}, TypeError),
    ({"threshold_ms": True}, TypeError),
    ({"threshold_ms": 1.25}, TypeError),
    ({"threshold_ms": 0}, ValueError),
    ({"threshold_ms": 2**64}, ValueError),
])
def test_invalid_hedging_strategy_fails_before_setup(
    client_module, setup_spies, from_connection_string, strategy, error,
):
    with pytest.raises(error, match="threshold_ms (must be a whole number|only)"):
        construct(client_module, from_connection_string, availability_strategy=strategy)
    assert_no_setup(setup_spies)


@pytest.mark.parametrize("from_connection_string", [False, True])
@pytest.mark.parametrize("value", [None, 0, 2])
def test_hedging_concurrency_options_are_refused(client_module, setup_spies, from_connection_string, value):
    """The option that controls how many hedged requests run at once is refused with any value, even ``None``.

    The sync client's option is ``availability_strategy_executor`` and the async
    client's is ``availability_strategy_max_concurrency``. The SDK now runs
    hedged requests itself. The error must come before any client setup.
    """
    keyword = (
        "availability_strategy_max_concurrency" if client_module is async_client
        else "availability_strategy_executor"
    )
    with pytest.raises(TypeError, match=keyword + " is not supported by this SDK"):
        construct(client_module, from_connection_string, **{keyword: value})
    assert_no_setup(setup_spies)


@pytest.mark.parametrize("from_connection_string", [False, True])
@pytest.mark.parametrize("options", [
    {"availability_strategy": {"threshold_ms": 100, "threshold_steps_ms": 50}},
    {"availability_strategy": CrossRegionHedgingStrategy({"threshold_ms": 100, "threshold_steps_ms": 50})},
    {"threshold_steps_ms": None},
    {"pre_trigger_include": "validateOrder"},
    {"post_trigger_include": None},
    {"request_options": {"preTriggerInclude": ["validateOrder"]}},
    {"headers": {"X-MS-DOCUMENTDB-PRE-TRIGGER-INCLUDE": "validateOrder"}},
    {"headers": {"x-ms-documentdb-post-trigger-exclude": "auditOrder"}},
    {"headers": {"x-ms-consistency-level": "Session"}},
    {"headers": {"X-MS-DocumentDB-Is-Upsert": "True"}},
    {"headers": {"x-ms-documentdb-isquery": "False"}},
])
def test_constructor_rejects_unsupported_inputs_before_any_setup(
    client_module, setup_spies, from_connection_string, options,
):
    """Unsupported options and reserved headers fail before client setup."""
    with pytest.raises(TypeError, match="not supported"):
        construct(client_module, from_connection_string, **options)
    assert_no_setup(setup_spies)


@pytest.mark.parametrize("header", ["If-Match", "IF-NONE-MATCH"])
def test_client_headers_cannot_set_a_condition(client_module, setup_spies, header):
    """A condition compares one resource's ETag, so it cannot be a client-wide header.

    Otherwise it would reach calls that do not support it, or be sent next to a
    different condition given on the call.
    """
    with pytest.raises(TypeError, match="cannot be a client-wide header; give the condition on each call"):
        construct(client_module, False, headers={header: '"v1"'})
    assert_no_setup(setup_spies)


@pytest.mark.parametrize("header,hint", [
    ("x-ms-documentdb-query-enable-scan", "matching option on each call"),
    ("X-MS-MAX-ITEM-COUNT", "matching option on each call"),
    ("x-ms-session-token", "matching option on each call"),
    ("x-ms-cosmos-priority-level", "client's priority keyword"),
    ("x-ms-cosmos-throughput-bucket", "client's throughput_bucket keyword"),
])
def test_client_headers_cannot_set_a_call_setting(client_module, setup_spies, header, hint):
    """A setting that each call checks, and can override, cannot be a client-wide header.

    A client-wide header would skip those checks, so it could override a value the
    call chose, or send a value the call would refuse.
    """
    with pytest.raises(TypeError, match=f"cannot be a client-wide header; .*{hint}"):
        construct(client_module, False, headers={header: "1"})
    assert_no_setup(setup_spies)


def test_client_keeps_other_headers(construct_client):
    """A header that no option sets can still be given for the whole client."""
    client = construct_client(headers={"X-Custom": "1"})
    # pylint: disable=protected-access
    assert client.client_connection.item_client._config["headers"] == {"X-Custom": "1"}


@pytest.mark.parametrize("headers,message", [
    ({5: "value"}, "Request header names must be strings"),
    ({None: "value"}, "Request header names must be strings"),
    ({"X-Custom": 1}, "headers must be a mapping of header names to string values"),
    ({"X-Custom": None}, "headers must be a mapping of header names to string values"),
    (["X-Custom"], "headers must be a mapping of header names to string values"),
])
def test_client_headers_must_be_text(client_module, setup_spies, headers, message):
    """Client header names and values must be strings, checked when the client is created."""
    with pytest.raises(TypeError, match=message):
        construct(client_module, False, headers=headers)
    assert_no_setup(setup_spies)


def test_changing_caller_policy_does_not_change_client_settings(construct_client):
    """The client takes a snapshot of the caller's policy."""
    policy = configured_policy()
    client = construct_client(connection_policy=policy)
    policy.PreferredLocations.append("North Europe")
    policy.ExcludedLocations.clear()
    policy.RetryOptions = RetryOptions(max_retry_attempt_count=1)
    assert effective_settings(client)["preferred_locations"] == ("West US", "East US")
    assert effective_settings(client)["excluded_locations"] == ("Central US",)
    assert effective_settings(client)["throttling_max_retry_count"] == 3


def test_resolving_settings_changes_nothing_and_repeats_same_result():
    """``resolve_connection_policy_kwargs`` turns policy fields and keywords into one set of settings.

    It must not change the keywords or the policy it is given, and running it
    again on its own result must give the same result.
    """
    policy = configured_policy()
    options = {"connection_policy": policy, "retry_throttle_total": 0}
    original = dict(vars(policy.RetryOptions))
    resolved = resolve_connection_policy_kwargs(options)
    assert options == {"connection_policy": policy, "retry_throttle_total": 0}
    assert resolved["retry_throttle_total"] == 0
    assert resolved["throttle_retry_wait_threshold_seconds"] == 12
    assert vars(policy.RetryOptions) == original
    assert resolve_connection_policy_kwargs(resolved) == resolved


def test_value_that_is_not_a_policy_is_refused(client_module, setup_spies):
    """A value that is not a ``ConnectionPolicy`` is refused, and the error names ``connection_policy``."""
    with pytest.raises(TypeError, match="connection_policy"):
        construct(client_module, False, connection_policy={"preferred_locations": ["West US"]})
    assert_no_setup(setup_spies)
