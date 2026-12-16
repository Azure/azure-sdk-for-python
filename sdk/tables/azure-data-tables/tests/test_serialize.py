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
