# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check local token merging without constructing clients or accessing an account."""

import ast
import asyncio
import json
from contextlib import AsyncExitStack, ExitStack
from copy import deepcopy
from itertools import permutations
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from azure.core import MatchConditions
from azure.cosmos import ContainerProxy
from azure.cosmos._cosmos_responses import CosmosDict
from azure.cosmos.aio import ContainerProxy as AsyncContainerProxy
from azure.cosmos._routing.routing_range import Range
from azure.cosmos._session_token_helpers import get_latest_session_token, parse_session_token
from azure.cosmos.http_constants import HttpHeaders
from common.feed_ranges import create_feed_range_in_dict
from get_latest_session_token._fixtures import create_split_ranges


PACKAGE = Path(__file__).resolve().parents[2]


def _range(minimum="AA", maximum="DD"):
    return create_feed_range_in_dict(Range(minimum, maximum, True, False))


def _source_function(path, name, namespace=None):
    """Load a sample function without running its account setup."""
    module = ast.parse(path.read_text(encoding="utf-8-sig"))
    function = next(
        node for node in module.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name
    )
    scope = {} if namespace is None else namespace
    exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), "exec"), scope)
    return scope[name]


CASES = create_split_ranges()


def _call(async_client, pairs, target):
    proxy_type = AsyncContainerProxy if async_client else ContainerProxy
    # The container has no attributes, so any use of the client or the network fails.
    container = proxy_type.__new__(proxy_type)
    result = container.get_latest_session_token(pairs, target)
    if async_client:
        result = asyncio.run(result)
    return result


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("unrelated", ["1:10", "malformed"])
def test_zero_padded_boundary_does_not_include_adjacent_partition(async_client, unrelated):
    pairs = [(_range("40", "8000"), unrelated), (_range("80", "90"), "2:20")]
    target = _range("80", "90")
    before = deepcopy((pairs, target))
    assert _call(async_client, pairs, target) == "2:20"
    assert (pairs, target) == before


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("low, high", [("10", "10"), ("10", "1000"), ("1000", "10"), ("1000", "1000")])
def test_point_does_not_overlap_a_later_key_with_the_same_prefix(async_client, low, high):
    point = _range(low, high)
    later = _range("1001", "1002")
    for source, target in [(later, point), (point, later)]:
        with pytest.raises(ValueError, match="no overlapping"):
            _call(async_client, [(source, "1:20")], target)
    assert _call(async_client, [(_range("10", "1001"), "2:30"), (later, "1:20")], point) == "2:30"


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("upper_inclusive", [False, True])
@pytest.mark.parametrize("low,high,successor", [
    ("80", "8000", "8001"),
    ("8000", "80", "8001"),
    ("", "00", "01"),
    ("80", "80", "81"),
])
def test_padded_point_excludes_the_next_key(async_client, upper_inclusive, low, high, successor):
    point = _range(low, high)
    point["Range"]["isMaxInclusive"] = upper_inclusive
    pairs = [(point, "1:10"), (_range(successor, "90"), "malformed")]
    assert _call(async_client, pairs, point) == "1:10"
    assert _call(async_client, [(_range(low, successor), "1:10")], point) == "1:10"


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("lower,next_key", [("10", "11"), ("00FF", "0100"), ("", "00")])
def test_excluded_minimum_does_not_contribute_a_session_token(async_client, lower, next_key):
    target = _range(lower, "20")
    target["Range"]["isMinInclusive"] = False
    excluded = _range(lower, next_key)
    with pytest.raises(ValueError, match="no overlapping feed ranges"):
        _call(async_client, [(excluded, "0:-1#42")], target)
    assert _call(async_client, [(_range(next_key, "20"), "0:-1#43")], target) == "0:-1#43"


@pytest.mark.parametrize("lower,next_key", [("10", "11"), ("00FF", "0100"), ("", "00")])
def test_normalizing_an_excluded_minimum_advances_to_the_next_key(lower, next_key):
    assert Range(lower, "20", False, False).to_normalized_range() == Range(next_key, "20", True, False)


def test_empty_open_range_does_not_contribute_a_session_token():
    empty = _range("10", "10")
    empty["Range"]["isMinInclusive"] = False
    with pytest.raises(ValueError, match="no overlapping feed ranges"):
        get_latest_session_token([(empty, "0:-1#42")], _range("00", "20"))


