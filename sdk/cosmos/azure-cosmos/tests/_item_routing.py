# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
from contextlib import contextmanager
from unittest.mock import patch

import pytest


def needs_python_transport(*case):
    return pytest.param(*case, marks=pytest.mark.skip(
        reason="Queries and read-all do not accept a custom transport, so this test cannot make one region fail."
    ))


@contextmanager
def check_item_regions(method, expected):
    """Check which regions the item requests went to."""
    from azure.cosmos import _rust

    send = getattr(_rust, method)
    regions = set()

    def record(result, include_attempts):
        response, diagnostics = result
        # A query cursor can finish without sending another request.
        if diagnostics is None:
            assert method.startswith("fetch_page_with_cursor") and not response[2], "Missing item request diagnostics"
        else:
            attempts = diagnostics["attempts"]
            assert not diagnostics["error"], diagnostics["error"]
            assert diagnostics["request_count"] == len(attempts), "Missing driver attempts"
            for attempt in attempts:
                assert attempt["region"], "Missing region on a driver attempt"
                regions.add(attempt["region"].replace(" ", "").lower())
        return result if include_attempts else response

    def sync_send(*args, include_attempts=False, **kwargs):
        return record(send(*args, include_attempts=True, **kwargs), include_attempts)

    async def async_send(*args, include_attempts=False, **kwargs):
        return record(await send(*args, include_attempts=True, **kwargs), include_attempts)

    with patch.object(_rust, method, async_send if method.endswith("_async") else sync_send):
        yield
    assert regions == {name.replace(" ", "").lower() for name in expected}
