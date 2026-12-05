// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Read the inputs of a request from the Python part of the SDK, and build
//! the request options.
//!
//! For example, the link "dbs/sales/colls/orders" gives database "sales" and
//! container "orders".

use std::collections::HashMap;
use std::time::Duration;

use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

use super::partition_key_input::{extract_partition_key, BindingPartitionKey};
use azure_core::http::headers::{HeaderName, HeaderValue};
use azure_data_cosmos_driver::{
    models::{ActivityId, CosmosOperation, PartitionKey, PartitionKeyValue, SessionToken},
    options::{
        AvailabilityStrategy, BinaryEncodingOptions, EndToEndOperationLatencyPolicy,
        ExcludedRegions, OperationOptionsBuilder, ReadConsistencyStrategy,
        ThroughputControlOptions, Utf8DecodingMode,
    },
};

/// The request settings read by `settings::extract_settings`.
///
/// Some settings become the typed fields below. The rest are kept as custom
/// headers.
#[cfg_attr(test, derive(Default))]
pub(crate) struct RequestHeadersAndOptions {
    /// Activity ID to send with the request.
    pub(crate) activity_header: Option<String>,
    /// Session token to send with the request.
    pub(crate) session_header: Option<String>,
    /// Regions this request must not use.
    pub(crate) excluded_regions_value: Option<ExcludedRegions>,
    /// Time limit from the `timeout_seconds` setting. Time already spent in
    /// the Python part of the SDK is not subtracted.
    pub(crate) configured_driver_timeout_policy: Option<EndToEndOperationLatencyPolicy>,
    /// Time left from the timeout passed to this call. It covers the
    /// container lookup and the request together.
    pub(crate) remaining_binding_timeout: Option<Duration>,
    /// Hedging for this request. Not set: the client setting is used.
    /// Disabled: hedging is off for this call. Hedging: on, with the given
    /// threshold.
    pub(crate) availability_strategy: Option<AvailabilityStrategy>,
    /// Read strategy override. `None` inherits the client setting.
    pub(crate) read_consistency_strategy: Option<ReadConsistencyStrategy>,
    /// Priority level and throughput bucket.
    pub(crate) throughput_control: Option<ThroughputControlOptions>,
    /// What to do with response text that is not valid UTF-8: Strict
    /// (raise an error) or Lossy (replace the bad bytes).
    pub(crate) utf8_decoding_mode: Option<Utf8DecodingMode>,
    /// Headers sent as they are.
    pub(crate) custom_headers: HashMap<HeaderName, HeaderValue>,
}

/// Read the container link, partition key and request settings.
pub(crate) fn extract_item_operation_inputs<'py>(
    prepared: &Bound<'py, PyAny>,
) -> PyResult<(String, BindingPartitionKey, RequestHeadersAndOptions)> {
    let container_link: String = prepared.getattr("container_link")?.extract()?;
    let partition_key = extract_partition_key(prepared)?;
    let modifiers = super::settings::extract_settings(prepared)?;
    Ok((container_link, partition_key, modifiers))
}

/// Read `item_id`, or raise `ValueError(error_message)` when it is not set.
pub(crate) fn extract_required_item_id<'py>(
    prepared: &Bound<'py, PyAny>,
    error_message: &'static str,
) -> PyResult<String> {
    prepared
        .getattr("item_id")?
        .extract::<Option<String>>()?
        .ok_or_else(|| PyValueError::new_err(error_message))
}

/// Parse "dbs/sales/colls/orders" into ("sales", "orders").
///
/// A link with more or fewer parts is rejected.
pub(super) fn parse_container_link(link: &str) -> PyResult<(String, String)> {
    let mut parts = link.split('/');
    match (
        parts.next(),
        parts.next(),
        parts.next(),
        parts.next(),
        parts.next(),
    ) {
        (Some("dbs"), Some(db), Some("colls"), Some(coll), None) => {
            Ok((db.to_string(), coll.to_string()))
        }
        _ => Err(PyValueError::new_err(format!(
            "container_link must be 'dbs/<db>/colls/<coll>', got {link:?}"
        ))),
    }
}

/// Add the activity ID and session token to the request when they are given.
pub(super) fn with_request_ids(
    mut op: CosmosOperation,
    activity: Option<String>,
    session: Option<String>,
) -> CosmosOperation {
    if let Some(activity) = activity {
        op = op.with_activity_id(ActivityId::from(activity));
    }
    if let Some(session) = session {
        op = op.with_session_token(SessionToken::from(session));
    }
    op
}

/// Build the request options from the request settings.
pub(super) fn build_operation_options(
    excluded_regions: Option<ExcludedRegions>,
    configured_driver_timeout_policy: Option<EndToEndOperationLatencyPolicy>,
    availability_strategy: Option<AvailabilityStrategy>,
    throughput_control: Option<ThroughputControlOptions>,
    utf8_decoding_mode: Option<Utf8DecodingMode>,
    read_consistency_strategy: Option<ReadConsistencyStrategy>,
    custom_headers: HashMap<HeaderName, HeaderValue>,
) -> azure_data_cosmos_driver::options::OperationOptions {
    // The Python part of the SDK reads JSON text, so binary responses are
    // turned off.
    let mut builder = OperationOptionsBuilder::new()
        .with_binary_encoding(BinaryEncodingOptions::new().with_enabled(false));
    if let Some(strategy) = read_consistency_strategy {
        builder = builder.with_read_consistency_strategy(strategy);
    }
    if let Some(mode) = utf8_decoding_mode {
        builder = builder.with_utf8_decoding_mode(mode);
    }
    if let Some(regions) = excluded_regions {
        builder = builder.with_excluded_regions(regions);
    }
    if let Some(policy) = configured_driver_timeout_policy {
        builder = builder.with_end_to_end_latency_policy(policy);
    }
    if let Some(strategy) = availability_strategy {
        builder = builder.with_availability_strategy(strategy);
    }
    if let Some(control) = throughput_control {
        builder = builder.with_throughput_control(control);
    }
    if !custom_headers.is_empty() {
        builder = builder.with_custom_headers(custom_headers);
    }
    builder.build()
}

/// Build a partition key from its values (one value per level).
pub(super) fn partition_key_from_components(
    components: Vec<PartitionKeyValue>,
) -> PyResult<PartitionKey> {
    PartitionKey::try_from(components).map_err(|error| PyValueError::new_err(error.to_string()))
}
