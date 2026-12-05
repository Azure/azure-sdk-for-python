// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Checks whether one feed range is fully inside another.
//!
//! It uses only local data and sends no request to the service backend. The
//! ends of each range are compared as given, together with their inclusive
//! flags. They are not first converted to exclusive ends, because that gives
//! wrong answers at the highest value (`FF`) and for keys of different lengths.
//!
//! When a range starts and ends at the same value, its end flag is ignored. If
//! the start is included, the range holds that one value; if not, it is empty.

use serde::Deserialize;

use azure_data_cosmos_driver::models::EffectivePartitionKey;

/// The request body: the parent and child feed ranges.
#[derive(Deserialize)]
struct IsFeedRangeSubsetBody {
    parent: FeedRangeJson,
    child: FeedRangeJson,
}

/// One feed range. Its ends are stored under `Range`.
#[derive(Deserialize)]
struct FeedRangeJson {
    #[serde(rename = "Range")]
    range: RangeJson,
}

/// The two ends of a range, and whether each end is part of the range.
#[derive(Deserialize)]
struct RangeJson {
    min: String,
    max: String,
    #[serde(rename = "isMinInclusive")]
    is_min_inclusive: bool,
    #[serde(rename = "isMaxInclusive")]
    is_max_inclusive: bool,
}

/// Reads the two ends of a range and checks that the minimum is not greater
/// than the maximum.
fn parse_feed_range_bounds(
    range: &RangeJson,
) -> Result<(EffectivePartitionKey, EffectivePartitionKey), String> {
    let min = EffectivePartitionKey::try_from(range.min.as_str())
        .map_err(|e| format!("The feed range minimum is not valid: {e}"))?;
    let max = EffectivePartitionKey::try_from(range.max.as_str())
        .map_err(|e| format!("The feed range maximum is not valid: {e}"))?;
    if min > max {
        return Err("The feed range minimum must not be greater than its maximum.".to_string());
    }
    Ok((min, max))
}

/// Returns true when the child feed range is fully inside the parent.
///
/// A range is empty when it starts and ends at the same value and excludes
/// that value.
///
/// 1. An empty child is inside any range.
/// 2. An empty parent holds nothing, so a child that is not empty is not inside it.
/// 3. Otherwise the child must start at or after the parent's start, and end at
///    or before the parent's end. When both share an end, it counts only if the
///    parent includes that end or the child excludes it. A range that holds one
///    value includes its end, whatever its end flag says.
pub(crate) fn compute_is_feed_range_subset(body_bytes: &[u8]) -> Result<bool, String> {
    let parsed: IsFeedRangeSubsetBody = serde_json::from_slice(body_bytes).map_err(|e| {
        format!("The feed ranges passed to is_feed_range_subset are not valid: {e}")
    })?;
    let parent = parsed.parent.range;
    let child = parsed.child.range;
    let (parent_min, parent_max) = parse_feed_range_bounds(&parent)?;
    let (child_min, child_max) = parse_feed_range_bounds(&child)?;
    let child_equal = child_min == child_max;
    let parent_equal = parent_min == parent_max;
    if child_equal && !child.is_min_inclusive {
        return Ok(true);
    }
    if parent_equal && !parent.is_min_inclusive {
        return Ok(false);
    }
    // [key, key) and [key, key] both hold the single value key.
    let child_includes_max = child_equal || child.is_max_inclusive;
    let parent_includes_max = parent_equal || parent.is_max_inclusive;
    let starts_inside = child_min > parent_min
        || (child_min == parent_min && (!child.is_min_inclusive || parent.is_min_inclusive));
    let ends_inside = child_max < parent_max
        || (child_max == parent_max && (!child_includes_max || parent_includes_max));
    Ok(starts_inside && ends_inside)
}

#[cfg(test)]
mod tests {
    use super::compute_is_feed_range_subset;

