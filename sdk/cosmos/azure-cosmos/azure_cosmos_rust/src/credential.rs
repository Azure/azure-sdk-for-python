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
            .import_bound("azure.core.exceptions")?
            .getattr("HttpResponseError")?;
        let value = error.value_bound(py);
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
        Python::with_gil(|py| {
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
    let future = credential.call_method1("_start_token_request", PyTuple::new_bound(py, scopes))?;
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
            match credential.call_method1("get_token", PyTuple::new_bound(py, &*scopes)) {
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

    /// Reads `token` and `expires_on` from the credential's result. An empty
    /// token, or an expiry that is not a whole number or not a valid time, is an
    /// error.
    fn parse_token(token_obj: &Bound<'_, PyAny>) -> azure_core::Result<AccessToken> {
        let token: String = token_obj
            .getattr("token")
            .and_then(|value| value.extract())
            .map_err(|e| {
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
                Python::with_gil(|py| start_async_token_request(self.credential.bind(py), &scopes))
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
                        Ok(token) => {
                            break Python::with_gil(|py| Self::parse_token(token.bind(py)))?
                        }
                        Err(error) => {
                            let fall_back = Python::with_gil(|py| {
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
                    let credential = Python::with_gil(|py| self.credential.clone_ref(py));
                    let cache = self.cached_token.clone();
                    let policy = self.scope_policy.clone();
                    return tokio::task::spawn_blocking(move || {
                        // Stopping the wait does not stop the Python call. Keep the
                        // refresh lock until the call ends and its token is saved.
                        let _refresh = refresh;
                        let fresh = Python::with_gil(|py| {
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

#[cfg(test)]
mod tests {
    use super::PyTokenCredential;
    use pyo3::prelude::*;
    use pyo3::types::PyModule;

    fn make_python_credential(py: Python<'_>, body: &str) -> PyResult<Py<PyAny>> {
        let module = PyModule::from_code_bound(py, body, "test_credential.py", "test_credential")?;
        module
            .getattr("Credential")?
            .call0()
            .map(|obj| obj.unbind())
    }

    /// Deletes `_start_token_request` from the credential's class, so the SDK
    /// treats the credential as a sync credential.
    fn remove_async_support(object: &Bound<'_, PyAny>) {
        object.get_type().delattr("_start_token_request").unwrap();
    }

    /// Reads one attribute of a Python object.
    fn python_attr<'py, T: FromPyObject<'py>>(object: &Bound<'py, PyAny>, name: &str) -> T {
        object.getattr(name).unwrap().extract().unwrap()
    }

    // For sync and async credentials, each error case and each scope setting,
    // checks that the SDK requests the same scopes and gets the same results as
    // the Python auth policy.
    #[tokio::test]
    async fn account_scope_choice_matches_python_auth_policy() {
        use azure_core::credentials::TokenCredential;
        crate::test_support::prepare_python();
        for async_credential in [false, true] {
            for scenario in [
                "success",
                "fallback",
                "other_error",
                "wrong_type",
                "fallback_fails",
            ] {
                for override_scope in [
                    None,
                    Some("https://override.example/.default"),
                    Some("https://alpha-bank-account.documents.azure.com/.default"),
                    Some(super::COSMOS_DEFAULT_SCOPE),
                ] {
                    let (object, expected_scopes, expected_outcomes) = Python::with_gil(|py| {
                        let module = PyModule::from_code_bound(
                            py,
                            r#"
import asyncio
from concurrent.futures import Future
from azure.core.credentials import AccessToken
from azure.core.exceptions import HttpResponseError
from azure.core.pipeline import PipelineContext, PipelineRequest
from azure.core.rest import HttpRequest
from azure.cosmos._auth_policy import CosmosBearerTokenCredentialPolicy
from azure.cosmos.aio._auth_policy_async import AsyncCosmosBearerTokenCredentialPolicy

ACCOUNT = "https://alpha-bank-account.documents.azure.com/.default"
GLOBAL = "https://cosmos.azure.com/.default"

class Credential:
    def __init__(self, scenario):
        self.scenario = scenario
        self.scopes = []
    def get_token(self, *scopes, **kwargs):
        assert len(scopes) == 1
        scope = scopes[0]
        self.scopes.append(scope)
        if self.scenario == "fallback_fails":
            raise HttpResponseError(message="AADSTS500011: test resource unavailable")
        if self.scenario == "fallback" and scope != GLOBAL:
            raise HttpResponseError(message="AADSTS500011: test resource unavailable")
        if self.scenario == "other_error":
            raise HttpResponseError(message="AADSTS700016: unrelated failure")
        if self.scenario == "wrong_type":
            raise ValueError("AADSTS500011: not an HTTP authentication error")
        return AccessToken("example-token-not-for-use", 4102444800)
    def _start_token_request(self, *scopes):
        result = Future()
        try:
            result.set_result(self.get_token(*scopes))
        except Exception as error:
            result.set_exception(error)
        return result

class AsyncCredential(Credential):
    async def get_token(self, *scopes, **kwargs):
        return super().get_token(*scopes, **kwargs)

def python_policy_result(async_mode, scenario, override):
    credential = (AsyncCredential if async_mode else Credential)(scenario)
    policy = (AsyncCosmosBearerTokenCredentialPolicy if async_mode
              else CosmosBearerTokenCredentialPolicy)(credential, ACCOUNT, override)
    outcomes = []
    async def invoke_async(request):
        await policy.on_request(request)
    for _ in range(2):
        request = PipelineRequest(HttpRequest("GET", "https://example.test"),
                                  PipelineContext(None))
        try:
            if async_mode:
                asyncio.run(invoke_async(request))
            else:
                policy.on_request(request)
            outcomes.append(True)
        except (HttpResponseError, ValueError):
            outcomes.append(False)
    return credential.scopes, outcomes
"#,
                            "scope_check.py",
                            "scope_check",
                        )
                        .unwrap();
                        let expected: (Vec<String>, Vec<bool>) = module
                            .getattr("python_policy_result")
                            .unwrap()
                            .call1((async_credential, scenario, override_scope))
                            .unwrap()
                            .extract()
                            .unwrap();
                        let object = module
                            .getattr("Credential")
                            .unwrap()
                            .call1((scenario,))
                            .unwrap();
                        if !async_credential {
                            remove_async_support(&object);
                        }
                        (object.unbind(), expected.0, expected.1)
                    });
                    let credential = Python::with_gil(|py| {
                        PyTokenCredential::for_account(
                            object.clone_ref(py),
                            "https://alpha-bank-account.documents.azure.com/.default".to_owned(),
                            override_scope.map(str::to_owned),
                        )
                    });
                    let mut outcomes = Vec::new();
                    for _ in 0..2 {
                        outcomes.push(
                            credential
                                .get_token(&[super::COSMOS_DEFAULT_SCOPE], None)
                                .await
                                .is_ok(),
                        );
                    }
                    assert_eq!(
                        outcomes, expected_outcomes,
                        "{async_credential} {scenario} {override_scope:?}"
                    );
                    Python::with_gil(|py| {
                        let actual: Vec<String> = python_attr(object.bind(py), "scopes");
                        assert_eq!(
                            actual, expected_scopes,
                            "{async_credential} {scenario} {override_scope:?}"
                        );
                    });
                }
            }
        }
    }

    // Many tasks ask for a token at once while the account's scope fails with
    // AADSTS500011. Checks that the credential is called once for the account's
    // scope and once for the global Cosmos DB scope, and every task gets the token.
    #[tokio::test]
    async fn concurrent_account_requests_share_one_scope_fallback() {
        use std::sync::Arc;
        crate::test_support::prepare_python();
        for async_credential in [false, true] {
            let object = Python::with_gil(|py| {
                let object = make_python_credential(
                    py,
                    r#"
import threading
import time
from concurrent.futures import Future
from azure.core.credentials import AccessToken
from azure.core.exceptions import HttpResponseError
class Credential:
    def __init__(self):
        self.scopes = []
    def get_token(self, *scopes):
        self.scopes.append(scopes[0])
        time.sleep(0.01)
        if scopes[0] != "https://cosmos.azure.com/.default":
            raise HttpResponseError(message="AADSTS500011: test resource unavailable")
        return AccessToken("example-token-not-for-use", 4102444800)
    def _start_token_request(self, *scopes):
        result = Future()
        def complete():
            try:
                result.set_result(self.get_token(*scopes))
            except Exception as error:
                result.set_exception(error)
        threading.Timer(0.01, complete).start()
        return result
"#,
                )
                .unwrap();
                if !async_credential {
                    remove_async_support(object.bind(py));
                }
                object
            });
            let credential = Arc::new(Python::with_gil(|py| {
                PyTokenCredential::for_account(
                    object.clone_ref(py),
                    "https://alpha-bank-account.documents.azure.com/.default".to_owned(),
                    None,
                )
            }));
            let mut tasks = tokio::task::JoinSet::new();
            for _ in 0..12 {
                let credential = credential.clone();
                tasks.spawn(async move {
                    credential
                        .get_token_async(&[super::COSMOS_DEFAULT_SCOPE])
                        .await
                });
            }
            while let Some(result) = tasks.join_next().await {
                assert_eq!(
                    result.unwrap().unwrap().token.secret(),
                    "example-token-not-for-use"
                );
            }
            Python::with_gil(|py| {
                let scopes: Vec<String> = python_attr(object.bind(py), "scopes");
                assert_eq!(
                    scopes,
                    vec![
                        "https://alpha-bank-account.documents.azure.com/.default",
                        super::COSMOS_DEFAULT_SCOPE,
                    ]
                );
            });
        }
    }

    // Checks that a cached token is reused only when it is valid for more than
    // 5 more minutes.
    #[test]
    fn cached_token_expiry_requires_more_than_five_minutes() {
        use super::{AccessToken, CachedToken, Duration, OffsetDateTime};

        let now = OffsetDateTime::UNIX_EPOCH + Duration::hours(12);
        for (remaining, expected) in [
            (Duration::minutes(5) + Duration::nanoseconds(1), true),
            (Duration::minutes(5), false),
            (Duration::minutes(5) - Duration::nanoseconds(1), false),
            (Duration::ZERO, false),
            (-Duration::seconds(1), false),
        ] {
            let cached = CachedToken {
                scopes: vec!["https://alpha-bank-account.documents.azure.com/.default".to_owned()],
                token: AccessToken::new("example-token-not-for-use", now + remaining),
            };
            assert_eq!(
                cached.is_fresh_at(now),
                expected,
                "remaining lifetime: {remaining:?}"
            );
        }
    }

    // Checks that each kind of bad credential result (missing or wrong-type token,
    // empty token, bad or out-of-range expiry) gives a credential error with a
    // clear message.
    #[test]
    fn parse_token_rejects_malformed_attributes_and_timestamp_overflow() {
        crate::test_support::prepare_python();
        Python::with_gil(|py| {
            let module = PyModule::from_code_bound(
                py,
                r#"
from types import SimpleNamespace as Token

cases = [
    ("missing token", Token(expires_on=2000000000), "no `token` text"),
    ("integer token", Token(token=123, expires_on=2000000000), "no `token` text"),
    ("bytes token", Token(token=b"not-a-string", expires_on=2000000000), "no `token` text"),
    ("whitespace token", Token(token=" \t\r\n\u00a0", expires_on=2000000000), "an empty token"),
    ("missing expiry", Token(token="example-token-not-for-use"), "no whole-number `expires_on`"),
    ("null expiry", Token(token="example-token-not-for-use", expires_on=None), "no whole-number `expires_on`"),
    ("string expiry", Token(token="example-token-not-for-use", expires_on="2000000000"), "no whole-number `expires_on`"),
    ("fractional expiry", Token(token="example-token-not-for-use", expires_on=2000000000.5), "no whole-number `expires_on`"),
    ("integer overflow", Token(token="example-token-not-for-use", expires_on=2**63), "no whole-number `expires_on`"),
    ("integer underflow", Token(token="example-token-not-for-use", expires_on=-(2**63)-1), "no whole-number `expires_on`"),
    ("date overflow", Token(token="example-token-not-for-use", expires_on=2**63-1), "is not a valid time"),
    ("date underflow", Token(token="example-token-not-for-use", expires_on=-(2**63)), "is not a valid time"),
]
"#,
                "token_validation.py",
                "token_validation",
            )
            .unwrap();
            let cases: Vec<(String, Py<PyAny>, String)> =
                module.getattr("cases").unwrap().extract().unwrap();
            for (name, token, expected) in cases {
                let error = PyTokenCredential::parse_token(token.bind(py)).expect_err(&name);
                assert!(
                    matches!(error.kind(), super::AzureErrorKind::Credential),
                    "{name}: {error}"
                );
                assert!(
                    error.to_string().contains(&expected),
                    "{name}: expected {expected:?}, got {error}"
                );
            }
        });
    }

    // The credential returns a token that has already expired. Checks that the
    // SDK returns it anyway, does not reuse it, and calls the credential again
    // next time.
    #[tokio::test]
    async fn newly_fetched_expired_token_is_returned_but_not_reused() {
        use azure_core::credentials::TokenCredential;

        crate::test_support::prepare_python();
        for async_credential in [false, true] {
            let object = Python::with_gil(|py| {
                let object = make_python_credential(
                    py,
                    r#"
from concurrent.futures import Future
from types import SimpleNamespace

class Credential:
    def __init__(self):
        self.calls = 0
    def get_token(self, *scopes):
        self.calls += 1
        return SimpleNamespace(token="expired-token-not-for-use", expires_on=0)
    def _start_token_request(self, *scopes):
        future = Future()
        future.set_result(self.get_token(*scopes))
        return future
"#,
                )
                .unwrap();
                if !async_credential {
                    remove_async_support(object.bind(py));
                }
                object
            });
            let credential = Python::with_gil(|py| PyTokenCredential::new(object.clone_ref(py)));
            let scopes = ["https://alpha-bank-account.documents.azure.com/.default"];
            for _ in 0..2 {
                let token = credential.get_token(&scopes, None).await.unwrap();
                assert_eq!(token.token.secret(), "expired-token-not-for-use");
                assert_eq!(token.expires_on.unix_timestamp(), 0);
                assert!(credential.cached_fresh_token(&scopes).is_none());
            }
            Python::with_gil(|py| {
                assert_eq!(
                    python_attr::<usize>(object.bind(py), "calls"),
                    2,
                    "async_credential={async_credential}"
                );
            });
        }
    }

    // 12 tasks ask for the same scope at once: checks that the credential is
    // called only once. Then a different scope is asked for: checks that the
    // credential is called again and the cache now holds the new scope.
    #[tokio::test]
    async fn concurrent_requests_share_one_refresh_and_cache_checks_scopes() {
        use azure_core::credentials::TokenCredential;
        use std::sync::Arc;
        crate::test_support::prepare_python();
        for async_credential in [false, true] {
            let object = Python::with_gil(|py| {
                let object = make_python_credential(
                    py,
                    r#"
import time
import threading
from concurrent.futures import Future
from types import SimpleNamespace
class Credential:
    def __init__(self):
        self.calls = 0
    def get_token(self, *scopes):
        self.calls += 1
        time.sleep(0.03)
        return SimpleNamespace(token=",".join(scopes), expires_on=4102444800)
    def _start_token_request(self, *scopes):
        self.calls += 1
        future = Future()
        token = SimpleNamespace(token=",".join(scopes), expires_on=4102444800)
        threading.Timer(0.03, lambda: future.set_result(token)).start()
        return future
"#,
                )
                .unwrap();
                if !async_credential {
                    remove_async_support(object.bind(py));
                }
                object
            });
            let credential = Arc::new(Python::with_gil(|py| {
                PyTokenCredential::new(object.clone_ref(py))
            }));
            let mut tasks = tokio::task::JoinSet::new();
            for _ in 0..12 {
                let credential = credential.clone();
                tasks.spawn(async move { credential.get_token_async(&["scope-a"]).await });
            }
            while let Some(result) = tasks.join_next().await {
                assert_eq!(result.unwrap().unwrap().token.secret(), "scope-a");
            }
            Python::with_gil(|py| {
                assert_eq!(python_attr::<usize>(object.bind(py), "calls"), 1);
            });
            let token = credential
                .get_token(&["scope-b"], Some(Default::default()))
                .await
                .unwrap();
            assert_eq!(token.token.secret(), "scope-b");
            assert!(credential.cached_fresh_token(&["scope-a"]).is_none());
            assert!(credential.cached_fresh_token(&["scope-b"]).is_some());
            Python::with_gil(|py| {
                assert_eq!(python_attr::<usize>(object.bind(py), "calls"), 2);
            });
        }
    }

    // Cancels a task while the sync credential's get_token is still running.
    // Checks that a second task waits for that call instead of starting a new
    // one, then reuses its token.
    #[tokio::test]
    async fn cancelled_sync_refresh_keeps_lock_until_python_call_ends() {
        use std::sync::Arc;
        crate::test_support::prepare_python();
        let object = Python::with_gil(|py| {
            make_python_credential(
                py,
                r#"
import threading
from types import SimpleNamespace
class Credential:
    def __init__(self):
        self.calls = 0
        self.started = threading.Event()
        self.release = threading.Event()
    def get_token(self, *scopes):
        self.calls += 1
        self.started.set()
        if not self.release.wait(2):
            raise RuntimeError("test did not release credential")
        return SimpleNamespace(token="one-refresh", expires_on=4102444800)
"#,
            )
            .unwrap()
        });
        let credential = Arc::new(Python::with_gil(|py| {
            PyTokenCredential::new(object.clone_ref(py))
        }));
        let first = {
            let credential = credential.clone();
            tokio::spawn(async move { credential.get_token_async(&["scope"]).await })
        };
        let started = Python::with_gil(|py| object.bind(py).getattr("started").unwrap().unbind());
        assert!(tokio::task::spawn_blocking(move || Python::with_gil(|py| {
            started
                .bind(py)
                .call_method1("wait", (2.0,))
                .unwrap()
                .extract::<bool>()
                .unwrap()
        }))
        .await
        .unwrap());
        first.abort();
        assert!(first.await.unwrap_err().is_cancelled());
        let mut second = {
            let credential = credential.clone();
            tokio::spawn(async move { credential.get_token_async(&["scope"]).await })
        };
        assert!(
            tokio::time::timeout(std::time::Duration::from_millis(30), &mut second)
                .await
                .is_err()
        );
        Python::with_gil(|py| {
            assert_eq!(python_attr::<usize>(object.bind(py), "calls"), 1);
            object
                .bind(py)
                .getattr("release")
                .unwrap()
                .call_method0("set")
                .unwrap();
        });
        assert_eq!(second.await.unwrap().unwrap().token.secret(), "one-refresh");
        Python::with_gil(|py| {
            assert_eq!(python_attr::<usize>(object.bind(py), "calls"), 1);
        });
    }

    // Checks that when the caller stops waiting (here because of a time limit),
    // the async credential's Python future is cancelled and nothing is cached.
    #[tokio::test]
    async fn operation_deadline_cancels_async_token_future() {
        crate::test_support::prepare_python();
        let object = Python::with_gil(|py| {
            make_python_credential(
                py,
                r#"
from concurrent.futures import Future
class Credential:
    def __init__(self):
        self.future = Future()
    def _start_token_request(self, *scopes):
        return self.future
"#,
            )
            .unwrap()
        });
        let credential = Python::with_gil(|py| PyTokenCredential::new(object.clone_ref(py)));
        assert!(tokio::time::timeout(
            std::time::Duration::from_millis(20),
            credential.get_token_async(&["scope"]),
        )
        .await
        .is_err());
        Python::with_gil(|py| {
            assert!(object
                .bind(py)
                .getattr("future")
                .unwrap()
                .call_method0("cancelled")
                .unwrap()
                .extract::<bool>()
                .unwrap());
        });
        assert!(credential.cached_fresh_token(&["scope"]).is_none());
    }

    // For an async credential that succeeds, raises an error, or returns an empty
    // token: checks the result, that a good token is cached, and that a finished
    // Python future is not cancelled.
    #[tokio::test]
    async fn async_token_completion_converts_and_caches_result() {
        crate::test_support::prepare_python();
        for outcome in ["success", "credential_error", "invalid_token"] {
            let object = Python::with_gil(|py| {
                let object = make_python_credential(
                    py,
                    r#"
from concurrent.futures import Future
from types import SimpleNamespace
class TrackingFuture(Future):
    def __init__(self):
        super().__init__()
        self.cancel_calls = 0
    def cancel(self):
        self.cancel_calls += 1
        return super().cancel()
class Credential:
    def __init__(self):
        self.calls = 0
        self.future = TrackingFuture()
    def _start_token_request(self, *scopes):
        self.calls += 1
        if self.outcome == "credential_error":
            self.future.set_exception(ValueError("token request failed"))
        else:
            token = "async-token" if self.outcome == "success" else ""
            self.future.set_result(SimpleNamespace(token=token, expires_on=4102444800))
        return self.future
"#,
                )
                .unwrap();
                object.bind(py).setattr("outcome", outcome).unwrap();
                object
            });
            let credential = Python::with_gil(|py| PyTokenCredential::new(object.clone_ref(py)));
            let result = credential.get_token_async(&["scope"]).await;
            if outcome == "success" {
                assert_eq!(result.unwrap().token.secret(), "async-token");
                assert_eq!(
                    credential
                        .get_token_async(&["scope"])
                        .await
                        .unwrap()
                        .token
                        .secret(),
                    "async-token"
                );
            } else {
                let error = result.expect_err(outcome);
                if outcome == "credential_error" {
                    let message = error.to_string();
                    assert!(
                        message.contains("ValueError: token request failed"),
                        "missing credential error: {message}"
                    );
                    assert!(
                        !message.contains("get_token()"),
                        "error must not assume which token method was called: {message}"
                    );
                }
                assert!(credential.cached_fresh_token(&["scope"]).is_none());
            }
            Python::with_gil(|py| {
                assert_eq!(python_attr::<u32>(object.bind(py), "calls"), 1);
                assert_eq!(
                    object
                        .bind(py)
                        .getattr("future")
                        .unwrap()
                        .getattr("cancel_calls")
                        .unwrap()
                        .extract::<u32>()
                        .unwrap(),
                    0,
                    "{outcome}"
                );
            });
        }
    }

    // Uses the real `AsyncTokenCredentialBridge` from the Python part of the SDK.
    // Cancels the task while the customer app's async get_token is running, and
    // checks that the get_token call is cancelled.
    #[tokio::test]
    async fn cancelling_the_task_cancels_the_async_credential_call() {
        crate::test_support::prepare_python();
        let (bridge, customer) = Python::with_gil(|py| {
            let customer = make_python_credential(
                py,
                r#"
import asyncio
import threading
class Credential:
    def __init__(self):
        self.started = threading.Event()
        self.cancelled = threading.Event()
        self.loop = asyncio.new_event_loop()
        ready = threading.Event()
        self.loop.call_soon(ready.set)
        self.owner = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.owner.start()
        assert ready.wait(2)
    def close_owner_loop(self):
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.owner.join(2)
        assert not self.owner.is_alive()
        self.loop.close()
    async def get_token(self, *scopes):
        self.started.set()
        try:
            await asyncio.Event().wait()
        finally:
            self.cancelled.set()
"#,
            )
            .unwrap();
            let module = PyModule::from_code_bound(
                py,
                include_str!("../../azure/cosmos/_backend/_async_credential_bridge.py"),
                "credential_bridge_test.py",
                "credential_bridge_test",
            )
            .unwrap();
            let kwargs = pyo3::types::PyDict::new_bound(py);
            kwargs
                .set_item("loop", customer.bind(py).getattr("loop").unwrap())
                .unwrap();
            let bridge = module
                .getattr("AsyncTokenCredentialBridge")
                .unwrap()
                .call((customer.bind(py),), Some(&kwargs))
                .unwrap()
                .unbind();
            (bridge, customer)
        });
        let credential = Python::with_gil(|py| PyTokenCredential::new(bridge.clone_ref(py)));
        let task = tokio::spawn(async move { credential.get_token_async(&["scope"]).await });
        let started = Python::with_gil(|py| customer.bind(py).getattr("started").unwrap().unbind());
        assert!(tokio::task::spawn_blocking(move || Python::with_gil(|py| {
            started
                .bind(py)
                .call_method1("wait", (2.0,))
                .unwrap()
                .extract::<bool>()
                .unwrap()
        }))
        .await
        .unwrap());
        task.abort();
        assert!(task.await.unwrap_err().is_cancelled());
        Python::with_gil(|py| {
            assert!(customer
                .bind(py)
                .getattr("cancelled")
                .unwrap()
                .call_method1("wait", (2.0,))
                .unwrap()
                .extract::<bool>()
                .unwrap());
            bridge
                .bind(py)
                .call_method0("_close_cosmos_async_bridge")
                .unwrap();
            assert!(bridge
                .bind(py)
                .getattr("_loop")
                .unwrap()
                .call_method0("is_running")
                .unwrap()
                .extract::<bool>()
                .unwrap());
            customer.bind(py).call_method0("close_owner_loop").unwrap();
        });
    }
}
