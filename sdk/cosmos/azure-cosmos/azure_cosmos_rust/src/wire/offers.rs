// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Throughput operations for databases and containers.
//!
//! Reading throughput runs an offer query and collects every page into one
//! response. Replacing throughput sends the new offer and returns the updated
//! offer.

use std::sync::Arc;

use pyo3::prelude::*;
use pyo3::types::PyTuple;

use azure_core::http::headers::{HeaderName, HeaderValue};
use azure_data_cosmos_driver::{
    diagnostics::DiagnosticsContext,
    driver::CosmosDriver,
    error::{status_codes, CosmosError, CosmosErrorBuilder, CosmosStatus},
    models::{CosmosOperation, CosmosResponse},
    options::{ContentResponseOnWrite, PlanOptions},
};

use super::deadline::{parse_remaining_timeout, with_deadline, with_timeout_error};
use super::driver_runner::{run_driver_operation_async, run_driver_operation_sync};
use super::request::{build_operation_options, with_request_ids, RequestHeadersAndOptions};
use super::response::{tuple_from_offer_feed_result, tuple_from_result};

/// Read throughput. Used by `get_throughput` on `DatabaseProxy` and
/// `ContainerProxy`.
pub(crate) fn run_get_throughput_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    body_bytes: Vec<u8>,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyTuple>> {
    let deadline =
        parse_remaining_timeout(timeout_seconds)?.map(|t| tokio::time::Instant::now() + t);
    run_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| read_all_offer_pages(driver, modifiers, body_bytes, deadline),
        tuple_from_offer_feed_result,
    )
}

/// Async form of `run_get_throughput_operation`. Returns an awaitable that gives
/// the same result.
pub(crate) fn run_get_throughput_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    body_bytes: Vec<u8>,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyAny>> {
    let deadline =
        parse_remaining_timeout(timeout_seconds)?.map(|t| tokio::time::Instant::now() + t);
    run_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| read_all_offer_pages(driver, modifiers, body_bytes, deadline),
        tuple_from_offer_feed_result,
    )
}

pub(crate) fn run_offer_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    offer_id: String,
    body_bytes: Option<Vec<u8>>,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyTuple>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_timeout_error(
                timeout,
                send_offer(driver, modifiers, offer_id, body_bytes),
                "Offer request timed out",
            )
        },
        |py, result| tuple_from_result(py, result?),
    )
}

pub(crate) fn run_offer_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    offer_id: String,
    body_bytes: Option<Vec<u8>>,
    operation_name: &str,
    timeout_seconds: Option<f64>,
) -> PyResult<Bound<'py, PyAny>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_timeout_error(
                timeout,
                send_offer(driver, modifiers, offer_id, body_bytes),
                "Offer request timed out",
            )
        },
        |py, result| tuple_from_result(py, result?),
    )
}

#[derive(Debug)]
pub(super) struct OfferQueryError {
    pub error: CosmosError,
    pub charge_complete: bool,
}

impl From<CosmosError> for OfferQueryError {
    fn from(error: CosmosError) -> Self {
        let charge_complete = error
            .response()
            .is_none_or(|response| response.headers().request_charge.is_some());
        Self {
            error,
            charge_complete,
        }
    }
}

