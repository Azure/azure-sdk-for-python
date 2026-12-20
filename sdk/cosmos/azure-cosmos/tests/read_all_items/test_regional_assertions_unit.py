# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Regional tests must fail rather than accept missing or wrong routing evidence."""

import pytest

from azure.cosmos import _rust
from _item_routing import assert_regions, record_item_regions


def _record(monkeypatch, diagnostics):
    monkeypatch.setattr(_rust, "read_item", lambda *args, **kwargs: (200, 0, {}, b"{}", diagnostics))
    with record_item_regions("read_item") as recorded:
        _rust.read_item()
    return recorded


@pytest.mark.parametrize("regions", ["West US", "East US,West US"])
def test_regional_verification_rejects_other_regions(monkeypatch, regions):
    with pytest.raises(AssertionError):
        assert_regions(_record(monkeypatch, f"status=200 regions=[{regions}]"), ["East US"])


def test_regional_verification_accepts_actual_regions_with_normalized_names(monkeypatch):
    assert_regions(_record(monkeypatch, "status=200 regions=[East US,eastus]"), ["East US"])


@pytest.mark.parametrize("diagnostics", [None, "status=200", "status=200 regions=[]"])
def test_regional_verification_rejects_missing_regions(monkeypatch, diagnostics):
    with pytest.raises(AssertionError):
        _record(monkeypatch, diagnostics)
