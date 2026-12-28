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
use pyo3::types::{PyBytes, PyBytesMethods};

use azure_core::http::headers::{HeaderName, HeaderValue};
use azure_data_cosmos_driver::{
    models::{
        ActivityId, CosmosOperation, PartitionKey, PartitionKeyValue, PatchTrackingId, SessionToken,
    },
    options::{
        AvailabilityStrategy, BinaryEncodingOptions, ContentResponseOnWrite,
        EndToEndOperationLatencyPolicy, ExcludedRegions, OperationOptions, OperationOptionsBuilder,
        PatchStrategy, ReadConsistencyStrategy, ThroughputControlOptions, Utf8DecodingMode,
    },
};

use serde::{
    de::{DeserializeSeed, MapAccess, Visitor},
    Deserializer,
};
use serde_json::value::RawValue;

use super::partition_key_input::{extract_partition_key, BindingPartitionKey};

/// The request settings read by `settings::extract_settings`.
///
/// Some settings become the typed fields below. The rest are kept as custom
/// headers. Code for a specific call may use a custom header before the
/// request is sent; for example, patch turns If-Match into a patch condition.
#[derive(Default)]
pub(crate) struct RequestHeadersAndOptions {
    /// Activity ID to send with the request.
    pub(crate) activity_id: Option<String>,
    /// Session token to send with the request.
    pub(crate) session_token: Option<String>,
    /// `true` stops saving session tokens from responses and sending saved ones.
    /// `None` uses the client setting.
    pub(crate) session_capturing_disabled: Option<bool>,
    /// `no_response=True` gives Disabled and `False` gives Enabled. `None`
    /// leaves the driver's default: create, upsert and replace skip the item,
    /// and patch returns it. Used only for writes; it does not affect reads.
    pub(crate) content_response_on_write: Option<ContentResponseOnWrite>,
    /// Regions this request must not use.
    pub(crate) excluded_regions: Option<ExcludedRegions>,
    /// Time limit from the `timeout_seconds` setting. Time already spent in
    /// the Python part of the SDK is not subtracted.
    pub(crate) configured_timeout_policy: Option<EndToEndOperationLatencyPolicy>,
    /// Time left from the timeout passed to this call. It covers the
    /// container lookup and the request together.
    pub(crate) remaining_timeout: Option<Duration>,
    /// Hedging for this request. Not set: the client setting is used.
    /// Disabled: hedging is off for this call. Hedging: on, with the given
    /// threshold.
    pub(crate) availability_strategy: Option<AvailabilityStrategy>,
    /// Read strategy override. `None` inherits the client setting.
    pub(crate) read_consistency_strategy: Option<ReadConsistencyStrategy>,
    /// How patch sends its conditions. Set only by the patch code.
    pub(crate) patch_strategy: Option<PatchStrategy>,
    pub(crate) patch_tracking_id: Option<PatchTrackingId>,
    /// Priority level and throughput bucket.
    pub(crate) throughput_control: Option<ThroughputControlOptions>,
    /// What to do with response text that is not valid UTF-8: Strict
    /// (raise an error) or Lossy (replace the bad bytes).
    pub(crate) utf8_decoding_mode: Option<Utf8DecodingMode>,
    /// Headers sent as they are.
    pub(crate) custom_headers: HashMap<HeaderName, HeaderValue>,
}

#[cfg(test)]
impl RequestHeadersAndOptions {
    pub(crate) fn for_tests() -> Self {
        Self::default()
    }
}

/// Read the container link, partition key and request settings.
pub(crate) fn extract_item_operation_inputs<'py>(
    prepared: &Bound<'py, PyAny>,
) -> PyResult<(String, BindingPartitionKey, RequestHeadersAndOptions)> {
    let container_link: String = prepared.getattr("container_link")?.extract()?;
    let partition_key = extract_partition_key(prepared)?;
    let request_settings = super::settings::extract_settings(prepared)?;
    Ok((container_link, partition_key, request_settings))
}

/// Copy the request body bytes.
pub(crate) fn extract_body_bytes<'py>(prepared: &Bound<'py, PyAny>) -> PyResult<Vec<u8>> {
    // Copy the bytes in one step instead of reading them one by one.
    Ok(prepared
        .getattr("body_bytes")?
        .cast::<PyBytes>()?
        .as_bytes()
        .to_vec())
}

