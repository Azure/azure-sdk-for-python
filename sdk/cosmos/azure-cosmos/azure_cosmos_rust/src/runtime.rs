// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Creates, shares, and releases drivers.
//!
//! A driver is the object that sends operations for one account. It is built
//! from the account address, the credential, and client settings such as
//! preferred regions. Database, container, and item names are not part of it;
//! they are given with each operation.
//!
//! Clients with the same account, credential, settings, and driver runtime
//! share one driver. Each `acquire_driver_handle` call adds 1 to the driver's
//! count. Each handle takes 1 away when it is released, by
//! `release_driver_handle` or when it is dropped. Releasing it again does
//! nothing. When the count reaches 0, the driver is removed from the cache. A
//! handle that an operation still holds keeps its driver alive until the
//! operation ends.
//!
//! Drivers made for different driver runtimes are never shared. All driver
//! runtimes run their work on one shared Tokio runtime.

use std::collections::{BTreeMap, HashMap};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, OnceLock, Weak};
use std::time::Duration;

use azure_core::http::headers::{HeaderName, HeaderValue};
use parking_lot::RwLock;
use pyo3::exceptions::{PyAttributeError, PyRuntimeError, PyValueError};
use pyo3::prelude::*;
use sha2::{Digest, Sha256};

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
        PartitionFailoverOptions, PartitionFailoverOptionsBuilder, PartitionTopologyCacheMode,
        ReadConsistencyStrategy, Region, ThrottlingRetryOptionsBuilder, UserAgentSuffix,
        Utf8DecodingMode,
    },
};
use tokio::runtime::Runtime as TokioRuntime;
use tokio::sync::Mutex;
use url::Url;

use crate::credential::PyTokenCredential;
use crate::driver_runtime::{default_runtime, RuntimeHandle};

// ---------------------------------------------------------------------------
// Per-process singletons
// ---------------------------------------------------------------------------

/// Retain the shared executor, independently of the selected driver runtime.
pub(crate) struct RuntimeContext {
    pub(crate) tokio_rt: &'static TokioRuntime,
}

/// One cached driver and the number of open handles to it.
///
/// A driver stores its credential and settings, so the cache key includes the
/// endpoint, credential, settings and runtime. If the key had only the endpoint,
/// clients with different credentials or settings would wrongly share one driver.
///
/// Getting a handle adds 1 to the count, and releasing a handle subtracts 1.
/// When the count reaches 0, the entry is removed from the cache. The driver
/// itself stays alive until every handle and running request has finished with it.
pub(crate) struct DriverEntry {
    pub(crate) driver: Arc<CosmosDriver>,
    #[cfg(feature = "test-probes")]
    fault_rules: HashMap<String, Arc<FaultInjectionRule>>,
    acquisition_count: usize,
}

/// A handle to one cached driver, held by one client. While the handle exists,
/// the driver stays alive. Releasing the handle lowers the cache count, but
/// requests that are already running keep using the driver until they finish.
#[pyclass(frozen, module = "azure.cosmos._rust", name = "_DriverHandle")]
pub(crate) struct DriverHandle {
    key: String,
    driver: Arc<CosmosDriver>,
    #[cfg(feature = "test-probes")]
    fault_rules: HashMap<String, Arc<FaultInjectionRule>>,
    released: AtomicBool,
}

impl DriverHandle {
    fn from_acquired_entry(key: String, entry: &DriverEntry) -> Self {
        Self {
            key,
            driver: Arc::clone(&entry.driver),
            #[cfg(feature = "test-probes")]
            fault_rules: entry.fault_rules.clone(),
            released: AtomicBool::new(false),
        }
    }

    pub(crate) fn driver(&self) -> Arc<CosmosDriver> {
        Arc::clone(&self.driver)
    }

    pub(crate) fn cache_key(&self) -> &str {
        &self.key
    }

    #[cfg(feature = "test-probes")]
    fn fault_rule(&self, rule_id: &str) -> PyResult<&Arc<FaultInjectionRule>> {
        if self.released.load(Ordering::Acquire) {
            return Err(PyValueError::new_err("the client is closed"));
        }
        self.fault_rules.get(rule_id).ok_or_else(|| {
            PyValueError::new_err(format!("unknown fault injection rule id: {rule_id:?}"))
        })
    }

    fn release(&self) {
        if !self.released.swap(true, Ordering::AcqRel) {
            release_cached_driver(&self.key, Some(&self.driver));
        }
    }
}

impl Drop for DriverHandle {
    fn drop(&mut self) {
        self.release();
    }
}

/// Calculate the count after one release and whether to remove the cache entry.
/// Zero stays zero. `DriverHandle::release` ensures that each handle
/// decreases the count at most once.
fn apply_close(acquisition_count: usize) -> (usize, bool) {
    let next = acquisition_count.saturating_sub(1);
    (next, next == 0)
}

// ---------------------------------------------------------------------------
// Cache key: endpoint, credential, client settings and runtime.
// ---------------------------------------------------------------------------
//
// * Account key: the key is hashed with SHA-256 together with a random value
//   created once per process, so the cache key never contains the account key.
//   Do not log cache keys.
// * Token credential: the key uses the Python credential object's identity, so
//   two clients match only if they pass the same object. The cached driver keeps
//   a reference to the credential, so no other credential can get the same
//   identity while the entry exists. The token itself is never read.
// * Client settings: the key uses the settings read into ClientSettings, not
//   the Python object's text form.
static IDENTITY_SALT: OnceLock<Result<[u8; 32], String>> = OnceLock::new();

fn fingerprint(parts: &[&[u8]]) -> String {
    let mut hash = Sha256::new();
    for part in parts {
        hash.update((part.len() as u64).to_be_bytes());
        hash.update(part);
    }
    format!("{:x}", hash.finalize())
}

fn master_key_fingerprint(master_key: &str) -> PyResult<String> {
    let salt = IDENTITY_SALT
        .get_or_init(|| {
            let mut bytes = [0; 32];
            getrandom::fill(&mut bytes)
                .map_err(|error| format!("driver identity entropy failed: {error}"))?;
            Ok(bytes)
        })
        .as_ref()
        .map_err(|error| PyRuntimeError::new_err(error.clone()))?;
    Ok(format!(
        "mk:{}",
        fingerprint(&[salt, master_key.as_bytes()])
    ))
}

/// Fingerprint a token credential by its Python object identity, tagged `tc:`. The
/// tag distinguishes it from an account-key fingerprint.
fn token_credential_fingerprint(object_id: usize) -> String {
    format!("tc:{object_id:x}")
}

fn config_fingerprint_from_value(value: &serde_json::Value) -> String {
    format!("cfg:{}", fingerprint(&[value.to_string().as_bytes()]))
}

/// A copy of every client setting used to build the cache key and to create the driver.
/// It is read from Python once, while Python's global interpreter lock (GIL) is held,
/// so later work can run without the lock. The cache key is built from this struct
/// as JSON, so a field added here automatically becomes part of the key.
#[derive(Default, serde::Serialize)]
struct ClientSettings {
    preferred_locations: Vec<String>,
    excluded_locations: Vec<String>,
    throttling_max_retry_count: Option<u32>,
    throttling_max_retry_wait_time_seconds: Option<f64>,
    hedging_threshold_ms: Option<u64>,
    user_agent_suffix: Option<String>,
    read_consistency_strategy: Option<String>,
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
        validate_runtime_configuration(config)?;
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
            hedging_threshold_ms: get_config_opt(config, "hedging_threshold_ms")?,
            user_agent_suffix: get_config_opt::<String>(config, "user_agent_suffix")?
                .filter(|value| !value.is_empty()),
            read_consistency_strategy: get_config_opt(config, "read_consistency_strategy")?,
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

    fn fingerprint(&self) -> PyResult<String> {
        let value = serde_json::to_value(self).map_err(|error| {
            PyRuntimeError::new_err(format!("invalid client settings identity: {error}"))
        })?;
        Ok(config_fingerprint_from_value(&value))
    }
}

