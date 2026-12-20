// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Feed-range operations: read all feed ranges of a container, work out the
//! feed range for one partition key, and check whether one feed range is
//! inside another.

use super::partition_key_input::BindingPartitionKey;
use std::sync::Arc;
use std::time::Duration;

use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyTuple;
use serde::Deserialize;

use azure_data_cosmos_driver::{
    driver::CosmosDriver,
    error::CosmosError,
    models::{FeedRange, PartitionKey, PartitionKeyDefinition, PartitionKeyKind},
};

use super::deadline::with_operation_timeout;
use super::driver_runner::{run_driver_operation_async, run_driver_operation_sync};
use super::request::parse_container_link;
use super::response::{
    tuple_from_feed_range_from_partition_key_result, tuple_from_partition_key_ranges_result,
};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
/// Describes which Python partition-key form produced the parsed key.
pub(super) enum FeedRangePartitionKeySource {
    /// A normal partition-key value.
    Standard,
    /// The typed marker for Python's internal empty partition key.
    EmptySentinel,
    /// A caller supplied an empty sequence as the partition key.
    ExplicitEmptySequence,
}

#[derive(Clone, Debug)]
/// A parsed partition key and the Python form that produced it.
pub(super) struct FeedRangePartitionKeyInput {
    pub(super) partition_key: PartitionKey,
    pub(super) source: FeedRangePartitionKeySource,
}

#[derive(Debug)]
/// Values returned to Python for a feed range.
pub(super) struct FeedRangeFromPartitionKeyPayload {
    pub(super) min: String,
    pub(super) max: String,
    pub(super) is_max_inclusive: bool,
}

#[derive(Debug)]
/// Errors from feed-range calculation. `Cosmos` is a service backend or driver
/// error, `Validation` becomes ValueError, and `Attribute` becomes AttributeError.
pub(super) enum FeedRangeFromPartitionKeyError {
    Cosmos(CosmosError),
    Validation(String),
    Attribute(String),
}

/// Body of a `read_feed_ranges` request.
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ReadFeedRangesBody {
    #[serde(rename = "forceRefresh", default)]
    force_refresh: bool,
}

/// Read the optional `forceRefresh` setting of `read_feed_ranges`. An empty
/// body means false.
pub(crate) fn parse_read_feed_ranges_force_refresh(body_bytes: &[u8]) -> PyResult<bool> {
    if body_bytes.is_empty() {
        return Ok(false);
    }
    let parsed: ReadFeedRangesBody = serde_json::from_slice(body_bytes).map_err(|e| {
        PyValueError::new_err(format!(
            "The read_feed_ranges request body must be a JSON object with an optional boolean forceRefresh: {e}"
        ))
    })?;
    Ok(parsed.force_refresh)
}

/// Handle the two special partition-key inputs. The empty marker gives the fixed
/// range ["", "00"). An explicit empty list is calculated normally for MultiHash
/// containers; for other containers it returns an `Attribute` error.
pub(super) fn special_partition_key_range(
    definition: &PartitionKeyDefinition,
    source: FeedRangePartitionKeySource,
) -> Result<Option<FeedRangeFromPartitionKeyPayload>, FeedRangeFromPartitionKeyError> {
    match source {
        FeedRangePartitionKeySource::Standard => Ok(None),
        FeedRangePartitionKeySource::EmptySentinel => Ok(Some(FeedRangeFromPartitionKeyPayload {
            min: String::new(),
            max: "00".to_string(),
            is_max_inclusive: false,
        })),
        FeedRangePartitionKeySource::ExplicitEmptySequence => {
            if definition.kind() == PartitionKeyKind::MultiHash {
                Ok(None)
            } else {
                Err(FeedRangeFromPartitionKeyError::Attribute(
                    "'int' object has no attribute 'upper'".to_string(),
                ))
            }
        }
    }
}

/// Read every partition-key range of one container. Used by
/// `ContainerProxy.read_feed_ranges`.
pub(crate) fn run_read_feed_ranges_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    container_link: &str,
    force_refresh: bool,
    operation_name: &str,
    timeout: Option<Duration>,
) -> PyResult<Bound<'py, PyTuple>> {
    let (database_name, container_name) = parse_container_link(container_link)?;
    run_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_operation_timeout(
                timeout,
                read_feed_ranges(driver, database_name, container_name, force_refresh),
            )
        },
        |py, result| tuple_from_partition_key_ranges_result(py, result?),
    )
}

/// Async form of `run_read_feed_ranges_operation`. Returns an awaitable that
/// gives the same result.
pub(crate) fn run_read_feed_ranges_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    container_link: &str,
    force_refresh: bool,
    operation_name: &str,
    timeout: Option<Duration>,
) -> PyResult<Bound<'py, PyAny>> {
    let (database_name, container_name) = parse_container_link(container_link)?;
    run_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_operation_timeout(
                timeout,
                read_feed_ranges(driver, database_name, container_name, force_refresh),
            )
        },
        |py, result| tuple_from_partition_key_ranges_result(py, result?),
    )
}

