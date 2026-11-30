// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Functions that fetch one page of item-query results without a feed cursor.
//!
//! A feed cursor keeps a query's progress between pages. These functions keep
//! nothing between calls: each call sends one query request and returns one
//! page. Queries that keep progress use `fetch_page_with_cursor` in
//! `wire/item_feed.rs`.

use super::*;

/// Fetch one page of query results without a feed cursor.
///
/// The query text and its parameters are JSON in `PreparedRequest.body_bytes`.
/// `PreparedRequest.partition_key` chooses where to search: one partition key
/// value, or the whole container. Any other partition-key kind raises
/// `ValueError`. The response body has the form `{"Documents": [...]}`.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None))]
pub(crate) fn query_items<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyTuple>> {
    super::validate_prepared_operation(prepared, "query_items")?;
    let BodyInputs {
        container_link,
        partition_key,
        modifiers,
        body_bytes,
    } = extract_body_inputs(prepared)?;
    run_query_operation(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        body_bytes,
        "query_items",
        timeout_seconds,
    )
}

/// Async form of `query_items`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None))]
pub(crate) fn query_items_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyAny>> {
    super::validate_prepared_operation(prepared, "query_items")?;
    let BodyInputs {
        container_link,
        partition_key,
        modifiers,
        body_bytes,
    } = extract_body_inputs(prepared)?;
    run_query_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        body_bytes,
        "query_items",
        timeout_seconds,
    )
}
