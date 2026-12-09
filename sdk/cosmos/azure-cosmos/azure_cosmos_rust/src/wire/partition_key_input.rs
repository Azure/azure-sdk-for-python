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
    /// Point reads require an explicit partition key.
    pub(crate) fn into_item_key(self) -> PyResult<PartitionKey> {
        match self {
            Self::Components(key) => Ok(key),
            Self::Extract => Err(PyValueError::new_err("read_item requires an explicit partition key")),
            Self::EmptySentinel => Err(PyValueError::new_err(
                "NonePartitionKeyValue is not supported. This SDK does not support partitionless containers (containers created without a partition key).",
            )),
            _ => Err(PyValueError::new_err("An item call needs a partition key value.")),
        }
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