/// Send the offer query and read every page. The query `Content-Type` and
/// `x-ms-documentdb-isquery` headers are added only if the request does not
/// already set them.
async fn read_all_offer_pages(
    driver: Arc<CosmosDriver>,
    modifiers: RequestHeadersAndOptions,
    body_bytes: Vec<u8>,
    deadline: Option<tokio::time::Instant>,
) -> Result<Vec<CosmosResponse>, OfferQueryError> {
    let account = driver.account().clone();
    let op = with_request_ids(
        CosmosOperation::query_offers(account).with_body(body_bytes),
        modifiers.activity_header,
        modifiers.session_header,
    );

    let mut custom_headers = modifiers.custom_headers;
    custom_headers
        .entry(HeaderName::from_static("content-type"))
        .or_insert_with(|| HeaderValue::from("application/query+json".to_string()));
    custom_headers
        .entry(HeaderName::from_static("x-ms-documentdb-isquery"))
        .or_insert_with(|| HeaderValue::from("true".to_string()));

    let options = build_operation_options(
        None,
        modifiers.excluded_regions_value,
        modifiers.configured_driver_timeout_policy,
        modifiers.availability_strategy,
        modifiers.throughput_control,
        modifiers.utf8_decoding_mode,
        modifiers.read_consistency_strategy,
        custom_headers,
    );
    let mut responses = Vec::new();
    let timed_out = |_| {
        CosmosError::builder()
            .with_status(
                CosmosStatus::new(azure_core::http::StatusCode::RequestTimeout)
                    .with_sub_status(status_codes::substatus::CLIENT_OPERATION_TIMEOUT.value()),
            )
            .with_message("Offer read timed out")
            .build()
    };
    let mut plan = with_deadline(
        deadline,
        driver.plan_operation(op, &options, None, &PlanOptions::default()),
    )
    .await
    .map_err(timed_out)??;
    loop {
        let page = with_deadline(
            deadline,
            driver.execute_plan(&mut plan, None, options.clone()),
        )
        .await
        .map_err(timed_out)
        .and_then(|result| result);
        match page {
            Ok(Some(response)) => responses.push(response),
            Ok(None) => return Ok(responses),
            Err(error) if responses.is_empty() => return Err(error.into()),
            Err(error) => {
                let mut sources: Vec<_> =
                    responses.iter().map(CosmosResponse::diagnostics).collect();
                sources.extend(error.diagnostics());
                let Some(total) = DiagnosticsContext::aggregate_sub_operations(&sources) else {
                    return Err(OfferQueryError {
                        error,
                        charge_complete: false,
                    });
                };
                let mut failure = OfferQueryError::from(error);
                failure.charge_complete &= responses
                    .iter()
                    .all(|r| r.headers().request_charge.is_some());
                failure.error = CosmosErrorBuilder::from_error(failure.error)
                    .with_diagnostics(Arc::new(total))
                    .build();
                return Err(failure);
            }
        }
    }
}

async fn send_offer(
    driver: Arc<CosmosDriver>,
    modifiers: RequestHeadersAndOptions,
    offer_id: String,
    body_bytes: Option<Vec<u8>>,
) -> Result<CosmosResponse, CosmosError> {
    let account = driver.account().clone();
    let (operation, content_response) = match body_bytes {
        Some(body) => (
            CosmosOperation::replace_offer(account, offer_id).with_body(body),
            Some(ContentResponseOnWrite::Enabled),
        ),
        None => (CosmosOperation::read_offer(account, offer_id), None),
    };
    let op = with_request_ids(
        operation,
        modifiers.activity_header,
        modifiers.session_header,
    );

    let options = build_operation_options(
        content_response,
        modifiers.excluded_regions_value,
        modifiers.configured_driver_timeout_policy,
        modifiers.availability_strategy,
        modifiers.throughput_control,
        modifiers.utf8_decoding_mode,
        None,
        modifiers.custom_headers,
    );
    driver.execute_singleton_operation(op, options).await
}

#[cfg(test)]
mod tests {
    use super::*;

    use azure_core::http::{StatusCode, Url};
    use azure_data_cosmos_driver::{
        fault_injection::{
            CustomResponse, CustomResponseBuilder, FaultInjectionResultBuilder, FaultInjectionRule,
            FaultInjectionRuleBuilder,
        },
        in_memory_emulator::{InMemoryEmulatorHttpClient, VirtualAccountConfig, VirtualRegion},
        models::AccountReference,
        options::DriverOptions,
    };
    use pyo3::types::PyBytes;

