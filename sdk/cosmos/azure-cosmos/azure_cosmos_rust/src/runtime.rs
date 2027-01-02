// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Each Python client owns its driver, including the driver's session tokens.
//! Clients on the same driver runtime share its network connection pool, not
//! their session state. All driver runtimes use one shared Tokio executor.

use std::collections::BTreeMap;
use std::sync::{Arc, OnceLock};
use std::time::Duration;

use azure_core::http::headers::{HeaderName, HeaderValue};
use pyo3::exceptions::{PyAttributeError, PyRuntimeError, PyValueError};
use pyo3::prelude::*;

#[cfg(feature = "test-probes")]
use azure_data_cosmos_driver::fault_injection::{
    CustomResponseBuilder, FaultInjectionConditionBuilder, FaultInjectionErrorType,
    FaultInjectionResultBuilder, FaultInjectionRule, FaultInjectionRuleBuilder, FaultOperationType,
};
use azure_data_cosmos_driver::{
    driver::CosmosDriver,
    models::AccountReference,
    options::{
        AvailabilityStrategy, DriverOptions, EndToEndOperationLatencyPolicy, ExcludedRegions,
        HedgeThreshold, HedgingStrategy, OperationOptions, OperationOptionsBuilder,
        PartitionFailoverOptions, PartitionFailoverOptionsBuilder, ReadConsistencyStrategy, Region,
        ThrottlingRetryOptionsBuilder, UserAgentSuffix, Utf8DecodingMode,
    },
};
use tokio::runtime::Runtime as TokioRuntime;
use url::Url;

use crate::credential::PyTokenCredential;
use crate::driver_runtime::{default_runtime, RuntimeHandle};

// ---------------------------------------------------------------------------
// Per-process singletons
// ---------------------------------------------------------------------------

/// Holds the Tokio runtime that all operations in this process share. It is
/// separate from the driver runtime, which can differ between clients.
pub(crate) struct RuntimeContext {
    pub(crate) tokio_rt: &'static TokioRuntime,
}

/// A client's driver stays alive until the last handle or operation drops it.
#[pyclass(frozen, module = "azure.cosmos._rust", name = "_DriverHandle")]
pub(crate) struct DriverHandle {
    driver: Arc<CosmosDriver>,
    capture_log_diagnostics: Option<Py<PyAny>>,
    #[cfg(feature = "test-probes")]
    fault_rules: std::collections::HashMap<String, Arc<FaultInjectionRule>>,
}

impl DriverHandle {
    pub(crate) fn capture_log_diagnostics(&self, py: Python<'_>) -> PyResult<bool> {
        let Some(capture) = &self.capture_log_diagnostics else {
            return Ok(false);
        };
        match capture.bind(py).call0().and_then(|value| value.extract()) {
            Err(error)
                if error.is_instance_of::<pyo3::exceptions::PyException>(py)
                    || error.is_instance_of::<pyo3::panic::PanicException>(py) =>
            {
                error.write_unraisable(py, Some(capture.bind(py)));
                Ok(false)
            }
            result => result,
        }
    }

    pub(crate) fn driver(&self) -> Arc<CosmosDriver> {
        Arc::clone(&self.driver)
    }

    #[cfg(test)]
    pub(crate) fn for_tests(driver: Arc<CosmosDriver>) -> Self {
        Self {
            driver,
            capture_log_diagnostics: None,
            #[cfg(feature = "test-probes")]
            fault_rules: Default::default(),
        }
    }

    #[cfg(feature = "test-probes")]
    fn fault_rule(&self, rule_id: &str) -> PyResult<&Arc<FaultInjectionRule>> {
        self.fault_rules.get(rule_id).ok_or_else(|| {
            PyValueError::new_err(format!("unknown fault injection rule id: {rule_id:?}"))
        })
    }
}

impl Drop for DriverHandle {
    fn drop(&mut self) {
        crate::wire::forget_used_containers(&self.driver);
    }
}

/// Read the client settings from Python first, so the driver can be created
/// without holding Python's lock.
#[derive(Default)]
struct ClientSettings {
    preferred_locations: Vec<String>,
    excluded_locations: Vec<String>,
    throttling_max_retry_count: Option<u32>,
    throttling_max_retry_wait_time_seconds: Option<f64>,
    hedging_enabled: Option<bool>,
    hedging_threshold_ms: Option<u64>,
    user_agent_suffix: Option<String>,
    read_consistency_strategy: Option<String>,
    session_capturing_disabled: Option<bool>,
    utf8_decoding_mode: Option<String>,
    aad_scope_override: Option<String>,
    operation_timeout_seconds: Option<f64>,
    #[cfg(feature = "test-probes")]
    fault_injection_rules: Vec<FaultRuleSettings>,
    headers: BTreeMap<String, String>,
}

#[derive(serde::Serialize, serde::Deserialize)]
#[serde(deny_unknown_fields)]
#[cfg(feature = "test-probes")]
struct FaultRuleSettings {
    id: String,
    operation_type: String,
    status_code: Option<u16>,
    // A network failure to simulate instead of a response: ConnectionError,
    // ResponseTimeout or ResponseTimeoutAfterService.
    error_type: Option<String>,
    #[serde(default)]
    response_body: Vec<u8>,
    // Extra headers for a status_code response, for example x-ms-retry-after-ms.
    #[serde(default)]
    response_headers: BTreeMap<String, String>,
    #[serde(default)]
    sub_status: u16,
    container_id: Option<String>,
    region: Option<String>,
    #[serde(default)]
    delay_ms: u64,
    #[serde(default = "certain")]
    probability: f32,
    hit_limit: Option<u32>,
    #[serde(default = "enabled")]
    enabled: bool,
}

#[cfg(feature = "test-probes")]
fn certain() -> f32 {
    1.0
}

#[cfg(feature = "test-probes")]
fn enabled() -> bool {
    true
}

impl ClientSettings {
    fn from_python(config: Option<&Bound<'_, PyAny>>) -> PyResult<Self> {
        reject_unsupported_client_settings(config)?;
        let Some(config) = config else {
            return Ok(Self::default());
        };
        let finite = |value: Option<f64>, name: &str| -> PyResult<Option<f64>> {
            if value.is_some_and(|value| !value.is_finite()) {
                return Err(PyValueError::new_err(format!("{name} must be finite")));
            }
            Ok(value.map(|value| if value == 0.0 { 0.0 } else { value }))
        };
        Ok(Self {
            preferred_locations: get_config_opt(config, "preferred_locations")?.unwrap_or_default(),
            excluded_locations: get_config_opt(config, "excluded_locations")?.unwrap_or_default(),
            throttling_max_retry_count: get_numeric_config_opt(
                config,
                "throttling_max_retry_count",
            )?,
            throttling_max_retry_wait_time_seconds: finite(
                get_numeric_config_opt(config, "throttling_max_retry_wait_time_seconds")?,
                "throttling_max_retry_wait_time_seconds",
            )?,
            hedging_enabled: get_config_opt(config, "hedging_enabled")?,
            hedging_threshold_ms: get_config_opt(config, "hedging_threshold_ms")?,
            user_agent_suffix: get_config_opt::<String>(config, "user_agent_suffix")?
                .filter(|value| !value.is_empty()),
            read_consistency_strategy: get_config_opt(config, "read_consistency_strategy")?,
            session_capturing_disabled: get_config_opt(config, "session_capturing_disabled")?,
            utf8_decoding_mode: get_config_opt(config, "utf8_decoding_mode")?,
            aad_scope_override: get_config_opt::<String>(config, "aad_scope_override")?
                .filter(|value| !value.is_empty()),
            operation_timeout_seconds: finite(
                get_numeric_config_opt(config, "operation_timeout_seconds")?,
                "operation_timeout_seconds",
            )?,
            #[cfg(feature = "test-probes")]
            fault_injection_rules: get_config_opt::<String>(config, "fault_injection_rules")?
                .map(|json| serde_json::from_str(&json))
                .transpose()
                .map_err(|error| {
                    PyValueError::new_err(format!("invalid fault injection rules: {error}"))
                })?
                .unwrap_or_default(),
            headers: client_headers_from_config(Some(config))?,
        })
    }
}

