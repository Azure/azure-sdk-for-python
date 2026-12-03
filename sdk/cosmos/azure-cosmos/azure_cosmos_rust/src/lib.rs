// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Registers everything the Python part of the SDK can call in
//! `azure.cosmos._rust`.
//!
//! The build makes one compiled library. Maturin names it `_rust` (`.pyd` on
//! Windows, `.so` on other systems) and places it in `azure/cosmos/`. The
//! driver library is linked into it. Query plan files (QueryPlanInterop) are
//! packaged separately.
//!
//! Most operation functions take a driver handle and a prepared request. They
//! return a tuple of 5 values: `(status, sub_status, headers, body,
//! diagnostics)`. With `include_attempts=True`, they return
//! `(response tuple, attempt details)` instead. Container metadata lookup
//! returns a 4-field tuple.
//! Every operation function has an `_async` form that returns a Python
//! awaitable instead of the result.
//!
//! `azure/cosmos/_rust.pyi` lists every export with its parameters. A unit test
//! checks that it matches the built module.

#[cfg(test)]
#[path = "../build_commit.rs"]
mod build_commit;
mod credential;
mod driver_runtime;
mod feed_range_subset;
mod ffi;
#[cfg(test)]
#[path = "../query_plan_binary.rs"]
mod query_plan_binary;
mod runtime;
#[cfg(test)]
mod test_support;
mod wire;

use pyo3::prelude::*;

/// Adds a Rust function to the module.
macro_rules! add_pyfn {
    ($module:expr, $function:path) => {
        $module.add_function(wrap_pyfunction!($function, $module)?)?;
    };
}

