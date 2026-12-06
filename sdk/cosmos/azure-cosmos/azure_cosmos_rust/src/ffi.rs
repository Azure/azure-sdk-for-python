// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Python entry points for item operations, database and container metadata,
//! and provisioned throughput.
//!
//! Each function checks that the request is for the expected operation, reads
//! its inputs, and runs it. Async forms check their inputs before returning the
//! awaitable. Checks that need the container's details, such as reading the
//! partition key from the body, run when the awaitable runs.

mod containers;
mod databases;
mod feed_ranges;
mod offers;

use crate::wire::{
    execute_item_operation_async, execute_item_operation_sync, extract_body_bytes,
    extract_create_item_id, extract_database_prepared_inputs, extract_item_operation_inputs,
    extract_required_item_id, partition_key_input::BindingPartitionKey,
    run_create_database_operation, run_create_database_operation_async,
    run_delete_database_operation, run_delete_database_operation_async,
    run_get_throughput_operation, run_get_throughput_operation_async, run_list_databases_operation,
    run_list_databases_operation_async, run_query_databases_operation,
    run_query_databases_operation_async, run_read_database_operation,
    run_read_database_operation_async, run_replace_throughput_operation,
    run_replace_throughput_operation_async, settings::extract_settings, ItemTarget,
    RequestHeadersAndOptions,
};
use azure_core::http::headers::HeaderName;
use azure_data_cosmos_driver::models::{CosmosOperation, ItemReference, Precondition};
use azure_data_cosmos_driver::options::PatchStrategy;
use pyo3::{
    exceptions::{PyTypeError, PyValueError},
    prelude::*,
    types::PyTuple,
};

pub(crate) use containers::{
    create_container, create_container_async, delete_container, delete_container_async,
    list_containers, list_containers_async, query_containers, query_containers_async,
    read_container, read_container_async, replace_container, replace_container_async,
};
pub(crate) use databases::{
    create_database, create_database_async, delete_database, delete_database_async, list_databases,
    list_databases_async, query_databases, query_databases_async, read_database,
    read_database_async,
};
pub(crate) use feed_ranges::{
    feed_range_from_partition_key, feed_range_from_partition_key_async, is_feed_range_subset,
    is_feed_range_subset_async, read_feed_ranges, read_feed_ranges_async,
};
pub(crate) use offers::{
    get_throughput, get_throughput_async, replace_throughput, replace_throughput_async,
};

const REPLACE_THROUGHPUT_ID_REQUIRED: &str = "replace_throughput: item_id is required (the offer RID to overwrite, resolved from the throughput offer's `_self`)";
const DELETE_DATABASE_ID_REQUIRED: &str =
    "delete_database: item_id is required (the id of the database to delete)";
const READ_DATABASE_ID_REQUIRED: &str =
    "read_database: item_id is required (the id of the database to read)";

struct OfferReplaceInputs {
    modifiers: RequestHeadersAndOptions,
    offer_id: String,
    body_bytes: Vec<u8>,
}

/// Read the request settings and body for an account-level request, such as
/// creating or querying databases and reading throughput. No container link or
/// partition key is read.
fn extract_account_body_inputs(
    prepared: &Bound<'_, PyAny>,
) -> PyResult<(RequestHeadersAndOptions, Vec<u8>)> {
    let modifiers = extract_settings(prepared)?;
    let body_bytes = extract_body_bytes(prepared)?;
    Ok((modifiers, body_bytes))
}

/// Read the inputs for replacing throughput: request settings, the offer id
/// from `item_id`, and the new throughput body.
fn extract_replace_throughput_inputs(prepared: &Bound<'_, PyAny>) -> PyResult<OfferReplaceInputs> {
    let (modifiers, body_bytes) = extract_account_body_inputs(prepared)?;
    let offer_id = extract_required_item_id(prepared, REPLACE_THROUGHPUT_ID_REQUIRED)?;
    Ok(OfferReplaceInputs {
        modifiers,
        offer_id,
        body_bytes,
    })
}

