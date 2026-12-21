// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Container operations: create, read, replace, delete, list, and query
//! containers.
//!
//! Replace and delete look up the container first. One time limit covers the
//! lookup and the write.

use std::future::Future;
use std::sync::Arc;
use std::time::Duration;

use azure_core::http::headers::{HeaderName, HeaderValue};
use pyo3::exceptions::PyTimeoutError;
use pyo3::prelude::*;
use pyo3::types::PyTuple;

use azure_data_cosmos_driver::{
    driver::CosmosDriver,
    error::CosmosError,
    models::{CosmosOperation, CosmosResponse, DatabaseReference, ResponseBody},
    options::{ContentResponseOnWrite, OperationOptions},
};

use super::deadline::{
    parse_remaining_timeout, with_deadline, with_operation_timeout, with_page_timeout,
    with_timeout_error,
};
use super::driver_runner::{run_driver_operation_async, run_driver_operation_sync};
use super::request::{build_operation_options, with_request_ids, RequestHeadersAndOptions};
use super::response::{
    tuple_from_container_feed_result, tuple_from_query_containers_result, tuple_from_result,
};

/// Create a container. Used by `DatabaseProxy.create_container` and
/// `DatabaseProxy.create_container_if_not_exists`.
pub(crate) fn run_create_container_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    database_id: String,
    body_bytes: Vec<u8>,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyTuple>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_timeout_error(
                timeout,
                send_create_container(driver, modifiers, database_id, body_bytes),
                "Container creation timed out",
            )
        },
        |py, result| tuple_from_result(py, result?),
    )
}

/// Async form of `run_create_container_operation`. Returns an awaitable that
/// gives the same result.
pub(crate) fn run_create_container_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    database_id: String,
    body_bytes: Vec<u8>,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyAny>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_timeout_error(
                timeout,
                send_create_container(driver, modifiers, database_id, body_bytes),
                "Container creation timed out",
            )
        },
        |py, result| tuple_from_result(py, result?),
    )
}

/// Read a container. Used by `ContainerProxy.read` and
/// `DatabaseProxy.create_container_if_not_exists`.
pub(crate) fn run_read_container_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    database_id: String,
    container_id: String,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyTuple>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| read_container(driver, modifiers, database_id, container_id, timeout),
        |py, result| tuple_from_result(py, result?),
    )
}

/// Async form of `run_read_container_operation`. Returns an awaitable that gives
/// the same result.
pub(crate) fn run_read_container_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    database_id: String,
    container_id: String,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyAny>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| read_container(driver, modifiers, database_id, container_id, timeout),
        |py, result| tuple_from_result(py, result?),
    )
}

/// Delete a container. Used by `DatabaseProxy.delete_container`.
pub(crate) fn run_delete_container_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    database_id: String,
    container_id: String,
    operation_name: &str,
) -> PyResult<Bound<'py, PyTuple>> {
    run_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| delete_container(driver, modifiers, database_id, container_id),
        |py, result| tuple_from_result(py, result?),
    )
}

/// Async form of `run_delete_container_operation`. Returns an awaitable that
/// gives the same result.
pub(crate) fn run_delete_container_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    database_id: String,
    container_id: String,
    operation_name: &str,
) -> PyResult<Bound<'py, PyAny>> {
    run_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| delete_container(driver, modifiers, database_id, container_id),
        |py, result| tuple_from_result(py, result?),
    )
}

/// Replace a container. Used by `DatabaseProxy.replace_container`.
pub(crate) fn run_replace_container_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    database_id: String,
    container_id: String,
    body_bytes: Vec<u8>,
    operation_name: &str,
) -> PyResult<Bound<'py, PyTuple>> {
    run_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| replace_container(driver, modifiers, database_id, container_id, body_bytes),
        |py, result| tuple_from_result(py, result?),
    )
}

