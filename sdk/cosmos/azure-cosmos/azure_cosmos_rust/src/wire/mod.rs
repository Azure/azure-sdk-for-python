// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

pub(crate) mod batch;
#[cfg(unix)]
mod batched_completion;
mod container_metadata;
mod containers;
mod databases;
pub(crate) mod deadline;
mod diagnostics;
mod driver_runner;
mod errors;
pub(crate) mod feed_range;
pub(crate) mod item_feed;
mod items;
#[cfg(any(test, feature = "test-probes"))]
pub(crate) mod lifecycle;
mod offers;
pub(crate) mod partition_key_input;
pub(crate) mod read_many;
mod request;
mod response;
pub(crate) mod settings;
pub(crate) use container_metadata::{
    forget_used_containers, metadata_error, refresh_container_if_recreated,
    refresh_container_if_recreated_async,
};
pub(crate) use containers::{
    run_create_container_operation, run_create_container_operation_async,
    run_delete_container_operation, run_delete_container_operation_async,
    run_list_containers_operation, run_list_containers_operation_async,
    run_query_containers_operation, run_query_containers_operation_async,
    run_read_container_operation, run_read_container_operation_async,
    run_replace_container_operation, run_replace_container_operation_async,
};
pub(crate) use databases::{
    run_create_database_operation, run_create_database_operation_async,
    run_delete_database_operation, run_delete_database_operation_async,
    run_list_databases_operation, run_list_databases_operation_async,
    run_query_databases_operation, run_query_databases_operation_async,
    run_read_database_operation, run_read_database_operation_async,
};
pub(crate) use diagnostics::CAPTURE_LOG_DIAGNOSTICS;
#[cfg(feature = "test-probes")]
pub(crate) use diagnostics::{attempt_count, diagnostics_json_count, operation_count, retry_count};
pub(crate) use driver_runner::async_completion_path;
pub use errors::{_DriverResponseError, _DriverTransportError, _UnsupportedQueryFeatureError};
pub(crate) use items::{
    execute_item_operation_async, execute_item_operation_sync, ItemCall, ItemTarget,
};
pub(crate) use offers::{
    run_get_throughput_operation, run_get_throughput_operation_async, run_offer_operation,
    run_offer_operation_async,
};
pub(crate) use request::{
    extract_body_bytes, extract_container_point_prepared_inputs, extract_create_item_id,
    extract_database_link_inputs, extract_database_prepared_inputs, extract_item_operation_inputs,
    extract_required_item_id, extract_required_target_id, RequestHeadersAndOptions,
};

/// Cancels a running task when this guard is dropped, for example when an async
/// call is cancelled. Cancelling does not undo requests already sent to the
/// service backend, and the task may not stop at once.
struct AbortOnDrop(tokio::task::AbortHandle);

impl Drop for AbortOnDrop {
    fn drop(&mut self) {
        self.0.abort();
    }
}
