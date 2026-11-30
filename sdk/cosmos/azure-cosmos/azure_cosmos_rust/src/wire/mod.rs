// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Runs operations on the driver and turns the results into Python values.
//!
//! For example, a read of "order-42" arrives with the container link
//! "dbs/sales/colls/orders", a partition key, and request settings. These
//! functions get the driver from the driver handle, build the operation, and
//! run it.
//!
//! Most results are returned as the tuple
//! `(status, sub_status, headers, body_bytes, diagnostics)`. Container details
//! and feed pages use their own shapes. An error with no response does not mean
//! the service backend did no work.

// Modules ----------------------------------------------------------------
pub(crate) mod batch;
mod container_metadata;
mod containers;
mod databases;
pub(crate) mod deadline;
mod diagnostics;
mod driver_runner;
mod errors;
mod feed_range;
pub(crate) mod item_feed;
mod items;
#[cfg(any(test, feature = "test-probes"))]
pub(crate) mod lifecycle;
mod offers;
pub(crate) mod partition_key_input;
mod query;
mod request;
mod response;
pub(crate) mod settings;

// Public-facing exception re-exports (lib.rs registers these) ------------
pub use errors::{_DriverResponseError, _DriverTransportError, _UnsupportedQueryFeatureError};

pub(crate) use container_metadata::{
    driver_setup_error, run_get_container_metadata_operation,
    run_get_container_metadata_operation_async,
};

// Diagnostics counter re-exports (pub(crate) so lib.rs can register them) ---
#[cfg(feature = "test-probes")]
pub(crate) use diagnostics::{attempt_count, operation_count, retry_count};

// Request-side re-exports ------------------------------------------------
// pub(crate): ffi/mod.rs imports these by explicit crate::wire:: path.
pub(crate) use request::{
    extract_body_bytes, extract_item_operation_inputs,
    extract_container_feed_prepared_inputs, extract_container_point_prepared_inputs,
    extract_create_item_id, extract_database_prepared_inputs,
    extract_read_feed_ranges_force_refresh, extract_required_item_id, RequestHeadersAndOptions,
};

// Operation re-exports --------------------------------------------------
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
pub(crate) use feed_range::{
    run_feed_range_from_partition_key_operation, run_feed_range_from_partition_key_operation_async,
    run_is_feed_range_subset_operation, run_is_feed_range_subset_operation_async,
    run_read_feed_ranges_operation, run_read_feed_ranges_operation_async,
};
pub(crate) use items::{execute_item_operation_async, execute_item_operation_sync, ItemTarget};
pub(crate) use offers::{
    run_get_throughput_operation, run_get_throughput_operation_async, run_replace_throughput_operation,
    run_replace_throughput_operation_async,
};
pub(crate) use query::{run_query_operation, run_query_operation_async};

// ---------------------------------------------------------------------------
// Task cancellation
// ---------------------------------------------------------------------------

/// Cancels a running task when this guard is dropped, for example when an async
/// call is cancelled. Cancelling does not undo requests already sent to the
/// service backend, and the task may not stop at once.
struct AbortOnDrop(tokio::task::AbortHandle);

impl Drop for AbortOnDrop {
    fn drop(&mut self) {
        self.0.abort();
    }
}

#[cfg(test)]
mod tests {
    // AbortOnDrop cancellation safety ------------------------------------
    //
    // For this yielding/sleeping task, dropping the guard produces a cancelled
    // join result and leaves the completion flag unset. This does not exercise
    // Python cancellation, blocking callbacks, network cleanup, or service work.

    #[tokio::test]
    async fn abort_on_drop_aborts_in_flight_task() {
        use std::sync::{
            atomic::{AtomicBool, Ordering},
            Arc,
        };

        let completed = Arc::new(AtomicBool::new(false));
        let completed_clone = Arc::clone(&completed);

        let join = tokio::spawn(async move {
            // Supply a cancellation point if the task is polled before abort.
            tokio::task::yield_now().await;
            tokio::time::sleep(std::time::Duration::from_secs(60)).await;
            completed_clone.store(true, Ordering::SeqCst);
        });

        let guard = super::AbortOnDrop(join.abort_handle());

        // Give the task a chance to start and reach its first yield point.
        tokio::task::yield_now().await;

        // Request cancellation, then await the join result below.
        drop(guard);

        let result = join.await;
        assert!(result.unwrap_err().is_cancelled());
        assert!(!completed.load(Ordering::SeqCst));
    }
}
