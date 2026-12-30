// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Lets the driver get tokens from the customer app's Python credential.
//!
//! When a request needs a Microsoft Entra ID token, the driver asks
//! `PyTokenCredential`, which calls the Python credential. There are two kinds:
//!
//! - Sync credential: its `get_token` runs on a Tokio thread meant for blocking
//!   work. If the caller stops waiting, the Python call still runs to the end,
//!   and no other token refresh starts until it ends.
//! - Async credential: the Python part of the SDK wraps it in an object with a
//!   `_start_token_request` method. That method returns a Python future, and a
//!   callback passes the result back, so no thread waits. If the caller stops
//!   waiting, the Python future is cancelled.
//!
//! One token is kept and reused until 5 minutes before it expires.
//!
//! For an account, the token is requested for the scope the customer app set,
//! or else for the account's own scope. If the account's scope fails with error
//! AADSTS500011, the SDK switches to the global Cosmos DB scope and keeps using
//! it. This does not happen when the customer app set a scope.
//!
//! This module never closes the customer app's credential.

use pyo3::exceptions::PyTypeError;
use pyo3::prelude::*;
use pyo3::types::PyTuple;

use azure_core::credentials::{AccessToken, TokenCredential, TokenRequestOptions};
use azure_core::error::{Error as AzureError, ErrorKind as AzureErrorKind};
use azure_core::time::{Duration, OffsetDateTime};
use parking_lot::{Mutex, RwLock};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use tokio::sync::oneshot;

/// The global Cosmos DB scope.
const COSMOS_DEFAULT_SCOPE: &str = "https://cosmos.azure.com/.default";

/// Picks the scope to request for one account.
struct TokenScopePolicy {
    /// The scope the customer app set, or else the account's own scope.
    initial_scope: String,
    /// False when the customer app set a scope.
    allow_fallback: bool,
    /// True after switching to the global Cosmos DB scope.
    fallback: AtomicBool,
}

impl TokenScopePolicy {
    /// The scope to request now.
    fn current_scope(&self) -> &str {
        if self.fallback.load(Ordering::Acquire) {
            COSMOS_DEFAULT_SCOPE
        } else {
            &self.initial_scope
        }
    }

    /// Switches to the global Cosmos DB scope and returns true when switching is
    /// allowed and the error is an `HttpResponseError` with AADSTS500011.
    fn try_fallback(&self, py: Python<'_>, error: &PyErr) -> PyResult<bool> {
        if !self.allow_fallback || self.current_scope() == COSMOS_DEFAULT_SCOPE {
            return Ok(false);
        }
        let http_error = py
            .import("azure.core.exceptions")?
            .getattr("HttpResponseError")?;
        let value = error.value(py);
        if !value.is_instance(&http_error)? || !value.str()?.to_str()?.contains("AADSTS500011") {
            return Ok(false);
        }
        // The scope stays switched even if the next try also fails.
        self.fallback.store(true, Ordering::Release);
        Ok(true)
    }
}

/// Returns true when the token request should be tried again with the global
/// Cosmos DB scope.
fn should_fall_back(
    py: Python<'_>,
    policy: Option<&TokenScopePolicy>,
    error: &PyErr,
) -> azure_core::Result<bool> {
    match policy {
        Some(policy) => policy.try_fallback(py, error),
        None => Ok(false),
    }
    .map_err(|e| credential_error(format!("The SDK could not check the credential error: {e}")))
}

/// The latest token and the scopes it was requested for.
struct CachedToken {
    scopes: Vec<String>,
    token: AccessToken,
}

impl CachedToken {
    /// True when the token is valid for more than 5 more minutes.
    fn is_fresh_at(&self, now: OffsetDateTime) -> bool {
        self.token.expires_on > now + Duration::minutes(5)
    }
}

/// Saves `token` as the cached token for `scopes`.
fn store_token(cache: &RwLock<Option<CachedToken>>, scopes: Vec<String>, token: AccessToken) {
    *cache.write() = Some(CachedToken { scopes, token });
}

