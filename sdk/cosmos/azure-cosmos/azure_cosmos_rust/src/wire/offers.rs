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
    error::CosmosError,
    models::{CosmosOperation, CosmosResponse},
    options::{ContentResponseOnWrite, PlanOptions},
};

use super::deadline::{parse_remaining_timeout, with_timeout_error};
use super::driver_runner::{
    run_driver_operation_async, run_driver_operation_sync, ResponseTupleConverter,
};
use super::request::{build_operation_options, with_request_ids, RequestHeadersAndOptions};
use super::response::{response_converter, tuple_from_offer_feed_result, with_attempt_diagnostics};

/// Read throughput. Used by `get_throughput` on `DatabaseProxy` and
/// `ContainerProxy`.
pub(crate) fn run_get_throughput_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    body_bytes: Vec<u8>,
    operation_name: &str,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_timeout_error(
                timeout,
                read_all_offer_pages(driver, modifiers, body_bytes),
                "Offer read timed out",
            )
        },
        offer_read_converter(include_attempts),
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
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_timeout_error(
                timeout,
                read_all_offer_pages(driver, modifiers, body_bytes),
                "Offer read timed out",
            )
        },
        offer_read_converter(include_attempts),
    )
}

/// Replace throughput. Used by `replace_throughput` on `DatabaseProxy` and
/// `ContainerProxy`.
pub(crate) fn run_replace_throughput_operation<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    offer_id: String,
    body_bytes: Vec<u8>,
    operation_name: &str,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_sync(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_timeout_error(
                timeout,
                send_replace_offer(driver, modifiers, offer_id, body_bytes),
                "Throughput replacement timed out",
            )
        },
        response_converter(include_attempts),
    )
}

/// Async form of `run_replace_throughput_operation`. Returns an awaitable that
/// gives the same result.
pub(crate) fn run_replace_throughput_operation_async<'py>(
    py: Python<'py>,
    driver_handle: &crate::runtime::DriverHandle,
    modifiers: RequestHeadersAndOptions,
    offer_id: String,
    body_bytes: Vec<u8>,
    operation_name: &str,
    timeout_seconds: Option<f64>,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyAny>> {
    let timeout = parse_remaining_timeout(timeout_seconds)?;
    run_driver_operation_async(
        py,
        driver_handle,
        operation_name,
        move |driver| {
            with_timeout_error(
                timeout,
                send_replace_offer(driver, modifiers, offer_id, body_bytes),
                "Throughput replacement timed out",
            )
        },
        response_converter(include_attempts),
    )
}

/// The pages received so far, and the error that stopped the read, if any.
/// Keeping both lets attempt details include every page.
struct OfferReadResult {
    responses: Vec<CosmosResponse>,
    error: Option<CosmosError>,
}

impl OfferReadResult {
    /// The error if there is one, otherwise all pages.
    fn into_result(self) -> Result<Vec<CosmosResponse>, CosmosError> {
        match self.error {
            Some(error) => Err(error),
            None => Ok(self.responses),
        }
    }
}

/// Pick the response builder for a throughput read, with or without attempt
/// details.
fn offer_read_converter(
    include_attempts: bool,
) -> ResponseTupleConverter<PyResult<OfferReadResult>> {
    if include_attempts {
        |py, result| offer_read_tuple(py, result?, true)
    } else {
        |py, result| offer_read_tuple(py, result?, false)
    }
}

/// Build the response tuple for a throughput read. With attempt details, the
/// attempts from all pages are combined. If the error has no attempt details,
/// the result is marked incomplete.
fn offer_read_tuple<'py>(
    py: Python<'py>,
    result: OfferReadResult,
    include_attempts: bool,
) -> PyResult<Bound<'py, PyTuple>> {
    if !include_attempts {
        return tuple_from_offer_feed_result(py, result.into_result());
    }
    let mut sources: Vec<_> = result
        .responses
        .iter()
        .map(CosmosResponse::diagnostics)
        .collect();
    let mut complete = true;
    if let Some(error) = &result.error {
        match error.diagnostics() {
            Some(diagnostics) => sources.push(diagnostics),
            None => complete = false,
        }
    }
    let diagnostics = DiagnosticsContext::aggregate_sub_operations(&sources).map(Arc::new);
    with_attempt_diagnostics(
        py,
        tuple_from_offer_feed_result(py, result.into_result()),
        diagnostics,
        if complete {
            super::response::AttemptCoverage::Complete
        } else {
            super::response::AttemptCoverage::Incomplete("error_diagnostics_unavailable")
        },
    )
}