@pytest.mark.parametrize("pairs,target,expected", CASES)
def test_split_merge_result_preserves_existing_cases_for_every_input_order(pairs, target, expected):
    original = [(_range(*bounds), token) for bounds, token in pairs]
    assert get_latest_session_token(original, _range(*target)) == expected
    for ordering in permutations(pairs):
        inputs = [(_range(*bounds), token) for bounds, token in ordering]
        before = deepcopy(inputs)
        result = get_latest_session_token(inputs, _range(*target))
        assert sorted(result.split(",")) == sorted(expected.split(","))
        assert inputs == before


@pytest.mark.parametrize("async_client", [False, True])
def test_nested_split_keeps_only_fully_updated_ranges(async_client):
    target = _range("00", "FF")
    pairs = [
        (target, "0:10"),
        (_range("00", "80"), "1:20"),
        (_range("80", "FF"), "2:21"),
        (_range("00", "40"), "3:30"),
        (_range("40", "80"), "4:31"),
    ]
    for ordering in permutations(pairs):
        result = _call(async_client, list(ordering), target)
        assert sorted(result.split(",")) == ["2:21", "3:30", "4:31"]

    partial = _call(async_client, pairs[:-1], target)
    assert sorted(partial.split(",")) == ["1:20", "2:21", "3:30"]


@pytest.mark.parametrize("async_client", [False, True])
def test_each_split_parent_is_replaced_by_its_own_children(async_client):
    pairs = [
        (_range("00", "40"), "0:10"),
        (_range("40", "80"), "1:10"),
        (_range("00", "20"), "2:20"),
        (_range("20", "40"), "3:20"),
        (_range("40", "60"), "4:20"),
        (_range("60", "80"), "5:20"),
    ]
    target = _range("00", "80")
    for ordering in permutations(pairs):
        assert _call(async_client, list(ordering), target) == "2:20,3:20,4:20,5:20"


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("pairs,target,expected", CASES)
def test_both_public_clients_merge_locally_without_connection_state(async_client, pairs, target, expected):
    inputs = [(_range(*bounds), token) for bounds, token in reversed(pairs)]
    before = deepcopy(inputs)
    actual = _call(async_client, inputs, _range(*target))
    assert sorted(actual.split(",")) == sorted(expected.split(","))
    assert inputs == before


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("token", [
    "", "missing-colon", ":1#2", "0:bad", "0:1#2:ignored",
    "0:1#2,", ",0:1#2", "0:1#2,,1:1#3", "0:1#2#bad",
    "0:-1", "0:54.5", "0: 54", "0:54 ", "0:５４", "0:18446744073709551616", "0:" + "9" * 5000,
])
def test_overlapping_malformed_or_unsupported_tokens_fail_explicitly(async_client, token):
    with pytest.raises(ValueError, match="session token"):
        _call(async_client, [(_range(), token)], _range())


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("token", [None, 123, [], {}])
def test_non_string_tokens_raise_type_error(async_client, token):
    with pytest.raises(TypeError, match="session token"):
        _call(async_client, [(_range(), token)], _range())


@pytest.mark.parametrize("token", ["missing-colon", "0:bad", ":1#1", "0:1#2:ignored"])
def test_single_segment_parser_never_returns_an_invalid_vector(token):
    with pytest.raises(ValueError, match="session token"):
        parse_session_token(token)