fn get_numeric_config_opt<'py, T>(config: &Bound<'py, PyAny>, name: &str) -> PyResult<Option<T>>
where
    T: pyo3::conversion::FromPyObjectOwned<'py>,
{
    let Some(value) = get_config_opt::<Py<PyAny>>(config, name)? else {
        return Ok(None);
    };
    let value = value.bind(config.py());
    if value.is_instance_of::<pyo3::types::PyBool>() {
        let name = if name == "operation_timeout_seconds" {
            "timeout"
        } else {
            name
        };
        return Err(PyValueError::new_err(format!(
            "{name} must be numeric, not bool"
        )));
    }
    value.extract().map(Some).map_err(|error| {
        PyValueError::new_err(format!(
            "client config field {name:?}: {}",
            Into::<PyErr>::into(error)
        ))
    })
}

fn account_scope(py: Python<'_>, endpoint: &str) -> PyResult<String> {
    py.import("azure.cosmos._base")?
        .getattr("create_scope_from_url")?
        .call1((endpoint,))?
        .extract()
}

const AUTH_REQUIRED_ERROR: &str =
    "acquire_driver_handle requires either a master_key or a token credential";
const AUTH_EXCLUSIVE_ERROR: &str =
    "acquire_driver_handle received both master_key and token credential; exactly one must be set";

/// Require exactly one credential input: account key or Python token credential.
/// Reject both or neither rather than silently choosing an authentication path.
fn validate_auth_inputs(
    master_key: Option<&str>,
    credential: Option<&Bound<'_, PyAny>>,
) -> PyResult<()> {
    match (master_key, credential) {
        (Some(_), Some(_)) => Err(PyValueError::new_err(AUTH_EXCLUSIVE_ERROR)),
        (None, None) => Err(PyValueError::new_err(AUTH_REQUIRED_ERROR)),
        _ => Ok(()),
    }
}

static RUNTIME_CONTEXT: OnceLock<RuntimeContext> = OnceLock::new();

pub(crate) fn runtime_context() -> &'static RuntimeContext {
    RUNTIME_CONTEXT.get_or_init(|| RuntimeContext {
        tokio_rt: pyo3_async_runtimes::tokio::get_runtime(),
    })
}

/// Reject unsupported client configuration without initializing a runtime.
#[pyfunction(name = "_reject_unsupported_client_settings")]
#[pyo3(signature = (config=None))]
pub(crate) fn reject_unsupported_client_settings(
    config: Option<&Bound<'_, PyAny>>,
) -> PyResult<()> {
    if let Some(config) = config {
        crate::wire::settings::reject_consistency_level(config)?;
        #[cfg(not(feature = "test-probes"))]
        if get_config_opt::<Vec<Py<PyAny>>>(config, "fault_injection_rules")?
            .is_some_and(|rules| !rules.is_empty())
        {
            return Err(PyValueError::new_err(
                "Non-empty fault_injection_rules are not supported.",
            ));
        }
        for name in [
            "connection_timeout_seconds",
            "read_timeout_seconds",
            "proxy_allowed",
        ] {
            match config.getattr(name) {
                Ok(value) if !value.is_none() => {
                    return Err(PyValueError::new_err(format!(
                        "{name} is not a client setting; use CosmosRuntime with ConnectionPoolOptions. \
                         Read-inactivity timeouts are not supported."
                    )));
                }
                Ok(_) => {}
                Err(error) if error.is_instance_of::<PyAttributeError>(config.py()) => {}
                Err(error) => return Err(error),
            }
        }
    }
    Ok(())
}

/// Return the shared RuntimeContext. This function does not create it; the
/// first acquire_driver_handle call does. If no handle was acquired yet, return
/// an error that says acquire_driver_handle must be called first.
pub(crate) fn require_runtime_context(operation_name: &str) -> PyResult<&'static RuntimeContext> {
    match RUNTIME_CONTEXT.get() {
        Some(ctx) => Ok(ctx),
        None => Err(PyRuntimeError::new_err(format!(
            "acquire_driver_handle must be called before {operation_name}"
        ))),
    }
}

#[pyfunction(name = "_runtime_configuration")]
pub(crate) fn runtime_configuration() -> Option<(f64, f64, f64)> {
    crate::driver_runtime::default_configuration()
}

// ---------------------------------------------------------------------------
// acquire_driver_handle
// ---------------------------------------------------------------------------
//
/// Returns a driver handle for the given account, credential, and settings.
/// The Python part of the SDK calls this when a client first needs one.
///
/// The Python client retains this handle across its operations. Another client
/// with the same settings must not inherit the first client's session tokens.
///
/// `runtime` picks the driver runtime. Without it, the shared default runtime
/// is used.
///
/// Exactly one of `master_key` and `credential` must be given.