    fn subset_body(parent: &str, child: &str) -> String {
        format!(r#"{{"parent":{parent},"child":{child}}}"#)
    }

    fn range_json(min: &str, max: &str, min_inc: bool, max_inc: bool) -> String {
        format!(
            r#"{{"Range":{{"min":"{min}","max":"{max}","isMinInclusive":{min_inc},"isMaxInclusive":{max_inc}}}}}"#
        )
    }

    #[test]
    fn subset_true_when_child_inside_parent() {
        let body = subset_body(
            &range_json("", "FF", true, false),
            &range_json("3F", "7F", true, false),
        );
        assert!(compute_is_feed_range_subset(body.as_bytes()).unwrap());
    }

    #[test]
    fn subset_false_when_child_wider_than_parent() {
        let body = subset_body(
            &range_json("3F", "7F", true, false),
            &range_json("", "FF", true, false),
        );
        assert!(!compute_is_feed_range_subset(body.as_bytes()).unwrap());
    }

    #[test]
    fn subset_respects_excluded_lower_endpoint() {
        let body = subset_body(
            &range_json("3F", "7F", false, true),
            &range_json("3F", "7F", true, false),
        );
        assert!(!compute_is_feed_range_subset(body.as_bytes()).unwrap());
    }

    #[test]
    fn subset_preserves_inclusive_ff_without_wraparound() {
        for max in ["FF", "FFFF"] {
            let parent = range_json("80", max, true, true);
            for child in [
                parent.clone(),
                range_json("80", "90", true, false),
                range_json(max, max, true, true),
            ] {
                let body = subset_body(&parent, &child);
                assert!(compute_is_feed_range_subset(body.as_bytes()).unwrap());
            }
        }
    }

    #[test]
    fn subset_checks_shared_endpoint_flags() {
        for parent_min in [false, true] {
            for parent_max in [false, true] {
                for child_min in [false, true] {
                    for child_max in [false, true] {
                        let body = subset_body(
                            &range_json("00", "FF", parent_min, parent_max),
                            &range_json("00", "FF", child_min, child_max),
                        );
                        assert_eq!(
                            compute_is_feed_range_subset(body.as_bytes()).unwrap(),
                            (!child_min || parent_min) && (!child_max || parent_max),
                            "{body}"
                        );
                    }
                }
            }
        }
    }

    #[test]
    fn subset_does_not_expand_variable_width_boundaries() {
        let body = subset_body(
            &range_json("40", "80", true, true),
            &range_json("80", "8001", true, false),
        );
        assert!(!compute_is_feed_range_subset(body.as_bytes()).unwrap());
    }

    #[test]
    fn subset_uses_driver_ordering_for_zero_padded_endpoints() {
        let body = subset_body(
            &range_json("8000", "9000", true, true),
            &range_json("80", "90", true, true),
        );
        assert!(compute_is_feed_range_subset(body.as_bytes()).unwrap());
    }

    #[test]
    fn subset_distinguishes_empty_ranges_from_points() {
        let empty = range_json("80", "8000", false, true);
        let point = range_json("80", "80", true, true);
        let driver_point = range_json("80", "8000", true, false);
        let outside = range_json("90", "A0", true, false);
        assert!(compute_is_feed_range_subset(subset_body(&outside, &empty).as_bytes()).unwrap());
        assert!(!compute_is_feed_range_subset(subset_body(&empty, &point).as_bytes()).unwrap());
        assert!(!compute_is_feed_range_subset(subset_body(&outside, &point).as_bytes()).unwrap());
        assert!(compute_is_feed_range_subset(subset_body(&point, &point).as_bytes()).unwrap());
        assert!(
            compute_is_feed_range_subset(subset_body(&driver_point, &point).as_bytes()).unwrap()
        );
        assert!(
            compute_is_feed_range_subset(subset_body(&point, &driver_point).as_bytes()).unwrap()
        );
        assert!(
            !compute_is_feed_range_subset(subset_body(&outside, &driver_point).as_bytes()).unwrap()
        );
    }

    #[test]
    fn subset_accepts_lowercase_hex_bounds() {
        // Hex decoding accepts lowercase bounds without uppercasing the input.
        let body = subset_body(
            &range_json("", "ff", true, false),
            &range_json("3f", "7f", true, false),
        );
        assert!(compute_is_feed_range_subset(body.as_bytes()).unwrap());
    }

    #[test]
    fn subset_rejects_inverted_range() {
        let body = subset_body(
            &range_json("7F", "3F", true, false),
            &range_json("3F", "7F", true, false),
        );
        assert!(compute_is_feed_range_subset(body.as_bytes()).is_err());
    }

    #[test]
    fn subset_rejects_invalid_hex_bounds() {
        for (min, max) in [("3", "7F"), ("GG", "7F"), ("3F", "7"), ("3F", "GG")] {
            let body = subset_body(
                &range_json("", "FF", true, false),
                &range_json(min, max, true, false),
            );
            assert!(compute_is_feed_range_subset(body.as_bytes()).is_err());
        }
    }

    #[test]
    fn subset_rejects_malformed_body() {
        // Not JSON at all.
        assert!(compute_is_feed_range_subset(b"not json").is_err());
        // Missing the "child" feed range.
        let body = format!(r#"{{"parent":{}}}"#, range_json("", "FF", true, false));
        assert!(compute_is_feed_range_subset(body.as_bytes()).is_err());
        // Missing the "Range" object.
        assert!(compute_is_feed_range_subset(br#"{"parent":{},"child":{}}"#).is_err());
    }
}