const READ_ITEM_ID_REQUIRED: &str = "read_item requires an item id or a _self link";
const READ_ITEM_PARTITION_KEY_REQUIRED: &str = "read_item requires an explicit partition key";
const REPLACE_ITEM_ID_REQUIRED: &str = "replace_item requires an item id or a _self link";
const DELETE_ITEM_ID_REQUIRED: &str = "delete_item requires an item id or a _self link";
const DELETE_ITEM_PARTITION_KEY_REQUIRED: &str = "delete_item requires an explicit partition key";
const PATCH_ITEM_ID_REQUIRED: &str = "patch_item requires an item id or a _self link";

/// Inputs for reading or deleting one item.
struct ItemInputs {
    container_link: String,
    partition_key: BindingPartitionKey,
    modifiers: RequestHeadersAndOptions,
    target: ItemTarget,
}

/// Inputs for writing one item when the item id is already known.
struct ItemBodyInputs {
    container_link: String,
    partition_key: BindingPartitionKey,
    modifiers: RequestHeadersAndOptions,
    item_id: String,
    body_bytes: Vec<u8>,
}

/// Inputs for a request that sends a body to a container.
struct BodyInputs {
    container_link: String,
    partition_key: BindingPartitionKey,
    modifiers: RequestHeadersAndOptions,
    body_bytes: Vec<u8>,
}

/// Check that the request uses the binding protocol version and that
/// `op` equals `expected`. Every operation calls this first.
pub(crate) fn validate_prepared_operation(
    prepared: &Bound<'_, PyAny>,
    expected: &str,
) -> PyResult<()> {
    crate::wire::settings::validate_request_protocol(prepared)?;
    if prepared.getattr("op")?.extract::<String>()? != expected {
        return Err(PyValueError::new_err(format!(
            "The prepared request's op does not match the operation {expected}"
        )));
    }
    Ok(())
}

/// Read the inputs for reading or deleting one item. The partition key must be
/// given explicitly. If the request has `item_self_link`, that link chooses the
/// item; otherwise the item id does. The caller passes error messages that name
/// its operation.
fn extract_item_inputs(
    prepared: &Bound<'_, PyAny>,
    item_id_error: &'static str,
    partition_key_error: &'static str,
) -> PyResult<ItemInputs> {
    let (container_link, partition_key, modifiers) = extract_item_operation_inputs(prepared)?;
    if matches!(partition_key, BindingPartitionKey::Extract) {
        return Err(PyValueError::new_err(partition_key_error));
    }
    let target = item_target(prepared, || {
        extract_required_item_id(prepared, item_id_error)
    })?;
    Ok(ItemInputs {
        container_link,
        partition_key,
        modifiers,
        target,
    })
}

/// Read the inputs for creating or upserting one item. The item id comes from
/// `item_id`. If that field is None or empty, the id is read
/// from the body. If the field is missing or has the wrong type, this raises an
/// error instead of using the body.
fn extract_create_body_inputs(prepared: &Bound<'_, PyAny>) -> PyResult<ItemBodyInputs> {
    let BodyInputs {
        container_link,
        partition_key,
        modifiers,
        body_bytes,
    } = extract_body_inputs(prepared)?;
    let item_id = extract_create_item_id(prepared, &body_bytes)?;
    Ok(ItemBodyInputs {
        container_link,
        partition_key,
        modifiers,
        item_id,
        body_bytes,
    })
}

/// Read the container link, partition key, request settings, and body. Used by item writes.
fn extract_body_inputs(prepared: &Bound<'_, PyAny>) -> PyResult<BodyInputs> {
    let (container_link, partition_key, modifiers) = extract_item_operation_inputs(prepared)?;
    let body_bytes = extract_body_bytes(prepared)?;
    Ok(BodyInputs {
        container_link,
        partition_key,
        modifiers,
        body_bytes,
    })
}

/// Choose which item to target. Use the item's `_self` link when the SDK has it
/// (the customer passed the item as a dict). Otherwise use the item id.
fn item_target(
    prepared: &Bound<'_, PyAny>,
    item_id: impl FnOnce() -> PyResult<String>,
) -> PyResult<ItemTarget> {
    match prepared
        .getattr("item_self_link")?
        .extract::<Option<String>>()?
    {
        Some(link) => ItemTarget::from_self_link(&link),
        None => Ok(item_id()?.into()),
    }
}