#[pyfunction]
#[pyo3(signature = (endpoint, master_key=None, config=None, credential=None, runtime=None))]
pub(crate) fn acquire_driver_handle(
    py: Python<'_>,
    endpoint: &str,
    master_key: Option<&str>,
    config: Option<&Bound<'_, PyAny>>,
    credential: Option<&Bound<'_, PyAny>>,
    runtime: Option<PyRef<'_, RuntimeHandle>>,
) -> PyResult<DriverHandle> {
    validate_auth_inputs(master_key, credential)?;

    let endpoint_url = Url::parse(endpoint)
        .map_err(|e| PyValueError::new_err(format!("invalid endpoint URL: {e}")))?;

    let settings = ClientSettings::from_python(config)?;
    let capture_log_diagnostics = config
        .map(|c| get_config_opt::<Py<PyAny>>(c, "capture_log_diagnostics"))
        .transpose()?
        .flatten();
    let capture_initial = config
        .map(|c| get_config_opt::<bool>(c, "capture_initial_diagnostics"))
        .transpose()?
        .flatten()
        .unwrap_or(false);
    let runtime_ctx = runtime_context();
    let selected_runtime = match runtime {
        Some(runtime) => runtime.clone(),
        None => py.detach(|| runtime_ctx.tokio_rt.block_on(default_runtime()))?,
    };

    let operation_options = operation_options_from_settings(&settings)?;
    let preferred_regions = preferred_regions_from_settings(&settings)?;
    let user_agent_suffix = user_agent_suffix_from_settings(&settings)?;
    #[cfg(feature = "test-probes")]
    let fault_rules = fault_rules_from_settings(&settings)?;

    let account = match credential {
        Some(token_credential) => {
            let py_credential: Py<PyAny> = token_credential.clone().unbind();
            let account_scope = account_scope(py, endpoint)?;
            AccountReference::with_credential(
                endpoint_url,
                Arc::new(PyTokenCredential::for_account(
                    py_credential,
                    account_scope,
                    settings.aad_scope_override.clone(),
                )),
            )
        }
        None => {
            let account_key =
                master_key.ok_or_else(|| PyValueError::new_err(AUTH_REQUIRED_ERROR))?;
            AccountReference::with_account_key(endpoint_url, account_key.to_string())
        }
    };

    let driver_options = {
        let mut builder = DriverOptions::builder(account)
            .with_operation_options(operation_options)
            .with_partition_failover_options(partition_failover_options()?);
        if !preferred_regions.is_empty() {
            builder = builder.with_preferred_regions(preferred_regions);
        }
        if let Some(user_agent_suffix) = user_agent_suffix {
            builder = builder.with_user_agent_suffix(user_agent_suffix);
        }
        #[cfg(feature = "test-probes")]
        if !fault_rules.is_empty() {
            builder = builder
                .with_fault_injection_rules(fault_rules.clone())
                .map_err(|e| PyValueError::new_err(format!("invalid fault rules: {e}")))?;
        }
        builder.build()
    };

    let driver_runtime = Arc::clone(&selected_runtime.driver_runtime);
    let build_task = runtime_ctx
        .tokio_rt
        .spawn(async move { driver_runtime.create_driver(driver_options).await });
    let driver = py
        .detach(|| runtime_ctx.tokio_rt.block_on(build_task))
        .map_err(|join_error| {
            PyRuntimeError::new_err(format!("driver init task failed: {join_error}"))
        })?
        .map_err(|error| {
            crate::wire::CAPTURE_LOG_DIAGNOSTICS
                .sync_scope(capture_initial, || crate::wire::metadata_error(py, error))
        })?;

    Ok(DriverHandle {
        driver,
        capture_log_diagnostics,
        #[cfg(feature = "test-probes")]
        fault_rules: fault_rules
            .into_iter()
            .map(|rule| (rule.id().to_string(), rule))
            .collect(),
    })
}

pub(crate) fn partition_failover_options() -> PyResult<PartitionFailoverOptions> {
    PartitionFailoverOptionsBuilder::new()
        .build()
        .map_err(|error| {
            PyValueError::new_err(format!("invalid partition failover settings: {error}"))
        })
}

/// Convert the ClientSettings snapshot's preferred locations into driver Region values.
/// Reject blank names; an empty input yields an empty list.
fn preferred_regions_from_settings(settings: &ClientSettings) -> PyResult<Vec<Region>> {
    validate_region_names(&settings.preferred_locations)?;
    Ok(settings
        .preferred_locations
        .iter()
        .cloned()
        .map(Region::from)
        .collect())
}

fn validate_region_names(names: &[String]) -> PyResult<()> {
    if names.iter().any(|name| name.trim().is_empty()) {
        return Err(PyValueError::new_err(
            "region names must be non-empty strings",
        ));
    }
    Ok(())
}

/// Turns the optional user agent suffix into the driver's type. Missing or empty
/// means no suffix. A value that breaks the driver's length or character rules
/// raises `ValueError`.
fn user_agent_suffix_from_settings(settings: &ClientSettings) -> PyResult<Option<UserAgentSuffix>> {
    let suffix = match &settings.user_agent_suffix {
        Some(suffix) => suffix,
        None => return Ok(None),
    };
    match UserAgentSuffix::try_new(suffix.as_str()) {
        Some(value) => Ok(Some(value)),
        None => Err(PyValueError::new_err(format!(
            "user_agent_suffix {suffix:?} is not valid: it \
             must be at most {} characters and contain only alphanumeric, '-', \
             '_', '.', or '~' characters.",
            UserAgentSuffix::MAX_LENGTH
        ))),
    }
}

/// Checks the extra headers of a fault rule and returns them with lowercase names.
#[cfg(feature = "test-probes")]
fn fault_response_headers(
    headers: &BTreeMap<String, String>,
) -> PyResult<BTreeMap<String, String>> {
    let mut checked = BTreeMap::new();
    for (name, value) in headers {
        let valid_name = !name.is_empty()
            && name
                .bytes()
                .all(|c| c.is_ascii_alphanumeric() || b"!#$%&'*+-.^_`|~".contains(&c));
        let valid_value = !value
            .chars()
            .any(|c| (c < ' ' && c != '\t') || c == '\u{7f}');
        if !valid_name || !valid_value {
            return Err(PyValueError::new_err(
                "fault rule response_headers contains an invalid header",
            ));
        }
        let name = name.to_ascii_lowercase();
        if name == "x-ms-substatus" {
            return Err(PyValueError::new_err(
                "fault rule response_headers must use sub_status instead of x-ms-substatus",
            ));
        }
        if checked.insert(name, value.clone()).is_some() {
            return Err(PyValueError::new_err(
                "fault rule response_headers contains the same name twice, ignoring case",
            ));
        }
    }
    Ok(checked)
}

