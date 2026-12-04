// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

use super::*;
use crate::wire::response::tuple_from_result;
use azure_core::http::{headers::HeaderName, Method, Request, Url};
use azure_data_cosmos_driver::{
    in_memory_emulator::{
        ConsistencyLevel, InMemoryEmulatorHttpClient, RequestObserver, VirtualAccountConfig,
        VirtualRegion,
    },
    models::{AccountReference, PartitionKeyDefinition, ResponseBody},
    options::{
        BinaryEncodingOptions, ContentResponseOnWrite, DriverOptions, OperationOptionsBuilder,
        ReadConsistencyStrategy, ThroughputControlOptionsBuilder,
    },
};
use std::sync::Mutex;

#[derive(Debug)]
struct Read {
    path: String,
    condition: Option<String>,
    strategy: Option<String>,
    session_token: Option<String>,
    throughput_bucket: Option<String>,
}

#[derive(Debug, Default)]
struct Requests(Mutex<Vec<Read>>);

impl RequestObserver for Requests {
    fn on_request(&self, request: &Request) {
        if request.method() != Method::Get {
            return;
        }
        let header = |name| {
            request
                .headers()
                .get_optional_str(&HeaderName::from_static(name))
        };
        let path = request.url().path();
        if !path.contains("/docs/") {
            // Partition map refreshes may send their own ETag.
            if !path.contains("/pkranges") {
                assert!(header("if-none-match").is_none());
            }
            return;
        }
        assert_eq!(header("x-ms-documentdb-partitionkey"), Some("[\"pk-1\"]"));
        assert!(header("x-ms-consistency-level").is_none());
        self.0.lock().unwrap().push(Read {
            path: path.into(),
            condition: header("if-none-match").map(str::to_owned),
            strategy: header("x-ms-cosmos-read-consistency-strategy").map(str::to_owned),
            session_token: header("x-ms-session-token").map(str::to_owned),
            throughput_bucket: header("x-ms-cosmos-throughput-bucket").map(str::to_owned),
        });
    }
}