/// Read the inputs for `read_item`. Raises if neither an item id nor a `_self`
/// link is given, or if the partition key is missing.
fn extract_read_item_inputs(prepared: &Bound<'_, PyAny>) -> PyResult<ItemInputs> {
    extract_item_inputs(
        prepared,
        READ_ITEM_ID_REQUIRED,
        READ_ITEM_PARTITION_KEY_REQUIRED,
    )
}

/// Check the patch conditions and return the If-Match condition, if any.
///
/// - An If-None-Match header raises TypeError.
/// - A body `"condition"` must be a string, and it makes the patch always run
///   on the service backend.
/// - An If-Match header is taken out of the custom headers and returned as a
///   typed condition. An empty value raises ValueError.
fn patch_precondition(
    modifiers: &mut RequestHeadersAndOptions,
    body: &[u8],
) -> PyResult<Option<Precondition>> {
    if modifiers
        .custom_headers
        .contains_key(&HeaderName::from_static("if-none-match"))
    {
        return Err(PyTypeError::new_err(
            "patch_item does not support If-None-Match.",
        ));
    }
    let payload: serde_json::Value = serde_json::from_slice(body)
        .map_err(|error| PyValueError::new_err(format!("Invalid patch body: {error}")))?;
    if let Some(condition) = payload.get("condition") {
        if !condition.is_string() {
            return Err(PyValueError::new_err(
                "patch_item condition must be a string.",
            ));
        }
        // Only the service backend can check a SQL condition, so always send the patch to it.
        modifiers.patch_strategy = Some(PatchStrategy::ServerSide);
    }
    modifiers
        .custom_headers
        .remove(&HeaderName::from_static("if-match"))
        .map(|value| {
            if value.as_str().trim().is_empty() {
                return Err(PyValueError::new_err(
                    "patch_item If-Match must be a non-empty ETag string.",
                ));
            }
            Ok(Precondition::if_match(value.as_str().to_owned()))
        })
        .transpose()
}

