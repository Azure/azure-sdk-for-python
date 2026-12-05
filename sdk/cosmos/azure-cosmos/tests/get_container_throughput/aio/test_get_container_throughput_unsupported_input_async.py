# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Async container ``get_throughput`` on Rust rejects unsupported input before any service call."""

import os

import pytest

from azure.cosmos.aio import CosmosClient
from config.diagnostics import _binding_operation_count

pytestmark = [pytest.mark.cosmosEmulator, pytest.mark.asyncio]


async def test_get_container_throughput_unsupported_input_raises_type_error_async_rust(monkeypatch):
    """availability_strategy raises TypeError before the read.

    Nothing reaches the Rust binding or container metadata.
    """
    async with CosmosClient(os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]) as client:
        container = client.get_database_client("not-requested").get_container_client("not-requested")

        def forbidden(*args, **kwargs):
            pytest.fail("unsupported input reached container metadata")

        monkeypatch.setattr(container, "_get_properties", forbidden)
        monkeypatch.setattr(container, "read", forbidden)

        before = _binding_operation_count()
        with pytest.raises(TypeError, match="availability_strategy is supported only on read_item"):
            await container.get_throughput(availability_strategy=True)
        assert _binding_operation_count() == before
