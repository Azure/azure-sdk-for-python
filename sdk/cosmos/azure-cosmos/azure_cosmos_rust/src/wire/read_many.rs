// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Read known (partition key, ID) pairs. The first call plans the read; each
//! subsequent call consumes its cursor to advance the same plan by one page.

use super::{
    container_metadata::{metadata_error, remember_used_container},
    deadline::{
        check_before_send, deadline_error, driver_time_limit, parse_remaining_timeout,
        with_deadline,
    },
    driver_runner::{run_prepared_driver_operation_async, run_prepared_driver_operation_sync},
    partition_key_input::extract_partition_key,
    request::{
        build_operation_options, parse_container_link, with_request_ids, RequestHeadersAndOptions,
    },
    response::read_many_page,
    settings::extract_settings,
};
use crate::runtime::DriverHandle;
use azure_data_cosmos_driver::{
    driver::{CosmosDriver, OperationPlan},
    error::CosmosError,
    models::{ContainerReference, CosmosOperation, CosmosResponse, PartitionKey},
    options::{OperationOptions, PlanOptions},
    read_many::ItemScope,
};
use parking_lot::Mutex;
use pyo3::{exceptions::PyValueError, prelude::*, types::PyTuple};
use std::sync::Arc;

struct Progress {
    plan: OperationPlan,
    container: ContainerReference,
    options: OperationOptions,
}

/// A successful fetch hands Python a new single-use cursor. If a fetch is
/// cancelled after execution starts, the partly advanced plan cannot be replayed.
#[pyclass(name = "_ReadItemsCursor", module = "azure.cosmos._rust")]
pub(crate) struct ReadItemsCursor {
    prepared: Py<PyAny>,
    driver: Arc<CosmosDriver>,
    // The driver plan can move between threads but cannot be shared by reference.
    progress: Mutex<Option<Progress>>,
}

enum Request {
    First(
        String,
        String,
        Vec<(PartitionKey, String)>,
        Option<u32>,
        RequestHeadersAndOptions,
    ),
    Next(Progress),
}

impl Request {
    fn extract(
        prepared: &Bound<'_, PyAny>,
        cursor: Option<PyRefMut<'_, ReadItemsCursor>>,
        driver: &Arc<CosmosDriver>,
    ) -> PyResult<Self> {
        if let Some(mut cursor) = cursor {
            if !cursor.prepared.bind(prepared.py()).is(prepared)
                || !Arc::ptr_eq(&cursor.driver, driver)
            {
                return Err(PyValueError::new_err(
                    "read_items cursor does not match the request or client",
                ));
            }
            return cursor
                .progress
                .get_mut()
                .take()
                .map(Self::Next)
                .ok_or_else(|| {
                    PyValueError::new_err("read_items cursor has already been consumed")
                });
        }
        crate::ffi::validate_prepared_operation(prepared, "read_items")?;
        let link: String = prepared.getattr("container_link")?.extract()?;
        let (database, container) = parse_container_link(&link)?;
        let inputs = prepared.getattr("read_many_items")?;
        let inputs = inputs.cast::<PyTuple>()?;
        let mut items = Vec::with_capacity(inputs.len());
        for input in inputs.iter() {
            let key = extract_partition_key(&input)?
                .into_item_key()?
                .ok_or_else(|| {
                    PyValueError::new_err("read_items requires an explicit partition key")
                })?;
            let id: String = input.getattr("item_id")?.extract()?;
            if id.is_empty() {
                return Err(PyValueError::new_err(
                    "read_items requires a nonempty item ID",
                ));
            }
            items.push((key, id));
        }
        Ok(Self::First(
            database,
            container,
            items,
            prepared.getattr("max_fan_out")?.extract()?,
            extract_settings(prepared)?,
        ))
    }