/// Build the patch operation, adding the If-Match condition when there is one.
fn patch_operation(
    item: ItemReference,
    body: Vec<u8>,
    precondition: Option<Precondition>,
) -> CosmosOperation {
    let operation = CosmosOperation::patch_item(item).with_body(body);
    match precondition {
        Some(precondition) => operation.with_precondition(precondition),
        None => operation,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use azure_core::http::Url;
    use azure_data_cosmos_driver::{
        in_memory_emulator::{
            ContainerConfig, InMemoryEmulatorHttpClient, VirtualAccountConfig, VirtualRegion,
        },
        models::{AccountReference, PartitionKey, PartitionKeyDefinition, ResponseBody},
        options::{BinaryEncodingOptions, DriverOptions, OperationOptionsBuilder},
    };
    use pyo3::types::{PyBytes, PyDict};
    use std::sync::Arc;

    #[test]
    fn filtered_patch_preserves_if_match_and_runs_on_the_server() {
        let mut settings = RequestHeadersAndOptions::for_tests();
        let key = HeaderName::from_static("if-match");
        settings.custom_headers.insert(key.clone(), "\"v1\"".into());
        let guard = patch_precondition(
            &mut settings,
            br#"{"condition":"FROM c WHERE c.n = 0","operations":[]}"#,
        )
        .unwrap();
        assert_eq!(guard, Some(Precondition::if_match("\"v1\"")));
        assert!(!settings.custom_headers.contains_key(&key));
        assert_eq!(settings.patch_strategy, Some(PatchStrategy::ServerSide));
    }

    #[test]
    fn patch_rejects_unsupported_or_malformed_guards() {
        pyo3::prepare_freethreaded_python();
        Python::with_gil(|py| {
            for (header, value, body, type_error) in [
                (Some("if-none-match"), "*", b"{}".as_slice(), true),
                (Some("if-match"), " ", b"{}".as_slice(), false),
                (None, "", br#"{"condition":42}"#.as_slice(), false),
            ] {
                let mut settings = RequestHeadersAndOptions::for_tests();
                if let Some(header) = header {
                    settings
                        .custom_headers
                        .insert(HeaderName::from_static(header), value.into());
                }
                let error = patch_precondition(&mut settings, body).unwrap_err();
                if type_error {
                    assert!(error.is_instance_of::<PyTypeError>(py));
                } else {
                    assert!(error.is_instance_of::<PyValueError>(py));
                }
            }
        });
    }

    /// A patch request with the given headers and body. Every setting that the
    /// test does not set reads as None. consistency_level is missing, because
    /// any value for it, even None, is rejected.
    fn patch_request<'py>(
        py: Python<'py>,
        headers: &Bound<'py, PyDict>,
        body: &[u8],
    ) -> Bound<'py, PyAny> {
        let module = PyModule::from_code_bound(
            py,
            "class Unset:\n    def __getattr__(self, name):\n        if name == 'consistency_level':\n            raise AttributeError(name)\n        return None\n\n\
             def request(headers, body):\n    settings = Unset()\n    settings.protocol_version = 4\n\
             \x20   settings.item, settings.query, settings.resource = Unset(), Unset(), Unset()\n\
             \x20   key = Unset()\n    key.kind, key.values = 'components', ('pk',)\n\
             \x20   prepared = Unset()\n\
             \x20   prepared.__dict__.update(op='patch_item', protocol_version=4, container_link='dbs/db/colls/c',\n\
             \x20       item_id='item', item_self_link=None, partition_key=key, headers=headers,\n\
             \x20       body_bytes=body, settings=settings)\n    return prepared\n",
            "patch_request.py",
            "patch_request",
        )
        .unwrap();
        module
            .getattr("request")
            .unwrap()
            .call1((headers, PyBytes::new_bound(py, body)))
            .unwrap()
    }

    #[test]
    fn patch_rejects_if_none_match_before_driver_lookup() {
        pyo3::prepare_freethreaded_python();
        Python::with_gil(|py| {
            // The handle is not a driver, so reaching the driver lookup would
            // raise a different TypeError that does not name If-None-Match.
            let handle = pyo3::types::PyString::new_bound(py, "not-a-driver");
            for body in [
                br#"{"operations":[{"op":"set","path":"/n","value":2}]}"#.as_slice(),
                br#"{"condition":"FROM c","operations":[{"op":"set","path":"/n","value":2}]}"#
                    .as_slice(),
            ] {
                let headers = PyDict::new_bound(py);
                headers.set_item("IF-NONE-MATCH", "*").unwrap();
                let prepared = patch_request(py, &headers, body);
                for include_attempts in [false, true] {
                    for error in [
                        patch_item(py, handle.as_any(), &prepared, None, include_attempts)
                            .map(|_| ())
                            .unwrap_err(),
                        patch_item_async(py, handle.as_any(), &prepared, None, include_attempts)
                            .map(|_| ())
                            .unwrap_err(),
                    ] {
                        assert!(error.is_instance_of::<PyTypeError>(py));
                        assert!(error.to_string().contains("If-None-Match"), "{error}");
                    }
                }
            }
        });
    }

    #[test]
    fn request_for_another_operation_is_rejected_before_driver_lookup() {
        pyo3::prepare_freethreaded_python();
        Python::with_gil(|py| {
            let handle = pyo3::types::PyString::new_bound(py, "not-a-driver");
            let prepared = patch_request(py, &PyDict::new_bound(py), b"{}");
            let handle = handle.as_any();
            for error in [
                read_item(py, handle, &prepared, None, false).map(|_| ()),
                read_item_async(py, handle, &prepared, None, false).map(|_| ()),
                delete_item(py, handle, &prepared, None, false).map(|_| ()),
                create_item(py, handle, &prepared, None, false).map(|_| ()),
                crate::wire::batch::execute_item_batch(py, handle, &prepared, None, false)
                    .map(|_| ()),
                crate::wire::batch::execute_item_batch_async(py, handle, &prepared, None, false)
                    .map(|_| ()),
            ]
            .map(Result::unwrap_err)
            {
                assert!(error.is_instance_of::<PyValueError>(py));
                assert!(error.to_string().contains("does not match"), "{error}");
            }
        });
    }

    #[test]
    fn sync_and_async_batches_require_an_explicit_key_before_driver_lookup() {
        pyo3::prepare_freethreaded_python();
        Python::with_gil(|py| {
            let module = pyo3::wrap_pymodule!(crate::_rust)(py).into_bound(py);
            let prepared = patch_request(py, &PyDict::new_bound(py), b"[]");
            prepared.setattr("op", "execute_item_batch").unwrap();
            let key = prepared.getattr("partition_key").unwrap();
            key.setattr("kind", "extract").unwrap();
            key.setattr("values", pyo3::types::PyTuple::empty_bound(py))
                .unwrap();
            for name in ["execute_item_batch", "execute_item_batch_async"] {
                let error = module
                    .getattr(name)
                    .unwrap()
                    .call1((py.None(), &prepared))
                    .unwrap_err();
                assert!(error.is_instance_of::<PyValueError>(py));
                assert!(error.to_string().contains("explicit partition key"));
            }
        });
    }

    #[tokio::test]
    async fn guarded_auto_patch_handles_server_and_client_side_mutations() {
        pyo3::prepare_freethreaded_python();
        let url = Url::parse("https://patch.emulator.local").unwrap();
        let emulator = Arc::new(InMemoryEmulatorHttpClient::new(
            VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())]).unwrap(),
        ));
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
        let container = driver
            .resolve_container("db", "c", Default::default())
            .await
            .unwrap();
        let item = ItemReference::from_name(&container, PartitionKey::from("pk"), "item");
        driver
            .execute_singleton_operation(
                CosmosOperation::create_item(item.clone())
                    .with_body(br#"{"id":"item","pk":"pk","n":0}"#.to_vec()),
                Default::default(),
            )
            .await
            .unwrap();
        for op in ["set", "incr"] {
            let read = driver
                .execute_singleton_operation(
                    CosmosOperation::read_item(item.clone()),
                    Default::default(),
                )
                .await
                .unwrap();
            let etag = read.headers().etag.as_ref().unwrap().to_string();
            let body = serde_json::to_vec(&serde_json::json!({
                "operations": [{"op": op, "path": "/n", "value": 2}]
            }))
            .unwrap();
            let mut settings = RequestHeadersAndOptions::for_tests();
            settings
                .custom_headers
                .insert(HeaderName::from_static("if-match"), etag.into());
            let guard = patch_precondition(&mut settings, &body).unwrap();
            let success = driver
                .execute_singleton_operation(
                    patch_operation(item.clone(), body.clone(), guard.clone()),
                    Default::default(),
                )
                .await
                .unwrap();
            assert_eq!(u16::from(success.status().status_code()), 200);
            // The same condition is now out of date, so the patch must not run again.
            let rejected = driver
                .execute_singleton_operation(
                    patch_operation(item.clone(), body, guard),
                    Default::default(),
                )
                .await
                .unwrap_err();
            assert_eq!(u16::from(rejected.status().status_code()), 412);
        }
        let final_read = driver
            .execute_singleton_operation(CosmosOperation::read_item(item), Default::default())
            .await
            .unwrap();
        let ResponseBody::Bytes(bytes) = final_read.body() else {
            panic!("Expected a JSON item");
        };
        let stored: serde_json::Value = serde_json::from_slice(bytes).unwrap();
        // set 2, then incr 2. The two rejected patches changed nothing.
        assert_eq!(stored["n"], 4);
    }
}

