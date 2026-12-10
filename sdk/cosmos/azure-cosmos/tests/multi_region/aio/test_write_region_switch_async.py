# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Async client: writes follow a change of write region."""

import pytest

from multi_region._write_region_switch import exercise


@pytest.mark.asyncio
@pytest.mark.cosmosEmulator
@pytest.mark.cosmosSdkFaultInjection
async def test_open_client_follows_write_region_switch_async(monkeypatch):
    """An open client sends writes to the new write region after the account switches it."""
    await exercise(monkeypatch, asynchronous=True)
