// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Feed-range operations: read all feed ranges of a container, work out the
//! feed range for one partition key, and check whether one feed range is
//! inside another.

use super::partition_key_input::BindingPartitionKey;
#[cfg(any(test, feature = "test-probes"))]
use std::sync::atomic::Ordering;
use std::sync::Arc;
use std::time::{Duration, Instant};

use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyTuple;
use serde::Deserialize;

use azure_data_cosmos_driver::{
    driver::CosmosDriver,
    error::CosmosError,
    models::{FeedRange, PartitionKey, PartitionKeyDefinition, PartitionKeyKind},
};

use super::deadline::{with_local_deadline, with_operation_timeout};
#[cfg(any(test, feature = "test-probes"))]
use super::diagnostics::OPERATION_COUNT;
use super::driver_runner::{
    async_task_error, run_driver_operation_async, run_driver_operation_sync, ResponseTupleConverter,
};
use super::errors::catch_operation_panic;
use super::request::parse_container_link;
use super::response::{
    tuple_from_feed_range_from_partition_key_result,
    tuple_from_feed_range_from_partition_key_result_with_attempts,
    tuple_from_is_feed_range_subset_result, tuple_from_partition_key_ranges_result,
    tuple_from_partition_key_ranges_result_with_attempts, with_attempt_diagnostics,
};
use super::AbortOnDrop;
use crate::feed_range_subset::compute_is_feed_range_subset;
use crate::runtime::require_runtime_context;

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
    include_attempts: bool,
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
        feed_ranges_converter(include_attempts),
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
    include_attempts: bool,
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
        feed_ranges_converter(include_attempts),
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
    include_attempts: bool,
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
        partition_key_range_converter(include_attempts),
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
    include_attempts: bool,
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
        partition_key_range_converter(include_attempts),
    )
}

/// Pick the response builder for `read_feed_ranges`, with or without attempt
/// details.
fn feed_ranges_converter(
    include_attempts: bool,
) -> ResponseTupleConverter<
    PyResult<
        Result<
            Option<Vec<azure_data_cosmos_driver::models::partition_key_range::PartitionKeyRange>>,
            CosmosError,
        >,
    >,
> {
    if include_attempts {
        |py, result| tuple_from_partition_key_ranges_result_with_attempts(py, result?)
    } else {
        |py, result| tuple_from_partition_key_ranges_result(py, result?)
    }
}

/// Pick the response builder for `feed_range_from_partition_key`, with or
/// without attempt details.
fn partition_key_range_converter(
    include_attempts: bool,
) -> ResponseTupleConverter<
    PyResult<Result<FeedRangeFromPartitionKeyPayload, FeedRangeFromPartitionKeyError>>,
> {
    if include_attempts {
        |py, result| tuple_from_feed_range_from_partition_key_result_with_attempts(py, result?)
    } else {
        |py, result| tuple_from_feed_range_from_partition_key_result(py, result?)
    }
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

/// Rejects a hierarchical key with more values than the container has paths.
fn check_component_count(
    definition: &PartitionKeyDefinition,
    pk_len: usize,
) -> Result<(), FeedRangeFromPartitionKeyError> {
    let path_len = definition.paths().len();
    if definition.kind() == PartitionKeyKind::MultiHash && pk_len > path_len {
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
    let container = driver
        .resolve_container(&database_name, &container_name, Default::default())
        .await
        .map_err(FeedRangeFromPartitionKeyError::Cosmos)?;
    let definition = container.partition_key_definition();
    if let Some(payload) = special_partition_key_range(definition, partition_key_input.source)? {
        return Ok(payload);
    }
    let partition_key = partition_key_input.partition_key;
    let pk_len = partition_key.len();
    let path_len = definition.paths().len();
    check_component_count(definition, pk_len)?;

    let epk = FeedRange::for_partition(partition_key, definition)
        .min_inclusive()
        .to_hex();

    let (max, is_max_inclusive) =
        if definition.kind() == PartitionKeyKind::MultiHash && pk_len < path_len {
            // A MultiHash key with fewer parts than the container's paths is a
            // prefix key. Its max is min + "FF", except when min is "" or "FF",
            // where max equals min. Every prefix range excludes its max.
            if epk.is_empty() {
                (String::new(), false)
            } else if epk == "FF" {
                ("FF".to_string(), false)
            } else {
                (format!("{epk}FF"), false)
            }
        } else {
            (epk.clone(), true)
        };

    Ok(FeedRangeFromPartitionKeyPayload {
        min: epk,
        max,
        is_max_inclusive,
    })
}

/// Check whether the child range in the request body is inside the parent range.
/// This is worked out locally and does not call the service backend.
pub(crate) fn run_is_feed_range_subset_operation<'py>(
    py: Python<'py>,
    body_bytes: Vec<u8>,
    timeout: Option<Duration>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    #[cfg(any(test, feature = "test-probes"))]
    OPERATION_COUNT.fetch_add(1, Ordering::Relaxed);
    let deadline = timeout.map(|duration| Instant::now() + duration);
    let result = catch_operation_panic(|| {
        with_local_deadline(deadline, || compute_is_feed_range_subset(&body_bytes))
    })?;
    catch_operation_panic(|| subset_response(py, result, include_attempts))
}

/// Build the response tuple for a subset check. Adds attempt details when
/// `include_attempts` is true.
fn subset_response<'py>(
    py: Python<'py>,
    result: Result<bool, String>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    let response = tuple_from_is_feed_range_subset_result(py, result);
    if include_attempts {
        with_attempt_diagnostics(
            py,
            response,
            None,
            super::response::AttemptCoverage::Complete,
        )
    } else {
        response
    }
}

/// Async form of `run_is_feed_range_subset_operation`. Returns an awaitable that
/// gives the same result. The SDK must be set up first, but no request is sent
/// to the service backend.
pub(crate) fn run_is_feed_range_subset_operation_async<'py>(
    py: Python<'py>,
    body_bytes: Vec<u8>,
    operation_name: &str,
    timeout: Option<Duration>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    #[cfg(any(test, feature = "test-probes"))]
    OPERATION_COUNT.fetch_add(1, Ordering::Relaxed);
    let deadline = timeout.map(|duration| Instant::now() + duration);
    let runtime_ctx = require_runtime_context(operation_name)?;

    let join = runtime_ctx.tokio_rt.spawn(async move {
        with_local_deadline(deadline, || compute_is_feed_range_subset(&body_bytes))
    });
    let abort_guard = AbortOnDrop(join.abort_handle());

    pyo3_async_runtimes::tokio::future_into_py(py, async move {
        let _abort_guard = abort_guard;
        let result = join.await.map_err(async_task_error)??;
        Python::with_gil(|py| {
            catch_operation_panic(|| subset_response(py, result, include_attempts))
                .map(|tuple| tuple.into_any().unbind())
        })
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