/// Create a new item. Fails if an item with the same id and partition key
/// already exists. The id comes from `item_id`; if that is None or empty, it is
/// read from the `"id"` field of the body.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn create_item<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    validate_prepared_operation(prepared, "create_item")?;
    let ItemBodyInputs {
        container_link,
        partition_key,
        mut modifiers,
        item_id,
        body_bytes,
    } = extract_create_body_inputs(prepared)?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;

    execute_item_operation_sync(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        item_id.into(),
        body_bytes,
        "create_item",
        true,
        include_attempts,
        |item_ref, body| CosmosOperation::create_item(item_ref).with_body(body),
    )
}

/// Create the item, or replace it if an item with the same id and partition key
/// already exists. If-Match and If-None-Match headers are sent unchanged.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn upsert_item<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    validate_prepared_operation(prepared, "upsert_item")?;
    let ItemBodyInputs {
        container_link,
        partition_key,
        mut modifiers,
        item_id,
        body_bytes,
    } = extract_create_body_inputs(prepared)?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;

    execute_item_operation_sync(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        item_id.into(),
        body_bytes,
        "upsert_item",
        true,
        include_attempts,
        |item_ref, body| CosmosOperation::upsert_item(item_ref).with_body(body),
    )
}

/// Replace an existing item. The item to replace is chosen from the request,
/// not from the body: the `_self` link when the customer passed a dict,
/// otherwise `item_id`. A `_self` link can use resource IDs or names. With
/// resource IDs, a different item created later with the same id has a
/// different resource ID, so it is not replaced. With names, the link can
/// still match that new item.
///
/// Returns the saved item unless the customer set `no_response=True`. If-Match
/// and If-None-Match headers are sent unchanged.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn replace_item<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    validate_prepared_operation(prepared, "replace_item")?;
    let BodyInputs {
        container_link,
        partition_key,
        mut modifiers,
        body_bytes,
    } = extract_body_inputs(prepared)?;
    let target = item_target(prepared, || {
        extract_required_item_id(prepared, REPLACE_ITEM_ID_REQUIRED)
    })?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;

    execute_item_operation_sync(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        target,
        body_bytes,
        "replace_item",
        true,
        include_attempts,
        |item_ref, body| CosmosOperation::replace_item(item_ref).with_body(body),
    )
}

