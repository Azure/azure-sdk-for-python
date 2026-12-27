# The MIT License (MIT)
# Copyright (c) 2014 Microsoft Corporation

# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:

# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.

# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

"""Combine session tokens from overlapping feed ranges without contacting the service.

Each token segment is "<partition range ID>:<value>". The value has one of two forms:

* A simple token is one number, for example "0:54".
* A vector token is "<version>#<global LSN>#<region>=<LSN>...", for example "0:1#54#3=50".

The global LSN is the number that shows how far the partition has progressed.
"""
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Tuple, Any, Union

from azure.cosmos._routing.routing_range import Range
from azure.cosmos._vector_session_token import VectorSessionToken
from ._change_feed.feed_range_internal import FeedRangeInternalEpk

# pylint: disable=protected-access


_MAX_SIMPLE_LSN = 2**64 - 1


@dataclass(frozen=True)
class _SimpleSessionToken:
    """A simple token value: its number and the text as supplied."""

    global_lsn: int
    session_token: str


_SessionTokenValue = Union[_SimpleSessionToken, VectorSessionToken]


def _has_higher_range_progress(left: _SessionTokenValue, right: _SessionTokenValue) -> bool:
    # A vector token counts as newer than a simple token. Between two tokens
    # of the same kind, the larger global LSN is newer.
    return (isinstance(left, VectorSessionToken), left.global_lsn) > (
        isinstance(right, VectorSessionToken), right.global_lsn
    )


def _merge_token_values(left: _SessionTokenValue, right: _SessionTokenValue) -> _SessionTokenValue:
    """Combine two token values for the same partition.

    Two simple tokens keep the larger number. A simple and a vector token keep the
    vector token. Two vector tokens combine global and regional progress.

    :param left: First token value.
    :type left: _SimpleSessionToken or VectorSessionToken
    :param right: Second token value.
    :type right: _SimpleSessionToken or VectorSessionToken
    :return: The combined token value.
    :rtype: _SimpleSessionToken or VectorSessionToken
    """
    if isinstance(left, _SimpleSessionToken):
        if isinstance(right, VectorSessionToken) or right.global_lsn > left.global_lsn:
            return right
        return left
    if isinstance(right, _SimpleSessionToken):
        return left
    if left.version == right.version and left.local_lsn_by_region.keys() != right.local_lsn_by_region.keys():
        raise ValueError("Cannot combine session tokens of the same version with different region IDs.")
    return left.merge(right)


# ex inputs and outputs:
# 1. "1:1#51", "1:1#55" -> "1:1#55"
# 2. "0:1#57", "1:1#52" -> "0:1#57"
# 3. "1:1#57#3=54", "2:1#52#3=51" -> "1:1#57#3=54"
# 4. "1:1#57#3=54", "1:1#58#3=53" -> "1:1#58#3=54"
def merge_session_tokens_with_same_range(session_token1: str, session_token2: str) -> str:
    pk_range_id1, token_value1 = parse_session_token(session_token1)
    pk_range_id2, token_value2 = parse_session_token(session_token2)
    pk_range_id = pk_range_id1
    # After a partition merge, the same feed range can carry different partition
    # range IDs. When the IDs differ, keep the ID from the token with more progress.
    if pk_range_id1 != pk_range_id2:
        pk_range_id = pk_range_id1 \
            if _has_higher_range_progress(token_value1, token_value2) else pk_range_id2
    token_value = _merge_token_values(token_value1, token_value2)
    return pk_range_id + ":" +  token_value.session_token

def is_compound_session_token(session_token: str) -> bool:
    return "," in session_token

def parse_session_token(session_token: str) -> Tuple[str, _SessionTokenValue]:
    """Split one token segment into its partition range ID and token value.

    :param str session_token: One segment, such as "0:54" or "0:1#54".
    :return: The partition range ID and the parsed token value.
    :rtype: tuple[str, _SimpleSessionToken or VectorSessionToken]
    :raises TypeError: session_token is not a string.
    :raises ValueError: The segment has no partition range ID or its value is not a simple or vector token.
    """
    if not isinstance(session_token, str):
        raise TypeError("A session token must be a string.")
    tokens = session_token.split(":")
    if len(tokens) != 2 or not tokens[0]:
        raise ValueError("A session token segment must contain a partition range ID and one ':' separator.")
    value = tokens[1]
    # A simple token value must fit in an unsigned 64-bit number. Leading zeros are
    # removed before the length check so very long input is not converted.
    if value and value.isascii() and value.isdecimal():
        digits = value.lstrip("0") or "0"
        if len(digits) <= 20:
            lsn = int(digits)
            if lsn <= _MAX_SIMPLE_LSN:
                return tokens[0], _SimpleSessionToken(lsn, value)
    token_value = VectorSessionToken.create(value)
    if token_value is None:
        raise ValueError("The session token does not contain a supported simple or vector token value.")
    return tokens[0], token_value