/// Send the offer query and read every page. The query `Content-Type` and
/// `x-ms-documentdb-isquery` headers are added only if the request does not
/// already set them.
async fn read_all_offer_pages(
    driver: Arc<CosmosDriver>,
    modifiers: RequestHeadersAndOptions,
    body_bytes: Vec<u8>,
) -> OfferReadResult {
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
    let result: Result<(), CosmosError> = async {
        let mut plan = driver
            .plan_operation(op, &options, None, &PlanOptions::default())
            .await?;
        while let Some(response) = driver
            .execute_plan(&mut plan, None, options.clone())
            .await?
        {
            responses.push(response);
        }
        Ok(())
    }
    .await;
    OfferReadResult {
        responses,
        error: result.err(),
    }
}

/// Send the new offer to the service backend. Custom headers are passed through
/// unchanged.
async fn send_replace_offer(
    driver: Arc<CosmosDriver>,
    modifiers: RequestHeadersAndOptions,
    offer_id: String,
    body_bytes: Vec<u8>,
) -> Result<CosmosResponse, CosmosError> {
    let account = driver.account().clone();
    let op = with_request_ids(
        CosmosOperation::replace_offer(account, offer_id).with_body(body_bytes),
        modifiers.activity_header,
        modifiers.session_header,
    );

    // Always ask for the updated offer in the response, because
    // `replace_throughput` returns it.
    let content_response = Some(ContentResponseOnWrite::Enabled);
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
    use super::super::response::tuple_from_result_with_attempts;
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
        crate::test_support::prepare_python();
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
        )
        .await;
        assert!(rules.iter().all(|rule| rule.hit_count() == 1));
        Python::with_gil(|py| {
            let response = offer_read_tuple(py, result, false).unwrap();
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
        });
    }

    #[tokio::test]
    async fn replacement_returns_manual_and_autoscale_content_with_attempts() {
        for body in [
            r#"{"id":"AAAAAA==","content":{"offerThroughput":500}}"#,
            r#"{"id":"AAAAAA==","content":{"offerAutopilotSettings":{"maxThroughput":10000}}}"#,
        ] {
            let (driver, rules) = setup(vec![page(StatusCode::Ok, body, None, "2")]).await;
            let result = send_replace_offer(
                driver,
                RequestHeadersAndOptions::for_tests(),
                "AAAAAA==".to_owned(),
                body.as_bytes().to_vec(),
            )
            .await;
            assert_eq!(rules[0].hit_count(), 1);
            Python::with_gil(|py| {
                let envelope = tuple_from_result_with_attempts(py, result).unwrap();
                let response = envelope.get_item(0).unwrap();
                assert_eq!(response.get_item(0).unwrap().extract::<u16>().unwrap(), 200);
                let bytes = response.get_item(3).unwrap();
                let actual: serde_json::Value =
                    serde_json::from_slice(bytes.downcast::<PyBytes>().unwrap().as_bytes())
                        .unwrap();
                assert_eq!(
                    actual,
                    serde_json::from_str::<serde_json::Value>(body).unwrap()
                );
                assert!(!envelope.get_item(1).unwrap().is_none());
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
        let result = send_replace_offer(
            driver,
            RequestHeadersAndOptions::for_tests(),
            "AAAAAA==".to_owned(),
            br#"{"id":"AAAAAA==","content":{"offerThroughput":500}}"#.to_vec(),
        )
        .await;
        assert!(result.is_err());
        assert_eq!(rules[0].hit_count(), 1);
        Python::with_gil(|py| {
            let envelope = tuple_from_result_with_attempts(py, result).unwrap();
            let response = envelope.get_item(0).unwrap();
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
        )
        .await;
        assert!(result.error.is_some());
        assert!(rules.iter().all(|rule| rule.hit_count() == 1));
        Python::with_gil(|py| {
            let response = offer_read_tuple(py, result, false).unwrap();
            assert_eq!(response.get_item(0).unwrap().extract::<u16>().unwrap(), 403);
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
        )
        .await;
        assert_eq!(rules[0].hit_count(), 1);
        Python::with_gil(|py| {
            let response = offer_read_tuple(py, result, false).unwrap();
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
        )
        .await;
        Python::with_gil(|py| match result.into_result() {
            Err(_) => {}
            Ok(responses) => assert!(tuple_from_offer_feed_result(py, Ok(responses)).is_err()),
        });
    }

    #[tokio::test]
    async fn offer_attempts_include_completed_pages_before_success_or_failure() {
        for final_status in [StatusCode::Ok, StatusCode::Forbidden] {
            let (driver, rules) = setup(vec![
                page(StatusCode::Ok, r#"{"Offers":[]}"#, Some("second"), "1"),
                page(
                    final_status,
                    if final_status == StatusCode::Ok {
                        r#"{"Offers":[{"id":"a"}]}"#
                    } else {
                        r#"{"code":"Forbidden","message":"denied"}"#
                    },
                    None,
                    "2",
                ),
            ])
            .await;
            let result = read_all_offer_pages(
                driver,
                RequestHeadersAndOptions::for_tests(),
                br#"{"query":"SELECT * FROM c"}"#.to_vec(),
            )
            .await;
            assert!(rules.iter().all(|rule| rule.hit_count() == 1));
            let sources: Vec<_> = result
                .responses
                .iter()
                .map(CosmosResponse::diagnostics)
                .chain(result.error.iter().filter_map(CosmosError::diagnostics))
                .collect();
            let total: usize = sources.iter().map(|source| source.request_count()).sum();
            assert!(total >= 2);
            Python::with_gil(|py| {
                let envelope = offer_read_tuple(py, result, true).unwrap();
                let response = envelope.get_item(0).unwrap();
                assert_eq!(
                    response.get_item(0).unwrap().extract::<u16>().unwrap(),
                    u16::from(final_status)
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
                let payload = envelope.get_item(1).unwrap();
                assert_eq!(
                    payload
                        .get_item("request_count")
                        .unwrap()
                        .extract::<usize>()
                        .unwrap(),
                    total
                );
                let attempts = payload.get_item("attempts").unwrap();
                assert_eq!(attempts.len().unwrap(), total);
                assert_eq!(
                    attempts
                        .get_item(total - 1)
                        .unwrap()
                        .get_item("driver_status_code")
                        .unwrap()
                        .extract::<u16>()
                        .unwrap(),
                    u16::from(final_status)
                );
            });
        }
    }

    #[tokio::test]
    async fn offer_error_without_final_diagnostics_retains_partial_attempts() {
        let (driver, _) = setup(vec![page(StatusCode::Ok, r#"{"Offers":[]}"#, None, "1")]).await;
        let mut result = read_all_offer_pages(
            driver,
            RequestHeadersAndOptions::for_tests(),
            br#"{"query":"SELECT * FROM c"}"#.to_vec(),
        )
        .await;
        assert!(!result.responses.is_empty());
        result.error = Some(
            CosmosError::builder()
                .with_message("missing final diagnostics")
                .build(),
        );
        Python::with_gil(|py| {
            let error = offer_read_tuple(py, result, true).unwrap_err();
            assert!(error.is_instance_of::<super::super::errors::_DriverTransportError>(py));
            let payload = error
                .value_bound(py)
                .getattr("_cosmos_attempt_payload")
                .unwrap();
            assert!(!payload
                .get_item("complete")
                .unwrap()
                .extract::<bool>()
                .unwrap());
            assert!(
                payload
                    .get_item("request_count")
                    .unwrap()
                    .extract::<usize>()
                    .unwrap()
                    > 0
            );
        });
    }
}