/// Python callback that passes the async credential's result back to the
/// waiting task.
#[pyclass]
struct TokenResultSender {
    sender: Mutex<Option<oneshot::Sender<PyResult<Py<PyAny>>>>>,
}

#[pymethods]
impl TokenResultSender {
    fn __call__(&self, future: &Bound<'_, PyAny>) {
        let result = future.call_method0("result").map(Bound::unbind);
        if let Some(sender) = self.sender.lock().take() {
            // The waiting task may already have stopped.
            let _ = sender.send(result);
        }
    }
}

/// Cancels the Python future when dropped, unless the result already arrived.
struct CancelTokenRequest {
    future: Py<PyAny>,
    /// Set to false once the result has arrived.
    cancel_on_drop: bool,
}

impl Drop for CancelTokenRequest {
    fn drop(&mut self) {
        if !self.cancel_on_drop {
            return;
        }
        Python::attach(|py| {
            if let Err(error) = self.future.bind(py).call_method0("cancel") {
                error.print(py);
            }
        });
    }
}

/// A started async token request: the guard that cancels it, and the channel
/// that receives its result.
type PendingTokenRequest = (CancelTokenRequest, oneshot::Receiver<PyResult<Py<PyAny>>>);

/// Starts a token request on an async credential. Returns `None` for a sync
/// credential, which has no `_start_token_request` method.
fn start_async_token_request(
    credential: &Bound<'_, PyAny>,
    scopes: &[String],
) -> PyResult<Option<PendingTokenRequest>> {
    let py = credential.py();
    if !credential.hasattr("_start_token_request")? {
        return Ok(None);
    }
    let future = credential.call_method1("_start_token_request", PyTuple::new(py, scopes)?)?;
    let guard = CancelTokenRequest {
        future: future.unbind(),
        cancel_on_drop: true,
    };
    let (sender, receiver) = oneshot::channel();
    let callback = Py::new(
        py,
        TokenResultSender {
            sender: Mutex::new(Some(sender)),
        },
    )?;
    guard
        .future
        .bind(py)
        .call_method1("add_done_callback", (callback,))?;
    Ok(Some((guard, receiver)))
}

/// Lets the driver get tokens from a Python credential: a sync credential, or
/// an async credential wrapped by the Python part of the SDK.
pub(crate) struct PyTokenCredential {
    /// Kept alive while this object exists. This module never closes it.
    credential: Py<PyAny>,
    /// Only the latest token is kept, not one per scope.
    cached_token: Arc<RwLock<Option<CachedToken>>>,
    /// Makes sure only one token refresh runs at a time.
    refresh: Arc<tokio::sync::Mutex<()>>,
    /// Set for account credentials. Picks the scope to request.
    scope_policy: Option<Arc<TokenScopePolicy>>,
}

impl PyTokenCredential {
    /// Wraps a Python credential. Drivers that are shared also share this
    /// object and its cached token.
    fn new(credential: Py<PyAny>) -> Self {
        Self {
            credential,
            cached_token: Arc::new(RwLock::new(None)),
            refresh: Arc::new(tokio::sync::Mutex::new(())),
            scope_policy: None,
        }
    }

    /// Credential for one account. Requests `override_scope` if the customer
    /// app set one; otherwise the account's scope, with the AADSTS500011
    /// fallback.
    pub(crate) fn for_account(
        credential: Py<PyAny>,
        account_scope: String,
        override_scope: Option<String>,
    ) -> Self {
        let mut result = Self::new(credential);
        result.scope_policy = Some(Arc::new(TokenScopePolicy {
            allow_fallback: override_scope.is_none(),
            initial_scope: override_scope.unwrap_or(account_scope),
            fallback: AtomicBool::new(false),
        }));
        result
    }

    /// The scopes to request: the policy's current scope if there is a policy,
    /// otherwise the scopes the driver asked for.
    fn effective_scopes(&self, requested: &[&str]) -> Vec<String> {
        match &self.scope_policy {
            Some(policy) => vec![policy.current_scope().to_owned()],
            None => requested.iter().map(|scope| (*scope).to_owned()).collect(),
        }
    }