/// Work out the feed range that one partition key belongs to. Used by
/// `ContainerProxy.feed_range_from_partition_key`.
pub(crate) fn run_feed_range_from_partition_key_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    container_link: &str,
    partition_key_input: BindingPartitionKey,
    operation_name: &str,
    timeout: Option<Duration>,
) -> PyResult<Bound<'py, PyTuple>> {
    let (database_name, container_name) = parse_container_link(container_link)?;
    let partition_key_input = partition_key_input.into_feed_range_key()?;
    run_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_operation_timeout(
                timeout,
                compute_feed_range_for_partition_key(
                    driver,
                    database_name,
                    container_name,
                    partition_key_input,
                ),
            )
        },
        |py, result| tuple_from_feed_range_from_partition_key_result(py, result?),
    )
}

/// Async form of `run_feed_range_from_partition_key_operation`. Returns an
/// awaitable that gives the same result.
pub(crate) fn run_feed_range_from_partition_key_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    container_link: &str,
    partition_key_input: BindingPartitionKey,
    operation_name: &str,
    timeout: Option<Duration>,
) -> PyResult<Bound<'py, PyAny>> {
    let (database_name, container_name) = parse_container_link(container_link)?;
    let partition_key_input = partition_key_input.into_feed_range_key()?;
    run_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_operation_timeout(
                timeout,
                compute_feed_range_for_partition_key(
                    driver,
                    database_name,
                    container_name,
                    partition_key_input,
                ),
            )
        },
        |py, result| tuple_from_feed_range_from_partition_key_result(py, result?),
    )
}

/// Look up the container, then ask the driver for all of its partition-key
/// ranges. `force_refresh` is passed to the driver unchanged.
async fn read_feed_ranges(
    driver: Arc<CosmosDriver>,
    database_name: String,
    container_name: String,
    force_refresh: bool,
) -> Result<
    Option<Vec<azure_data_cosmos_driver::models::partition_key_range::PartitionKeyRange>>,
    CosmosError,
> {
    let container = driver
        .resolve_container(&database_name, &container_name, Default::default())
        .await?;
    driver
        .resolve_all_partition_key_ranges(&container, force_refresh)
        .await
}

/// Rejects a key with more values than the container has paths.
fn check_component_count(
    definition: &PartitionKeyDefinition,
    pk_len: usize,
) -> Result<(), FeedRangeFromPartitionKeyError> {
    let path_len = definition.paths().len();
    if pk_len > path_len {
        return Err(FeedRangeFromPartitionKeyError::Validation(format!(
            "{pk_len} partition key components provided. Expected at most {path_len} \
             components (the number of paths in the container's partition key)."
        )));
    }
    Ok(())
}

/// Look up the container, then work out the min and max of the range for the
/// partition key. A full key gives a single-value range that includes max. A
/// MultiHash prefix key gives a wider range that excludes max.
async fn compute_feed_range_for_partition_key(
    driver: Arc<CosmosDriver>,
    database_name: String,
    container_name: String,
    partition_key_input: FeedRangePartitionKeyInput,
) -> Result<FeedRangeFromPartitionKeyPayload, FeedRangeFromPartitionKeyError> {
    let mut container = driver
        .resolve_container(&database_name, &container_name, Default::default())
        .await
        .map_err(FeedRangeFromPartitionKeyError::Cosmos)?;
    let definition = container.partition_key_definition();
    if let Some(payload) = special_partition_key_range(definition, partition_key_input.source)? {
        return Ok(payload);
    }
    let partition_key = partition_key_input.partition_key;
    if partition_key.len() > definition.paths().len() {
        // A container recreated under the same name may have more key paths.
        if let Some(replacement) = driver
            .refresh_container_if_recreated(&container, Default::default())
            .await
            .map_err(FeedRangeFromPartitionKeyError::Cosmos)?
        {
            container = replacement;
        }
    }
    let definition = container.partition_key_definition();
    // TODO: Remove this check only when the driver uses the current paths, rejects
    // overlong keys before calculating a range, and accepts valid hierarchical prefixes.
    check_component_count(definition, partition_key.len())?;

    let range = FeedRange::for_partition(partition_key, definition);
    Ok(FeedRangeFromPartitionKeyPayload {
        min: range.min_inclusive().to_hex(),
        max: range.max_exclusive().to_hex(),
        // Python's explicit empty list represents an empty interval, not a point.
        is_max_inclusive: partition_key_input.source
            != FeedRangePartitionKeySource::ExplicitEmptySequence
            && range.min_inclusive() == range.max_exclusive(),
    })
}

#[cfg(test)]
mod tests {
    use super::{
        check_component_count, parse_read_feed_ranges_force_refresh, special_partition_key_range,
        FeedRangeFromPartitionKeyError, FeedRangePartitionKeySource,
    };
    use azure_data_cosmos_driver::models::{
        PartitionKeyDefinition, PartitionKeyKind, PartitionKeyVersion,
    };

