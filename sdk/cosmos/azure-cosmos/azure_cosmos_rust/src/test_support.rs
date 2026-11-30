// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Shared setup for tests that call Python code.

use pyo3::prelude::*;
use std::sync::Once;

/// Starts Python once for all tests in this test program. It puts this
/// checkout's Python package first on `sys.path`, registers the module built
/// by this test program as `azure.cosmos._rust`, and imports `azure.cosmos`
/// and `azure.cosmos.aio`. Tests can call it at the same time.
pub(crate) fn prepare_python() {
    static IMPORTS: Once = Once::new();

    pyo3::prepare_freethreaded_python();
    Python::with_gil(|py| {
        // Wait for the one-time setup without holding Python's global
        // interpreter lock (GIL). The setup thread needs the GIL to import
        // modules. A test that waited while holding the GIL would block it
        // forever.
        py.allow_threads(|| {
            IMPORTS.call_once(|| {
                Python::with_gil(|py| {
                    // Load this checkout's Python package, not an older azure-cosmos
                    // that happens to be installed in the Python environment.
                    let package_dir = concat!(env!("CARGO_MANIFEST_DIR"), "/..");
                    let sys = py.import_bound("sys").expect("import sys");
                    sys.getattr("path")
                        .and_then(|path| path.call_method1("insert", (0, package_dir)))
                        .expect("put the checkout's Python package first on sys.path");
                    // Register the module built by this test program as
                    // `azure.cosmos._rust`. Otherwise the import below loads the
                    // prebuilt `_rust` file in the checkout, which may be older
                    // than the code being tested.
                    let module_under_test = pyo3::wrap_pymodule!(crate::_rust)(py);
                    sys.getattr("modules")
                        .and_then(|modules| {
                            modules.set_item("azure.cosmos._rust", module_under_test)
                        })
                        .expect("register the module under test as azure.cosmos._rust");
                    py.import_bound("azure.cosmos")
                        .expect("import azure.cosmos");
                    py.import_bound("azure.cosmos.aio")
                        .expect("import azure.cosmos.aio");
                });
            });
        });
    });
}

#[test]
fn python_sdk_uses_the_module_under_test() {
    prepare_python();
    Python::with_gil(|py| {
        let adapter = py
            .import_bound("azure.cosmos._backend.binding_adapter")
            .unwrap();
        let handle_type = adapter
            .getattr("_rust_module")
            .unwrap()
            .getattr("_DriverHandle")
            .unwrap();
        // A prebuilt copy of `_rust` would have its own `_DriverHandle` type, so
        // this check fails if one was loaded.
        assert!(handle_type.is(&py.get_type_bound::<crate::runtime::DriverHandle>()));
    });
}

/// 8 threads call `prepare_python` at the same time, and half of them already
/// hold the GIL. Then each imports a module that the credential tests use. The
/// test passes if no thread blocks forever.
#[test]
fn prepare_python_from_many_threads_does_not_deadlock() {
    use std::{sync::Barrier, thread};

    pyo3::prepare_freethreaded_python();
    let ready = Barrier::new(8);
    let modules = [
        ("azure.core.credentials", "AccessToken"),
        ("azure.cosmos._base", "create_scope_from_url"),
        (
            "azure.cosmos._auth_policy",
            "CosmosBearerTokenCredentialPolicy",
        ),
        (
            "azure.cosmos.aio._auth_policy_async",
            "AsyncCosmosBearerTokenCredentialPolicy",
        ),
    ];
    thread::scope(|scope| {
        for index in 0..8 {
            let ready = &ready;
            let (module, attribute) = modules[index % modules.len()];
            scope.spawn(move || {
                ready.wait();
                if index % 2 == 0 {
                    Python::with_gil(|_| prepare_python());
                } else {
                    prepare_python();
                }
                Python::with_gil(|py| {
                    py.import_bound(module).unwrap().getattr(attribute).unwrap();
                });
            });
        }
    });
}