    async fn page(
        self,
        driver: &Arc<CosmosDriver>,
        deadline: Option<tokio::time::Instant>,
    ) -> PyResult<Page> {
        let mut progress = match self {
            Self::Next(progress) => progress,
            Self::First(database, container_name, items, max_fan_out, settings) => {
                let resolution = || {
                    build_operation_options(
                        None,
                        settings.excluded_regions_value.clone(),
                        driver_time_limit(
                            deadline,
                            settings.configured_driver_timeout_policy.clone(),
                        ),
                        None,
                        None,
                        settings.utf8_decoding_mode,
                        Some(azure_data_cosmos_driver::options::ReadConsistencyStrategy::Default),
                        Default::default(),
                    )
                };
                let mut container = match driver
                    .resolve_container(&database, &container_name, resolution())
                    .await
                {
                    Ok(container) => container,
                    Err(error) => return Ok(Page::LookupFailed(error)),
                };
                // Shorter keys can be hierarchical prefixes. Let the driver plan them.
                let longest_key = items.iter().map(|(key, _)| key.len()).max().unwrap_or(0);
                if longest_key > container.partition_key_definition().paths().len() {
                    // A recreated container can have a different number of key paths.
                    check_before_send(deadline)?;
                    match driver
                        .refresh_container_if_recreated(&container, resolution())
                        .await
                    {
                        Ok(Some(replacement)) => container = replacement,
                        Ok(None) => {}
                        Err(error) => return Ok(Page::LookupFailed(error)),
                    }
                }
                let container = super::items::checked_partitioned_container(
                    driver,
                    container,
                    resolution(),
                    true,
                )
                .await?;
                if longest_key > container.partition_key_definition().paths().len() {
                    return Err(PyValueError::new_err(
                        "read_items partition key has more components than the container defines",
                    ));
                }
                remember_used_container(driver, &database, &container_name, &container);
                let options = build_operation_options(
                    None,
                    settings.excluded_regions_value,
                    settings.configured_driver_timeout_policy,
                    settings.availability_strategy,
                    settings.throughput_control,
                    settings.utf8_decoding_mode,
                    settings.read_consistency_strategy,
                    settings.custom_headers,
                );
                let operation = with_request_ids(
                    CosmosOperation::read_many(container.clone(), ItemScope::Items(items)),
                    settings.activity_header,
                    settings.session_header,
                );
                check_before_send(deadline)?;
                let mut plan_options = PlanOptions::default();
                if let Some(limit) = max_fan_out {
                    plan_options = plan_options.with_max_fan_out(limit);
                }
                let plan = match driver
                    .plan_operation(
                        operation,
                        &page_options(&options, deadline),
                        None,
                        &plan_options,
                    )
                    .await
                {
                    Ok(plan) => plan,
                    Err(error) => return Ok(Page::Failed(error)),
                };
                Progress {
                    plan,
                    container,
                    options,
                }
            }
        };
        check_before_send(deadline)?;
        match driver
            .execute_plan(
                &mut progress.plan,
                Some(progress.container.clone()),
                page_options(&progress.options, deadline),
            )
            .await
        {
            Ok(Some(page)) => Ok(Page::More(Box::new((progress, page)))),
            Ok(None) => Ok(Page::Done),
            Err(error) => Ok(Page::Failed(error)),
        }
    }
}

fn page_options(
    options: &OperationOptions,
    deadline: Option<tokio::time::Instant>,
) -> OperationOptions {
    let mut options = options.clone();
    options.end_to_end_latency_policy =
        driver_time_limit(deadline, options.end_to_end_latency_policy);
    options
}

enum Page {
    More(Box<(Progress, CosmosResponse)>),
    Done,
    Failed(CosmosError),
    LookupFailed(CosmosError),
}

type PageResult = PyResult<(Page, Arc<CosmosDriver>, Py<PyAny>)>;

