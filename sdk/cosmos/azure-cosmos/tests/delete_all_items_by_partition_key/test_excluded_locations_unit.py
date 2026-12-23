# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check which region delete_all_items_by_partition_key uses when locations are excluded."""

import os
import subprocess

import pytest

from common.partition_delete_routing import CASES, check_routing
from common.sdk_subprocess import sdk_python_command


@pytest.mark.unittest
@pytest.mark.parametrize("surface", ["sync", "async"])
@pytest.mark.parametrize("test_data", CASES)
def test_delete_all_items_by_partition_key_honors_excluded_locations(surface, test_data):
    """Client and request excluded locations choose the region that receives the delete."""
    check_routing(surface, test_data)


@pytest.mark.unittest
@pytest.mark.parametrize("surface", ["sync", "async"])
def test_partition_delete_falls_back_after_http2_refusal(surface):
    result = subprocess.run(
        sdk_python_command("from common.partition_delete_routing import run_fallback; run_fallback(sys.argv[1])", surface),
        env={**os.environ, "AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED": "true"},
        capture_output=True, text=True, timeout=30, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
