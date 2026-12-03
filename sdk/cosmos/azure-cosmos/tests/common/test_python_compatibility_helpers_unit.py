# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Compatibility checks for the async test runner."""

import asyncio

import pytest

from common.async_test_helpers import run_async


@pytest.mark.parametrize("error", [asyncio.CancelledError("cancelled"), RuntimeError("failed")])
def test_async_runner_preserves_error_identity_and_cleanup_rust(error):
    """`run_async` raises the same error object that the async function raised,
    including a cancellation, and the function's cleanup code still runs.
    """
    cleaned = []

    async def operation():
        try:
            await asyncio.sleep(0)
            raise error
        finally:
            cleaned.append(True)

    with pytest.raises(type(error)) as caught:
        run_async(operation())
    assert caught.value is error
    assert cleaned == [True]