fn finish(py: Python<'_>, result: PageResult) -> PyResult<Bound<'_, PyTuple>> {
    let (page, driver, prepared) = result?;
    let values = match page {
        Page::Done => [py.None(), py.None()],
        Page::LookupFailed(error) => return Err(metadata_error(py, error)),
        Page::Failed(error) => [
            py.None(),
            read_many_page(py, Err(error))?.into_any().unbind(),
        ],
        Page::More(page) => {
            let (progress, page) = *page;
            let cursor = Py::new(
                py,
                ReadItemsCursor {
                    prepared,
                    driver,
                    progress: Mutex::new(Some(progress)),
                },
            )?;
            [
                cursor.into_any(),
                read_many_page(py, Ok(page))?.into_any().unbind(),
            ]
        }
    };
    PyTuple::new(py, values)
}

fn prepare(
    driver: Arc<CosmosDriver>,
    prepared: &Bound<'_, PyAny>,
    cursor: Option<PyRefMut<'_, ReadItemsCursor>>,
    timeout_seconds: Option<f64>,
) -> PyResult<impl std::future::Future<Output = PageResult> + Send + 'static> {
    let deadline =
        parse_remaining_timeout(timeout_seconds)?.map(|t| tokio::time::Instant::now() + t);
    let request = Request::extract(prepared, cursor, &driver)?;
    let prepared = prepared.clone().unbind();
    Ok(async move {
        let page = Box::pin(with_deadline(deadline, request.page(&driver, deadline)))
            .await
            .map_err(deadline_error)??;
        Ok((page, driver, prepared))
    })
}

#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, cursor=None, timeout_seconds=None))]
pub(crate) fn read_items<'py>(
    py: Python<'py>,
    driver_handle: PyRef<'_, DriverHandle>,
    prepared: &Bound<'_, PyAny>,
    cursor: Option<PyRefMut<'_, ReadItemsCursor>>,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyTuple>> {
    run_prepared_driver_operation_sync(
        py,
        &driver_handle,
        "read_items",
        |driver| prepare(driver, prepared, cursor, timeout_seconds),
        finish,
    )
}

