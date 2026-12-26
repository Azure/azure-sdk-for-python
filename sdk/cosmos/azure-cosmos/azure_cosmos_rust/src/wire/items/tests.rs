// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

use super::*;
use crate::test_support::{account, connect, emulator_with_database, single_region_emulator};
use crate::wire::response::tuple_from_result;
use azure_core::http::{
    headers::{HeaderName, HeaderValue},
    Method, Request, Url,
};
use azure_data_cosmos_driver::{
    driver::CosmosDriverRuntime,
    in_memory_emulator::{
        ConsistencyLevel, ContainerConfig, InMemoryEmulatorHttpClient, RequestObserver,
        VirtualAccountConfig, VirtualRegion, WriteMode,
    },
    models::{FeedRange, PartitionKeyDefinition, PartitionKeyVersion, ResponseBody},
    options::{
        BinaryEncodingOptions, ContentResponseOnWrite, OperationOptionsBuilder,
        ReadConsistencyStrategy, Region, ThrottlingRetryOptionsBuilder,
        ThroughputControlOptionsBuilder,
    },
};
use pyo3::exceptions::PyTimeoutError;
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
    let (driver, requests, created, ..) = seeded_driver_with_emulator().await;
    (driver, requests, created)
}

async fn seeded_driver_with_emulator() -> (
    Arc<CosmosDriver>,
    Arc<Requests>,
    CosmosResponse,
    Arc<InMemoryEmulatorHttpClient>,
    Arc<CosmosDriverRuntime>,
) {
    pyo3::Python::initialize();
    let url = Url::parse("https://read.emulator.local").unwrap();
    let requests = Arc::new(Requests::default());
    let emulator = emulator_with_database(
        VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
            .unwrap()
            .with_consistency(ConsistencyLevel::Strong),
        "db1",
        Some(requests.clone()),
    );
    emulator
        .store()
        .create_container("db1", "coll1", PartitionKeyDefinition::from("/pk"));

    let runtime = emulator.runtime_builder().build().await.unwrap();
    let driver = runtime
        .create_driver(
            account(url)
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
    (driver, requests, created, emulator, runtime)
}

async fn read(
    driver: &Arc<CosmosDriver>,
    target: ItemTarget,
    settings: RequestHeadersAndOptions,
) -> Result<CosmosResponse, CosmosError> {
    execute_item_on_driver(
        driver.clone(),
        ItemCall {
            container_link: "dbs/db1/colls/coll1",
            partition_key: BindingPartitionKey::Components(PartitionKey::from("pk-1")),
            request_settings: settings,
            target,
            body_bytes: Vec::new(),
            operation_name: "read_item",
            honor_content_response: false,
            #[cfg(feature = "test-probes")]
            include_fault_diagnostics: false,
            build_op: |item, _| CosmosOperation::read_item(item),
        },
        None,
    )
    .unwrap()
    .await
    .unwrap()
}

/// Runs `operation` until `timeout` passes, then raises Python `TimeoutError`,
/// as the SDK's own time limit does.
async fn with_operation_timeout<T>(
    timeout: std::time::Duration,
    operation: impl Future<Output = T>,
) -> PyResult<T> {
    with_deadline(Some(tokio::time::Instant::now() + timeout), operation)
        .await
        .map_err(|_| PyTimeoutError::new_err("The operation timed out."))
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
        let mut settings = RequestHeadersAndOptions::for_tests();
        if let Some(value) = condition {
            settings.custom_headers.insert(
                HeaderName::from_static("if-none-match"),
                value.to_owned().into(),
            );
        }
        let result = read(&driver, id.into(), settings).await;
        Python::attach(|py| {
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
        RequestHeadersAndOptions::for_tests(),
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
            ..RequestHeadersAndOptions::for_tests()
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
    let mut settings = RequestHeadersAndOptions::for_tests();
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
async fn a_reader_does_not_send_the_old_session_after_another_driver_refreshes_the_container() {
    let (reader, requests, _, emulator, runtime) = seeded_driver_with_emulator().await;
    let read_item = || {
        read(
            &reader,
            "item-1".into(),
            RequestHeadersAndOptions::for_tests(),
        )
    };
    read_item().await.unwrap();
    let writer = runtime
        .create_driver(account(Url::parse("https://read.emulator.local").unwrap()).build())
        .await
        .unwrap();
    let old = writer
        .resolve_container("db1", "coll1", Default::default())
        .await
        .unwrap();
    emulator
        .store()
        .create_container("db1", "coll1", PartitionKeyDefinition::from("/newpk"));
    let replacement = writer
        .refresh_container_if_recreated(&old, Default::default())
        .await
        .unwrap()
        .unwrap();
    writer
        .execute_singleton_operation(
            CosmosOperation::create_item(ItemReference::from_name(
                &replacement,
                PartitionKey::from("pk-1"),
                "item-1",
            ))
            .with_body(br#"{"id":"item-1","newpk":"pk-1"}"#.to_vec()),
            Default::default(),
        )
        .await
        .unwrap();
    read_item().await.unwrap();
    let reads = requests.0.lock().unwrap();
    assert_eq!(reads.len(), 2);
    assert!(reads[0].session_token.is_some());
    assert!(reads[1].session_token.is_none());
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
            ..RequestHeadersAndOptions::for_tests()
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

#[derive(Debug, Default)]
struct ReplacementPaths(Mutex<Vec<String>>);

#[tokio::test(start_paused = true)]
async fn transport_failure_marks_only_definitely_unsent_requests() {
    use azure_data_cosmos_driver::fault_injection::{
        FaultInjectionConditionBuilder, FaultInjectionErrorType, FaultInjectionResultBuilder,
        FaultInjectionRuleBuilder, FaultOperationType,
    };

    pyo3::Python::initialize();
    for (fault_type, not_sent) in [
        (FaultInjectionErrorType::ConnectionError, true),
        (FaultInjectionErrorType::ResponseTimeout, false),
    ] {
        let (emulator, url) = single_region_emulator("item-transport.emulator.local", "db", None);
        emulator
            .store()
            .create_container("db", "c", PartitionKeyDefinition::from("/pk"));
        let fault = Arc::new(
            FaultInjectionRuleBuilder::new(
                "item transport failure",
                FaultInjectionResultBuilder::new()
                    .with_error(fault_type)
                    .with_probability(1.0)
                    .build(),
            )
            .with_condition(
                FaultInjectionConditionBuilder::new()
                    .with_operation_type(FaultOperationType::CreateItem)
                    .build(),
            )
            .build(),
        );

        let driver = connect(
            emulator.runtime_builder_with_fault_rules(vec![fault.clone()]),
            account(url),
        )
        .await;
        let result = execute_item_on_driver(
            driver,
            ItemCall {
                container_link: "dbs/db/colls/c",
                partition_key: BindingPartitionKey::Extract,
                request_settings: RequestHeadersAndOptions::for_tests(),
                target: "item".into(),
                body_bytes: br#"{"id":"item","pk":"A"}"#.to_vec(),
                operation_name: "create_item",
                honor_content_response: true,
                #[cfg(feature = "test-probes")]
                include_fault_diagnostics: false,
                build_op: |item, body| CosmosOperation::create_item(item).with_body(body),
            },
            None,
        )
        .unwrap()
        .await
        .unwrap();
        assert!(fault.hit_count() > 0);
        Python::attach(|py| {
            let error = tuple_from_result(py, result).unwrap_err();
            assert!(error.is_instance_of::<crate::wire::_DriverTransportError>(py));
            let marked = error
                .value(py)
                .getattr("_cosmos_request_not_sent")
                .map(|value| value.is_truthy().unwrap())
                .unwrap_or(false);
            assert_eq!(marked, not_sent, "{fault_type:?}");
        });
    }
}

#[tokio::test(start_paused = true)]
async fn create_that_times_out_before_reaching_the_service_can_be_retried() {
    use azure_data_cosmos_driver::fault_injection::{
        FaultInjectionConditionBuilder, FaultInjectionResultBuilder, FaultInjectionRuleBuilder,
        FaultOperationType,
    };

    pyo3::Python::initialize();
    let (emulator, url) = single_region_emulator("create-timeout.emulator.local", "db", None);
    emulator
        .store()
        .create_container("db", "c", PartitionKeyDefinition::from("/pk"));
    // Hold the create for 5 seconds before it is passed to the service.
    let delay = Arc::new(
        FaultInjectionRuleBuilder::new(
            "hold create",
            FaultInjectionResultBuilder::new()
                .with_delay(std::time::Duration::from_secs(5))
                .build(),
        )
        .with_condition(
            FaultInjectionConditionBuilder::new()
                .with_operation_type(FaultOperationType::CreateItem)
                .build(),
        )
        .build(),
    );
    let driver = connect(
        emulator.runtime_builder_with_fault_rules(vec![delay.clone()]),
        account(url),
    )
    .await;
    let run = |op: &'static str| {
        let driver = driver.clone();
        async move {
            execute_item_on_driver(
                driver,
                ItemCall {
                    container_link: "dbs/db/colls/c",
                    partition_key: BindingPartitionKey::Components(PartitionKey::from("A")),
                    request_settings: RequestHeadersAndOptions::for_tests(),
                    target: "item".into(),
                    body_bytes: br#"{"id":"item","pk":"A"}"#.to_vec(),
                    operation_name: "test_item",
                    honor_content_response: false,
                    #[cfg(feature = "test-probes")]
                    include_fault_diagnostics: false,
                    build_op: move |item, body| match op {
                        "create" => CosmosOperation::create_item(item).with_body(body),
                        _ => CosmosOperation::read_item(item),
                    },
                },
                None,
            )
            .unwrap()
            .await
            .unwrap()
        }
    };
    let status = |result: Result<CosmosResponse, CosmosError>| match result {
        Ok(response) => u16::from(response.status().status_code()),
        Err(error) => u16::from(error.status().status_code()),
    };

    let timed_out = with_operation_timeout(std::time::Duration::from_secs(1), run("create")).await;
    Python::attach(|py| {
        assert!(timed_out
            .unwrap_err()
            .is_instance_of::<pyo3::exceptions::PyTimeoutError>(py));
    });
    assert_eq!(delay.hit_count(), 1);
    // The create never reached the service, so the item does not exist.
    assert_eq!(status(run("read").await), 404);

    delay.disable();
    assert_eq!(status(run("create").await), 201);
    assert_eq!(status(run("read").await), 200);
    // A second create with the same id is a conflict, so the first one was stored.
    assert_eq!(status(run("create").await), 409);
}

impl RequestObserver for ReplacementPaths {
    fn on_request(&self, request: &Request) {
        if request.method() == Method::Put && request.url().path().contains("/docs/") {
            self.0.lock().unwrap().push(request.url().path().to_owned());
        }
    }
}

#[tokio::test]
async fn all_six_item_operations_run_and_keep_lookup_errors_separate() {
    pyo3::Python::initialize();
    let replacements = Arc::new(ReplacementPaths::default());
    let (emulator, url) = single_region_emulator(
        "single-call.emulator.local",
        "db",
        Some(replacements.clone()),
    );
    emulator.store().create_container_with_config(
        "db",
        "c",
        PartitionKeyDefinition::new(vec!["/pk".into()]),
        ContainerConfig::new()
            .with_partition_count(1)
            .build()
            .unwrap(),
    );

    let driver = connect(
        emulator.runtime_builder(),
        account(url).with_operation_options(
            OperationOptionsBuilder::new()
                .with_binary_encoding(BinaryEncodingOptions::new().with_enabled(false))
                .build(),
        ),
    )
    .await;
    for (build, body) in [
        (
            CosmosOperation::create_item as fn(ItemReference) -> CosmosOperation,
            br#"{"id":"item","pk":"A","n":0}"#.as_slice(),
        ),
        (
            CosmosOperation::upsert_item,
            br#"{"id":"item","pk":"A","n":0,"obsolete":true}"#.as_slice(),
        ),
        (
            CosmosOperation::replace_item,
            br#"{"id":"item","pk":"A","n":0}"#.as_slice(),
        ),
    ] {
        let result = execute_item_on_driver(
            driver.clone(),
            ItemCall {
                container_link: "dbs/db/colls/c",
                partition_key: BindingPartitionKey::Extract,
                request_settings: RequestHeadersAndOptions::for_tests(),
                target: "item".into(),
                body_bytes: body.to_vec(),
                operation_name: "test_item",
                honor_content_response: true,
                #[cfg(feature = "test-probes")]
                include_fault_diagnostics: false,
                build_op: |item, body| build(item).with_body(body),
            },
            None,
        )
        .unwrap()
        .await
        .unwrap()
        .unwrap();
        assert!(result.status().is_success());
    }
    execute_item_on_driver(
        driver.clone(),
        ItemCall {
            container_link: "dbs/db/colls/c",
            partition_key: BindingPartitionKey::Components(PartitionKey::from("A")),
            request_settings: RequestHeadersAndOptions::for_tests(),
            target: "item".into(),
            body_bytes: br#"{"operations":[{"op":"incr","path":"/n","value":1}]}"#.to_vec(),
            operation_name: "patch_item",
            honor_content_response: true,
            #[cfg(feature = "test-probes")]
            include_fault_diagnostics: false,
            build_op: |item, body| CosmosOperation::patch_item(item).with_body(body),
        },
        None,
    )
    .unwrap()
    .await
    .unwrap()
    .unwrap();
    let read = execute_item_on_driver(
        driver.clone(),
        ItemCall {
            container_link: "dbs/db/colls/c",
            partition_key: BindingPartitionKey::Components(PartitionKey::from("A")),
            request_settings: RequestHeadersAndOptions::for_tests(),
            target: "item".into(),
            body_bytes: Vec::new(),
            operation_name: "read_item",
            honor_content_response: false,
            #[cfg(feature = "test-probes")]
            include_fault_diagnostics: false,
            build_op: |item, _| CosmosOperation::read_item(item),
        },
        None,
    )
    .unwrap()
    .await
    .unwrap()
    .unwrap();
    let ResponseBody::Bytes(body) = read.body() else {
        panic!("Expected JSON body");
    };
    let document: serde_json::Value = serde_json::from_slice(body).unwrap();
    assert_eq!(document["n"], 1);
    assert!(document.get("obsolete").is_none());
    let self_link = document["_self"].as_str().unwrap();

    let etag = read.headers().etag.as_ref().unwrap().to_string();
    let mut guarded = RequestHeadersAndOptions::for_tests();
    guarded.custom_headers.insert(
        HeaderName::from_static("if-match"),
        HeaderValue::from(etag.clone()),
    );
    guarded.content_response_on_write = Some(ContentResponseOnWrite::Disabled);
    let replaced = execute_item_on_driver(
        driver.clone(),
        ItemCall {
            container_link: "dbs/unused-database/colls/unused-container",
            partition_key: BindingPartitionKey::Extract,
            request_settings: guarded,
            target: ItemTarget::from_self_link("dbs/db/colls/c/docs/item/").unwrap(),
            body_bytes: br#"{"id":"item","pk":"A","n":2}"#.to_vec(),
            operation_name: "replace_item",
            honor_content_response: true,
            #[cfg(feature = "test-probes")]
            include_fault_diagnostics: false,
            build_op: |item, body| CosmosOperation::replace_item(item).with_body(body),
        },
        None,
    )
    .unwrap()
    .await
    .unwrap()
    .unwrap();
    assert!(replaced.status().is_success());
    assert!(matches!(replaced.body(), ResponseBody::NoPayload));
    assert!(replaced.headers().request_charge.is_some());
    assert_ne!(replaced.headers().etag.as_ref().unwrap().to_string(), etag);

    let mut stale = RequestHeadersAndOptions::for_tests();
    stale
        .custom_headers
        .insert(HeaderName::from_static("if-match"), HeaderValue::from(etag));
    let rejected = execute_item_on_driver(
        driver.clone(),
        ItemCall {
            container_link: "dbs/db/colls/c",
            partition_key: BindingPartitionKey::Extract,
            request_settings: stale,
            target: "item".into(),
            body_bytes: br#"{"id":"item","pk":"A","n":3}"#.to_vec(),
            operation_name: "replace_item",
            honor_content_response: true,
            #[cfg(feature = "test-probes")]
            include_fault_diagnostics: false,
            build_op: |item, body| CosmosOperation::replace_item(item).with_body(body),
        },
        None,
    )
    .unwrap()
    .await
    .unwrap()
    .unwrap_err();
    assert_eq!(u16::from(rejected.status().status_code()), 412);
    assert!(rejected.response().is_some());

    // The explicit key is used as given, so the emulator rejects a body with a different key.
    let mismatched_key = execute_item_on_driver(
        driver.clone(),
        ItemCall {
            container_link: "dbs/db/colls/c",
            partition_key: BindingPartitionKey::Components(PartitionKey::from("B")),
            request_settings: RequestHeadersAndOptions::for_tests(),
            target: "other".into(),
            body_bytes: br#"{"id":"other","pk":"A"}"#.to_vec(),
            operation_name: "create_item",
            honor_content_response: true,
            #[cfg(feature = "test-probes")]
            include_fault_diagnostics: false,
            build_op: |item: ItemReference, body| {
                assert_eq!(item.partition_key(), &PartitionKey::from("B"));
                CosmosOperation::create_item(item).with_body(body)
            },
        },
        None,
    )
    .unwrap()
    .await
    .unwrap()
    .unwrap_err();
    assert_eq!(u16::from(mismatched_key.status().status_code()), 400);
    assert!(mismatched_key.response().is_some());

    let mut timed = RequestHeadersAndOptions::for_tests();
    let budget = std::time::Duration::from_millis(1);
    timed.remaining_timeout = Some(budget);
    let deadline = tokio::time::Instant::now() + budget;
    let pending = execute_item_on_driver(
        driver.clone(),
        ItemCall {
            container_link: "dbs/db/colls/c",
            partition_key: BindingPartitionKey::Extract,
            request_settings: timed,
            target: "expired".into(),
            body_bytes: br#"{"id":"expired","pk":"A"}"#.to_vec(),
            operation_name: "test_item",
            honor_content_response: true,
            #[cfg(feature = "test-probes")]
            include_fault_diagnostics: false,
            build_op: |_, _| panic!("Expired preparation must not construct an item"),
        },
        Some(deadline),
    )
    .unwrap();
    tokio::time::sleep(std::time::Duration::from_millis(5)).await;
    let expired = pending.await.unwrap_err();
    Python::attach(|py| assert!(expired.is_instance_of::<PyTimeoutError>(py)));

    execute_item_on_driver(
        driver.clone(),
        ItemCall {
            container_link: "dbs/db/colls/c",
            partition_key: BindingPartitionKey::Components(PartitionKey::from("A")),
            request_settings: RequestHeadersAndOptions::for_tests(),
            target: "item".into(),
            body_bytes: Vec::new(),
            operation_name: "delete_item",
            honor_content_response: false,
            #[cfg(feature = "test-probes")]
            include_fault_diagnostics: false,
            build_op: |item, _| CosmosOperation::delete_item(item),
        },
        None,
    )
    .unwrap()
    .await
    .unwrap()
    .unwrap();
    let missing_item = execute_item_on_driver(
        driver.clone(),
        ItemCall {
            container_link: "dbs/db/colls/c",
            partition_key: BindingPartitionKey::Components(PartitionKey::from("A")),
            request_settings: RequestHeadersAndOptions::for_tests(),
            target: "item".into(),
            body_bytes: Vec::new(),
            operation_name: "read_item",
            honor_content_response: false,
            #[cfg(feature = "test-probes")]
            include_fault_diagnostics: false,
            build_op: |item, _| CosmosOperation::read_item(item),
        },
        None,
    )
    .unwrap()
    .await
    .unwrap()
    .unwrap_err();
    assert_eq!(u16::from(missing_item.status().status_code()), 404);
    execute_item_on_driver(
        driver.clone(),
        ItemCall {
            container_link: "dbs/db/colls/c",
            partition_key: BindingPartitionKey::Extract,
            request_settings: RequestHeadersAndOptions::for_tests(),
            target: "item".into(),
            body_bytes: br#"{"id":"item","pk":"A","n":7}"#.to_vec(),
            operation_name: "create_item",
            honor_content_response: true,
            #[cfg(feature = "test-probes")]
            include_fault_diagnostics: false,
            build_op: |item, body| CosmosOperation::create_item(item).with_body(body),
        },
        None,
    )
    .unwrap()
    .await
    .unwrap()
    .unwrap();
    replacements.0.lock().unwrap().clear();
    let stale_target = execute_item_on_driver(
        driver.clone(),
        ItemCall {
            container_link: "dbs/unused-database/colls/unused-container",
            partition_key: BindingPartitionKey::Extract,
            request_settings: RequestHeadersAndOptions::for_tests(),
            target: ItemTarget::from_self_link(self_link).unwrap(),
            body_bytes: br#"{"id":"item","pk":"A","n":8}"#.to_vec(),
            operation_name: "replace_item",
            honor_content_response: true,
            #[cfg(feature = "test-probes")]
            include_fault_diagnostics: false,
            build_op: |item, body| CosmosOperation::replace_item(item).with_body(body),
        },
        None,
    )
    .unwrap()
    .await
    .unwrap()
    .unwrap_err();
    // The old item's link must not reach a new item that reuses the same id.
    assert_eq!(u16::from(stale_target.status().status_code()), 404);
    assert_eq!(
        *replacements.0.lock().unwrap(),
        vec![format!("/{}", self_link.trim_matches('/'))],
    );
    let recreated = execute_item_on_driver(
        driver.clone(),
        ItemCall {
            container_link: "dbs/db/colls/c",
            partition_key: BindingPartitionKey::Components(PartitionKey::from("A")),
            request_settings: RequestHeadersAndOptions::for_tests(),
            target: "item".into(),
            body_bytes: Vec::new(),
            operation_name: "read_item",
            honor_content_response: false,
            #[cfg(feature = "test-probes")]
            include_fault_diagnostics: false,
            build_op: |item, _| CosmosOperation::read_item(item),
        },
        None,
    )
    .unwrap()
    .await
    .unwrap()
    .unwrap();
    let ResponseBody::Bytes(recreated_body) = recreated.body() else {
        panic!("Expected recreated document");
    };
    assert_eq!(
        serde_json::from_slice::<serde_json::Value>(recreated_body).unwrap()["n"],
        7
    );

    let missing_container = execute_item_on_driver(
        driver.clone(),
        ItemCall {
            container_link: "dbs/db/colls/missing",
            partition_key: BindingPartitionKey::Extract,
            request_settings: RequestHeadersAndOptions::for_tests(),
            target: "item".into(),
            body_bytes: br#"{"id":"item","pk":"A"}"#.to_vec(),
            operation_name: "test_item",
            honor_content_response: true,
            #[cfg(feature = "test-probes")]
            include_fault_diagnostics: false,
            build_op: |_, _| panic!("Metadata failure must not construct or execute an item"),
        },
        None,
    )
    .unwrap()
    .await
    .unwrap_err();
    Python::attach(|py| {
        assert!(missing_container.is_instance_of::<super::super::errors::_DriverResponseError>(py));
        let response = missing_container
            .value(py)
            .getattr("args")
            .unwrap()
            .get_item(0)
            .unwrap();
        assert_eq!(response.get_item(0).unwrap().extract::<u16>().unwrap(), 404);
    });
}

/// Creates an item in "db/orders". The key is read from the body.
async fn create_order(
    driver: &Arc<CosmosDriver>,
    id: &str,
    body: Vec<u8>,
    settings: RequestHeadersAndOptions,
) -> Result<CosmosResponse, CosmosError> {
    execute_item_on_driver(
        driver.clone(),
        ItemCall {
            container_link: "dbs/db/colls/orders",
            partition_key: BindingPartitionKey::Extract,
            request_settings: settings,
            target: id.into(),
            body_bytes: body,
            operation_name: "create_item",
            honor_content_response: true,
            #[cfg(feature = "test-probes")]
            include_fault_diagnostics: false,
            build_op: |item, body| CosmosOperation::create_item(item).with_body(body),
        },
        None,
    )
    .unwrap()
    .await
    .unwrap()
}

/// Reads an item from "db/orders".
async fn read_order(
    driver: &Arc<CosmosDriver>,
    key: &str,
    id: &str,
    settings: RequestHeadersAndOptions,
) -> Result<CosmosResponse, CosmosError> {
    execute_item_on_driver(
        driver.clone(),
        ItemCall {
            container_link: "dbs/db/colls/orders",
            partition_key: BindingPartitionKey::Components(PartitionKey::from(key.to_owned())),
            request_settings: settings,
            target: id.into(),
            body_bytes: Vec::new(),
            operation_name: "read_item",
            honor_content_response: false,
            #[cfg(feature = "test-probes")]
            include_fault_diagnostics: false,
            build_op: |item, _| CosmosOperation::read_item(item),
        },
        None,
    )
    .unwrap()
    .await
    .unwrap()
}

fn status_of(result: &Result<CosmosResponse, CosmosError>) -> u16 {
    match result {
        Ok(response) => u16::from(response.status().status_code()),
        Err(error) => u16::from(error.status().status_code()),
    }
}

fn body_json(response: &CosmosResponse) -> serde_json::Value {
    let ResponseBody::Bytes(body) = response.body() else {
        panic!("expected a JSON body");
    };
    serde_json::from_slice(body).unwrap()
}

fn header_of(request: &Request, name: &'static str) -> Option<String> {
    request
        .headers()
        .get_optional_str(&HeaderName::from_static(name))
        .map(str::to_owned)
}

#[derive(Debug, Default)]
struct CreateSessionRequests {
    partition_map_reads: Mutex<usize>,
    item_tokens: Mutex<Vec<Option<String>>>,
}

impl RequestObserver for CreateSessionRequests {
    fn on_request(&self, request: &Request) {
        if request.url().path().contains("/pkranges") {
            *self.partition_map_reads.lock().unwrap() += 1;
        }
        if request.url().path().contains("/docs") {
            self.item_tokens
                .lock()
                .unwrap()
                .push(header_of(request, "x-ms-session-token"));
        }
    }
}

#[tokio::test]
async fn create_uses_driver_topology_mode_and_cached_session_policy() {
    use azure_data_cosmos_driver::options::{PartitionFailoverOptions, PartitionTopologyCacheMode};

    pyo3::Python::initialize();
    let mode = PartitionFailoverOptions::builder()
        .build()
        .unwrap()
        .partition_topology_cache_mode();
    for write_mode in [WriteMode::Single, WriteMode::Multi] {
        let url = Url::parse("https://create-session.emulator.local").unwrap();
        let observed = Arc::new(CreateSessionRequests::default());
        let config = VirtualAccountConfig::new(vec![
            VirtualRegion::new("East US", url.clone()),
            VirtualRegion::new(
                "West US",
                Url::parse("https://create-session-west.emulator.local").unwrap(),
            ),
        ])
        .unwrap()
        .with_write_mode(write_mode)
        .with_consistency(ConsistencyLevel::Session);
        let emulator = emulator_with_database(config, "db", Some(observed.clone()));
        emulator.store().create_container(
            "db",
            "orders",
            PartitionKeyDefinition::from("/customerId"),
        );
        let driver = connect(
            emulator.runtime_builder(),
            account(url).with_partition_failover_options(
                crate::runtime::partition_failover_options().unwrap(),
            ),
        )
        .await;
        driver
            .resolve_container("db", "orders", Default::default())
            .await
            .unwrap();
        assert_eq!(
            *observed.partition_map_reads.lock().unwrap() > 0,
            mode == PartitionTopologyCacheMode::Eager
        );

        let mut saved_token = None;
        for (index, id) in ["first", "cached", "explicit"].into_iter().enumerate() {
            let mut settings = RequestHeadersAndOptions::for_tests();
            if index == 2 {
                settings.session_token = saved_token.clone();
            }
            let body = serde_json::to_vec(&serde_json::json!({
                "id": id, "customerId": "customer-17"
            }))
            .unwrap();
            let created = create_order(&driver, id, body, settings).await.unwrap();
            if index == 0 {
                saved_token = Some(
                    created
                        .headers()
                        .session_token
                        .as_ref()
                        .unwrap()
                        .to_string(),
                );
            }
        }
        read_order(
            &driver,
            "customer-17",
            "first",
            RequestHeadersAndOptions::for_tests(),
        )
        .await
        .unwrap();
        let tokens = observed.item_tokens.lock().unwrap();
        assert_eq!(tokens.len(), 4);
        assert!(tokens[0].is_none());
        // For creates, both cached and explicit tokens apply only to multi-region writes.
        assert_eq!(tokens[1].is_some(), write_mode == WriteMode::Multi);
        match write_mode {
            WriteMode::Single => assert!(tokens[2].is_none()),
            WriteMode::Multi => assert_eq!(tokens[2], saved_token),
        }
        assert!(
            tokens[3].is_some(),
            "the driver still sends its saved token on reads"
        );
    }
}

#[tokio::test]
async fn create_v1_keys_match_long_and_unicode_routing_vectors() {
    pyo3::Python::initialize();
    let (emulator, url) = single_region_emulator("create-v1.emulator.local", "db", None);
    let definition =
        PartitionKeyDefinition::from("/customerId").with_version(PartitionKeyVersion::V1);
    emulator.store().create_container_with_config(
        "db",
        "orders",
        definition.clone(),
        ContainerConfig::new()
            .with_partition_count(4)
            .build()
            .unwrap(),
    );
    let driver = connect(
        emulator.runtime_builder(),
        account(url)
            .with_partition_failover_options(crate::runtime::partition_failover_options().unwrap())
            .with_operation_options(
                OperationOptionsBuilder::new()
                    .with_binary_encoding(BinaryEncodingOptions::new().with_enabled(false))
                    .build(),
            ),
    )
    .await;
    // Known V1 hash values for a long key and for a key with non-ASCII text.
    for (index, (key, expected)) in [
        (
            "a".repeat(1024),
            format!("05C1EB5921F70608{}00", "62".repeat(100)),
        ),
        (
            "caf\u{e9} \u{6771}\u{4eac} \u{1f680}".to_owned(),
            "05C1DF0501C73008646267C4AA21E79EB2E5BBAD21F1A09B8100".to_owned(),
        ),
    ]
    .into_iter()
    .enumerate()
    {
        let id = format!("order-{index}");
        let body = serde_json::to_vec(&serde_json::json!({
            "id": id, "customerId": key
        }))
        .unwrap();
        let created = execute_item_on_driver(
            driver.clone(),
            ItemCall {
                container_link: "dbs/db/colls/orders",
                partition_key: BindingPartitionKey::Extract,
                request_settings: RequestHeadersAndOptions::for_tests(),
                target: id.clone().into(),
                body_bytes: body,
                operation_name: "create_item",
                honor_content_response: true,
                #[cfg(feature = "test-probes")]
                include_fault_diagnostics: false,
                build_op: |item: ItemReference, body| {
                    let range = FeedRange::for_partition(item.partition_key().clone(), &definition);
                    assert_eq!(range.min_inclusive().to_hex(), expected);
                    CosmosOperation::create_item(item).with_body(body)
                },
            },
            None,
        )
        .unwrap()
        .await
        .unwrap()
        .unwrap();
        assert_eq!(u16::from(created.status().status_code()), 201);
        let read = read_order(&driver, &key, &id, RequestHeadersAndOptions::for_tests())
            .await
            .unwrap();
        assert_eq!(body_json(&read)["customerId"], key);
    }
}

#[tokio::test]
async fn create_quoted_key_paths_preserve_partition_key_headers() {
    #[derive(Debug, Default)]
    struct Keys(Mutex<Vec<String>>);
    impl RequestObserver for Keys {
        fn on_request(&self, request: &Request) {
            if request.method() == Method::Post
                && request
                    .url()
                    .path()
                    .trim_end_matches('/')
                    .ends_with("/docs")
            {
                self.0.lock().unwrap().push(
                    header_of(request, "x-ms-documentdb-partitionkey")
                        .expect("create must send the key read from the body"),
                );
            }
        }
    }
    pyo3::Python::initialize();
    let address = serde_json::json!({
        "street": "1 Microsoft Way", "city": "Redmond", "state": "WA", "zip code": 98052
    });
    // (name, key paths, kind, body, expected key header)
    let cases = [
        (
            "hash-double-quoted",
            vec![r#"/"level' 1*()"/"le/vel2""#],
            "Hash",
            serde_json::json!({"id": "document1", "level' 1*()": {"le/vel2": "val1"}}),
            r#"["val1"]"#,
        ),
        (
            "hash-single-quoted",
            vec![r#"/'level" 1*()'/'le/vel2'"#],
            "Hash",
            serde_json::json!({"id": "document2", "level\" 1*()": {"le/vel2": "val2"}}),
            r#"["val2"]"#,
        ),
        (
            "hierarchical-double-quoted",
            vec![
                r#"/"first level' 1*()"/"le/vel2""#,
                r#"/"second level' 1*()"/"le/vel2""#,
            ],
            "MultiHash",
            serde_json::json!({
                "id": "document1",
                "first level' 1*()": {"le/vel2": "val1"},
                "second level' 1*()": {"le/vel2": "val2"}
            }),
            r#"["val1","val2"]"#,
        ),
        (
            "hierarchical-single-quoted",
            vec![
                r#"/'first level" 1*()'/'first le/vel2'"#,
                r#"/'second level" 1*()'/'second le/vel2'"#,
            ],
            "MultiHash",
            serde_json::json!({
                "id": "document2",
                "first level\" 1*()": {"first le/vel2": "val3"},
                "second level\" 1*()": {"second le/vel2": "val4"}
            }),
            r#"["val3","val4"]"#,
        ),
        (
            "hash-null",
            vec!["/pk"],
            "Hash",
            serde_json::json!({"id": "document1", "pk": null, "spam": "eggs"}),
            "[null]",
        ),
        (
            "hash-missing",
            vec!["/pk"],
            "Hash",
            serde_json::json!({"id": "document1", "spam": "eggs"}),
            "[{}]",
        ),
        (
            "hash-boolean",
            vec!["/pk"],
            "Hash",
            serde_json::json!({"id": "document1", "pk": true, "spam": "eggs"}),
            "[true]",
        ),
        (
            "hash-string",
            vec!["/pk"],
            "Hash",
            serde_json::json!({"id": "document1", "pk": "value", "spam": "eggs"}),
            r#"["value"]"#,
        ),
        (
            "hash-integer",
            vec!["/pk"],
            "Hash",
            serde_json::json!({"id": "document1", "pk": 100, "spam": "eggs"}),
            "[100]",
        ),
        (
            "hash-float",
            vec!["/pk"],
            "Hash",
            serde_json::json!({"id": "document1", "pk": 10.5, "spam": "eggs"}),
            "[10.5]",
        ),
        (
            "hash-nested",
            vec!["/address/state"],
            "Hash",
            serde_json::json!({"id": "document1", "address": address}),
            r#"["WA"]"#,
        ),
        (
            "hash-object-leaf",
            vec!["/address"],
            "Hash",
            serde_json::json!({"id": "document1", "address": address}),
            "[{}]",
        ),
        (
            "hash-missing-descendant",
            vec!["/address/state/city"],
            "Hash",
            serde_json::json!({"id": "document1", "address": address}),
            "[{}]",
        ),
        (
            "hierarchical-nested",
            vec!["/address/state", "/address/city"],
            "MultiHash",
            serde_json::json!({"id": "document1", "address": address}),
            r#"["WA","Redmond"]"#,
        ),
        (
            "hierarchical-mixed-types",
            vec!["/city", "/zipcode"],
            "MultiHash",
            serde_json::json!({"id": "doc4", "key": "value4", "city": null, "zipcode": 1000}),
            "[null,1000]",
        ),
    ];
    for (name, paths, kind, body, header) in cases {
        for suppressed in [false, true] {
            let observed = Arc::new(Keys::default());
            let (emulator, url) =
                single_region_emulator("quoted-keys.emulator.local", "db", Some(observed.clone()));
            emulator.store().create_container(
                "db",
                "orders",
                serde_json::from_value::<PartitionKeyDefinition>(serde_json::json!({
                    "paths": paths, "kind": kind, "version": 2
                }))
                .unwrap(),
            );
            let driver = connect(emulator.runtime_builder(), account(url)).await;
            let mut settings = RequestHeadersAndOptions::for_tests();
            if suppressed {
                settings.content_response_on_write = Some(ContentResponseOnWrite::Disabled);
            }
            let response = create_order(
                &driver,
                body["id"].as_str().unwrap(),
                serde_json::to_vec(&body).unwrap(),
                settings,
            )
            .await;
            assert_eq!(
                *observed.0.lock().unwrap(),
                vec![header],
                "case {name}, suppressed={suppressed}"
            );
            // The in-memory emulator rejects a key path that ends at an object
            // or passes through a non-object value. The request still sends
            // the undefined key [{}].
            let expected = if matches!(name, "hash-object-leaf" | "hash-missing-descendant") {
                400
            } else {
                201
            };
            assert_eq!(status_of(&response), expected, "case {name}");
        }
    }
}

#[tokio::test]
async fn create_compact_utf8_preserves_body_bytes_and_escaped_key() {
    #[derive(Debug, Default)]
    struct Writes(Mutex<Vec<(Vec<u8>, String)>>);
    impl RequestObserver for Writes {
        fn on_request(&self, request: &Request) {
            if request.method() == Method::Post && request.url().path().ends_with("/docs") {
                self.0.lock().unwrap().push((
                    azure_core::Bytes::from(request.body()).to_vec(),
                    header_of(request, "x-ms-documentdb-partitionkey").unwrap(),
                ));
            }
        }
    }
    pyo3::Python::initialize();
    let observed = Arc::new(Writes::default());
    let (emulator, url) =
        single_region_emulator("compact-body.emulator.local", "db", Some(observed.clone()));
    emulator
        .store()
        .create_container("db", "orders", PartitionKeyDefinition::from("/pk"));
    let driver = connect(emulator.runtime_builder(), account(url)).await;
    for (id, body) in [
        (
            "compact",
            r#"{"id":"compact","pk":"日本","content":"create café 日本 🎉"}"#.as_bytes(),
        ),
        (
            "escaped",
            br#"{"id":"escaped","pk":"\u65e5\u672c","content":"create caf\u00e9 \u65e5\u672c \ud83c\udf89"}"#
                .as_slice(),
        ),
    ] {
        let response = create_order(&driver, id, body.to_vec(), RequestHeadersAndOptions::for_tests())
            .await
            .unwrap();
        assert_eq!(u16::from(response.status().status_code()), 201);
        // The body is sent unchanged, and the key header uses JSON escapes.
        assert_eq!(
            observed.0.lock().unwrap().pop().unwrap(),
            (body.to_vec(), "[\"\\u65e5\\u672c\"]".to_owned()),
        );
        assert!(observed.0.lock().unwrap().is_empty());
    }
}

#[tokio::test]
async fn filtered_increment_reaches_transport_as_patch_with_condition() {
    #[derive(Debug, Default)]
    struct ItemRequests(Mutex<Vec<(Method, Vec<u8>)>>);
    impl RequestObserver for ItemRequests {
        fn on_request(&self, request: &Request) {
            if request.url().path().contains("/docs") {
                self.0.lock().unwrap().push((
                    request.method(),
                    azure_core::Bytes::from(request.body()).to_vec(),
                ));
            }
        }
    }
    pyo3::Python::initialize();
    let observed = Arc::new(ItemRequests::default());
    let (emulator, url) = single_region_emulator(
        "filtered-patch.emulator.local",
        "db",
        Some(observed.clone()),
    );
    emulator
        .store()
        .create_container("db", "orders", PartitionKeyDefinition::from("/pk"));
    let driver = connect(emulator.runtime_builder(), account(url)).await;
    create_order(
        &driver,
        "item",
        br#"{"id":"item","pk":"pk","n":0}"#.to_vec(),
        RequestHeadersAndOptions::for_tests(),
    )
    .await
    .unwrap();
    observed.0.lock().unwrap().clear();
    let body = br#"{"condition":"FROM c WHERE c.n = 0","operations":[{"op":"incr","path":"/n","value":1}]}"#;
    let mut settings = RequestHeadersAndOptions::for_tests();
    settings.patch_strategy = Some(azure_data_cosmos_driver::options::PatchStrategy::ServerSide);
    let _response = execute_item_on_driver(
        driver,
        ItemCall {
            container_link: "dbs/db/colls/orders",
            partition_key: BindingPartitionKey::Components(PartitionKey::from("pk")),
            request_settings: settings,
            target: "item".into(),
            body_bytes: body.to_vec(),
            operation_name: "patch_item",
            honor_content_response: true,
            #[cfg(feature = "test-probes")]
            include_fault_diagnostics: false,
            build_op: |item, body| CosmosOperation::patch_item(item).with_body(body),
        },
        None,
    )
    .unwrap()
    .await
    .unwrap();
    // Only checks what is sent. The emulator's handling of the condition is
    // not tested here.
    assert_eq!(
        *observed.0.lock().unwrap(),
        vec![(Method::Patch, body.to_vec())]
    );
}

#[tokio::test]
async fn surrogate_bodies_reach_write_transport_without_reencoding() {
    #[derive(Debug, Default)]
    struct WriteBodies(Mutex<Vec<Vec<u8>>>);
    impl RequestObserver for WriteBodies {
        fn on_request(&self, request: &Request) {
            if matches!(request.method(), Method::Post | Method::Put)
                && request.url().path().contains("/docs")
            {
                assert_eq!(
                    header_of(request, "x-ms-documentdb-partitionkey").as_deref(),
                    Some("[\"customer-17\"]"),
                );
                self.0
                    .lock()
                    .unwrap()
                    .push(azure_core::Bytes::from(request.body()).to_vec());
            }
        }
    }
    pyo3::Python::initialize();
    let observed = Arc::new(WriteBodies::default());
    let (emulator, url) = single_region_emulator(
        "surrogate-body.emulator.local",
        "db",
        Some(observed.clone()),
    );
    emulator
        .store()
        .create_container("db", "orders", PartitionKeyDefinition::from("/customerId"));
    let driver = connect(
        emulator.runtime_builder(),
        account(url)
            .with_partition_failover_options(crate::runtime::partition_failover_options().unwrap()),
    )
    .await;
    let body = br#"{"id":"order-42","customerId":"customer-17","note":"\ud800","nested":{"\udfff":"\udfff"}}"#;
    let id = super::super::request::extract_item_id(body).unwrap();
    for build in [
        CosmosOperation::create_item as fn(ItemReference) -> CosmosOperation,
        CosmosOperation::upsert_item,
        CosmosOperation::replace_item,
    ] {
        let result = execute_item_on_driver(
            driver.clone(),
            ItemCall {
                container_link: "dbs/db/colls/orders",
                partition_key: BindingPartitionKey::Extract,
                request_settings: RequestHeadersAndOptions::for_tests(),
                target: id.clone().into(),
                body_bytes: body.to_vec(),
                operation_name: "test_item",
                honor_content_response: true,
                #[cfg(feature = "test-probes")]
                include_fault_diagnostics: false,
                build_op: |item, body| build(item).with_body(body),
            },
            None,
        )
        .unwrap()
        .await
        .expect("lone surrogates outside the key must not stop the request");
        // The emulator's JSON parser rejects the body. That error comes back
        // as the item's response, not as an error from building the request.
        assert_eq!(status_of(&result), 400);
    }
    assert_eq!(*observed.0.lock().unwrap(), vec![body.to_vec(); 3]);
}

#[derive(Debug, Default)]
struct CreateRequests {
    metadata_reads: Mutex<usize>,
    writes: Mutex<Vec<Option<String>>>,
    container_rids: Mutex<Vec<String>>,
}

impl RequestObserver for CreateRequests {
    fn on_request(&self, request: &Request) {
        let header = |name| header_of(request, name);
        if request.method() == Method::Get && request.url().path() == "/dbs/db/colls/orders" {
            *self.metadata_reads.lock().unwrap() += 1;
            assert!(header("x-ms-test-create").is_none());
            assert!(header("x-ms-cosmos-priority-level").is_none());
            assert!(header("prefer").is_none());
        }
        if request.method() == Method::Post
            && request.url().path().trim_end_matches('/') == "/dbs/db/colls/orders/docs"
        {
            assert_eq!(
                header("x-ms-documentdb-partitionkey").as_deref(),
                Some("[\"customer-17\"]")
            );
            assert_eq!(header("x-ms-test-create").as_deref(), Some("orders"));
            assert_eq!(
                header("x-ms-cosmos-priority-level").as_deref(),
                Some("High")
            );
            self.container_rids.lock().unwrap().push(
                header("x-ms-cosmos-intended-collection-rid")
                    .expect("create must name the container it looked up"),
            );
            self.writes.lock().unwrap().push(header("prefer"));
        }
    }
}

#[tokio::test]
async fn create_preserves_duplicate_error_body_and_minimal_response_headers() {
    pyo3::Python::initialize();
    let observed = Arc::new(CreateRequests::default());
    let (emulator, url) =
        single_region_emulator("create-review.emulator.local", "db", Some(observed.clone()));
    emulator.store().create_container(
        "db",
        "orders",
        PartitionKeyDefinition::new(vec!["/customerId".into()]),
    );
    let driver = connect(emulator.runtime_builder(), account(url)).await;
    for (id, minimal, expected_status) in [
        ("order-17", false, 201),
        ("order-18", true, 201),
        ("order-17", false, 409),
    ] {
        let mut settings = RequestHeadersAndOptions::for_tests();
        settings.content_response_on_write = Some(ContentResponseOnWrite::from(!minimal));
        for (name, value) in [
            ("x-ms-test-create", "orders"),
            ("x-ms-cosmos-priority-level", "High"),
        ] {
            settings.custom_headers.insert(
                HeaderName::from_static(name),
                HeaderValue::from_static(value),
            );
        }
        let body = serde_json::to_vec(&serde_json::json!({"id": id, "customerId": "customer-17"}))
            .unwrap();
        let result = create_order(&driver, id, body, settings).await;
        assert_eq!(status_of(&result), expected_status);
        match &result {
            Ok(response) => {
                assert!(response.headers().request_charge.is_some());
                assert!(response.headers().etag.is_some());
                assert!(response.headers().session_token.is_some());
                if minimal {
                    assert!(matches!(response.body(), ResponseBody::NoPayload));
                } else {
                    assert_eq!(body_json(response)["id"], id);
                }
            }
            Err(error) => assert!(error.response().is_some()),
        }
        Python::attach(|py| {
            let response = tuple_from_result(py, result).unwrap();
            assert_eq!(
                response.get_item(0).unwrap().extract::<u16>().unwrap(),
                expected_status
            );
            let body = response.get_item(3).unwrap().extract::<Vec<u8>>().unwrap();
            if minimal {
                assert!(body.is_empty());
            } else {
                let body: serde_json::Value = serde_json::from_slice(&body).unwrap();
                if expected_status == 409 {
                    assert!(body["message"].is_string() || body["Message"].is_string());
                } else {
                    assert_eq!(body["id"], id);
                }
            }
        });
    }
    assert_eq!(*observed.metadata_reads.lock().unwrap(), 1);
    assert_eq!(
        *observed.writes.lock().unwrap(),
        vec![None, Some("return=minimal".into()), None],
    );
    let container = driver
        .resolve_container("db", "orders", Default::default())
        .await
        .unwrap();
    assert_eq!(
        *observed.container_rids.lock().unwrap(),
        vec![container.rid().to_string(); 3],
    );
}

/// A fault rule that delays every request of one operation type.
fn delay_rule(
    name: &str,
    operation: azure_data_cosmos_driver::fault_injection::FaultOperationType,
    delay: std::time::Duration,
) -> Arc<azure_data_cosmos_driver::fault_injection::FaultInjectionRule> {
    use azure_data_cosmos_driver::fault_injection::{
        FaultInjectionConditionBuilder, FaultInjectionResultBuilder, FaultInjectionRuleBuilder,
    };
    Arc::new(
        FaultInjectionRuleBuilder::new(
            name,
            FaultInjectionResultBuilder::new()
                .with_delay(delay)
                .with_probability(1.0)
                .build(),
        )
        .with_condition(
            FaultInjectionConditionBuilder::new()
                .with_operation_type(operation)
                .build(),
        )
        .build(),
    )
}

#[tokio::test(start_paused = true)]
async fn create_lookup_and_write_share_one_deadline() {
    use azure_data_cosmos_driver::fault_injection::FaultOperationType;
    use std::time::Duration;

    pyo3::Python::initialize();
    for (lookup_ms, write_ms, succeeds, expected_write_hits) in [
        (750, 125, true, 1),
        (1250, 0, false, 0),
        (750, 500, false, 1),
    ] {
        let (emulator, url) = single_region_emulator("create-deadline.emulator.local", "db", None);
        emulator
            .store()
            .create_container("db", "orders", PartitionKeyDefinition::from("/pk"));
        let lookup = delay_rule(
            "lookup delay",
            FaultOperationType::MetadataReadContainer,
            Duration::from_millis(lookup_ms),
        );
        let write = delay_rule(
            "create delay",
            FaultOperationType::CreateItem,
            Duration::from_millis(write_ms),
        );
        let driver = connect(
            emulator.runtime_builder_with_fault_rules(vec![lookup.clone(), write.clone()]),
            account(url),
        )
        .await;
        let budget = Duration::from_secs(1);
        let mut settings = RequestHeadersAndOptions::for_tests();
        settings.remaining_timeout = Some(budget);
        let started = tokio::time::Instant::now();
        let outcome = timed_item_future(
            driver,
            ItemCall {
                container_link: "dbs/db/colls/orders",
                partition_key: BindingPartitionKey::Extract,
                request_settings: settings,
                target: "order".into(),
                body_bytes: br#"{"id":"order","pk":"A"}"#.to_vec(),
                operation_name: "create_item",
                honor_content_response: true,
                #[cfg(feature = "test-probes")]
                include_fault_diagnostics: false,
                build_op: |item, body| CosmosOperation::create_item(item).with_body(body),
            },
        )
        .unwrap()
        .await;
        if succeeds {
            assert_eq!(status_of(&outcome.unwrap()), 201);
            assert!(started.elapsed() < budget);
        } else {
            // The SDK's own limit or the driver's time limit may stop the call first;
            // either way the caller gets a Python TimeoutError.
            let error = outcome
                .and_then(|result| Python::attach(|py| tuple_from_result(py, result).map(|_| ())))
                .unwrap_err();
            Python::attach(|py| assert!(error.is_instance_of::<PyTimeoutError>(py)));
            assert!(started.elapsed() <= budget + Duration::from_millis(1));
        }
        assert_eq!(lookup.hit_count(), 1);
        assert_eq!(write.hit_count(), expected_write_hits);
    }
}

#[tokio::test(start_paused = true)]
async fn patch_lookup_and_write_share_one_deadline() {
    use azure_data_cosmos_driver::fault_injection::FaultOperationType;
    use azure_data_cosmos_driver::options::PatchStrategy;
    use std::time::Duration;

    pyo3::Python::initialize();
    // Each case: lookup delay, patch delay, whether the patch succeeds, and how
    // many patch requests are sent. A slow lookup leaves only the rest of the
    // one-second limit for the patch; a lookup that uses it all stops the patch.
    // The patch runs as one request to the service backend, as it does when it
    // has a condition.
    for (lookup_ms, patch_ms, succeeds, expected_patch_hits) in [
        (750, 125, true, 1),
        (1250, 0, false, 0),
        (750, 500, false, 1),
    ] {
        let (emulator, url) = single_region_emulator("patch-deadline.emulator.local", "db", None);
        emulator
            .store()
            .create_container("db", "orders", PartitionKeyDefinition::from("/pk"));
        let setup = connect(emulator.runtime_builder(), account(url.clone())).await;
        create_order(
            &setup,
            "order",
            br#"{"id":"order","pk":"A","n":0}"#.to_vec(),
            RequestHeadersAndOptions::for_tests(),
        )
        .await
        .unwrap();
        let lookup = delay_rule(
            "lookup delay",
            FaultOperationType::MetadataReadContainer,
            Duration::from_millis(lookup_ms),
        );
        let patch = delay_rule(
            "patch delay",
            FaultOperationType::PatchItem,
            Duration::from_millis(patch_ms),
        );
        let driver = connect(
            emulator.runtime_builder_with_fault_rules(vec![lookup.clone(), patch.clone()]),
            account(url),
        )
        .await;
        let budget = Duration::from_secs(1);
        let mut settings = RequestHeadersAndOptions::for_tests();
        settings.remaining_timeout = Some(budget);
        settings.patch_strategy = Some(PatchStrategy::ServerSide);
        let started = tokio::time::Instant::now();
        let outcome = timed_item_future(
            driver,
            ItemCall {
                container_link: "dbs/db/colls/orders",
                partition_key: BindingPartitionKey::Components(PartitionKey::from("A")),
                request_settings: settings,
                target: "order".into(),
                body_bytes: br#"{"operations":[{"op":"incr","path":"/n","value":1}]}"#.to_vec(),
                operation_name: "patch_item",
                honor_content_response: true,
                #[cfg(feature = "test-probes")]
                include_fault_diagnostics: false,
                build_op: |item, body| CosmosOperation::patch_item(item).with_body(body),
            },
        )
        .unwrap()
        .await;
        if succeeds {
            assert_eq!(status_of(&outcome.unwrap()), 200);
            assert!(started.elapsed() < budget);
        } else {
            // The SDK's own limit or the driver's time limit may stop the call first;
            // either way the caller gets a Python TimeoutError.
            let error = outcome
                .and_then(|result| Python::attach(|py| tuple_from_result(py, result).map(|_| ())))
                .unwrap_err();
            Python::attach(|py| assert!(error.is_instance_of::<PyTimeoutError>(py)));
            assert!(started.elapsed() <= budget + Duration::from_millis(1));
        }
        assert_eq!(lookup.hit_count(), 1);
        assert_eq!(patch.hit_count(), expected_patch_hits);
    }
}

#[tokio::test(start_paused = true)]
async fn create_whose_response_is_lost_after_commit_keeps_the_item() {
    use azure_data_cosmos_driver::fault_injection::{
        FaultInjectionConditionBuilder, FaultInjectionErrorType, FaultInjectionResultBuilder,
        FaultInjectionRuleBuilder, FaultOperationType,
    };
    use std::time::Duration;

    #[derive(Debug, Default)]
    struct WriteCount(Mutex<usize>);
    impl RequestObserver for WriteCount {
        fn on_request(&self, request: &Request) {
            if request.method() == Method::Post && request.url().path().ends_with("/docs") {
                *self.0.lock().unwrap() += 1;
            }
        }
    }

    pyo3::Python::initialize();
    // The service stores the item, then the response is lost. The call either
    // gets the lost response error, runs out of time, or is cancelled.
    for (delay_ms, expires, cancels) in
        [(0, false, false), (2000, true, false), (2000, false, true)]
    {
        for suppressed in [false, true] {
            let observed = Arc::new(WriteCount::default());
            let (emulator, url) = single_region_emulator(
                "lost-create-response.emulator.local",
                "db",
                Some(observed.clone()),
            );
            emulator
                .store()
                .create_container("db", "orders", PartitionKeyDefinition::from("/pk"));
            let fault = Arc::new(
                FaultInjectionRuleBuilder::new(
                    "lost create response",
                    FaultInjectionResultBuilder::new()
                        .with_error(FaultInjectionErrorType::ResponseTimeoutAfterService)
                        .with_delay(Duration::from_millis(delay_ms))
                        .with_probability(1.0)
                        .build(),
                )
                .with_condition(
                    FaultInjectionConditionBuilder::new()
                        .with_operation_type(FaultOperationType::CreateItem)
                        .build(),
                )
                .build(),
            );
            let driver = connect(
                emulator.runtime_builder_with_fault_rules(vec![fault.clone()]),
                account(url),
            )
            .await;
            let mut settings = RequestHeadersAndOptions::for_tests();
            if suppressed {
                settings.content_response_on_write = Some(ContentResponseOnWrite::Disabled);
            }
            let operation = create_order(
                &driver,
                "order",
                br#"{"id":"order","pk":"A","value":"original"}"#.to_vec(),
                settings,
            );
            if cancels {
                let mut pending = Box::pin(operation);
                let applied = async {
                    while fault.hit_count() == 0 {
                        tokio::time::sleep(Duration::from_millis(1)).await;
                    }
                };
                tokio::select! {
                    _ = &mut pending => panic!("create finished before it was cancelled"),
                    hit = tokio::time::timeout(Duration::from_secs(1), applied) => {
                        hit.expect("create never reached the service");
                    }
                }
                drop(pending);
            } else {
                let outcome = with_operation_timeout(Duration::from_secs(1), operation).await;
                if expires {
                    let error = outcome.unwrap_err();
                    Python::attach(|py| assert!(error.is_instance_of::<PyTimeoutError>(py)));
                } else {
                    // The retry finds the item the first attempt stored.
                    assert_eq!(status_of(&outcome.unwrap()), 409);
                }
            }
            assert_eq!(
                fault.hit_count(),
                1,
                "only the stored create's response is lost"
            );
            let writes = *observed.0.lock().unwrap();
            assert!(writes > 0);
            let read = read_order(&driver, "A", "order", RequestHeadersAndOptions::for_tests())
                .await
                .unwrap();
            assert_eq!(body_json(&read)["value"], "original");

            fault.disable();
            let repeated = create_order(
                &driver,
                "order",
                br#"{"id":"order","pk":"A","value":"replacement"}"#.to_vec(),
                RequestHeadersAndOptions::for_tests(),
            )
            .await;
            assert_eq!(status_of(&repeated), 409);
            tokio::time::advance(Duration::from_secs(3)).await;
            let read = read_order(&driver, "A", "order", RequestHeadersAndOptions::for_tests())
                .await
                .unwrap();
            assert_eq!(body_json(&read)["value"], "original");
            assert_eq!(fault.hit_count(), 1);
            assert_eq!(*observed.0.lock().unwrap(), writes + 1);
        }
    }
}

#[tokio::test]
async fn read_consistency_defaults_do_not_change_writes() {
    #[derive(Debug, Default)]
    struct Requests {
        reads: Mutex<Vec<String>>,
        writes: Mutex<usize>,
    }
    impl RequestObserver for Requests {
        fn on_request(&self, request: &Request) {
            let header = |name| header_of(request, name);
            if request.method() == Method::Post && request.url().path().ends_with("/docs") {
                assert!(header("x-ms-cosmos-read-consistency-strategy").is_none());
                assert!(header("x-ms-consistency-level").is_none());
                *self.writes.lock().unwrap() += 1;
            } else if request.method() == Method::Get && request.url().path().contains("/docs/") {
                assert!(header("x-ms-consistency-level").is_none());
                self.reads
                    .lock()
                    .unwrap()
                    .push(header("x-ms-cosmos-read-consistency-strategy").unwrap());
            }
        }
    }
    pyo3::Python::initialize();
    for expected in ["Eventual", "LatestCommitted"] {
        let url = Url::parse("https://consistency-default.emulator.local").unwrap();
        let observed = Arc::new(Requests::default());
        let emulator = emulator_with_database(
            VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                .unwrap()
                .with_consistency(ConsistencyLevel::Session),
            "db",
            Some(observed.clone()),
        );
        emulator.store().create_container(
            "db",
            "orders",
            PartitionKeyDefinition::from("/customerId"),
        );
        let strategy = crate::runtime::read_consistency_from_str(expected).unwrap();
        let driver = connect(
            emulator.runtime_builder(),
            account(url).with_operation_options(
                OperationOptionsBuilder::new()
                    .with_read_consistency_strategy(strategy)
                    .build(),
            ),
        )
        .await;
        let mut write_settings = RequestHeadersAndOptions::for_tests();
        write_settings.read_consistency_strategy = Some(strategy);
        create_order(
            &driver,
            "order-42",
            br#"{"id":"order-42","customerId":"customer-17"}"#.to_vec(),
            write_settings,
        )
        .await
        .unwrap();
        for override_strategy in [None, Some("Session"), None] {
            let mut settings = RequestHeadersAndOptions::for_tests();
            settings.read_consistency_strategy = override_strategy
                .map(crate::runtime::read_consistency_from_str)
                .transpose()
                .unwrap();
            read_order(&driver, "customer-17", "order-42", settings)
                .await
                .unwrap();
        }
        assert_eq!(*observed.writes.lock().unwrap(), 1);
        assert_eq!(
            *observed.reads.lock().unwrap(),
            vec![expected, "Session", expected],
        );
    }
}

#[tokio::test(start_paused = true)]
async fn read_hedging_override_applies_to_the_first_container_lookup() {
    use azure_data_cosmos_driver::{
        fault_injection::FaultOperationType,
        options::{AvailabilityStrategy, HedgeThreshold, HedgingStrategy},
    };
    use std::time::Duration;

    // The process-wide override takes precedence over both settings under test.
    const SWITCH: &str = "AZURE_COSMOS_HEDGING_ENABLED";
    if std::env::var_os(SWITCH).is_some() {
        let output = std::process::Command::new(std::env::current_exe().unwrap())
            .args(["--exact", std::thread::current().name().unwrap()])
            .env_remove(SWITCH)
            .output()
            .unwrap();
        assert!(output.status.success(), "{output:?}");
        return;
    }

    let enabled = AvailabilityStrategy::Hedging(HedgingStrategy::new(
        HedgeThreshold::new(Duration::from_millis(100)).unwrap(),
    ));
    let disabled = AvailabilityStrategy::Disabled;
    for (client, request, expected) in [
        (enabled, Some(disabled), 1),
        (disabled, Some(enabled), 2),
        (disabled, None, 1),
        (enabled, None, 2),
    ] {
        let east = Url::parse("https://east.emulator.local").unwrap();
        let west = Url::parse("https://west.emulator.local").unwrap();
        let emulator = emulator_with_database(
            VirtualAccountConfig::new(vec![
                VirtualRegion::new("East US", east.clone()),
                VirtualRegion::new("West US", west),
            ])
            .unwrap(),
            "db1",
            None,
        );
        emulator
            .store()
            .create_container("db1", "coll1", PartitionKeyDefinition::from("/pk"));
        let lookup = delay_rule(
            "slow lookup",
            FaultOperationType::MetadataReadContainer,
            Duration::from_secs(2),
        );
        let driver = connect(
            emulator.runtime_builder_with_fault_rules(vec![lookup.clone()]),
            account(east)
                .with_preferred_regions(vec![Region::EAST_US, Region::WEST_US])
                .with_operation_options(
                    OperationOptionsBuilder::new()
                        .with_availability_strategy(client)
                        .build(),
                ),
        )
        .await;
        let settings = RequestHeadersAndOptions {
            availability_strategy: request,
            ..Default::default()
        };
        let result = read(&driver, "missing".into(), settings).await;
        assert_eq!(status_of(&result), 404);
        assert_eq!(
            lookup.hit_count(),
            expected,
            "client={client:?}, request={request:?}"
        );
    }
}

#[tokio::test]
async fn item_exclusions_apply_to_cold_metadata_without_item_conditions() {
    #[derive(Debug, Default)]
    struct ContainerLookups(Mutex<Vec<(String, String)>>);
    impl RequestObserver for ContainerLookups {
        fn on_request(&self, request: &Request) {
            let path = request.url().path();
            if request.method() == Method::Get
                && (path.ends_with("/colls/baseline") || path.ends_with("/colls/excluded"))
            {
                // The item's If-Match must not be sent on the container lookup.
                assert!(header_of(request, "if-match").is_none());
                self.0.lock().unwrap().push((
                    path.to_owned(),
                    request.url().host_str().unwrap().to_owned(),
                ));
            }
        }
    }
    pyo3::Python::initialize();
    let east = Url::parse("https://eastus.emulator.local").unwrap();
    let west = Url::parse("https://westus.emulator.local").unwrap();
    let observed = Arc::new(ContainerLookups::default());
    let emulator = emulator_with_database(
        VirtualAccountConfig::new(vec![
            VirtualRegion::new("East US", east.clone()),
            VirtualRegion::new("West US", west),
        ])
        .unwrap(),
        "db",
        Some(observed.clone()),
    );
    for name in ["baseline", "excluded"] {
        emulator.store().create_container(
            "db",
            name,
            PartitionKeyDefinition::new(vec!["/pk".into()]),
        );
    }
    let driver = connect(
        emulator.runtime_builder(),
        account(east).with_preferred_regions(vec![Region::WEST_US, Region::EAST_US]),
    )
    .await;
    for name in ["baseline", "excluded"] {
        let mut settings = RequestHeadersAndOptions::for_tests();
        settings.custom_headers.insert(
            HeaderName::from_static("if-match"),
            HeaderValue::from("\"old\""),
        );
        if name == "excluded" {
            settings.excluded_regions = Some([Region::WEST_US].into_iter().collect());
        }
        let result = execute_item_on_driver(
            driver.clone(),
            ItemCall {
                container_link: &format!("dbs/db/colls/{name}"),
                partition_key: BindingPartitionKey::Extract,
                request_settings: settings,
                target: "missing".into(),
                body_bytes: br#"{"id":"missing","pk":"A"}"#.to_vec(),
                operation_name: "replace_item",
                honor_content_response: true,
                #[cfg(feature = "test-probes")]
                include_fault_diagnostics: false,
                build_op: |item, body| CosmosOperation::replace_item(item).with_body(body),
            },
            None,
        )
        .unwrap()
        .await
        .unwrap();
        assert_eq!(status_of(&result), 404);
    }
    assert_eq!(
        *observed.0.lock().unwrap(),
        vec![
            (
                "/dbs/db/colls/baseline".into(),
                "westus.emulator.local".into()
            ),
            (
                "/dbs/db/colls/excluded".into(),
                "eastus.emulator.local".into()
            ),
        ],
    );
}

#[tokio::test]
async fn create_exclusion_matrix_observes_metadata_and_write_routes() {
    #[derive(Debug, Default)]
    struct Routes {
        metadata: Mutex<Vec<String>>,
        creates: Mutex<Vec<String>>,
    }
    impl RequestObserver for Routes {
        fn on_request(&self, request: &Request) {
            let path = request.url().path().trim_end_matches('/');
            let destination = request.url().host_str().unwrap().to_owned();
            if request.method() == Method::Get && path == "/dbs/db/colls/orders" {
                self.metadata.lock().unwrap().push(destination);
            } else if request.method() == Method::Post && path.ends_with("/docs") {
                self.creates.lock().unwrap().push(destination);
            }
        }
    }

    pyo3::Python::initialize();
    let w = Region::WEST_US;
    let r = Region::EAST_US;
    let third = Region::EAST_US_2;
    // (client exclusions, request exclusions, lookup host, multi-region write host)
    // No request list means the client list is used. An empty request list
    // clears it.
    let cases = [
        (vec![], None, "westus", "westus"),
        (vec![w.clone()], None, "eastus", "eastus"),
        (vec![w.clone(), r.clone()], None, "westus", "westus"),
        (vec![third.clone()], None, "westus", "westus"),
        (vec![], Some(vec![w.clone()]), "eastus", "eastus"),
        (vec![w.clone()], Some(vec![w.clone()]), "eastus", "eastus"),
        (
            vec![w.clone(), r.clone()],
            Some(vec![w.clone()]),
            "eastus",
            "eastus",
        ),
        (
            vec![w.clone()],
            Some(vec![w.clone(), r.clone()]),
            "westus",
            "westus",
        ),
        (
            vec![w.clone(), r.clone()],
            Some(vec![w.clone(), r.clone()]),
            "westus",
            "westus",
        ),
        (vec![w.clone()], Some(vec![r.clone()]), "westus", "westus"),
        (
            vec![w.clone(), r.clone()],
            Some(vec![third]),
            "westus",
            "westus",
        ),
        (vec![w.clone(), r.clone()], Some(vec![]), "westus", "westus"),
    ];
    for write_mode in [WriteMode::Single, WriteMode::Multi] {
        for (index, (client, request, metadata, multi_write)) in cases.iter().enumerate() {
            let west = Url::parse("https://westus.emulator.local").unwrap();
            let observed = Arc::new(Routes::default());
            let emulator = emulator_with_database(
                VirtualAccountConfig::new(vec![
                    VirtualRegion::new("West US", west.clone()),
                    VirtualRegion::new(
                        "East US",
                        Url::parse("https://eastus.emulator.local").unwrap(),
                    ),
                ])
                .unwrap()
                .with_write_mode(write_mode),
                "db",
                Some(observed.clone()),
            );
            emulator
                .store()
                .create_container("db", "orders", PartitionKeyDefinition::from("/pk"));
            let driver = connect(
                emulator.runtime_builder(),
                account(west).with_preferred_regions(vec![w.clone(), r.clone()]),
            )
            .await;
            let mut settings = RequestHeadersAndOptions::for_tests();
            // The caller passes the client list when the request has none.
            settings.excluded_regions =
                Some(request.as_ref().unwrap_or(client).iter().cloned().collect());
            let response = create_order(
                &driver,
                "order",
                br#"{"id":"order","pk":"A"}"#.to_vec(),
                settings,
            )
            .await;
            assert_eq!(status_of(&response), 201);
            let expected_write = if write_mode == WriteMode::Single {
                "westus"
            } else {
                multi_write
            };
            for (stage, actual, expected) in [
                ("metadata", &observed.metadata, *metadata),
                ("create", &observed.creates, expected_write),
            ] {
                let actual = actual.lock().unwrap();
                assert!(
                    !actual.is_empty(),
                    "case {index}, {write_mode:?}: no {stage} request"
                );
                assert!(
                    actual
                        .iter()
                        .all(|host| host == &format!("{expected}.emulator.local")),
                    "case {index}, {write_mode:?}, {stage}: {actual:?}"
                );
            }
        }
    }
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

    pyo3::Python::initialize();
    // Each test uses its own account address so the tests do not share any
    // cached account or container state when they run at the same time.
    let (emulator, url) = single_region_emulator(
        &format!("throttled-{}.emulator.local", lookup_delay.as_millis()),
        "db1",
        None,
    );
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
    connect(
        emulator.runtime_builder_with_fault_rules(vec![
            Arc::new(slow_lookup),
            Arc::new(throttled_read),
        ]),
        account(url)
            // With less than 100 ms left, the driver retries a 429 without waiting.
            // On a fast machine, the default limits (18 retries, 270 s of counted
            // waits) can run out in that last 100 ms, and the read then ends with
            // the 429 instead of a timeout. No limit is reached before the deadline.
            .with_operation_options(
                OperationOptionsBuilder::new()
                    .with_throttling_retry_options(
                        ThrottlingRetryOptionsBuilder::new()
                            .with_max_retry_count(u32::MAX)
                            .with_max_retry_wait_time(std::time::Duration::from_secs(24 * 60 * 60))
                            .build(),
                    )
                    .build(),
            ),
    )
    .await
}

/// Prepare the read before returning its future, as the Python entry points do.
fn timed_read(
    driver: Arc<CosmosDriver>,
    timeout: std::time::Duration,
) -> impl Future<Output = ItemResult> {
    timed_item_future(
        driver,
        ItemCall {
            container_link: "dbs/db1/colls/coll1",
            partition_key: BindingPartitionKey::Components(PartitionKey::from("pk-1")),
            request_settings: RequestHeadersAndOptions {
                remaining_timeout: Some(timeout),
                ..RequestHeadersAndOptions::for_tests()
            },
            target: "item-1".into(),
            body_bytes: Vec::new(),
            operation_name: "read_item",
            honor_content_response: false,
            #[cfg(feature = "test-probes")]
            include_fault_diagnostics: false,
            build_op: |item, _| CosmosOperation::read_item(item),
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
    Python::attach(|py| {
        let error = tuple_from_result(py, result).unwrap_err();
        assert!(error.is_instance_of::<PyTimeoutError>(py));
        let status: (i64, i64) = error
            .value(py)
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
    Python::attach(|py| {
        assert!(error.is_instance_of::<PyTimeoutError>(py));
        assert!(error
            .to_string()
            .contains("before the driver returned diagnostics"));
        assert!(error
            .value(py)
            .getattr("_cosmos_timeout_throttle_status")
            .is_err());
    });
}

/// Records the path of every request sent to the emulator.
#[derive(Debug, Default)]
struct AllRequests(Mutex<Vec<String>>);

impl RequestObserver for AllRequests {
    fn on_request(&self, request: &Request) {
        self.0.lock().unwrap().push(request.url().path().to_owned());
    }
}

/// An emulator with "db/orders" keyed on `/PK`, and a driver connected to it.
async fn orders_on_pk() -> (
    Arc<InMemoryEmulatorHttpClient>,
    Arc<CosmosDriver>,
    Arc<AllRequests>,
) {
    pyo3::Python::initialize();
    let requests = Arc::new(AllRequests::default());
    let (emulator, url) =
        single_region_emulator("recreate.emulator.local", "db", Some(requests.clone()));
    emulator
        .store()
        .create_container("db", "orders", PartitionKeyDefinition::from("/PK"));
    let driver = connect(emulator.runtime_builder(), account(url)).await;
    (emulator, driver, requests)
}

#[tokio::test]
async fn reading_a_container_sends_nothing_when_items_never_used_it() {
    let (_emulator, driver, requests) = orders_on_pk().await;
    let sent_before = requests.0.lock().unwrap().len();

    let replaced = crate::wire::container_metadata::refresh_used_container(
        driver,
        "db".into(),
        "orders".into(),
        "some-other-rid".into(),
        None,
        None,
    )
    .await;

    assert!(!replaced);
    assert_eq!(requests.0.lock().unwrap().len(), sent_before);
}

#[tokio::test]
async fn reading_a_recreated_container_updates_the_key_path_for_writes() {
    let (emulator, driver, _requests) = orders_on_pk().await;
    let first = create_order(
        &driver,
        "first",
        br#"{"id":"first","PK":"A"}"#.to_vec(),
        RequestHeadersAndOptions::for_tests(),
    )
    .await;
    assert_eq!(status_of(&first), 201);

    // Same name, new partition key path.
    emulator
        .store()
        .create_container("db", "orders", PartitionKeyDefinition::from("/partkey"));
    let replaced = crate::wire::container_metadata::refresh_used_container(
        driver.clone(),
        "db".into(),
        "orders".into(),
        "rid-from-container-read".into(),
        None,
        None,
    )
    .await;
    assert!(replaced);

    let second = create_order(
        &driver,
        "second",
        br#"{"id":"second","partkey":"B"}"#.to_vec(),
        RequestHeadersAndOptions::for_tests(),
    )
    .await;
    assert_eq!(status_of(&second), 201);
}

#[tokio::test]
async fn concurrent_drivers_track_recreated_containers_independently() {
    let (first_store, first, _) = orders_on_pk().await;
    let (second_store, second, _) = orders_on_pk().await;
    let write = |driver: Arc<CosmosDriver>| async move {
        let result = create_order(
            &driver,
            "first",
            br#"{"id":"first","PK":"A"}"#.to_vec(),
            RequestHeadersAndOptions::for_tests(),
        )
        .await;
        assert_eq!(status_of(&result), 201);
    };
    tokio::join!(write(first.clone()), write(second.clone()));
    for emulator in [first_store, second_store] {
        emulator
            .store()
            .create_container("db", "orders", PartitionKeyDefinition::from("/partkey"));
    }
    crate::wire::forget_used_containers(&first);
    let refresh = |driver| {
        crate::wire::container_metadata::refresh_used_container(
            driver,
            "db".into(),
            "orders".into(),
            "replacement".into(),
            None,
            None,
        )
    };
    assert!(!refresh(first).await);
    assert!(refresh(second).await);
}

#[tokio::test]
async fn a_released_driver_forgets_the_containers_it_used() {
    let (emulator, driver, requests) = orders_on_pk().await;
    let first = create_order(
        &driver,
        "first",
        br#"{"id":"first","PK":"A"}"#.to_vec(),
        RequestHeadersAndOptions::for_tests(),
    )
    .await;
    assert_eq!(status_of(&first), 201);
    emulator
        .store()
        .create_container("db", "orders", PartitionKeyDefinition::from("/partkey"));

    crate::wire::forget_used_containers(&driver);
    let sent_before = requests.0.lock().unwrap().len();
    let replaced = crate::wire::container_metadata::refresh_used_container(
        driver,
        "db".into(),
        "orders".into(),
        "rid-from-container-read".into(),
        None,
        None,
    )
    .await;

    assert!(!replaced);
    assert_eq!(requests.0.lock().unwrap().len(), sent_before);
}

#[tokio::test]
async fn closing_a_client_forgets_the_containers_its_driver_used() {
    let (emulator, driver, requests) = orders_on_pk().await;
    let first = create_order(
        &driver,
        "first",
        br#"{"id":"first","PK":"A"}"#.to_vec(),
        RequestHeadersAndOptions::for_tests(),
    )
    .await;
    assert_eq!(status_of(&first), 201);
    emulator
        .store()
        .create_container("db", "orders", PartitionKeyDefinition::from("/partkey"));

    // A client holds its driver through a handle. Dropping the handle clears the record.
    drop(crate::runtime::DriverHandle::for_tests(driver.clone()));
    let sent_before = requests.0.lock().unwrap().len();
    let replaced = crate::wire::container_metadata::refresh_used_container(
        driver,
        "db".into(),
        "orders".into(),
        "rid-from-container-read".into(),
        None,
        None,
    )
    .await;

    assert!(!replaced);
    assert_eq!(requests.0.lock().unwrap().len(), sent_before);
}

#[tokio::test]
async fn a_write_right_after_a_recreate_is_sent_again_with_the_new_key_path() {
    use azure_data_cosmos_driver::fault_injection::{
        CustomResponseBuilder, FaultInjectionConditionBuilder, FaultInjectionResultBuilder,
        FaultInjectionRuleBuilder, FaultOperationType,
    };

    pyo3::Python::initialize();
    let (emulator, url) = single_region_emulator("recreate-write.emulator.local", "db", None);
    emulator
        .store()
        .create_container("db", "orders", PartitionKeyDefinition::from("/PK"));
    // The service answers a write that uses the old key path with 400 and
    // sub-status 1001. The emulator leaves out the sub-status, so this rule adds it.
    let key_mismatch = Arc::new(
        FaultInjectionRuleBuilder::new(
            "key path changed",
            FaultInjectionResultBuilder::new()
                .with_custom_response(
                    CustomResponseBuilder::new(azure_core::http::StatusCode::BadRequest)
                        .with_sub_status(1001)
                        .build(),
                )
                .build(),
        )
        .with_condition(
            FaultInjectionConditionBuilder::new()
                .with_operation_type(FaultOperationType::CreateItem)
                .build(),
        )
        .with_hit_limit(1)
        .build(),
    );
    key_mismatch.disable();
    let driver = connect(
        emulator.runtime_builder_with_fault_rules(vec![key_mismatch.clone()]),
        account(url),
    )
    .await;
    let first = create_order(
        &driver,
        "first",
        br#"{"id":"first","PK":"A"}"#.to_vec(),
        RequestHeadersAndOptions::for_tests(),
    )
    .await;
    assert_eq!(status_of(&first), 201);

    // Same name, new partition key path, and no refresh before the next write.
    emulator
        .store()
        .create_container("db", "orders", PartitionKeyDefinition::from("/partkey"));
    key_mismatch.enable();
    let second = create_order(
        &driver,
        "second",
        br#"{"id":"second","partkey":"B"}"#.to_vec(),
        RequestHeadersAndOptions::for_tests(),
    )
    .await;

    assert_eq!(key_mismatch.hit_count(), 1);
    assert_eq!(status_of(&second), 201);
}

#[tokio::test(start_paused = true)]
async fn refreshing_after_a_key_mismatch_uses_only_the_time_left() {
    use azure_data_cosmos_driver::fault_injection::{
        CustomResponseBuilder, FaultInjectionConditionBuilder, FaultInjectionResultBuilder,
        FaultInjectionRuleBuilder, FaultOperationType,
    };
    use std::time::Duration;

    pyo3::Python::initialize();
    let (emulator, url) = single_region_emulator("refresh-deadline.emulator.local", "db", None);
    emulator
        .store()
        .create_container("db", "orders", PartitionKeyDefinition::from("/pk"));
    let mismatch = Arc::new(
        FaultInjectionRuleBuilder::new(
            "delayed key mismatch",
            FaultInjectionResultBuilder::new()
                .with_delay(Duration::from_millis(600))
                .with_custom_response(
                    CustomResponseBuilder::new(azure_core::http::StatusCode::BadRequest)
                        .with_sub_status(1001)
                        .build(),
                )
                .build(),
        )
        .with_condition(
            FaultInjectionConditionBuilder::new()
                .with_operation_type(FaultOperationType::CreateItem)
                .build(),
        )
        .with_hit_limit(1)
        .build(),
    );
    let refresh = delay_rule(
        "slow metadata refresh",
        FaultOperationType::MetadataReadContainer,
        Duration::from_secs(3),
    );
    refresh.disable();
    mismatch.disable();
    let driver = connect(
        emulator.runtime_builder_with_fault_rules(vec![refresh.clone(), mismatch.clone()]),
        account(url),
    )
    .await;
    let seed = create_order(
        &driver,
        "seed",
        br#"{"id":"seed","pk":"A"}"#.to_vec(),
        RequestHeadersAndOptions::for_tests(),
    )
    .await;
    assert_eq!(status_of(&seed), 201);
    refresh.enable();
    mismatch.enable();

    let mut settings = RequestHeadersAndOptions::for_tests();
    settings.remaining_timeout = Some(Duration::from_secs(2));
    let result = timed_item_future(
        driver,
        ItemCall {
            container_link: "dbs/db/colls/orders",
            partition_key: BindingPartitionKey::Extract,
            request_settings: settings,
            target: "next".into(),
            body_bytes: br#"{"id":"next","pk":"B"}"#.to_vec(),
            operation_name: "create_item",
            honor_content_response: true,
            #[cfg(feature = "test-probes")]
            include_fault_diagnostics: false,
            build_op: |item, body| CosmosOperation::create_item(item).with_body(body),
        },
    )
    .unwrap()
    .await
    .expect("a failed refresh should preserve the original write response");
    assert!(is_partition_key_mismatch(&result));
    assert_eq!(mismatch.hit_count(), 1);
    assert_eq!(refresh.hit_count(), 1);
}
