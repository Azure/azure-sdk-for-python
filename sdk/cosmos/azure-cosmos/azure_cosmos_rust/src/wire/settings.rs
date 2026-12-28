// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Read the request settings that the Python part of the SDK sends with each
//! call.
//!
//! Each setting becomes either a request header or a request option. A typed
//! setting wins over the same raw header. For example, max_item_count=2
//! replaces an x-ms-max-item-count header with "2". Other values, such as the
//! session token or the timeout, become request options instead of headers.

use super::request::RequestHeadersAndOptions;
use azure_core::http::headers::{HeaderName, HeaderValue};
use azure_data_cosmos_driver::options::{
    AvailabilityStrategy, ContentResponseOnWrite, EndToEndOperationLatencyPolicy, HedgeThreshold,
    HedgingStrategy, PriorityLevel, ThroughputControlOptions, ThroughputControlOptionsBuilder,
};
use pyo3::{
    exceptions::{PyTypeError, PyValueError},
    prelude::*,
    types::PyBool,
};
use std::{any::TypeId, collections::HashMap, time::Duration};

/// Read one optional setting. `None` means the setting is not set.
///
/// `True` and `False` are rejected where a number or text is expected, and a
/// number or text is rejected where `True` or `False` is expected.
fn optional_setting<'py, T: for<'a> FromPyObject<'a, 'py, Error = PyErr> + 'static>(
    obj: &Bound<'py, PyAny>,
    name: &str,
) -> PyResult<Option<T>> {
    let value = obj.getattr(name)?;
    if value.is_none() {
        return Ok(None);
    }
    let expected_bool = TypeId::of::<T>() == TypeId::of::<bool>();
    if value.is_instance_of::<PyBool>() != expected_bool {
        return Err(PyTypeError::new_err(format!(
            "invalid type for request setting {name}"
        )));
    }
    value.extract().map(Some)
}

/// Turn a setting value into the text sent in its header.
trait HeaderText {
    fn header_text(self) -> String;
}
impl HeaderText for String {
    fn header_text(self) -> String {
        self
    }
}
impl HeaderText for i64 {
    fn header_text(self) -> String {
        self.to_string()
    }
}

/// The indexing directive can be given as text or as a number.
#[derive(FromPyObject)]
enum IndexingValue {
    Text(String),
    Number(i64),
}
impl HeaderText for IndexingValue {
    fn header_text(self) -> String {
        match self {
            Self::Text(v) => v,
            Self::Number(v) => v.to_string(),
        }
    }
}

// Each header expects true/false in its own casing ("true" or "True"), so
// every bool field must name its casing. A bool without one fails to compile,
// because bool has no HeaderText impl.
macro_rules! header_text {
    ($value:expr, lowercase) => {
        $value.to_string()
    };
    ($value:expr, pascal_case) => {
        (if $value { "True" } else { "False" }).to_owned()
    };
    ($value:expr) => {
        $value.header_text()
    };
}

// Define a group of settings that become headers: a const with the field
// names, and a function that writes the headers for the fields that are set.
macro_rules! header_group {
    ($reader:ident, $names:ident, {$($field:ident : $ty:ty => $wire:literal $([$encoding:ident])?),* $(,)?}) => {
        const $names: &[&str] = &[$(stringify!($field)),*];
        fn $reader(obj: &Bound<'_, PyAny>, headers: &mut HashMap<HeaderName, HeaderValue>) -> PyResult<()> {
            $(if let Some(value) = optional_setting::<$ty>(obj, stringify!($field))? {
                headers.insert(HeaderName::from_static($wire), HeaderValue::from(header_text!(value $(, $encoding)?)));
            })*
            Ok(())
        }
    };
}