fn get_numeric_config_opt<'py, T>(config: &Bound<'py, PyAny>, name: &str) -> PyResult<Option<T>>
where
    T: FromPyObject<'py>,
{
    let Some(value) = get_config_opt::<PyObject>(config, name)? else {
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
    value
        .extract()
        .map(Some)
        .map_err(|error| PyValueError::new_err(format!("client config field {name:?}: {error}")))
}

/// Combine the endpoint, credential and settings parts into one SHA-256 hash.
/// Each part's length is hashed before the part, so splitting the same text
/// differently, such as "ab" + "c" and "a" + "bc", gives different keys.
fn compose_cache_key(endpoint: &str, credential_fp: &str, config_fp: &str) -> String {
    format!(
        "driver:{}",
        fingerprint(&[
            endpoint.as_bytes(),
            credential_fp.as_bytes(),
            config_fp.as_bytes()
        ])
    )
}

fn account_scope(py: Python<'_>, endpoint: &str) -> PyResult<String> {
    py.import_bound("azure.cosmos._base")?
        .getattr("create_scope_from_url")?
        .call1((endpoint,))?
        .extract()
}

/// Compute the driver identity without initializing RuntimeContext,
/// acquiring a CosmosDriver reference, or asking the credential for a token.
fn driver_identity_from_settings(
    endpoint: &str,
    master_key: Option<&str>,
    settings: &ClientSettings,
    credential: Option<&Bound<'_, PyAny>>,
) -> PyResult<String> {
    validate_auth_inputs(master_key, credential)?;
    let endpoint_url = Url::parse(endpoint)
        .map_err(|error| PyValueError::new_err(format!("invalid endpoint URL: {error}")))?;
    let credential_fp = match credential {
        Some(token_credential) => format!(
            "{}:scope:{}",
            token_credential_fingerprint(token_credential.as_ptr() as usize),
            fingerprint(&[account_scope(token_credential.py(), endpoint)?.as_bytes()])
        ),
        None => master_key_fingerprint(
            master_key.ok_or_else(|| PyValueError::new_err(AUTH_REQUIRED_ERROR))?,
        )?,
    };
    Ok(compose_cache_key(
        endpoint_url.as_str(),
        &credential_fp,
        &settings.fingerprint()?,
    ))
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
static DRIVERS: OnceLock<RwLock<HashMap<String, DriverEntry>>> = OnceLock::new();
static DRIVER_CREATIONS: OnceLock<RwLock<HashMap<String, Weak<DriverCreation>>>> = OnceLock::new();

/// Return the driver cache, creating the empty table if needed.
/// Each driver identity maps to a CosmosDriver object and its acquisition count.
/// Creating this table alone does not create CosmosDriverRuntime or a driver.
pub(crate) fn drivers() -> &'static RwLock<HashMap<String, DriverEntry>> {
    DRIVERS.get_or_init(|| RwLock::new(HashMap::new()))
}

/// The creation lock for one cache key. The caller creating the driver and any callers
/// waiting for it hold a reference to this lock. It is separate from the cached driver:
/// it exists only while a creation is in progress or being waited for.
struct DriverCreation {
    key: String,
    lock: Mutex<()>,
}

fn driver_creations() -> &'static RwLock<HashMap<String, Weak<DriverCreation>>> {
    DRIVER_CREATIONS.get_or_init(|| RwLock::new(HashMap::new()))
}

/// Return the creation lock for this key, adding a new one to the list if none is alive.
/// The list holds only Weak references, so a lock is deleted once no caller uses it.
fn driver_creation(key: &str) -> Arc<DriverCreation> {
    let mut creations = driver_creations().write();
    if let Some(creation) = creations.get(key).and_then(Weak::upgrade) {
        return creation;
    }
    let creation = Arc::new(DriverCreation {
        key: key.to_owned(),
        lock: Mutex::new(()),
    });
    creations.insert(key.to_owned(), Arc::downgrade(&creation));
    creation
}

impl Drop for DriverCreation {
    fn drop(&mut self) {
        let mut creations = driver_creations().write();
        // Before this runs, a new caller may already have put a new lock for this key
        // in the list. Remove the entry only if it still points to this lock.
        if creations
            .get(&self.key)
            .is_some_and(|entry| std::ptr::eq(entry.as_ptr(), self))
        {
            creations.remove(&self.key);
        }
    }
}

/// If a driver is cached for this key, add 1 to its count of open handles and
/// return a new handle to it. Return None if no driver is cached.
/// Both steps happen while the cache is locked, so a client closing at the same
/// time cannot remove the driver in between.
fn acquire_cached_driver(key: &str) -> Option<DriverHandle> {
    let mut cache = drivers().write();
    let entry = cache.get_mut(key)?;
    entry.acquisition_count += 1;
    Some(DriverHandle::from_acquired_entry(key.to_owned(), entry))
}

/// Return a handle to the cached driver for this key, creating the driver if needed.
/// If two clients ask for the same key at the same time, only one creates the driver.
/// The other waits on a lock for this key, then finds the new driver in the cache.
/// Other keys are not blocked. If creation fails, nothing is cached and the next caller tries again.
fn acquire_driver_handle_with(
    py: Python<'_>,
    key: String,
    create: impl FnOnce() -> PyResult<DriverEntry>,
) -> PyResult<DriverHandle> {
    if let Some(handle) = acquire_cached_driver(&key) {
        return Ok(handle);
    }

    let creation = driver_creation(&key);
    // Release the GIL while waiting, because the caller creating the driver may need
    // to run Python code, such as a credential call. The guard is dropped before
    // `creation`, so the lock stays alive while it is held.
    let _guard = py.allow_threads(|| runtime_context().tokio_rt.block_on(creation.lock.lock()));
    if let Some(handle) = acquire_cached_driver(&key) {
        return Ok(handle);
    }

    // If creation fails, nothing is cached, and the next caller waiting for this key
    // tries again. Only this key is locked while creating, so other keys and clients
    // closing at the same time are not blocked.
    let entry = create()?;
    let handle = DriverHandle::from_acquired_entry(key.clone(), &entry);
    drivers().write().insert(key, entry);
    Ok(handle)
}

pub(crate) fn runtime_context() -> &'static RuntimeContext {
    RUNTIME_CONTEXT.get_or_init(|| RuntimeContext {
        tokio_rt: pyo3_async_runtimes::tokio::get_runtime(),
    })
}