def split_compound_session_tokens(compound_session_tokens: list[Tuple[Range, str]]) -> list[str]:
    return [segment for _, session_token in compound_session_tokens for segment in session_token.split(",")]

# ex inputs:
# ["1:1#51", "1:1#55", "1:1#57", "2:1#42", "2:1#45", "2:1#47"] -> ["1:1#57", "2:1#47"]
def merge_session_tokens_for_same_partition(session_tokens: list[str]) -> list[str]:
    pk_session_tokens: dict[str, list[str]] = {}
    for session_token in session_tokens:
        pk_range_id, _ = parse_session_token(session_token)
        if pk_range_id in pk_session_tokens:
            pk_session_tokens[pk_range_id].append(session_token)
        else:
            pk_session_tokens[pk_range_id] = [session_token]

    processed_session_tokens = []
    for session_tokens_same_pk in pk_session_tokens.values():
        pk_range_id, token_value = parse_session_token(session_tokens_same_pk[0])
        for session_token in session_tokens_same_pk[1:]:
            _, token_value_1 = parse_session_token(session_token)
            token_value = _merge_token_values(token_value, token_value_1)
        processed_session_tokens.append(pk_range_id + ":" + token_value.session_token)

    return processed_session_tokens

# ex inputs:
# merge scenario
# 1. [(("AA", "BB"), "1:1#51"), (("BB", "DD"), "2:1#51"), (("AA", "DD"), "3:1#55")] ->
# [("AA", "DD"), "3:1#55"]
# split scenario
# 2. [(("AA", "BB"), "1:1#57"), (("BB", "DD"), "2:1#58"), (("AA", "DD"), "0:1#55")] ->
# [("AA", "DD"), "1:1#57,2:1#58"]
# 3. [(("AA", "BB"), "4:1#57"), (("BB", "DD"), "1:1#52"), (("AA", "DD"), "3:1#55")] ->
# [("AA", "DD"), "4:1#57,1:1#52,3:1#55"]
# Compare a containing range with its smaller ranges using the supplied tokens.
# A comma-separated token is retained for the final per-partition merge.
# The list passed in is sorted and emptied; the result is a new list.
def merge_ranges_with_subsets(overlapping_ranges: list[Tuple[Range, str]]) -> list[Tuple[Range, str]]:
    # A containing range must precede its subsets, including when their minimum
    # bounds match. Otherwise a child is removed before its parent can find it.
    overlapping_ranges.sort(key=lambda pair: pair[0].max, reverse=True)
    overlapping_ranges.sort(key=lambda pair: pair[0].min)
    processed_ranges = []
    while len(overlapping_ranges) != 0: # pylint: disable=too-many-nested-blocks
        feed_range_cmp, session_token_cmp = overlapping_ranges[0]
        # compound session tokens are not considered for merging
        if is_compound_session_token(session_token_cmp):
            processed_ranges.append(overlapping_ranges.pop(0))
            continue
        _, token_value_cmp = parse_session_token(session_token_cmp)
        subsets = []
        # finding the subset feed ranges of the current feed range
        for j in range(1, len(overlapping_ranges)):
            feed_range = overlapping_ranges[j][0]
            if not is_compound_session_token(overlapping_ranges[j][1]) and \
                    feed_range.is_subset(feed_range_cmp):
                subsets.append(overlapping_ranges[j] + (j,))

        # go through subsets to see if can create current feed range from the subsets
        not_found = True
        j = 0
        while not_found and j < len(subsets):
            merged_range = subsets[j][0]
            session_tokens = [subsets[j][1]]
            merged_indices = [subsets[j][2]]
            if len(subsets) == 1:
                _, token_value = parse_session_token(session_tokens[0])
                if _has_higher_range_progress(token_value_cmp, token_value):
                    overlapping_ranges.remove(overlapping_ranges[merged_indices[0]])
            else:
                for k, subset in enumerate(subsets):
                    if j == k:
                        continue
                    if merged_range.can_merge(subset[0]):
                        merged_range = merged_range.merge(subset[0])
                        session_tokens.append(subset[1])
                        merged_indices.append(subset[2])
                    if feed_range_cmp == merged_range:
                        # if feed range can be created from the subsets
                        # take the subsets if their global lsn is larger
                        # else take the current feed range
                        children_more_updated = True
                        parent_more_updated = True
                        for session_token in session_tokens:
                            _, token_value = parse_session_token(session_token)
                            if _has_higher_range_progress(token_value_cmp, token_value):
                                children_more_updated = False
                            else:
                                parent_more_updated = False
                        feed_ranges_to_remove = [overlapping_ranges[i] for i in merged_indices]
                        for feed_range_to_remove in feed_ranges_to_remove:
                            overlapping_ranges.remove(feed_range_to_remove)
                        if children_more_updated:
                            overlapping_ranges.append((merged_range, ','.join(map(str, session_tokens))))
                            overlapping_ranges.remove(overlapping_ranges[0])
                        elif not parent_more_updated and not children_more_updated:
                            session_tokens.append(session_token_cmp)
                            overlapping_ranges.append((merged_range, ','.join(map(str, session_tokens))))
                        not_found = False
                        break

            j += 1

        processed_ranges.append(overlapping_ranges.pop(0))
    return processed_ranges