fn extract_required_id(
    prepared: &Bound<'_, PyAny>,
    field: &'static str,
    error_message: &'static str,
) -> PyResult<String> {
    prepared
        .getattr(field)?
        .extract::<Option<String>>()?
        .ok_or_else(|| PyValueError::new_err(error_message))
}

pub(crate) fn extract_required_item_id(
    prepared: &Bound<'_, PyAny>,
    error_message: &'static str,
) -> PyResult<String> {
    extract_required_id(prepared, "item_id", error_message)
}

pub(crate) fn extract_required_target_id(
    prepared: &Bound<'_, PyAny>,
    error_message: &'static str,
) -> PyResult<String> {
    extract_required_id(prepared, "target_id", error_message)
}

/// Item ID for create and upsert. Use `item_id` when it is set and not empty;
/// otherwise read `id` from the body. The two are not compared.
pub(crate) fn extract_create_item_id<'py>(
    prepared: &Bound<'py, PyAny>,
    body: &[u8],
) -> PyResult<String> {
    if let Some(id) = prepared
        .getattr("item_id")?
        .extract::<Option<String>>()?
        .filter(|s| !s.is_empty())
    {
        return Ok(id);
    }
    extract_item_id(body)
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

impl RequestHeadersAndOptions {
    /// A lookup shares routing and time limits, not the request's headers,
    /// write conditions, throughput controls or consistency override.
    pub(super) fn lookup_options(
        &self,
        deadline: Option<tokio::time::Instant>,
    ) -> OperationOptions {
        Self {
            excluded_regions: self.excluded_regions.clone(),
            configured_timeout_policy: super::deadline::driver_time_limit(
                deadline,
                self.configured_timeout_policy.clone(),
            ),
            availability_strategy: self.availability_strategy,
            utf8_decoding_mode: self.utf8_decoding_mode,
            read_consistency_strategy: Some(ReadConsistencyStrategy::Default),
            session_capturing_disabled: self.session_capturing_disabled,
            ..Self::default()
        }
        .into_operation_options(None)
    }

    pub(super) fn into_operation(
        mut self,
        op: CosmosOperation,
        content_response: Option<ContentResponseOnWrite>,
    ) -> (CosmosOperation, OperationOptions) {
        let op = with_request_ids(op, self.activity_id.take(), self.session_token.take());
        if !op.is_read_only() {
            self.read_consistency_strategy = None;
        }
        (op, self.into_operation_options(content_response))
    }

    pub(super) fn into_operation_options(
        self,
        content_response: Option<ContentResponseOnWrite>,
    ) -> OperationOptions {
        // The Python part of the SDK reads JSON text, so binary responses are
        // turned off.
        let mut builder = OperationOptionsBuilder::new()
            .with_binary_encoding(BinaryEncodingOptions::new().with_enabled(false));
        if let Some(strategy) = self.read_consistency_strategy {
            builder = builder.with_read_consistency_strategy(strategy);
        }
        if let Some(disabled) = self.session_capturing_disabled {
            builder = builder.with_session_capturing_disabled(disabled);
        }
        if let Some(mode) = self.utf8_decoding_mode {
            builder = builder.with_utf8_decoding_mode(mode);
        }
        if let Some(cr) = content_response {
            builder = builder.with_content_response_on_write(cr);
        }
        if let Some(regions) = self.excluded_regions {
            builder = builder.with_excluded_regions(regions);
        }
        if let Some(policy) = self.configured_timeout_policy {
            builder = builder.with_end_to_end_latency_policy(policy);
        }
        if let Some(strategy) = self.availability_strategy {
            builder = builder.with_availability_strategy(strategy);
        }
        if let Some(control) = self.throughput_control {
            builder = builder.with_throughput_control(control);
        }
        if !self.custom_headers.is_empty() {
            builder = builder.with_custom_headers(self.custom_headers);
        }
        let mut options = builder.build();
        options.patch_strategy = self.patch_strategy;
        options
    }
}

/// Convert one JSON value into one partition key value.
pub(super) fn json_value_to_pk_component(value: serde_json::Value) -> PyResult<PartitionKeyValue> {
    match value {
        serde_json::Value::Null => Ok(PartitionKeyValue::NULL),
        serde_json::Value::Bool(b) => Ok(PartitionKeyValue::from(b)),
        serde_json::Value::Number(n) => match n.as_f64() {
            Some(f) => PartitionKeyValue::try_from(f)
                .map_err(|error| PyValueError::new_err(error.to_string())),
            None => Err(PyValueError::new_err(format!(
                "partition key value in the item body is not a finite number: {n}"
            ))),
        },
        serde_json::Value::String(s) => Ok(PartitionKeyValue::from(s)),
        // `{}` means the item has no value at the partition key path, so the
        // partition key is undefined.
        serde_json::Value::Object(obj) if obj.is_empty() => Ok(PartitionKeyValue::UNDEFINED),
        other => Err(PyValueError::new_err(format!(
            "unsupported partition key value: {other}"
        ))),
    }
}

/// Build a partition key from its values (one value per level).
pub(super) fn partition_key_from_components(
    components: Vec<PartitionKeyValue>,
) -> PyResult<PartitionKey> {
    PartitionKey::try_from(components).map_err(|error| PyValueError::new_err(error.to_string()))
}

/// Check whether a JSON property name equals the given name.
struct PropertyNameMatches<'a>(&'a str);

