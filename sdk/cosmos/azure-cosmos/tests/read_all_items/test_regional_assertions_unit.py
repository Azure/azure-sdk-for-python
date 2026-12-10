# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Regional tests must fail rather than accept missing or wrong routing evidence."""

import pytest

from azure.cosmos import _rust
from _item_routing import assert_regions, record_item_regions


def _record(monkeypatch, request_count, regions):
    diagnostics = {
        "error": None,
        "request_count": request_count,
        "attempts": [{"region": region} for region in regions],
    }
    monkeypatch.setattr(_rust, "read_item", lambda *args, **kwargs: ((200, 0, {}, b"{}"), diagnostics))
    with record_item_regions("read_item") as recorded:
        _rust.read_item()
    return recorded


@pytest.mark.parametrize("regions", [[], [None], ["West US"], ["East US", "West US"]])
def test_regional_verification_rejects_missing_or_excluded_attempts(monkeypatch, regions):
    with pytest.raises(AssertionError):
        assert_regions(_record(monkeypatch, len(regions), regions), ["East US"])


def test_regional_verification_accepts_actual_regions_with_normalized_names(monkeypatch):
    assert_regions(_record(monkeypatch, 2, ["East US", "eastus"]), ["East US"])


def test_regional_verification_rejects_truncated_attempts(monkeypatch):
    with pytest.raises(AssertionError, match="Missing driver attempts"):
        _record(monkeypatch, 2, ["East US"])