@pytest.mark.parametrize("async_client", [False, True])
def test_non_overlapping_tokens_are_not_used_or_validated(async_client):
    pairs = [(_range("EE", "FF"), "unused"), (_range(), "0:1#54#3=50")]
    assert _call(async_client, pairs, _range()) == "0:1#54#3=50"


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("pairs", [[], [(_range("EE", "FF"), "0:1#1")]])
def test_no_overlap_remains_value_error(async_client, pairs):
    with pytest.raises(ValueError, match="There were no overlapping feed ranges with the target"):
        _call(async_client, pairs, _range())


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("pairs", [None, 5, "not pairs", {"Range": {}}])
def test_invalid_pair_collection_raises_type_error(async_client, pairs):
    with pytest.raises(TypeError, match="feed_ranges_to_session_tokens"):
        _call(async_client, pairs, _range())


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("entry", [None, "ab", (_range(),), (_range(), "0:1#2", "extra")])
def test_invalid_pair_entries_fail_explicitly(async_client, entry):
    with pytest.raises((TypeError, ValueError), match="feed_ranges_to_session_tokens"):
        _call(async_client, [entry], _range())


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("target,error", [
    ({}, ValueError), ({"Range": {}}, ValueError), ({"Range": "not an object"}, TypeError), ({"Range": None}, TypeError),
    ({"Range": {"min": 1, "max": "DD", "isMinInclusive": True, "isMaxInclusive": False}}, TypeError),
    ({"Range": {"min": "AA", "max": "DD", "isMinInclusive": "true", "isMaxInclusive": False}}, TypeError),
    ({"Range": {"min": "DD", "max": "AA", "isMinInclusive": True, "isMaxInclusive": False}}, ValueError),
    (_range("40", "800"), ValueError),
    (_range("40", "GG"), ValueError),
])
def test_invalid_range_contents_raise_value_error(async_client, target, error):
    """A target range whose Range, bound or flag has the wrong type raises TypeError.
    A target range that is missing parts or has reversed bounds raises ValueError.
    """
    with pytest.raises(error, match="target_feed_range"):
        _call(async_client, [(_range(), "0:1#1")], target)


@pytest.mark.parametrize("async_client", [False, True])
def test_merge_can_combine_values_instead_of_returning_one_input(async_client):
    inputs = [(_range(), "0:1#54#3=50"), (_range(), "0:1#51#3=52")]
    assert _call(async_client, inputs, _range()) == "0:1#54#3=52"


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("observations,expected", [
    ([(_range("AA", "BB"), "0:1#55#3=54")], "0:1#60#3=54"),
    ([(_range("AA", "BB"), "0:1#55#3=54"), (_range("BB", "DD"), "0:1#57#3=52")], "0:1#60#3=54"),
    ([(_range("AA", "BB"), "0:1#65#3=45"), (_range("BB", "DD"), "0:1#63#3=48")], "0:1#65#3=50"),
    ([(_range("AA", "BB"), "1:1#55#3=54")], "0:1#60#3=50"),
])
def test_nested_ranges_preserve_regional_progress_only_for_same_partition(async_client, observations, expected):
    pairs = [(_range(), "0:1#60#3=50"), *observations]
    for ordering in permutations(pairs):
        assert _call(async_client, list(ordering), _range()) == expected


@pytest.mark.parametrize("async_client", [False, True])
def test_same_range_selection_preserves_progress_for_a_retained_partition(async_client):
    pairs = [
        (_range(), "0:1#60#3=50"),
        (_range("AA", "BB"), "0:1#55#3=54"),
        (_range("AA00", "BB00"), "1:1#56#3=52"),
    ]
    for ordering in permutations(pairs):
        assert _call(async_client, list(ordering), _range()) == "0:1#60#3=54"


@pytest.mark.parametrize("async_client", [False, True])
def test_same_range_selection_cannot_hide_incompatible_regions(async_client):
    pairs = [
        (_range(), "0:1#60#3=50"),
        (_range("AA", "BB"), "0:1#55#4=54"),
        (_range("AA", "BB"), "1:1#56#4=52"),
    ]
    for ordering in permutations(pairs):
        with pytest.raises(ValueError, match="different region IDs"):
            _call(async_client, list(ordering), _range())


@pytest.mark.parametrize("async_client", [False, True])
def test_partial_target_coverage_does_not_require_observations_for_missing_ranges(async_client):
    assert _call(async_client, [(_range("AA", "BB"), "0:1#2")], _range()) == "0:1#2"


@pytest.mark.parametrize("async_client", [False, True])
def test_closed_point_ranges_are_accepted_and_inputs_remain_unchanged(async_client):
    target = create_feed_range_in_dict(Range("AA", "AA", True, True))
    before = deepcopy(target)
    assert _call(async_client, [(target, "0:1#2")], target) == "0:1#2"
    assert target == before


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("value", [None, "AA", []])
def test_range_value_types_fail_explicitly(async_client, value):
    with pytest.raises(TypeError, match="target_feed_range"):
        _call(async_client, [(_range(), "0:1#2")], value)
    with pytest.raises(TypeError, match="feed_ranges_to_session_tokens"):
        _call(async_client, [(value, "0:1#2")], _range())