    #[tokio::test]
    async fn failed_feed_range_refresh_uses_cached_ranges_only_if_available() {
        use super::{read_feed_ranges, tuple_from_partition_key_ranges_result};
        use crate::wire::{errors::_DriverTransportError, item_feed::tests::setup_fault};
        use pyo3::Python;
        use std::time::Duration;

        let (driver, rule) = setup_fault("MetadataPartitionKeyRanges", Duration::ZERO).await;
        let read = |refresh| read_feed_ranges(driver.clone(), "db".into(), "other".into(), refresh);
        let cold = read(true).await;
        assert!(rule.hit_count() > 0);
        // Both eager resolution failure and a lazy cache miss must surface as a transport error.
        Python::with_gil(|py| {
            let err = tuple_from_partition_key_ranges_result(py, cold).unwrap_err();
            assert!(err.is_instance_of::<_DriverTransportError>(py));
        });

        rule.disable();
        let cached = read(false).await.unwrap().unwrap();
        assert_eq!(cached.len(), 3);
        rule.enable();
        let previous_hits = rule.hit_count();
        let fallback = read(true).await.unwrap().unwrap();
        assert!(rule.hit_count() > previous_hits);
        assert_eq!(
            serde_json::to_value(fallback).unwrap(),
            serde_json::to_value(cached).unwrap()
        );
    }

    #[test]
    fn hash_key_with_more_values_than_paths_is_rejected() {
        let definition = PartitionKeyDefinition::from("/pk");
        assert!(matches!(
            check_component_count(&definition, 2),
            Err(FeedRangeFromPartitionKeyError::Validation(_))
        ));
    }

    #[test]
    fn hierarchical_key_may_have_up_to_as_many_values_as_paths() {
        let definition = PartitionKeyDefinition::new(vec!["/a".into(), "/b".into()])
            .with_kind(PartitionKeyKind::MultiHash)
            .with_version(PartitionKeyVersion::V2);
        assert!(check_component_count(&definition, 1).is_ok());
        assert!(check_component_count(&definition, 2).is_ok());
        match check_component_count(&definition, 3) {
            Err(FeedRangeFromPartitionKeyError::Validation(message)) => assert_eq!(
                message,
                "3 partition key components provided. Expected at most 2 components \
                 (the number of paths in the container's partition key)."
            ),
            other => panic!("unexpected result: {other:?}"),
        }
    }

    #[test]
    fn read_feed_ranges_body_reads_an_optional_boolean_force_refresh() {
        pyo3::prepare_freethreaded_python();
        assert!(!parse_read_feed_ranges_force_refresh(b"").unwrap());
        assert!(parse_read_feed_ranges_force_refresh(br#"{"forceRefresh":true}"#).unwrap());
        assert!(!parse_read_feed_ranges_force_refresh(br#"{"forceRefresh":false}"#).unwrap());
        assert!(!parse_read_feed_ranges_force_refresh(br#"{}"#).unwrap());
        for body in [
            br#"{"forceRefresh":"yes"}"#.as_slice(),
            br#"{"forceRefresh":1}"#,
            br#"{"refresh":true}"#,
            b"not json",
        ] {
            assert!(parse_read_feed_ranges_force_refresh(body).is_err());
        }
    }

    #[test]
    fn empty_marker_gives_minimum_range_for_every_key_kind() {
        let definitions = [
            PartitionKeyDefinition::from("/pk").with_version(PartitionKeyVersion::V1),
            PartitionKeyDefinition::from("/pk").with_version(PartitionKeyVersion::V2),
            PartitionKeyDefinition::new(vec!["/a".into(), "/b".into()])
                .with_kind(PartitionKeyKind::MultiHash)
                .with_version(PartitionKeyVersion::V2),
        ];
        for definition in definitions {
            let payload = special_partition_key_range(
                &definition,
                FeedRangePartitionKeySource::EmptySentinel,
            )
            .expect("the empty marker should not error")
            .expect("_Empty should return the minimum range");
            assert_eq!(payload.min, "");
            assert_eq!(payload.max, "00");
            assert!(!payload.is_max_inclusive);
        }
    }

    #[test]
    fn explicit_empty_list_errors_for_hash_and_passes_through_for_multihash() {
        let hash_v2 = PartitionKeyDefinition::from("/pk")
            .with_kind(PartitionKeyKind::Hash)
            .with_version(PartitionKeyVersion::V2);
        let hash_err = special_partition_key_range(
            &hash_v2,
            FeedRangePartitionKeySource::ExplicitEmptySequence,
        )
        .expect_err("hash container should reject explicit empty sequence");
        match hash_err {
            FeedRangeFromPartitionKeyError::Attribute(message) => {
                assert!(message.contains("'int' object has no attribute 'upper'"));
            }
            other => panic!("unexpected error: {other:?}"),
        }

        let multihash_v2 = PartitionKeyDefinition::new(vec!["/a".into(), "/b".into()])
            .with_kind(PartitionKeyKind::MultiHash)
            .with_version(PartitionKeyVersion::V2);
        let passthrough = special_partition_key_range(
            &multihash_v2,
            FeedRangePartitionKeySource::ExplicitEmptySequence,
        )
        .expect("multihash explicit empty sequence should not error");
        assert!(passthrough.is_none());
    }
}
