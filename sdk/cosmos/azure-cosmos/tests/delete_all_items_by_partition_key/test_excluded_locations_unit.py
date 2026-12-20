# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check which region delete_all_items_by_partition_key uses when locations are excluded."""

import pytest

from common.partition_delete_routing import CASES, check_routing


@pytest.mark.unittest
@pytest.mark.parametrize("surface", ["sync", "async"])
@pytest.mark.parametrize("test_data", CASES)
def test_delete_all_items_by_partition_key_honors_excluded_locations(surface, test_data):
    """Client and request excluded locations choose the region that receives the delete."""
    check_routing(surface, test_data)
