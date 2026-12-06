// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Runs one item operation: read, create, replace, upsert, delete, or patch.
//! The item is found by its id, or by its `_self` link when the customer passed
//! the item as a dict.

use super::partition_key_input::BindingPartitionKey;
use std::future::Future;
use std::sync::Arc;

use pyo3::exceptions::{PyTimeoutError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::PyTuple;

use azure_data_cosmos_driver::{
    driver::CosmosDriver,
    error::CosmosError,
    models::{CosmosOperation, CosmosResponse, ItemReference, PartitionKey},
};

use super::container_metadata::{metadata_error, metadata_error_with_attempts};
use super::deadline::with_operation_timeout;
use super::driver_runner::{
    run_prepared_driver_operation_async, run_prepared_driver_operation_sync, ResponseTupleConverter,
};
use super::request::{
    build_operation_options, parse_container_link, with_request_ids, RequestHeadersAndOptions,
};
use super::response::resolved_response_converter;
#[cfg(feature = "test-probes")]
use super::response::tuple_from_result_with_fault_diagnostics;

/// Which item to use: by id, or by its `_self` link.
pub(crate) enum ItemTarget {
    Name(String),
    SelfLink {
        database: String,
        container: String,
        item: String,
        /// True when the link uses resource IDs instead of names.
        by_rid: bool,
    },
}

impl From<String> for ItemTarget {
    fn from(id: String) -> Self {
        Self::Name(id)
    }
}

impl From<&str> for ItemTarget {
    fn from(id: &str) -> Self {
        Self::Name(id.to_owned())
    }
}

impl ItemTarget {
    /// Reads a `_self` link such as `dbs/<db>/colls/<container>/docs/<item>`.
    pub(crate) fn from_self_link(link: &str) -> PyResult<Self> {
        let parts: Vec<_> = link.trim_matches('/').split('/').collect();
        match parts.as_slice() {
            ["dbs", database, "colls", container, "docs", item]
                if !database.is_empty() && !container.is_empty() && !item.is_empty() =>
            {
                Ok(Self::SelfLink {
                    database: (*database).to_owned(),
                    container: (*container).to_owned(),
                    item: (*item).to_owned(),
                    by_rid: azure_data_cosmos_driver::models::is_database_rid(database),
                })
            }
            _ => Err(PyValueError::new_err(
                "Item target _self must identify 'dbs/<db>/colls/<container>/docs/<item>'",
            )),
        }
    }
}

type ItemResult = PyResult<Result<CosmosResponse, CosmosError>>;

/// Picks the response builder for an item call. A test-probes build can also
/// ask for fault diagnostics, but not together with attempt details.
fn item_converter(
    include_attempts: bool,
    #[cfg(feature = "test-probes")] include_fault_diagnostics: bool,
) -> PyResult<ResponseTupleConverter<ItemResult>> {
    #[cfg(feature = "test-probes")]
    if include_fault_diagnostics {
        if include_attempts {
            return Err(PyValueError::new_err(
                "Select either attempt telemetry or fault diagnostics",
            ));
        }
        return Ok(|py, result| tuple_from_result_with_fault_diagnostics(py, result?));
    }
    Ok(resolved_response_converter(include_attempts))
}

/// Reads the container link and partition key, and returns the item operation
/// with the call's time limit applied. Shared by the sync and async versions.
fn timed_item_future(
    driver: Arc<CosmosDriver>,
    container_link: &str,
    partition_key_input: BindingPartitionKey,
    item_target: ItemTarget,
    body_bytes: Vec<u8>,
    modifiers: RequestHeadersAndOptions,
    honor_content_response: bool,
    include_attempts: bool,
    build_op: impl FnOnce(ItemReference, Vec<u8>) -> CosmosOperation + Send,
) -> PyResult<impl Future<Output = PyResult<ItemResult>> + Send> {
    let (database_name, container_name) = parse_container_link(container_link)?;
    let partition_key = partition_key_input.into_item_key()?;
    Ok(with_operation_timeout(
        modifiers.remaining_binding_timeout,
        execute_item_on_driver(
            driver,
            database_name,
            container_name,
            partition_key,
            item_target,
            body_bytes,
            modifiers,
            honor_content_response,
            include_attempts,
            build_op,
        ),
    ))
}

/// Runs one item operation and waits for the result. The container lookup and
/// the request share one time limit. Python's global interpreter lock (GIL) is
/// released while waiting.
pub(crate) fn execute_item_operation_sync<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    container_link: &str,
    partition_key_input: BindingPartitionKey,
    modifiers: RequestHeadersAndOptions,
    item_target: ItemTarget,
    body_bytes: Vec<u8>,
    operation_name: &str,
    honor_content_response: bool,
    include_attempts: bool,
    #[cfg(feature = "test-probes")] include_fault_diagnostics: bool,
    build_op: impl FnOnce(ItemReference, Vec<u8>) -> CosmosOperation + Send,
) -> PyResult<Bound<'py, PyTuple>> {
    let convert_response = item_converter(
        include_attempts,
        #[cfg(feature = "test-probes")]
        include_fault_diagnostics,
    )?;
    run_prepared_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            let future = timed_item_future(
                driver,
                container_link,
                partition_key_input,
                item_target,
                body_bytes,
                modifiers,
                honor_content_response,
                include_attempts,
                build_op,
            )?;
            Ok(async move { future.await? })
        },
        convert_response,
    )
}

/// Same as `execute_item_operation_sync`, but returns an awaitable. Input
/// errors are raised right away. If the awaitable is cancelled, the operation
/// is cancelled too. A request already sent to the service backend may still
/// complete there.
pub(crate) fn execute_item_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    container_link: &str,
    partition_key_input: BindingPartitionKey,
    modifiers: RequestHeadersAndOptions,
    item_target: ItemTarget,
    body_bytes: Vec<u8>,
    operation_name: &str,
    honor_content_response: bool,
    include_attempts: bool,
    #[cfg(feature = "test-probes")] include_fault_diagnostics: bool,
    #[cfg(feature = "test-probes")] lifecycle_probe: Option<Arc<std::sync::atomic::AtomicU8>>,
    build_op: impl FnOnce(ItemReference, Vec<u8>) -> CosmosOperation + Send + 'static,
) -> PyResult<Bound<'py, PyAny>> {
    let convert_response = item_converter(
        include_attempts,
        #[cfg(feature = "test-probes")]
        include_fault_diagnostics,
    )?;
    run_prepared_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            let future = timed_item_future(
                driver,
                container_link,
                partition_key_input,
                item_target,
                body_bytes,
                modifiers,
                honor_content_response,
                include_attempts,
                build_op,
            )?;
            #[cfg(feature = "test-probes")]
            let future = super::lifecycle::LifecycleFuture::new(future, lifecycle_probe)?.run();
            Ok(async move { future.await? })
        },
        convert_response,
    )
}