#[cfg(feature = "test-probes")]
fn fault_rules_from_settings(settings: &ClientSettings) -> PyResult<Vec<Arc<FaultInjectionRule>>> {
    let mut rules = Vec::new();
    let mut ids = std::collections::HashSet::new();
    for item in &settings.fault_injection_rules {
        let id = &item.id;
        if id.is_empty() || !ids.insert(id) {
            return Err(PyValueError::new_err(
                "fault rule IDs must be nonempty and unique",
            ));
        }
        if !(0.0..=1.0).contains(&item.probability) {
            return Err(PyValueError::new_err(
                "fault probability must be between zero and one",
            ));
        }
        let operation_name = &item.operation_type;
        let mut condition = FaultInjectionConditionBuilder::new();
        // "All" leaves out the operation filter, so the rule also matches database and container calls.
        if operation_name != "All" {
            let operation_type = operation_name.parse::<FaultOperationType>().map_err(|e| {
                PyValueError::new_err(format!(
                    "fault rule {id:?} has invalid operation_type {operation_name:?}: {e}"
                ))
            })?;
            condition = condition.with_operation_type(operation_type);
        }
        if let Some(container_id) = &item.container_id {
            condition = condition.with_container_id(container_id.clone());
        }
        if let Some(region) = &item.region {
            condition = condition.with_region(Region::from(region.clone()));
        }

        let headers = fault_response_headers(&item.response_headers)?;
        let result = FaultInjectionResultBuilder::new().with_probability(item.probability);
        let mut result = match (item.status_code, item.error_type.as_deref()) {
            // A delay alone: wait, then send the request as normal.
            (None, None)
                if item.delay_ms > 0
                    && item.sub_status == 0
                    && item.response_body.is_empty()
                    && headers.is_empty() =>
            {
                result
            }
            (Some(status), None) if (100..=599).contains(&status) => {
                let mut response =
                    CustomResponseBuilder::new(azure_core::http::StatusCode::from(status));
                if item.sub_status != 0 {
                    response = response.with_sub_status(item.sub_status);
                }
                for (name, value) in headers {
                    response = response.with_header(name, value);
                }
                result.with_custom_response(response.with_body(item.response_body.clone()).build())
            }
            (None, Some(name))
                if item.sub_status == 0 && item.response_body.is_empty() && headers.is_empty() =>
            {
                let error = match name {
                    "ConnectionError" => FaultInjectionErrorType::ConnectionError,
                    "ResponseTimeout" => FaultInjectionErrorType::ResponseTimeout,
                    "ResponseTimeoutAfterService" => {
                        FaultInjectionErrorType::ResponseTimeoutAfterService
                    }
                    _ => {
                        return Err(PyValueError::new_err(format!(
                            "fault rule {id:?} has invalid error_type {name:?}"
                        )))
                    }
                };
                result.with_error(error)
            }
            _ => {
                return Err(PyValueError::new_err(
                    "fault rule needs a delay_ms, a status_code 100..599 or an error_type \
                     ConnectionError, ResponseTimeout or ResponseTimeoutAfterService; an \
                     error_type cannot have sub_status, response_body or response_headers",
                ))
            }
        };
        if item.delay_ms != 0 {
            result = result.with_delay(Duration::from_millis(item.delay_ms));
        }

        let mut rule_builder = FaultInjectionRuleBuilder::new(id.clone(), result.build())
            .with_condition(condition.build());
        if let Some(hit_limit) = item.hit_limit {
            rule_builder = rule_builder.with_hit_limit(hit_limit);
        }
        let rule = Arc::new(rule_builder.build());
        if !item.enabled {
            rule.disable();
        }
        rules.push(rule);
    }
    Ok(rules)
}

/// Sets defaults for requests made by this client. A request can override them.
/// Hedging (sending a second copy of a slow read to another region) is left on
/// by default. The app can turn it off or choose how long to wait first.
fn operation_options_from_settings(settings: &ClientSettings) -> PyResult<OperationOptions> {
    let mut builder = OperationOptionsBuilder::new();
    if let Some(mode) = settings.utf8_decoding_mode.as_deref() {
        builder = builder.with_utf8_decoding_mode(utf8_decoding_mode_from_str(mode)?);
    }
    if let Some(seconds) = settings.operation_timeout_seconds {
        let timeout = Duration::try_from_secs_f64(seconds)
            .map_err(|_| PyValueError::new_err("timeout must be finite seconds within range"))?;
        builder =
            builder.with_end_to_end_latency_policy(EndToEndOperationLatencyPolicy::new(timeout));
    }
    let headers = &settings.headers;
    if !headers.is_empty() {
        builder = builder.with_custom_headers(
            headers
                .iter()
                .map(|(name, value)| {
                    (
                        HeaderName::from(name.clone()),
                        HeaderValue::from(value.clone()),
                    )
                })
                .collect(),
        );
    }

    // Convert excluded_locations to the same ExcludedRegions type used by
    // per-operation settings.
    let region_names = &settings.excluded_locations;
    validate_region_names(region_names)?;
    if !region_names.is_empty() {
        builder = builder
            .with_excluded_regions(region_names.iter().cloned().collect::<ExcludedRegions>());
    }

    // throttling_max_retry_count / _wait_time_seconds -> ThrottlingRetryOptions.
    // Set only when at least one field was supplied; otherwise leave this option
    // to the driver defaults.
    let max_retry_count = settings.throttling_max_retry_count;
    let max_retry_wait_seconds = settings.throttling_max_retry_wait_time_seconds;
    if max_retry_count.is_some() || max_retry_wait_seconds.is_some() {
        let mut throttle = ThrottlingRetryOptionsBuilder::new();
        if let Some(count) = max_retry_count {
            throttle = throttle.with_max_retry_count(count);
        }
        if let Some(seconds) = max_retry_wait_seconds {
            let duration = Duration::try_from_secs_f64(seconds).map_err(|_| {
                PyValueError::new_err(
                    "throttling retry wait must be finite nonnegative seconds within range",
                )
            })?;
            throttle = throttle.with_max_retry_wait_time(duration);
        }
        builder = builder.with_throttling_retry_options(throttle.build());
    }

    // Hedging has three states. Not set: the driver's default applies. Turned
    // off: send Disabled so no second copy is sent. A wait time: send Hedging
    // with that wait. The Python part of the SDK already checks that the wait
    // is above 0. This check also catches settings built by hand.
    if settings.hedging_enabled == Some(false) {
        if settings.hedging_threshold_ms.is_some() {
            return Err(PyValueError::new_err(
                "hedging_threshold_ms cannot be set when hedging_enabled is False",
            ));
        }
        builder = builder.with_availability_strategy(AvailabilityStrategy::Disabled);
    } else if let Some(threshold_ms) = settings.hedging_threshold_ms {
        let threshold = HedgeThreshold::new(Duration::from_millis(threshold_ms))
            .ok_or_else(|| PyValueError::new_err("hedging_threshold_ms must be positive"))?;
        builder = builder.with_availability_strategy(AvailabilityStrategy::Hedging(
            HedgingStrategy::new(threshold),
        ));
    }

    if let Some(strategy) = &settings.read_consistency_strategy {
        builder = builder.with_read_consistency_strategy(read_consistency_from_str(strategy)?);
    }
    if let Some(disabled) = settings.session_capturing_disabled {
        builder = builder.with_session_capturing_disabled(disabled);
    }

    Ok(builder.build())
}

fn client_headers_from_config(
    config: Option<&Bound<'_, PyAny>>,
) -> PyResult<BTreeMap<String, String>> {
    let mut headers = BTreeMap::new();
    if let Some(config) = config {
        if let Some(value) = get_config_opt::<Py<PyAny>>(config, "headers")? {
            for pair in value.bind(config.py()).call_method0("items")?.try_iter()? {
                let (name, value) = pair?.extract::<(String, String)>()?;
                crate::wire::settings::validate_custom_header(&name)?;
                headers.insert(name.to_ascii_lowercase(), value);
            }
        }
    }
    Ok(headers)
}

/// Parse `Strict` or `Lossy`, returning `PyValueError` for any other name.
pub(crate) fn utf8_decoding_mode_from_str(mode: &str) -> PyResult<Utf8DecodingMode> {
    match mode {
        "Strict" => Ok(Utf8DecodingMode::Strict),
        "Lossy" => Ok(Utf8DecodingMode::Lossy),
        _ => Err(PyValueError::new_err(
            "utf8_decoding_mode must be 'Strict' or 'Lossy'.",
        )),
    }
}

