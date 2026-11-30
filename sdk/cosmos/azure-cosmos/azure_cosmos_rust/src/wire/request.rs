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
    models::{ActivityId, CosmosOperation, PartitionKey, PartitionKeyValue, SessionToken},
    options::{
        AvailabilityStrategy, BinaryEncodingOptions, ContentResponseOnWrite,
        EndToEndOperationLatencyPolicy, ExcludedRegions, OperationOptionsBuilder, PatchStrategy,
        ReadConsistencyStrategy, ThroughputControlOptions, Utf8DecodingMode,
    },
};

use serde::{
    de::{DeserializeSeed, MapAccess, Visitor},
    Deserialize, Deserializer,
};
use serde_json::value::RawValue;

use super::partition_key_input::{extract_partition_key, BindingPartitionKey};

/// The request settings read by `settings::extract_settings`.
///
/// Some settings become the typed fields below. The rest are kept as custom
/// headers. Code for a specific call may use a custom header before the
/// request is sent; for example, patch turns If-Match into a patch condition.
pub(crate) struct RequestHeadersAndOptions {
    /// Activity ID to send with the request.
    pub(crate) activity_header: Option<String>,
    /// Session token to send with the request.
    pub(crate) session_header: Option<String>,
    /// `no_response=True` gives Disabled; otherwise Enabled. Used only for
    /// writes (create, upsert, replace, patch). It controls whether the write
    /// response includes the item; it does not affect reads.
    pub(crate) content_response_on_write: ContentResponseOnWrite,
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
    /// Read consistency for read calls, from a valid consistency level.
    pub(crate) read_consistency_strategy: Option<ReadConsistencyStrategy>,
    /// How patch sends its conditions. Set only by the patch code.
    pub(crate) patch_strategy: Option<PatchStrategy>,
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
    /// Empty request settings for tests: no headers, no options, and response
    /// content turned on.
    pub(crate) fn for_tests() -> Self {
        Self {
            activity_header: None,
            session_header: None,
            content_response_on_write: ContentResponseOnWrite::Enabled,
            excluded_regions_value: None,
            configured_driver_timeout_policy: None,
            remaining_binding_timeout: None,
            availability_strategy: None,
            read_consistency_strategy: None,
            patch_strategy: None,
            throughput_control: None,
            utf8_decoding_mode: None,
            custom_headers: HashMap::new(),
        }
    }
}

impl RequestHeadersAndOptions {
    /// Read the x-ms-consistency-level header as a read consistency.
    /// Returns `None` when the header is not set.
    pub(crate) fn parse_read_consistency(&self) -> PyResult<Option<ReadConsistencyStrategy>> {
        let Some(value) = self
            .custom_headers
            .get(&HeaderName::from_static("x-ms-consistency-level"))
        else {
            return Ok(None);
        };
        crate::runtime::read_consistency_from_str(value.as_str())
            .map(Some)
            .ok_or_else(|| {
                PyValueError::new_err(format!(
                    "Invalid per-call consistency {:?}; \
                     supported levels are Eventual, ConsistentPrefix, Session, \
                     BoundedStaleness, and Strong.",
                    value.as_str(),
                ))
            })
    }
}

/// Read the container link, partition key and request settings for an item
/// call, a batch or an item feed.
pub(crate) fn extract_item_operation_inputs<'py>(
    prepared: &Bound<'py, PyAny>,
) -> PyResult<(String, BindingPartitionKey, RequestHeadersAndOptions)> {
    let container_link: String = prepared.getattr("container_link")?.extract()?;
    let partition_key = extract_partition_key(prepared)?;
    let modifiers = super::settings::extract_settings(prepared)?;
    Ok((container_link, partition_key, modifiers))
}

/// Read the database ID and request settings. Database calls have no
/// container link or partition key. `error_message` is raised when the ID is
/// missing.
pub(crate) fn extract_database_prepared_inputs<'py>(
    prepared: &Bound<'py, PyAny>,
    error_message: &'static str,
) -> PyResult<(String, RequestHeadersAndOptions)> {
    let database_id = extract_required_item_id(prepared, error_message)?;
    let modifiers = super::settings::extract_settings(prepared)?;
    Ok((database_id, modifiers))
}

