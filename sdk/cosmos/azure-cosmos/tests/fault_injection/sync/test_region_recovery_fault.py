# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Where a synchronous client sends later requests after short failures in its preferred region."""

import asyncio

import pytest

from fault_injection._region_down import RECOVERY_CASES, exercise

pytestmark = [
    pytest.mark.cosmosEmulator,
    pytest.mark.cosmosSdkFaultInjection,
    pytest.mark.unittest,
    pytest.mark.timeout(180),
]


@pytest.mark.parametrize("recovery", RECOVERY_CASES)
def test_later_requests_avoid_the_failed_region(request, regional_target, monkeypatch, recovery):
    asyncio.run(
        exercise(request, regional_target, monkeypatch, "mwr-down", False, asynchronous=False, recovery=recovery)
    )