/// Async form of `run_replace_container_operation`. Returns an awaitable that
/// gives the same result.
pub(crate) fn run_replace_container_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    database_id: String,
    container_id: String,
    body_bytes: Vec<u8>,
    operation_name: &str,
) -> PyResult<Bound<'py, PyAny>> {
    run_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| replace_container(driver, modifiers, database_id, container_id, body_bytes),
        |py, result| tuple_from_result(py, result?),
    )
}

/// Read one page of all containers in a database. Used by
/// `DatabaseProxy.list_containers`.
pub(crate) fn run_list_containers_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    database_id: String,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyTuple>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_page_timeout(
                timeout,
                list_containers_page(driver, modifiers, database_id),
            )
        },
        |py, result| tuple_from_container_feed_result(py, result?),
    )
}

/// Async form of `run_list_containers_operation`. Returns an awaitable that
/// gives the same result.
pub(crate) fn run_list_containers_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    database_id: String,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyAny>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_page_timeout(
                timeout,
                list_containers_page(driver, modifiers, database_id),
            )
        },
        |py, result| tuple_from_container_feed_result(py, result?),
    )
}

/// Read one page of containers that match a query. Used by
/// `DatabaseProxy.query_containers`.
pub(crate) fn run_query_containers_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    database_id: String,
    body_bytes: Vec<u8>,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyTuple>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_page_timeout(
                timeout,
                query_containers_page(driver, modifiers, database_id, body_bytes),
            )
        },
        |py, result| tuple_from_query_containers_result(py, result?),
    )
}

/// Async form of `run_query_containers_operation`. Returns an awaitable that
/// gives the same result.
pub(crate) fn run_query_containers_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    database_id: String,
    body_bytes: Vec<u8>,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyAny>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_page_timeout(
                timeout,
                query_containers_page(driver, modifiers, database_id, body_bytes),
            )
        },
        |py, result| tuple_from_query_containers_result(py, result?),
    )
}

/// Add the activity ID and session token when given, and build the request
/// options.
fn prepare_container_operation(
    op: CosmosOperation,
    modifiers: RequestHeadersAndOptions,
    content_response: Option<ContentResponseOnWrite>,
) -> (CosmosOperation, OperationOptions) {
    let op = with_request_ids(op, modifiers.activity_header, modifiers.session_header);
    let options = build_operation_options(
        content_response,
        modifiers.excluded_regions_value,
        modifiers.configured_driver_timeout_policy,
        modifiers.availability_strategy,
        modifiers.throughput_control,
        modifiers.utf8_decoding_mode,
        modifiers
            .read_consistency_strategy
            .filter(|_| op.is_read_only()),
        modifiers.custom_headers,
    );
    (op, options)
}

/// Send the create-container request to the service backend.
async fn send_create_container(
    driver: Arc<CosmosDriver>,
    modifiers: RequestHeadersAndOptions,
    database_id: String,
    body_bytes: Vec<u8>,
) -> Result<CosmosResponse, CosmosError> {
    let database = DatabaseReference::from_name(driver.account().clone(), database_id);
    let op = CosmosOperation::create_container(database).with_body(body_bytes);
    let (op, options) =
        prepare_container_operation(op, modifiers, Some(ContentResponseOnWrite::Enabled));
    driver.execute_singleton_operation(op, options).await
}