/// The Python binding accepts only these exact strategy names.
pub(crate) fn read_consistency_from_str(strategy: &str) -> PyResult<ReadConsistencyStrategy> {
    match strategy {
        "Default" => Ok(ReadConsistencyStrategy::Default),
        "Eventual" => Ok(ReadConsistencyStrategy::Eventual),
        "Session" => Ok(ReadConsistencyStrategy::Session),
        "LatestCommitted" => Ok(ReadConsistencyStrategy::LatestCommitted),
        "GlobalStrong" => Ok(ReadConsistencyStrategy::GlobalStrong),
        _ => Err(PyValueError::new_err(format!(
            "Invalid read_consistency_strategy {strategy:?}; expected Default, Eventual, \
             Session, LatestCommitted, or GlobalStrong."
        ))),
    }
}

/// Read an optional PreparedClientConfig attribute.
/// Missing or None yields Ok(None); a wrongly typed value raises ValueError.
pub(crate) fn get_config_opt<'py, T>(config: &Bound<'py, PyAny>, attr: &str) -> PyResult<Option<T>>
where
    T: pyo3::conversion::FromPyObjectOwned<'py>,
{
    match config.getattr(attr) {
        Ok(value) => value.extract::<Option<T>>().map_err(|e| {
            PyValueError::new_err(format!(
                "client config field {attr:?}: {}",
                Into::<PyErr>::into(e)
            ))
        }),
        Err(err) => {
            if err.is_instance_of::<PyAttributeError>(config.py()) {
                Ok(None)
            } else {
                Err(err)
            }
        }
    }
}

/// Called when a client closes. The driver is freed once its last operation
/// finishes.
#[pyfunction]
pub(crate) fn release_driver_handle(driver_handle: &DriverHandle) {
    let _ = driver_handle;
}

/// Test-only. Returns how many times a configured fault rule was applied.
#[cfg(feature = "test-probes")]
#[pyfunction]
pub(crate) fn _debug_fault_injection_rule_hit_count(
    driver_handle: &DriverHandle,
    rule_id: &str,
) -> PyResult<u32> {
    let rule = driver_handle.fault_rule(rule_id)?;
    Ok(rule.hit_count())
}

/// Test-only. Turns a configured fault rule on or off. Use a rule id that only
/// one test uses.
// Clippy flags a no-op error conversion in the code PyO3 generates for this function.
#[allow(clippy::useless_conversion)]
#[cfg(feature = "test-probes")]
#[pyfunction]
pub(crate) fn _debug_set_fault_injection_rule_enabled(
    driver_handle: &DriverHandle,
    rule_id: &str,
    enabled: bool,
) -> PyResult<()> {
    let rule = driver_handle.fault_rule(rule_id)?;
    if enabled {
        rule.enable();
    } else {
        rule.disable();
    }
    Ok(())
}

/// Test-only. Returns the account regions the driver already has, without
/// sending a request to look them up.
#[cfg(feature = "test-probes")]
#[pyfunction]
pub(crate) fn _debug_cached_account_regions(
    py: Python<'_>,
    driver_handle: &DriverHandle,
) -> PyResult<Option<(Vec<String>, Vec<String>)>> {
    let driver = driver_handle.driver();
    let runtime = require_runtime_context("inspect cached account regions")?;
    Ok(py.detach(|| {
        runtime.tokio_rt.block_on(async {
            driver
                .cached_account_regions_for_testing()
                .await
                .map(|(writes, reads)| {
                    (
                        writes
                            .iter()
                            .map(|region| region.as_str().to_owned())
                            .collect(),
                        reads
                            .iter()
                            .map(|region| region.as_str().to_owned())
                            .collect(),
                    )
                })
        })
    }))
}

#[cfg(test)]
mod session_tests;

#[cfg(test)]
mod tests {
    use super::*;
    use azure_data_cosmos_driver::{
        diagnostics::HedgeTerminalState,
        fault_injection::{
            FaultInjectionConditionBuilder, FaultInjectionResultBuilder, FaultInjectionRuleBuilder,
            FaultOperationType,
        },
        in_memory_emulator::{
            InMemoryEmulatorHttpClient, ReplicationConfig, VirtualAccountConfig, VirtualRegion,
        },
        models::{CosmosOperation, ItemReference, PartitionKey, PartitionKeyDefinition},
    };
    use std::process::Command;

    fn strategy(settings: ClientSettings) -> Option<AvailabilityStrategy> {
        operation_options_from_settings(&settings)
            .unwrap()
            .availability_strategy
    }