/// Reject unsupported client configuration without initializing a runtime.
#[pyfunction(name = "_validate_runtime_configuration")]
#[pyo3(signature = (config=None))]
pub(crate) fn validate_runtime_configuration(config: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
    if let Some(config) = config {
        crate::wire::settings::reject_consistency_level(config)?;
        #[cfg(not(feature = "test-probes"))]
        if get_config_opt::<Vec<PyObject>>(config, "fault_injection_rules")?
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

/// Return an initialized RuntimeContext without creating it.
/// Operation helpers use its Tokio runtime. Missing initialization raises an
/// error naming the required acquisition step.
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
/// Matching calls share one driver. Each call adds 1 to that driver's count,
/// and `release_driver_handle` takes 1 away. If no matching driver exists, one
/// is created. Only one creation runs at a time for the same key; other keys
/// are not blocked.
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
    let runtime_ctx = runtime_context();
    let selected_runtime = match runtime {
        Some(runtime) => runtime.clone(),
        None => py.allow_threads(|| runtime_ctx.tokio_rt.block_on(default_runtime()))?,
    };

    let key = format!(
        "{}:runtime-{}",
        driver_identity_from_settings(endpoint, master_key, &settings, credential)?,
        selected_runtime.id
    );

    acquire_driver_handle_with(py, key, || {
        // Python clients default to no hedging, even when no config was prepared.
        let operation_options = operation_options_from_settings(&settings)?;
        let preferred_regions = preferred_regions_from_settings(&settings)?;
        let user_agent_suffix = user_agent_suffix_from_settings(&settings)?;
        #[cfg(feature = "test-probes")]
        let fault_rules = fault_rules_from_settings(&settings)?;

        // No matching driver is cached. Prepare the account details without holding the
        // cache lock. For a token credential, PyTokenCredential calls the Python credential.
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

        // Create the driver on Tokio with the GIL released. Drivers for different keys
        // can be created at the same time. Callers with the same key wait for this
        // attempt, then check the cache again.
        let driver_runtime = Arc::clone(&selected_runtime.driver_runtime);
        let build_task = runtime_ctx
            .tokio_rt
            .spawn(async move { driver_runtime.create_driver(driver_options).await });
        let driver = py
            .allow_threads(|| runtime_ctx.tokio_rt.block_on(build_task))
            .map_err(|join_error| {
                PyRuntimeError::new_err(format!("driver init task failed: {join_error}"))
            })?
            .map_err(|error| crate::wire::driver_setup_error(py, error))?;

        Ok(DriverEntry {
            driver,
            #[cfg(feature = "test-probes")]
            fault_rules: fault_rules
                .into_iter()
                .map(|rule| (rule.id().to_string(), rule))
                .collect(),
            acquisition_count: 1,
        })
    })
}

pub(crate) fn partition_failover_options() -> PyResult<PartitionFailoverOptions> {
    // Preserve container resolution without eagerly fetching the physical map.
    PartitionFailoverOptionsBuilder::new()
        .with_partition_topology_cache_mode(PartitionTopologyCacheMode::Lazy)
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
/// Unless the app enables hedging, the client does not send extra requests to
/// other regions to avoid waiting for a slow response.
fn operation_options_from_settings(settings: &ClientSettings) -> PyResult<OperationOptions> {
    let mut builder =
        OperationOptionsBuilder::new().with_availability_strategy(AvailabilityStrategy::Disabled);
    if let Some(mode) = settings.utf8_decoding_mode.as_deref() {
        builder = builder.with_utf8_decoding_mode(utf8_decoding_mode_from_str(mode)?);
    }
    if let Some(seconds) = settings.operation_timeout_seconds {
        let timeout = Duration::try_from_secs_f64(seconds)
            .map_err(|_| PyValueError::new_err("timeout must be finite seconds within range"))?;
        if timeout < Duration::from_secs(1) {
            return Err(PyValueError::new_err("timeout must be at least one second"));
        }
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

    // hedging threshold -> AvailabilityStrategy::Hedging. Present only when the
    // customer app enabled hedging (availability_strategy True / dict). The
    // Python part of the SDK already checks that the threshold is above 0. This
    // check also catches settings built by hand.
    if let Some(threshold_ms) = settings.hedging_threshold_ms {
        let threshold = HedgeThreshold::new(Duration::from_millis(threshold_ms))
            .ok_or_else(|| PyValueError::new_err("hedging_threshold_ms must be positive"))?;
        builder = builder.with_availability_strategy(AvailabilityStrategy::Hedging(
            HedgingStrategy::new(threshold),
        ));
    }

    if let Some(strategy) = &settings.read_consistency_strategy {
        builder = builder.with_read_consistency_strategy(read_consistency_from_str(strategy)?);
    }

    Ok(builder.build())
}

fn client_headers_from_config(
    config: Option<&Bound<'_, PyAny>>,
) -> PyResult<BTreeMap<String, String>> {
    let mut headers = BTreeMap::new();
    if let Some(config) = config {
        if let Some(value) = get_config_opt::<PyObject>(config, "headers")? {
            for pair in value.bind(config.py()).call_method0("items")?.iter()? {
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
    T: FromPyObject<'py>,
{
    match config.getattr(attr) {
        Ok(value) => value
            .extract::<Option<T>>()
            .map_err(|e| PyValueError::new_err(format!("client config field {attr:?}: {e}"))),
        Err(err) => {
            if err.is_instance_of::<PyAttributeError>(config.py()) {
                Ok(None)
            } else {
                Err(err)
            }
        }
    }
}

/// Release this handle's cache acquisition at most once.
/// The handle itself continues to own its driver until its last Python reference drops.
#[pyfunction]
pub(crate) fn release_driver_handle(driver_handle: &DriverHandle) -> PyResult<()> {
    driver_handle.release();
    Ok(())
}

fn release_cached_driver(key: &str, expected: Option<&Arc<CosmosDriver>>) {
    // Remove the cache entry while holding the lock, then release the lock before
    // dropping the entry. Other handles or operations may still keep the driver alive.
    let evicted: Option<DriverEntry> = {
        let mut cache = drivers().write();
        let evict = match cache.get_mut(key) {
            Some(entry) if expected.is_none_or(|driver| Arc::ptr_eq(driver, &entry.driver)) => {
                let (next, evict) = apply_close(entry.acquisition_count);
                entry.acquisition_count = next;
                evict
            }
            _ => false,
        };
        if evict {
            cache.remove(key)
        } else {
            None
        }
    };
    if let Some(entry) = &evicted {
        crate::wire::forget_used_containers(&entry.driver);
    }
    drop(evicted);
}

#[cfg(test)]
fn release_driver_key(key: &str) -> PyResult<()> {
    release_cached_driver(key, None);
    Ok(())
}

#[cfg(feature = "test-probes")]
#[pyfunction]
pub(crate) fn _debug_fault_injection_rule_hit_count(
    driver_handle: &DriverHandle,
    rule_id: &str,
) -> PyResult<u32> {
    let rule = driver_handle.fault_rule(rule_id)?;
    Ok(rule.hit_count())
}

/// Toggle only an explicitly configured rule; callers must use isolated rule IDs.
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

/// Inspect already-cached regions without causing a metadata request.
#[cfg(feature = "test-probes")]
#[pyfunction]
pub(crate) fn _debug_cached_account_regions(
    py: Python<'_>,
    driver_handle: &DriverHandle,
) -> PyResult<Option<(Vec<String>, Vec<String>)>> {
    let driver = driver_handle.driver();
    let runtime = require_runtime_context("inspect cached account regions")?;
    Ok(py.allow_threads(|| {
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
fn config_fingerprint(config: Option<&Bound<'_, PyAny>>) -> PyResult<String> {
    ClientSettings::from_python(config)?.fingerprint()
}

#[cfg(test)]
fn operation_options_from_config(config: Option<&Bound<'_, PyAny>>) -> PyResult<OperationOptions> {
    operation_options_from_settings(&ClientSettings::from_python(config)?)
}

#[cfg(test)]
fn preferred_regions_from_config(config: &Bound<'_, PyAny>) -> PyResult<Vec<Region>> {
    preferred_regions_from_settings(&ClientSettings::from_python(Some(config))?)
}

#[cfg(test)]
fn driver_identity(
    endpoint: &str,
    master_key: Option<&str>,
    config: Option<&Bound<'_, PyAny>>,
    credential: Option<&Bound<'_, PyAny>>,
) -> PyResult<String> {
    driver_identity_from_settings(
        endpoint,
        master_key,
        &ClientSettings::from_python(config)?,
        credential,
    )
}
#[cfg(test)]
mod tests {
    use super::*;
    use azure_data_cosmos_driver::options::{
        AvailabilityStrategy, HedgeThreshold, HedgingStrategy, OperationOptionsBuilder,
        OperationOptionsView, ReadConsistencyStrategy,
    };
    use pyo3::exceptions::PyValueError;
    use pyo3::types::{PyModule, PyString};
    use std::time::Duration;

    #[cfg(feature = "test-probes")]
    #[test]
    fn fault_rules_isolate_driver_identity_and_preserve_regional_filters() {
        let mut settings = ClientSettings::default();
        let without_rules = settings.fingerprint().unwrap();
        let json = r#"[{"id":"outage","operation_type":"ReadItem","region":"East US",
            "container_id":"items","status_code":503,"enabled":false,"hit_limit":1}]"#;
        settings.fault_injection_rules = serde_json::from_str(json).unwrap();
        let disabled = settings.fingerprint().unwrap();
        assert_ne!(without_rules, disabled);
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
        settings.fault_injection_rules[0].enabled = true;
        assert_ne!(settings.fingerprint().unwrap(), disabled);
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
    fn driver_acquisition_reads_settings_once_on_cache_miss_and_hit() {
        use crate::driver_runtime::RuntimeHandle;
        use azure_data_cosmos_driver::in_memory_emulator::{
            InMemoryEmulatorHttpClient, VirtualAccountConfig, VirtualRegion,
        };
        use std::sync::Arc;
        use url::Url;

        crate::test_support::prepare_python();
        let endpoint = Url::parse("https://settings-snapshot.emulator.local").unwrap();
        let account =
            VirtualAccountConfig::new(vec![VirtualRegion::new("East US", endpoint.clone())])
                .unwrap();
        let emulator = Arc::new(InMemoryEmulatorHttpClient::new(account));
        let runtime = super::runtime_context()
            .tokio_rt
            .block_on(emulator.runtime_builder().build())
            .unwrap();
        Python::with_gil(|py| {
            let runtime = Py::new(py, RuntimeHandle::new(runtime)).unwrap();
            let module = PyModule::from_code_bound(
                py,
                r#"
from types import SimpleNamespace
class ReadOnce(SimpleNamespace):
    def __getattribute__(self, name):
        if not name.startswith("_"):
            reads = super().__getattribute__("_reads")
            assert name not in reads, f"{name} read twice"
            reads.add(name)
        return super().__getattribute__(name)
config = ReadOnce(
    _reads=set(), preferred_locations=("East US",), excluded_locations=(),
    throttling_max_retry_count=3, throttling_max_retry_wait_time_seconds=2.5,
    hedging_threshold_ms=500, user_agent_suffix="snapshot", read_consistency_strategy="Session",
    aad_scope_override="https://snapshot.invalid/.default", operation_timeout_seconds=30,
    headers={"x-test": "snapshot"})
"#,
                "settings_snapshot.py",
                "settings_snapshot",
            )
            .unwrap();
            let config = module.getattr("config").unwrap();
            let acquire = || {
                super::acquire_driver_handle(
                    py,
                    endpoint.as_str(),
                    Some("ZW11bGF0b3Ita2V5"),
                    Some(&config),
                    None,
                    Some(runtime.borrow(py)),
                )
                .unwrap()
            };
            let first = acquire();
            config
                .getattr("_reads")
                .unwrap()
                .call_method0("clear")
                .unwrap();
            let second = acquire();
            assert!(Arc::ptr_eq(&first.driver, &second.driver));
            super::release_driver_handle(&first).unwrap();
            super::release_driver_handle(&second).unwrap();
        });
    }

    #[test]
    fn settings_snapshot_keeps_identity_and_driver_options_together_after_python_mutation() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let module = PyModule::from_code_bound(
                py,
                r#"
from types import SimpleNamespace
config = SimpleNamespace(
    preferred_locations=["East US"], headers={"x-test": "original"},
    throttling_max_retry_count=3, aad_scope_override="https://original.invalid/.default")
def mutate():
    config.preferred_locations[:] = ["West US"]
    config.headers["x-test"] = "changed"
    config.throttling_max_retry_count = 9
    config.aad_scope_override = "https://changed.invalid/.default"
"#,
                "settings_mutation.py",
                "settings_mutation",
            )
            .unwrap();
            let config = module.getattr("config").unwrap();
            let settings = super::ClientSettings::from_python(Some(&config)).unwrap();
            let fingerprint = settings.fingerprint().unwrap();
            module.getattr("mutate").unwrap().call0().unwrap();
            assert_eq!(fingerprint, settings.fingerprint().unwrap());
            assert_ne!(
                fingerprint,
                super::config_fingerprint(Some(&config)).unwrap()
            );
            assert_eq!(
                super::preferred_regions_from_settings(&settings).unwrap(),
                vec![super::Region::from("East US")],
            );
            assert_eq!(
                settings.aad_scope_override.as_deref(),
                Some("https://original.invalid/.default")
            );
            let options = super::operation_options_from_settings(&settings).unwrap();
            let header = azure_core::http::headers::HeaderName::from_static("x-test");
            assert_eq!(
                options.custom_headers.unwrap()[&header].as_str(),
                "original"
            );
            assert_eq!(
                options.throttling_retry_options.unwrap().max_retry_count,
                Some(3)
            );
        });
    }

    #[test]
    fn client_headers_configure_driver_and_isolate_cached_clients() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let config = py
                .import_bound("types")
                .unwrap()
                .getattr("SimpleNamespace")
                .unwrap()
                .call0()
                .unwrap();
            let headers = pyo3::types::PyDict::new_bound(py);
            headers.set_item("X-Application", "first").unwrap();
            config.setattr("headers", &headers).unwrap();
            let first = super::config_fingerprint(Some(&config)).unwrap();
            let options = operation_options_from_config(Some(&config)).unwrap();
            assert_eq!(
                options.custom_headers.unwrap()
                    [&azure_core::http::headers::HeaderName::from_static("x-application")]
                    .as_str(),
                "first"
            );
            headers.clear();
            headers.set_item("x-application", "first").unwrap();
            assert_eq!(first, super::config_fingerprint(Some(&config)).unwrap());
            headers.set_item("x-application", "second").unwrap();
            assert_ne!(first, super::config_fingerprint(Some(&config)).unwrap());
            for name in [
                "X-MS-DOCUMENTDB-PRE-TRIGGER-INCLUDE",
                "x-ms-documentdb-post-trigger-include",
                "X-MS-DOCUMENTDB-PRE-TRIGGER-EXCLUDE",
                "x-ms-documentdb-post-trigger-exclude",
            ] {
                headers.clear();
                headers.set_item(name, "validateOrder").unwrap();
                assert!(super::config_fingerprint(Some(&config)).is_err());
                assert!(operation_options_from_config(Some(&config)).is_err());
            }
        });
    }

    #[test]
    fn client_config_rejects_invalid_retries_and_regions() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let config = PyModule::import_bound(py, "types")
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
            assert!(super::preferred_regions_from_config(&config).is_err());
            config.setattr("preferred_locations", vec![" "]).unwrap();
            assert!(super::preferred_regions_from_config(&config).is_err());
            config.setattr("excluded_locations", vec![123]).unwrap();
            assert!(operation_options_from_config(Some(&config)).is_err());
            config.setattr("excluded_locations", vec![" "]).unwrap();
            assert!(operation_options_from_config(Some(&config)).is_err());
        });
    }

    #[test]
    fn client_hedging_defaults_to_disabled_with_or_without_config() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let options = operation_options_from_config(None).unwrap();
            assert_eq!(
                options.availability_strategy,
                Some(AvailabilityStrategy::Disabled)
            );
            let module = PyModule::from_code_bound(
                py,
                r#"
class Empty:
    pass
class Missing:
    preferred_locations = ("West US",)
class ExplicitNone:
    hedging_threshold_ms = None
    read_consistency_strategy = "Session"
"#,
                "hedging_config_test.py",
                "hedging_config_test",
            )
            .unwrap();
            for name in ["Empty", "Missing", "ExplicitNone"] {
                let config = module.getattr(name).unwrap().call0().unwrap();
                let options = operation_options_from_config(Some(&config)).unwrap();
                assert_eq!(
                    options.availability_strategy,
                    Some(AvailabilityStrategy::Disabled)
                );
                if name == "ExplicitNone" {
                    assert_eq!(
                        options.read_consistency_strategy,
                        Some(ReadConsistencyStrategy::Session)
                    );
                }
            }
        });
    }

    #[test]
    fn client_hedging_enabled_preserves_default_and_custom_thresholds() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let types = PyModule::import_bound(py, "types").unwrap();
            for threshold_ms in [500_u64, 25] {
                let config = types.getattr("SimpleNamespace").unwrap().call0().unwrap();
                config
                    .setattr("hedging_threshold_ms", threshold_ms)
                    .unwrap();
                let options = operation_options_from_config(Some(&config)).unwrap();
                let expected = AvailabilityStrategy::Hedging(HedgingStrategy::new(
                    HedgeThreshold::new(Duration::from_millis(threshold_ms)).unwrap(),
                ));
                assert_eq!(options.availability_strategy, Some(expected));
            }
        });
    }

    #[test]
    fn client_hedging_rejects_invalid_threshold_instead_of_disabling_silently() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let config = PyModule::import_bound(py, "types")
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
    fn client_hedging_default_allows_explicit_request_override() {
        let account = std::sync::Arc::new(operation_options_from_config(None).unwrap());
        let enabled = AvailabilityStrategy::Hedging(HedgingStrategy::new(
            HedgeThreshold::new(Duration::from_millis(50)).unwrap(),
        ));
        let operation = OperationOptionsBuilder::new()
            .with_availability_strategy(enabled)
            .build();
        let view = OperationOptionsView::new(None, None, Some(account.clone()), Some(&operation));
        assert_eq!(view.availability_strategy(), Some(&enabled));
        let view = OperationOptionsView::new(None, None, Some(account), None);
        assert_eq!(
            view.availability_strategy(),
            Some(&AvailabilityStrategy::Disabled)
        );
    }

    // Checks only the new count and whether to remove the entry. Nothing is
    // removed from the cache.
    #[test]
    fn apply_close_decrements_acquisition_count_and_reports_zero() {
        // One release from a count of two leaves one acquisition.
        assert_eq!(apply_close(2), (1, false));
        // Releasing the last acquisition requests removal.
        assert_eq!(apply_close(1), (0, true));
    }

    #[test]
    fn apply_close_keeps_zero_and_requests_removal() {
        // A handle can't be released twice, so the count should never already be
        // zero. This checks that a zero count is still handled safely.
        assert_eq!(apply_close(0), (0, true));
    }

    #[tokio::test]
    async fn release_preserves_other_clients_and_operation_references() {
        use azure_data_cosmos_driver::{
            in_memory_emulator::{InMemoryEmulatorHttpClient, VirtualAccountConfig, VirtualRegion},
            models::AccountReference,
            options::DriverOptions,
        };
        use std::sync::Arc;
        use url::Url;

        let endpoint = Url::parse("https://close.emulator.local").unwrap();
        let config =
            VirtualAccountConfig::new(vec![VirtualRegion::new("East US", endpoint.clone())])
                .unwrap();
        let emulator = Arc::new(InMemoryEmulatorHttpClient::new(config));
        let runtime = emulator.runtime_builder().build().await.unwrap();
        let account = AccountReference::with_account_key(endpoint, "ZW11bGF0b3Ita2V5");
        let driver = runtime
            .create_driver(DriverOptions::builder(account).build())
            .await
            .unwrap();
        let weak_driver = Arc::downgrade(&driver);
        let key = "close-reference-lifetime-test";
        super::drivers().write().insert(
            key.to_string(),
            super::DriverEntry {
                driver,
                #[cfg(feature = "test-probes")]
                fault_rules: Default::default(),
                acquisition_count: 2,
            },
        );

        super::release_driver_key(key).unwrap();
        let operation_driver = {
            let cache = super::drivers().read();
            let entry = cache.get(key).unwrap();
            assert_eq!(entry.acquisition_count, 1);
            Arc::clone(&entry.driver)
        };
        super::release_driver_key(key).unwrap();
        assert!(!super::drivers().read().contains_key(key));
        assert!(weak_driver.upgrade().is_some());

        super::release_driver_key(key).unwrap();
        assert!(weak_driver.upgrade().is_some());
        drop(operation_driver);
        assert!(weak_driver.upgrade().is_none());
    }

    #[test]
    fn client_read_consistency_preserves_explicit_and_absent_strategies() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let config = py
                .import_bound("types")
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
        Python::with_gil(|py| {
            let module = PyModule::from_code_bound(
                py,
                r#"
class Config:
    proxy_allowed = False
    connection_timeout_seconds = 1.25
"#,
                "runtime_settings_test.py",
                "runtime_settings_test",
            )
            .expect("module must compile");
            let config = module
                .getattr("Config")
                .and_then(|cls| cls.call0())
                .expect("Config() should construct");

            let error = super::validate_runtime_configuration(Some(&config)).unwrap_err();
            assert!(error.is_instance_of::<PyValueError>(py));
            assert!(error.to_string().contains("CosmosRuntime"));
            assert!(super::validate_runtime_configuration(None).is_ok());
        });
    }

    #[test]
    fn acquisition_identity_covers_config_and_credential_without_starting_driver() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let module = PyModule::from_code_bound(
                py,
                r#"
from types import SimpleNamespace
class Config(SimpleNamespace):
    def __repr__(self):
        raise AssertionError("identity must not use repr")
class Credential:
    def get_token(self, *args, **kwargs):
        raise AssertionError("identity must not request a token")
credential = Credential()
baseline = Config()
variants = [
    Config(preferred_locations=("East US",)),
    Config(excluded_locations=("Central US",)),
    Config(throttling_max_retry_count=7),
    Config(throttling_max_retry_wait_time_seconds=12.5),
    Config(hedging_threshold_ms=250),
    Config(user_agent_suffix="checkout-west"),
    Config(read_consistency_strategy="Eventual"),
]
"#,
                "identity_test.py",
                "identity_test",
            )
            .unwrap();
            let url = "https://identity.invalid";
            let baseline = module.getattr("baseline").unwrap();
            let identity = super::driver_identity(url, Some("key"), Some(&baseline), None).unwrap();
            assert_eq!(
                identity,
                super::driver_identity(url, Some("key"), None, None).unwrap()
            );
            for config in module.getattr("variants").unwrap().iter().unwrap() {
                let config = config.unwrap();
                assert_ne!(
                    identity,
                    super::driver_identity(url, Some("key"), Some(&config), None).unwrap()
                );
            }
            assert_ne!(
                identity,
                super::driver_identity(url, Some("different-key"), None, None).unwrap()
            );
            let credential = module.getattr("credential").unwrap();
            let token_identity =
                super::driver_identity(url, None, None, Some(&credential)).unwrap();
            assert_ne!(identity, token_identity);
            assert_eq!(
                token_identity,
                super::driver_identity(url, None, None, Some(&credential)).unwrap()
            );
            let unicode_endpoint = "https://b\u{fc}cher.invalid";
            let ascii_endpoint = "https://xn--bcher-kva.invalid";
            assert_eq!(
                url::Url::parse(unicode_endpoint).unwrap(),
                url::Url::parse(ascii_endpoint).unwrap()
            );
            assert_ne!(
                super::driver_identity(unicode_endpoint, None, None, Some(&credential)).unwrap(),
                super::driver_identity(ascii_endpoint, None, None, Some(&credential)).unwrap()
            );
            let scope_config = module.getattr("Config").unwrap().call0().unwrap();
            scope_config.setattr("aad_scope_override", "").unwrap();
            assert_eq!(
                token_identity,
                super::driver_identity(url, None, Some(&scope_config), Some(&credential)).unwrap()
            );
            scope_config
                .setattr("aad_scope_override", "https://identity.invalid/.default")
                .unwrap();
            let overridden =
                super::driver_identity(url, None, Some(&scope_config), Some(&credential)).unwrap();
            // Here the scope set by the app is the account's own scope. The identity
            // still differs, because a scope set by the app is never swapped for the
            // general Cosmos DB scope.
            assert_ne!(token_identity, overridden);
            assert_eq!(
                overridden,
                super::driver_identity(url, None, Some(&scope_config), Some(&credential)).unwrap()
            );
            scope_config
                .setattr("aad_scope_override", "https://other.invalid/.default")
                .unwrap();
            assert_ne!(
                overridden,
                super::driver_identity(url, None, Some(&scope_config), Some(&credential)).unwrap()
            );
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
        Python::with_gil(|py| {
            let cred = PyString::new_bound(py, "token-credential").into_any();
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
        Python::with_gil(|py| {
            let module = PyModule::from_code_bound(
                py,
                r#"
class Config:
    @property
    def exploding(self):
        raise RuntimeError("boom")
"#,
                "runtime_config_test.py",
                "runtime_config_test",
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

    // ---- Cache keys and fingerprints ------------------------------------------
    //
    // A fingerprint is a short value computed from a credential or from the
    // client settings. A cache key joins the endpoint, the credential
    // fingerprint and the settings fingerprint. These tests try a few sample
    // values. They don't create drivers or sign in to the service. Two samples
    // giving different results doesn't prove that no two inputs ever match.

    #[test]
    fn master_key_fingerprint_is_stable_for_equal_keys() {
        // Equal key strings produce the same fingerprint within this process.
        assert_eq!(
            master_key_fingerprint("secret-key").unwrap(),
            master_key_fingerprint("secret-key").unwrap()
        );
    }

    #[test]
    fn master_key_fingerprint_differs_for_different_keys() {
        // These two sample keys produce different fingerprints.
        assert_ne!(
            master_key_fingerprint("key-a").unwrap(),
            master_key_fingerprint("key-b").unwrap()
        );
    }

    #[test]
    fn master_key_fingerprint_does_not_leak_the_key() {
        // The fingerprint doesn't contain the key as plain text. That alone
        // doesn't make a fingerprint safe to write to logs.
        let key = "super-secret-master-key";
        let fp = master_key_fingerprint(key).unwrap();
        assert!(fp.starts_with("mk:"));
        assert_eq!(fp.len(), 3 + 64);
        assert!(!fp.contains(key));
    }

    #[test]
    fn master_key_and_token_fingerprints_never_collide() {
        // Account key fingerprints start with `mk:` and token credential
        // fingerprints start with `tc:`, so the two kinds can never be equal.
        let master = master_key_fingerprint("anything").unwrap();
        let token = token_credential_fingerprint(0xDEAD_BEEF);
        assert!(master.starts_with("mk:"));
        assert!(token.starts_with("tc:"));
        assert_ne!(master, token);
    }

    #[test]
    fn token_credential_fingerprint_tracks_object_identity() {
        // Uses made-up object addresses. No real credentials or drivers are
        // involved.
        assert_eq!(
            token_credential_fingerprint(0x1000),
            token_credential_fingerprint(0x1000)
        );
        assert_ne!(
            token_credential_fingerprint(0x1000),
            token_credential_fingerprint(0x2000)
        );
    }

    #[test]
    fn config_fingerprint_is_stable_and_distinguishes() {
        let a = serde_json::json!({"preferred_locations": ["West US"]});
        let b = serde_json::json!({"preferred_locations": ["East US"]});
        assert_eq!(
            config_fingerprint_from_value(&a),
            config_fingerprint_from_value(&a)
        );
        assert_ne!(
            config_fingerprint_from_value(&a),
            config_fingerprint_from_value(&b)
        );
    }

    #[test]
    fn config_and_credential_fingerprints_never_collide() {
        // Settings fingerprints start with `cfg:`, so they can never equal a
        // credential fingerprint.
        let cfg = config_fingerprint_from_value(&serde_json::json!({}));
        assert!(cfg.starts_with("cfg:"));
        assert!(!cfg.starts_with("mk:"));
        assert!(!cfg.starts_with("tc:"));
    }

    #[test]
    fn cache_key_separates_endpoint_credential_and_config() {
        let endpoint = "https://acct.documents.azure.com";
        let cred_a = master_key_fingerprint("key-a").unwrap();
        let cred_b = master_key_fingerprint("key-b").unwrap();
        let cfg_a = config_fingerprint_from_value(&serde_json::json!({"value": "a"}));
        let cfg_b = config_fingerprint_from_value(&serde_json::json!({"value": "b"}));

        // Equal endpoint and fingerprint strings produce an equal cache key.
        assert_eq!(
            compose_cache_key(endpoint, &cred_a, &cfg_a),
            compose_cache_key(endpoint, &cred_a, &cfg_a)
        );
        // Changing this sample credential fingerprint changes the key.
        assert_ne!(
            compose_cache_key(endpoint, &cred_a, &cfg_a),
            compose_cache_key(endpoint, &cred_b, &cfg_a)
        );
        // Changing this sample config fingerprint changes the key.
        assert_ne!(
            compose_cache_key(endpoint, &cred_a, &cfg_a),
            compose_cache_key(endpoint, &cred_a, &cfg_b)
        );
        // A different endpoint changes the key.
        assert_ne!(
            compose_cache_key(endpoint, &cred_a, &cfg_a),
            compose_cache_key("https://other.documents.azure.com", &cred_a, &cfg_a)
        );
    }

    #[test]
    fn cache_key_length_prefix_prevents_component_aliasing() {
        assert_ne!(
            compose_cache_key("ab", "c", "d"),
            compose_cache_key("a", "bc", "d")
        );
        assert_ne!(
            compose_cache_key("a", "b", "cd"),
            compose_cache_key("a", "bc", "d")
        );
        assert_ne!(
            compose_cache_key("a\u{1f}b", "c", "d"),
            compose_cache_key("a", "b\u{1f}c", "d")
        );
    }

    #[test]
    fn driver_identity_canonicalizes_endpoint_without_erasing_path_or_query() {
        let base = super::driver_identity("https://acct.example", Some("key"), None, None).unwrap();
        assert_eq!(base.len(), "driver:".len() + 64);
        assert!(!base.contains("acct") && !base.contains("key"));
        for endpoint in ["https://acct.example/", "https://ACCT.example:443"] {
            assert_eq!(
                base,
                super::driver_identity(endpoint, Some("key"), None, None).unwrap()
            );
        }
        for endpoint in [
            "https://acct.example/path",
            "https://acct.example?route=other",
        ] {
            assert_ne!(
                base,
                super::driver_identity(endpoint, Some("key"), None, None).unwrap()
            );
        }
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
                let address = Python::with_gil(|_py| {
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
        Python::with_gil(|_py| {
            let context = super::runtime_context();
            assert!(std::ptr::eq(
                context.tokio_rt,
                pyo3_async_runtimes::tokio::get_runtime()
            ));
        });
    }

    mod driver_creation_tests {
        use super::super::{
            acquire_driver_handle_with, driver_creation, driver_creations, drivers,
            runtime_context, DriverCreation, DriverEntry, DriverHandle,
        };
        use azure_data_cosmos_driver::{
            in_memory_emulator::{InMemoryEmulatorHttpClient, VirtualAccountConfig, VirtualRegion},
            models::AccountReference,
            options::DriverOptions,
        };
        use pyo3::{exceptions::PyRuntimeError, prelude::*};
        use std::{
            sync::{
                atomic::{AtomicUsize, Ordering},
                mpsc::{self, Receiver},
                Arc,
            },
            thread::{self, JoinHandle},
            time::{Duration, Instant},
        };
        use tokio::sync::Mutex;
        use url::Url;

        const WAIT: Duration = Duration::from_secs(10);

        fn entry() -> DriverEntry {
            crate::test_support::prepare_python();
            let endpoint = Url::parse("https://driver-creation.emulator.local").unwrap();
            let config =
                VirtualAccountConfig::new(vec![VirtualRegion::new("East US", endpoint.clone())])
                    .unwrap();
            let emulator = Arc::new(InMemoryEmulatorHttpClient::new(config));
            let driver = runtime_context().tokio_rt.block_on(async {
                let runtime = emulator.runtime_builder().build().await.unwrap();
                runtime
                    .create_driver(
                        DriverOptions::builder(AccountReference::with_account_key(
                            endpoint,
                            "ZW11bGF0b3Ita2V5",
                        ))
                        .build(),
                    )
                    .await
                    .unwrap()
            });
            DriverEntry {
                driver,
                #[cfg(feature = "test-probes")]
                fault_rules: Default::default(),
                acquisition_count: 1,
            }
        }

        fn spawn_acquisition(
            task: impl FnOnce(Python<'_>) -> PyResult<DriverHandle> + Send + 'static,
        ) -> (JoinHandle<PyResult<DriverHandle>>, Receiver<()>) {
            let (done, finished) = mpsc::channel();
            let worker = thread::spawn(move || {
                let result = Python::with_gil(task);
                done.send(()).unwrap();
                result
            });
            (worker, finished)
        }

        fn finish(
            worker: (JoinHandle<PyResult<DriverHandle>>, Receiver<()>),
        ) -> PyResult<DriverHandle> {
            worker
                .1
                .recv_timeout(WAIT)
                .expect("acquisition did not finish");
            worker.0.join().unwrap()
        }

        fn wait_for_second_miss(key: &str) {
            let deadline = Instant::now() + WAIT;
            loop {
                // Each acquisition that didn't find a driver in the cache holds
                // this object. Two holders mean the second acquisition also
                // missed the cache while the first is still creating its driver.
                if driver_creations()
                    .read()
                    .get(key)
                    .is_some_and(|creation| creation.strong_count() == 2)
                {
                    return;
                }
                assert!(
                    Instant::now() < deadline,
                    "second acquisition did not register"
                );
                thread::yield_now();
            }
        }

        #[derive(Clone, Copy)]
        enum FirstAcquisition {
            Retain,
            Fail,
            Release,
        }

        fn concurrent_acquisitions(first_action: FirstAcquisition) {
            let key = match first_action {
                FirstAcquisition::Retain => "concurrent-driver-reuse",
                FirstAcquisition::Fail => "concurrent-driver-retry",
                FirstAcquisition::Release => "concurrent-driver-late-close",
            };
            // Use a real driver, but count and control the calls that create it,
            // instead of relying on the requests a driver sends when it starts.
            let first_entry = entry();
            let weak_driver = Arc::downgrade(&first_entry.driver);
            let second_entry = DriverEntry {
                driver: Arc::clone(&first_entry.driver),
                #[cfg(feature = "test-probes")]
                fault_rules: Default::default(),
                acquisition_count: 1,
            };
            let calls = Arc::new(AtomicUsize::new(0));
            let first_calls = Arc::clone(&calls);
            let (started, first_started) = mpsc::channel();
            let (resume, first_resume) = mpsc::channel();
            let first = spawn_acquisition(move |py| {
                let result = acquire_driver_handle_with(py, key.to_owned(), || {
                    first_calls.fetch_add(1, Ordering::SeqCst);
                    started.send(()).unwrap();
                    py.allow_threads(move || first_resume.recv_timeout(WAIT))
                        .unwrap();
                    if matches!(first_action, FirstAcquisition::Fail) {
                        return Err(PyRuntimeError::new_err("injected driver init failure"));
                    }
                    Ok(first_entry)
                });
                if matches!(first_action, FirstAcquisition::Release) {
                    // Hold Python's global interpreter lock (GIL) until the release,
                    // so the second acquisition can't pick up the cached driver
                    // first. This is like an async task releasing its handle late,
                    // after the client was closed.
                    result.as_ref().unwrap().release();
                }
                result
            });
            first_started.recv_timeout(WAIT).unwrap();
            let second_calls = Arc::clone(&calls);
            let second = spawn_acquisition(move |py| {
                acquire_driver_handle_with(py, key.to_owned(), || {
                    second_calls.fetch_add(1, Ordering::SeqCst);
                    Ok(second_entry)
                })
            });
            wait_for_second_miss(key);
            assert_eq!(calls.load(Ordering::SeqCst), 1);

            if matches!(first_action, FirstAcquisition::Retain) {
                let other_entry = entry();
                let other = spawn_acquisition(move |py| {
                    acquire_driver_handle_with(py, "independent-driver-key".to_owned(), || {
                        Ok(other_entry)
                    })
                });
                let other_handle = finish(other).unwrap();
                other_handle.release();
                assert!(!driver_creations()
                    .read()
                    .contains_key(other_handle.cache_key()));
            }

            resume.send(()).unwrap();
            let first_result = finish(first);
            let second_handle = finish(second).unwrap();
            assert_eq!(second_handle.cache_key(), key);
            let first_handle = if matches!(first_action, FirstAcquisition::Fail) {
                assert_eq!(
                    first_result
                        .err()
                        .expect("first acquisition must fail")
                        .to_string(),
                    "RuntimeError: injected driver init failure"
                );
                None
            } else {
                let handle = first_result.unwrap();
                assert_eq!(handle.cache_key(), key);
                Some(handle)
            };
            let retained_first = matches!(first_action, FirstAcquisition::Retain);
            assert_eq!(
                calls.load(Ordering::SeqCst),
                if retained_first { 1 } else { 2 }
            );
            assert_eq!(
                drivers().read().get(key).unwrap().acquisition_count,
                if retained_first { 2 } else { 1 }
            );
            assert!(!driver_creations().read().contains_key(key));

            Python::with_gil(|py| {
                let reused_handle = acquire_driver_handle_with(py, key.to_owned(), || {
                    panic!("a cache hit must not invoke the factory")
                })
                .unwrap();
                assert_eq!(reused_handle.cache_key(), key);
                assert!(Arc::ptr_eq(&reused_handle.driver, &second_handle.driver));
                reused_handle.release();
            });
            if let Some(handle) = first_handle {
                if retained_first {
                    assert!(Arc::ptr_eq(&handle.driver, &second_handle.driver));
                }
                handle.release();
            }
            let operation_driver = second_handle.driver();
            assert_eq!(drivers().read().get(key).unwrap().acquisition_count, 1);
            second_handle.release();
            assert!(!drivers().read().contains_key(key));
            drop(second_handle);
            assert!(weak_driver.upgrade().is_some());
            drop(operation_driver);
            assert!(weak_driver.upgrade().is_none());
        }

        #[test]
        fn same_key_builds_once_while_different_keys_progress() {
            concurrent_acquisitions(FirstAcquisition::Retain);
        }

        #[test]
        fn failed_creator_leaves_waiter_free_to_retry() {
            concurrent_acquisitions(FirstAcquisition::Fail);
        }

        #[test]
        fn release_before_waiter_claims_handle_allows_recreation() {
            concurrent_acquisitions(FirstAcquisition::Release);
        }

        #[test]
        fn failure_and_unwind_remove_pending_state_and_allow_later_retry() {
            let next_entry = entry();
            let key = "driver-creation-failure-cleanup";
            Python::with_gil(|py| {
                let error = acquire_driver_handle_with(py, key.to_owned(), || {
                    Err(PyRuntimeError::new_err("injected failure"))
                })
                .err()
                .expect("acquisition must fail");
                assert!(error.is_instance_of::<PyRuntimeError>(py));
            });
            assert!(!drivers().read().contains_key(key));
            assert!(!driver_creations().read().contains_key(key));
            let panicked = std::panic::catch_unwind(|| {
                Python::with_gil(|py| {
                    acquire_driver_handle_with(py, key.to_owned(), || panic!("injected panic"))
                })
            });
            assert!(panicked.is_err());
            assert!(!drivers().read().contains_key(key));
            assert!(!driver_creations().read().contains_key(key));
            Python::with_gil(|py| {
                let acquired_handle =
                    acquire_driver_handle_with(py, key.to_owned(), || Ok(next_entry)).unwrap();
                assert_eq!(drivers().read().get(key).unwrap().acquisition_count, 1);
                acquired_handle.release();
            });
            assert!(!drivers().read().contains_key(key));
            assert!(!driver_creations().read().contains_key(key));
        }

        #[test]
        fn last_owner_removes_only_its_own_coordination_entry() {
            let key = "driver-creation-registry-cleanup";
            let first = driver_creation(key);
            let second = driver_creation(key);
            assert!(Arc::ptr_eq(&first, &second));
            drop(second);
            assert!(driver_creations().read().contains_key(key));
            let replacement = Arc::new(DriverCreation {
                key: key.to_owned(),
                lock: Mutex::new(()),
            });
            // Put a new entry in place of the old, unused one before the old
            // one's cleanup runs. This sets up that timing directly, instead of
            // relying on how threads happen to be scheduled.
            driver_creations()
                .write()
                .insert(key.to_owned(), Arc::downgrade(&replacement));
            drop(first);
            assert!(Arc::ptr_eq(&driver_creation(key), &replacement));
            drop(replacement);
            assert!(!driver_creations().read().contains_key(key));
        }
    }

    #[test]
    fn selected_runtime_scopes_driver_reuse_and_survives_python_owner_release() {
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
        Python::with_gil(|py| {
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
            assert!(Arc::ptr_eq(&a.driver, &b.driver));
            assert!(!Arc::ptr_eq(&a.driver, &c.driver));
            assert_eq!(
                super::drivers()
                    .read()
                    .get(&a.key)
                    .unwrap()
                    .acquisition_count,
                2
            );
            drop(first);
            assert!(weak_first.upgrade().is_some());
            let operation_driver = a.driver();
            super::release_driver_handle(&a).unwrap();
            assert!(super::drivers().read().contains_key(&b.key));
            super::release_driver_handle(&b).unwrap();
            drop(a);
            drop(b);
            assert!(weak_first.upgrade().is_some());
            drop(operation_driver);
            assert!(weak_first.upgrade().is_none());
            super::release_driver_handle(&c).unwrap();
        });
    }

    fn assert_token_credential_driver_sharing(shared_credential: bool) {
        use crate::driver_runtime::RuntimeHandle;
        use azure_data_cosmos_driver::in_memory_emulator::{
            InMemoryEmulatorHttpClient, VirtualAccountConfig, VirtualRegion,
        };
        use std::sync::Arc;
        use url::Url;

        crate::test_support::prepare_python();
        let endpoint = Url::parse(if shared_credential {
            "https://shared-token-credential.emulator.local"
        } else {
            "https://distinct-token-credentials.emulator.local"
        })
        .unwrap();
        let config =
            VirtualAccountConfig::new(vec![VirtualRegion::new("East US", endpoint.clone())])
                .unwrap();
        let emulator = Arc::new(InMemoryEmulatorHttpClient::new(config));
        let runtime = super::runtime_context()
            .tokio_rt
            .block_on(emulator.runtime_builder().build())
            .unwrap();

        Python::with_gil(|py| {
            let runtime = Py::new(py, RuntimeHandle::new(runtime)).unwrap();
            let module = PyModule::from_code_bound(
                py,
                r#"
import time
from types import SimpleNamespace
class Credential:
    def get_token(self, *scopes):
        return SimpleNamespace(token="in-memory-test-token", expires_on=int(time.time()) + 3600)
first = Credential()
second = Credential()
"#,
                "driver_sharing_test.py",
                "driver_sharing_test",
            )
            .unwrap();
            let first = module.getattr("first").unwrap();
            let second = if shared_credential {
                first.clone()
            } else {
                module.getattr("second").unwrap()
            };
            let acquire = |credential: &Bound<'_, PyAny>| {
                super::acquire_driver_handle(
                    py,
                    endpoint.as_str(),
                    None,
                    None,
                    Some(credential),
                    Some(runtime.borrow(py)),
                )
                .unwrap()
            };
            // Each acquisition returns its own handle object, so compare the
            // drivers inside them. Keep both handles and credentials alive while
            // comparing.
            let a = acquire(&first);
            let b = acquire(&second);
            assert_eq!(Arc::ptr_eq(&a.driver, &b.driver), shared_credential);
            assert_eq!(
                super::drivers()
                    .read()
                    .get(&a.key)
                    .unwrap()
                    .acquisition_count,
                if shared_credential { 2 } else { 1 },
            );

            super::release_driver_handle(&a).unwrap();
            super::release_driver_handle(&a).unwrap();
            {
                let cache = super::drivers().read();
                let entry = cache
                    .get(&b.key)
                    .expect("the second acquisition must remain live");
                assert!(Arc::ptr_eq(&entry.driver, &b.driver));
                assert_eq!(entry.acquisition_count, 1);
                if !shared_credential {
                    assert!(!cache.contains_key(&a.key));
                }
            }
            super::release_driver_handle(&b).unwrap();
            assert!(!super::drivers().read().contains_key(&b.key));
        });
    }

    #[test]
    fn same_token_credential_reuses_driver() {
        assert_token_credential_driver_sharing(true);
    }

    #[test]
    fn distinct_token_credentials_use_separate_drivers() {
        assert_token_credential_driver_sharing(false);
    }

    #[test]
    fn client_overall_deadline_is_distinct_from_connection_settings() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let module = PyModule::from_code_bound(py,
                "from types import SimpleNamespace\nconfig = SimpleNamespace(operation_timeout_seconds=30)",
                "timeout_config.py", "timeout_config").unwrap();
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
            let first_identity =
                super::driver_identity("https://timeout.invalid", Some("key"), Some(&config), None)
                    .unwrap();
            config.setattr("operation_timeout_seconds", 2).unwrap();
            assert_ne!(
                first_identity,
                super::driver_identity("https://timeout.invalid", Some("key"), Some(&config), None)
                    .unwrap()
            );
            for invalid in [0.5, f64::NAN, f64::INFINITY] {
                config
                    .setattr("operation_timeout_seconds", invalid)
                    .unwrap();
                assert!(operation_options_from_config(Some(&config)).is_err());
            }
        });
    }

    mod handle_ownership_tests {
        use crate::driver_runtime::RuntimeHandle;
        use crate::runtime::{
            acquire_driver_handle, drivers, release_driver_handle, runtime_context,
        };
        use azure_data_cosmos_driver::in_memory_emulator::{
            InMemoryEmulatorHttpClient, VirtualAccountConfig, VirtualRegion,
        };
        use pyo3::prelude::*;
        use std::sync::Arc;
        use url::Url;

        #[test]
        fn handle_retains_original_driver_across_close_and_recreation() {
            crate::test_support::prepare_python();
            let endpoint = Url::parse("https://owning-handle.emulator.local").unwrap();
            let config =
                VirtualAccountConfig::new(vec![VirtualRegion::new("East US", endpoint.clone())])
                    .unwrap();
            let emulator = Arc::new(InMemoryEmulatorHttpClient::new(config));
            let runtime = runtime_context()
                .tokio_rt
                .block_on(emulator.runtime_builder().build())
                .unwrap();
            Python::with_gil(|py| {
                let runtime = Py::new(py, RuntimeHandle::new(runtime)).unwrap();
                let acquire = || {
                    acquire_driver_handle(
                        py,
                        endpoint.as_str(),
                        Some("ZW11bGF0b3Ita2V5"),
                        None,
                        None,
                        Some(runtime.borrow(py)),
                    )
                    .unwrap()
                };
                let first = acquire();
                let second = acquire();
                let key = first.cache_key().to_owned();
                let original = Arc::downgrade(&first.driver());
                assert!(Arc::ptr_eq(&first.driver(), &second.driver()));

                // `pending_call` stands for an operation that holds the handle but
                // hasn't started yet.
                let first = Py::new(py, first).unwrap();
                let pending_call = first.clone_ref(py);
                release_driver_handle(&first.borrow(py)).unwrap();
                release_driver_handle(&first.borrow(py)).unwrap();
                assert!(drivers().read().contains_key(&key));
                release_driver_handle(&second).unwrap();
                drop(second);
                drop(first);
                assert!(!drivers().read().contains_key(&key));
                assert!(original.upgrade().is_some());

                let before_recreation = pending_call.borrow(py).driver();
                let replacement = acquire();
                assert_eq!(replacement.cache_key(), key);
                let after_recreation = pending_call.borrow(py).driver();
                assert!(Arc::ptr_eq(&before_recreation, &after_recreation));
                assert!(!Arc::ptr_eq(&after_recreation, &replacement.driver()));

                // Releasing the old handle must not lower the count of the new driver.
                release_driver_handle(&pending_call.borrow(py)).unwrap();
                assert!(drivers().read().contains_key(&key));
                drop(pending_call);
                drop(before_recreation);
                drop(after_recreation);
                assert!(original.upgrade().is_none());
                // Dropping a handle that wasn't released also lowers the count.
                drop(replacement);
                assert!(!drivers().read().contains_key(&key));
            });
        }
    }
}