/// Read a container directly by database and container name.
///
/// The deadline is recorded now. The read gets the whole budget; the cache refresh
/// gets only the time left, and running out there still returns the read.
fn read_container(
    driver: Arc<CosmosDriver>,
    mut modifiers: RequestHeadersAndOptions,
    database_id: String,
    container_id: String,
    timeout: Option<Duration>,
) -> impl Future<Output = PyResult<Result<CosmosResponse, CosmosError>>> {
    let deadline = timeout.map(|duration| tokio::time::Instant::now() + duration);
    async move {
        let resolution_options = container_resolution_options(&modifiers);
        // Driver 1.1.1 skips typed throughput controls on by-name reads. Resolving
        // first would make a properties read depend on partition-range availability.
        if let Some(control) = modifiers.throughput_control.take() {
            if let Some(priority) = control.priority_level {
                modifiers.custom_headers.insert(
                    HeaderName::from_static("x-ms-cosmos-priority-level"),
                    HeaderValue::from_static(priority.as_str()),
                );
            }
            if let Some(bucket) = control.throughput_bucket {
                modifiers.custom_headers.insert(
                    HeaderName::from_static("x-ms-cosmos-throughput-bucket"),
                    HeaderValue::from(bucket.to_string()),
                );
            }
        }
        let database = DatabaseReference::from_name(driver.account().clone(), database_id.clone());
        let op = CosmosOperation::read_container_by_name(database, container_id.clone());
        let (op, options) = prepare_container_operation(op, modifiers, None);
        let response =
            match with_deadline(deadline, driver.execute_singleton_operation(op, options)).await {
                Ok(Ok(response)) => response,
                Ok(Err(error)) => return Ok(Err(error)),
                Err(error) => {
                    return Err(PyTimeoutError::new_err(format!(
                        "Container read timed out: {error}"
                    )))
                }
            };
        // Box::pin keeps the cache lookup's large future on the heap, not inside this one.
        let _ = with_deadline(
            deadline,
            Box::pin(refresh_cached_container_if_recreated(
                &driver,
                &database_id,
                &container_id,
                &response,
                resolution_options,
            )),
        )
        .await;
        Ok(Ok(response))
    }
}

/// If the container was deleted and created again with the same name, update the
/// SDK's cached copy.
///
/// For example, `orders` was cached with partition key path `/pk`, then recreated
/// with `/id`. After `read()`, the next write must use `/id`. The ID just read is
/// compared with the cached ID, and the cache is refreshed only when they differ.
/// A failed refresh is ignored because the read already succeeded.
async fn refresh_cached_container_if_recreated(
    driver: &CosmosDriver,
    database_id: &str,
    container_id: &str,
    response: &CosmosResponse,
    options: OperationOptions,
) {
    #[derive(serde::Deserialize)]
    struct ContainerRid {
        #[serde(rename = "_rid")]
        rid: String,
    }

    let ResponseBody::Bytes(body) = response.body() else {
        return;
    };
    let Ok(read) = serde_json::from_slice::<ContainerRid>(body) else {
        return;
    };
    // Served from the cache when present; a cold cache fetches the current container.
    let Ok(cached) = driver
        .resolve_container_by_name(database_id, container_id, options.clone())
        .await
    else {
        return;
    };
    if cached.rid() != read.rid {
        let _ = driver
            .refresh_container_if_recreated(&cached, options)
            .await;
    }
}

/// Request options for the container lookup. They keep region, timeout and
/// decoding settings, but not the caller's conditions or custom headers, because
/// those belong to the original operation.
pub(super) fn container_resolution_options(
    modifiers: &RequestHeadersAndOptions,
) -> OperationOptions {
    build_operation_options(
        None,
        modifiers.excluded_regions_value.clone(),
        modifiers.configured_driver_timeout_policy.clone(),
        modifiers.availability_strategy,
        None,
        modifiers.utf8_decoding_mode,
        // Routing metadata must not inherit a stronger consistency level than the account supports.
        Some(azure_data_cosmos_driver::options::ReadConsistencyStrategy::Default),
        Default::default(),
    )
}

/// Look up the container, then delete it. One time limit covers both steps.
fn delete_container(
    driver: Arc<CosmosDriver>,
    modifiers: RequestHeadersAndOptions,
    database_id: String,
    container_id: String,
) -> impl Future<Output = PyResult<Result<CosmosResponse, CosmosError>>> {
    let timeout = container_operation_timeout(&modifiers);
    let resolution_options = container_resolution_options(&modifiers);
    with_operation_timeout(timeout, async move {
        let container = driver
            .resolve_container(&database_id, &container_id, resolution_options)
            .await?;
        let (op, options) = prepare_container_operation(
            CosmosOperation::delete_container(container),
            modifiers,
            // A successful delete already has no body (204). The driver's default
            // Prefer: return=minimal causes a 500 for shared-throughput containers.
            Some(ContentResponseOnWrite::Enabled),
        );
        driver.execute_singleton_operation(op, options).await
    })
}