    #[cfg(feature = "test-probes")]
    #[test]
    fn fault_rules_keep_their_filters_and_settings() {
        let mut settings = ClientSettings::default();
        let json = r#"[{"id":"outage","operation_type":"ReadItem","region":"East US",
            "container_id":"items","status_code":503,"enabled":false,"hit_limit":1}]"#;
        settings.fault_injection_rules = serde_json::from_str(json).unwrap();
        let rules = fault_rules_from_settings(&settings).unwrap();
        let rule = &rules[0];
        assert!(!rule.is_enabled());
        assert_eq!(rule.hit_limit(), Some(1));
        assert_eq!(rule.condition().container_id(), Some("items"));
        assert_eq!(rule.condition().region(), Some(&Region::EAST_US));
        assert_eq!(
            rule.condition().operation_type(),
            Some(FaultOperationType::ReadItem)
        );
    }

    #[cfg(feature = "test-probes")]
    #[test]
    fn fault_rule_for_all_operations_has_no_operation_filter() {
        let mut settings = ClientSettings::default();
        let json = r#"[{"id":"throttle","operation_type":"All","container_id":"orders",
            "status_code":429,"delay_ms":5000}]"#;
        settings.fault_injection_rules = serde_json::from_str(json).unwrap();
        let rules = fault_rules_from_settings(&settings).unwrap();
        assert_eq!(rules[0].condition().operation_type(), None);
        assert_eq!(rules[0].condition().container_id(), Some("orders"));

        settings.fault_injection_rules[0].operation_type = "Everything".to_string();
        assert!(fault_rules_from_settings(&settings).is_err());
    }

    #[cfg(feature = "test-probes")]
    #[test]
    fn fault_rule_accepts_a_delay_a_status_code_or_a_transport_error() {
        let build = |json: &str| {
            let mut settings = ClientSettings::default();
            settings.fault_injection_rules = serde_json::from_str(json).unwrap();
            fault_rules_from_settings(&settings)
        };
        let base = r#""id":"r","operation_type":"ReadItem""#;
        assert!(build(&format!(r#"[{{{base},"error_type":"ResponseTimeout"}}]"#)).is_ok());
        assert!(build(&format!(r#"[{{{base},"error_type":"ConnectionError"}}]"#)).is_ok());
        assert!(build(&format!(r#"[{{{base},"status_code":503}}]"#)).is_ok());
        assert!(build(&format!(r#"[{{{base},"delay_ms":10}}]"#)).is_ok());
        for bad in [
            r#""status_code":503,"error_type":"ResponseTimeout""#,
            r#""error_type":"ResponseTimeout","sub_status":1002"#,
            r#""error_type":"Timeout""#,
            r#""status_code":99"#,
            r#""delay_ms":0"#,
            r#""delay_ms":10,"sub_status":3"#,
        ] {
            assert!(build(&format!("[{{{base},{bad}}}]")).is_err(), "{bad}");
        }
    }

    #[cfg(feature = "test-probes")]
    #[test]
    fn fault_rule_response_headers_are_checked() {
        let build = |headers: &str| {
            let mut settings = ClientSettings::default();
            let json = format!(
                r#"[{{"id":"r","operation_type":"ReadItem","status_code":429,"response_headers":{headers}}}]"#
            );
            settings.fault_injection_rules = serde_json::from_str(&json).unwrap();
            fault_rules_from_settings(&settings)
        };
        assert!(build(r#"{"x-ms-retry-after-ms":"100"}"#).is_ok());
        for bad in [
            r#"{"":"1"}"#,
            r#"{"bad name":"1"}"#,
            r#"{"x-ms-retry-after-ms":"1\n2"}"#,
            r#"{"X-MS-SUBSTATUS":"3"}"#,
            r#"{"x-ms-retry-after-ms":"1","X-MS-RETRY-AFTER-MS":"2"}"#,
        ] {
            assert!(build(bad).is_err(), "{bad}");
        }
        let mut settings = ClientSettings::default();
        let json = r#"[{"id":"r","operation_type":"ReadItem","error_type":"ConnectionError",
            "response_headers":{"x-ms-retry-after-ms":"100"}}]"#;
        settings.fault_injection_rules = serde_json::from_str(json).unwrap();
        assert!(fault_rules_from_settings(&settings).is_err());
    }

    #[test]
    fn hedging_is_left_to_the_driver_default_when_not_set() {
        assert_eq!(strategy(ClientSettings::default()), None);
        let turned_on = ClientSettings {
            hedging_enabled: Some(true),
            ..Default::default()
        };
        assert_eq!(strategy(turned_on), None);
    }

    #[test]
    fn hedging_turned_off_by_the_app_is_sent_as_disabled() {
        let settings = ClientSettings {
            hedging_enabled: Some(false),
            ..Default::default()
        };
        assert_eq!(strategy(settings), Some(AvailabilityStrategy::Disabled));
        let conflicting = ClientSettings {
            hedging_enabled: Some(false),
            hedging_threshold_ms: Some(500),
            ..Default::default()
        };
        assert!(operation_options_from_settings(&conflicting).is_err());
    }

    #[test]
    fn hedging_wait_time_from_the_app_is_sent_as_hedging() {
        let settings = ClientSettings {
            hedging_enabled: Some(true),
            hedging_threshold_ms: Some(500),
            ..Default::default()
        };
        let expected = AvailabilityStrategy::Hedging(HedgingStrategy::new(
            HedgeThreshold::new(Duration::from_millis(500)).unwrap(),
        ));
        assert_eq!(strategy(settings), Some(expected));
    }

    /// Reads one item from a two-region account where every read in the first
    /// region takes 2 seconds. Check whether a second request started and won.
    async fn check_slow_read(name: &str, settings: ClientSettings, expect_hedge: bool) {
        let east = Url::parse(&format!("https://{name}-east.emulator.local")).unwrap();
        let west = Url::parse(&format!("https://{name}-west.emulator.local")).unwrap();
        let emulator = Arc::new(InMemoryEmulatorHttpClient::new(
            VirtualAccountConfig::new(vec![
                VirtualRegion::new("East US", east.clone()),
                VirtualRegion::new("West US", west),
            ])
            .unwrap()
            .with_replication_config(ReplicationConfig::immediate()),
        ));
        emulator.store().create_database("db1");
        emulator
            .store()
            .create_container("db1", "coll1", PartitionKeyDefinition::from("/pk"));
        let slow_east_reads = FaultInjectionRuleBuilder::new(
            "slow-east-reads",
            FaultInjectionResultBuilder::new()
                .with_delay(Duration::from_secs(2))
                .build(),
        )
        .with_condition(
            FaultInjectionConditionBuilder::new()
                .with_operation_type(FaultOperationType::ReadItem)
                .with_region(Region::EAST_US)
                .build(),
        )
        .build();
        let driver = emulator
            .runtime_builder_with_fault_rules(vec![Arc::new(slow_east_reads)])
            .build()
            .await
            .unwrap()
            .create_driver(
                DriverOptions::builder(AccountReference::with_account_key(
                    east,
                    "ZW11bGF0b3Ita2V5",
                ))
                .with_preferred_regions(vec![Region::EAST_US, Region::WEST_US])
                .with_partition_failover_options(partition_failover_options().unwrap())
                .with_operation_options(operation_options_from_settings(&settings).unwrap())
                .build(),
            )
            .await
            .unwrap();
        let container = driver
            .resolve_container("db1", "coll1", Default::default())
            .await
            .unwrap();
        let item = ItemReference::from_name(&container, PartitionKey::from("pk-1"), "item-1");
        driver
            .execute_singleton_operation(
                CosmosOperation::create_item(item.clone())
                    .with_body(br#"{"id":"item-1","pk":"pk-1"}"#.to_vec()),
                Default::default(),
            )
            .await
            .unwrap();

        let response = driver
            .execute_singleton_operation(CosmosOperation::read_item(item), Default::default())
            .await
            .unwrap();
        let second_region_answered = response
            .diagnostics()
            .hedge_diagnostics()
            .is_some_and(|hedge| hedge.terminal_state() == HedgeTerminalState::AlternateWon);
        assert_eq!(response.diagnostics().hedging_started(), expect_hedge);
        assert_eq!(second_region_answered, expect_hedge);
    }

    #[tokio::test]
    async fn slow_read_respects_client_and_environment_hedging_settings() {
        const CASE: &str = "COSMOS_TEST_CHILD_HEDGING_CASE";
        const SWITCH: &str = "AZURE_COSMOS_HEDGING_ENABLED";
        let cases = [
            ("default", None, None, true),
            ("client-off", Some(false), None, false),
            ("env-off", Some(true), Some("false"), false),
            ("env-on", Some(false), Some("true"), true),
        ];
        if let Ok(case) = std::env::var(CASE) {
            let (_, enabled, _, expected) = cases.iter().find(|row| row.0 == case).unwrap();
            let settings = ClientSettings {
                hedging_enabled: *enabled,
                hedging_threshold_ms: enabled.filter(|on| *on).map(|_| 100),
                ..Default::default()
            };
            check_slow_read(&case, settings, *expected).await;
            return;
        }

        // The driver reads process-wide settings. Give each case its own process
        // so neither the caller's environment nor another test changes the result.
        let thread = std::thread::current();
        let test = thread.name().unwrap();
        for (case, _, switch, _) in cases {
            let mut child = Command::new(std::env::current_exe().unwrap());
            child.args(["--exact", test, "--nocapture"]).env(CASE, case);
            if let Some(value) = switch {
                child.env(SWITCH, value);
            } else {
                child.env_remove(SWITCH);
            }
            // Capture the child's output so its own test summary does not appear in this run's log.
            let output = child.output().unwrap();
            assert!(
                output.status.success(),
                "hedging case {case} failed:\n{}\n{}",
                String::from_utf8_lossy(&output.stdout),
                String::from_utf8_lossy(&output.stderr),
            );
        }
    }
}

/// Tests for client settings and for how a client uses its runtime.
#[cfg(test)]
mod client_settings_tests {
    use super::*;
    use azure_data_cosmos_driver::options::{
        OperationOptionsBuilder, OperationOptionsView, ReadConsistencyStrategy,
    };
    use pyo3::exceptions::PyValueError;
    use pyo3::types::{PyModule, PyString};
    use std::time::Duration;

    fn operation_options_from_config(
        config: Option<&Bound<'_, PyAny>>,
    ) -> PyResult<OperationOptions> {
        operation_options_from_settings(&ClientSettings::from_python(config)?)
    }

    fn preferred_regions_from_config(config: &Bound<'_, PyAny>) -> PyResult<Vec<Region>> {
        preferred_regions_from_settings(&ClientSettings::from_python(Some(config))?)
    }

    #[test]
    fn client_config_rejects_invalid_retries_and_regions() {
        crate::test_support::prepare_python();
        Python::attach(|py| {
            let config = PyModule::import(py, "types")
                .unwrap()
                .getattr("SimpleNamespace")
                .unwrap()
                .call0()
                .unwrap();
            for count in [-1_i64, 4294967296] {
                config.setattr("throttling_max_retry_count", count).unwrap();
                assert!(operation_options_from_config(Some(&config)).is_err());
            }
            config.setattr("throttling_max_retry_count", true).unwrap();
            assert!(operation_options_from_config(Some(&config)).is_err());
            config.setattr("throttling_max_retry_count", 0).unwrap();
            for wait in [-1.0, f64::NAN, f64::INFINITY, 2_f64.powi(64)] {
                config
                    .setattr("throttling_max_retry_wait_time_seconds", wait)
                    .unwrap();
                assert!(operation_options_from_config(Some(&config)).is_err());
            }
            config
                .setattr("throttling_max_retry_wait_time_seconds", true)
                .unwrap();
            assert!(operation_options_from_config(Some(&config)).is_err());
            config
                .setattr("throttling_max_retry_wait_time_seconds", 0)
                .unwrap();
            assert!(operation_options_from_config(Some(&config)).is_ok());
            config.setattr("preferred_locations", vec![123]).unwrap();
            assert!(preferred_regions_from_config(&config).is_err());
            config.setattr("preferred_locations", vec![" "]).unwrap();
            assert!(preferred_regions_from_config(&config).is_err());
            config.setattr("excluded_locations", vec![123]).unwrap();
            assert!(operation_options_from_config(Some(&config)).is_err());
            config.setattr("excluded_locations", vec![" "]).unwrap();
            assert!(operation_options_from_config(Some(&config)).is_err());
        });
    }

    #[test]
    fn client_hedging_rejects_invalid_threshold_instead_of_disabling_silently() {
        crate::test_support::prepare_python();
        Python::attach(|py| {
            let config = PyModule::import(py, "types")
                .unwrap()
                .getattr("SimpleNamespace")
                .unwrap()
                .call0()
                .unwrap();
            config.setattr("hedging_threshold_ms", 0).unwrap();
            let error = operation_options_from_config(Some(&config)).unwrap_err();
            assert!(error.is_instance_of::<pyo3::exceptions::PyValueError>(py));
            assert!(error
                .to_string()
                .contains("hedging_threshold_ms must be positive"));
            config.setattr("hedging_threshold_ms", "invalid").unwrap();
            assert!(operation_options_from_config(Some(&config)).is_err());
        });
    }

    #[test]
    fn client_read_consistency_preserves_explicit_and_absent_strategies() {
        crate::test_support::prepare_python();
        Python::attach(|py| {
            let config = py
                .import("types")
                .unwrap()
                .getattr("SimpleNamespace")
                .unwrap()
                .call0()
                .unwrap();
            assert_eq!(
                operation_options_from_config(None)
                    .unwrap()
                    .read_consistency_strategy,
                None
            );
            assert_eq!(
                operation_options_from_config(Some(&config))
                    .unwrap()
                    .read_consistency_strategy,
                None
            );
            for (strategy, expected) in [
                (Some("Eventual"), Some(ReadConsistencyStrategy::Eventual)),
                (Some("Default"), Some(ReadConsistencyStrategy::Default)),
                (Some("Session"), Some(ReadConsistencyStrategy::Session)),
                (
                    Some("LatestCommitted"),
                    Some(ReadConsistencyStrategy::LatestCommitted),
                ),
                (
                    Some("GlobalStrong"),
                    Some(ReadConsistencyStrategy::GlobalStrong),
                ),
                (None, None),
            ] {
                config
                    .setattr("read_consistency_strategy", strategy)
                    .unwrap();
                assert_eq!(
                    operation_options_from_config(Some(&config))
                        .unwrap()
                        .read_consistency_strategy,
                    expected,
                    "{strategy:?}"
                );
            }
            for strategy in [
                "Unknown",
                "BoundedStaleness",
                "Strong",
                "ConsistentPrefix",
                "eventual",
                "",
            ] {
                config
                    .setattr("read_consistency_strategy", strategy)
                    .unwrap();
                let error = operation_options_from_config(Some(&config)).unwrap_err();
                assert!(error.is_instance_of::<PyValueError>(py));
            }
            config
                .setattr("read_consistency_strategy", py.None())
                .unwrap();
            config.setattr("consistency_level", "Session").unwrap();
            assert!(operation_options_from_config(Some(&config)).is_err());
        });
    }

    #[test]
    fn retired_client_network_settings_are_rejected_without_initialization() {
        crate::test_support::prepare_python();
        Python::attach(|py| {
            let module = PyModule::from_code(
                py,
                cr#"
class Config:
    proxy_allowed = False
    connection_timeout_seconds = 1.25
"#,
                c"runtime_settings_test.py",
                c"runtime_settings_test",
            )
            .expect("module must compile");
            let config = module
                .getattr("Config")
                .and_then(|cls| cls.call0())
                .expect("Config() should construct");

            let error = super::reject_unsupported_client_settings(Some(&config)).unwrap_err();
            assert!(error.is_instance_of::<PyValueError>(py));
            assert!(error.to_string().contains("CosmosRuntime"));
            assert!(super::reject_unsupported_client_settings(None).is_ok());
        });
    }

    #[test]
    fn validate_auth_inputs_rejects_missing_and_ambiguous_inputs() {
        let missing = validate_auth_inputs(None, None).expect_err("missing auth should fail");
        assert!(
            missing.to_string().contains(AUTH_REQUIRED_ERROR),
            "unexpected error: {missing}"
        );

        crate::test_support::prepare_python();
        Python::attach(|py| {
            let cred = PyString::new(py, "token-credential").into_any();
            let both = validate_auth_inputs(Some("master-key"), Some(&cred))
                .expect_err("both auth inputs should fail");
            assert!(
                both.to_string().contains(AUTH_EXCLUSIVE_ERROR),
                "unexpected error: {both}"
            );
        });
    }

    #[test]
    fn get_config_opt_ignores_only_missing_attribute() {
        crate::test_support::prepare_python();
        Python::attach(|py| {
            let module = PyModule::from_code(
                py,
                cr#"
class Config:
    @property
    def exploding(self):
        raise RuntimeError("boom")
"#,
                c"runtime_config_test.py",
                c"runtime_config_test",
            )
            .expect("module must compile");
            let config = module
                .getattr("Config")
                .and_then(|cls| cls.call0())
                .expect("Config() should construct");

            let missing = get_config_opt::<String>(&config, "missing_attr")
                .expect("missing attribute should map to None");
            assert_eq!(missing, None);

            let err = get_config_opt::<String>(&config, "exploding")
                .expect_err("non-attribute getattr failure must be reported");
            assert!(err.to_string().contains("boom"), "unexpected error: {err}");
        });
    }

    #[test]
    fn concurrent_runtime_initializers_release_the_python_lock_while_waiting() {
        crate::test_support::prepare_python();
        let barrier = std::sync::Arc::new(std::sync::Barrier::new(4));
        let (sender, receiver) = std::sync::mpsc::channel();
        let mut workers = Vec::new();
        for _ in 0..4 {
            let barrier = barrier.clone();
            let sender = sender.clone();
            workers.push(std::thread::spawn(move || {
                barrier.wait();
                let address = Python::attach(|_py| {
                    super::runtime_context().tokio_rt as *const tokio::runtime::Runtime as usize
                });
                sender.send(address).unwrap();
            }));
        }
        let first = receiver.recv_timeout(Duration::from_secs(5)).unwrap();
        for _ in 1..4 {
            assert_eq!(
                first,
                receiver.recv_timeout(Duration::from_secs(5)).unwrap()
            );
        }
        for worker in workers {
            worker.join().unwrap();
        }
    }

    #[test]
    fn driver_work_uses_the_async_bridge_executor() {
        crate::test_support::prepare_python();
        Python::attach(|_py| {
            let context = super::runtime_context();
            assert!(std::ptr::eq(
                context.tokio_rt,
                pyo3_async_runtimes::tokio::get_runtime()
            ));
        });
    }

    #[test]
    fn client_overall_deadline_is_distinct_from_connection_settings() {
        crate::test_support::prepare_python();
        Python::attach(|py| {
            let module = PyModule::from_code(py,
                c"from types import SimpleNamespace\nconfig = SimpleNamespace(operation_timeout_seconds=30)",
                c"timeout_config.py", c"timeout_config").unwrap();
            let config = module.getattr("config").unwrap();
            let options = operation_options_from_config(Some(&config)).unwrap();
            assert_eq!(
                options
                    .end_to_end_latency_policy
                    .as_ref()
                    .unwrap()
                    .timeout(),
                Duration::from_secs(30)
            );
            let account = std::sync::Arc::new(options);
            let operation = OperationOptionsBuilder::new()
                .with_end_to_end_latency_policy(super::EndToEndOperationLatencyPolicy::new(
                    Duration::from_secs(2),
                ))
                .build();
            for (request, expected) in [(None, 30), (Some(&operation), 2), (None, 30)] {
                let view = OperationOptionsView::new(None, None, Some(account.clone()), request);
                assert_eq!(
                    view.end_to_end_latency_policy().unwrap().timeout(),
                    Duration::from_secs(expected)
                );
            }
            for seconds in [0.0, 0.5] {
                config
                    .setattr("operation_timeout_seconds", seconds)
                    .unwrap();
                let options = operation_options_from_config(Some(&config)).unwrap();
                assert_eq!(
                    options.end_to_end_latency_policy.unwrap().timeout(),
                    Duration::from_secs(1)
                );
            }
            for invalid in [-0.5, f64::NAN, f64::INFINITY] {
                config
                    .setattr("operation_timeout_seconds", invalid)
                    .unwrap();
                assert!(operation_options_from_config(Some(&config)).is_err());
            }
        });
    }

    #[test]
    fn client_headers_configure_driver_and_reject_trigger_headers() {
        crate::test_support::prepare_python();
        Python::attach(|py| {
            let config = py
                .import("types")
                .unwrap()
                .getattr("SimpleNamespace")
                .unwrap()
                .call0()
                .unwrap();
            let headers = pyo3::types::PyDict::new(py);
            headers.set_item("X-Application", "first").unwrap();
            config.setattr("headers", &headers).unwrap();
            let options = operation_options_from_config(Some(&config)).unwrap();
            assert_eq!(
                options.custom_headers.unwrap()
                    [&azure_core::http::headers::HeaderName::from_static("x-application")]
                    .as_str(),
                "first"
            );
            for name in [
                "X-MS-DOCUMENTDB-PRE-TRIGGER-INCLUDE",
                "x-ms-documentdb-post-trigger-include",
                "X-MS-DOCUMENTDB-PRE-TRIGGER-EXCLUDE",
                "x-ms-documentdb-post-trigger-exclude",
            ] {
                headers.clear();
                headers.set_item(name, "validateOrder").unwrap();
                assert!(operation_options_from_config(Some(&config)).is_err());
            }
        });
    }

    #[test]
    fn selected_runtime_outlives_its_python_owner_while_a_driver_uses_it() {
        use crate::driver_runtime::RuntimeHandle;
        use azure_data_cosmos_driver::in_memory_emulator::{
            InMemoryEmulatorHttpClient, VirtualAccountConfig, VirtualRegion,
        };
        use std::sync::Arc;
        use url::Url;

        crate::test_support::prepare_python();
        let endpoint = Url::parse("https://runtime-ownership.emulator.local").unwrap();
        let config =
            VirtualAccountConfig::new(vec![VirtualRegion::new("East US", endpoint.clone())])
                .unwrap();
        let emulator = Arc::new(InMemoryEmulatorHttpClient::new(config));
        let executor = super::runtime_context().tokio_rt;
        let first = executor
            .block_on(emulator.runtime_builder().build())
            .unwrap();
        let second = executor
            .block_on(emulator.runtime_builder().build())
            .unwrap();
        let weak_first = Arc::downgrade(&first);
        Python::attach(|py| {
            let first = Py::new(py, RuntimeHandle::new(first)).unwrap();
            let second = Py::new(py, RuntimeHandle::new(second)).unwrap();
            let acquire = |runtime: &Py<RuntimeHandle>| {
                super::acquire_driver_handle(
                    py,
                    endpoint.as_str(),
                    Some("ZW11bGF0b3Ita2V5"),
                    None,
                    None,
                    Some(runtime.borrow(py)),
                )
                .unwrap()
            };
            let a = acquire(&first);
            let b = acquire(&first);
            let c = acquire(&second);
            // Each client gets its own driver, even on the same runtime.
            assert!(!Arc::ptr_eq(&a.driver, &b.driver));
            assert!(!Arc::ptr_eq(&a.driver, &c.driver));
            // Dropping the Python runtime object doesn't stop the runtime while a
            // driver still uses it.
            drop(first);
            assert!(weak_first.upgrade().is_some());
            let operation_driver = a.driver();
            super::release_driver_handle(&a);
            super::release_driver_handle(&b);
            drop(a);
            drop(b);
            assert!(weak_first.upgrade().is_some());
            drop(operation_driver);
            assert!(weak_first.upgrade().is_none());
            super::release_driver_handle(&c);
        });
    }
}