/// Delete an item by its `_self` link or id. Needs an explicit partition key.
/// Sends no body.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn delete_item<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    validate_prepared_operation(prepared, "delete_item")?;
    let ItemInputs {
        container_link,
        partition_key,
        mut modifiers,
        target,
    } = extract_item_inputs(
        prepared,
        DELETE_ITEM_ID_REQUIRED,
        DELETE_ITEM_PARTITION_KEY_REQUIRED,
    )?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;

    execute_item_operation_sync(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        target,
        Vec::new(),
        "delete_item",
        false,
        include_attempts,
        |item_ref, _| CosmosOperation::delete_item(item_ref),
    )
}

/// Read an item by its `_self` link or id. Needs an explicit partition key.
/// Sends no body. If-None-Match is sent as given.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn read_item<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    validate_prepared_operation(prepared, "read_item")?;
    let ItemInputs {
        container_link,
        partition_key,
        mut modifiers,
        target,
    } = extract_read_item_inputs(prepared)?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;

    execute_item_operation_sync(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        target,
        Vec::new(),
        "read_item",
        false,
        include_attempts,
        |item_ref, _| CosmosOperation::read_item(item_ref),
    )
}

/// Change parts of an item without sending the whole item.
///
/// Patch requires a partition key and an item ID or self link. It accepts
/// If-Match, but not If-None-Match. A patch with a condition always runs on
/// the service backend; without one, the driver chooses how to run it.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn patch_item<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    validate_prepared_operation(prepared, "patch_item")?;
    let BodyInputs {
        container_link,
        partition_key,
        mut modifiers,
        body_bytes,
    } = extract_body_inputs(prepared)?;
    let target = item_target(prepared, || {
        extract_required_item_id(prepared, PATCH_ITEM_ID_REQUIRED)
    })?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;
    let precondition = patch_precondition(&mut modifiers, &body_bytes)?;
    if matches!(partition_key, BindingPartitionKey::Extract) {
        return Err(PyValueError::new_err(
            "patch_item requires an explicit partition key",
        ));
    }

    execute_item_operation_sync(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        target,
        body_bytes,
        "patch_item",
        true,
        include_attempts,
        move |item_ref, body| patch_operation(item_ref, body, precondition.clone()),
    )
}