header_group!(item_headers, ITEM_FIELDS, {
    if_match: String => "if-match",
    if_none_match: String => "if-none-match",
    indexing_directive: IndexingValue => "x-ms-indexing-directive",
    max_staleness_ms: i64 => "x-ms-dedicatedgateway-max-age",
});
header_group!(query_headers, QUERY_FIELDS, {
    max_item_count: i64 => "x-ms-max-item-count",
    continuation: String => "x-ms-continuation",
    is_query: bool => "x-ms-documentdb-isquery" [lowercase],
    enable_cross_partition: bool => "x-ms-documentdb-query-enablecrosspartition" [pascal_case],
    enable_scan: bool => "x-ms-documentdb-query-enable-scan" [pascal_case],
    populate_index_metrics: bool => "x-ms-cosmos-populateindexmetrics" [pascal_case],
    populate_query_metrics: bool => "x-ms-documentdb-populatequerymetrics" [pascal_case],
    populate_query_advice: bool => "x-ms-cosmos-populatequeryadvice" [pascal_case],
    is_query_plan: bool => "x-ms-cosmos-is-query-plan-request" [pascal_case],
    supported_features: String => "x-ms-cosmos-supported-query-features",
    version: String => "x-ms-cosmos-query-version",
    continuation_limit_kb: i64 => "x-ms-documentdb-responsecontinuationtokenlimitinkb",
});
header_group!(resource_headers, RESOURCE_FIELDS, {
    container_rid: String => "x-ms-cosmos-intended-collection-rid",
    offer_throughput: i64 => "x-ms-offer-throughput",
    autoscale_settings: String => "x-ms-cosmos-offer-autopilot-settings",
    offer_type: String => "x-ms-offer-type",
    enable_ru_per_minute: bool => "x-ms-offer-is-ru-per-minute-throughput-enabled" [pascal_case],
    disable_ru_per_minute: bool => "x-ms-documentdb-disable-ru-per-minute-usage" [pascal_case],
    enable_script_logging: bool => "x-ms-documentdb-script-enable-logging" [pascal_case],
    populate_partition_statistics: bool => "x-ms-documentdb-populatepartitionstatistics" [pascal_case],
    populate_quota_info: bool => "x-ms-documentdb-populatequotainfo" [pascal_case],
    content_type: String => "content-type",
});

/// Query settings that are used for paging through query results. They are
/// read by the query code, not sent as headers.
const QUERY_FEED_FIELDS: &[&str] = &[
    "max_buffered_query_window",
    "full_text_score_scope",
    "query_plan_mode",
];

/// Top-level setting names. `item`, `query` and `resource` hold the groups
/// above.
const CORE_FIELDS: &[&str] = &[
    "priority",
    "throughput_bucket",
    "activity_id",
    "correlated_activity_id",
    "session_token",
    "session_capturing_disabled",
    "no_response",
    "excluded_locations",
    "hedging",
    "timeout_seconds",
    "read_consistency_strategy",
    "utf8_decoding_mode",
    "item",
    "query",
    "resource",
];

/// Operations that accept a per-call read strategy.
const READ_OPERATIONS: &[&str] = &[
    "read_item",
    "read_items",
    "query_items",
    "query_items_change_feed",
    "read_database",
    "list_databases",
    "query_databases",
    "read_container",
    "list_containers",
    "query_containers",
    "get_throughput",
    "read_offer",
];

/// The setting names this module reads, grouped by settings class.
///
/// The Python part of the SDK compares this with its own list when it loads,
/// so a mismatch between the two is found early.
#[pyfunction]
pub(crate) fn _request_settings_schema() -> HashMap<String, Vec<String>> {
    let query_fields: Vec<&str> = QUERY_FIELDS
        .iter()
        .chain(QUERY_FEED_FIELDS)
        .copied()
        .collect();
    [
        ("RequestSettings", CORE_FIELDS),
        ("ItemSettings", ITEM_FIELDS),
        ("QuerySettings", &query_fields[..]),
        ("ResourceSettings", RESOURCE_FIELDS),
        ("HedgingSettings", &["enabled", "threshold_ms"][..]),
        ("BindingPartitionKey", &["kind", "values"][..]),
    ]
    .into_iter()
    .map(|(name, fields)| {
        (
            name.to_owned(),
            fields.iter().map(|s| (*s).to_owned()).collect(),
        )
    })
    .collect()
}