    /// Gets a token from a sync credential. Called while holding Python's global
    /// interpreter lock (GIL).
    ///
    /// 1. Call `get_token(*scopes)`.
    /// 2. If it fails with AADSTS500011 and the policy allows it, switch `scopes`
    ///    to the global Cosmos DB scope and try again.
    /// 3. Read the token and its expiry. The expiry is not compared with the
    ///    current time here.
    fn fetch_token_from_sync_credential(
        credential: &Bound<'_, PyAny>,
        scopes: &mut Vec<String>,
        policy: Option<&TokenScopePolicy>,
    ) -> azure_core::Result<AccessToken> {
        let py = credential.py();
        let token_obj = loop {
            let args = PyTuple::new(py, &*scopes)
                .map_err(|error| AzureError::new(AzureErrorKind::Credential, error))?;
            match credential.call_method1("get_token", args) {
                Ok(token) => break token,
                Err(error) => {
                    if !should_fall_back(py, policy, &error)? {
                        return Err(AzureError::new(AzureErrorKind::Credential, error));
                    }
                    *scopes = vec![COSMOS_DEFAULT_SCOPE.to_owned()];
                }
            }
        };
        Self::parse_token(&token_obj)
    }

    /// Fails with a `TypeError` if `result` must be awaited to get the token.
    /// Being a Python exception, it reaches the customer app unchanged.
    fn reject_awaitable(result: &Bound<'_, PyAny>) -> PyResult<()> {
        let inspect = result.py().import("inspect")?;
        if !inspect
            .call_method1("isawaitable", (result,))?
            .is_truthy()?
        {
            return Ok(());
        }
        // Close an unused coroutine so Python does not warn that it was never awaited.
        if inspect
            .call_method1("iscoroutine", (result,))?
            .is_truthy()?
        {
            result.call_method0("close")?;
        }
        Err(PyTypeError::new_err(
            "The credential's get_token() returned an object that must be awaited, not a token. \
             For CosmosClient, get_token() must return the token directly. For \
             azure.cosmos.aio.CosmosClient, declare it with 'async def' or return the token directly.",
        ))
    }

    /// Reads `token` and `expires_on` from the credential's result. An empty
    /// token, or an expiry that is not a whole number or not a valid time, is an
    /// error. A result without `token` that must be awaited is a `TypeError`.
    fn parse_token(token_obj: &Bound<'_, PyAny>) -> azure_core::Result<AccessToken> {
        // Read `token` only once, because it can be a property that runs customer code.
        let value = token_obj.getattr("token");
        if value.is_err() {
            Self::reject_awaitable(token_obj)
                .map_err(|error| AzureError::new(AzureErrorKind::Credential, error))?;
        }
        let token: String = value.and_then(|value| value.extract()).map_err(|e| {
            credential_error(format!(
                "The credential's get_token result has no `token` text: {e}"
            ))
        })?;
        if token.trim().is_empty() {
            return Err(credential_error(
                "The credential's get_token returned an empty token.".to_string(),
            ));
        }
        let expires_on: i64 = token_obj
            .getattr("expires_on")
            .and_then(|value| value.extract())
            .map_err(|e| {
                credential_error(format!(
                    "The credential's get_token result has no whole-number `expires_on`: {e}"
                ))
            })?;
        let expires = OffsetDateTime::from_unix_timestamp(expires_on).map_err(|e| {
            credential_error(format!(
                "The credential's `expires_on` value is not a valid time: {e}"
            ))
        })?;
        Ok(AccessToken::new(token, expires))
    }

    /// Returns the cached token if it was requested for the same scopes, in the
    /// same order, and is valid for more than 5 more minutes. A returned token
    /// can still expire during a long request.
    fn cached_fresh_token(&self, scopes: &[&str]) -> Option<AccessToken> {
        let cached = self.cached_token.read();
        cached
            .as_ref()
            .filter(|entry| {
                entry
                    .scopes
                    .iter()
                    .map(String::as_str)
                    .eq(scopes.iter().copied())
                    && entry.is_fresh_at(OffsetDateTime::now_utc())
            })
            .map(|entry| entry.token.clone())
    }

