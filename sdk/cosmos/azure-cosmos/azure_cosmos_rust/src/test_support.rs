// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Shared Python and in-memory emulator setup for binding tests.

use azure_core::http::Url;
use azure_data_cosmos_driver::{
    driver::{CosmosDriver, CosmosDriverRuntimeBuilder},
    in_memory_emulator::{
        InMemoryEmulatorHttpClient, RequestObserver, VirtualAccountConfig, VirtualRegion,
    },
    models::AccountReference,
    options::{DriverOptions, DriverOptionsBuilder},
};
use pyo3::prelude::*;
use std::sync::{Arc, Once};

pub(crate) fn emulator_with_database(
    config: VirtualAccountConfig,
    database: &str,
    observer: Option<Arc<dyn RequestObserver>>,
) -> Arc<InMemoryEmulatorHttpClient> {
    let mut emulator = InMemoryEmulatorHttpClient::new(config);
    if let Some(observer) = observer {
        emulator = emulator.with_request_observer(observer);
    }
    emulator.store().create_database(database);
    Arc::new(emulator)
}

pub(crate) fn single_region_emulator(
    host: &str,
    database: &str,
    observer: Option<Arc<dyn RequestObserver>>,
) -> (Arc<InMemoryEmulatorHttpClient>, Url) {
    let url = Url::parse(&format!("https://{host}")).unwrap();
    let config =
        VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())]).unwrap();
    (emulator_with_database(config, database, observer), url)
}

pub(crate) fn account(url: Url) -> DriverOptionsBuilder {
    DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
}

pub(crate) async fn connect(
    runtime: CosmosDriverRuntimeBuilder,
    options: DriverOptionsBuilder,
) -> Arc<CosmosDriver> {
    runtime
        .build()
        .await
        .unwrap()
        .create_driver(options.build())
        .await
        .unwrap()
}

/// Starts Python once for all tests in this test program. It puts this
/// checkout's Python package first on `sys.path`, registers the module built
/// by this test program as `azure.cosmos._rust`, and imports `azure.cosmos`
/// and `azure.cosmos.aio`. Tests can call it at the same time.
pub(crate) fn prepare_python() {
    static IMPORTS: Once = Once::new();

    pyo3::Python::initialize();
    Python::attach(|py| {
        // Wait for the one-time setup without holding Python's global
        // interpreter lock (GIL). The setup thread needs the GIL to import
        // modules. A test that waited while holding the GIL would block it
        // forever.
        py.detach(|| {
            IMPORTS.call_once(|| {
                Python::attach(|py| {
                    // Load this checkout's Python package, not an older azure-cosmos
                    // that happens to be installed in the Python environment.
                    let package_dir = concat!(env!("CARGO_MANIFEST_DIR"), "/..");
                    let sys = py.import("sys").expect("import sys");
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
                    py.import("azure.cosmos").expect("import azure.cosmos");
                    py.import("azure.cosmos.aio")
                        .expect("import azure.cosmos.aio");
                });
            });
        });
    });
}

#[test]
fn python_sdk_uses_the_module_under_test() {
    prepare_python();
    Python::attach(|py| {
        let handle_type = py
            .import("azure.cosmos._rust")
            .unwrap()
            .getattr("_DriverHandle")
            .unwrap();
        // A prebuilt copy of `_rust` would have its own `_DriverHandle` type, so
        // this check fails if one was loaded.
        assert!(handle_type.is(&py.get_type::<crate::runtime::DriverHandle>()));
    });
}

/// 8 threads call `prepare_python` at the same time, and half of them already
/// hold the GIL. Then each imports a module that the credential tests use. The
/// test passes if no thread blocks forever.
#[test]
fn prepare_python_from_many_threads_does_not_deadlock() {
    use std::{sync::Barrier, thread};

    pyo3::Python::initialize();
    let ready = Barrier::new(8);
    let modules = [
        ("azure.core.credentials", "AccessToken"),
        ("azure.cosmos._base", "create_scope_from_url"),
        ("azure.core.exceptions", "HttpResponseError"),
        ("concurrent.futures", "Future"),
    ];
    thread::scope(|scope| {
        for index in 0..8 {
            let ready = &ready;
            let (module, attribute) = modules[index % modules.len()];
            scope.spawn(move || {
                ready.wait();
                if index % 2 == 0 {
                    Python::attach(|_| prepare_python());
                } else {
                    prepare_python();
                }
                Python::attach(|py| {
                    py.import(module).unwrap().getattr(attribute).unwrap();
                });
            });
        }
    });
}
