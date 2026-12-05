// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Runs a transactional batch: a list of item operations on one partition key
//! that all succeed or all fail.

use std::sync::Arc;

use azure_core::http::StatusCode;
use azure_data_cosmos_driver::{
    driver::CosmosDriver,
    error::{status_codes, CosmosError, CosmosStatus},
    models::{
        CosmosOperation, CosmosResponse, PartitionKey, PartitionKeyDefinition, PartitionKeyKind,
    },
    options::ContentResponseOnWrite,
};
use pyo3::{exceptions::PyValueError, prelude::*, types::PyTuple};

use super::{
    container_metadata::metadata_error,
    deadline::{parse_remaining_timeout, with_operation_timeout},
    driver_runner::{
        run_driver_operation_async, run_driver_operation_sync, ResponseTupleConverter,
    },
    request::{
        build_operation_options, extract_body_bytes, extract_item_operation_inputs,
        parse_container_link, with_request_ids, RequestHeadersAndOptions,
    },
    response::{tuple_from_result, with_attempt_diagnostics},
};

/// How a batch call ended.
#[derive(Clone)]
enum BatchResult {
    /// The container lookup failed, so the batch was not sent.
    ContainerLookupFailed(CosmosError),
    /// The partition key does not match the container, so the batch was not sent.
    PartitionKeyMismatch(CosmosError),
    /// The driver ran the batch request. Holds its result. If the result is an
    /// error, the batch may or may not have reached the service backend.
    Executed(Result<CosmosResponse, CosmosError>),
}

/// Turns a batch result into the Python response or error. With
/// `include_attempts`, also attaches attempt diagnostics. They are always
/// marked incomplete because the container lookup's diagnostics are not
/// included.
fn finish_batch<'py>(
    py: Python<'py>,
    result: BatchResult,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    let diagnostics = if include_attempts {
        match &result {
            BatchResult::ContainerLookupFailed(error)
            | BatchResult::PartitionKeyMismatch(error)
            | BatchResult::Executed(Err(error)) => error.diagnostics(),
            BatchResult::Executed(Ok(response)) => Some(response.diagnostics()),
        }
    } else {
        None
    };
    let response = match result {
        BatchResult::ContainerLookupFailed(error) => Err(metadata_error(py, error)),
        BatchResult::PartitionKeyMismatch(error) => tuple_from_result(py, Err(error)),
        BatchResult::Executed(result) => tuple_from_result(py, result),
    };
    if include_attempts {
        with_attempt_diagnostics(
            py,
            response,
            diagnostics,
            super::response::AttemptCoverage::Incomplete("metadata_diagnostics_unavailable"),
        )
    } else {
        response
    }
}

/// Picks the response builder for a batch call, with or without attempt details.
fn batch_converter(include_attempts: bool) -> ResponseTupleConverter<PyResult<BatchResult>> {
    if include_attempts {
        |py, result| finish_batch(py, result?, true)
    } else {
        |py, result| finish_batch(py, result?, false)
    }
}

/// For a hierarchical partition key, checks that a batch key has a value for
/// every path. If not, returns a 400 error (sub-status 1001), so the batch is
/// never sent. The driver rejects a key with too many values itself, but a
/// key with too few reaches the service backend, which rejects the batch with
/// no reason.
fn validate_batch_partition_key(
    definition: &PartitionKeyDefinition,
    key: &PartitionKey,
) -> Result<(), CosmosError> {
    if definition.kind() == PartitionKeyKind::MultiHash && key.len() < definition.paths().len() {
        return Err(CosmosError::builder()
            .with_status(
                CosmosStatus::new(StatusCode::BadRequest)
                    .with_sub_status(status_codes::substatus::PARTITION_KEY_MISMATCH.value()),
            )
            .with_message(
                "Partition key provided either doesn't correspond to definition in the collection \
                 or doesn't match partition key field values specified in the document.",
            )
            .build());
    }
    Ok(())
}

enum PartitionWrite {
    Batch(Vec<u8>),
    Delete,
}

/// A write scoped to a complete logical partition key.
struct PartitionRequest {
    database: String,
    container: String,
    key: PartitionKey,
    write: PartitionWrite,
    modifiers: RequestHeadersAndOptions,
}

