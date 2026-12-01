# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check that the request settings the SDK prepares match the settings the compiled
extension expects.
"""
from dataclasses import fields
from types import SimpleNamespace

import pytest

from azure.cosmos._backend.request_settings import (
    RequestSettings, ItemSettings, QuerySettings, ResourceSettings,
    binding_settings_contract_error, _request_settings_schema,
)
from azure.cosmos._helpers._request_settings import OPTION_FIELDS


def test_every_normalized_option_targets_a_declared_field_rust():
    """Every request option maps to a field that exists in its settings group."""
    groups = {
        "": RequestSettings, "item": ItemSettings,
        "query": QuerySettings, "resource": ResourceSettings,
    }
    for option, (group, name) in OPTION_FIELDS.items():
        assert name in {field.name for field in fields(groups[group])}, option


def test_extension_settings_layout_matches_both_ways_rust():
    """The installed compiled extension expects exactly the same settings groups and
    fields as the SDK, including priority, no_response and timeout_seconds.
    """
    extension = pytest.importorskip("azure.cosmos._rust")
    assert binding_settings_contract_error(extension) is None
    schema = _request_settings_schema()
    assert {"priority", "no_response", "timeout_seconds"} <= set(schema["RequestSettings"])
    assert set(schema) == set(extension._request_settings_schema())


@pytest.mark.parametrize("extra", [False, True])
def test_a_one_sided_field_change_reports_incompatible_settings_rust(extra):
    """Adding or removing a field on only one side produces a package compatibility error."""
    schema = _request_settings_schema()
    schema["RequestSettings"] = (
        schema["RequestSettings"] + ("unknown_future_field",)
        if extra else tuple(name for name in schema["RequestSettings"] if name != "no_response")
    )
    assert binding_settings_contract_error(SimpleNamespace(_request_settings_schema=lambda: schema)) == (
        "The installed azure-cosmos package could not verify support for request settings. "
        "Reinstall the package and try again."
    )


def test_old_extensions_fail_explicitly_when_checked_rust():
    """Missing settings information produces the same error as mismatched settings."""
    assert binding_settings_contract_error(SimpleNamespace()) == (
        "The installed azure-cosmos package could not verify support for request settings. "
        "Reinstall the package and try again."
    )
