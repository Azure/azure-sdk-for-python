// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

pub(crate) mod batch;
mod container_metadata;
pub(crate) mod deadline;
mod diagnostics;
mod driver_runner;
mod errors;
pub(crate) mod item_feed;
mod items;
pub(crate) mod partition_key_input;
pub(crate) mod read_many;
mod request;
mod response;
pub(crate) mod settings;
pub(crate) use container_metadata::{
    driver_setup_error, forget_used_containers, refresh_container_if_recreated,
    refresh_container_if_recreated_async,
};
pub use errors::{_DriverResponseError, _DriverTransportError, _UnsupportedQueryFeatureError};
pub(crate) use items::{execute_item_operation_async, execute_item_operation_sync, ItemTarget};
pub(crate) use request::{
    extract_body_bytes, extract_create_item_id, extract_item_operation_inputs,
    extract_required_item_id, RequestHeadersAndOptions,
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