/// Look up the container, then replace it. One time limit covers both steps.
/// Only the replace request gets the caller's conditions and headers.
fn replace_container(
    driver: Arc<CosmosDriver>,
    modifiers: RequestHeadersAndOptions,
    database_id: String,
    container_id: String,
    body_bytes: Vec<u8>,
) -> impl Future<Output = PyResult<Result<CosmosResponse, CosmosError>>> {
    let timeout = container_operation_timeout(&modifiers);
    let resolution_options = container_resolution_options(&modifiers);
    with_operation_timeout(timeout, async move {
        let container = driver
            .resolve_container(&database_id, &container_id, resolution_options)
            .await?;
        let (op, options) = prepare_container_operation(
            CosmosOperation::replace_container(container).with_body(body_bytes),
            modifiers,
            Some(ContentResponseOnWrite::Enabled),
        );
        driver.execute_singleton_operation(op, options).await
    })
}

/// The time limit for delete and replace: the smaller of the caller's `timeout`
/// and the client's configured request timeout.
fn container_operation_timeout(modifiers: &RequestHeadersAndOptions) -> Option<Duration> {
    let configured = modifiers
        .configured_driver_timeout_policy
        .as_ref()
        .map(|policy| policy.timeout());
    match (modifiers.remaining_binding_timeout, configured) {
        (Some(remaining), Some(configured)) => Some(remaining.min(configured)),
        (remaining, configured) => remaining.or(configured),
    }
}

/// Send one page request for a container list or query. `None` means there is no
/// page to return.
async fn fetch_container_page(
    driver: Arc<CosmosDriver>,
    modifiers: RequestHeadersAndOptions,
    op: CosmosOperation,
) -> Result<Option<CosmosResponse>, CosmosError> {
    let (op, options) = prepare_container_operation(op, modifiers, None);
    driver.execute_operation(op, options).await
}

/// Read one page of all containers in a database.
async fn list_containers_page(
    driver: Arc<CosmosDriver>,
    modifiers: RequestHeadersAndOptions,
    database_id: String,
) -> Result<Option<CosmosResponse>, CosmosError> {
    let database = DatabaseReference::from_name(driver.account().clone(), database_id);
    let op = CosmosOperation::read_all_containers(database);
    fetch_container_page(driver, modifiers, op).await
}

/// Return one page of containers that match the query body.
async fn query_containers_page(
    driver: Arc<CosmosDriver>,
    modifiers: RequestHeadersAndOptions,
    database_id: String,
    body_bytes: Vec<u8>,
) -> Result<Option<CosmosResponse>, CosmosError> {
    let database = DatabaseReference::from_name(driver.account().clone(), database_id);
    let op = CosmosOperation::query_containers(database).with_body(body_bytes);
    fetch_container_page(driver, modifiers, op).await
}

#[cfg(test)]
mod tests {
    use super::*;
    use azure_data_cosmos_driver::error::CosmosStatus;
    use azure_data_cosmos_driver::options::{
        EndToEndOperationLatencyPolicy, PartitionFailoverOptions, PartitionTopologyCacheMode,
        ThroughputControlOptionsBuilder,
    };
    use std::sync::atomic::{AtomicBool, Ordering};

    #[test]
    fn resolution_does_not_inherit_write_conditions() {
        let mut modifiers = RequestHeadersAndOptions::for_tests();
        modifiers.configured_driver_timeout_policy =
            Some(EndToEndOperationLatencyPolicy::new(Duration::from_secs(2)));
        modifiers.custom_headers = [(
            HeaderName::from_static("if-none-match"),
            HeaderValue::from_static("*"),
        )]
        .into_iter()
        .collect();
        let options = container_resolution_options(&modifiers);
        assert!(options.custom_headers.is_none());
        assert_eq!(
            options.end_to_end_latency_policy.unwrap().timeout(),
            Duration::from_secs(2)
        );
        assert_eq!(modifiers.custom_headers.len(), 1);
    }