@pytest.mark.parametrize("async_client", [False, True])
def test_compound_tokens_merge_repeated_partition_segments(async_client):
    inputs = [(_range(), "0:1#51#3=52,1:1#53#3=50"), (_range(), "0:1#54#3=50")]
    result = _call(async_client, inputs, _range())
    assert sorted(result.split(",")) == ["0:1#54#3=52", "1:1#53#3=50"]


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("tokens,expected", [
    (["0:54"], "0:54"),
    (["0:0"], "0:0"),
    (["0:00054"], "0:00054"),
    (["0:18446744073709551615"], "0:18446744073709551615"),
    (["0:54", "0:60", "0:55"], "0:60"),
    (["0:9", "0:10"], "0:10"),
    (["0:54", "0:54"], "0:54"),
    (["0:54,1:30", "0:60,1:20"], "0:60,1:30"),
    (["0:1000", "0:1#5#3=2"], "0:1#5#3=2"),
    (["0:1000,1:30", "0:1#5#3=2,1:40"], "0:1#5#3=2,1:40"),
    (["0:1000", "1:1#5#3=2"], "1:1#5#3=2"),
])
def test_simple_and_mixed_tokens_merge_locally_for_every_input_order(async_client, tokens, expected):
    for ordering in permutations(tokens):
        inputs = [(_range(), token) for token in ordering]
        before = deepcopy(inputs)
        actual = _call(async_client, inputs, _range())
        assert sorted(actual.split(",")) == sorted(expected.split(","))
        assert inputs == before


@pytest.mark.parametrize("async_client", [False, True])
def test_simple_tokens_for_distinct_ranges_preserve_both_partitions(async_client):
    inputs = [(_range("AA", "BB"), "0:54"), (_range("BB", "DD"), "1:60")]
    assert _call(async_client, inputs, _range()) == "0:54,1:60"


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("pairs,target,expected", CASES)
def test_simple_tokens_preserve_existing_range_selection_cases(async_client, pairs, target, expected):
    def simple(token):
        return ",".join(
            segment.split(":")[0] + ":" + segment.split("#")[1]
            for segment in token.split(",")
        )

    for ordering in permutations(pairs):
        inputs = [(_range(*bounds), simple(token)) for bounds, token in ordering]
        before = deepcopy(inputs)
        actual = _call(async_client, inputs, _range(*target))
        assert sorted(actual.split(",")) == sorted(simple(expected).split(","))
        assert inputs == before


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("vector", [False, True])
@pytest.mark.parametrize("left_max,right_min,keep_parent", [
    ("40", "80", True),
    ("80", "80", False),
    ("80", "8000", False),
    ("90", "80", False),
])
def test_children_must_cover_parent_before_replacing_its_observation(
    async_client, vector, left_max, right_min, keep_parent
):
    value = "1#" if vector else ""
    parent, left, right = (f"{partition}:{value}{lsn}" for partition, lsn in [(0, 55), (3, 60), (2, 70)])
    pairs = [
        (_range("", "FF"), parent),
        (_range("", left_max), left),
        (_range(right_min, "FF"), right),
    ]
    expected = {left, right, parent} if keep_parent else {left, right}
    for ordering in permutations(pairs):
        inputs = list(ordering)
        before = deepcopy(inputs)
        actual = _call(async_client, inputs, _range("", "FF"))
        assert set(actual.split(",")) == expected
        assert inputs == before


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("parent,children,expected", [
    ("0:1000", ["1:1#5", "2:1#6"], {"1:1#5", "2:1#6"}),
    ("0:1#5", ["1:1000", "2:2000"], {"0:1#5"}),
])
def test_mixed_formats_in_complete_split_ranges_prefer_vector_tokens(async_client, parent, children, expected):
    pairs = [
        (_range("AA", "DD"), parent),
        (_range("AA", "BB"), children[0]),
        (_range("BB", "DD"), children[1]),
    ]
    for ordering in permutations(pairs):
        assert set(_call(async_client, list(ordering), _range()).split(",")) == expected