    fn page(
        status: StatusCode,
        body: &str,
        continuation: Option<&str>,
        charge: &str,
    ) -> CustomResponse {
        let mut response = CustomResponseBuilder::new(status)
            .with_header("x-ms-request-charge", charge.to_owned())
            .with_header("etag", format!("page-{charge}"))
            .with_body(body.as_bytes().to_vec());
        if let Some(token) = continuation {
            response = response.with_header("x-ms-continuation", token.to_owned());
        }
        response.build()
    }

    async fn setup(
        pages: Vec<CustomResponse>,
    ) -> (Arc<CosmosDriver>, Vec<Arc<FaultInjectionRule>>) {
        setup_with_delay(pages, std::time::Duration::ZERO).await
    }

    async fn setup_with_delay(
        pages: Vec<CustomResponse>,
        delay: std::time::Duration,
    ) -> (Arc<CosmosDriver>, Vec<Arc<FaultInjectionRule>>) {
        pyo3::prepare_freethreaded_python();
        let url = Url::parse("https://offers.emulator.local").unwrap();
        let emulator = Arc::new(InMemoryEmulatorHttpClient::new(
            VirtualAccountConfig::new(vec![VirtualRegion::new("East US", url.clone())]).unwrap(),
        ));
        let rules: Vec<_> = pages
            .into_iter()
            .enumerate()
            .map(|(index, response)| {
                let rule = Arc::new(
                    FaultInjectionRuleBuilder::new(
                        format!("offer-page-{index}"),
                        FaultInjectionResultBuilder::new()
                            .with_delay(delay)
                            .with_custom_response(response)
                            .build(),
                    )
                    .with_hit_limit(1)
                    .build(),
                );
                rule.disable();
                rule
            })
            .collect();
        let runtime = emulator
            .runtime_builder_with_fault_rules(rules.clone())
            .build()
            .await
            .unwrap();
        let driver = runtime
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(url, "ZW11bGF0b3Ita2V5"))
                    .build(),
            )
            .await
            .unwrap();
        for rule in &rules {
            rule.enable();
        }
        (driver, rules)
    }

    #[tokio::test]
    async fn offer_lookup_reports_a_timeout_whichever_deadline_expires_first() {
        use azure_data_cosmos_driver::options::EndToEndOperationLatencyPolicy;
        use std::time::Duration;

        for binding_ms in [100, 1500] {
            let (driver, rules) = setup_with_delay(
                vec![page(StatusCode::Ok, r#"{"Offers":[]}"#, None, "1")],
                Duration::from_secs(3),
            )
            .await;
            let mut modifiers = RequestHeadersAndOptions::for_tests();
            modifiers.configured_driver_timeout_policy =
                Some(EndToEndOperationLatencyPolicy::new(Duration::from_secs(1)));
            let result = read_all_offer_pages(
                driver,
                modifiers,
                br#"{"query":"SELECT * FROM c"}"#.to_vec(),
                Some(tokio::time::Instant::now() + Duration::from_millis(binding_ms)),
            )
            .await;
            assert_eq!(rules[0].hit_count(), 1);
            Python::with_gil(|py| {
                let error = tuple_from_offer_feed_result(py, result).unwrap_err();
                assert!(error.is_instance_of::<pyo3::exceptions::PyTimeoutError>(py));
            });
        }
    }

    #[tokio::test]
    async fn drains_empty_and_nonempty_offer_pages_and_keeps_final_headers() {
        let (driver, rules) = setup(vec![
            page(StatusCode::Ok, r#"{"Offers":[]}"#, Some("second"), "1"),
            page(StatusCode::Ok, r#"{"Offers":[{"id":"a","content":{"offerThroughput":4000}}]}"#, Some("third"), "2"),
            page(StatusCode::Ok, r#"{"Offers":[{"id":"b","content":{"offerAutopilotSettings":{"maxThroughput":10000}}}]}"#, None, "3"),
        ]).await;
        let result = read_all_offer_pages(
            driver,
            RequestHeadersAndOptions::for_tests(),
            br#"{"query":"SELECT * FROM c"}"#.to_vec(),
            None,
        )
        .await;
        assert!(rules.iter().all(|rule| rule.hit_count() == 1));
        Python::with_gil(|py| {
            let response = tuple_from_offer_feed_result(py, result).unwrap();
            let bytes = response.get_item(3).unwrap();
            let body: serde_json::Value =
                serde_json::from_slice(bytes.downcast::<PyBytes>().unwrap().as_bytes()).unwrap();
            assert_eq!(body["Offers"].as_array().unwrap().len(), 2);
            assert_eq!(body["Offers"][0]["content"]["offerThroughput"], 4000);
            assert_eq!(
                body["Offers"][1]["content"]["offerAutopilotSettings"]["maxThroughput"],
                10000
            );
            let headers = response.get_item(2).unwrap();
            assert_eq!(
                headers
                    .get_item("etag")
                    .unwrap()
                    .extract::<String>()
                    .unwrap(),
                "page-3"
            );
            assert_eq!(
                headers
                    .get_item("x-ms-request-charge")
                    .unwrap()
                    .extract::<String>()
                    .unwrap(),
                "3"
            );
            let diagnostics = response.get_item(4).unwrap();
            assert_eq!(
                diagnostics.get_item(0).unwrap().extract::<usize>().unwrap(),
                3
            );
            assert_eq!(
                diagnostics
                    .get_item(4)
                    .unwrap()
                    .extract::<String>()
                    .unwrap(),
                "6"
            );
        });
    }

    #[tokio::test]
    async fn missing_offer_page_charge_is_not_replaced_by_the_final_charge() {
        for status in [StatusCode::Ok, StatusCode::Forbidden] {
            let first = CustomResponseBuilder::new(StatusCode::Ok)
                .with_header("x-ms-continuation", "second".to_owned())
                .with_body(br#"{"Offers":[]}"#.to_vec())
                .build();
            let (driver, _) = setup(vec![first, page(status, r#"{"Offers":[]}"#, None, "2")]).await;
            let result = read_all_offer_pages(
                driver,
                RequestHeadersAndOptions::for_tests(),
                br#"{"query":"SELECT * FROM c"}"#.to_vec(),
                None,
            )
            .await;
            Python::with_gil(|py| {
                let response = tuple_from_offer_feed_result(py, result).unwrap();
                let headers = response.get_item(2).unwrap();
                assert_eq!(
                    headers
                        .get_item("etag")
                        .unwrap()
                        .extract::<String>()
                        .unwrap(),
                    "page-2"
                );
                assert_eq!(
                    headers
                        .get_item("x-ms-request-charge")
                        .unwrap()
                        .extract::<String>()
                        .unwrap(),
                    "2"
                );
                assert!(response.get_item(4).unwrap().get_item(4).unwrap().is_none());
            });
        }
    }

    #[tokio::test]
    async fn offer_timeout_keeps_charges_from_completed_pages() {
        let (driver, _) = setup(vec![page(StatusCode::Ok, r#"{"Offers":[]}"#, None, "2")]).await;
        let pages = read_all_offer_pages(
            driver,
            RequestHeadersAndOptions::for_tests(),
            br#"{"query":"SELECT * FROM c"}"#.to_vec(),
            None,
        )
        .await
        .unwrap();
        let error = CosmosError::builder()
            .with_status(
                CosmosStatus::new(StatusCode::RequestTimeout)
                    .with_sub_status(status_codes::substatus::CLIENT_OPERATION_TIMEOUT.value()),
            )
            .with_diagnostics(pages[0].diagnostics())
            .build();
        Python::with_gil(|py| {
            let timeout = tuple_from_offer_feed_result(py, Err(error.into())).unwrap_err();
            assert!(timeout.is_instance_of::<pyo3::exceptions::PyTimeoutError>(py));
            let (charge, requests): (String, usize) = timeout
                .value_bound(py)
                .getattr("_cosmos_offer_metrics")
                .unwrap()
                .extract()
                .unwrap();
            assert_eq!(charge, "2");
            assert!(requests > 0);
        });
    }

    #[tokio::test]
    async fn accepted_replacement_can_have_an_empty_body() {
        let (driver, _) = setup(vec![page(StatusCode::Accepted, "", None, "1")]).await;
        let result = send_offer(
            driver,
            RequestHeadersAndOptions::for_tests(),
            "AAAAAA==".to_owned(),
            Some(br#"{"id":"AAAAAA==","content":{"offerThroughput":500}}"#.to_vec()),
        )
        .await;
        Python::with_gil(|py| {
            let response = tuple_from_result(py, result).unwrap();
            assert_eq!(response.get_item(0).unwrap().extract::<u16>().unwrap(), 202);
            assert!(response.get_item(3).unwrap().is_empty().unwrap());
        });
    }

    #[tokio::test]
    async fn direct_offer_read_preserves_pending_header() {
        let pending = CustomResponseBuilder::new(StatusCode::Ok)
            .with_header("x-ms-offer-replace-pending", "true".to_owned())
            .with_body(b"{}".to_vec())
            .build();
        let (driver, rules) = setup(vec![pending]).await;
        let result = send_offer(
            driver,
            RequestHeadersAndOptions::for_tests(),
            "AAAAAA==".to_owned(),
            None,
        )
        .await;
        assert_eq!(rules[0].hit_count(), 1);
        Python::with_gil(|py| {
            let response = tuple_from_result(py, result).unwrap();
            let headers = response.get_item(2).unwrap();
            let value = headers
                .get_item("x-ms-offer-replace-pending")
                .unwrap()
                .extract::<String>()
                .unwrap();
            assert!(value.eq_ignore_ascii_case("true"));
        });
    }

    #[tokio::test]
    async fn replacement_returns_manual_and_autoscale_content() {
        for body in [
            r#"{"id":"AAAAAA==","content":{"offerThroughput":500}}"#,
            r#"{"id":"AAAAAA==","content":{"offerAutopilotSettings":{"maxThroughput":10000}}}"#,
        ] {
            let (driver, rules) = setup(vec![page(StatusCode::Ok, body, None, "2")]).await;
            let result = send_offer(
                driver,
                RequestHeadersAndOptions::for_tests(),
                "AAAAAA==".to_owned(),
                Some(body.as_bytes().to_vec()),
            )
            .await;
            assert_eq!(rules[0].hit_count(), 1);
            Python::with_gil(|py| {
                let response = tuple_from_result(py, result).unwrap();
                assert_eq!(response.get_item(0).unwrap().extract::<u16>().unwrap(), 200);
                let bytes = response.get_item(3).unwrap();
                let actual: serde_json::Value =
                    serde_json::from_slice(bytes.downcast::<PyBytes>().unwrap().as_bytes())
                        .unwrap();
                assert_eq!(
                    actual,
                    serde_json::from_str::<serde_json::Value>(body).unwrap()
                );
            });
        }
    }

    #[tokio::test]
    async fn replacement_service_failure_keeps_status_and_headers() {
        let (driver, rules) = setup(vec![page(
            StatusCode::Forbidden,
            r#"{"code":"Forbidden","message":"denied"}"#,
            None,
            "2",
        )])
        .await;
        let result = send_offer(
            driver,
            RequestHeadersAndOptions::for_tests(),
            "AAAAAA==".to_owned(),
            Some(br#"{"id":"AAAAAA==","content":{"offerThroughput":500}}"#.to_vec()),
        )
        .await;
        assert!(result.is_err());
        assert_eq!(rules[0].hit_count(), 1);
        Python::with_gil(|py| {
            let response = tuple_from_result(py, result).unwrap();
            assert_eq!(response.get_item(0).unwrap().extract::<u16>().unwrap(), 403);
            assert_eq!(
                response
                    .get_item(2)
                    .unwrap()
                    .get_item("etag")
                    .unwrap()
                    .extract::<String>()
                    .unwrap(),
                "page-2",
            );
        });
    }

    #[tokio::test]
    async fn later_offer_failure_does_not_return_partial_success() {
        let (driver, rules) = setup(vec![
            page(
                StatusCode::Ok,
                r#"{"Offers":[{"id":"a"}]}"#,
                Some("second"),
                "1",
            ),
            page(
                StatusCode::Forbidden,
                r#"{"code":"Forbidden","message":"second page denied"}"#,
                None,
                "2",
            ),
        ])
        .await;
        let result = read_all_offer_pages(
            driver,
            RequestHeadersAndOptions::for_tests(),
            br#"{"query":"SELECT * FROM c"}"#.to_vec(),
            None,
        )
        .await;
        assert!(result.is_err());
        assert!(rules.iter().all(|rule| rule.hit_count() == 1));
        Python::with_gil(|py| {
            let response = tuple_from_offer_feed_result(py, result).unwrap();
            assert_eq!(response.get_item(0).unwrap().extract::<u16>().unwrap(), 403);
            let diagnostics = response.get_item(4).unwrap();
            assert_eq!(
                diagnostics.get_item(0).unwrap().extract::<usize>().unwrap(),
                2
            );
            assert_eq!(
                diagnostics
                    .get_item(4)
                    .unwrap()
                    .extract::<String>()
                    .unwrap(),
                "3"
            );
            assert_eq!(
                response
                    .get_item(2)
                    .unwrap()
                    .get_item("x-ms-request-charge")
                    .unwrap()
                    .extract::<String>()
                    .unwrap(),
                "2"
            );
            assert_eq!(
                response
                    .get_item(2)
                    .unwrap()
                    .get_item("etag")
                    .unwrap()
                    .extract::<String>()
                    .unwrap(),
                "page-2"
            );
        });
    }

    #[tokio::test]
    async fn empty_final_offer_page_is_a_complete_empty_result() {
        let (driver, rules) =
            setup(vec![page(StatusCode::Ok, r#"{"Offers":[]}"#, None, "1")]).await;
        let result = read_all_offer_pages(
            driver,
            RequestHeadersAndOptions::for_tests(),
            br#"{"query":"SELECT * FROM c"}"#.to_vec(),
            None,
        )
        .await;
        assert_eq!(rules[0].hit_count(), 1);
        Python::with_gil(|py| {
            let response = tuple_from_offer_feed_result(py, result).unwrap();
            let bytes = response.get_item(3).unwrap();
            let body: serde_json::Value =
                serde_json::from_slice(bytes.downcast::<PyBytes>().unwrap().as_bytes()).unwrap();
            assert_eq!(body, serde_json::json!({"Offers":[]}));
        });
    }

    #[tokio::test]
    async fn malformed_later_offer_page_cannot_be_partial_success() {
        let (driver, _) = setup(vec![
            page(
                StatusCode::Ok,
                r#"{"Offers":[{"id":"a"}]}"#,
                Some("second"),
                "1",
            ),
            page(StatusCode::Ok, r#"{"Offers":"invalid"}"#, None, "2"),
        ])
        .await;
        let result = read_all_offer_pages(
            driver,
            RequestHeadersAndOptions::for_tests(),
            br#"{"query":"SELECT * FROM c"}"#.to_vec(),
            None,
        )
        .await;
        Python::with_gil(|py| match result {
            Err(_) => {}
            Ok(responses) => assert!(tuple_from_offer_feed_result(py, Ok(responses)).is_err()),
        });
    }
}