/// Check that the request comes from a matching version of the Python part
/// of the SDK.
pub(crate) fn validate_request_protocol(prepared: &Bound<'_, PyAny>) -> PyResult<()> {
    let version = prepared
        .getattr("protocol_version")
        .and_then(|value| value.extract::<u32>())
        .map_err(|_| PyTypeError::new_err(PROTOCOL_MISMATCH))?;
    if version != 4 {
        return Err(PyValueError::new_err(
            "Incompatible request protocol version",
        ));
    }
    Ok(())
}

pub(super) const PROTOCOL_MISMATCH: &str =
    "The installed azure.cosmos._rust does not match this version of the SDK. Reinstall the package.";

/// Read all request settings into headers and request options.
///
/// Steps: check the protocol, copy the raw headers, then apply the typed
/// settings. A typed setting wins over the same raw header. Code for a
/// specific call may use a header later; for example, patch turns If-Match
/// into a patch condition.
pub(crate) fn extract_settings(prepared: &Bound<'_, PyAny>) -> PyResult<RequestHeadersAndOptions> {
    validate_request_protocol(prepared)?;
    let settings = prepared
        .getattr("settings")
        .map_err(|_| PyTypeError::new_err(PROTOCOL_MISMATCH))?;
    if settings.getattr("protocol_version")?.extract::<u32>()? != 4 {
        return Err(PyValueError::new_err(
            "Incompatible request settings protocol version",
        ));
    }

    let PreparedHeaders {
        mut custom_headers,
        activity_id,
        session_token,
    } = copy_prepared_headers(prepared)?;
    let item = settings.getattr("item")?;
    for field in ["pre_triggers", "post_triggers"] {
        if item.hasattr(field)? && !item.getattr(field)?.is_none() {
            return Err(triggers_not_supported(field));
        }
    }
    item_headers(&item, &mut custom_headers)?;
    query_headers(&settings.getattr("query")?, &mut custom_headers)?;
    resource_headers(&settings.getattr("resource")?, &mut custom_headers)?;
    if let Some(value) = optional_setting::<String>(&settings, "correlated_activity_id")? {
        custom_headers.insert(
            HeaderName::from_static("x-ms-cosmos-correlated-activityid"),
            HeaderValue::from(value),
        );
    }
    reject_consistency_level(&settings)?;
    let read_consistency_strategy =
        optional_setting::<String>(&settings, "read_consistency_strategy")?
            .map(|value| {
                let operation = prepared.getattr("op")?.extract::<String>()?;
                if !READ_OPERATIONS.contains(&operation.as_str()) {
                    return Err(PyValueError::new_err(format!(
                        "read_consistency_strategy is not supported for {operation}"
                    )));
                }
                crate::runtime::read_consistency_from_str(&value)
            })
            .transpose()?;
    let throughput_control = read_throughput_control(&settings, &mut custom_headers)?;
    let activity_id = optional_setting::<String>(&settings, "activity_id")?.or(activity_id);
    let session_token = optional_setting::<String>(&settings, "session_token")?.or(session_token);
    let no_response = optional_setting::<bool>(&settings, "no_response")?;
    let excluded = optional_setting::<Vec<String>>(&settings, "excluded_locations")?;
    let configured_timeout_seconds = optional_setting::<f64>(&settings, "timeout_seconds")?;
    let configured_timeout_policy =
        super::deadline::parse_remaining_timeout(configured_timeout_seconds)?
            .map(EndToEndOperationLatencyPolicy::new);
    let availability_strategy = read_hedging(&settings.getattr("hedging")?)?;
    Ok(RequestHeadersAndOptions {
        activity_id,
        session_token,
        content_response_on_write: no_response.map(|skip| ContentResponseOnWrite::from(!skip)),
        session_capturing_disabled: optional_setting::<bool>(
            &settings,
            "session_capturing_disabled",
        )?,
        excluded_regions: excluded.map(|regions| regions.into_iter().collect()),
        configured_timeout_policy,
        remaining_timeout: None,
        availability_strategy,
        read_consistency_strategy,
        patch_strategy: None,
        patch_tracking_id: None,
        throughput_control,
        utf8_decoding_mode: optional_setting::<String>(&settings, "utf8_decoding_mode")?
            .as_deref()
            .map(crate::runtime::utf8_decoding_mode_from_str)
            .transpose()?,
        custom_headers,
    })
}

