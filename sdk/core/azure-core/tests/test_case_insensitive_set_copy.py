# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

import copy

from azure.core.pipeline.policies import HttpLoggingPolicy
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


def test_copy_method_keeps_builtin_set_filtering():
    original = CaseInsensitiveSet(["One", "Two"])
    clone = original.copy()
    assert type(clone) is set
    clone.difference_update({"One"})
    assert "One" not in clone
    assert clone == {"Two"}
    assert "one" in original


def test_shallow_copy_keeps_case_insensitive_lookup():
    original = CaseInsensitiveSet(["One"])
    clone = copy.copy(original)
    original.clear()
    assert "ONE" in clone
    assert set(clone) == {"One"}


def test_logging_policy_redacts_after_filtering_copied_allowlist():
    original = HttpLoggingPolicy()
    filtered = HttpLoggingPolicy()
    filtered.allowed_header_names = original.allowed_header_names.copy()
    filtered.allowed_header_names.difference_update({"User-Agent"})

    assert filtered._redact_header("user-agent", "sample-value") == filtered.REDACTED_PLACEHOLDER
    assert filtered._redact_header("content-type", "text/plain") == "text/plain"
    assert original._redact_header("user-agent", "sample-value") == "sample-value"