impl<'de> DeserializeSeed<'de> for PropertyNameMatches<'_> {
    type Value = bool;

    fn deserialize<D: Deserializer<'de>>(self, deserializer: D) -> Result<bool, D::Error> {
        // Compare raw bytes, so a name with odd text (such as a lone \ud800)
        // does not cause an error.
        deserializer.deserialize_bytes(self)
    }
}

impl<'de> Visitor<'de> for PropertyNameMatches<'_> {
    type Value = bool;

    fn expecting(&self, formatter: &mut std::fmt::Formatter) -> std::fmt::Result {
        formatter.write_str("a JSON property name")
    }

    fn visit_bytes<E: serde::de::Error>(self, value: &[u8]) -> Result<bool, E> {
        Ok(value == self.0.as_bytes())
    }
}

/// Find one property in a JSON object and return its raw JSON text.
struct RawProperty<'a> {
    name: &'a str,
    reject_duplicates: bool,
}

impl<'de> DeserializeSeed<'de> for RawProperty<'_> {
    type Value = Option<&'de RawValue>;

    fn deserialize<D: Deserializer<'de>>(self, deserializer: D) -> Result<Self::Value, D::Error> {
        deserializer.deserialize_map(self)
    }
}

impl<'de> Visitor<'de> for RawProperty<'_> {
    type Value = Option<&'de RawValue>;

    fn expecting(&self, formatter: &mut std::fmt::Formatter) -> std::fmt::Result {
        formatter.write_str("an item JSON object")
    }

    fn visit_map<M: MapAccess<'de>>(self, mut map: M) -> Result<Self::Value, M::Error> {
        let mut selected = None;
        while let Some(matches) = map.next_key_seed(PropertyNameMatches(self.name))? {
            let value: &RawValue = map.next_value()?;
            if matches {
                if self.reject_duplicates && selected.is_some() {
                    return Err(serde::de::Error::custom(format!(
                        "duplicate field `{}`",
                        self.name,
                    )));
                }
                selected = Some(value);
            }
        }
        Ok(selected)
    }
}

/// Find one property in a JSON object without decoding the other values, so
/// odd text in other fields (such as a lone \ud800) does not cause an error.
/// With `reject_duplicates`, a property that appears twice is an error;
/// otherwise the last one wins.
fn raw_property<'de>(
    object: &'de RawValue,
    name: &str,
    reject_duplicates: bool,
) -> serde_json::Result<Option<&'de RawValue>> {
    let mut deserializer = serde_json::Deserializer::from_str(object.get());
    let selected = RawProperty {
        name,
        reject_duplicates,
    }
    .deserialize(&mut deserializer)?;
    deserializer.end()?;
    Ok(selected)
}

