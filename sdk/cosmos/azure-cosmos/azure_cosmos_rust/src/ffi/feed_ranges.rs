// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Functions for feed ranges. A feed range is a part of a container's data,
//! given by a minimum and a maximum value; for example, `""` to `"FF"` is the
//! whole container.
//!
//! `read_feed_ranges` and `feed_range_from_partition_key` can contact the
//! service backend. `is_feed_range_subset` runs locally and never does.

use super::*;
use crate::wire::feed_range::{
    parse_read_feed_ranges_force_refresh, run_feed_range_from_partition_key_operation,
    run_feed_range_from_partition_key_operation_async, run_is_feed_range_subset_operation,
    run_is_feed_range_subset_operation_async, run_read_feed_ranges_operation,
    run_read_feed_ranges_operation_async,
};
use crate::wire::partition_key_input::extract_partition_key;

/// Read the container link and the `forceRefresh` setting of `read_feed_ranges`.
fn extract_read_feed_ranges_inputs(prepared: &Bound<'_, PyAny>) -> PyResult<(String, bool)> {
    let container_link: String = prepared.getattr("container_link")?.extract()?;
    let force_refresh = parse_read_feed_ranges_force_refresh(&extract_body_bytes(prepared)?)?;
    Ok((container_link, force_refresh))
}

/// Read the container link and partition key used to find a feed range.
fn extract_feed_range_from_partition_key_inputs(
    prepared: &Bound<'_, PyAny>,
) -> PyResult<(String, BindingPartitionKey)> {
    let container_link: String = prepared.getattr("container_link")?.extract()?;
    let partition_key = extract_partition_key(prepared)?;
    Ok((container_link, partition_key))
}

/// Return the container's partition-key ranges.
///
/// A request body of `{"forceRefresh": true}` asks for fresh ranges instead of
/// saved ones. Example response body:
/// `{"PartitionKeyRanges":[{"id":"0","minInclusive":"","maxExclusive":"FF"}]}`.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn read_feed_ranges<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    super::validate_prepared_operation(prepared, "read_feed_ranges")?;
    let (container_link, force_refresh) = extract_read_feed_ranges_inputs(prepared)?;
    let timeout = crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;
    run_read_feed_ranges_operation(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        force_refresh,
        "read_feed_ranges",
        timeout,
        include_attempts,
    )
}

/// Return the feed range that one partition key value belongs to.
///
/// This needs the container's partition key definition, so the call can
/// contact the service backend. The response body has the form
/// `{"Range": {"min": ..., "max": ..., "isMinInclusive": ..., "isMaxInclusive": ...}}`.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn feed_range_from_partition_key<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    super::validate_prepared_operation(prepared, "feed_range_from_partition_key")?;
    let (container_link, partition_key) = extract_feed_range_from_partition_key_inputs(prepared)?;
    let timeout = crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;
    run_feed_range_from_partition_key_operation(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        "feed_range_from_partition_key",
        timeout,
        include_attempts,
    )
}

/// Check whether the child feed range is fully inside the parent feed range.
/// This runs locally and never contacts the service backend.
///
/// The request body has the form
/// `{"parent": {"Range": {...}}, "child": {"Range": {...}}}`. The response body
/// is `{"IsSubset": true}` or `{"IsSubset": false}`. Each range keeps its
/// inclusive and exclusive ends as given.
///
/// `driver_handle` is not used; it is accepted so this function takes the same
/// arguments as the other operations.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn is_feed_range_subset<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    super::validate_prepared_operation(prepared, "is_feed_range_subset")?;
    let _ = driver_handle;
    let body_bytes = extract_body_bytes(prepared)?;
    let timeout = crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;
    run_is_feed_range_subset_operation(py, body_bytes, timeout, include_attempts)
}

/// Async form of `read_feed_ranges`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn read_feed_ranges_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    super::validate_prepared_operation(prepared, "read_feed_ranges")?;
    let (container_link, force_refresh) = extract_read_feed_ranges_inputs(prepared)?;
    let timeout = crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;
    run_read_feed_ranges_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        force_refresh,
        "read_feed_ranges",
        timeout,
        include_attempts,
    )
}

/// Async form of `feed_range_from_partition_key`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn feed_range_from_partition_key_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    super::validate_prepared_operation(prepared, "feed_range_from_partition_key")?;
    let (container_link, partition_key) = extract_feed_range_from_partition_key_inputs(prepared)?;
    let timeout = crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;
    run_feed_range_from_partition_key_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        "feed_range_from_partition_key",
        timeout,
        include_attempts,
    )
}

/// Async form of `is_feed_range_subset`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn is_feed_range_subset_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    super::validate_prepared_operation(prepared, "is_feed_range_subset")?;
    let _ = driver_handle;
    let body_bytes = extract_body_bytes(prepared)?;
    let timeout = crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;
    run_is_feed_range_subset_operation_async(
        py,
        body_bytes,
        "is_feed_range_subset",
        timeout,
        include_attempts,
    )
}
