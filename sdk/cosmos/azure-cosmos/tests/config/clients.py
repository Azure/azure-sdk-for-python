# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Helpers that create test clients.

They do not create databases or containers. The caller must close each client.
"""

import json
import os
from collections.abc import Mapping
from functools import lru_cache
from types import SimpleNamespace

from azure.cosmos import ConnectionPoolOptions, CosmosClient, CosmosRuntime
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient

from config.settings import TestSettings


def _snapshot_fault_rules(rules):
    """Copy the fault rules now, so later changes to the list have no effect on the client.

    :param rules: The fault rules to give the client.
    :type rules: list[Mapping[str, Any]]
    :return: The rules as a JSON string.
    :rtype: str
    """
    if os.environ.get("COSMOS_ENABLE_FAULT_INJECTION") != "1":
        raise TypeError("Fault injection requires COSMOS_ENABLE_FAULT_INJECTION=1.")
    from azure.cosmos import _rust

    if not callable(getattr(_rust, "_debug_fault_injection_rule_hit_count", None)):
        raise TypeError("Fault injection requires a test-probes build.")
    if not isinstance(rules, (list, tuple)) or not all(isinstance(rule, Mapping) for rule in rules):
        raise ValueError("Fault rules must be a sequence of rule mappings.")
    snapshot = []
    for fields in rules:
        rule = dict(fields)
        if "response_body" in rule:
            if not isinstance(rule["response_body"], bytes):
                raise ValueError("fault rule response_body must be bytes.")
            rule["response_body"] = list(rule["response_body"])
        snapshot.append(rule)
    return json.dumps(snapshot, allow_nan=False)


def create_test_client(factory, *args, fault_rules=None, **kwargs):
    """Configure only this client, before its first operation acquires the driver."""
    snapshot = _snapshot_fault_rules(fault_rules) if fault_rules is not None else None
    client = factory(*args, **kwargs)
    if snapshot is not None:
        client.client_connection.item_client._config["fault_injection_rules"] = snapshot
    return client


@lru_cache(maxsize=2)
def _aad_credential(async_mode):
    from devtools_testutils.azure_recorded_testcase import get_credential
    from devtools_testutils.helpers import is_live

    is_live._cache = True
    return get_credential(is_async=True) if async_mode else get_credential()


def _credential(settings, async_mode):
    if settings.data_auth_mode not in ("key", "aad"):
        raise ValueError(f"Unknown COSMOS_TEST_DATA_AUTH_MODE: {settings.data_auth_mode!r}. Expected 'key' or 'aad'.")
    if settings.data_auth_mode == "key" or settings.is_emulator:
        return settings.masterKey
    return _aad_credential(async_mode)


def create_setup_client(*, settings=TestSettings, **kwargs):
    """Create a client that signs in with the account key.

    Tests use it to create and delete their databases and containers.
    """
    return CosmosClient(settings.host, settings.masterKey, **kwargs)


def create_setup_client_async(*, settings=TestSettings, **kwargs):
    """Async version of create_setup_client.

    The caller must open it with ``async with`` and close it.
    """
    return AsyncCosmosClient(settings.host, settings.masterKey, **kwargs)


def create_fault_setup_client(endpoint, key):
    """Create a separate client for setup and cleanup in fault tests.

    It has no fault rules and never uses a proxy, so injected faults cannot affect it.
    """
    runtime = CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=False))
    return create_setup_client(
        settings=SimpleNamespace(host=endpoint, masterKey=key),
        runtime=runtime,
        timeout=30,
    )


def create_data_client(*, settings=TestSettings, **kwargs):
    """Create a client that signs in with the configured method: the account key or Microsoft Entra ID.

    The emulator always uses the account key.
    """
    return create_data_client_for_endpoint(settings.host, settings=settings, **kwargs)


def create_data_client_for_endpoint(endpoint, *, settings=TestSettings, **kwargs):
    """Create a synchronous client, optionally overriding the configured endpoint."""
    return create_test_client(CosmosClient, endpoint or settings.host, _credential(settings, False), **kwargs)


def create_data_client_async(*, settings=TestSettings, **kwargs):
    """Async version of create_data_client.

    The caller must open it with ``async with`` and close it.
    """
    return create_data_client_async_for_endpoint(settings.host, settings=settings, **kwargs)


def create_data_client_async_for_endpoint(endpoint, *, settings=TestSettings, **kwargs):
    """Async version of create_data_client_for_endpoint.

    The caller must open it with ``async with`` and close it.
    """
    return create_test_client(AsyncCosmosClient, endpoint or settings.host, _credential(settings, True), **kwargs)
