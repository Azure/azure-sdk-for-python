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
    partition_key: Option<String>,
    cross_partition: Option<String>,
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
            partition_key: header("x-ms-documentdb-partitionkey").map(str::to_owned),
            cross_partition: header("x-ms-documentdb-query-enablecrosspartition")
                .map(str::to_owned),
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
        None,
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
    // The in-memory test emulator cannot read an item by its saved _self address,
    // so only check that the request was sent to that address.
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
async fn caller_headers_are_sent_but_the_read_keeps_its_own_partition_key() {
    let (driver, requests, _) = seeded_driver().await;
    let mut settings = RequestHeadersAndOptions::default();
    for (name, value) in [
        ("x-ms-documentdb-query-enablecrosspartition", "true"),
        ("x-ms-documentdb-partitionkey", "[\"other\"]"),
    ] {
        settings
            .custom_headers
            .insert(HeaderName::from_static(name), value.to_owned().into());
    }
    read(&driver, "item-1".into(), settings).await.unwrap();
    let reads = requests.0.lock().unwrap();
    assert_eq!(
        reads
            .iter()
            .map(|r| (r.cross_partition.as_deref(), r.partition_key.as_deref()))
            .collect::<Vec<_>>(),
        [(Some("true"), Some("[\"pk-1\"]"))]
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

/// Builds a driver whose container lookup is slowed down by `lookup_delay`
/// and whose item reads always get a throttled (429/3200) response that asks
/// the client to wait 300 ms before retrying.
async fn throttled_driver_with_slow_lookup(lookup_delay: std::time::Duration) -> Arc<CosmosDriver> {
    use azure_core::http::StatusCode;
    use azure_data_cosmos_driver::fault_injection::{
        CustomResponseBuilder, FaultInjectionConditionBuilder, FaultInjectionResultBuilder,
        FaultInjectionRuleBuilder, FaultOperationType,
    };

    pyo3::prepare_freethreaded_python();
    // Each test uses its own account address so the tests do not share any
    // cached account or container state when they run at the same time.
    let url = Url::parse(&format!(
        "https://throttled-{}.emulator.local",
        lookup_delay.as_millis()
    ))
    .unwrap();
    let emulator = Arc::new(InMemoryEmulatorHttpClient::new(
        VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())]).unwrap(),
    ));
    emulator.store().create_database("db1");
    emulator
        .store()
        .create_container("db1", "coll1", PartitionKeyDefinition::from("/pk"));
    let slow_lookup = FaultInjectionRuleBuilder::new(
        "slow-container-lookup",
        FaultInjectionResultBuilder::new()
            .with_delay(lookup_delay)
            .build(),
    )
    .with_condition(
        FaultInjectionConditionBuilder::new()
            .with_operation_type(FaultOperationType::MetadataReadContainer)
            .build(),
    )
    .build();
    let throttled_read = FaultInjectionRuleBuilder::new(
        "throttled-read",
        FaultInjectionResultBuilder::new()
            .with_custom_response(
                CustomResponseBuilder::new(StatusCode::TooManyRequests)
                    .with_sub_status(3200)
                    .with_header("x-ms-retry-after-ms", "300")
                    .build(),
            )
            .build(),
    )
    .with_condition(
        FaultInjectionConditionBuilder::new()
            .with_operation_type(FaultOperationType::ReadItem)
            .build(),
    )
    .build();
    emulator
        .runtime_builder_with_fault_rules(vec![Arc::new(slow_lookup), Arc::new(throttled_read)])
        .build()
        .await
        .unwrap()
        .create_driver(
            DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
                .build(),
        )
        .await
        .unwrap()
}

/// Prepare the read before returning its future, as the Python entry points do.
fn timed_read(
    driver: Arc<CosmosDriver>,
    timeout: std::time::Duration,
) -> impl Future<Output = ItemResult> {
    timed_item_future(
        driver,
        "dbs/db1/colls/coll1",
        BindingPartitionKey::Components(PartitionKey::from("pk-1")),
        "item-1".into(),
        RequestHeadersAndOptions {
            remaining_binding_timeout: Some(timeout),
            ..Default::default()
        },
    )
    .unwrap()
}

#[tokio::test]
async fn slow_container_lookup_still_reports_throttling_at_timeout() {
    // The lookup uses 0.6 s of the 2 s timeout. The driver gets only the 1.4 s
    // left, so it stops on its own while it is still retrying the 429s, and the
    // error says the last response was 429/3200.
    let driver = throttled_driver_with_slow_lookup(std::time::Duration::from_millis(600)).await;
    let started = std::time::Instant::now();
    let result = timed_read(driver, std::time::Duration::from_secs(2))
        .await
        .expect("the driver should return its diagnostics within the caller's budget");
    let elapsed = started.elapsed();
    assert!(
        elapsed < std::time::Duration::from_millis(2100),
        "took {elapsed:?}"
    );
    Python::with_gil(|py| {
        let error = tuple_from_result(py, result).unwrap_err();
        assert!(error.is_instance_of::<PyTimeoutError>(py));
        let status: (i64, i64) = error
            .value_bound(py)
            .getattr("_cosmos_timeout_throttle_status")
            .unwrap()
            .extract()
            .unwrap();
        assert_eq!(status, (429, 3200));
    });
}

#[tokio::test]
async fn backup_limit_stops_read_when_less_than_a_second_is_left() {
    // The lookup uses 1.7 s of the 2 s timeout. The driver never waits less
    // than one second, so the binding must stop the read at the caller's deadline.
    let driver = throttled_driver_with_slow_lookup(std::time::Duration::from_millis(1700)).await;
    let read = timed_read(driver, std::time::Duration::from_secs(2));
    let guard = tokio::time::sleep(std::time::Duration::from_millis(2050));
    let result = tokio::select! {
        biased;
        result = read => result,
        _ = guard => panic!("read extended the caller's deadline"),
    };
    let error = match result {
        Err(error) => error,
        Ok(_) => panic!("the SDK's backup limit should stop the read"),
    };
    Python::with_gil(|py| {
        assert!(error.is_instance_of::<PyTimeoutError>(py));
        assert!(error
            .to_string()
            .contains("before the driver returned diagnostics"));
        assert!(error
            .value_bound(py)
            .getattr("_cosmos_timeout_throttle_status")
            .is_err());
    });
}
