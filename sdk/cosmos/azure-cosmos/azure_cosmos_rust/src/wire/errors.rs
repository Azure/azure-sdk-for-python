// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Exceptions raised by this module, and helpers that turn a crash inside an
//! operation into a Python `RuntimeError`.

// `create_exception!` checks a pyo3 setting that this crate does not declare,
// which causes an `unexpected_cfgs` warning. The allow hides that warning for
// this generated code only.
#[allow(unexpected_cfgs)]
mod transport_error {
    pyo3::create_exception!(
        azure_cosmos_rust,
        _DriverTransportError,
        pyo3::exceptions::PyRuntimeError,
        "The operation failed and no response is available. \
         The request may still have reached the service."
    );
}
/// Raised when an operation fails and there is no response to return. This does
/// not mean the request never reached the service backend. The SDK reports it to
/// the customer app as `ServiceResponseError`.
pub use transport_error::_DriverTransportError;

#[allow(unexpected_cfgs)]
mod response_error {
    pyo3::create_exception!(
        azure_cosmos_rust,
        _DriverResponseError,
        pyo3::exceptions::PyRuntimeError,
        "Raised by get_container_metadata when the lookup gets an error response. \
         args[0] holds that response tuple."
    );
}
/// Raised when looking up container details fails with an error response.
/// `args[0]` holds the error response tuple.
pub use response_error::_DriverResponseError;

#[allow(unexpected_cfgs)]
mod unsupported_query_error {
    pyo3::create_exception!(
        azure_cosmos_rust,
        _UnsupportedQueryFeatureError,
        pyo3::exceptions::PyRuntimeError,
        "The query uses a feature this SDK cannot run. \
         The SDK reports it as UnsupportedQueryError."
    );
}
/// Raised when the driver cannot run a query plan. The SDK reports it as
/// `UnsupportedQueryError`.
pub use unsupported_query_error::_UnsupportedQueryFeatureError;

#[allow(unexpected_cfgs)]
mod authentication_error {
    pyo3::import_exception!(azure.core.exceptions, ClientAuthenticationError);
}
/// azure-core's credential error. Used to decide which errors get attempt
/// diagnostics attached.
pub(super) use authentication_error::ClientAuthenticationError;

fn panic_to_python_error(payload: Box<dyn std::any::Any + Send>) -> pyo3::PyErr {
    let message = payload
        .downcast_ref::<String>()
        .map(String::as_str)
        .or_else(|| payload.downcast_ref::<&str>().copied())
        .unwrap_or("non-string panic payload");
    pyo3::exceptions::PyRuntimeError::new_err(format!("The SDK hit an internal error: {message}"))
}

/// Runs `operation`. If it crashes, returns a `RuntimeError` instead of a
/// transport error, so the SDK does not retry it.
pub(super) fn catch_operation_panic<T>(
    operation: impl FnOnce() -> pyo3::PyResult<T>,
) -> pyo3::PyResult<T> {
    std::panic::catch_unwind(std::panic::AssertUnwindSafe(operation))
        .unwrap_or_else(|payload| Err(panic_to_python_error(payload)))
}

/// Turns a crashed background task into a `RuntimeError`. Other failures, such
/// as cancellation, are passed to `otherwise` unchanged.
pub(super) fn operation_join_error(
    error: tokio::task::JoinError,
    otherwise: impl FnOnce(tokio::task::JoinError) -> pyo3::PyErr,
) -> pyo3::PyErr {
    if error.is_panic() {
        panic_to_python_error(error.into_panic())
    } else {
        otherwise(error)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use pyo3::{
        exceptions::{PyKeyboardInterrupt, PyRuntimeError},
        prelude::*,
    };

    #[test]
    fn crash_becomes_runtime_error_and_python_errors_pass_through() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            for (owned, expected) in [(true, "owned panic"), (false, "non-string panic payload")] {
                let error = catch_operation_panic::<()>(|| {
                    if owned {
                        std::panic::panic_any(String::from("owned panic"));
                    }
                    std::panic::panic_any(7_u32);
                })
                .unwrap_err();
                assert!(error.is_instance_of::<PyRuntimeError>(py));
                assert_eq!(
                    error.value_bound(py).str().unwrap().to_str().unwrap(),
                    format!("The SDK hit an internal error: {expected}"),
                );
            }
            let original = PyKeyboardInterrupt::new_err("stop");
            let expected = original.clone_ref(py);
            let error = catch_operation_panic::<()>(|| Err(original)).unwrap_err();
            assert!(error.value_bound(py).is(expected.value_bound(py)));
        });
    }

    #[tokio::test]
    async fn cancellation_is_not_reclassified_as_panic() {
        crate::test_support::prepare_python();
        let task = tokio::spawn(std::future::pending::<()>());
        task.abort();
        let error = task.await.unwrap_err();
        assert!(error.is_cancelled());
        Python::with_gil(|py| {
            let original = PyRuntimeError::new_err("existing cancellation message");
            let expected = original.clone_ref(py);
            let result = operation_join_error(error, |_| original);
            assert!(result.value_bound(py).is(expected.value_bound(py)));
        });
    }
}
