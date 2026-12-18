# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Clients backed by an in-memory emulator.

The emulator is a fake Cosmos account that lives inside the SDK's test build. Requests
never leave the process, so these tests need no account, emulator process, or network.
Each call to ``create_runtime`` starts a new, empty account.
"""

import pytest

from azure.cosmos import ConnectionPoolOptions, CosmosRuntime, _rust

ENDPOINT = "https://inmem.emulator.local/"
# The emulator does not check signatures, but the client needs a valid base64 key.
KEY = "ZW11bGF0b3Ita2V5"

requires_emulator = pytest.mark.skipif(
    not hasattr(_rust, "_create_in_memory_emulator_runtime"),
    reason="The in-memory emulator is only in builds made with test probes.",
)


def create_runtime() -> CosmosRuntime:
    return CosmosRuntime._from_handle(  # pylint: disable=protected-access
        _rust._create_in_memory_emulator_runtime(ENDPOINT),  # pylint: disable=protected-access
        ConnectionPoolOptions(),
    )
