# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Sync client: writes follow a change of write region."""

import asyncio

import pytest

from multi_region._write_region_switch import exercise


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosSdkFaultInjection
def test_open_client_follows_write_region_switch(monkeypatch):
    """An open client sends writes to the new write region after the account switches it."""
    asyncio.run(exercise(monkeypatch, asynchronous=False))