/// Read the partition key value from the item body, using the container's
/// partition key paths.
pub(super) fn extract_partition_key_from_body(
    definition: &azure_data_cosmos_driver::models::PartitionKeyDefinition,
    body: &[u8],
) -> PyResult<PartitionKey> {
    use azure_data_cosmos_driver::models::PartitionKeyKind;
    use serde_json::Value;

    // Check that the whole body is valid JSON without decoding unrelated text.
    let document: &RawValue = serde_json::from_slice(body)
        .map_err(|error| PyValueError::new_err(format!("Invalid item JSON: {error}")))?;
    if !document.get().starts_with('{') {
        return Err(PyValueError::new_err("An item body must be a JSON object"));
    }
    if definition.paths().is_empty() {
        return Err(PyValueError::new_err(
            "Container metadata requires partition-key paths",
        ));
    }
    let undefined = || Value::Object(Default::default());
    let retrieve = |tokens: Vec<&str>| -> PyResult<Value> {
        let mut value = document;
        for token in tokens {
            if !value.get().starts_with('{') {
                return Ok(undefined());
            }
            value = match raw_property(value, token, false)
                .map_err(|error| PyValueError::new_err(format!("Invalid item JSON: {error}")))?
            {
                Some(value) => value,
                None => return Ok(undefined()),
            };
        }
        if value.get().starts_with('{') {
            Ok(undefined())
        } else {
            serde_json::from_str(value.get()).map_err(|error| {
                PyValueError::new_err(format!("Invalid partition-key value: {error}"))
            })
        }
    };
    let values = match definition.kind() {
        PartitionKeyKind::MultiHash => definition
            .paths()
            .iter()
            .map(|path| retrieve(partition_key_path_tokens(path)?))
            .collect::<PyResult<Vec<Value>>>()?,
        PartitionKeyKind::Hash | PartitionKeyKind::Range => {
            let mut tokens = Vec::new();
            for path in definition.paths() {
                tokens.extend(partition_key_path_tokens(path)?);
            }
            match retrieve(tokens)? {
                // A non-empty list gives one value per level.
                Value::Array(values) if !values.is_empty() => values,
                value => vec![value],
            }
        }
        _ => return Err(PyValueError::new_err("Unsupported partition-key kind")),
    };
    if values.len() > 3 {
        return Err(PyValueError::new_err(
            "Cosmos partition keys can have at most 3 levels",
        ));
    }
    values
        .into_iter()
        .map(json_value_to_pk_component)
        .collect::<PyResult<Vec<_>>>()
        .and_then(partition_key_from_components)
}

/// Split a partition key path such as `/a/b` or `/'a/b'` into property
/// names. Quotes allow `/` inside a name.
fn partition_key_path_tokens(path: &str) -> PyResult<Vec<&str>> {
    let mut tokens = Vec::new();
    let bytes = path.as_bytes();
    let mut index = 0;
    while index < bytes.len() {
        if bytes[index] != b'/' {
            return Err(PyValueError::new_err(format!(
                "Invalid path character at index {index}"
            )));
        }
        index += 1;
        if index == bytes.len() {
            break;
        }
        if matches!(bytes[index], b'\'' | b'"') {
            let quote = bytes[index];
            let start = index + 1;
            index = start;
            let mut escaped = false;
            while index < bytes.len() {
                if bytes[index] == quote && !escaped {
                    break;
                }
                escaped = bytes[index] == b'\\' && !escaped;
                index += 1;
            }
            if index == bytes.len() {
                return Err(PyValueError::new_err(
                    "Unterminated quoted partition-key path",
                ));
            }
            tokens.push(&path[start..index]);
            index += 1;
        } else {
            let start = index;
            index = path[index..]
                .find('/')
                .map_or(path.len(), |offset| index + offset);
            tokens.push(
                path[start..index].trim_matches(|c: char| {
                    c.is_whitespace() || ('\u{1c}'..='\u{1f}').contains(&c)
                }),
            );
        }
    }
    Ok(tokens)
}

/// Read the item `id` from a JSON body.
///
/// Invalid JSON, a duplicate `id`, or a missing or non-text `id` is an error.
pub(crate) fn extract_item_id(body: &[u8]) -> PyResult<String> {
    let document: &RawValue = serde_json::from_slice(body)
        .map_err(|e| PyValueError::new_err(format!("body is not valid JSON: {e}")))?;
    let parsed: Option<serde_json::Value> = raw_property(document, "id", true)
        .and_then(|value| {
            value
                .map(|value| serde_json::from_str(value.get()))
                .transpose()
        })
        .map_err(|e| PyValueError::new_err(format!("body is not valid JSON: {e}")))?;
    parsed
        .as_ref()
        .and_then(|v| v.as_str())
        .map(|s| s.to_string())
        .ok_or_else(|| PyValueError::new_err("body has no string `id` field"))
}

/// Read the database ID and request settings. Database calls have no
/// container link or partition key. `error_message` is raised when the ID is
/// missing.
pub(crate) fn extract_database_prepared_inputs<'py>(
    prepared: &Bound<'py, PyAny>,
    error_message: &'static str,
) -> PyResult<(String, RequestHeadersAndOptions)> {
    let database_id = extract_required_target_id(prepared, error_message)?;
    let request_settings = super::settings::extract_settings(prepared)?;
    Ok((database_id, request_settings))
}