/// The raw headers of a prepared request, with the activity ID and session
/// token taken out so that typed settings can replace them.
struct PreparedHeaders {
    custom_headers: HashMap<HeaderName, HeaderValue>,
    activity_id: Option<String>,
    session_token: Option<String>,
}

/// Copy the raw headers of the prepared request. Header names are made
/// lowercase. Trigger headers are rejected.
fn copy_prepared_headers(prepared: &Bound<'_, PyAny>) -> PyResult<PreparedHeaders> {
    let mut custom_headers = HashMap::new();
    for pair in prepared
        .getattr("headers")?
        .call_method0("items")?
        .try_iter()?
    {
        let (key, value) = pair?.extract::<(String, String)>()?;
        let name = key.to_ascii_lowercase();
        validate_custom_header(&name)?;
        custom_headers.insert(HeaderName::from(name), HeaderValue::from(value));
    }
    let mut take = |name: &'static str| {
        custom_headers
            .remove(&HeaderName::from_static(name))
            .map(|value| value.as_str().to_owned())
    };
    let activity_id = take("x-ms-activity-id");
    let session_token = take("x-ms-session-token");
    Ok(PreparedHeaders {
        custom_headers,
        activity_id,
        session_token,
    })
}

/// Read the priority and throughput bucket settings. A typed value removes
/// the matching raw header, so the value is not sent twice.
fn read_throughput_control(
    settings: &Bound<'_, PyAny>,
    custom_headers: &mut HashMap<HeaderName, HeaderValue>,
) -> PyResult<Option<ThroughputControlOptions>> {
    let priority = optional_setting::<String>(settings, "priority")?
        .map(|value| {
            value
                .parse::<PriorityLevel>()
                .map_err(|_| PyValueError::new_err("priority must be High or Low"))
        })
        .transpose()?;
    let bucket = optional_setting::<u32>(settings, "throughput_bucket")?;
    if priority.is_none() && bucket.is_none() {
        return Ok(None);
    }
    let mut builder = ThroughputControlOptionsBuilder::new();
    if let Some(priority) = priority {
        builder = builder.with_priority_level(priority);
        custom_headers.remove(&HeaderName::from_static("x-ms-cosmos-priority-level"));
    }
    if let Some(bucket) = bucket {
        builder = builder.with_throughput_bucket(bucket);
        custom_headers.remove(&HeaderName::from_static("x-ms-cosmos-throughput-bucket"));
    }
    Ok(Some(builder.build()))
}

/// Read the hedging setting.
///
/// Not set means the client setting is used. `enabled=False` turns hedging
/// off for this call. `enabled=True` needs a positive `threshold_ms`.
fn read_hedging(hedging: &Bound<'_, PyAny>) -> PyResult<Option<AvailabilityStrategy>> {
    if hedging.is_none() {
        return Ok(None);
    }
    if hedging.hasattr("threshold_steps_ms")? {
        return Err(PyTypeError::new_err(
            "threshold_steps_ms is not supported. Set only threshold_ms.",
        ));
    }
    let enabled = optional_setting::<bool>(hedging, "enabled")?
        .ok_or_else(|| PyTypeError::new_err("hedging.enabled is required"))?;
    let threshold = optional_setting::<u64>(hedging, "threshold_ms")?;
    if !enabled {
        if threshold.is_some() {
            return Err(PyValueError::new_err(
                "Disabled hedging cannot have a threshold",
            ));
        }
        return Ok(Some(AvailabilityStrategy::Disabled));
    }
    let threshold = threshold
        .and_then(|ms| HedgeThreshold::new(Duration::from_millis(ms)))
        .ok_or_else(|| PyValueError::new_err("Enabled hedging requires positive threshold_ms"))?;
    Ok(Some(AvailabilityStrategy::Hedging(HedgingStrategy::new(
        threshold,
    ))))
}

pub(crate) fn reject_consistency_level(settings: &Bound<'_, PyAny>) -> PyResult<()> {
    if settings.hasattr("consistency_level")? {
        return Err(PyTypeError::new_err(
            "consistency_level is not supported. Use read_consistency_strategy for reads.",
        ));
    }
    Ok(())
}