#[pyfunction]
#[pyo3(signature = (driver_handle, prepared, *, cursor=None, timeout_seconds=None))]
pub(crate) fn read_items_async<'py>(
    py: Python<'py>,
    driver_handle: PyRef<'_, DriverHandle>,
    prepared: &Bound<'_, PyAny>,
    cursor: Option<PyRefMut<'_, ReadItemsCursor>>,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyAny>> {
    run_prepared_driver_operation_async(
        py,
        &driver_handle,
        "read_items_async",
        |driver| prepare(driver, prepared, cursor, timeout_seconds),
        finish,
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    use azure_core::http::{headers::HeaderName, Method, Request as HttpRequest, Url};
    use azure_data_cosmos_driver::{
        fault_injection::{
            CustomResponseBuilder, FaultInjectionConditionBuilder, FaultInjectionResultBuilder,
            FaultInjectionRule, FaultInjectionRuleBuilder, FaultOperationType,
        },
        in_memory_emulator::{
            ContainerConfig, InMemoryEmulatorHttpClient, RequestObserver, VirtualAccountConfig,
            VirtualRegion,
        },
        models::{AccountReference, ItemReference, PartitionKeyDefinition},
        options::DriverOptions,
    };
    use std::sync::Mutex;

    #[derive(Debug, Default)]
    struct Requests(Mutex<Vec<(Method, Option<String>)>>);

    impl RequestObserver for Requests {
        fn on_request(&self, request: &HttpRequest) {
            if request.url().path().contains("/docs")
                && request
                    .headers()
                    .get_optional_str(&HeaderName::from_static(
                        "x-ms-cosmos-is-query-plan-request",
                    ))
                    .is_none()
            {
                let age = request
                    .headers()
                    .get_optional_str(&HeaderName::from_static("x-ms-dedicatedgateway-max-age"));
                self.0
                    .lock()
                    .unwrap()
                    .push((request.method(), age.map(str::to_owned)));
            }
        }
    }

    async fn seeded_driver(
        faults: Vec<Arc<FaultInjectionRule>>,
    ) -> (
        Arc<CosmosDriver>,
        Arc<Requests>,
        Arc<InMemoryEmulatorHttpClient>,
    ) {
        pyo3::Python::initialize();
        let url = Url::parse("https://read-many.emulator.local").unwrap();
        let observed = Arc::new(Requests::default());
        let emulator = Arc::new(
            InMemoryEmulatorHttpClient::new(
                VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())])
                    .unwrap(),
            )
            .with_request_observer(observed.clone()),
        );
        emulator.store().create_database("db");
        emulator.store().create_container_with_config(
            "db",
            "c",
            PartitionKeyDefinition::from("/pk"),
            ContainerConfig::new()
                .with_partition_count(1)
                .build()
                .unwrap(),
        );
        let driver = emulator
            .runtime_builder_with_fault_rules(faults)
            .build()
            .await
            .unwrap()
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
                    .build(),
            )
            .await
            .unwrap();
        let container = driver
            .resolve_container("db", "c", Default::default())
            .await
            .unwrap();
        for id in ["a", "b", "c"] {
            let item = ItemReference::from_name(&container, PartitionKey::from("P"), id);
            driver
                .execute_singleton_operation(
                    CosmosOperation::create_item(item).with_body(
                        serde_json::to_vec(&serde_json::json!({"id":id,"pk":"P"})).unwrap(),
                    ),
                    Default::default(),
                )
                .await
                .unwrap();
        }
        (driver, observed, emulator)
    }

    #[tokio::test]
    async fn read_many_limits_physical_partitions_before_sending_data_requests() {
        use azure_data_cosmos_driver::error::status_codes::CLIENT_CROSS_PARTITION_FAN_OUT_EXCEEDED;
        let (driver, observed, emulator) = seeded_driver(Vec::new()).await;
        for width in [100, 101] {
            let name = format!("ranges{width}");
            emulator.store().create_container_with_config(
                "db",
                &name,
                PartitionKeyDefinition::from("/pk"),
                ContainerConfig::new()
                    .with_partition_count(width)
                    .build()
                    .unwrap(),
            );
            for (limit, rejected) in [
                (Some(width - 1), true),
                (None, width > 100),
                (Some(width), false),
            ] {
                let items = (0..4096)
                    .map(|i| (PartitionKey::from(format!("key{i}")), "id".into()))
                    .collect();
                let request = Request::First(
                    "db".into(),
                    name.clone(),
                    items,
                    limit,
                    RequestHeadersAndOptions::for_tests(),
                );
                observed.0.lock().unwrap().clear();
                let page = request.page(&driver, None).await.unwrap();
                if rejected {
                    let Page::Failed(error) = page else {
                        panic!("expected planner rejection")
                    };
                    assert_eq!(error.status(), CLIENT_CROSS_PARTITION_FAN_OUT_EXCEEDED);
                    assert!(observed.0.lock().unwrap().is_empty());
                } else {
                    assert!(matches!(page, Page::More(_) | Page::Done));
                    assert!(!observed.0.lock().unwrap().is_empty());
                }
            }
        }
    }

    #[tokio::test]
    async fn read_many_steps_use_remaining_time_without_changing_cursor_options() {
        use std::time::Duration;
        tokio::time::pause();
        let mut options = OperationOptions::default();
        let configured = Duration::from_secs(3);
        options.end_to_end_latency_policy = Some(
            azure_data_cosmos_driver::options::EndToEndOperationLatencyPolicy::new(configured),
        );
        let deadline = Some(tokio::time::Instant::now() + Duration::from_secs(5));
        assert_eq!(
            page_options(&options, deadline)
                .end_to_end_latency_policy
                .unwrap()
                .timeout(),
            configured
        );
        tokio::time::advance(Duration::from_secs(4)).await;
        assert!(
            page_options(&options, deadline)
                .end_to_end_latency_policy
                .unwrap()
                .timeout()
                <= Duration::from_secs(1)
        );
        assert_eq!(
            page_options(&options, None)
                .end_to_end_latency_policy
                .unwrap()
                .timeout(),
            configured
        );
    }

    #[tokio::test]
    async fn container_read_refreshes_a_container_used_only_for_read_many() {
        let (driver, _, emulator) = seeded_driver(Vec::new()).await;
        let read = || {
            Request::First(
                "db".into(),
                "c".into(),
                vec![(PartitionKey::from("P"), "a".into())],
                None,
                RequestHeadersAndOptions::for_tests(),
            )
        };
        assert!(matches!(
            read().page(&driver, None).await.unwrap(),
            Page::More(_)
        ));
        emulator
            .store()
            .create_container("db", "c", PartitionKeyDefinition::from("/new"));
        assert!(
            crate::wire::container_metadata::refresh_used_container(
                driver.clone(),
                "db".into(),
                "c".into(),
                "rid-from-container-read".into(),
                None,
                None,
            )
            .await
        );
        let container = driver
            .resolve_container("db", "c", Default::default())
            .await
            .unwrap();
        assert_eq!(container.partition_key_definition().paths(), &["/new"]);
    }

    #[tokio::test]
    async fn recovered_page_returns_items_from_the_recreated_container() {
        assert_recreated_read(
            PartitionKeyDefinition::from("/new_key"),
            PartitionKey::from("P"),
        )
        .await;
    }

    #[tokio::test]
    async fn read_many_refreshes_a_recreated_container_before_rejecting_a_longer_key() {
        use azure_data_cosmos_driver::models::{PartitionKeyKind, PartitionKeyVersion};

        let definition = PartitionKeyDefinition::new(vec!["/new_key".into(), "/region".into()])
            .with_kind(PartitionKeyKind::MultiHash)
            .with_version(PartitionKeyVersion::V2);
        let key = PartitionKey::try_from(vec!["P".into(), "West".into()]).unwrap();
        assert_recreated_read(definition, key).await;
    }

    async fn assert_recreated_read(definition: PartitionKeyDefinition, key: PartitionKey) {
        let (reader, _, emulator) = seeded_driver(Vec::new()).await;
        emulator.store().create_container("db", "c", definition);
        let writer = emulator
            .runtime_builder()
            .build()
            .await
            .unwrap()
            .create_driver(DriverOptions::builder(reader.account().clone()).build())
            .await
            .unwrap();
        let current = writer
            .resolve_container("db", "c", Default::default())
            .await
            .unwrap();
        let item = ItemReference::from_name(&current, key.clone(), "new");
        writer
            .execute_singleton_operation(
                CosmosOperation::create_item(item)
                    .with_body(br#"{"id":"new","new_key":"P","region":"West"}"#.to_vec()),
                Default::default(),
            )
            .await
            .unwrap();

        let request = Request::First(
            "db".into(),
            "c".into(),
            vec![(key.clone(), "new".into()), (key, "absent".into())],
            None,
            RequestHeadersAndOptions::for_tests(),
        );
        let page = match request.page(&reader, None).await.unwrap() {
            Page::More(page) => page,
            Page::Failed(error) | Page::LookupFailed(error) => panic!("read failed: {error}"),
            Page::Done => panic!("expected a recovered page"),
        };
        Python::attach(|py| {
            let tuple = finish(py, Ok((Page::More(page), reader, py.None()))).unwrap();
            let body: Vec<u8> = tuple
                .get_item(1)
                .unwrap()
                .get_item(3)
                .unwrap()
                .extract()
                .unwrap();
            let envelope: serde_json::Value = serde_json::from_slice(&body).unwrap();
            let rows = envelope["Documents"].as_array().unwrap();
            assert_eq!(rows.len(), 1);
            assert_eq!(rows[0]["id"], "new");
            assert_eq!(rows[0]["new_key"], "P");
        });
    }

    #[tokio::test]
    async fn read_many_reuses_one_plan_and_sends_cache_age_on_each_data_request() {
        let (driver, observed, _) = seeded_driver(Vec::new()).await;
        for (ids, method, found) in [
            (vec!["a"], Method::Get, vec!["a"]),
            (
                vec!["a", "b", "missing", "c"],
                Method::Post,
                vec!["a", "b", "c"],
            ),
        ] {
            observed.0.lock().unwrap().clear();
            let mut settings = RequestHeadersAndOptions::for_tests();
            settings.custom_headers.insert(
                HeaderName::from_static("x-ms-dedicatedgateway-max-age"),
                "500".into(),
            );
            settings
                .custom_headers
                .insert(HeaderName::from_static("x-ms-max-item-count"), "1".into());
            let mut request = Request::First(
                "db".into(),
                "c".into(),
                ids.into_iter()
                    .map(|id| (PartitionKey::from("P"), id.into()))
                    .collect(),
                None,
                settings,
            );
            let mut rows = vec![];
            loop {
                match request.page(&driver, None).await.unwrap() {
                    Page::More(page) => {
                        let (progress, response) = *page;
                        Python::attach(|py| {
                            let tuple = read_many_page(py, Ok(response)).unwrap();
                            let body: Vec<u8> = tuple.get_item(3).unwrap().extract().unwrap();
                            let envelope: serde_json::Value =
                                serde_json::from_slice(&body).unwrap();
                            for row in envelope["Documents"].as_array().unwrap() {
                                rows.push(row["id"].as_str().unwrap().to_owned());
                            }
                        });
                        request = Request::Next(progress);
                    }
                    Page::Done => break,
                    Page::Failed(error) | Page::LookupFailed(error) => {
                        panic!("read failed: {error}")
                    }
                }
            }
            rows.sort();
            assert_eq!(rows, found);
            let requests = observed.0.lock().unwrap();
            assert!(requests.len() >= found.len());
            assert!(requests
                .iter()
                .all(|(m, age)| *m == method && age.as_deref() == Some("500")));
        }
        let wrong_width = Request::First(
            "db".into(),
            "c".into(),
            vec![(
                PartitionKey::try_from(vec!["1".into(), "2".into()]).unwrap(),
                "a".into(),
            )],
            None,
            RequestHeadersAndOptions::for_tests(),
        );
        assert!(wrong_width
            .page(&driver, None)
            .await
            .err()
            .unwrap()
            .to_string()
            .contains("more components"));
    }

    #[tokio::test]
    async fn read_many_recovers_from_throttling_and_partition_range_gone() {
        for (status, sub_status) in [(429_u16, 0), (410, 1002)] {
            let response = CustomResponseBuilder::new(azure_core::http::StatusCode::from(status))
                .with_sub_status(sub_status)
                .with_header("x-ms-request-charge", "2")
                .with_header("x-ms-retry-after-ms", "1")
                .build();
            let rule = Arc::new(
                FaultInjectionRuleBuilder::new(
                    "read-many fault",
                    FaultInjectionResultBuilder::new()
                        .with_probability(1.0)
                        .with_custom_response(response)
                        .build(),
                )
                .with_condition(
                    FaultInjectionConditionBuilder::new()
                        .with_operation_type(FaultOperationType::QueryItem)
                        .build(),
                )
                .with_hit_limit(1)
                .build(),
            );
            let (driver, _, _) = seeded_driver(vec![rule.clone()]).await;
            let mut settings = RequestHeadersAndOptions::for_tests();
            settings
                .custom_headers
                .insert(HeaderName::from_static("x-ms-max-item-count"), "1".into());
            let mut request = Request::First(
                "db".into(),
                "c".into(),
                ["a", "b"]
                    .iter()
                    .map(|id| (PartitionKey::from("P"), id.to_string()))
                    .collect(),
                None,
                settings,
            );
            let mut rows = vec![];
            loop {
                match request.page(&driver, None).await.unwrap() {
                    Page::More(page) => {
                        let (progress, response) = *page;
                        let terminal = f64::from(response.headers().request_charge.unwrap());
                        let expected = terminal + if rows.is_empty() { 2.0 } else { 0.0 };
                        let items = Python::attach(|py| {
                            let tuple = read_many_page(py, Ok(response)).unwrap();
                            let charge: String = tuple
                                .get_item(2)
                                .unwrap()
                                .get_item("x-ms-request-charge")
                                .unwrap()
                                .extract()
                                .unwrap();
                            assert_eq!(charge.parse::<f64>().unwrap(), expected);
                            let body: Vec<u8> = tuple.get_item(3).unwrap().extract().unwrap();
                            let body: serde_json::Value = serde_json::from_slice(&body).unwrap();
                            body["Documents"].as_array().unwrap().clone()
                        });
                        rows.extend(
                            items
                                .into_iter()
                                .map(|item| item["id"].as_str().unwrap().to_string()),
                        );
                        request = Request::Next(progress);
                    }
                    Page::Done => break,
                    Page::Failed(error) | Page::LookupFailed(error) => {
                        panic!("read failed: {error}")
                    }
                }
            }
            rows.sort();
            assert_eq!(rows, ["a", "b"]);
            assert_eq!(rule.hit_count(), 1);
        }
    }
}
