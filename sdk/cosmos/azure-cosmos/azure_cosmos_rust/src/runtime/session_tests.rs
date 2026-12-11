// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

use super::*;
use azure_core::http::{Method, Request};
use azure_data_cosmos_driver::{
    in_memory_emulator::{
        InMemoryEmulatorHttpClient, RequestObserver, VirtualAccountConfig, VirtualRegion,
    },
    models::{CosmosOperation, ItemReference, PartitionKey, PartitionKeyDefinition},
};
use std::sync::Mutex;

#[derive(Debug, Default)]
struct ReadTokens(Mutex<Vec<Option<String>>>);

impl RequestObserver for ReadTokens {
    fn on_request(&self, request: &Request) {
        if request.method() == Method::Get && request.url().path().contains("/docs/") {
            let token = request
                .headers()
                .get_optional_str(&HeaderName::from_static("x-ms-session-token"));
            self.0.lock().unwrap().push(token.map(str::to_owned));
        }
    }
}

#[test]
fn matching_clients_share_runtime_but_not_session_tokens() {
    pyo3::prepare_freethreaded_python();
    let url = Url::parse("https://session-isolation.emulator.local").unwrap();
    let tokens = Arc::new(ReadTokens::default());
    let emulator = Arc::new(
        InMemoryEmulatorHttpClient::new(
            VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())]).unwrap(),
        )
        .with_request_observer(tokens.clone()),
    );
    emulator.store().create_database("db");
    emulator
        .store()
        .create_container("db", "coll", PartitionKeyDefinition::from("/pk"));
    let executor = runtime_context().tokio_rt;
    let runtime = executor
        .block_on(emulator.runtime_builder().build())
        .unwrap();
    let (a, b) = Python::with_gil(|py| {
        let runtime = Py::new(py, RuntimeHandle::new(runtime)).unwrap();
        let config = py
            .import_bound("types")
            .unwrap()
            .getattr("SimpleNamespace")
            .unwrap()
            .call0()
            .unwrap();
        config
            .setattr("read_consistency_strategy", "Session")
            .unwrap();
        let acquire = || {
            acquire_driver_handle(
                py,
                url.as_str(),
                Some("ZW11bGF0b3Ita2V5"),
                Some(&config),
                None,
                Some(runtime.borrow(py)),
            )
            .unwrap()
        };
        (acquire(), acquire())
    });

    executor.block_on(async {
        let container = a
            .driver
            .resolve_container("db", "coll", Default::default())
            .await
            .unwrap();
        let item = ItemReference::from_name(&container, PartitionKey::from("pk"), "item");
        a.driver
            .execute_singleton_operation(
                CosmosOperation::create_item(item)
                    .with_body(br#"{"id":"item","pk":"pk"}"#.to_vec()),
                Default::default(),
            )
            .await
            .unwrap();

        for handle in [&a, &b, &b] {
            let container = handle
                .driver
                .resolve_container("db", "coll", Default::default())
                .await
                .unwrap();
            let item = ItemReference::from_name(&container, PartitionKey::from("pk"), "item");
            handle
                .driver
                .execute_singleton_operation(CosmosOperation::read_item(item), Default::default())
                .await
                .unwrap();
        }
    });

    let tokens = tokens.0.lock().unwrap();
    assert_eq!(tokens.len(), 3);
    assert!(tokens[0].is_some(), "writer must replay its session token");
    assert!(tokens[1].is_none(), "new client inherited writer's token");
    assert!(tokens[2].is_some(), "new client must replay its own token");
}
