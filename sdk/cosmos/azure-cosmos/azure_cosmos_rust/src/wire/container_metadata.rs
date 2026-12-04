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

/// Same as `metadata_error`, and also attaches attempt diagnostics. They are
/// marked incomplete because the lookup's diagnostics may not cover every request.
pub(super) fn metadata_error_with_attempts(py: Python<'_>, error: CosmosError) -> PyErr {
    let diagnostics = error.diagnostics();
    super::response::with_error_attempt_diagnostics(
        py,
        metadata_error(py, error),
        diagnostics,
        super::response::AttemptCoverage::Incomplete("metadata_diagnostics_unavailable"),
    )
}

/// Turns a failed driver setup into a Python error and attaches the diagnostics
/// the driver kept. These cover only one account read. For example, if the main
/// endpoint and its backup endpoints all fail, only the main endpoint's requests
/// are described. So the diagnostics are always marked incomplete.
pub(crate) fn driver_setup_error(py: Python<'_>, error: CosmosError) -> PyErr {
    let diagnostics = error.diagnostics();
    super::response::with_error_attempt_diagnostics(
        py,
        metadata_error(py, error),
        diagnostics,
        super::response::AttemptCoverage::Incomplete("setup_diagnostics_partial"),
    )
}