async fn seeded_driver() -> (Arc<CosmosDriver>, Arc<Requests>, CosmosResponse) {
    pyo3::prepare_freethreaded_python();
    let url = Url::parse("https://read.emulator.local").unwrap();
    let requests = Arc::new(Requests::default());
    let emulator = Arc::new(
        InMemoryEmulatorHttpClient::new(
            VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                .unwrap()
                .with_consistency(ConsistencyLevel::Strong),
        )
        .with_request_observer(requests.clone()),
    );
    emulator.store().create_database("db1");
    emulator
        .store()
        .create_container("db1", "coll1", PartitionKeyDefinition::from("/pk"));
    let driver = emulator
        .runtime_builder()
        .build()
        .await
        .unwrap()
        .create_driver(
            DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
                .with_partition_failover_options(
                    crate::runtime::partition_failover_options().unwrap(),
                )
                .with_operation_options(
                    OperationOptionsBuilder::new()
                        .with_binary_encoding(BinaryEncodingOptions::new().with_enabled(false))
                        .with_read_consistency_strategy(ReadConsistencyStrategy::Session)
                        .build(),
                )
                .build(),
        )
        .await
        .unwrap();
    let container = driver
        .resolve_container("db1", "coll1", Default::default())
        .await
        .unwrap();
    let created = driver
        .execute_singleton_operation(
            CosmosOperation::create_item(ItemReference::from_name(
                &container,
                PartitionKey::from("pk-1"),
                "item-1",
            ))
            .with_body(br#"{"id":"item-1","pk":"pk-1"}"#.to_vec()),
            OperationOptionsBuilder::new()
                .with_content_response_on_write(ContentResponseOnWrite::Enabled)
                .build(),
        )
        .await
        .unwrap();
    (driver, requests, created)
}

async fn read(
    driver: &Arc<CosmosDriver>,
    target: ItemTarget,
    settings: RequestHeadersAndOptions,
) -> Result<CosmosResponse, CosmosError> {
    execute_item_on_driver(
        driver.clone(),
        "db1".into(),
        "coll1".into(),
        PartitionKey::from("pk-1"),
        target,
        settings,
        false,
    )
    .await
    .unwrap()
}

#[tokio::test]
async fn conditional_read_preserves_etag_response_and_saved_resource_address() {
    let (driver, requests, created) = seeded_driver().await;
    let etag = created.headers().etag.as_ref().unwrap().to_string();
    let ResponseBody::Bytes(body) = created.body() else {
        panic!("expected created item")
    };
    let document: serde_json::Value = serde_json::from_slice(body).unwrap();
    let self_link = document["_self"].as_str().unwrap();
    for (id, condition, status) in [
        ("item-1", None, 200),
        ("item-1", Some(etag.as_str()), 304),
        ("missing", None, 404),
    ] {
        let mut settings = RequestHeadersAndOptions::default();
        if let Some(value) = condition {
            settings.custom_headers.insert(
                HeaderName::from_static("if-none-match"),
                value.to_owned().into(),
            );
        }
        let result = read(&driver, id.into(), settings).await;
        Python::with_gil(|py| {
            let response = tuple_from_result(py, result).unwrap();
            assert_eq!(
                response.get_item(0).unwrap().extract::<u16>().unwrap(),
                status
            );
            let headers = response.get_item(2).unwrap();
            assert!(headers.get_item("x-ms-request-charge").is_ok());
            let body = response.get_item(3).unwrap().extract::<Vec<u8>>().unwrap();
            match status {
                200 => {
                    assert_eq!(
                        serde_json::from_slice::<serde_json::Value>(&body).unwrap()["id"],
                        id
                    );
                    assert_eq!(
                        headers
                            .get_item("etag")
                            .unwrap()
                            .extract::<String>()
                            .unwrap(),
                        etag
                    );
                }
                304 => assert!(body.is_empty()),
                404 => assert!(!body.is_empty()),
                _ => unreachable!(),
            }
        });
    }
    // The emulator doesn't implement live-service RID reads. Check the actual GET address.
    let _ = read(
        &driver,
        ItemTarget::from_self_link(self_link).unwrap(),
        Default::default(),
    )
    .await;
    let reads = requests.0.lock().unwrap();
    assert_eq!(
        reads
            .iter()
            .map(|r| (r.path.as_str(), r.condition.as_deref()))
            .collect::<Vec<_>>(),
        [
            ("/dbs/db1/colls/coll1/docs/item-1", None),
            ("/dbs/db1/colls/coll1/docs/item-1", Some(etag.as_str())),
            ("/dbs/db1/colls/coll1/docs/missing", None),
            (format!("/{}", self_link.trim_matches('/')).as_str(), None),
        ]
    );
}

#[tokio::test]
async fn throughput_bucket_is_sent_only_on_the_configured_read() {
    let (driver, requests, _) = seeded_driver().await;
    for bucket in [Some(3), None] {
        let settings = RequestHeadersAndOptions {
            throughput_control: bucket.map(|value| {
                ThroughputControlOptionsBuilder::new()
                    .with_throughput_bucket(value)
                    .build()
            }),
            ..Default::default()
        };
        read(&driver, "item-1".into(), settings).await.unwrap();
    }
    let reads = requests.0.lock().unwrap();
    assert_eq!(
        reads
            .iter()
            .map(|r| r.throughput_bucket.as_deref())
            .collect::<Vec<_>>(),
        [Some("3"), None]
    );
}

#[tokio::test]
async fn per_read_strategy_controls_session_token_without_changing_client_default() {
    let (driver, requests, _) = seeded_driver().await;
    for strategy in [
        Some("Eventual"),
        Some("LatestCommitted"),
        Some("GlobalStrong"),
        Some("Session"),
        Some("Default"),
        None,
    ] {
        let settings = RequestHeadersAndOptions {
            read_consistency_strategy: strategy
                .map(crate::runtime::read_consistency_from_str)
                .transpose()
                .unwrap(),
            ..Default::default()
        };
        read(&driver, "item-1".into(), settings).await.unwrap();
    }
    let reads = requests.0.lock().unwrap();
    assert_eq!(
        reads
            .iter()
            .map(|r| (r.strategy.as_deref(), r.session_token.is_some()))
            .collect::<Vec<_>>(),
        [
            (Some("Eventual"), false),
            (Some("LatestCommitted"), false),
            (Some("GlobalStrong"), false),
            (Some("Session"), true),
            (None, false),
            (Some("Session"), true),
        ]
    );
}
