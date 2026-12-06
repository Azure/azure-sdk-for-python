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
    acquisition_count: usize,
}

/// A handle to one cached driver, held by one client. While the handle exists,
/// the driver stays alive. Releasing the handle lowers the cache count, but
/// requests that are already running keep using the driver until they finish.
#[pyclass(frozen, module = "azure.cosmos._rust", name = "_DriverHandle")]
pub(crate) struct DriverHandle {
    key: String,
    driver: Arc<CosmosDriver>,
    released: AtomicBool,
}

impl DriverHandle {
    fn from_acquired_entry(key: String, entry: &DriverEntry) -> Self {
        Self {
            key,
            driver: Arc::clone(&entry.driver),
            released: AtomicBool::new(false),
        }
    }

    pub(crate) fn driver(&self) -> Arc<CosmosDriver> {
        Arc::clone(&self.driver)
    }

    pub(crate) fn cache_key(&self) -> &str {
        &self.key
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
    headers: BTreeMap<String, String>,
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