    #[test]
    fn container_mutation_uses_remaining_budget_without_rounding_or_extension() {
        let mut modifiers = RequestHeadersAndOptions::for_tests();
        assert_eq!(container_operation_timeout(&modifiers), None);
        modifiers.configured_driver_timeout_policy =
            Some(EndToEndOperationLatencyPolicy::new(Duration::from_secs(2)));
        assert_eq!(
            container_operation_timeout(&modifiers),
            Some(Duration::from_secs(2))
        );
        modifiers.remaining_binding_timeout = Some(Duration::from_millis(125));
        assert_eq!(
            container_operation_timeout(&modifiers),
            Some(Duration::from_millis(125))
        );
        modifiers.remaining_binding_timeout = Some(Duration::from_secs(3));
        assert_eq!(
            container_operation_timeout(&modifiers),
            Some(Duration::from_secs(2))
        );
        modifiers.configured_driver_timeout_policy = None;
        assert_eq!(
            container_operation_timeout(&modifiers),
            Some(Duration::from_secs(3))
        );
    }

    #[tokio::test(start_paused = true)]
    async fn container_scheduling_delay_does_not_restart_the_budget() {
        pyo3::Python::initialize();
        let polled = AtomicBool::new(false);
        let timed = with_operation_timeout(Some(Duration::from_millis(5)), async {
            polled.store(true, Ordering::SeqCst);
        });
        tokio::time::advance(Duration::from_millis(6)).await;
        let error = timed.await.unwrap_err();
        assert!(!polled.load(Ordering::SeqCst));
        Python::attach(|py| assert!(error.is_instance_of::<PyTimeoutError>(py)));
    }

    #[tokio::test]
    async fn container_timeout_preserves_success_and_driver_errors() {
        for timeout in [None, Some(Duration::from_secs(1))] {
            assert_eq!(
                with_operation_timeout(timeout, async { Ok::<_, CosmosError>(42) })
                    .await
                    .unwrap()
                    .unwrap(),
                42
            );
            let error = with_operation_timeout(timeout, async {
                Err::<(), _>(
                    CosmosError::builder()
                        .with_status(CosmosStatus::new(azure_core::http::StatusCode::NotFound))
                        .with_message("missing container")
                        .build(),
                )
            })
            .await
            .unwrap()
            .unwrap_err();
            assert_eq!(
                error.status().status_code(),
                azure_core::http::StatusCode::NotFound
            );
        }
    }

    #[tokio::test]
    async fn container_timeout_drops_the_entire_lookup_and_write_future() {
        pyo3::Python::initialize();
        struct Dropped(Arc<AtomicBool>);
        impl Drop for Dropped {
            fn drop(&mut self) {
                self.0.store(true, Ordering::SeqCst);
            }
        }
        let dropped = Arc::new(AtomicBool::new(false));
        let marker = Dropped(dropped.clone());
        let error = with_operation_timeout(Some(Duration::from_millis(1)), async move {
            let _marker = marker;
            std::future::pending::<Result<(), CosmosError>>().await
        })
        .await
        .unwrap_err();
        Python::attach(|py| assert!(error.is_instance_of::<PyTimeoutError>(py)));
        assert!(dropped.load(Ordering::SeqCst));
    }