// The function name must match `module-name` in `pyproject.toml`.
/// The compiled part of the Azure Cosmos DB SDK. Use the public `azure.cosmos`
/// API instead of this module.
#[pymodule]
fn _rust(_py: Python<'_>, m: &Bound<'_, PyModule>) -> PyResult<()> {
    // Classes.
    m.add_class::<driver_runtime::RuntimeHandle>()?;
    m.add_class::<runtime::DriverHandle>()?;
    m.add_class::<wire::item_feed::ItemFeedCursor>()?;

    // Request settings.
    add_pyfn!(m, wire::settings::_request_settings_schema);

    // Runtime and driver handles.
    add_pyfn!(m, driver_runtime::create_runtime);
    add_pyfn!(m, driver_runtime::create_runtime_async);
    add_pyfn!(m, runtime::acquire_driver_handle);
    add_pyfn!(m, runtime::release_driver_handle);
    add_pyfn!(m, runtime::validate_runtime_configuration);
    add_pyfn!(m, runtime::runtime_configuration);

    // Operations. Each one is registered next to its `_async` form. Async forms
    // return Python awaitables. The work runs as a background task, so no
    // Python thread is blocked while it runs.

    // Items.
    add_pyfn!(m, ffi::create_item);
    add_pyfn!(m, ffi::create_item_async);
    add_pyfn!(m, ffi::upsert_item);
    add_pyfn!(m, ffi::upsert_item_async);
    add_pyfn!(m, ffi::replace_item);
    add_pyfn!(m, ffi::replace_item_async);
    add_pyfn!(m, ffi::delete_item);
    add_pyfn!(m, ffi::delete_item_async);
    add_pyfn!(m, ffi::read_item);
    add_pyfn!(m, ffi::read_item_async);
    add_pyfn!(m, ffi::patch_item);
    add_pyfn!(m, ffi::patch_item_async);

    // Batch.
    add_pyfn!(m, wire::batch::execute_item_batch);
    add_pyfn!(m, wire::batch::execute_item_batch_async);
    add_pyfn!(m, wire::batch::delete_all_items_by_partition_key);
    add_pyfn!(m, wire::batch::delete_all_items_by_partition_key_async);

    // Queries and feeds.
    add_pyfn!(m, wire::item_feed::fetch_page_with_cursor);
    add_pyfn!(m, wire::item_feed::fetch_page_with_cursor_async);

    // Feed ranges.
    add_pyfn!(m, ffi::read_feed_ranges);
    add_pyfn!(m, ffi::read_feed_ranges_async);
    add_pyfn!(m, ffi::feed_range_from_partition_key);
    add_pyfn!(m, ffi::feed_range_from_partition_key_async);
    add_pyfn!(m, ffi::is_feed_range_subset);
    add_pyfn!(m, ffi::is_feed_range_subset_async);

    // Throughput.
    add_pyfn!(m, ffi::get_throughput);
    add_pyfn!(m, ffi::get_throughput_async);
    add_pyfn!(m, ffi::replace_throughput);
    add_pyfn!(m, ffi::replace_throughput_async);

    // Databases.
    add_pyfn!(m, ffi::create_database);
    add_pyfn!(m, ffi::create_database_async);
    add_pyfn!(m, ffi::read_database);
    add_pyfn!(m, ffi::read_database_async);
    add_pyfn!(m, ffi::delete_database);
    add_pyfn!(m, ffi::delete_database_async);
    add_pyfn!(m, ffi::list_databases);
    add_pyfn!(m, ffi::list_databases_async);
    add_pyfn!(m, ffi::query_databases);
    add_pyfn!(m, ffi::query_databases_async);

    // Containers.
    add_pyfn!(m, ffi::create_container);
    add_pyfn!(m, ffi::create_container_async);
    add_pyfn!(m, ffi::read_container);
    add_pyfn!(m, ffi::read_container_async);
    add_pyfn!(m, ffi::replace_container);
    add_pyfn!(m, ffi::replace_container_async);
    add_pyfn!(m, ffi::delete_container);
    add_pyfn!(m, ffi::delete_container_async);
    add_pyfn!(m, ffi::list_containers);
    add_pyfn!(m, ffi::list_containers_async);
    add_pyfn!(m, ffi::query_containers);
    add_pyfn!(m, ffi::query_containers_async);
    add_pyfn!(m, ffi::get_container_metadata);
    add_pyfn!(m, ffi::get_container_metadata_async);

    // Test builds only.
    #[cfg(feature = "test-probes")]
    {
        m.add_class::<wire::lifecycle::AsyncOperationProbe>()?;
        add_pyfn!(m, runtime::_debug_fault_injection_rule_hit_count);
        add_pyfn!(m, runtime::_debug_set_fault_injection_rule_enabled);
        add_pyfn!(m, runtime::_debug_cached_account_regions);
        // Counts calls to operation functions, not successful operations or
        // network requests. Container metadata lookups are not counted.
        add_pyfn!(m, wire::operation_count);
        // The attempt count adds the number of requests in each operation's
        // diagnostics. The retry count adds the requests that were not the
        // first try.
        add_pyfn!(m, wire::attempt_count);
        add_pyfn!(m, wire::retry_count);
    }

    // Errors.
    // No response came back from the service backend. The Python part of the
    // SDK turns it into azure-core's `ServiceResponseError`.
    m.add(
        "_DriverTransportError",
        m.py().get_type_bound::<wire::_DriverTransportError>(),
    )?;
    // The service backend returned an error status.
    m.add(
        "_DriverResponseError",
        m.py().get_type_bound::<wire::_DriverResponseError>(),
    )?;
    // The query uses a feature the SDK does not support.
    m.add(
        "_UnsupportedQueryFeatureError",
        m.py()
            .get_type_bound::<wire::_UnsupportedQueryFeatureError>(),
    )?;

    // The source versions used for this build.
    m.add(
        "__python_commit__",
        env!("AZURE_COSMOS_BUILD_PYTHON_COMMIT"),
    )?;
    m.add(
        "__rust_driver_commit__",
        env!("AZURE_COSMOS_BUILD_RUST_DRIVER_COMMIT"),
    )?;
    Ok(())
}