/// Read the database ID and request settings for listing or querying
/// containers.
pub(crate) fn extract_container_feed_prepared_inputs<'py>(
    prepared: &Bound<'py, PyAny>,
) -> PyResult<(String, RequestHeadersAndOptions)> {
    let link: String = prepared.getattr("container_link")?.extract()?;
    let database_id = parse_database_link(&link)?;
    let modifiers = super::settings::extract_settings(prepared)?;
    Ok((database_id, modifiers))
}

/// Read the database ID, container ID and request settings for reading,
/// replacing or deleting a container.
pub(crate) fn extract_container_point_prepared_inputs<'py>(
    prepared: &Bound<'py, PyAny>,
) -> PyResult<(String, String, RequestHeadersAndOptions)> {
    let link: String = prepared.getattr("container_link")?.extract()?;
    let (database_id, container_id) = parse_container_link(&link)?;
    let modifiers = super::settings::extract_settings(prepared)?;
    Ok((database_id, container_id, modifiers))
}

/// Copy the request body bytes.
pub(crate) fn extract_body_bytes<'py>(prepared: &Bound<'py, PyAny>) -> PyResult<Vec<u8>> {
    // Copy the bytes in one step instead of reading them one by one.
    Ok(prepared
        .getattr("body_bytes")?
        .downcast::<PyBytes>()?
        .as_bytes()
        .to_vec())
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

/// Body of a `read_feed_ranges` request.
#[derive(Deserialize)]
struct ReadFeedRangesBody {
    #[serde(rename = "forceRefresh", default)]
    force_refresh: bool,
}

/// Parse the optional `forceRefresh` setting for `read_feed_ranges`.
pub(crate) fn parse_read_feed_ranges_force_refresh(body_bytes: &[u8]) -> PyResult<bool> {
    if body_bytes.is_empty() {
        return Ok(false);
    }
    let parsed: ReadFeedRangesBody = serde_json::from_slice(body_bytes).map_err(|e| {
        PyValueError::new_err(format!(
            "read_feed_ranges body must be valid JSON object with optional boolean forceRefresh: {e}"
        ))
    })?;
    Ok(parsed.force_refresh)
}

/// Read the `read_feed_ranges` refresh setting from a prepared request.
pub(crate) fn extract_read_feed_ranges_force_refresh<'py>(
    prepared: &Bound<'py, PyAny>,
) -> PyResult<bool> {
    let body_bytes = extract_body_bytes(prepared)?;
    parse_read_feed_ranges_force_refresh(&body_bytes)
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
///
/// Callers pass `content_response` only for writes (including patch); `None`
/// leaves that option unset.
pub(super) fn build_operation_options(
    content_response: Option<ContentResponseOnWrite>,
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
    if let Some(cr) = content_response {
        builder = builder.with_content_response_on_write(cr);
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

/// Convert one JSON value into one partition key value.
pub(super) fn json_value_to_pk_component(value: serde_json::Value) -> PyResult<PartitionKeyValue> {
    match value {
        serde_json::Value::Null => Ok(PartitionKeyValue::NULL),
        serde_json::Value::Bool(b) => Ok(PartitionKeyValue::from(b)),
        serde_json::Value::Number(n) => match n.as_f64() {
            Some(f) => PartitionKeyValue::try_from(f)
                .map_err(|error| PyValueError::new_err(error.to_string())),
            None => Err(PyValueError::new_err(format!(
                "non-finite number in partition key header: {n}"
            ))),
        },
        serde_json::Value::String(s) => Ok(PartitionKeyValue::from(s)),
        // `{}` means the item has no value at the partition key path
        // (`_Undefined` in Python).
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
/// partition key paths. The result matches the Python SDK.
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
    let retrieve = |tokens: Vec<&str>| -> PyResult<Option<Value>> {
        let mut value = document;
        for token in tokens {
            if !value.get().starts_with('{') {
                return Ok(None);
            }
            value = match raw_property(value, token, false)
                .map_err(|error| PyValueError::new_err(format!("Invalid item JSON: {error}")))?
            {
                Some(value) => value,
                None => return Ok(None),
            };
        }
        if value.get().starts_with('{') {
            Ok(None)
        } else {
            serde_json::from_str(value.get())
                .map(Some)
                .map_err(|error| {
                    PyValueError::new_err(format!("Invalid partition-key value: {error}"))
                })
        }
    };
    let values = match definition.kind() {
        PartitionKeyKind::MultiHash => definition
            .paths()
            .iter()
            .map(|path| Ok(retrieve(partition_key_path_tokens(path)?)?.unwrap_or(Value::Null)))
            .collect::<PyResult<Vec<Value>>>()?,
        PartitionKeyKind::Hash | PartitionKeyKind::Range => {
            let mut tokens = Vec::new();
            for path in definition.paths() {
                tokens.extend(partition_key_path_tokens(path)?);
            }
            match retrieve(tokens)? {
                // A non-empty list gives one value per level, as in Python.
                Some(Value::Array(values)) if !values.is_empty() => values,
                Some(value) => vec![value],
                // The container's systemKey flag is not available here, so a
                // missing value always becomes undefined.
                None => vec![Value::Object(Default::default())],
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

#[cfg(test)]
mod tests {
    use super::super::partition_key_input::partition_key_from_json;
    use super::{
        extract_database_prepared_inputs, extract_item_id, json_value_to_pk_component,
        parse_container_link, parse_read_feed_ranges_force_refresh,
    };
    use pyo3::prelude::*;
    use pyo3::types::PyDict;

    #[test]
    fn body_snapshot_is_copied_as_bytes_not_iterated_as_a_sequence() {
        crate::test_support::prepare_python();
        let owned = Python::with_gil(|py| {
            let module = PyModule::from_code_bound(
                py,
                "class Body(bytes):\n    def __iter__(self):\n        raise AssertionError('must copy bytes directly')\n",
                "body_snapshot_test.py",
                "body_snapshot_test",
            ).unwrap();
            let body = module
                .getattr("Body")
                .unwrap()
                .call1((pyo3::types::PyBytes::new_bound(py, b"\0\xff{}"),))
                .unwrap();
            let request = py
                .import_bound("types")
                .unwrap()
                .getattr("SimpleNamespace")
                .unwrap()
                .call0()
                .unwrap();
            request.setattr("body_bytes", body).unwrap();
            super::extract_body_bytes(&request).unwrap()
        });
        assert_eq!(owned, b"\0\xff{}");
    }

    #[test]
    fn body_snapshot_rejects_mutable_sequences() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let request = py
                .import_bound("types")
                .unwrap()
                .getattr("SimpleNamespace")
                .unwrap()
                .call0()
                .unwrap();
            for value in [
                vec![1u8, 2u8].into_py(py),
                pyo3::types::PyByteArray::new_bound(py, b"{}")
                    .into_any()
                    .unbind(),
            ] {
                request.setattr("body_bytes", value).unwrap();
                assert!(super::extract_body_bytes(&request)
                    .unwrap_err()
                    .is_instance_of::<pyo3::exceptions::PyTypeError>(py));
            }
            request
                .setattr("body_bytes", pyo3::types::PyBytes::new_bound(py, b""))
                .unwrap();
            assert!(super::extract_body_bytes(&request).unwrap().is_empty());
        });
    }

    #[test]
    fn operation_options_preserve_the_python_text_json_contract() {
        let options = super::build_operation_options(
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            Default::default(),
        );
        assert!(!options.binary_encoding.unwrap().enabled);
    }

    // The partition key body tests compare against `partition_key_from_json`,
    // which builds the expected key from its JSON form, such as ["a"].

    // ---- parse_container_link -------------------------------------------------

    #[test]
    fn container_link_splits_db_and_collection() {
        // The one shape the resolver expects: dbs/<db>/colls/<coll>.
        let (db, coll) = parse_container_link("dbs/OrdersDB/colls/Customers").unwrap();
        assert_eq!(db, "OrdersDB");
        assert_eq!(coll, "Customers");
    }

    #[test]
    fn container_link_rejects_malformed_paths() {
        // Wrong prefixes, too few segments, a trailing extra segment, and an
        // empty string must all fail rather than yield a wrong (db, coll) that
        // would route the request to the wrong place.
        assert!(parse_container_link("colls/c/dbs/d").is_err()); // swapped keywords
        assert!(parse_container_link("dbs/OrdersDB").is_err()); // missing coll
        assert!(parse_container_link("dbs/d/colls/c/docs/x").is_err()); // extra segment
        assert!(parse_container_link("").is_err());
    }

    // ---- extract_item_id (create / upsert read the id from the body) ----------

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
    fn body_key_extraction_preserves_python_shapes_and_path_rules() {
        crate::test_support::prepare_python();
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
            (
                "MultiHash",
                vec!["/a", "/b"],
                r#"{"a":"x"}"#,
                r#"["x",null]"#,
            ),
            (
                "MultiHash",
                vec!["/a", "/b"],
                r#"{"a":{},"b":null}"#,
                "[null,null]",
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
        crate::test_support::prepare_python();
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
        crate::test_support::prepare_python();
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
                r#"[null,"order"]"#,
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
        crate::test_support::prepare_python();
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
    fn body_key_extraction_rejects_surrogates_in_selected_driver_strings() {
        crate::test_support::prepare_python();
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

    // ---- read_feed_ranges body parsing ----------------------------------------

    #[test]
    fn read_feed_ranges_body_defaults_to_no_refresh_when_empty() {
        assert!(
            !parse_read_feed_ranges_force_refresh(b"").expect("empty body should default to false")
        );
    }

    #[test]
    fn read_feed_ranges_body_accepts_boolean_force_refresh() {
        assert!(
            parse_read_feed_ranges_force_refresh(br#"{"forceRefresh":true}"#)
                .expect("true should parse")
        );
        assert!(
            !parse_read_feed_ranges_force_refresh(br#"{"forceRefresh":false}"#)
                .expect("false should parse")
        );
        assert!(!parse_read_feed_ranges_force_refresh(br#"{}"#)
            .expect("missing forceRefresh should default to false"));
    }

    #[test]
    fn read_feed_ranges_body_rejects_invalid_shape() {
        assert!(parse_read_feed_ranges_force_refresh(br#"{"forceRefresh":"yes"}"#).is_err());
        assert!(parse_read_feed_ranges_force_refresh(br#"{"forceRefresh":1}"#).is_err());
        assert!(parse_read_feed_ranges_force_refresh(br#"not json"#).is_err());
    }

    // ---- json_value_to_pk_component -------------------------------------------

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
        // This integer exceeds exact f64 integer precision. The assertion checks
        // that conversion succeeds, not its exact rounded value, a partition
        // hash, or agreement with service-side routing.
        let big: serde_json::Value = serde_json::from_str("9007199254740993").unwrap(); // 2^53 + 1
        assert!(big.is_i64(), "fixture must be an integer, not a float");
        assert!(
            json_value_to_pk_component(big).is_ok(),
            "large integer PK must map to a finite f64 component without error"
        );
    }

    #[test]
    fn database_input_extraction_does_not_require_container_fields() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let attributes = PyDict::new_bound(py);
            attributes.set_item("protocol_version", 3).unwrap();
            attributes
                .set_item("settings", crate::wire::settings::test_settings(py))
                .unwrap();
            attributes
                .set_item("headers", PyDict::new_bound(py))
                .unwrap();
            attributes.set_item("item_id", "db1").unwrap();
            let prepared = py
                .import_bound("types")
                .unwrap()
                .getattr("SimpleNamespace")
                .unwrap()
                .call((), Some(&attributes))
                .unwrap();

            let (database_id, modifiers) =
                extract_database_prepared_inputs(&prepared, "database id required")
                    .expect("database extraction must succeed");

            assert_eq!(database_id, "db1");
            assert!(modifiers.custom_headers.is_empty());
        });
    }
}
