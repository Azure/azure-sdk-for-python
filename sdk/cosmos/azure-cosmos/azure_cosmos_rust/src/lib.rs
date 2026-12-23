// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

use pyo3::prelude::*;

#[cfg(test)]
#[path = "../build_labels.rs"]
mod build_labels;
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

#[pymodule(gil_used = true)]
fn _rust(m: &Bound<'_, PyModule>) -> PyResult<()> {
    #[cfg(feature = "test-probes")]
    {
        m.add_function(wrap_pyfunction!(runtime::_debug_cached_account_regions, m)?)?;
        m.add_function(wrap_pyfunction!(
            runtime::_debug_fault_injection_rule_hit_count,
            m
        )?)?;
        m.add_function(wrap_pyfunction!(
            runtime::_debug_set_fault_injection_rule_enabled,
            m
        )?)?;
        m.add_function(wrap_pyfunction!(wire::operation_count, m)?)?;
        m.add_function(wrap_pyfunction!(wire::attempt_count, m)?)?;
        m.add_function(wrap_pyfunction!(wire::take_http_versions, m)?)?;
        m.add_function(wrap_pyfunction!(wire::diagnostics_json_count, m)?)?;
        m.add_function(wrap_pyfunction!(wire::retry_count, m)?)?;
        m.add_class::<wire::lifecycle::AsyncOperationProbe>()?;
        m.add_function(wrap_pyfunction!(
            driver_runtime::create_in_memory_emulator_runtime,
            m
        )?)?;
    }
    m.add_class::<driver_runtime::RuntimeHandle>()?;
    m.add_class::<runtime::DriverHandle>()?;
    m.add_class::<wire::read_many::ReadItemsCursor>()?;
    m.add_class::<wire::item_feed::ItemFeedCursor>()?;
    m.add_function(wrap_pyfunction!(
        wire::item_feed::fetch_page_with_cursor,
        m
    )?)?;
    m.add_function(wrap_pyfunction!(
        wire::item_feed::fetch_page_with_cursor_async,
        m
    )?)?;
    m.add(
        "_UnsupportedQueryFeatureError",
        m.py().get_type::<wire::_UnsupportedQueryFeatureError>(),
    )?;
    m.add_function(wrap_pyfunction!(
        wire::settings::_request_settings_schema,
        m
    )?)?;
    m.add_function(wrap_pyfunction!(driver_runtime::create_runtime, m)?)?;
    m.add_function(wrap_pyfunction!(driver_runtime::create_runtime_async, m)?)?;
    m.add_function(wrap_pyfunction!(runtime::acquire_driver_handle, m)?)?;
    m.add_function(wrap_pyfunction!(runtime::release_driver_handle, m)?)?;
    m.add_function(wrap_pyfunction!(
        runtime::validate_runtime_configuration,
        m
    )?)?;
    m.add_function(wrap_pyfunction!(runtime::runtime_configuration, m)?)?;
    m.add_function(wrap_pyfunction!(wire::async_completion_path, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::create_container, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::create_container_async, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::read_container, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::read_container_async, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::delete_container, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::delete_container_async, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::replace_container, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::replace_container_async, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::list_containers, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::list_containers_async, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::query_containers, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::query_containers_async, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::create_database, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::create_database_async, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::read_database, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::read_database_async, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::delete_database, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::delete_database_async, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::list_databases, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::list_databases_async, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::query_databases, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::query_databases_async, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::get_throughput, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::read_offer, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::read_offer_async, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::replace_throughput, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::get_throughput_async, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::replace_throughput_async, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::create_item, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::create_item_async, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::upsert_item, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::upsert_item_async, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::replace_item, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::replace_item_async, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::delete_item, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::delete_item_async, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::patch_item, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::patch_item_async, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::read_item, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::read_item_async, m)?)?;
    m.add_function(wrap_pyfunction!(wire::refresh_container_if_recreated, m)?)?;
    m.add_function(wrap_pyfunction!(
        wire::refresh_container_if_recreated_async,
        m
    )?)?;
    m.add_function(wrap_pyfunction!(wire::batch::execute_item_batch, m)?)?;
    m.add_function(wrap_pyfunction!(wire::batch::execute_item_batch_async, m)?)?;
    m.add_function(wrap_pyfunction!(
        wire::batch::delete_all_items_by_partition_key,
        m
    )?)?;
    m.add_function(wrap_pyfunction!(
        wire::batch::delete_all_items_by_partition_key_async,
        m
    )?)?;
    m.add_function(wrap_pyfunction!(ffi::read_feed_ranges, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::read_feed_ranges_async, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::feed_range_from_partition_key, m)?)?;
    m.add_function(wrap_pyfunction!(
        ffi::feed_range_from_partition_key_async,
        m
    )?)?;
    m.add_function(wrap_pyfunction!(ffi::is_feed_range_subset, m)?)?;
    m.add_function(wrap_pyfunction!(wire::read_many::read_items, m)?)?;
    m.add_function(wrap_pyfunction!(wire::read_many::read_items_async, m)?)?;
    m.add(
        "_DriverResponseError",
        m.py().get_type::<wire::_DriverResponseError>(),
    )?;
    m.add(
        "_DriverTransportError",
        m.py().get_type::<wire::_DriverTransportError>(),
    )?;
    m.add(
        "_PanicException",
        m.py().get_type::<pyo3::panic::PanicException>(),
    )?;
    // The source versions used for this build.
    m.add(
        "__python_commit__",
        env!("AZURE_COSMOS_BUILD_PYTHON_COMMIT"),
    )?;
    m.add(
        "__driver_version__",
        env!("AZURE_COSMOS_BUILD_DRIVER_VERSION"),
    )?;
    Ok(())
}