@pytest.mark.parametrize("left,right,expected", [
    (Range("AA", "BB", True, False), Range("DD", "FF", True, False), False),
    (Range("AA", "BB", True, False), Range("BB", "DD", True, False), True),
    (Range("AA", "BB", True, False), Range("BB", "DD", False, False), False),
    (Range("AA", "BB", True, True), Range("BB", "DD", False, False), True),
    (Range("AA", "DD", True, False), Range("BB", "FF", True, False), True),
])
def test_range_mergeability_requires_overlap_or_an_included_shared_boundary(left, right, expected):
    assert left.can_merge(right) is expected
    assert right.can_merge(left) is expected
    if not expected:
        with pytest.raises(ValueError, match="Ranges do not overlap"):
            left.merge(right)


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("setting,expected", [
    (None, {"1:2#50", "2:2#60"}),
    ("false", {"0:1#100"}),
])
def test_split_range_progress_respects_token_version(async_client, setting, expected, monkeypatch):
    name = "AZURE_COSMOS_SESSION_TOKEN_FALSE_PROGRESS_MERGE"
    if setting is None:
        monkeypatch.delenv(name, raising=False)
    else:
        monkeypatch.setenv(name, setting)
    pairs = [
        (_range(), "0:1#100"),
        (_range("AA", "BB"), "1:2#50"),
        (_range("BB", "DD"), "2:2#60"),
    ]
    for ordering in permutations(pairs):
        assert set(_call(async_client, list(ordering), _range()).split(",")) == expected


@pytest.mark.parametrize("async_client", [False, True])
def test_same_range_keeps_partition_id_from_newer_version(async_client, monkeypatch):
    monkeypatch.setenv("AZURE_COSMOS_SESSION_TOKEN_FALSE_PROGRESS_MERGE", "true")
    pairs = [(_range(), "0:1#100"), (_range(), "1:2#50")]
    for ordering in permutations(pairs):
        assert _call(async_client, list(ordering), _range()) == "1:2#50"


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("enabled,expected", [("true", "0:2#5#3=99"), ("false", "0:2#100#3=99")])
def test_existing_different_version_merge_setting_is_preserved(async_client, enabled, expected, monkeypatch):
    monkeypatch.setenv("AZURE_COSMOS_SESSION_TOKEN_FALSE_PROGRESS_MERGE", enabled)
    inputs = [(_range(), "0:1#100#3=99"), (_range(), "0:2#5#3=3")]
    assert _call(async_client, inputs, _range()) == expected


@pytest.mark.parametrize("async_client", [False, True])
@pytest.mark.parametrize("other_range", [_range(), _range("AA", "BB")])
@pytest.mark.parametrize("other_token", ["0:1#3#4=2", "0:1#3#3=1#4=2"])
def test_incompatible_same_version_regions_raise_value_error(async_client, other_range, other_token):
    inputs = [(_range(), "0:1#4#3=1"), (other_range, other_token)]
    with pytest.raises(ValueError) as caught:
        _call(async_client, inputs, _range())
    assert str(caught.value) == "Cannot combine session tokens of the same version with different region IDs."


@pytest.mark.parametrize("async_client", [False, True])
def test_sample_updates_the_target_cache_key_not_the_last_cached_range(async_client):
    proxy_type = AsyncContainerProxy if async_client else ContainerProxy
    proxy = proxy_type.__new__(proxy_type)
    target, other = _range("AA", "BB"), _range("CC", "DD")
    target_key, other_key = json.dumps(target), json.dumps(other)
    cache = {target_key: "0:1#1", other_key: "1:1#1"}
    response = CosmosDict({"_etag": "created-version"}, response_headers={HttpHeaders.SessionToken: "0:1#2"})
    create = (AsyncMock if async_client else Mock)(return_value=response)
    delete = AsyncMock() if async_client else Mock()
    container = SimpleNamespace(
        create_item=create, delete_item=delete, get_latest_session_token=proxy.get_latest_session_token,
    )
    sample = PACKAGE / "samples" / (
        "session_token_management_async.py" if async_client else "session_token_management.py"
    )
    function = _source_function(
        sample, "perform_create_item_with_cached_session_token",
        {"json": json, "HttpHeaders": HttpHeaders, "MatchConditions": MatchConditions},
    )
    item = {"id": "order-42", "pk": "customer-42"}

    async def run_async():
        async with AsyncExitStack() as cleanup:
            await function(cache, container, item, target, cleanup)

    if async_client:
        asyncio.run(run_async())
    else:
        with ExitStack() as cleanup:
            function(cache, container, item, target, cleanup)
    delete.assert_called_once_with(
        item="order-42", partition_key="customer-42", etag="created-version",
        match_condition=MatchConditions.IfNotModified,
    )
    assert cache == {target_key: "0:1#2", other_key: "1:1#1"}