/// Read the database ID and request settings for creating, listing or querying containers.
pub(crate) fn extract_database_link_inputs<'py>(
    prepared: &Bound<'py, PyAny>,
) -> PyResult<(String, RequestHeadersAndOptions)> {
    let link: String = prepared.getattr("container_link")?.extract()?;
    let database_id = parse_database_link(&link)?;
    let request_settings = super::settings::extract_settings(prepared)?;
    Ok((database_id, request_settings))
}

/// Read the database ID, container ID and request settings for reading,
/// replacing or deleting a container.
pub(crate) fn extract_container_point_prepared_inputs<'py>(
    prepared: &Bound<'py, PyAny>,
) -> PyResult<(String, String, RequestHeadersAndOptions)> {
    let link: String = prepared.getattr("container_link")?.extract()?;
    let (database_id, container_id) = parse_container_link(&link)?;
    let request_settings = super::settings::extract_settings(prepared)?;
    Ok((database_id, container_id, request_settings))
}

/// Parse `dbs/<db>` into a database name.
pub(super) fn parse_database_link(link: &str) -> PyResult<String> {
    let mut parts = link.split('/');
    match (parts.next(), parts.next(), parts.next()) {
        (Some("dbs"), Some(db), None) if !db.is_empty() => Ok(db.to_string()),
        _ => Err(PyValueError::new_err(format!(
            "database link must be 'dbs/<db>', got {link:?}"
        ))),
    }
}

#[cfg(test)]
mod tests {
    use super::super::partition_key_input::partition_key_from_json;
    use super::*;
    use pyo3::types::PyDict;

