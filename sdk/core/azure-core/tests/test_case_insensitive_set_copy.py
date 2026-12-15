# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

import copy

from azure.core.utils._utils import CaseInsensitiveSet


def test_shallow_copy_add_is_isolated():
    original = CaseInsensitiveSet(["One"])
    clone = copy.copy(original)
    clone.add("Two")
    assert "two" in clone
    assert "two" not in original
    original.add("TWO")
    assert set(original) == {"One", "TWO"}


def test_shallow_copy_removal_is_isolated():
    original = CaseInsensitiveSet(["One"])
    clone = copy.copy(original)
    clone.discard("ONE")
    assert not clone
    assert "one" in original


def test_copy_method_preserves_case_insensitive_lookup():
    original = CaseInsensitiveSet(["One"])
    clone = original.copy()
    assert "ONE" in clone
    assert set(clone) == {"One"}
    original.clear()
    assert "one" in clone