/// Async form of `create_item`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn create_item_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    validate_prepared_operation(prepared, "create_item")?;
    let ItemBodyInputs {
        container_link,
        partition_key,
        mut modifiers,
        item_id,
        body_bytes,
    } = extract_create_body_inputs(prepared)?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;

    execute_item_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        item_id.into(),
        body_bytes,
        "create_item",
        true,
        include_attempts,
        |item_ref, body| CosmosOperation::create_item(item_ref).with_body(body),
    )
}

/// Async form of `upsert_item`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn upsert_item_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    validate_prepared_operation(prepared, "upsert_item")?;
    let ItemBodyInputs {
        container_link,
        partition_key,
        mut modifiers,
        item_id,
        body_bytes,
    } = extract_create_body_inputs(prepared)?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;

    execute_item_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        item_id.into(),
        body_bytes,
        "upsert_item",
        true,
        include_attempts,
        |item_ref, body| CosmosOperation::upsert_item(item_ref).with_body(body),
    )
}

/// Async form of `replace_item`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn replace_item_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    validate_prepared_operation(prepared, "replace_item")?;
    let BodyInputs {
        container_link,
        partition_key,
        mut modifiers,
        body_bytes,
    } = extract_body_inputs(prepared)?;
    let target = item_target(prepared, || {
        extract_required_item_id(prepared, REPLACE_ITEM_ID_REQUIRED)
    })?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;

    execute_item_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        target,
        body_bytes,
        "replace_item",
        true,
        include_attempts,
        |item_ref, body| CosmosOperation::replace_item(item_ref).with_body(body),
    )
}

/// Async form of `delete_item`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn delete_item_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    validate_prepared_operation(prepared, "delete_item")?;
    let ItemInputs {
        container_link,
        partition_key,
        mut modifiers,
        target,
    } = extract_item_inputs(
        prepared,
        DELETE_ITEM_ID_REQUIRED,
        DELETE_ITEM_PARTITION_KEY_REQUIRED,
    )?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;

    execute_item_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        target,
        Vec::new(),
        "delete_item",
        false,
        include_attempts,
        |item_ref, _| CosmosOperation::delete_item(item_ref),
    )
}

/// Async form of `read_item`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn read_item_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    validate_prepared_operation(prepared, "read_item")?;
    let ItemInputs {
        container_link,
        partition_key,
        mut modifiers,
        target,
    } = extract_read_item_inputs(prepared)?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;

    execute_item_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        target,
        Vec::new(),
        "read_item",
        false,
        include_attempts,
        |item_ref, _| CosmosOperation::read_item(item_ref),
    )
}

/// Async form of `patch_item`. Returns an awaitable that gives the same result.
#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, timeout_seconds=None, include_attempts=false))]
pub(crate) fn patch_item_async<'py>(
    py: Python<'py>,
    driver_handle: &Bound<'_, PyAny>,
    prepared: &Bound<'py, PyAny>,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    validate_prepared_operation(prepared, "patch_item")?;
    let BodyInputs {
        container_link,
        partition_key,
        mut modifiers,
        body_bytes,
    } = extract_body_inputs(prepared)?;
    let target = item_target(prepared, || {
        extract_required_item_id(prepared, PATCH_ITEM_ID_REQUIRED)
    })?;
    modifiers.remaining_binding_timeout =
        crate::wire::deadline::parse_remaining_timeout(timeout_seconds)?;
    let precondition = patch_precondition(&mut modifiers, &body_bytes)?;
    if matches!(partition_key, BindingPartitionKey::Extract) {
        return Err(PyValueError::new_err(
            "patch_item requires an explicit partition key",
        ));
    }

    execute_item_operation_async(
        py,
        &*driver_handle.extract::<PyRef<'_, crate::runtime::DriverHandle>>()?,
        &container_link,
        partition_key,
        modifiers,
        target,
        body_bytes,
        "patch_item",
        true,
        include_attempts,
        move |item_ref, body| patch_operation(item_ref, body, precondition.clone()),
    )
}