    /// Returns a token for `scopes`.
    ///
    /// 1. Return the cached token if it is fresh.
    /// 2. Take the refresh lock, then check the cache again, because another
    ///    task may have refreshed the token while this one waited.
    /// 3. Async credential: start the request and wait for the callback. On
    ///    AADSTS500011, switch to the global Cosmos DB scope and try again.
    /// 4. Sync credential: run `get_token` on a blocking thread. That thread
    ///    keeps the refresh lock until the Python call ends.
    /// 5. Save the new token in the cache.
    async fn get_token_async(&self, scopes: &[&str]) -> azure_core::Result<AccessToken> {
        let requested = scopes;
        let scopes = self.effective_scopes(requested);
        let scope_refs: Vec<&str> = scopes.iter().map(String::as_str).collect();
        if let Some(token) = self.cached_fresh_token(&scope_refs) {
            return Ok(token);
        }
        let refresh = self.refresh.clone().lock_owned().await;
        let mut scopes = self.effective_scopes(requested);
        let scope_refs: Vec<&str> = scopes.iter().map(String::as_str).collect();
        if let Some(token) = self.cached_fresh_token(&scope_refs) {
            return Ok(token);
        }
        let fresh = loop {
            let pending =
                Python::attach(|py| start_async_token_request(self.credential.bind(py), &scopes))
                    .map_err(|error| {
                    credential_error(format!(
                        "The SDK could not start the token request: {error}"
                    ))
                })?;

            match pending {
                Some((mut guard, receiver)) => {
                    let result = receiver.await.map_err(|_| {
                        credential_error("The token request ended without a result.".to_string())
                    })?;
                    guard.cancel_on_drop = false;
                    match result {
                        Ok(token) => break Python::attach(|py| Self::parse_token(token.bind(py)))?,
                        Err(error) => {
                            let fall_back = Python::attach(|py| {
                                should_fall_back(py, self.scope_policy.as_deref(), &error)
                            })?;
                            if !fall_back {
                                return Err(AzureError::new(AzureErrorKind::Credential, error));
                            }
                            scopes = vec![COSMOS_DEFAULT_SCOPE.to_owned()];
                        }
                    }
                }
                None => {
                    let credential = Python::attach(|py| self.credential.clone_ref(py));
                    let cache = self.cached_token.clone();
                    let policy = self.scope_policy.clone();
                    return tokio::task::spawn_blocking(move || {
                        // Stopping the wait does not stop the Python call. Keep the
                        // refresh lock until the call ends and its token is saved.
                        let _refresh = refresh;
                        let fresh = Python::attach(|py| {
                            Self::fetch_token_from_sync_credential(
                                credential.bind(py),
                                &mut scopes,
                                policy.as_deref(),
                            )
                        })?;
                        store_token(&cache, scopes, fresh.clone());
                        Ok(fresh)
                    })
                    .await
                    .map_err(|error| {
                        credential_error(format!("The token request stopped unexpectedly: {error}"))
                    })?;
                }
            }
        };
        store_token(&self.cached_token, scopes, fresh.clone());
        Ok(fresh)
    }
}

impl std::fmt::Debug for PyTokenCredential {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        // Never print the Python credential. It may hold secrets, and this text
        // can appear in the driver's debug output.
        f.write_str("PyTokenCredential")
    }
}

/// The interface the driver calls to get a token.
#[async_trait::async_trait]
impl TokenCredential for PyTokenCredential {
    async fn get_token(
        &self,
        scopes: &[&str],
        options: Option<TokenRequestOptions<'_>>,
    ) -> azure_core::Result<AccessToken> {
        // List every TokenRequestOptions field, so a new field causes a build
        // error and gets reviewed.
        let TokenRequestOptions { method_options: _ } = options.unwrap_or_default();
        self.get_token_async(scopes).await
    }
}

/// Makes a credential error for the driver.
fn credential_error(message: String) -> AzureError {
    AzureError::new(AzureErrorKind::Credential, message)
}
