# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Where an asynchronous client sends later requests after short failures in its preferred region."""

import pytest

from fault_injection._region_down import RECOVERY_CASES, exercise

pytestmark = [
    pytest.mark.cosmosEmulator,
    pytest.mark.cosmosSdkFaultInjection,
    pytest.mark.asyncio,
    pytest.mark.timeout(180),
]


@pytest.mark.parametrize("recovery", RECOVERY_CASES)
async def test_later_requests_avoid_the_failed_region_async(request, regional_target, monkeypatch, recovery):
    await exercise(request, regional_target, monkeypatch, "mwr-down", False, asynchronous=True, recovery=recovery)
