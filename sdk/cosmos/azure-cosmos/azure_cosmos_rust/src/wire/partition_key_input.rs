// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Read the partition key that the Python part of the SDK sends with a
//! request.
//!
//! For example, kind="components" with values ("customer-17",) gives a
//! one-level partition key. Other kinds say where the key comes from instead:
//! read it from the item body, or use the whole container.

use azure_data_cosmos_driver::models::{PartitionKey, PartitionKeyValue};
use pyo3::{
    exceptions::{PyTypeError, PyValueError},
    prelude::*,
    types::{PyBool, PyFloat, PyInt, PyString, PyTuple},
};

use super::feed_range::{FeedRangePartitionKeyInput, FeedRangePartitionKeySource};
use super::request::partition_key_from_components;

/// The partition key of a request, or where to find it.
#[derive(Clone, Debug, PartialEq)]
pub(crate) enum BindingPartitionKey {
    /// Values given by the caller, 1 to 3 levels.
    Components(PartitionKey),
    /// No key was given; read it from the item body (create and upsert).
    Extract,
    /// The whole container.
    CrossPartition,
    /// `NonePartitionKeyValue` was given.
    EmptySentinel,
    /// An empty list `[]` was given.
    EmptySequence,
}

impl BindingPartitionKey {
    /// Use this key for an item call. `None` means read the key from the item
    /// body. Other kinds are an error.
    pub(crate) fn into_item_key(self) -> PyResult<Option<PartitionKey>> {
        match self {
            Self::Components(key) => Ok(Some(key)),
            Self::Extract => Ok(None),
            Self::EmptySentinel => Err(PyValueError::new_err(
                "NonePartitionKeyValue is not supported. This SDK does not support partitionless containers (containers created without a partition key).",
            )),
            _ => Err(PyValueError::new_err("An item call needs a partition key value.")),
        }
    }

    /// Use this key to look up a feed range. Values, `NonePartitionKeyValue`
    /// and `[]` are accepted; each is kept apart because they give different
    /// feed ranges.
    pub(super) fn into_feed_range_key(self) -> PyResult<FeedRangePartitionKeyInput> {
        let (partition_key, source) = match self {
            Self::Components(key) => (key, FeedRangePartitionKeySource::Standard),
            Self::EmptySentinel => (
                partition_key_from_components(Vec::new())?,
                FeedRangePartitionKeySource::EmptySentinel,
            ),
            Self::EmptySequence => (
                partition_key_from_components(Vec::new())?,
                FeedRangePartitionKeySource::ExplicitEmptySequence,
            ),
            _ => {
                return Err(PyValueError::new_err(
                    "feed_range_from_partition_key needs a partition key value.",
                ))
            }
        };
        Ok(FeedRangePartitionKeyInput {
            partition_key,
            source,
        })
    }
}

/// Read the `partition_key` of a request and check its values.
pub(crate) fn extract_partition_key(prepared: &Bound<'_, PyAny>) -> PyResult<BindingPartitionKey> {
    super::settings::validate_request_protocol(prepared)?;
    let input = prepared
        .getattr("partition_key")
        .map_err(|_| PyTypeError::new_err(super::settings::PROTOCOL_MISMATCH))?;
    let kind: String = input.getattr("kind")?.extract()?;
    let values = input.getattr("values")?;
    let values = values.downcast::<PyTuple>()?;
    if kind != "components" {
        if !values.is_empty() {
            return Err(PyValueError::new_err(
                "Only component partition keys may carry values",
            ));
        }
        return match kind.as_str() {
            "extract" => Ok(BindingPartitionKey::Extract),
            "cross_partition" => Ok(BindingPartitionKey::CrossPartition),
            "empty_sentinel" => Ok(BindingPartitionKey::EmptySentinel),
            "empty_sequence" => Ok(BindingPartitionKey::EmptySequence),
            _ => Err(PyValueError::new_err("Unknown partition-key input kind")),
        };
    }
    if !(1..=3).contains(&values.len()) {
        return Err(PyValueError::new_err(
            "Partition keys require one to three components",
        ));
    }
    let mut components = Vec::with_capacity(values.len());
    for value in values.iter() {
        let component = if value.is_none() {
            PartitionKeyValue::NULL
        } else if value.is(&value.py().Ellipsis()) {
            PartitionKeyValue::UNDEFINED
        } else if value.is_instance_of::<PyBool>() {
            PartitionKeyValue::from(value.extract::<bool>()?)
        } else if value.is_instance_of::<PyString>() {
            PartitionKeyValue::from(value.extract::<String>()?)
        } else if value.is_instance_of::<PyInt>() || value.is_instance_of::<PyFloat>() {
            let number: f64 = value.extract()?;
            if !number.is_finite() {
                return Err(PyValueError::new_err(
                    "Partition-key numbers must be finite",
                ));
            }
            PartitionKeyValue::try_from(number)
                .map_err(|error| PyValueError::new_err(error.to_string()))?
        } else {
            return Err(PyTypeError::new_err(
                "Unsupported partition-key component type",
            ));
        };
        components.push(component);
    }
    Ok(BindingPartitionKey::Components(
        partition_key_from_components(components)?,
    ))
}

#[cfg(test)]
pub(super) fn partition_key_from_json(text: &str) -> PyResult<PartitionKey> {
    let parsed: Vec<serde_json::Value> = serde_json::from_str(text)
        .map_err(|e| PyValueError::new_err(format!("invalid partition key JSON {text:?}: {e}")))?;
    if parsed.is_empty() {
        return Err(PyValueError::new_err(
            "An empty partition key `[]` is not a valid item key.",
        ));
    }
    if parsed.len() > 3 {
        return Err(PyValueError::new_err(format!(
            "partition key has {} levels; at most 3 are allowed",
            parsed.len()
        )));
    }
    parsed
        .into_iter()
        .map(super::request::json_value_to_pk_component)
        .collect::<PyResult<Vec<_>>>()
        .and_then(partition_key_from_components)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn item_calls_reject_partitionless_and_container_wide_keys() {
        pyo3::prepare_freethreaded_python();
        Python::with_gil(|py| {
            let error = BindingPartitionKey::EmptySentinel
                .into_item_key()
                .unwrap_err();
            assert!(error.is_instance_of::<PyValueError>(py));
            assert!(error
                .to_string()
                .contains("does not support partitionless containers"));
            for key in [
                BindingPartitionKey::CrossPartition,
                BindingPartitionKey::EmptySequence,
            ] {
                let error = key.into_item_key().unwrap_err();
                assert!(error.is_instance_of::<PyValueError>(py));
            }
        });
        assert_eq!(BindingPartitionKey::Extract.into_item_key().unwrap(), None);
    }
}