impl PartitionRequest {
    /// Reads and checks the inputs from the prepared request.
    fn extract(
        prepared: &Bound<'_, PyAny>,
        timeout_seconds: Option<f64>,
        operation: &'static str,
    ) -> PyResult<Self> {
        crate::ffi::validate_prepared_operation(prepared, operation)?;
        let (link, key, mut modifiers) = extract_item_operation_inputs(prepared)?;
        let (database, container) = parse_container_link(&link)?;
        let key = key.into_item_key()?.ok_or_else(|| {
            PyValueError::new_err(format!("{operation} requires an explicit partition key"))
        })?;
        modifiers.remaining_binding_timeout = parse_remaining_timeout(timeout_seconds)?;
        Ok(Self {
            database,
            container,
            key,
            write: match operation {
                "execute_item_batch" => PartitionWrite::Batch(extract_body_bytes(prepared)?),
                "delete_all_items_by_partition_key" => PartitionWrite::Delete,
                _ => unreachable!(),
            },
            modifiers,
        })
    }

    /// Looks up the container, checks the partition key, and sends the request.
    /// If the number of key values differs from the number of key paths, looks
    /// the container up once more, in case it was deleted and created again
    /// with a different key definition. After that, a batch key that is still
    /// too short gets a 400 error (sub-status 1001) and is not sent. Any other
    /// mismatch is left to the driver, which rejects the request before
    /// sending it.
    fn execute(
        self,
        driver: Arc<CosmosDriver>,
    ) -> impl std::future::Future<Output = PyResult<BatchResult>> + Send {
        let timeout = self.modifiers.remaining_binding_timeout;
        with_operation_timeout(timeout, async move {
            let resolution = build_operation_options(
                None,
                self.modifiers.excluded_regions_value.clone(),
                self.modifiers.configured_driver_timeout_policy.clone(),
                None,
                None,
                self.modifiers.utf8_decoding_mode,
                None,
                Default::default(),
            );
            let mut container = match driver
                .resolve_container(&self.database, &self.container, resolution.clone())
                .await
            {
                Ok(container) => container,
                Err(error) => return BatchResult::ContainerLookupFailed(error),
            };
            if self.key.len() != container.partition_key_definition().paths().len() {
                // A recreated container can have a different key definition.
                match driver
                    .refresh_container_if_recreated(&container, resolution)
                    .await
                {
                    Ok(Some(replacement)) => container = replacement,
                    Ok(None) => {}
                    Err(error) => return BatchResult::ContainerLookupFailed(error),
                }
            }
            if matches!(self.write, PartitionWrite::Batch(_)) {
                if let Err(error) =
                    validate_batch_partition_key(container.partition_key_definition(), &self.key)
                {
                    return BatchResult::PartitionKeyMismatch(error);
                }
            }
            let (operation, content_response) = match self.write {
                PartitionWrite::Batch(body) => (
                    CosmosOperation::batch(container, self.key).with_body(body),
                    Some(ContentResponseOnWrite::Enabled),
                ),
                PartitionWrite::Delete => (
                    CosmosOperation::delete_by_partition_key(container, self.key),
                    None,
                ),
            };
            let operation = with_request_ids(
                operation,
                self.modifiers.activity_header,
                self.modifiers.session_header,
            );
            let options = build_operation_options(
                content_response,
                self.modifiers.excluded_regions_value,
                self.modifiers.configured_driver_timeout_policy,
                self.modifiers.availability_strategy,
                self.modifiers.throughput_control,
                self.modifiers.utf8_decoding_mode,
                None,
                self.modifiers.custom_headers,
            );
            BatchResult::Executed(driver.execute_singleton_operation(operation, options).await)
        })
    }
}

/// Runs a batch and waits for the result. `timeout_seconds` is the time left
/// for the whole call. With `include_attempts`, returns a pair (response,
/// attempt diagnostics).
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn execute_item_batch<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'_, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    let request = PartitionRequest::extract(prepared, timeout_seconds, "execute_item_batch")?;
    run_driver_operation_sync(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        "execute_item_batch",
        move |driver| request.execute(driver),
        batch_converter(include_attempts),
    )
}

