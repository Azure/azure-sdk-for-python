# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Reject connection settings that belong to the runtime when they are passed to the client."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..documents import ConnectionPolicy
from ..runtime import CosmosRuntime

_RUNTIME_SETTINGS = (
    "connection_timeout", "request_timeout", "proxy_allowed",
    "data_http_request_timeout", "metadata_http_request_timeout",
    "idle_connection_timeout", "max_idle_connections_per_endpoint",
)


def validate_client_runtime_settings(kwargs: Mapping[str, Any]) -> None:
    """Check runtime= and reject connection settings passed to the client.

    Raises TypeError if runtime is not a CosmosRuntime, if a connection setting
    is passed to the client, even as None, or if connection_policy.RequestTimeout
    was changed.

    :param kwargs: The client keyword arguments, including runtime.
    :type kwargs: typing.Mapping[str, typing.Any]
    """
    runtime = kwargs.get("runtime")
    if runtime is not None and not isinstance(runtime, CosmosRuntime):
        raise TypeError("runtime must be a CosmosRuntime created with create() or create_async().")
    for name in _RUNTIME_SETTINGS:
        if name not in kwargs:
            continue
        if name == "request_timeout":
            raise TypeError(
                "request_timeout is no longer supported. It set the connection timeout in "
                "milliseconds. Use ConnectionPoolOptions(connection_timeout=value / 1000) to give "
                "the same value in seconds, create a runtime with "
                "CosmosRuntime.create()/create_async(), then pass runtime= to CosmosClient."
            )
        raise TypeError(
            f"Configure {name} through ConnectionPoolOptions and "
            "CosmosRuntime.create()/create_async(), then pass runtime= to CosmosClient."
        )
    policy = kwargs.get("connection_policy")
    if policy is not None and policy.RequestTimeout != ConnectionPolicy().RequestTimeout:
        raise TypeError(
            "Move connection_policy.RequestTimeout to ConnectionPoolOptions.connection_timeout "
            "in seconds, and pass an explicitly created runtime to CosmosClient."
        )
