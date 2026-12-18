# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------
from azure.data.tables._serialize import _parameter_filter_substitution


def test_parameter_filter_substitution_in_parentheses():
    query_filter = _parameter_filter_substitution({"pk": "a'b", "rk": 1}, "(PartitionKey eq @pk) and ((RowKey eq @rk))")
    assert query_filter == "(PartitionKey eq 'a''b') and ((RowKey eq 1))"


def test_parameter_filter_substitution_repeated_spaces():
    query_filter = _parameter_filter_substitution({"pk": "a"}, "PartitionKey eq @pk  and RowKey ne ''")
    assert query_filter == "PartitionKey eq 'a'  and RowKey ne ''"


def test_parameter_filter_substitution_ignores_string_literals():
    parameters = {"pk": "a", "admin": "x"}
    for query_filter in (
        "Note eq 'contact (@admin) now'",
        "Note eq 'contact @admin now'",
        "Note eq 'it''s (@admin) now'",
        "Note eq 'a '' @admin '' b'",
    ):
        expected = "PartitionKey eq 'a' and " + query_filter
        assert _parameter_filter_substitution(parameters, "PartitionKey eq @pk and " + query_filter) == expected
    query_filter = _parameter_filter_substitution({"pk": "a"}, "Note eq 'contact (@admin) now' and PartitionKey eq @pk")
    assert query_filter == "Note eq 'contact (@admin) now' and PartitionKey eq 'a'"