/// Looks up the container, gets the partition key (from the body if none was
/// given), builds the request, and sends it. A failed lookup is raised as a
/// Python error, so it can't be mistaken for the item's response.
fn execute_item_on_driver(
    driver: Arc<CosmosDriver>,
    database_name: String,
    container_name: String,
    partition_key: Option<PartitionKey>,
    item_target: ItemTarget,
    body_bytes: Vec<u8>,
    modifiers: RequestHeadersAndOptions,
    honor_content_response: bool,
    include_attempts: bool,
    build_op: impl FnOnce(ItemReference, Vec<u8>) -> CosmosOperation + Send,
) -> impl Future<Output = ItemResult> + Send {
    let deadline = modifiers
        .remaining_binding_timeout
        .map(|timeout| tokio::time::Instant::now() + timeout);
    // Boxed so the timeout and test-probe futures stay small.
    Box::pin(async move {
        let resolution_options = build_operation_options(
            None,
            modifiers.excluded_regions_value.clone(),
            modifiers.configured_driver_timeout_policy.clone(),
            None,
            None,
            modifiers.utf8_decoding_mode,
            None,
            Default::default(),
        );
        let container = match &item_target {
            ItemTarget::Name(_) => {
                driver
                    .resolve_container(&database_name, &container_name, resolution_options)
                    .await
            }
            ItemTarget::SelfLink {
                container,
                by_rid: true,
                ..
            } => {
                driver
                    .resolve_container_by_rid(container, resolution_options)
                    .await
            }
            ItemTarget::SelfLink {
                database,
                container,
                ..
            } => {
                driver
                    .resolve_container(database, container, resolution_options)
                    .await
            }
        }
        .map_err(|error| {
            Python::with_gil(|py| {
                if include_attempts {
                    metadata_error_with_attempts(py, error)
                } else {
                    metadata_error(py, error)
                }
            })
        })?;
        if let ItemTarget::SelfLink {
            database,
            by_rid: true,
            ..
        } = &item_target
        {
            if container.database_rid() != database {
                return Err(PyValueError::new_err(
                    "The item's _self value names a container that is not in the database it names.",
                ));
            }
        }
        let partition_key = match partition_key {
            Some(key) => key,
            None => super::request::extract_partition_key_from_body(
                container.partition_key_definition(),
                &body_bytes,
            )?,
        };
        // Stop if the time ran out during the lookup or while reading the key
        // from the body, so a request is not started late.
        if deadline.is_some_and(|deadline| tokio::time::Instant::now() >= deadline) {
            return Err(PyTimeoutError::new_err(
                "The operation timed out before the request was sent.",
            ));
        }
        let item_ref = match item_target {
            ItemTarget::Name(id) => ItemReference::from_name(&container, partition_key, id),
            ItemTarget::SelfLink {
                item, by_rid: true, ..
            } => ItemReference::from_rid(&container, partition_key, item),
            ItemTarget::SelfLink { item, .. } => {
                ItemReference::from_name(&container, partition_key, item)
            }
        };
        let op = with_request_ids(
            build_op(item_ref, body_bytes),
            modifiers.activity_header,
            modifiers.session_header,
        );

        // no_response=True only applies to writes; delete / read pass
        // honor_content_response=false and keep the driver default.
        let content_response = if honor_content_response {
            Some(modifiers.content_response_on_write)
        } else {
            None
        };
        let read_consistency = if op.is_read_only() {
            modifiers.read_consistency_strategy
        } else {
            None
        };
        let mut options = build_operation_options(
            content_response,
            modifiers.excluded_regions_value,
            modifiers.configured_driver_timeout_policy,
            modifiers.availability_strategy,
            modifiers.throughput_control,
            modifiers.utf8_decoding_mode,
            read_consistency,
            modifiers.custom_headers,
        );
        options.patch_strategy = modifiers.patch_strategy;

        Ok(driver.execute_singleton_operation(op, options).await)
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::wire::response::{tuple_from_resolved_result_with_attempts, tuple_from_result};
    use azure_core::http::{headers::HeaderName, headers::HeaderValue, Method, Request, Url};
    use azure_data_cosmos_driver::{
        in_memory_emulator::{
            ConsistencyLevel, ContainerConfig, InMemoryEmulatorHttpClient, RequestObserver,
            VirtualAccountConfig, VirtualRegion, WriteMode,
        },
        models::{
            AccountReference, FeedRange, PartitionKeyDefinition, PartitionKeyVersion, ResponseBody,
        },
        options::{
            BinaryEncodingOptions, ContentResponseOnWrite, DriverOptions, OperationOptionsBuilder,
            PriorityLevel, Region, ThroughputControlOptionsBuilder,
        },
    };
    use pyo3::types::PyDict;
    use std::sync::Mutex;

    #[derive(Debug, Default)]
    struct MetadataRequests(Mutex<Vec<(String, String)>>);

    impl RequestObserver for MetadataRequests {
        fn on_request(&self, request: &Request) {
            let path = request.url().path();
            if request.method() == Method::Get
                && (path.ends_with("/colls/baseline") || path.ends_with("/colls/excluded"))
            {
                assert!(request
                    .headers()
                    .get_optional_str(&HeaderName::from_static("if-match"))
                    .is_none());
                self.0.lock().unwrap().push((
                    path.to_owned(),
                    request.url().host_str().unwrap().to_owned(),
                ));
            }
        }
    }

    #[derive(Debug, Default)]
    struct ReplacementPaths(Mutex<Vec<String>>);

    impl RequestObserver for ReplacementPaths {
        fn on_request(&self, request: &Request) {
            if request.method() == Method::Put && request.url().path().contains("/docs/") {
                self.0.lock().unwrap().push(request.url().path().to_owned());
            }
        }
    }

    #[tokio::test]
    async fn throughput_controls_override_driver_defaults_without_mutating_later_calls() {
        #[derive(Debug, Default)]
        struct ThroughputHeaders(Mutex<Vec<(String, String)>>);

        impl RequestObserver for ThroughputHeaders {
            fn on_request(&self, request: &Request) {
                if request.method() == Method::Post
                    && request.url().path().trim_end_matches('/') == "/dbs/db/colls/orders/docs"
                {
                    let header = |name| {
                        request
                            .headers()
                            .get_optional_str(&HeaderName::from_static(name))
                            .unwrap()
                            .to_owned()
                    };
                    self.0.lock().unwrap().push((
                        header("x-ms-cosmos-priority-level"),
                        header("x-ms-cosmos-throughput-bucket"),
                    ));
                }
            }
        }

        crate::test_support::prepare_python();
        let url = Url::parse("https://throughput-options.emulator.local").unwrap();
        let observed = Arc::new(ThroughputHeaders::default());
        let emulator = Arc::new(
            InMemoryEmulatorHttpClient::new(
                VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                    .unwrap(),
            )
            .with_request_observer(observed.clone()),
        );
        emulator.store().create_database("db");
        emulator.store().create_container(
            "db",
            "orders",
            PartitionKeyDefinition::from("/customerId"),
        );
        let defaults = OperationOptionsBuilder::new()
            .with_throughput_control(
                ThroughputControlOptionsBuilder::new()
                    .with_priority_level(PriorityLevel::High)
                    .with_throughput_bucket(9)
                    .build(),
            )
            .build();
        let runtime = emulator.runtime_builder().build().await.unwrap();
        let driver = runtime
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
                    .with_operation_options(defaults)
                    .build(),
            )
            .await
            .unwrap();
        for (index, (priority, bucket)) in [
            (Some("Low"), Some(3)),
            (Some("Low"), None),
            (None, Some(0)),
            (None, None),
        ]
        .into_iter()
        .enumerate()
        {
            let request = Python::with_gil(|py| {
                let kwargs = PyDict::new_bound(py);
                let settings = super::super::settings::test_settings(py);
                settings.setattr("priority", priority).unwrap();
                settings.setattr("throughput_bucket", bucket).unwrap();
                kwargs.set_item("protocol_version", 4).unwrap();
                kwargs.set_item("headers", PyDict::new_bound(py)).unwrap();
                kwargs.set_item("settings", settings).unwrap();
                let prepared = py
                    .import_bound("types")
                    .unwrap()
                    .getattr("SimpleNamespace")
                    .unwrap()
                    .call((), Some(&kwargs))
                    .unwrap();
                super::super::settings::extract_settings(&prepared).unwrap()
            });
            let id = format!("order-{index}");
            let response = execute_item_on_driver(
                driver.clone(),
                "db".into(),
                "orders".into(),
                Some(PartitionKey::from("customer-17")),
                id.clone().into(),
                serde_json::to_vec(&serde_json::json!({
                    "id": id, "customerId": "customer-17",
                }))
                .unwrap(),
                request,
                true,
                false,
                |item, body| CosmosOperation::create_item(item).with_body(body),
            )
            .await
            .unwrap()
            .unwrap();
            assert!(response.status().is_success());
        }
        assert_eq!(
            *observed.0.lock().unwrap(),
            vec![
                ("Low".to_owned(), "3".to_owned()),
                ("Low".to_owned(), "9".to_owned()),
                ("High".to_owned(), "0".to_owned()),
                ("High".to_owned(), "9".to_owned()),
            ],
        );
    }

    #[tokio::test]
    #[ignore = "driver-gap: retry does not re-extract the partition key after container recreation"]
    async fn recreated_container_refresh_extracts_missing_body_key_again() {
        #[derive(Debug, Default)]
        struct WriteKeys(Mutex<Vec<String>>);

        impl RequestObserver for WriteKeys {
            fn on_request(&self, request: &Request) {
                if request.method() == Method::Post
                    && request.url().path().trim_end_matches('/') == "/dbs/db/colls/orders/docs"
                {
                    let key = request
                        .headers()
                        .get_optional_str(&HeaderName::from_static("x-ms-documentdb-partitionkey"))
                        .unwrap();
                    self.0.lock().unwrap().push(key.to_owned());
                }
            }
        }

        crate::test_support::prepare_python();
        let url = Url::parse("https://recreated-key.emulator.local").unwrap();
        let keys = Arc::new(WriteKeys::default());
        let emulator = Arc::new(
            InMemoryEmulatorHttpClient::new(
                VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                    .unwrap(),
            )
            .with_request_observer(keys.clone()),
        );
        emulator.store().create_database("db");
        emulator.store().create_container(
            "db",
            "orders",
            PartitionKeyDefinition::from("/customerId"),
        );
        let runtime = emulator.runtime_builder().build().await.unwrap();
        let driver = runtime
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(
                    url.clone(),
                    "ZW11bGF0b3Ita2V5",
                ))
                .build(),
            )
            .await
            .unwrap();
        let original = driver
            .resolve_container("db", "orders", Default::default())
            .await
            .unwrap();
        let admin_runtime = emulator.runtime_builder().build().await.unwrap();
        let admin = admin_runtime
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
                    .build(),
            )
            .await
            .unwrap();
        admin
            .execute_singleton_operation(
                CosmosOperation::delete_container(original.clone()),
                Default::default(),
            )
            .await
            .unwrap();
        emulator
            .store()
            .create_container("db", "orders", PartitionKeyDefinition::from("/region"));
        let created = execute_item_on_driver(
            driver.clone(),
            "db".into(),
            "orders".into(),
            None,
            "order-42".into(),
            br#"{"id":"order-42","region":"West US"}"#.to_vec(),
            RequestHeadersAndOptions::for_tests(),
            true,
            false,
            |item, body| CosmosOperation::create_item(item).with_body(body),
        )
        .await
        .unwrap()
        .expect("the original create call must recover after container recreation");
        assert!(created.status().is_success());
        assert_eq!(*keys.0.lock().unwrap(), vec!["[{}]", "[\"West US\"]"]);
        let read = execute_item_on_driver(
            driver,
            "db".into(),
            "orders".into(),
            Some(PartitionKey::from("West US")),
            "order-42".into(),
            Vec::new(),
            RequestHeadersAndOptions::for_tests(),
            false,
            false,
            |item, _| CosmosOperation::read_item(item),
        )
        .await
        .unwrap()
        .unwrap();
        let ResponseBody::Bytes(body) = read.body() else {
            panic!("Expected JSON order");
        };
        assert_eq!(
            serde_json::from_slice::<serde_json::Value>(body).unwrap()["region"],
            "West US"
        );
    }

    #[derive(Debug, Default)]
    struct CreateSessionRequests {
        partition_map_reads: Mutex<usize>,
        item_tokens: Mutex<Vec<Option<String>>>,
    }

    impl RequestObserver for CreateSessionRequests {
        fn on_request(&self, request: &Request) {
            if request.url().path().contains("/pkranges") {
                *self.partition_map_reads.lock().unwrap() += 1;
            }
            if request.url().path().contains("/docs") {
                self.item_tokens.lock().unwrap().push(
                    request
                        .headers()
                        .get_optional_str(&HeaderName::from_static("x-ms-session-token"))
                        .map(str::to_owned),
                );
            }
        }
    }

    #[tokio::test]
    async fn create_uses_lazy_resolution_and_driver_cached_session_policy() {
        crate::test_support::prepare_python();
        for write_mode in [WriteMode::Single, WriteMode::Multi] {
            let url = Url::parse("https://create-session.emulator.local").unwrap();
            let observed = Arc::new(CreateSessionRequests::default());
            let config = VirtualAccountConfig::new(vec![
                VirtualRegion::new("East US", url.clone()),
                VirtualRegion::new(
                    "West US",
                    Url::parse("https://create-session-west.emulator.local").unwrap(),
                ),
            ])
            .unwrap()
            .with_write_mode(write_mode)
            .with_consistency(ConsistencyLevel::Session);
            let emulator = Arc::new(
                InMemoryEmulatorHttpClient::new(config).with_request_observer(observed.clone()),
            );
            emulator.store().create_database("db");
            emulator.store().create_container(
                "db",
                "orders",
                PartitionKeyDefinition::from("/customerId"),
            );
            let runtime = emulator.runtime_builder().build().await.unwrap();
            let driver = runtime
                .create_driver(
                    DriverOptions::builder(AccountReference::with_account_key(
                        url,
                        "ZW11bGF0b3Ita2V5",
                    ))
                    .with_partition_failover_options(
                        crate::runtime::partition_failover_options().unwrap(),
                    )
                    .build(),
                )
                .await
                .unwrap();
            driver
                .resolve_container("db", "orders", Default::default())
                .await
                .unwrap();
            assert_eq!(*observed.partition_map_reads.lock().unwrap(), 0);

            let mut saved_token = None;
            for (index, id) in ["first", "cached", "explicit"].into_iter().enumerate() {
                let mut options = RequestHeadersAndOptions::for_tests();
                if index == 2 {
                    options.session_header = saved_token.clone();
                }
                let created = execute_item_on_driver(
                    driver.clone(),
                    "db".into(),
                    "orders".into(),
                    None,
                    id.into(),
                    serde_json::to_vec(&serde_json::json!({
                        "id": id, "customerId": "customer-17"
                    }))
                    .unwrap(),
                    options,
                    true,
                    false,
                    |item, body| CosmosOperation::create_item(item).with_body(body),
                )
                .await
                .unwrap()
                .unwrap();
                if index == 0 {
                    saved_token = Some(
                        created
                            .headers()
                            .session_token
                            .as_ref()
                            .unwrap()
                            .to_string(),
                    );
                }
            }
            execute_item_on_driver(
                driver,
                "db".into(),
                "orders".into(),
                Some(PartitionKey::from("customer-17")),
                "first".into(),
                Vec::new(),
                RequestHeadersAndOptions::for_tests(),
                false,
                false,
                |item, _| CosmosOperation::read_item(item),
            )
            .await
            .unwrap()
            .unwrap();
            let tokens = observed.item_tokens.lock().unwrap();
            assert_eq!(tokens.len(), 4);
            assert!(tokens[0].is_none());
            assert_eq!(tokens[1].is_some(), write_mode == WriteMode::Multi);
            assert_eq!(
                tokens[2], saved_token,
                "Explicit tokens remain a separate compatibility gap"
            );
            assert!(
                tokens[3].is_some(),
                "The driver must still retain tokens for reads"
            );
        }
    }

    #[tokio::test]
    async fn create_v1_keys_match_long_and_unicode_routing_vectors() {
        crate::test_support::prepare_python();
        let url = Url::parse("https://create-v1.emulator.local").unwrap();
        let emulator = Arc::new(InMemoryEmulatorHttpClient::new(
            VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())]).unwrap(),
        ));
        let definition =
            PartitionKeyDefinition::from("/customerId").with_version(PartitionKeyVersion::V1);
        emulator.store().create_database("db");
        emulator.store().create_container_with_config(
            "db",
            "orders",
            definition.clone(),
            ContainerConfig::new()
                .with_partition_count(4)
                .build()
                .unwrap(),
        );
        let runtime = emulator.runtime_builder().build().await.unwrap();
        let driver = runtime
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
                    .with_partition_failover_options(
                        crate::runtime::partition_failover_options().unwrap(),
                    )
                    .with_operation_options(
                        OperationOptionsBuilder::new()
                            .with_binary_encoding(BinaryEncodingOptions::new().with_enabled(false))
                            .build(),
                    )
                    .build(),
            )
            .await
            .unwrap();
        // Expected V1 values from the driver's Java/Python production conformance vectors.
        for (index, (key, expected)) in [
            (
                "a".repeat(1024),
                format!("05C1EB5921F70608{}00", "62".repeat(100)),
            ),
            (
                "caf\u{e9} \u{6771}\u{4eac} \u{1f680}".to_owned(),
                "05C1DF0501C73008646267C4AA21E79EB2E5BBAD21F1A09B8100".to_owned(),
            ),
        ]
        .into_iter()
        .enumerate()
        {
            let id = format!("order-{index}");
            let body = serde_json::to_vec(&serde_json::json!({
                "id": id, "customerId": key
            }))
            .unwrap();
            let created = execute_item_on_driver(
                driver.clone(),
                "db".into(),
                "orders".into(),
                None,
                id.clone().into(),
                body,
                RequestHeadersAndOptions::for_tests(),
                true,
                false,
                |item, body| {
                    let range = FeedRange::for_partition(item.partition_key().clone(), &definition);
                    assert_eq!(range.min_inclusive().to_hex(), expected);
                    CosmosOperation::create_item(item).with_body(body)
                },
            )
            .await
            .unwrap()
            .unwrap();
            assert_eq!(u16::from(created.status().status_code()), 201);
            let read = execute_item_on_driver(
                driver.clone(),
                "db".into(),
                "orders".into(),
                Some(PartitionKey::from(key.clone())),
                id.into(),
                Vec::new(),
                RequestHeadersAndOptions::for_tests(),
                false,
                false,
                |item, _| CosmosOperation::read_item(item),
            )
            .await
            .unwrap()
            .unwrap();
            let ResponseBody::Bytes(body) = read.body() else {
                panic!("Expected order JSON");
            };
            assert_eq!(
                serde_json::from_slice::<serde_json::Value>(body).unwrap()["customerId"],
                key
            );
        }
    }

    #[derive(Debug, Default)]
    struct CreateRequests {
        metadata_reads: Mutex<usize>,
        writes: Mutex<Vec<Option<String>>>,
        container_rids: Mutex<Vec<String>>,
    }

    #[tokio::test]
    async fn create_quoted_key_paths_preserve_partition_key_headers() {
        #[derive(Debug, Default)]
        struct Keys(Mutex<Vec<String>>);
        impl RequestObserver for Keys {
            fn on_request(&self, request: &Request) {
                if request.method() == Method::Post
                    && request
                        .url()
                        .path()
                        .trim_end_matches('/')
                        .ends_with("/docs")
                {
                    self.0.lock().unwrap().push(
                        request
                            .headers()
                            .get_optional_str(&HeaderName::from_static(
                                "x-ms-documentdb-partitionkey",
                            ))
                            .expect("Create must send its extracted key")
                            .to_owned(),
                    );
                }
            }
        }
        crate::test_support::prepare_python();
        let cases: Vec<serde_json::Value> = serde_json::from_str(include_str!(
            "../../../tests/create_item/partition_key_reference_cases.json"
        ))
        .unwrap();
        for case in cases {
            for suppressed in [false, true] {
                let url = Url::parse("https://quoted-keys.emulator.local").unwrap();
                let observed = Arc::new(Keys::default());
                let emulator = Arc::new(
                    InMemoryEmulatorHttpClient::new(
                        VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                            .unwrap(),
                    )
                    .with_request_observer(observed.clone()),
                );
                emulator.store().create_database("db");
                emulator.store().create_container(
                    "db",
                    "orders",
                    serde_json::from_value::<PartitionKeyDefinition>(case["definition"].clone())
                        .unwrap(),
                );
                let runtime = emulator.runtime_builder().build().await.unwrap();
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
                let mut options = RequestHeadersAndOptions::for_tests();
                options.content_response_on_write = if suppressed {
                    ContentResponseOnWrite::Disabled
                } else {
                    ContentResponseOnWrite::Enabled
                };
                let response = execute_item_on_driver(
                    driver,
                    "db".into(),
                    "orders".into(),
                    None,
                    case["body"]["id"].as_str().unwrap().into(),
                    serde_json::to_vec(&case["body"]).unwrap(),
                    options,
                    true,
                    false,
                    |item, body| CosmosOperation::create_item(item).with_body(body),
                )
                .await
                .unwrap();
                assert_eq!(
                    *observed.0.lock().unwrap(),
                    vec![case["header"].as_str().unwrap()],
                    "case {}, suppressed={suppressed}",
                    case["name"]
                );
                // The in-memory emulator rejects object leaves and scalar
                // intermediates instead of treating them as undefined. Public
                // service tests require success; this test still pins their [{}].
                if matches!(
                    case["name"].as_str().unwrap(),
                    "hash-object-leaf" | "hash-missing-descendant"
                ) {
                    assert_eq!(u16::from(response.unwrap_err().status().status_code()), 400);
                } else {
                    assert_eq!(u16::from(response.unwrap().status().status_code()), 201);
                }
            }
        }
    }

    #[tokio::test]
    async fn create_compact_utf8_preserves_body_bytes_and_escaped_key_rust() {
        #[derive(Debug, Default)]
        struct Writes(Mutex<Vec<(Vec<u8>, String)>>);
        impl RequestObserver for Writes {
            fn on_request(&self, request: &Request) {
                if request.method() == Method::Post && request.url().path().ends_with("/docs") {
                    self.0.lock().unwrap().push((
                        azure_core::Bytes::from(request.body()).to_vec(),
                        request
                            .headers()
                            .get_optional_str(&HeaderName::from_static(
                                "x-ms-documentdb-partitionkey",
                            ))
                            .unwrap()
                            .to_owned(),
                    ));
                }
            }
        }
        crate::test_support::prepare_python();
        let url = Url::parse("https://compact-body.emulator.local").unwrap();
        let observed = Arc::new(Writes::default());
        let emulator = Arc::new(
            InMemoryEmulatorHttpClient::new(
                VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                    .unwrap(),
            )
            .with_request_observer(observed.clone()),
        );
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
        for (id, body) in [
            ("compact", r#"{"id":"compact","pk":"日本","content":"create café 日本 🎉"}"#.as_bytes()),
            ("escaped", br#"{"id":"escaped","pk":"\u65e5\u672c","content":"create caf\u00e9 \u65e5\u672c \ud83c\udf89"}"#.as_slice()),
        ] {
            let response = execute_item_on_driver(
                driver.clone(), "db".into(), "orders".into(), None, id.into(), body.to_vec(),
                RequestHeadersAndOptions::for_tests(), true, false,
                |item, body| CosmosOperation::create_item(item).with_body(body),
            ).await.unwrap().unwrap();
            assert_eq!(u16::from(response.status().status_code()), 201);
            assert_eq!(
                observed.0.lock().unwrap().pop().unwrap(),
                (body.to_vec(), "[\"\\u65e5\\u672c\"]".to_owned()),
            );
            assert!(observed.0.lock().unwrap().is_empty());
        }
    }

    #[derive(Debug, Default)]
    struct FilteredPatchRequests(Mutex<Vec<(Method, Vec<u8>)>>);

    impl RequestObserver for FilteredPatchRequests {
        fn on_request(&self, request: &Request) {
            if request.url().path().contains("/docs") {
                self.0.lock().unwrap().push((
                    request.method(),
                    azure_core::Bytes::from(request.body()).to_vec(),
                ));
            }
        }
    }

    #[tokio::test]
    async fn filtered_increment_reaches_transport_as_patch_with_condition() {
        crate::test_support::prepare_python();
        let url = Url::parse("https://filtered-patch.emulator.local").unwrap();
        let observed = Arc::new(FilteredPatchRequests::default());
        let emulator = Arc::new(
            InMemoryEmulatorHttpClient::new(
                VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                    .unwrap(),
            )
            .with_request_observer(observed.clone()),
        );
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
        let container = driver
            .resolve_container("db", "orders", Default::default())
            .await
            .unwrap();
        driver
            .execute_singleton_operation(
                CosmosOperation::create_item(ItemReference::from_name(
                    &container,
                    PartitionKey::from("pk"),
                    "item",
                ))
                .with_body(br#"{"id":"item","pk":"pk","n":0}"#.to_vec()),
                Default::default(),
            )
            .await
            .unwrap();
        observed.0.lock().unwrap().clear();
        let body = br#"{"condition":"FROM c WHERE c.n = 0","operations":[{"op":"incr","path":"/n","value":1}]}"#;
        let mut settings = RequestHeadersAndOptions::for_tests();
        settings.patch_strategy =
            Some(azure_data_cosmos_driver::options::PatchStrategy::ServerSide);
        let _response = execute_item_on_driver(
            driver,
            "db".into(),
            "orders".into(),
            Some(PartitionKey::from("pk")),
            "item".into(),
            body.to_vec(),
            settings,
            true,
            false,
            |item, body| CosmosOperation::patch_item(item).with_body(body),
        )
        .await
        .unwrap();
        // This checks transport selection, not the emulator's SQL condition semantics.
        assert_eq!(
            *observed.0.lock().unwrap(),
            vec![(Method::Patch, body.to_vec())]
        );
    }

    #[derive(Debug, Default)]
    struct SurrogateBodyRequests(Mutex<Vec<Vec<u8>>>);

    impl RequestObserver for SurrogateBodyRequests {
        fn on_request(&self, request: &Request) {
            if matches!(request.method(), Method::Post | Method::Put)
                && request.url().path().contains("/docs")
            {
                assert_eq!(
                    request
                        .headers()
                        .get_optional_str(&HeaderName::from_static("x-ms-documentdb-partitionkey"),),
                    Some("[\"customer-17\"]"),
                );
                self.0
                    .lock()
                    .unwrap()
                    .push(azure_core::Bytes::from(request.body()).to_vec());
            }
        }
    }

    #[tokio::test]
    async fn surrogate_bodies_reach_write_transport_without_reencoding() {
        crate::test_support::prepare_python();
        let url = Url::parse("https://surrogate-body.emulator.local").unwrap();
        let observed = Arc::new(SurrogateBodyRequests::default());
        let emulator = Arc::new(
            InMemoryEmulatorHttpClient::new(
                VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                    .unwrap(),
            )
            .with_request_observer(observed.clone()),
        );
        emulator.store().create_database("db");
        emulator.store().create_container(
            "db",
            "orders",
            PartitionKeyDefinition::from("/customerId"),
        );
        let runtime = emulator.runtime_builder().build().await.unwrap();
        let driver = runtime
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
                    .with_partition_failover_options(
                        crate::runtime::partition_failover_options().unwrap(),
                    )
                    .build(),
            )
            .await
            .unwrap();
        let body = br#"{"id":"order-42","customerId":"customer-17","note":"\ud800","nested":{"\udfff":"\udfff"}}"#;
        let id = super::super::request::extract_item_id(body).unwrap();
        for build in [
            CosmosOperation::create_item as fn(ItemReference) -> CosmosOperation,
            CosmosOperation::upsert_item,
            CosmosOperation::replace_item,
        ] {
            let result = execute_item_on_driver(
                driver.clone(),
                "db".into(),
                "orders".into(),
                None,
                id.clone().into(),
                body.to_vec(),
                RequestHeadersAndOptions::for_tests(),
                true,
                false,
                |item, body| build(item).with_body(body),
            )
            .await
            .expect("Unrelated surrogates must not fail request preparation");
            // The emulator's own JSON parser rejects the body. That service
            // error must come back as the item result, not as an error from
            // preparing the request.
            assert_eq!(u16::from(result.unwrap_err().status().status_code()), 400);
        }
        assert_eq!(*observed.0.lock().unwrap(), vec![body.to_vec(); 3]);
    }

    impl RequestObserver for CreateRequests {
        fn on_request(&self, request: &Request) {
            let header = |name| {
                request
                    .headers()
                    .get_optional_str(&HeaderName::from_static(name))
            };
            if request.method() == Method::Get && request.url().path() == "/dbs/db/colls/orders" {
                *self.metadata_reads.lock().unwrap() += 1;
                assert!(header("x-ms-test-create").is_none());
                assert!(header("x-ms-cosmos-priority-level").is_none());
                assert!(header("prefer").is_none());
            }
            if request.method() == Method::Post
                && request.url().path().trim_end_matches('/') == "/dbs/db/colls/orders/docs"
            {
                assert_eq!(
                    header("x-ms-documentdb-partitionkey"),
                    Some("[\"customer-17\"]")
                );
                assert_eq!(header("x-ms-test-create"), Some("orders"));
                assert_eq!(header("x-ms-cosmos-priority-level"), Some("High"));
                self.container_rids.lock().unwrap().push(
                    header("x-ms-cosmos-intended-collection-rid")
                        .expect("Create must use the resolved container identity")
                        .to_owned(),
                );
                self.writes
                    .lock()
                    .unwrap()
                    .push(header("prefer").map(str::to_owned));
            }
        }
    }

    #[tokio::test]
    async fn create_preserves_duplicate_error_body_and_minimal_response_headers() {
        crate::test_support::prepare_python();
        let url = Url::parse("https://create-review.emulator.local").unwrap();
        let observed = Arc::new(CreateRequests::default());
        let emulator = Arc::new(
            InMemoryEmulatorHttpClient::new(
                VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                    .unwrap(),
            )
            .with_request_observer(observed.clone()),
        );
        emulator.store().create_database("db");
        emulator.store().create_container(
            "db",
            "orders",
            PartitionKeyDefinition::new(vec!["/customerId".into()]),
        );
        let runtime = emulator.runtime_builder().build().await.unwrap();
        let driver = runtime
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
                    .build(),
            )
            .await
            .unwrap();
        for (id, minimal, expected_status) in [
            ("order-17", false, 201),
            ("order-18", true, 201),
            ("order-17", false, 409),
        ] {
            let mut options = RequestHeadersAndOptions::for_tests();
            options.content_response_on_write = if minimal {
                ContentResponseOnWrite::Disabled
            } else {
                ContentResponseOnWrite::Enabled
            };
            for (name, value) in [
                ("x-ms-test-create", "orders"),
                ("x-ms-cosmos-priority-level", "High"),
            ] {
                options.custom_headers.insert(
                    HeaderName::from_static(name),
                    HeaderValue::from_static(value),
                );
            }
            let body =
                serde_json::to_vec(&serde_json::json!({"id": id, "customerId": "customer-17"}))
                    .unwrap();
            let result = execute_item_on_driver(
                driver.clone(),
                "db".into(),
                "orders".into(),
                None,
                id.into(),
                body,
                options,
                true,
                false,
                |item, body| CosmosOperation::create_item(item).with_body(body),
            )
            .await
            .unwrap();
            match &result {
                Ok(response) => {
                    assert_eq!(u16::from(response.status().status_code()), expected_status);
                    assert!(response.headers().request_charge.is_some());
                    assert!(response.headers().etag.is_some());
                    assert!(response.headers().session_token.is_some());
                    if minimal {
                        assert!(matches!(response.body(), ResponseBody::NoPayload));
                    } else {
                        let ResponseBody::Bytes(body) = response.body() else {
                            panic!("Expected created item body");
                        };
                        let item: serde_json::Value = serde_json::from_slice(body).unwrap();
                        assert_eq!(item["id"], id);
                    }
                }
                Err(error) => {
                    assert_eq!(expected_status, 409);
                    assert_eq!(u16::from(error.status().status_code()), 409);
                    assert!(error.response().is_some());
                }
            }
            Python::with_gil(|py| {
                let envelope = tuple_from_resolved_result_with_attempts(py, result).unwrap();
                let response = envelope.get_item(0).unwrap();
                let response = response.downcast::<PyTuple>().unwrap();
                assert_eq!(
                    response.get_item(0).unwrap().extract::<u16>().unwrap(),
                    expected_status
                );
                let attempts = envelope.get_item(1).unwrap().get_item("attempts").unwrap();
                assert!(attempts.len().unwrap() > 0);
                let last = attempts.get_item(attempts.len().unwrap() - 1).unwrap();
                assert_eq!(
                    last.get_item("driver_status_code")
                        .unwrap()
                        .extract::<u16>()
                        .unwrap(),
                    expected_status
                );
                let body = response.get_item(3).unwrap().extract::<Vec<u8>>().unwrap();
                if minimal {
                    assert!(body.is_empty());
                } else {
                    let body: serde_json::Value = serde_json::from_slice(&body).unwrap();
                    if expected_status == 409 {
                        assert!(body["message"].is_string() || body["Message"].is_string());
                    } else {
                        assert_eq!(body["id"], id);
                    }
                }
            });
        }
        assert_eq!(*observed.metadata_reads.lock().unwrap(), 1);
        assert_eq!(
            *observed.writes.lock().unwrap(),
            vec![None, Some("return=minimal".into()), None],
        );
        let container = driver
            .resolve_container("db", "orders", Default::default())
            .await
            .unwrap();
        assert_eq!(
            *observed.container_rids.lock().unwrap(),
            vec![container.rid().to_string(); 3],
        );
    }

    #[tokio::test(start_paused = true)]
    async fn create_lookup_and_write_share_one_deadline_rust() {
        use azure_data_cosmos_driver::fault_injection::{
            FaultInjectionConditionBuilder, FaultInjectionResultBuilder, FaultInjectionRuleBuilder,
            FaultOperationType,
        };
        use std::time::Duration;

        crate::test_support::prepare_python();
        for (metadata_ms, write_ms, succeeds, expected_write_hits) in [
            (750, 125, true, 1),
            (1250, 0, false, 0),
            (750, 500, false, 1),
        ] {
            let url = Url::parse("https://create-deadline.emulator.local").unwrap();
            let emulator = Arc::new(InMemoryEmulatorHttpClient::new(
                VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                    .unwrap(),
            ));
            emulator.store().create_database("db");
            emulator
                .store()
                .create_container("db", "orders", PartitionKeyDefinition::from("/pk"));
            let rule = |name, operation, milliseconds| {
                Arc::new(
                    FaultInjectionRuleBuilder::new(
                        name,
                        FaultInjectionResultBuilder::new()
                            .with_delay(Duration::from_millis(milliseconds))
                            .with_probability(1.0)
                            .build(),
                    )
                    .with_condition(
                        FaultInjectionConditionBuilder::new()
                            .with_operation_type(operation)
                            .build(),
                    )
                    .build(),
                )
            };
            let metadata = rule(
                "metadata-delay",
                FaultOperationType::MetadataReadContainer,
                metadata_ms,
            );
            let write = rule("create-delay", FaultOperationType::CreateItem, write_ms);
            let runtime = emulator
                .runtime_builder_with_fault_rules(vec![metadata.clone(), write.clone()])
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
            let budget = Duration::from_secs(1);
            let mut options = RequestHeadersAndOptions::for_tests();
            options.remaining_binding_timeout = Some(budget);
            let started = tokio::time::Instant::now();
            let outcome = with_operation_timeout(
                Some(budget),
                execute_item_on_driver(
                    driver,
                    "db".into(),
                    "orders".into(),
                    None,
                    "order".into(),
                    br#"{"id":"order","pk":"A"}"#.to_vec(),
                    options,
                    true,
                    false,
                    |item, body| CosmosOperation::create_item(item).with_body(body),
                ),
            )
            .await;
            if succeeds {
                assert_eq!(
                    u16::from(outcome.unwrap().unwrap().unwrap().status().status_code()),
                    201,
                );
                assert!(started.elapsed() < budget);
            } else {
                let error = outcome.unwrap_err();
                Python::with_gil(|py| assert!(error.is_instance_of::<PyTimeoutError>(py)));
                assert!(started.elapsed() <= budget + Duration::from_millis(1));
            }
            assert_eq!(metadata.hit_count(), 1);
            assert_eq!(write.hit_count(), expected_write_hits);
        }
    }

    #[tokio::test(start_paused = true)]
    async fn only_unsent_transport_failures_mark_the_error_not_sent_rust() {
        use crate::wire::errors::_DriverTransportError;
        use azure_data_cosmos_driver::fault_injection::{
            FaultInjectionConditionBuilder, FaultInjectionErrorType, FaultInjectionResultBuilder,
            FaultInjectionRuleBuilder, FaultOperationType,
        };

        // A connection failure is recorded as not sent, so Python raises
        // ServiceRequestError. A lost response may have reached the service, so
        // Python keeps ServiceResponseError.
        crate::test_support::prepare_python();
        for (error_type, not_sent) in [
            (FaultInjectionErrorType::ConnectionError, true),
            (FaultInjectionErrorType::ResponseTimeout, false),
        ] {
            let url = Url::parse("https://unsent-read.emulator.local").unwrap();
            let emulator = Arc::new(InMemoryEmulatorHttpClient::new(
                VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                    .unwrap(),
            ));
            emulator.store().create_database("db");
            emulator
                .store()
                .create_container("db", "orders", PartitionKeyDefinition::from("/pk"));
            let fault = Arc::new(
                FaultInjectionRuleBuilder::new(
                    "read-transport-failure",
                    FaultInjectionResultBuilder::new()
                        .with_error(error_type)
                        .with_probability(1.0)
                        .build(),
                )
                .with_condition(
                    FaultInjectionConditionBuilder::new()
                        .with_operation_type(FaultOperationType::ReadItem)
                        .build(),
                )
                .build(),
            );
            let runtime = emulator
                .runtime_builder_with_fault_rules(vec![fault.clone()])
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
            let error = execute_item_on_driver(
                driver,
                "db".into(),
                "orders".into(),
                Some(PartitionKey::from("A")),
                "order".into(),
                Vec::new(),
                RequestHeadersAndOptions::for_tests(),
                false,
                false,
                |item, _| CosmosOperation::read_item(item),
            )
            .await
            .unwrap()
            .unwrap_err();
            assert!(fault.hit_count() > 0, "{error_type:?} was never injected");
            Python::with_gil(|py| {
                // Metadata lookups report the same marker as item operations.
                for (description, result) in [
                    ("item", tuple_from_result(py, Err(error.clone()))),
                    (
                        "feed ranges",
                        crate::wire::response::tuple_from_partition_key_ranges_result(
                            py,
                            Err(error.clone()),
                        ),
                    ),
                    (
                        "partition key feed range",
                        crate::wire::response::tuple_from_feed_range_from_partition_key_result(
                            py,
                            Err(crate::wire::feed_range::FeedRangeFromPartitionKeyError::Cosmos(
                                error.clone(),
                            )),
                        ),
                    ),
                    (
                        "throughput",
                        crate::wire::response::tuple_from_offer_feed_result(
                            py,
                            Err(error.clone()),
                        ),
                    ),
                ] {
                    let py_error = result.unwrap_err();
                    assert!(py_error.is_instance_of::<_DriverTransportError>(py));
                    let marked = py_error
                        .value_bound(py)
                        .getattr("_cosmos_request_not_sent")
                        .map(|value| value.is_truthy().unwrap())
                        .unwrap_or(false);
                    assert_eq!(marked, not_sent, "{error_type:?} {description}");
                }
            });
        }
    }

    #[tokio::test(start_paused = true)]
    async fn create_lost_response_and_post_commit_deadline_preserve_item_rust() {
        use azure_data_cosmos_driver::fault_injection::{
            FaultInjectionConditionBuilder, FaultInjectionErrorType, FaultInjectionResultBuilder,
            FaultInjectionRuleBuilder, FaultOperationType,
        };
        use std::time::Duration;

        #[derive(Debug, Default)]
        struct WriteCount(Mutex<usize>);
        impl RequestObserver for WriteCount {
            fn on_request(&self, request: &Request) {
                if request.method() == Method::Post && request.url().path().ends_with("/docs") {
                    *self.0.lock().unwrap() += 1;
                }
            }
        }

        crate::test_support::prepare_python();
        for (error_type, delay_ms, committed, expires, cancels) in [
            (
                FaultInjectionErrorType::ResponseTimeout,
                0,
                false,
                false,
                false,
            ),
            (
                FaultInjectionErrorType::ResponseTimeoutAfterService,
                0,
                true,
                false,
                false,
            ),
            (
                FaultInjectionErrorType::ResponseTimeoutAfterService,
                2000,
                true,
                true,
                false,
            ),
            (
                FaultInjectionErrorType::ResponseTimeout,
                2000,
                false,
                false,
                true,
            ),
            (
                FaultInjectionErrorType::ResponseTimeoutAfterService,
                2000,
                true,
                false,
                true,
            ),
        ] {
            for suppressed in [false, true] {
                let url = Url::parse("https://lost-create-response.emulator.local").unwrap();
                let observed = Arc::new(WriteCount::default());
                let emulator = Arc::new(
                    InMemoryEmulatorHttpClient::new(
                        VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                            .unwrap(),
                    )
                    .with_request_observer(observed.clone()),
                );
                emulator.store().create_database("db");
                emulator.store().create_container(
                    "db",
                    "orders",
                    PartitionKeyDefinition::from("/pk"),
                );
                let fault = Arc::new(
                    FaultInjectionRuleBuilder::new(
                        "lost-create-response",
                        FaultInjectionResultBuilder::new()
                            .with_error(error_type)
                            .with_delay(Duration::from_millis(delay_ms))
                            .with_probability(1.0)
                            .build(),
                    )
                    .with_condition(
                        FaultInjectionConditionBuilder::new()
                            .with_operation_type(FaultOperationType::CreateItem)
                            .build(),
                    )
                    .build(),
                );
                let runtime = emulator
                    .runtime_builder_with_fault_rules(vec![fault.clone()])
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
                let mut options = RequestHeadersAndOptions::for_tests();
                options.content_response_on_write = if suppressed {
                    ContentResponseOnWrite::Disabled
                } else {
                    ContentResponseOnWrite::Enabled
                };
                let operation = execute_item_on_driver(
                    driver.clone(),
                    "db".into(),
                    "orders".into(),
                    None,
                    "order".into(),
                    br#"{"id":"order","pk":"A","value":"original"}"#.to_vec(),
                    options,
                    true,
                    false,
                    |item, body| CosmosOperation::create_item(item).with_body(body),
                );
                if cancels {
                    let mut pending = Box::pin(operation);
                    let applied = async {
                        while fault.hit_count() == 0 {
                            tokio::time::sleep(Duration::from_millis(1)).await;
                        }
                    };
                    tokio::select! {
                        _ = &mut pending => panic!("Create completed before cancellation"),
                        hit = tokio::time::timeout(Duration::from_secs(1), applied) => {
                            hit.expect("Create never reached the intended cancellation point");
                        }
                    }
                    drop(pending);
                } else {
                    let outcome =
                        with_operation_timeout(Some(Duration::from_secs(1)), operation).await;
                    if expires {
                        let error = outcome.unwrap_err();
                        Python::with_gil(|py| assert!(error.is_instance_of::<PyTimeoutError>(py)));
                    } else {
                        let error = outcome.unwrap().unwrap().unwrap_err();
                        assert_eq!(
                            u16::from(error.status().status_code()),
                            if committed { 409 } else { 503 }
                        );
                    }
                }
                let hits = fault.hit_count();
                assert!(hits > 0);
                let writes = *observed.0.lock().unwrap();
                if committed {
                    assert_eq!(hits, 1, "Only the successful service response is discarded");
                    assert!(writes > 0);
                } else {
                    assert_eq!(writes, 0, "Synthetic faults must not reach storage");
                }
                let read = execute_item_on_driver(
                    driver.clone(),
                    "db".into(),
                    "orders".into(),
                    Some(PartitionKey::from("A")),
                    "order".into(),
                    Vec::new(),
                    RequestHeadersAndOptions::for_tests(),
                    false,
                    false,
                    |item, _| CosmosOperation::read_item(item),
                )
                .await
                .unwrap();
                if committed {
                    let response = read.unwrap();
                    let ResponseBody::Bytes(body) = response.body() else {
                        panic!("Expected persisted item");
                    };
                    assert_eq!(
                        serde_json::from_slice::<serde_json::Value>(body).unwrap()["value"],
                        "original"
                    );
                } else {
                    assert_eq!(u16::from(read.unwrap_err().status().status_code()), 404);
                }
                fault.disable();
                let repeated = execute_item_on_driver(
                    driver.clone(),
                    "db".into(),
                    "orders".into(),
                    None,
                    "order".into(),
                    br#"{"id":"order","pk":"A","value":"replacement"}"#.to_vec(),
                    RequestHeadersAndOptions::for_tests(),
                    true,
                    false,
                    |item, body| CosmosOperation::create_item(item).with_body(body),
                )
                .await
                .unwrap();
                if committed {
                    assert_eq!(u16::from(repeated.unwrap_err().status().status_code()), 409);
                } else {
                    assert_eq!(u16::from(repeated.unwrap().status().status_code()), 201);
                }
                tokio::time::advance(Duration::from_secs(3)).await;
                let response = execute_item_on_driver(
                    driver,
                    "db".into(),
                    "orders".into(),
                    Some(PartitionKey::from("A")),
                    "order".into(),
                    Vec::new(),
                    RequestHeadersAndOptions::for_tests(),
                    false,
                    false,
                    |item, _| CosmosOperation::read_item(item),
                )
                .await
                .unwrap()
                .unwrap();
                let ResponseBody::Bytes(body) = response.body() else {
                    panic!("Expected persisted item after duplicate control");
                };
                assert_eq!(
                    serde_json::from_slice::<serde_json::Value>(body).unwrap()["value"],
                    if committed { "original" } else { "replacement" },
                );
                assert_eq!(fault.hit_count(), hits);
                assert_eq!(*observed.0.lock().unwrap(), writes + 1);
            }
        }
    }

    #[tokio::test]
    #[ignore = "Requires ACCOUNT_HOST/ACCOUNT_KEY and uniquely owned COSMOS_CREATE_FAULT_DATABASE/CONTAINER"]
    async fn create_live_lost_response_and_deadline_preserve_item_rust() {
        use azure_data_cosmos_driver::{
            driver::CosmosDriverRuntime,
            fault_injection::{
                FaultInjectionConditionBuilder, FaultInjectionErrorType,
                FaultInjectionResultBuilder, FaultInjectionRuleBuilder, FaultOperationType,
            },
        };
        use std::time::Duration;

        crate::test_support::prepare_python();
        let endpoint =
            Url::parse(&std::env::var("ACCOUNT_HOST").expect("ACCOUNT_HOST required")).unwrap();
        let key = std::env::var("ACCOUNT_KEY").expect("ACCOUNT_KEY required");
        let database =
            std::env::var("COSMOS_CREATE_FAULT_DATABASE").expect("Owned database required");
        let container =
            std::env::var("COSMOS_CREATE_FAULT_CONTAINER").expect("Owned container required");
        assert!(
            database.starts_with("create_lost_"),
            "Refuse non-test database"
        );
        assert!(
            container.starts_with("orders_"),
            "Refuse non-test container"
        );
        let runtime = CosmosDriverRuntime::builder().build().await.unwrap();
        for (expires, cancels) in [(false, false), (true, false), (false, true)] {
            for suppressed in [false, true] {
                let id = format!("lost-{expires}-{cancels}-{suppressed}");
                let fault = Arc::new(
                    FaultInjectionRuleBuilder::new(
                        id.clone(),
                        FaultInjectionResultBuilder::new()
                            .with_error(FaultInjectionErrorType::ResponseTimeoutAfterService)
                            .with_delay(Duration::from_millis(if expires || cancels {
                                30000
                            } else {
                                0
                            }))
                            .with_probability(1.0)
                            .build(),
                    )
                    .with_condition(
                        FaultInjectionConditionBuilder::new()
                            .with_operation_type(FaultOperationType::CreateItem)
                            .with_container_id(container.clone())
                            .build(),
                    )
                    .build(),
                );
                let driver = runtime
                    .create_driver(
                        DriverOptions::builder(AccountReference::with_account_key(
                            endpoint.clone(),
                            key.clone(),
                        ))
                        .with_fault_injection_rules(vec![fault.clone()])
                        .unwrap()
                        .build(),
                    )
                    .await
                    .unwrap();
                driver
                    .resolve_container(&database, &container, Default::default())
                    .await
                    .unwrap();
                let body = serde_json::to_vec(&serde_json::json!({
                    "id": id, "pk": "live", "value": "original",
                }))
                .unwrap();
                let mut options = RequestHeadersAndOptions::for_tests();
                options.content_response_on_write = if suppressed {
                    ContentResponseOnWrite::Disabled
                } else {
                    ContentResponseOnWrite::Enabled
                };
                let operation = execute_item_on_driver(
                    driver.clone(),
                    database.clone(),
                    container.clone(),
                    None,
                    id.clone().into(),
                    body.clone(),
                    options,
                    true,
                    false,
                    |item, body| CosmosOperation::create_item(item).with_body(body),
                );
                if cancels {
                    let mut pending = Box::pin(operation);
                    let committed = async {
                        // A fault hit can still be a provisional reservation.
                        // Observe storage before cancelling the pending write.
                        loop {
                            let read = execute_item_on_driver(
                                driver.clone(),
                                database.clone(),
                                container.clone(),
                                Some(PartitionKey::from("live")),
                                id.clone().into(),
                                Vec::new(),
                                RequestHeadersAndOptions::for_tests(),
                                false,
                                false,
                                |item, _| CosmosOperation::read_item(item),
                            )
                            .await
                            .unwrap();
                            match read {
                                Ok(response) => {
                                    let ResponseBody::Bytes(stored) = response.body() else {
                                        panic!("Expected committed document before cancellation");
                                    };
                                    let stored: serde_json::Value =
                                        serde_json::from_slice(stored).unwrap();
                                    assert_eq!(stored["id"], id);
                                    assert_eq!(stored["value"], "original");
                                    break;
                                }
                                Err(error) => {
                                    assert_eq!(u16::from(error.status().status_code()), 404);
                                    tokio::time::sleep(Duration::from_millis(50)).await;
                                }
                            }
                        }
                    };
                    tokio::select! {
                        _ = &mut pending => panic!("Create completed before post-commit cancellation"),
                        hit = tokio::time::timeout(Duration::from_secs(20), committed) => {
                            hit.expect("Service never committed the cancellation target");
                        }
                    }
                    drop(pending);
                } else {
                    let outcome = with_operation_timeout(
                        Some(Duration::from_secs(if expires { 15 } else { 20 })),
                        operation,
                    )
                    .await;
                    if expires {
                        let error = outcome.unwrap_err();
                        Python::with_gil(|py| assert!(error.is_instance_of::<PyTimeoutError>(py)));
                    } else {
                        assert_eq!(
                            u16::from(
                                outcome
                                    .unwrap()
                                    .unwrap()
                                    .unwrap_err()
                                    .status()
                                    .status_code()
                            ),
                            409,
                            "Automatic retry must observe the committed duplicate",
                        );
                    }
                }
                let hits = fault.hit_count();
                if cancels {
                    assert!(
                        hits <= 1,
                        "Cancellation must not manufacture repeated service faults"
                    );
                } else {
                    assert_eq!(
                        hits, 1,
                        "The service response must have succeeded before being discarded: {id}"
                    );
                }
                fault.disable();
                let repeated = execute_item_on_driver(
                    driver.clone(),
                    database.clone(),
                    container.clone(),
                    None,
                    id.clone().into(),
                    body,
                    RequestHeadersAndOptions::for_tests(),
                    true,
                    false,
                    |item, body| CosmosOperation::create_item(item).with_body(body),
                )
                .await
                .unwrap()
                .unwrap_err();
                assert_eq!(u16::from(repeated.status().status_code()), 409);
                let response = execute_item_on_driver(
                    driver,
                    database.clone(),
                    container.clone(),
                    Some(PartitionKey::from("live")),
                    id.clone().into(),
                    Vec::new(),
                    RequestHeadersAndOptions::for_tests(),
                    false,
                    false,
                    |item, _| CosmosOperation::read_item(item),
                )
                .await
                .unwrap()
                .unwrap();
                let ResponseBody::Bytes(stored) = response.body() else {
                    panic!("Expected independently read service document");
                };
                let stored: serde_json::Value = serde_json::from_slice(stored).unwrap();
                assert_eq!(stored["id"], id);
                assert_eq!(stored["pk"], "live");
                assert_eq!(stored["value"], "original");
                assert_eq!(fault.hit_count(), hits);
                println!(
                    "Verified committed create: timeout={expires}, cancellation={cancels}, suppressed={suppressed}"
                );
            }
        }
    }

    #[test]
    fn self_link_preserves_name_and_rid_targets_and_rejects_invalid_shapes() {
        crate::test_support::prepare_python();
        assert!(matches!(
            ItemTarget::from_self_link("/dbs/sales/colls/orders/docs/actual/").unwrap(),
            ItemTarget::SelfLink { database, container, item, by_rid: false }
                if database == "sales" && container == "orders" && item == "actual"
        ));
        assert!(matches!(
            ItemTarget::from_self_link(
                "dbs/AQAAAA==/colls/AQAAAIABAAA=/docs/AQAAAIABAAABAAAAAAAAAA==/"
            )
            .unwrap(),
            ItemTarget::SelfLink { by_rid: true, .. }
        ));
        for invalid in [
            "",
            "dbs/sales/colls/orders",
            "dbs/sales/colls/orders/docs/",
            "dbs//colls/orders/docs/item",
        ] {
            assert!(ItemTarget::from_self_link(invalid).is_err());
        }
    }

    #[derive(Debug, Default)]
    struct ReadRequests(Mutex<Vec<(String, Option<String>)>>);

    impl RequestObserver for ReadRequests {
        fn on_request(&self, request: &Request) {
            if request.method() != Method::Get {
                return;
            }
            let header = |name| {
                request
                    .headers()
                    .get_optional_str(&HeaderName::from_static(name))
            };
            if request.url().path().contains("/docs/") {
                assert_eq!(
                    header("x-ms-documentdb-partitionkey"),
                    Some("[\"customer-17\"]")
                );
                assert_eq!(header("x-ms-dedicatedgateway-max-age"), Some("500"));
                assert_eq!(header("x-ms-test-read"), Some("orders"));
                if request.url().path().starts_with("/dbs/db/colls/orders/") {
                    assert!(header("x-ms-cosmos-intended-collection-rid").is_some());
                }
                self.0.lock().unwrap().push((
                    request.url().path().to_owned(),
                    header("if-none-match").map(str::to_owned),
                ));
            } else {
                // Partition-map refreshes may carry their own continuation ETag.
                if !request.url().path().contains("/pkranges") {
                    assert!(header("if-none-match").is_none());
                }
                assert!(header("x-ms-dedicatedgateway-max-age").is_none());
                assert!(header("x-ms-test-read").is_none());
            }
        }
    }

    #[tokio::test]
    async fn read_consistency_override_controls_strategy_and_session_token() {
        #[derive(Debug, Default)]
        struct Requests(Mutex<Vec<(Option<String>, bool)>>);
        impl RequestObserver for Requests {
            fn on_request(&self, request: &Request) {
                if request.method() == Method::Get && request.url().path().contains("/docs/") {
                    let header = |name| {
                        request
                            .headers()
                            .get_optional_str(&HeaderName::from_static(name))
                    };
                    assert!(header("x-ms-consistency-level").is_none());
                    self.0.lock().unwrap().push((
                        header("x-ms-cosmos-read-consistency-strategy").map(str::to_owned),
                        header("x-ms-session-token").is_some(),
                    ));
                }
            }
        }
        crate::test_support::prepare_python();
        let url = Url::parse("https://read-consistency.emulator.local").unwrap();
        let observed = Arc::new(Requests::default());
        let emulator = Arc::new(
            InMemoryEmulatorHttpClient::new(
                VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                    .unwrap()
                    .with_consistency(ConsistencyLevel::Strong),
            )
            .with_request_observer(observed.clone()),
        );
        emulator.store().create_database("db");
        emulator.store().create_container(
            "db",
            "orders",
            PartitionKeyDefinition::from("/customerId"),
        );
        let runtime = emulator.runtime_builder().build().await.unwrap();
        let driver = runtime
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
                    .with_partition_failover_options(
                        crate::runtime::partition_failover_options().unwrap(),
                    )
                    .with_operation_options(
                        OperationOptionsBuilder::new()
                            .with_read_consistency_strategy(
                                azure_data_cosmos_driver::options::ReadConsistencyStrategy::Session,
                            )
                            .build(),
                    )
                    .build(),
            )
            .await
            .unwrap();
        execute_item_on_driver(
            driver.clone(),
            "db".into(),
            "orders".into(),
            None,
            "order-42".into(),
            br#"{"id":"order-42","customerId":"customer-17"}"#.to_vec(),
            RequestHeadersAndOptions::for_tests(),
            true,
            false,
            |item, body| CosmosOperation::create_item(item).with_body(body),
        )
        .await
        .unwrap()
        .unwrap();
        for strategy in [
            Some("Eventual"),
            Some("LatestCommitted"),
            Some("GlobalStrong"),
            Some("Session"),
            Some("Default"),
            None,
        ] {
            let mut settings = RequestHeadersAndOptions::for_tests();
            settings.read_consistency_strategy = strategy
                .map(crate::runtime::read_consistency_from_str)
                .transpose()
                .unwrap();
            execute_item_on_driver(
                driver.clone(),
                "db".into(),
                "orders".into(),
                Some(PartitionKey::from("customer-17")),
                "order-42".into(),
                Vec::new(),
                settings,
                false,
                false,
                |item, _| CosmosOperation::read_item(item),
            )
            .await
            .unwrap()
            .unwrap();
        }
        assert_eq!(
            *observed.0.lock().unwrap(),
            vec![
                (Some("Eventual".into()), false),
                (Some("LatestCommitted".into()), false),
                (Some("GlobalStrong".into()), false),
                (Some("Session".into()), true),
                (None, false),
                (Some("Session".into()), true),
            ]
        );
    }

    #[tokio::test]
    async fn read_consistency_defaults_do_not_change_writes() {
        #[derive(Debug, Default)]
        struct Requests {
            reads: Mutex<Vec<String>>,
            writes: Mutex<usize>,
        }
        impl RequestObserver for Requests {
            fn on_request(&self, request: &Request) {
                let header = |name| {
                    request
                        .headers()
                        .get_optional_str(&HeaderName::from_static(name))
                };
                if request.method() == Method::Post && request.url().path().ends_with("/docs") {
                    assert!(header("x-ms-cosmos-read-consistency-strategy").is_none());
                    assert!(header("x-ms-consistency-level").is_none());
                    *self.writes.lock().unwrap() += 1;
                } else if request.method() == Method::Get && request.url().path().contains("/docs/")
                {
                    assert!(header("x-ms-consistency-level").is_none());
                    self.reads.lock().unwrap().push(
                        header("x-ms-cosmos-read-consistency-strategy")
                            .unwrap()
                            .to_owned(),
                    );
                }
            }
        }
        crate::test_support::prepare_python();
        for expected in ["Eventual", "LatestCommitted"] {
            let url = Url::parse("https://consistency-default.emulator.local").unwrap();
            let observed = Arc::new(Requests::default());
            let emulator = Arc::new(
                InMemoryEmulatorHttpClient::new(
                    VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                        .unwrap()
                        .with_consistency(ConsistencyLevel::Session),
                )
                .with_request_observer(observed.clone()),
            );
            emulator.store().create_database("db");
            emulator.store().create_container(
                "db",
                "orders",
                PartitionKeyDefinition::from("/customerId"),
            );
            let runtime = emulator.runtime_builder().build().await.unwrap();
            let strategy = crate::runtime::read_consistency_from_str(expected).unwrap();
            let driver = runtime
                .create_driver(
                    DriverOptions::builder(AccountReference::with_account_key(
                        url,
                        "ZW11bGF0b3Ita2V5",
                    ))
                    .with_operation_options(
                        OperationOptionsBuilder::new()
                            .with_read_consistency_strategy(strategy)
                            .build(),
                    )
                    .build(),
                )
                .await
                .unwrap();
            let mut write_settings = RequestHeadersAndOptions::for_tests();
            write_settings.read_consistency_strategy = Some(strategy);
            execute_item_on_driver(
                driver.clone(),
                "db".into(),
                "orders".into(),
                None,
                "order-42".into(),
                br#"{"id":"order-42","customerId":"customer-17"}"#.to_vec(),
                write_settings,
                true,
                false,
                |item, body| CosmosOperation::create_item(item).with_body(body),
            )
            .await
            .unwrap()
            .unwrap();
            for override_strategy in [None, Some("Session"), None] {
                let mut settings = RequestHeadersAndOptions::for_tests();
                settings.read_consistency_strategy = override_strategy
                    .map(crate::runtime::read_consistency_from_str)
                    .transpose()
                    .unwrap();
                execute_item_on_driver(
                    driver.clone(),
                    "db".into(),
                    "orders".into(),
                    Some(PartitionKey::from("customer-17")),
                    "order-42".into(),
                    Vec::new(),
                    settings,
                    false,
                    false,
                    |item, _| CosmosOperation::read_item(item),
                )
                .await
                .unwrap()
                .unwrap();
            }
            assert_eq!(*observed.writes.lock().unwrap(), 1);
            assert_eq!(
                *observed.reads.lock().unwrap(),
                vec![
                    expected.to_owned(),
                    "Session".to_owned(),
                    expected.to_owned()
                ],
            );
        }
    }

    #[tokio::test]
    async fn read_preserves_conditions_response_headers_and_resource_address() {
        crate::test_support::prepare_python();
        let url = Url::parse("https://read-review.emulator.local").unwrap();
        let observed = Arc::new(ReadRequests::default());
        let emulator = Arc::new(
            InMemoryEmulatorHttpClient::new(
                VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                    .unwrap(),
            )
            .with_request_observer(observed.clone()),
        );
        emulator.store().create_database("db");
        emulator.store().create_container(
            "db",
            "orders",
            PartitionKeyDefinition::new(vec!["/customerId".into()]),
        );
        let runtime = emulator.runtime_builder().build().await.unwrap();
        let driver = runtime
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
                    .with_operation_options(
                        OperationOptionsBuilder::new()
                            .with_binary_encoding(BinaryEncodingOptions::new().with_enabled(false))
                            .build(),
                    )
                    .build(),
            )
            .await
            .unwrap();
        let created = execute_item_on_driver(
            driver.clone(),
            "db".into(),
            "orders".into(),
            None,
            "order-42".into(),
            br#"{"id":"order-42","customerId":"customer-17"}"#.to_vec(),
            RequestHeadersAndOptions::for_tests(),
            true,
            false,
            |item, body| CosmosOperation::create_item(item).with_body(body),
        )
        .await
        .unwrap()
        .unwrap();
        let etag = created.headers().etag.as_ref().unwrap().to_string();
        let ResponseBody::Bytes(body) = created.body() else {
            panic!("Expected created order body");
        };
        let document: serde_json::Value = serde_json::from_slice(body).unwrap();
        let self_link = document["_self"].as_str().unwrap();

        for (target, condition, expected_status) in [
            (ItemTarget::Name("order-42".into()), None, Some(200)),
            (
                ItemTarget::Name("order-42".into()),
                Some(etag.clone()),
                Some(304),
            ),
            (ItemTarget::Name("missing".into()), None, Some(404)),
            (ItemTarget::from_self_link(self_link).unwrap(), None, None),
        ] {
            let mut options = RequestHeadersAndOptions::for_tests();
            for (name, value) in [
                ("x-ms-dedicatedgateway-max-age", "500"),
                ("x-ms-test-read", "orders"),
            ] {
                options.custom_headers.insert(
                    HeaderName::from_static(name),
                    HeaderValue::from_static(value),
                );
            }
            if let Some(condition) = condition {
                options.custom_headers.insert(
                    HeaderName::from_static("if-none-match"),
                    HeaderValue::from(condition),
                );
            }
            let result = execute_item_on_driver(
                driver.clone(),
                "db".into(),
                "orders".into(),
                Some(PartitionKey::from("customer-17")),
                target,
                Vec::new(),
                options,
                false,
                false,
                |item, _| CosmosOperation::read_item(item),
            )
            .await
            .unwrap();
            // The emulator does not establish live-service RID addressing semantics.
            // Preserve the actual outgoing address regardless of its simulated reply.
            if let Some(expected_status) = expected_status {
                Python::with_gil(|py| {
                    let response = tuple_from_result(py, result).unwrap();
                    assert_eq!(
                        response.get_item(0).unwrap().extract::<u16>().unwrap(),
                        expected_status,
                    );
                    let headers = response.get_item(2).unwrap();
                    assert!(headers.get_item("x-ms-request-charge").is_ok());
                    let body = response.get_item(3).unwrap().extract::<Vec<u8>>().unwrap();
                    match expected_status {
                        200 => {
                            assert_eq!(
                                serde_json::from_slice::<serde_json::Value>(&body).unwrap()["id"],
                                "order-42",
                            );
                            assert_eq!(
                                headers
                                    .get_item("etag")
                                    .unwrap()
                                    .extract::<String>()
                                    .unwrap(),
                                etag
                            );
                        }
                        304 => assert!(body.is_empty()),
                        404 => assert!(!body.is_empty()),
                        _ => unreachable!(),
                    }
                });
            }
        }
        assert_eq!(
            *observed.0.lock().unwrap(),
            vec![
                ("/dbs/db/colls/orders/docs/order-42".into(), None),
                ("/dbs/db/colls/orders/docs/order-42".into(), Some(etag)),
                ("/dbs/db/colls/orders/docs/missing".into(), None),
                (format!("/{}", self_link.trim_matches('/')), None),
            ],
        );
    }

    #[tokio::test]
    async fn item_exclusions_apply_to_cold_metadata_without_item_conditions() {
        crate::test_support::prepare_python();
        let east = Url::parse("https://eastus.emulator.local").unwrap();
        let west = Url::parse("https://westus.emulator.local").unwrap();
        let observed = Arc::new(MetadataRequests::default());
        let emulator = Arc::new(
            InMemoryEmulatorHttpClient::new(
                VirtualAccountConfig::new(vec![
                    VirtualRegion::new("East US", east.clone()),
                    VirtualRegion::new("West US", west),
                ])
                .unwrap(),
            )
            .with_request_observer(observed.clone()),
        );
        emulator.store().create_database("db");
        for name in ["baseline", "excluded"] {
            emulator.store().create_container(
                "db",
                name,
                PartitionKeyDefinition::new(vec!["/pk".into()]),
            );
        }
        let runtime = emulator.runtime_builder().build().await.unwrap();
        let driver = runtime
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(
                    east,
                    "ZW11bGF0b3Ita2V5",
                ))
                .with_preferred_regions(vec![Region::WEST_US, Region::EAST_US])
                .build(),
            )
            .await
            .unwrap();
        for name in ["baseline", "excluded"] {
            let mut options = RequestHeadersAndOptions::for_tests();
            options.custom_headers.insert(
                HeaderName::from_static("if-match"),
                HeaderValue::from("\"old\""),
            );
            if name == "excluded" {
                options.excluded_regions_value = Some([Region::WEST_US].into_iter().collect());
            }
            let error = execute_item_on_driver(
                driver.clone(),
                "db".into(),
                name.into(),
                None,
                "missing".into(),
                br#"{"id":"missing","pk":"A"}"#.to_vec(),
                options,
                true,
                false,
                |item, body| CosmosOperation::replace_item(item).with_body(body),
            )
            .await
            .unwrap()
            .unwrap_err();
            assert_eq!(u16::from(error.status().status_code()), 404);
        }
        assert_eq!(
            *observed.0.lock().unwrap(),
            vec![
                (
                    "/dbs/db/colls/baseline".into(),
                    "westus.emulator.local".into()
                ),
                (
                    "/dbs/db/colls/excluded".into(),
                    "eastus.emulator.local".into()
                ),
            ],
        );
    }

    #[tokio::test]
    async fn create_exclusion_matrix_observes_metadata_and_write_routes() {
        #[derive(Debug, Default)]
        struct Routes {
            metadata: Mutex<Vec<String>>,
            creates: Mutex<Vec<String>>,
        }
        impl RequestObserver for Routes {
            fn on_request(&self, request: &Request) {
                let path = request.url().path().trim_end_matches('/');
                let destination = request.url().host_str().unwrap().to_owned();
                if request.method() == Method::Get && path == "/dbs/db/colls/orders" {
                    self.metadata.lock().unwrap().push(destination);
                } else if request.method() == Method::Post && path.ends_with("/docs") {
                    self.creates.lock().unwrap().push(destination);
                }
            }
        }

        crate::test_support::prepare_python();
        let w = Region::WEST_US;
        let r = Region::EAST_US;
        let third = Region::EAST_US_2;
        // Client exclusions, request override, metadata host, multi-write host.
        // None inherits the client's list; Some([]) explicitly clears it.
        let cases = [
            (vec![], None, "westus", "westus"),
            (vec![w.clone()], None, "eastus", "eastus"),
            (vec![w.clone(), r.clone()], None, "westus", "westus"),
            (vec![third.clone()], None, "westus", "westus"),
            (vec![], Some(vec![w.clone()]), "eastus", "eastus"),
            (vec![w.clone()], Some(vec![w.clone()]), "eastus", "eastus"),
            (
                vec![w.clone(), r.clone()],
                Some(vec![w.clone()]),
                "eastus",
                "eastus",
            ),
            (
                vec![w.clone()],
                Some(vec![w.clone(), r.clone()]),
                "westus",
                "westus",
            ),
            (
                vec![w.clone(), r.clone()],
                Some(vec![w.clone(), r.clone()]),
                "westus",
                "westus",
            ),
            (vec![w.clone()], Some(vec![r.clone()]), "westus", "westus"),
            (
                vec![w.clone(), r.clone()],
                Some(vec![third]),
                "westus",
                "westus",
            ),
            (vec![w.clone(), r.clone()], Some(vec![]), "westus", "westus"),
        ];
        for write_mode in [WriteMode::Single, WriteMode::Multi] {
            for (index, (client, request, metadata, multi_write)) in cases.iter().enumerate() {
                let west = Url::parse("https://westus.emulator.local").unwrap();
                let observed = Arc::new(Routes::default());
                let emulator = Arc::new(
                    InMemoryEmulatorHttpClient::new(
                        VirtualAccountConfig::new(vec![
                            VirtualRegion::new("West US", west.clone()),
                            VirtualRegion::new(
                                "East US",
                                Url::parse("https://eastus.emulator.local").unwrap(),
                            ),
                        ])
                        .unwrap()
                        .with_write_mode(write_mode),
                    )
                    .with_request_observer(observed.clone()),
                );
                emulator.store().create_database("db");
                emulator.store().create_container(
                    "db",
                    "orders",
                    PartitionKeyDefinition::from("/pk"),
                );
                let runtime = emulator.runtime_builder().build().await.unwrap();
                let driver = runtime
                    .create_driver(
                        DriverOptions::builder(AccountReference::with_account_key(
                            west,
                            "ZW11bGF0b3Ita2V5",
                        ))
                        .with_preferred_regions(vec![w.clone(), r.clone()])
                        .build(),
                    )
                    .await
                    .unwrap();
                let mut options = RequestHeadersAndOptions::for_tests();
                // Python merges client defaults before sending the prepared request.
                options.excluded_regions_value =
                    Some(request.as_ref().unwrap_or(client).iter().cloned().collect());
                let response = execute_item_on_driver(
                    driver,
                    "db".into(),
                    "orders".into(),
                    None,
                    "order".into(),
                    br#"{"id":"order","pk":"A"}"#.to_vec(),
                    options,
                    true,
                    false,
                    |item, body| CosmosOperation::create_item(item).with_body(body),
                )
                .await
                .unwrap()
                .unwrap();
                assert_eq!(u16::from(response.status().status_code()), 201);
                let expected_write = if matches!(write_mode, WriteMode::Single) {
                    "westus"
                } else {
                    multi_write
                };
                for (stage, actual, expected) in [
                    ("metadata", &observed.metadata, *metadata),
                    ("create", &observed.creates, expected_write),
                ] {
                    let actual = actual.lock().unwrap();
                    assert!(
                        !actual.is_empty(),
                        "case {index}, {write_mode:?}: no {stage} evidence"
                    );
                    assert!(
                        actual
                            .iter()
                            .all(|host| host == &format!("{expected}.emulator.local")),
                        "case {index}, {write_mode:?}, {stage}: {actual:?}"
                    );
                }
            }
        }
    }

    #[tokio::test]
    async fn all_six_item_operations_run_and_keep_lookup_errors_separate() {
        crate::test_support::prepare_python();
        let url = Url::parse("https://single-call.emulator.local").unwrap();
        let replacements = Arc::new(ReplacementPaths::default());
        let emulator = Arc::new(
            InMemoryEmulatorHttpClient::new(
                VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                    .unwrap(),
            )
            .with_request_observer(replacements.clone()),
        );
        emulator.store().create_database("db");
        emulator.store().create_container_with_config(
            "db",
            "c",
            PartitionKeyDefinition::new(vec!["/pk".into()]),
            ContainerConfig::new()
                .with_partition_count(1)
                .build()
                .unwrap(),
        );
        let runtime = emulator.runtime_builder().build().await.unwrap();
        let driver = runtime
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
                    .with_operation_options(
                        OperationOptionsBuilder::new()
                            .with_binary_encoding(BinaryEncodingOptions::new().with_enabled(false))
                            .build(),
                    )
                    .build(),
            )
            .await
            .unwrap();
        for (build, body) in [
            (
                CosmosOperation::create_item as fn(ItemReference) -> CosmosOperation,
                br#"{"id":"item","pk":"A","n":0}"#.as_slice(),
            ),
            (
                CosmosOperation::upsert_item,
                br#"{"id":"item","pk":"A","n":0,"obsolete":true}"#.as_slice(),
            ),
            (
                CosmosOperation::replace_item,
                br#"{"id":"item","pk":"A","n":0}"#.as_slice(),
            ),
        ] {
            let result = execute_item_on_driver(
                driver.clone(),
                "db".into(),
                "c".into(),
                None,
                "item".into(),
                body.to_vec(),
                RequestHeadersAndOptions::for_tests(),
                true,
                false,
                |item, body| build(item).with_body(body),
            )
            .await
            .unwrap()
            .unwrap();
            assert!(result.status().is_success());
        }
        execute_item_on_driver(
            driver.clone(),
            "db".into(),
            "c".into(),
            Some(PartitionKey::from("A")),
            "item".into(),
            br#"{"operations":[{"op":"incr","path":"/n","value":1}]}"#.to_vec(),
            RequestHeadersAndOptions::for_tests(),
            true,
            false,
            |item, body| CosmosOperation::patch_item(item).with_body(body),
        )
        .await
        .unwrap()
        .unwrap();
        let read = execute_item_on_driver(
            driver.clone(),
            "db".into(),
            "c".into(),
            Some(PartitionKey::from("A")),
            "item".into(),
            Vec::new(),
            RequestHeadersAndOptions::for_tests(),
            false,
            false,
            |item, _| CosmosOperation::read_item(item),
        )
        .await
        .unwrap()
        .unwrap();
        let ResponseBody::Bytes(body) = read.body() else {
            panic!("Expected JSON body");
        };
        let document: serde_json::Value = serde_json::from_slice(body).unwrap();
        assert_eq!(document["n"], 1);
        assert!(document.get("obsolete").is_none());
        let self_link = document["_self"].as_str().unwrap();

        let etag = read.headers().etag.as_ref().unwrap().to_string();
        let mut guarded = RequestHeadersAndOptions::for_tests();
        guarded.custom_headers.insert(
            HeaderName::from_static("if-match"),
            HeaderValue::from(etag.clone()),
        );
        guarded.content_response_on_write = ContentResponseOnWrite::Disabled;
        let replaced = execute_item_on_driver(
            driver.clone(),
            "unused-database".into(),
            "unused-container".into(),
            None,
            ItemTarget::from_self_link("dbs/db/colls/c/docs/item/").unwrap(),
            br#"{"id":"item","pk":"A","n":2}"#.to_vec(),
            guarded,
            true,
            false,
            |item, body| CosmosOperation::replace_item(item).with_body(body),
        )
        .await
        .unwrap()
        .unwrap();
        assert!(replaced.status().is_success());
        assert!(matches!(replaced.body(), ResponseBody::NoPayload));
        assert!(replaced.headers().request_charge.is_some());
        assert_ne!(replaced.headers().etag.as_ref().unwrap().to_string(), etag);

        let mut stale = RequestHeadersAndOptions::for_tests();
        stale
            .custom_headers
            .insert(HeaderName::from_static("if-match"), HeaderValue::from(etag));
        let rejected = execute_item_on_driver(
            driver.clone(),
            "db".into(),
            "c".into(),
            None,
            "item".into(),
            br#"{"id":"item","pk":"A","n":3}"#.to_vec(),
            stale,
            true,
            false,
            |item, body| CosmosOperation::replace_item(item).with_body(body),
        )
        .await
        .unwrap()
        .unwrap_err();
        assert_eq!(u16::from(rejected.status().status_code()), 412);
        assert!(rejected.response().is_some());

        // Keep the explicit key; the emulator now rejects the mismatched body.
        let mismatched_key = execute_item_on_driver(
            driver.clone(),
            "db".into(),
            "c".into(),
            Some(PartitionKey::from("B")),
            "other".into(),
            br#"{"id":"other","pk":"A"}"#.to_vec(),
            RequestHeadersAndOptions::for_tests(),
            true,
            false,
            |item, body| {
                assert_eq!(item.partition_key(), &PartitionKey::from("B"));
                CosmosOperation::create_item(item).with_body(body)
            },
        )
        .await
        .unwrap()
        .unwrap_err();
        assert_eq!(u16::from(mismatched_key.status().status_code()), 400);
        assert!(mismatched_key.response().is_some());

        let mut timed = RequestHeadersAndOptions::for_tests();
        timed.remaining_binding_timeout = Some(std::time::Duration::from_millis(1));
        let pending = execute_item_on_driver(
            driver.clone(),
            "db".into(),
            "c".into(),
            None,
            "expired".into(),
            br#"{"id":"expired","pk":"A"}"#.to_vec(),
            timed,
            true,
            false,
            |_, _| panic!("Expired preparation must not construct an item"),
        );
        tokio::time::sleep(std::time::Duration::from_millis(5)).await;
        let expired = pending.await.unwrap_err();
        Python::with_gil(|py| assert!(expired.is_instance_of::<PyTimeoutError>(py)));

        execute_item_on_driver(
            driver.clone(),
            "db".into(),
            "c".into(),
            Some(PartitionKey::from("A")),
            "item".into(),
            Vec::new(),
            RequestHeadersAndOptions::for_tests(),
            false,
            false,
            |item, _| CosmosOperation::delete_item(item),
        )
        .await
        .unwrap()
        .unwrap();
        let missing_item = execute_item_on_driver(
            driver.clone(),
            "db".into(),
            "c".into(),
            Some(PartitionKey::from("A")),
            "item".into(),
            Vec::new(),
            RequestHeadersAndOptions::for_tests(),
            false,
            false,
            |item, _| CosmosOperation::read_item(item),
        )
        .await
        .unwrap()
        .unwrap_err();
        assert_eq!(u16::from(missing_item.status().status_code()), 404);
        execute_item_on_driver(
            driver.clone(),
            "db".into(),
            "c".into(),
            None,
            "item".into(),
            br#"{"id":"item","pk":"A","n":7}"#.to_vec(),
            RequestHeadersAndOptions::for_tests(),
            true,
            false,
            |item, body| CosmosOperation::create_item(item).with_body(body),
        )
        .await
        .unwrap()
        .unwrap();
        replacements.0.lock().unwrap().clear();
        let stale_target = execute_item_on_driver(
            driver.clone(),
            "unused-database".into(),
            "unused-container".into(),
            None,
            ItemTarget::from_self_link(self_link).unwrap(),
            br#"{"id":"item","pk":"A","n":8}"#.to_vec(),
            RequestHeadersAndOptions::for_tests(),
            true,
            false,
            |item, body| CosmosOperation::replace_item(item).with_body(body),
        )
        .await
        .unwrap()
        .unwrap_err();
        // A recreated name must not retarget the original resource address.
        assert_eq!(u16::from(stale_target.status().status_code()), 404);
        assert_eq!(
            *replacements.0.lock().unwrap(),
            vec![format!("/{}", self_link.trim_matches('/'))],
        );
        let recreated = execute_item_on_driver(
            driver.clone(),
            "db".into(),
            "c".into(),
            Some(PartitionKey::from("A")),
            "item".into(),
            Vec::new(),
            RequestHeadersAndOptions::for_tests(),
            false,
            false,
            |item, _| CosmosOperation::read_item(item),
        )
        .await
        .unwrap()
        .unwrap();
        let ResponseBody::Bytes(recreated_body) = recreated.body() else {
            panic!("Expected recreated document");
        };
        assert_eq!(
            serde_json::from_slice::<serde_json::Value>(recreated_body).unwrap()["n"],
            7
        );

        for include_attempts in [false, true] {
            let missing_container = execute_item_on_driver(
                driver.clone(),
                "db".into(),
                "missing".into(),
                None,
                "item".into(),
                br#"{"id":"item","pk":"A"}"#.to_vec(),
                RequestHeadersAndOptions::for_tests(),
                true,
                include_attempts,
                |_, _| panic!("Metadata failure must not construct or execute an item"),
            )
            .await
            .unwrap_err();
            Python::with_gil(|py| {
                assert!(missing_container
                    .is_instance_of::<super::super::errors::_DriverResponseError>(py));
                let response = missing_container
                    .value_bound(py)
                    .getattr("args")
                    .unwrap()
                    .get_item(0)
                    .unwrap();
                assert_eq!(response.get_item(0).unwrap().extract::<u16>().unwrap(), 404);
                let error = missing_container.value_bound(py);
                assert_eq!(
                    error.hasattr("_cosmos_attempt_payload").unwrap(),
                    include_attempts
                );
                if include_attempts {
                    let payload = error.getattr("_cosmos_attempt_payload").unwrap();
                    assert!(!payload
                        .get_item("complete")
                        .unwrap()
                        .extract::<bool>()
                        .unwrap());
                    assert!(
                        payload
                            .get_item("request_count")
                            .unwrap()
                            .extract::<usize>()
                            .unwrap()
                            > 0
                    );
                }
            });
        }
    }
}