    #[tokio::test(start_paused = true)]
    async fn container_mutations_use_shared_timeout_without_rewriting_driver_results() {
        use azure_data_cosmos_driver::{
            fault_injection::{
                FaultInjectionConditionBuilder, FaultInjectionResultBuilder,
                FaultInjectionRuleBuilder, FaultOperationType,
            },
            in_memory_emulator::{
                InMemoryEmulatorHttpClient, RequestObserver, VirtualAccountConfig, VirtualRegion,
            },
            models::{AccountReference, PartitionKeyDefinition},
            options::DriverOptions,
        };
        use url::Url;

        #[derive(Debug, Default)]
        struct DeleteRequests(std::sync::Mutex<Vec<Option<String>>>);
        impl RequestObserver for DeleteRequests {
            fn on_request(&self, request: &azure_core::http::Request) {
                if request.method() == azure_core::http::Method::Delete {
                    self.0.lock().unwrap().push(
                        request
                            .headers()
                            .get_optional_str(&HeaderName::from_static("prefer"))
                            .map(str::to_owned),
                    );
                }
            }
        }

        pyo3::Python::initialize();
        for replace in [false, true] {
            for (metadata_ms, missing) in [(1250, false), (5, false), (5, true)] {
                let url = Url::parse("https://container-deadline.emulator.local").unwrap();
                let deletes = Arc::new(DeleteRequests::default());
                let emulator = Arc::new(
                    InMemoryEmulatorHttpClient::new(
                        VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                            .unwrap(),
                    )
                    .with_request_observer(deletes.clone()),
                );
                emulator.store().create_database("db");
                if !missing {
                    emulator.store().create_container(
                        "db",
                        "orders",
                        PartitionKeyDefinition::from("/pk"),
                    );
                }
                let metadata = Arc::new(
                    FaultInjectionRuleBuilder::new(
                        "container-metadata-delay",
                        FaultInjectionResultBuilder::new()
                            .with_delay(Duration::from_millis(metadata_ms))
                            .with_probability(1.0)
                            .build(),
                    )
                    .with_condition(
                        FaultInjectionConditionBuilder::new()
                            .with_operation_type(FaultOperationType::MetadataReadContainer)
                            .build(),
                    )
                    .build(),
                );
                let runtime = emulator
                    .runtime_builder_with_fault_rules(vec![metadata.clone()])
                    .build()
                    .await
                    .unwrap();
                let driver = runtime
                    .create_driver(
                        DriverOptions::builder(AccountReference::with_account_key(
                            url,
                            "ZW11bGF0b3Ita2V5",
                        ))
                        .build(),
                    )
                    .await
                    .unwrap();
                let mut modifiers = RequestHeadersAndOptions::for_tests();
                modifiers.remaining_binding_timeout = Some(Duration::from_secs(1));
                // Each future is about 28 KB; Box::pin keeps it on the heap, not the stack.
                let result = if replace {
                    Box::pin(replace_container(
                        driver,
                        modifiers,
                        "db".into(),
                        "orders".into(),
                        serde_json::to_vec(&serde_json::json!({
                            "id": "orders",
                            "partitionKey": PartitionKeyDefinition::from("/pk"),
                        }))
                        .unwrap(),
                    ))
                    .await
                } else {
                    Box::pin(delete_container(
                        driver,
                        modifiers,
                        "db".into(),
                        "orders".into(),
                    ))
                    .await
                };
                if metadata_ms > 1000 {
                    let error = result.unwrap_err();
                    Python::attach(|py| assert!(error.is_instance_of::<PyTimeoutError>(py)));
                    assert!(error
                        .to_string()
                        .contains("Operation timed out during metadata resolution or execution"));
                } else if missing {
                    assert_eq!(
                        result.unwrap().unwrap_err().status().status_code(),
                        azure_core::http::StatusCode::NotFound,
                    );
                } else {
                    assert_eq!(
                        u16::from(result.unwrap().unwrap().status().status_code()),
                        if replace { 200 } else { 204 },
                    );
                    if !replace {
                        assert_eq!(*deletes.0.lock().unwrap(), [None]);
                    }
                }
                assert_eq!(metadata.hit_count(), 1);
            }
        }
    }

    fn read_modifiers(controlled: bool) -> RequestHeadersAndOptions {
        let mut modifiers = RequestHeadersAndOptions::for_tests();
        modifiers.throughput_control = controlled.then(|| {
            ThroughputControlOptionsBuilder::new()
                .with_throughput_bucket(7)
                .build()
        });
        modifiers
    }

