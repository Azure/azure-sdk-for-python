# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check when a test may skip because partition-key deletion is disabled."""

import pytest

from azure.cosmos.exceptions import CosmosHttpResponseError
from common.partition_delete import partition_delete_enabled


@pytest.mark.unittest
@pytest.mark.parametrize("required", [False, True])
def test_disabled_partition_delete_only_skips_on_optional_accounts(monkeypatch, required):
    if required:
        monkeypatch.setenv("COSMOS_REQUIRE_PARTITION_DELETE", "true")
    else:
        monkeypatch.delenv("COSMOS_REQUIRE_PARTITION_DELETE", raising=False)
    with pytest.raises(CosmosHttpResponseError if required else pytest.skip.Exception):
        with partition_delete_enabled():
            raise CosmosHttpResponseError(status_code=400, message="Partition key delete feature is disabled.")


@pytest.mark.unittest
def test_other_partition_delete_errors_are_not_skipped(monkeypatch):
    monkeypatch.delenv("COSMOS_REQUIRE_PARTITION_DELETE", raising=False)
    with pytest.raises(CosmosHttpResponseError, match="Invalid partition key"):
        with partition_delete_enabled():
            raise CosmosHttpResponseError(status_code=400, message="Invalid partition key")
