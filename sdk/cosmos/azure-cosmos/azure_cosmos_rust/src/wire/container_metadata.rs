// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.
use super::{_DriverResponseError, response::tuple_from_result};
use azure_data_cosmos_driver::error::CosmosError;
use pyo3::prelude::*;

/// Turns a failed container lookup into `_DriverResponseError`. If the error has
/// no response, returns the same Python error that other operations raise.
pub(crate) fn metadata_error(py: Python<'_>, error: CosmosError) -> PyErr {
    match tuple_from_result(py, Err(error)) {
        Ok(response) => _DriverResponseError::new_err((response.unbind(),)),
        Err(error) => error,
    }
}