    #[tokio::test]
    async fn read_container_refreshes_driver_cache_after_recreation() {
        for controlled in [false, true] {
            check_recreated_container_read(controlled).await;
        }
    }

    async fn check_recreated_container_read(controlled: bool) {
        use azure_data_cosmos_driver::{
            in_memory_emulator::{InMemoryEmulatorHttpClient, VirtualAccountConfig, VirtualRegion},
            models::{AccountReference, PartitionKeyDefinition},
            options::DriverOptions,
        };
        use url::Url;

        let url = Url::parse("https://container-read-refresh.emulator.local").unwrap();
        let emulator = Arc::new(InMemoryEmulatorHttpClient::new(
            VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())]).unwrap(),
        ));
        emulator.store().create_database("db");
        emulator
            .store()
            .create_container("db", "orders", PartitionKeyDefinition::from("/pk"));
        let runtime = emulator.runtime_builder().build().await.unwrap();
        let driver = runtime
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
                    .build(),
            )
            .await
            .unwrap();
        let old = driver
            .resolve_container("db", "orders", OperationOptions::default())
            .await
            .unwrap();

        // Same name, new RID and partition key path.
        emulator
            .store()
            .create_container("db", "orders", PartitionKeyDefinition::from("/id"));
        let stale = driver
            .resolve_container("db", "orders", OperationOptions::default())
            .await
            .unwrap();
        assert_eq!(stale.rid(), old.rid());

        Box::pin(read_container(
            driver.clone(),
            read_modifiers(controlled),
            "db".into(),
            "orders".into(),
            None,
        ))
        .await
        .unwrap()
        .unwrap();

        let fresh = driver
            .resolve_container("db", "orders", OperationOptions::default())
            .await
            .unwrap();
        assert_ne!(fresh.rid(), old.rid());
        assert_eq!(
            fresh.partition_key_definition(),
            &PartitionKeyDefinition::from("/id")
        );
    }

    #[tokio::test(start_paused = true)]
    async fn container_read_respects_topology_mode_and_deadline() {
        use PartitionTopologyCacheMode::{Eager, Lazy};
        for (mode, controlled) in [(Eager, false), (Eager, true), (Lazy, true)] {
            check_read_with_slow_ranges(mode, controlled).await;
        }
    }

    async fn check_read_with_slow_ranges(mode: PartitionTopologyCacheMode, controlled: bool) {
        use azure_data_cosmos_driver::{
            fault_injection::{
                FaultInjectionConditionBuilder, FaultInjectionResultBuilder,
                FaultInjectionRuleBuilder, FaultOperationType,
            },
            in_memory_emulator::{InMemoryEmulatorHttpClient, VirtualAccountConfig, VirtualRegion},
            models::{AccountReference, PartitionKeyDefinition},
            options::DriverOptions,
        };
        use url::Url;

        pyo3::Python::initialize();
        let url = Url::parse("https://container-read-deadline.emulator.local").unwrap();
        let emulator = Arc::new(InMemoryEmulatorHttpClient::new(
            VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())]).unwrap(),
        ));
        emulator.store().create_database("db");
        emulator
            .store()
            .create_container("db", "orders", PartitionKeyDefinition::from("/pk"));
        // Delay only partition ranges, not the container properties.
        let slow_ranges = Arc::new(
            FaultInjectionRuleBuilder::new(
                "slow-partition-key-ranges",
                FaultInjectionResultBuilder::new()
                    .with_delay(Duration::from_secs(5))
                    .with_probability(1.0)
                    .build(),
            )
            .with_condition(
                FaultInjectionConditionBuilder::new()
                    .with_operation_type(FaultOperationType::MetadataPartitionKeyRanges)
                    .build(),
            )
            .build(),
        );
        let runtime = emulator
            .runtime_builder_with_fault_rules(vec![slow_ranges.clone()])
            .build()
            .await
            .unwrap();
        let driver = runtime
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
                    .with_partition_failover_options(
                        PartitionFailoverOptions::builder()
                            .with_partition_topology_cache_mode(mode)
                            .build()
                            .unwrap(),
                    )
                    .build(),
            )
            .await
            .unwrap();
        let response = Box::pin(read_container(
            driver,
            read_modifiers(controlled),
            "db".into(),
            "orders".into(),
            Some(Duration::from_secs(1)),
        ))
        .await
        .unwrap()
        .unwrap();
        assert_eq!(u16::from(response.status().status_code()), 200);
        assert_eq!(
            slow_ranges.hit_count() > 0,
            mode == PartitionTopologyCacheMode::Eager
        );
    }

    #[tokio::test]
    async fn container_requests_send_no_session_token_after_an_item_write() {
        use azure_data_cosmos_driver::{
            in_memory_emulator::{
                ConsistencyLevel, InMemoryEmulatorHttpClient, RequestObserver,
                VirtualAccountConfig, VirtualRegion,
            },
            models::{AccountReference, ItemReference, PartitionKey, PartitionKeyDefinition},
            options::DriverOptions,
        };
        use url::Url;

        #[derive(Debug, Default)]
        struct ContainerRequests(std::sync::Mutex<Vec<(String, Option<String>)>>);
        impl RequestObserver for ContainerRequests {
            fn on_request(&self, request: &azure_core::http::Request) {
                let path = request.url().path();
                if path.contains("/colls") && !path.contains("/docs") && !path.contains("/pkranges")
                {
                    self.0.lock().unwrap().push((
                        format!("{:?} {path}", request.method()),
                        request
                            .headers()
                            .get_optional_str(&HeaderName::from_static("x-ms-session-token"))
                            .map(str::to_owned),
                    ));
                }
            }
        }

        pyo3::Python::initialize();
        let url = Url::parse("https://container-session.emulator.local").unwrap();
        let requests = Arc::new(ContainerRequests::default());
        let emulator = Arc::new(
            InMemoryEmulatorHttpClient::new(
                VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                    .unwrap()
                    .with_consistency(ConsistencyLevel::Session),
            )
            .with_request_observer(requests.clone()),
        );
        emulator.store().create_database("db");
        emulator
            .store()
            .create_container("db", "orders", PartitionKeyDefinition::from("/pk"));
        let driver = emulator
            .runtime_builder()
            .build()
            .await
            .unwrap()
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
                    .build(),
            )
            .await
            .unwrap();

        // Write an item first, so the client has a session token it could send.
        let orders = driver
            .resolve_container("db", "orders", OperationOptions::default())
            .await
            .unwrap();
        let item = ItemReference::from_name(&orders, PartitionKey::from("p1"), "a");
        let written = driver
            .execute_operation(
                CosmosOperation::create_item(item).with_body(br#"{"id":"a","pk":"p1"}"#.to_vec()),
                OperationOptions::default(),
            )
            .await
            .unwrap()
            .unwrap();
        assert!(written.headers().session_token.is_some());
        requests.0.lock().unwrap().clear();

        let body = serde_json::to_vec(&serde_json::json!({
            "id": "audit",
            "partitionKey": PartitionKeyDefinition::from("/pk"),
        }))
        .unwrap();
        let modifiers = RequestHeadersAndOptions::for_tests;
        send_create_container(driver.clone(), modifiers(), "db".into(), body)
            .await
            .unwrap();
        Box::pin(read_container(
            driver.clone(),
            modifiers(),
            "db".into(),
            "orders".into(),
            None,
        ))
        .await
        .unwrap()
        .unwrap();
        Box::pin(delete_container(
            driver,
            modifiers(),
            "db".into(),
            "audit".into(),
        ))
        .await
        .unwrap()
        .unwrap();

        let seen = requests.0.lock().unwrap();
        assert!(seen.len() >= 3, "{seen:?}");
        for (request, token) in seen.iter() {
            assert!(token.is_none(), "{request} sent a session token");
        }
    }
}