fn triggers_not_supported(name: &str) -> PyErr {
    PyTypeError::new_err(format!(
        "{name} is not supported. This SDK does not support triggers."
    ))
}

pub(crate) fn validate_custom_header(name: &str) -> PyResult<()> {
    if name.eq_ignore_ascii_case("x-ms-consistency-level")
        || name.eq_ignore_ascii_case("x-ms-cosmos-read-consistency-strategy")
    {
        return Err(PyValueError::new_err(format!(
            "{name} cannot be set as a raw header. Use read_consistency_strategy for reads."
        )));
    }
    if name.eq_ignore_ascii_case("x-ms-documentdb-pre-trigger-include")
        || name.eq_ignore_ascii_case("x-ms-documentdb-post-trigger-include")
        || name.eq_ignore_ascii_case("x-ms-documentdb-pre-trigger-exclude")
        || name.eq_ignore_ascii_case("x-ms-documentdb-post-trigger-exclude")
    {
        return Err(triggers_not_supported(name));
    }
    Ok(())
}

/// Build a settings object with every field set to `None`, for tests.
#[cfg(test)]
pub(crate) fn test_settings(py: Python<'_>) -> Bound<'_, PyAny> {
    use pyo3::types::PyDict;
    let namespace = py
        .import("types")
        .unwrap()
        .getattr("SimpleNamespace")
        .unwrap();
    let groups = _request_settings_schema();
    let root = PyDict::new(py);
    for name in CORE_FIELDS {
        root.set_item(name, py.None()).unwrap();
    }
    root.set_item("protocol_version", 4).unwrap();
    for (attribute, name) in [
        ("item", "ItemSettings"),
        ("query", "QuerySettings"),
        ("resource", "ResourceSettings"),
    ] {
        let members = PyDict::new(py);
        for field in &groups[name] {
            members.set_item(field, py.None()).unwrap();
        }
        root.set_item(attribute, namespace.call((), Some(&members)).unwrap())
            .unwrap();
    }
    namespace.call((), Some(&root)).unwrap()
}

#[cfg(test)]
pub(super) mod tests {
    use super::*;
    use pyo3::types::PyDict;

    #[test]
    fn trigger_headers_are_rejected_in_any_letter_case() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            let prepared = py
                .import("types")
                .unwrap()
                .getattr("SimpleNamespace")
                .unwrap()
                .call0()
                .unwrap();
            for name in [
                "X-MS-DOCUMENTDB-PRE-TRIGGER-INCLUDE",
                "x-ms-documentdb-post-trigger-include",
                "X-MS-DOCUMENTDB-PRE-TRIGGER-EXCLUDE",
                "x-ms-documentdb-post-trigger-exclude",
            ] {
                let headers = PyDict::new(py);
                headers.set_item(name, "validateOrder").unwrap();
                prepared.setattr("headers", headers).unwrap();
                let error = copy_prepared_headers(&prepared).err().unwrap();
                assert!(error.is_instance_of::<PyTypeError>(py), "{name}");
            }
            let headers = PyDict::new(py);
            headers.set_item("x-customer-header", "kept").unwrap();
            prepared.setattr("headers", headers).unwrap();
            let copied = copy_prepared_headers(&prepared).unwrap();
            assert_eq!(
                copied.custom_headers[&HeaderName::from_static("x-customer-header")].as_str(),
                "kept"
            );
        });
    }

    fn namespace<'py>(py: Python<'py>, fields: &Bound<'py, PyDict>) -> Bound<'py, PyAny> {
        py.import("types")
            .unwrap()
            .getattr("SimpleNamespace")
            .unwrap()
            .call((), Some(fields))
            .unwrap()
    }

    /// A request with every setting present and set to None.
    pub(in crate::wire) fn prepared<'py>(py: Python<'py>, operation: &str) -> Bound<'py, PyAny> {
        let groups = _request_settings_schema();
        let settings = PyDict::new(py);
        for name in CORE_FIELDS {
            settings.set_item(name, py.None()).unwrap();
        }
        settings.set_item("protocol_version", 4).unwrap();
        for (attribute, group) in [
            ("item", "ItemSettings"),
            ("query", "QuerySettings"),
            ("resource", "ResourceSettings"),
        ] {
            let members = PyDict::new(py);
            for field in &groups[group] {
                members.set_item(field, py.None()).unwrap();
            }
            settings
                .set_item(attribute, namespace(py, &members))
                .unwrap();
        }
        let request = PyDict::new(py);
        request.set_item("protocol_version", 4).unwrap();
        request.set_item("op", operation).unwrap();
        request
            .set_item("settings", namespace(py, &settings))
            .unwrap();
        request.set_item("headers", PyDict::new(py)).unwrap();
        namespace(py, &request)
    }

    #[test]
    fn query_settings_send_a_continuation_limit_only_when_set() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            let request = prepared(py, "query_items");
            let header =
                HeaderName::from_static("x-ms-documentdb-responsecontinuationtokenlimitinkb");
            assert!(!extract_settings(&request)
                .unwrap()
                .custom_headers
                .contains_key(&header));
            request
                .getattr("settings")
                .unwrap()
                .getattr("query")
                .unwrap()
                .setattr("continuation_limit_kb", 2)
                .unwrap();
            assert_eq!(
                extract_settings(&request).unwrap().custom_headers[&header].as_str(),
                "2"
            );
        });
    }

    #[test]
    fn writes_reject_a_read_consistency_strategy() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            for operation in [
                "create_item",
                "upsert_item",
                "replace_item",
                "patch_item",
                "delete_item",
                "execute_item_batch",
            ] {
                let request = prepared(py, operation);
                assert!(extract_settings(&request).is_ok(), "{operation}");
                request
                    .getattr("settings")
                    .unwrap()
                    .setattr("read_consistency_strategy", "Session")
                    .unwrap();
                let error = extract_settings(&request).err().unwrap();
                assert!(error.is_instance_of::<PyValueError>(py), "{operation}");
            }
            let read = prepared(py, "read_item");
            read.getattr("settings")
                .unwrap()
                .setattr("read_consistency_strategy", "Session")
                .unwrap();
            assert!(extract_settings(&read)
                .unwrap()
                .read_consistency_strategy
                .is_some());
        });
    }

    #[test]
    fn consistency_level_setting_and_raw_consistency_headers_are_rejected() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            for operation in ["read_item", "create_item"] {
                let request = prepared(py, operation);
                let settings = request.getattr("settings").unwrap();
                settings.setattr("consistency_level", "Session").unwrap();
                let error = extract_settings(&request).err().unwrap();
                assert!(error.is_instance_of::<PyTypeError>(py), "{operation}");
                settings.delattr("consistency_level").unwrap();

                let headers = request.getattr("headers").unwrap();
                for name in [
                    "X-MS-CONSISTENCY-LEVEL",
                    "X-Ms-Cosmos-Read-Consistency-Strategy",
                ] {
                    headers.set_item(name, "Session").unwrap();
                    let error = extract_settings(&request).err().unwrap();
                    assert!(error.is_instance_of::<PyValueError>(py), "{name}");
                    headers.del_item(name).unwrap();
                }
            }
        });
    }

    #[test]
    fn trigger_settings_and_hedging_steps_are_rejected() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            for field in ["pre_triggers", "post_triggers"] {
                let request = prepared(py, "create_item");
                request
                    .getattr("settings")
                    .unwrap()
                    .getattr("item")
                    .unwrap()
                    .setattr(field, vec!["validateOrder"])
                    .unwrap();
                let error = extract_settings(&request).err().unwrap();
                assert!(error.is_instance_of::<PyTypeError>(py), "{field}");
            }

            let request = prepared(py, "create_item");
            let hedging = PyDict::new(py);
            hedging.set_item("enabled", true).unwrap();
            hedging.set_item("threshold_ms", 100).unwrap();
            hedging.set_item("threshold_steps_ms", 50).unwrap();
            request
                .getattr("settings")
                .unwrap()
                .setattr("hedging", namespace(py, &hedging))
                .unwrap();
            let error = extract_settings(&request).err().unwrap();
            assert!(error.is_instance_of::<PyTypeError>(py));
        });
    }
}
