# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Offline checks that partition key paths are split into the right parts.

read_items uses this split to read the partition key value of each returned item,
so a wrong split would make it reject items that are correct.
"""
import json
import os

from azure.cosmos._base import ParsePaths


def test_baseline_paths_split_into_expected_parts():
    test_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    with open(os.path.join(test_dir, "BaselineTest.PathParser.json")) as json_file:
        entries = json.loads(json_file.read())
    assert entries
    for entry in entries:
        assert ParsePaths([entry["path"]]) == entry["parts"]


def test_quoted_path_with_escape_characters_keeps_them_in_one_part():
    expected = ["Ke \\ \\\" \\\' \\? \\a \\\b \\\f \\\n \\\r \\\t \\v y1", "*"]
    assert ParsePaths(["/\"Ke \\ \\\" \\\' \\? \\a \\\b \\\f \\\n \\\r \\\t \\v y1\"/*"]) == expected
    assert ParsePaths(["/'Ke \\ \\\" \\\' \\? \\a \\\b \\\f \\\n \\\r \\\t \\v y1'/*"]) == expected