    fn empty_request(py: Python<'_>) -> Bound<'_, PyAny> {
        py.import("types")
            .unwrap()
            .getattr("SimpleNamespace")
            .unwrap()
            .call0()
            .unwrap()
    }

    #[test]
    fn body_is_copied_as_bytes_not_read_one_byte_at_a_time() {
        pyo3::Python::initialize();
        let owned = Python::attach(|py| {
            let module = PyModule::from_code(
                py,
                c"class Body(bytes):\n    def __iter__(self):\n        raise AssertionError('must copy bytes directly')\n",
                c"body_copy_test.py",
                c"body_copy_test",
            )
            .unwrap();
            let body = module
                .getattr("Body")
                .unwrap()
                .call1((PyBytes::new(py, b"\0\xff{}"),))
                .unwrap();
            let request = empty_request(py);
            request.setattr("body_bytes", body).unwrap();
            extract_body_bytes(&request).unwrap()
        });
        assert_eq!(owned, b"\0\xff{}");
    }

    #[test]
    fn body_must_be_bytes_not_a_list_or_bytearray() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            let request = empty_request(py);
            for value in [
                pyo3::types::PyList::new(py, [1u8, 2u8])
                    .unwrap()
                    .into_any()
                    .unbind(),
                pyo3::types::PyByteArray::new(py, b"{}").into_any().unbind(),
            ] {
                request.setattr("body_bytes", value).unwrap();
                assert!(extract_body_bytes(&request)
                    .unwrap_err()
                    .is_instance_of::<pyo3::exceptions::PyTypeError>(py));
            }
            request
                .setattr("body_bytes", PyBytes::new(py, b""))
                .unwrap();
            assert!(extract_body_bytes(&request).unwrap().is_empty());
        });
    }

    #[test]
    fn pk_component_maps_scalars_and_undefined() {
        for v in ["null", "true", "1.5", r#""s""#, "{}"] {
            let value: serde_json::Value = serde_json::from_str(v).unwrap();
            assert!(json_value_to_pk_component(value).is_ok(), "should map: {v}");
        }
    }

    #[test]
    fn pk_component_rejects_non_empty_object_and_array() {
        let obj: serde_json::Value = serde_json::from_str(r#"{"a":1}"#).unwrap();
        assert!(json_value_to_pk_component(obj).is_err());
        let arr: serde_json::Value = serde_json::from_str("[1,2]").unwrap();
        assert!(json_value_to_pk_component(arr).is_err());
    }

    #[test]
    fn pk_component_accepts_large_integer_as_finite_f64() {
        // 2^53 + 1 cannot be stored exactly as a float. The test checks only
        // that the conversion succeeds.
        let big: serde_json::Value = serde_json::from_str("9007199254740993").unwrap();
        assert!(big.is_i64(), "the value must be an integer, not a float");
        assert!(json_value_to_pk_component(big).is_ok());
    }
    #[test]
    fn item_id_read_from_body_and_ignores_other_fields() {
        // Check id extraction with unrelated fields before and after it.
        // Those values are not retained, but their JSON is still scanned.
        assert_eq!(extract_item_id(br#"{"id":"C-42"}"#).unwrap(), "C-42");
        assert_eq!(
            extract_item_id(br#"{"name":"Ada","id":"C-42","tags":["x"]}"#).unwrap(),
            "C-42"
        );
        for body in [
            br#"{"id":"C-42","note":"\ud800"}"#.as_slice(),
            br#"{"\udfff":"ignored","id":"C-42","nested":{"\ud800":"\udfff"}}"#,
        ] {
            assert_eq!(extract_item_id(body).unwrap(), "C-42");
        }
    }

    #[test]
    fn item_id_rejects_missing_invalid_and_non_string_id() {
        assert!(extract_item_id(br#"{"name":"Ada"}"#).is_err()); // no id
        assert!(extract_item_id(br#"{"id":42}"#).is_err()); // non-string id
        assert!(extract_item_id(b"not json").is_err()); // invalid JSON
        assert!(extract_item_id(br#"{"id":"first","id":"last"}"#).is_err());
        assert!(extract_item_id(br#"{"id":"first","i\u0064":"last"}"#).is_err());
        assert!(extract_item_id(br#"{"id":"\ud800"}"#).is_err());
    }

    #[test]
    fn partition_key_from_body_keeps_value_shapes_and_path_rules() {
        pyo3::Python::initialize();
        for (kind, paths, body, header) in [
            ("Hash", vec!["/pk"], r#"{"pk":"a"}"#, r#"["a"]"#),
            ("Hash", vec!["/pk"], r#"{"pk":null}"#, "[null]"),
            ("Hash", vec!["/pk"], r#"{"pk":true}"#, "[true]"),
            (
                "Hash",
                vec!["/pk"],
                r#"{"pk":9007199254740993}"#,
                "[9007199254740993]",
            ),
            ("Hash", vec!["/pk"], "{}", "[{}]"),
            ("Hash", vec!["/pk"], r#"{"pk":{"x":1}}"#, "[{}]"),
            ("Hash", vec!["/a/b"], r#"{"a":{"b":"v"}}"#, r#"["v"]"#),
            ("Hash", vec!["/a/b"], r#"{"a":1}"#, "[{}]"),
            ("Hash", vec!["/'a/b'"], r#"{"a/b":"v"}"#, r#"["v"]"#),
            ("Hash", vec![r#"/"a\"b""#], r#"{"a\\\"b":"v"}"#, r#"["v"]"#),
            ("Hash", vec![r#"/"a\\""#], r#"{"a\\\\":"v"}"#, r#"["v"]"#),
            ("Hash", vec!["/ pk /"], r#"{"pk":2}"#, "[2]"),
            ("Hash", vec!["//pk"], r#"{"":{"pk":2}}"#, "[2]"),
            ("Hash", vec!["/a", "/b"], r#"{"a":{"b":"v"}}"#, r#"["v"]"#),
            ("Hash", vec!["/pk"], r#"{"pk":["a",null]}"#, r#"["a",null]"#),
            ("Hash", vec!["/pk"], r#"{"pk":"\u4e2d"}"#, r#"["\u4e2d"]"#),
            (
                "Hash",
                vec!["/pk"],
                r#"{"pk":"\ud83d\ude00"}"#,
                r#"["\ud83d\ude00"]"#,
            ),
            ("Range", vec!["/pk"], r#"{"pk":2.5}"#, "[2.5]"),
            ("MultiHash", vec!["/pk"], r#"{"pk":"a"}"#, r#"["a"]"#),
            (
                "MultiHash",
                vec!["/tenant", "/id"],
                r#"{"tenant":"t","id":"minted"}"#,
                r#"["t","minted"]"#,
            ),
            ("MultiHash", vec!["/a", "/b"], r#"{"a":"x"}"#, r#"["x",{}]"#),
            (
                "MultiHash",
                vec!["/a", "/b", "/c/d"],
                r#"{"b":null,"c":{"d":"x"}}"#,
                r#"[{},null,"x"]"#,
            ),
            (
                "MultiHash",
                vec!["/a", "/b"],
                r#"{"a":{},"b":null}"#,
                "[{},null]",
            ),
        ] {
            let definition = serde_json::from_value(serde_json::json!({
                "paths": paths, "kind": kind, "version": 2,
            }))
            .unwrap();
            assert_eq!(
                super::extract_partition_key_from_body(&definition, body.as_bytes()).unwrap(),
                partition_key_from_json(header).unwrap(),
                "{kind}: {body}",
            );
        }
    }

    #[test]
    fn body_key_extraction_rejects_invalid_input_instead_of_guessing() {
        pyo3::Python::initialize();
        for (kind, path, body) in [
            ("Hash", "/pk", "not JSON"),
            ("Hash", "/pk", "[]"),
            ("Hash", "/pk", r#"{"pk":[]}"#),
            ("Hash", "/pk", r#"{"pk":[1,2,3,4]}"#),
            ("Hash", "/pk", r#"{"pk":[{"x":1}]}"#),
            ("Hash", "/'bad", "{}"),
            ("Hash", "/'pk'x", "{}"),
            ("Hash", "pk", "{}"),
            ("MultiHash", "/pk", r#"{"pk":["x"]}"#),
        ] {
            let definition = serde_json::from_value(serde_json::json!({
                "paths": [path], "kind": kind, "version": 2,
            }))
            .unwrap();
            assert!(super::extract_partition_key_from_body(&definition, body.as_bytes()).is_err());
        }
    }

    #[test]
    fn body_key_extraction_ignores_unrelated_surrogates_without_changing_bytes() {
        pyo3::Python::initialize();
        for (kind, paths, body, header) in [
            (
                "Hash",
                vec!["/pk"],
                r#"{"pk":"p","note":"\ud800"}"#,
                r#"["p"]"#,
            ),
            (
                "Hash",
                vec!["/pk"],
                r#"{"note":"\udfff","pk":"p"}"#,
                r#"["p"]"#,
            ),
            (
                "Hash",
                vec!["/pk"],
                r#"{"pk":"p","\ud800":"ignored"}"#,
                r#"["p"]"#,
            ),
            (
                "Hash",
                vec!["/pk"],
                r#"{"pk":"p","nested":[{"\udfff":"\ud800"}]}"#,
                r#"["p"]"#,
            ),
            (
                "Hash",
                vec!["/a/pk"],
                r#"{"a":{"pk":"p","note":"\ud800"}}"#,
                r#"["p"]"#,
            ),
            ("Hash", vec!["/a/pk"], r#"{"a":"\ud800"}"#, "[{}]"),
            ("Hash", vec!["/pk"], r#"{"note":"\ud800"}"#, "[{}]"),
            ("Hash", vec!["/pk"], r#"{"pk":{"note":"\ud800"}}"#, "[{}]"),
            (
                "Hash",
                vec!["/pk"],
                r#"{"pk":"\ud800","pk":"last"}"#,
                r#"["last"]"#,
            ),
            (
                "Hash",
                vec!["/pk"],
                r#"{"pk":"\ud800","p\u006b":"last"}"#,
                r#"["last"]"#,
            ),
            (
                "Hash",
                vec!["/a/pk"],
                r#"{"a":{"pk":"\ud800"},"a":{"pk":"last"}}"#,
                r#"["last"]"#,
            ),
            (
                "Hash",
                vec!["/pk"],
                r#"{"pk":"\\ud800","note":"\udfff"}"#,
                r#"["\\ud800"]"#,
            ),
            (
                "Hash",
                vec!["/pk"],
                r#"{"pk":"\ud83d\ude00","note":"\udfff"}"#,
                r#"["\ud83d\ude00"]"#,
            ),
            (
                "Hash",
                vec!["/\u{fffd}"],
                r#"{"\ud800":"bad","\ufffd":"good"}"#,
                r#"["good"]"#,
            ),
            (
                "Hash",
                vec!["/\u{1f600}"],
                r#"{"\ud83d\ude00":"good","\udfff":"ignored"}"#,
                r#"["good"]"#,
            ),
            (
                "Hash",
                vec!["/pk"],
                r#"{"pk":[true,null,2.5],"note":"\ud800"}"#,
                "[true,null,2.5]",
            ),
            (
                "Range",
                vec!["/pk"],
                r#"{"pk":2.5,"note":"\ud800"}"#,
                "[2.5]",
            ),
            (
                "MultiHash",
                vec!["/tenant", "/id"],
                r#"{"tenant":"t","id":"order","note":"\ud800"}"#,
                r#"["t","order"]"#,
            ),
            (
                "MultiHash",
                vec!["/tenant", "/id"],
                r#"{"tenant":{"note":"\ud800"},"id":"order"}"#,
                r#"[{},"order"]"#,
            ),
            (
                "Hash",
                vec!["/pk"],
                " { \"pk\": \"p\", \"note\": \"\\ud800\" } \n",
                r#"["p"]"#,
            ),
        ] {
            let definition = serde_json::from_value(serde_json::json!({
                "paths": paths, "kind": kind, "version": 2,
            }))
            .unwrap();
            let bytes = body.as_bytes().to_vec();
            let saved = bytes.clone();
            assert_eq!(
                super::extract_partition_key_from_body(&definition, &bytes).unwrap(),
                partition_key_from_json(header).unwrap(),
                "{kind}: {body}",
            );
            assert_eq!(bytes, saved);
        }
    }

    #[test]
    fn body_key_extraction_still_rejects_malformed_ignored_fields() {
        pyo3::Python::initialize();
        let definition = azure_data_cosmos_driver::models::PartitionKeyDefinition::from("/pk");
        for body in [
            br#"{"pk":"p","note":"\ud80"}"#.as_slice(),
            br#"{"pk":"p","note":"\uZZZZ"}"#,
            br#"{"pk":"p","note":"\x80"}"#,
            br#"{"pk":"p","note":"unterminated}"#,
            br#"{"pk":"p","note":["\ud800",]}"#,
            br#"{"pk":"p","note":"\ud800"} trailing"#,
            b"{\"pk\":\"p\",\"note\":\"\xff\"}",
        ] {
            let error = super::extract_partition_key_from_body(&definition, body).unwrap_err();
            assert!(error.to_string().contains("Invalid item JSON"), "{error}");
            let error = extract_item_id(body).unwrap_err();
            assert!(
                error.to_string().contains("body is not valid JSON"),
                "{error}"
            );
        }
    }

    #[test]
    fn body_key_extraction_rejects_valid_json_that_is_not_an_object() {
        // replace_item accepts JSON text, so valid JSON of the wrong shape reaches
        // this check and must fail before a request is sent.
        pyo3::Python::initialize();
        let definition = azure_data_cosmos_driver::models::PartitionKeyDefinition::from("/pk");
        for body in [b"[1, 2]".as_slice(), br#""order""#, b"5", b"null"] {
            let error = super::extract_partition_key_from_body(&definition, body).unwrap_err();
            assert!(
                error
                    .to_string()
                    .contains("An item body must be a JSON object"),
                "{error}"
            );
        }
    }

    #[test]
    fn body_key_extraction_rejects_surrogates_in_selected_driver_strings() {
        pyo3::Python::initialize();
        let definition = azure_data_cosmos_driver::models::PartitionKeyDefinition::from("/pk");
        for body in [
            br#"{"pk":"\ud800"}"#.as_slice(),
            br#"{"pk":"\udfff"}"#,
            br#"{"pk":"valid","pk":"\ud800"}"#,
            br#"{"pk":["\ud800"]}"#,
        ] {
            let error = super::extract_partition_key_from_body(&definition, body).unwrap_err();
            assert!(
                error.to_string().contains("Invalid partition-key value"),
                "{error}"
            );
        }
    }
    #[test]
    fn database_input_extraction_does_not_require_container_fields() {
        pyo3::Python::initialize();
        Python::attach(|py| {
            let attributes = PyDict::new(py);
            attributes.set_item("protocol_version", 4).unwrap();
            attributes
                .set_item("settings", crate::wire::settings::test_settings(py))
                .unwrap();
            attributes.set_item("headers", PyDict::new(py)).unwrap();
            attributes.set_item("target_id", "db1").unwrap();
            let prepared = py
                .import("types")
                .unwrap()
                .getattr("SimpleNamespace")
                .unwrap()
                .call((), Some(&attributes))
                .unwrap();

            let (database_id, request_settings) =
                extract_database_prepared_inputs(&prepared, "database id required")
                    .expect("database extraction must succeed");

            assert_eq!(database_id, "db1");
            assert!(request_settings.custom_headers.is_empty());
        });
    }
}
