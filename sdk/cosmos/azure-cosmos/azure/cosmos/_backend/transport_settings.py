# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Validate the client timeout and reject connection settings that belong to the runtime."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..documents import ConnectionPolicy
from ..runtime import CosmosRuntime


def validate_client_runtime_settings(kwargs: Mapping[str, Any]) -> None:
    """Check runtime= and reject connection settings passed to the client.

    Raises TypeError if runtime is not a CosmosRuntime, if a connection setting
    is passed to the client, or if connection_policy.RequestTimeout was changed.
    Raises ValueError if timeout is not a supported number of seconds.

    :param kwargs: Client options containing runtime selection, network settings, and operation timeout.
    :type kwargs: typing.Mapping[str, typing.Any]
    """
    runtime = kwargs.get("runtime")
    if runtime is not None and not isinstance(runtime, CosmosRuntime):
        raise TypeError("runtime must be a CosmosRuntime created with create() or create_async().")
    for name in (
        "connection_timeout", "request_timeout", "proxy_allowed",
        "data_http_request_timeout", "metadata_http_request_timeout",
        "idle_connection_timeout", "max_idle_connections_per_endpoint",
    ):
        if name in kwargs:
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
    if policy is not None:
        stock = ConnectionPolicy()
        if policy.RequestTimeout != stock.RequestTimeout:
            raise TypeError(
                "Move connection_policy.RequestTimeout to ConnectionPoolOptions.connection_timeout "
                "in seconds, and pass an explicitly created runtime to CosmosClient."
            )
    timeout = kwargs.get("timeout")
    if timeout is not None:
        from .._helpers._request_settings import (
            is_supported_operation_timeout,  # pylint: disable=import-outside-toplevel
        )

        if not is_supported_operation_timeout(timeout):
            raise ValueError("timeout must be finite, non-boolean seconds >= 1 and < 2**64 after conversion to float.")