def _normalize_feed_range(feed_range: dict[str, Any], name: str) -> Range:
    if not isinstance(feed_range, dict):
        raise TypeError(f"{name} must be a feed-range dictionary returned by the SDK.")
    if "Range" not in feed_range:
        raise ValueError(f"{name} must contain a Range dictionary.")
    bounds = feed_range["Range"]
    if not isinstance(bounds, dict):
        raise TypeError(f"{name} 'Range' must be a dictionary.")
    if any(key not in bounds for key in ("min", "max", "isMinInclusive", "isMaxInclusive")):
        raise ValueError(f"{name} must contain range bounds and inclusion flags in the SDK-returned format.")
    if not all(isinstance(bounds.get(key), str) for key in ("min", "max")):
        raise TypeError(f"{name} must contain string range bounds.")
    if not all(isinstance(bounds.get(key), bool) for key in ("isMinInclusive", "isMaxInclusive")):
        raise TypeError(f"{name} must contain boolean range inclusivity values.")
    if bounds["min"].upper() > bounds["max"].upper():
        raise ValueError(f"{name} has a minimum greater than its maximum.")
    return FeedRangeInternalEpk.from_json(feed_range).get_normalized_range()


def get_latest_session_token(feed_ranges_to_session_tokens: list[Tuple[dict[str, Any], str]],
                             target_feed_range: dict[str, Any]) -> str:
    """Combine the supplied tokens for ranges that overlap the target without changing client state.

    :param feed_ranges_to_session_tokens: SDK feed-range dictionaries paired with observed session tokens.
    :type feed_ranges_to_session_tokens: list[tuple[dict[str, Any], str]]
    :param target_feed_range: SDK feed range whose overlapping observations should be merged.
    :type target_feed_range: dict[str, Any]
    :return: Merged session token for overlapping ranges, possibly containing comma-separated partitions.
    :rtype: str
    :raises TypeError: An argument or pair has the wrong type.
    :raises ValueError: A pair does not contain two values, a range or overlapping token
        is malformed, no range overlaps the target, or vector tokens of the same version have different region IDs.
    """
    target_feed_range_normalized = _normalize_feed_range(target_feed_range, "target_feed_range")
    if isinstance(feed_ranges_to_session_tokens, (str, bytes, dict)) or not isinstance(
        feed_ranges_to_session_tokens, Iterable
    ):
        raise TypeError("feed_ranges_to_session_tokens must contain feed-range and session-token pairs.")
    overlapping_ranges = []
    for pair in feed_ranges_to_session_tokens:
        if not isinstance(pair, (tuple, list)):
            raise TypeError("Each feed_ranges_to_session_tokens entry must be a pair.")
        if len(pair) != 2:
            raise ValueError("Each feed_ranges_to_session_tokens entry must contain exactly two values.")
        feed_range = _normalize_feed_range(pair[0], "feed_ranges_to_session_tokens entry")
        # Only tokens for ranges that overlap the target are checked and used.
        if Range.overlaps(target_feed_range_normalized, feed_range):
            session_token = pair[1]
            if not isinstance(session_token, str):
                raise TypeError("A session token must be a string.")
            for segment in session_token.split(","):
                parse_session_token(segment)
            overlapping_ranges.append((feed_range, session_token))

    if len(overlapping_ranges) == 0:
        raise ValueError('There were no overlapping feed ranges with the target.')

    # merge any session tokens that are the same exact feed range
    i = 0
    j = 1
    while i < len(overlapping_ranges) and j < len(overlapping_ranges):
        cur_feed_range = overlapping_ranges[i][0]
        session_token = overlapping_ranges[i][1]
        session_token_1 = overlapping_ranges[j][1]
        if (not is_compound_session_token(session_token) and
                not is_compound_session_token(session_token_1) and
                cur_feed_range == overlapping_ranges[j][0]):
            session_token = merge_session_tokens_with_same_range(session_token, session_token_1)
            feed_ranges_to_remove = [overlapping_ranges[i], overlapping_ranges[j]]
            for feed_range_to_remove in feed_ranges_to_remove:
                overlapping_ranges.remove(feed_range_to_remove)
            overlapping_ranges.append((cur_feed_range, session_token))
            i, j = 0, 1
        else:
            j += 1
            if j == len(overlapping_ranges):
                i += 1
                j = i + 1

    # checking for merging of feed ranges that can be created from other feed ranges
    processed_ranges = merge_ranges_with_subsets(overlapping_ranges)

    # break up session tokens that are compound
    remaining_session_tokens = split_compound_session_tokens(processed_ranges)

    if len(remaining_session_tokens) == 1:
        return remaining_session_tokens[0]
    # merge session tokens that have the same partition range ID
    remaining_session_tokens = merge_session_tokens_for_same_partition(remaining_session_tokens)

    return ",".join(remaining_session_tokens)