/// Same as `execute_item_batch`, but returns an awaitable. Input errors are
/// raised right away.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn execute_item_batch_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'_, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    let request = PartitionRequest::extract(prepared, timeout_seconds, "execute_item_batch")?;
    run_driver_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        "execute_item_batch",
        move |driver| request.execute(driver),
        batch_converter(include_attempts),
    )
}

#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn delete_all_items_by_partition_key<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'_, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    let op = "delete_all_items_by_partition_key";
    let request = PartitionRequest::extract(prepared, timeout_seconds, op)?;
    run_driver_operation_sync(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        op,
        move |driver| request.execute(driver),
        batch_converter(include_attempts),
    )
}

#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn delete_all_items_by_partition_key_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'_, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    let op = "delete_all_items_by_partition_key";
    let request = PartitionRequest::extract(prepared, timeout_seconds, op)?;
    run_driver_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        op,
        move |driver| request.execute(driver),
        batch_converter(include_attempts),
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    use azure_core::http::Url;
    use azure_data_cosmos_driver::{
        in_memory_emulator::{InMemoryEmulatorHttpClient, VirtualAccountConfig, VirtualRegion},
        models::{AccountReference, ItemReference, PartitionKeyValue, PartitionKeyVersion},
        options::DriverOptions,
    };

    #[test]
    fn batch_hierarchical_keys_require_all_components() {
        for arity in [1, 2, 3] {
            let definition = PartitionKeyDefinition::new(
                ["/state", "/city", "/zipcode"][..arity]
                    .iter()
                    .map(|path| (*path).into())
                    .collect(),
            )
            .with_kind(PartitionKeyKind::MultiHash)
            .with_version(PartitionKeyVersion::V2);
            for count in [1, 2, 3] {
                let key =
                    PartitionKey::try_from(vec![PartitionKeyValue::from("value"); count]).unwrap();
                let result = validate_batch_partition_key(&definition, &key);
                if count >= arity {
                    assert!(result.is_ok());
                } else {
                    let error = result.unwrap_err();
                    assert_eq!(error.status().status_code(), StatusCode::BadRequest);
                    assert_eq!(
                        error.status().sub_status(),
                        Some(status_codes::substatus::PARTITION_KEY_MISMATCH),
                    );
                    assert!(error
                        .to_string()
                        .contains("Partition key provided either doesn't correspond"));
                }
            }
        }
    }

    #[test]
    fn batch_key_validation_preserves_null_undefined_and_hash_keys() {
        let hierarchical = PartitionKeyDefinition::new(vec!["/state".into(), "/city".into()])
            .with_kind(PartitionKeyKind::MultiHash)
            .with_version(PartitionKeyVersion::V2);
        let key =
            PartitionKey::try_from(vec![PartitionKeyValue::NULL, PartitionKeyValue::UNDEFINED])
                .unwrap();
        assert!(validate_batch_partition_key(&hierarchical, &key).is_ok());
        for version in [PartitionKeyVersion::V1, PartitionKeyVersion::V2] {
            let hash = PartitionKeyDefinition::from("/pk").with_version(version);
            for value in [PartitionKeyValue::NULL, PartitionKeyValue::UNDEFINED] {
                let key = PartitionKey::try_from(vec![value]).unwrap();
                assert!(validate_batch_partition_key(&hash, &key).is_ok());
            }
        }
    }

    #[test]
    fn batch_key_rejection_preserves_400_with_and_without_attempts() {
        crate::test_support::prepare_python();
        let definition = PartitionKeyDefinition::new(vec!["/state".into(), "/city".into()])
            .with_kind(PartitionKeyKind::MultiHash);
        let error =
            validate_batch_partition_key(&definition, &PartitionKey::from("WA")).unwrap_err();
        Python::with_gil(|py| {
            let result = BatchResult::PartitionKeyMismatch(error);
            let ordinary = finish_batch(py, result.clone(), false).unwrap();
            assert_eq!(ordinary.get_item(0).unwrap().extract::<u16>().unwrap(), 400);
            assert_eq!(
                ordinary.get_item(1).unwrap().extract::<u16>().unwrap(),
                1001
            );
            let headers = ordinary.get_item(2).unwrap();
            assert_eq!(headers.len().unwrap(), 1);
            assert_eq!(
                headers
                    .get_item("x-ms-substatus")
                    .unwrap()
                    .extract::<String>()
                    .unwrap(),
                "1001"
            );
            let body = ordinary.get_item(3).unwrap().extract::<Vec<u8>>().unwrap();
            assert!(String::from_utf8(body).unwrap().contains(
                "Partition key provided either doesn't correspond to definition in the collection \
                 or doesn't match partition key field values specified in the document."
            ));
            let traced = finish_batch(py, result, true).unwrap();
            assert!(traced.get_item(0).unwrap().eq(ordinary).unwrap());
            assert!(traced.get_item(1).unwrap().is_none());
        });
    }

    // Obtain real diagnostics without relying on an external account.
    async fn response_and_metadata_error() -> (CosmosResponse, CosmosError) {
        crate::test_support::prepare_python();
        let url = Url::parse("https://batch.emulator.local").unwrap();
        let emulator = Arc::new(InMemoryEmulatorHttpClient::new(
            VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())]).unwrap(),
        ));
        emulator.store().create_database("sales");
        emulator.store().create_container(
            "sales",
            "orders",
            PartitionKeyDefinition::from("/customerId"),
        );
        let runtime = emulator.runtime_builder().build().await.unwrap();
        let driver = runtime
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
                    .build(),
            )
            .await
            .unwrap();
        let container = driver
            .resolve_container("sales", "orders", Default::default())
            .await
            .unwrap();
        let response = driver
            .execute_singleton_operation(
                CosmosOperation::create_item(ItemReference::from_name(
                    &container,
                    PartitionKey::from("customer-17"),
                    "order-17",
                ))
                .with_body(br#"{"id":"order-17","customerId":"customer-17"}"#.to_vec()),
                Default::default(),
            )
            .await
            .unwrap();
        let error = driver
            .resolve_container("sales", "missing", Default::default())
            .await
            .unwrap_err();
        (response, error)
    }

    fn assert_incomplete(payload: Bound<'_, PyAny>) {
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

    #[tokio::test]
    async fn batch_completion_preserves_responses_and_marks_details_incomplete() {
        let (response, _) = response_and_metadata_error().await;
        let diagnostics = response.diagnostics();
        Python::with_gil(|py| {
            let result = BatchResult::Executed(Ok(response));
            let ordinary = finish_batch(py, result.clone(), false).unwrap();
            let traced = finish_batch(py, result, true).unwrap();
            assert!(traced.get_item(0).unwrap().eq(ordinary).unwrap());
            assert_incomplete(traced.get_item(1).unwrap());

            let error = CosmosError::builder()
                .with_status(CosmosStatus::new(StatusCode::BadRequest))
                .with_diagnostics(diagnostics)
                .with_message("request rejected")
                .build();
            let result = BatchResult::Executed(Err(error));
            let ordinary = finish_batch(py, result.clone(), false).unwrap();
            let traced = finish_batch(py, result, true).unwrap();
            assert!(traced.get_item(0).unwrap().eq(ordinary).unwrap());
            assert_incomplete(traced.get_item(1).unwrap());
        });
    }

    #[tokio::test]
    async fn batch_completion_preserves_metadata_transport_and_timeout_errors() {
        let (response, metadata) = response_and_metadata_error().await;
        let diagnostics = response.diagnostics();
        let timeout = CosmosStatus::new(StatusCode::RequestTimeout)
            .with_sub_status(status_codes::substatus::CLIENT_OPERATION_TIMEOUT.value());
        let errors = [
            BatchResult::ContainerLookupFailed(metadata),
            BatchResult::Executed(Err(CosmosError::builder()
                .with_status(CosmosStatus::new(StatusCode::ServiceUnavailable))
                .with_diagnostics(diagnostics.clone())
                .with_message("transport failed")
                .build())),
            BatchResult::Executed(Err(CosmosError::builder()
                .with_status(timeout)
                .with_diagnostics(diagnostics)
                .with_message("expired")
                .build())),
        ];
        Python::with_gil(|py| {
            for result in errors {
                let ordinary = finish_batch(py, result.clone(), false).unwrap_err();
                let traced = finish_batch(py, result, true).unwrap_err();
                assert!(ordinary.get_type_bound(py).is(&traced.get_type_bound(py)));
                assert!(ordinary
                    .value_bound(py)
                    .getattr("args")
                    .unwrap()
                    .eq(traced.value_bound(py).getattr("args").unwrap())
                    .unwrap());
                assert!(!ordinary
                    .value_bound(py)
                    .hasattr("_cosmos_attempt_payload")
                    .unwrap());
                assert_incomplete(
                    traced
                        .value_bound(py)
                        .getattr("_cosmos_attempt_payload")
                        .unwrap(),
                );
            }
        });
    }

    const PATHS: [&str; 3] = ["/state", "/city", "/zipcode"];
    const VALUES: [&str; 3] = ["WA", "Seattle", "98101"];

    fn key_definition(paths: usize) -> PartitionKeyDefinition {
        PartitionKeyDefinition::new(PATHS[..paths].iter().map(|path| (*path).into()).collect())
            .with_kind(PartitionKeyKind::MultiHash)
            .with_version(PartitionKeyVersion::V2)
    }

    fn key(values: usize) -> PartitionKey {
        PartitionKey::try_from(
            VALUES[..values]
                .iter()
                .map(|value| PartitionKeyValue::from(*value))
                .collect::<Vec<_>>(),
        )
        .unwrap()
    }

    const ORDER: &str = r#"{"id":"order-1","state":"WA","city":"Seattle","zipcode":"98101"}"#;

    /// One long-lived client and the container data it reaches.
    struct Account {
        emulator: Arc<InMemoryEmulatorHttpClient>,
        url: Url,
        driver: Arc<CosmosDriver>,
        container_reads: Arc<azure_data_cosmos_driver::fault_injection::FaultInjectionRule>,
    }

    async fn new_driver(
        emulator: &Arc<InMemoryEmulatorHttpClient>,
        url: &Url,
    ) -> Arc<CosmosDriver> {
        emulator
            .runtime_builder()
            .build()
            .await
            .unwrap()
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(
                    url.clone(),
                    "ZW11bGF0b3Ita2V5",
                ))
                .build(),
            )
            .await
            .unwrap()
    }

    impl Account {
        /// Creates the container and a client that has already looked it up.
        async fn new(paths: usize) -> Self {
            use azure_data_cosmos_driver::fault_injection::{
                FaultInjectionConditionBuilder, FaultInjectionResultBuilder,
                FaultInjectionRuleBuilder, FaultOperationType,
            };
            crate::test_support::prepare_python();
            let url = Url::parse("https://recreate.emulator.local").unwrap();
            let emulator = Arc::new(InMemoryEmulatorHttpClient::new(
                VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                    .unwrap(),
            ));
            emulator.store().create_database("sales");
            emulator
                .store()
                .create_container("sales", "orders", key_definition(paths));
            // A short delay changes nothing; the rule only counts container lookups.
            let container_reads = Arc::new(
                FaultInjectionRuleBuilder::new(
                    "count-container-reads",
                    FaultInjectionResultBuilder::new()
                        .with_delay(std::time::Duration::from_millis(1))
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
            let driver = emulator
                .runtime_builder_with_fault_rules(vec![container_reads.clone()])
                .build()
                .await
                .unwrap()
                .create_driver(
                    DriverOptions::builder(AccountReference::with_account_key(
                        url.clone(),
                        "ZW11bGF0b3Ita2V5",
                    ))
                    .build(),
                )
                .await
                .unwrap();
            driver
                .resolve_container("sales", "orders", Default::default())
                .await
                .unwrap();
            Self {
                emulator,
                url,
                driver,
                container_reads,
            }
        }

        /// Deletes the container and creates it again with `paths` key paths,
        /// as another client would. The long-lived client is not told.
        fn recreate(&self, paths: usize) {
            self.emulator
                .store()
                .create_container("sales", "orders", key_definition(paths));
        }

        /// Writes or reads the order through a separate client, which always
        /// sees the current container.
        async fn order(
            &self,
            values: usize,
            create: bool,
        ) -> Result<CosmosResponse, CosmosError> {
            let driver = new_driver(&self.emulator, &self.url).await;
            let container = driver
                .resolve_container("sales", "orders", Default::default())
                .await
                .unwrap();
            let item = ItemReference::from_name(&container, key(values), "order-1");
            let operation = if create {
                CosmosOperation::create_item(item).with_body(ORDER.as_bytes().to_vec())
            } else {
                CosmosOperation::read_item(item)
            };
            driver
                .execute_singleton_operation(operation, Default::default())
                .await
        }

        /// Sends a batch or a delete by partition key through the long-lived
        /// client. Checks that it looked the container up again only when the
        /// key length differs from the definition it had cached.
        async fn run(&self, values: usize, batch: bool) -> BatchResult {
            let request = PartitionRequest {
                database: "sales".into(),
                container: "orders".into(),
                key: key(values),
                write: if batch {
                    PartitionWrite::Batch(
                        format!(r#"[{{"operationType":"Create","resourceBody":{ORDER}}}]"#)
                            .into_bytes(),
                    )
                } else {
                    PartitionWrite::Delete
                },
                modifiers: RequestHeadersAndOptions::for_tests(),
            };
            let expected = if values == self.cached_paths().await { 0 } else { 1 };
            let before = self.container_reads.hit_count();
            let result = Box::pin(request.execute(self.driver.clone()))
                .await
                .unwrap_or_else(|_| panic!("the request returned a Python error"));
            let refreshes = self.container_reads.hit_count() - before;
            assert_eq!(refreshes, expected, "container lookups for {values} key values");
            result
        }

        async fn cached_paths(&self) -> usize {
            self.driver
                .resolve_container("sales", "orders", Default::default())
                .await
                .unwrap()
                .partition_key_definition()
                .paths()
                .len()
        }
    }

    fn succeeded(result: BatchResult) {
        match result {
            BatchResult::Executed(Ok(response)) => {
                assert!(response.status().status_code().is_success())
            }
            BatchResult::Executed(Err(error)) => panic!("request failed: {error}"),
            BatchResult::PartitionKeyMismatch(error) => panic!("key rejected: {error}"),
            BatchResult::ContainerLookupFailed(error) => panic!("lookup failed: {error}"),
        }
    }

    fn rejected(result: BatchResult) -> (bool, Option<u16>) {
        let (by_binding, error) = match result {
            BatchResult::PartitionKeyMismatch(error) => (true, error),
            BatchResult::Executed(Err(error)) => (false, error),
            BatchResult::Executed(Ok(_)) => panic!("the request should have been rejected"),
            BatchResult::ContainerLookupFailed(error) => panic!("lookup failed: {error}"),
        };
        assert_eq!(error.status().status_code(), StatusCode::BadRequest);
        (by_binding, error.status().sub_status().map(|code| code.value()))
    }

    #[tokio::test]
    async fn partition_writes_recover_after_the_container_gets_a_new_key_definition() {
        for (old_paths, new_paths) in [(2, 3), (3, 2)] {
            let account = Account::new(old_paths).await;
            account.recreate(new_paths);
            succeeded(account.run(new_paths, true).await);
            assert!(account.order(new_paths, false).await.is_ok());

            let account = Account::new(old_paths).await;
            account.recreate(new_paths);
            account.order(new_paths, true).await.unwrap();
            succeeded(account.run(new_paths, false).await);
            assert_eq!(
                account
                    .order(new_paths, false)
                    .await
                    .unwrap_err()
                    .status()
                    .status_code(),
                StatusCode::NotFound,
            );
        }
    }

    #[tokio::test]
    async fn partition_writes_keep_their_errors_when_the_container_is_unchanged() {
        let account = Account::new(2).await;
        succeeded(account.run(2, true).await);
        account.order(2, false).await.unwrap();

        let account = Account::new(2).await;
        assert_eq!(rejected(account.run(1, true).await), (true, Some(1001)));
        assert_eq!(rejected(account.run(3, true).await), (false, Some(20101)));
        assert_eq!(
            account.order(2, false).await.unwrap_err().status().status_code(),
            StatusCode::NotFound,
        );

        account.order(2, true).await.unwrap();
        for values in [1, 3] {
            assert_eq!(rejected(account.run(values, false).await), (false, None));
        }
        account.order(2, false).await.unwrap();
    }
}
