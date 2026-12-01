# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Union
import inspect
import logging
import weakref
from threading import Lock

from azure.monitor.opentelemetry.exporter._constants import (
    _ONE_SETTINGS_DEFAULT_REFRESH_INTERVAL_SECONDS,
    _ONE_SETTINGS_CHANGE_URL,
    _ONE_SETTINGS_CONFIG_URL,
    _ONE_SETTINGS_MAX_REFRESH_INTERVAL_SECONDS,
    _ONE_SETTINGS_BACKOFF_BASE_SECONDS,
    _RETRYABLE_STATUS_CODES,
)
from azure.monitor.opentelemetry.exporter._configuration._utils import _ConfigurationProfile, OneSettingsResponse
from azure.monitor.opentelemetry.exporter._configuration._utils import make_onesettings_request
from azure.monitor.opentelemetry.exporter._utils import Singleton

# Set up logger
logger = logging.getLogger(__name__)


@dataclass
class _ConfigurationState:
    """Immutable state object for configuration data."""

    etag: str = ""
    refresh_interval_s: int = _ONE_SETTINGS_DEFAULT_REFRESH_INTERVAL_SECONDS
    settings_cache: Dict[str, str] = field(default_factory=dict)

    def with_updates(self, **kwargs) -> "_ConfigurationState":  # pylint: disable=C4741,C4742
        """Create a new state object with updated values."""
        return _ConfigurationState(
            etag=kwargs.get("etag", self.etag),
            refresh_interval_s=kwargs.get("refresh_interval_s", self.refresh_interval_s),
            settings_cache=kwargs.get("settings_cache", self.settings_cache.copy()),
        )


class _ConfigurationManager(metaclass=Singleton):
    """Singleton class to manage configuration settings."""

    def __init__(self):
        """Initialize the ConfigurationManager instance."""
        self._configuration_worker = None
        self._state_lock = Lock()  # Single lock for all state
        self._current_state = _ConfigurationState()
        # Consecutive transient-error count for exponential backoff on change-detection (e2) calls
        self._backoff_attempts = 0
        self._callbacks = []
        # Callbacks waiting for the first OneSettings attempt, stored like _callbacks (functions or
        # WeakMethods for bound methods). They move to _callbacks once that attempt completes.
        self._initial_fetch_callbacks: List[Union[Callable[[Dict[str, str]], Any], weakref.WeakMethod]] = []
        self._initial_fetch_complete = False
        self._initialized = False

    def initialize(self, **kwargs):
        """Initialize the ConfigurationManager and start the configuration worker."""
        with self._state_lock:
            # Always merge the caller's profile fields, even after the worker has started. fill() is
            # first-wins per field, so a chain of components (e.g. distro -> exporter) can each
            # contribute the fields they know: the distro sets component="dst" first, and a later
            # exporter still supplies ikey/region without overriding the already-set component.
            _ConfigurationProfile.fill(**kwargs)

            # Start the worker only once; subsequent initialize() calls only contribute profile fields.
            if self._initialized:
                return

            # Lazy import to avoid circular import
            from azure.monitor.opentelemetry.exporter._configuration._worker import _ConfigurationWorker

            # Get initial refresh interval from current state
            initial_refresh_interval = self._current_state.refresh_interval_s

            self._configuration_worker = _ConfigurationWorker(self, initial_refresh_interval)
            self._initialized = True

    def register_callback(self, callback, *, wait_for_initial_fetch=False):
        # Register a callback to be invoked when configuration changes. Registration is independent of
        # initialize(): the callback simply sits in the list until the worker fires a config change, so
        # there is no need to guard on initialization state.
        #
        # Bound methods are stored via weakref.WeakMethod so a discarded exporter (the callback's
        # __self__) can be garbage collected instead of being pinned for the process lifetime by this
        # singleton. This fixes the leak even when the exporter is dropped without calling shutdown().
        # Plain functions (module-level SDK callbacks) are stored as-is: they live for the process
        # anyway and are not weakref-friendly.
        #
        # With wait_for_initial_fetch=True, the callback is held back until the first OneSettings
        # attempt completes, then invoked once with the fetched settings (or {} when the attempt
        # failed) and registered for later changes. If that attempt has already completed, it is
        # invoked immediately with the cached result, even when the cache is empty.
        if inspect.ismethod(callback):
            stored = weakref.WeakMethod(callback)
        else:
            stored = callback
        with self._state_lock:
            if wait_for_initial_fetch and not self._initial_fetch_complete:
                self._initial_fetch_callbacks.append(stored)
                return
            self._callbacks.append(stored)
            cached_settings = self._current_state.settings_cache.copy()

        # Replay the currently cached configuration to the just-registered callback. Notifications
        # fire only on a config *change*, so a callback registered after a non-default value was
        # already cached would otherwise stay stale until the next change (which may never come).
        # Centralizing the replay here keeps callbacks free of any feature-specific "apply cached
        # state" logic and makes registration order-independent. Startup callbacks also need an
        # empty-cache replay after a failed initial fetch so SDKStats can use its fallback.
        if cached_settings or wait_for_initial_fetch:
            self._invoke_callback(stored, cached_settings)

    def _complete_initial_fetch(self):
        """Release callbacks waiting for the first OneSettings attempt.

        Runs once per worker lifetime, after the first attempt succeeds, fails or returns no settings.
        Waiting callbacks are moved to the change-notification list and invoked with the cached
        settings; an empty dictionary tells them to use their built-in defaults. Later calls are no-ops
        until shutdown() resets the state.
        """
        with self._state_lock:
            if self._initial_fetch_complete:
                return
            self._initial_fetch_complete = True
            callbacks = self._initial_fetch_callbacks
            self._initial_fetch_callbacks = []
            self._callbacks.extend(callbacks)
            settings = self._current_state.settings_cache.copy()
        for callback in callbacks:
            self._invoke_callback(callback, settings)

    def _invoke_callback(self, callback, settings: Dict[str, str]) -> bool:
        # Resolve a stored callback (a plain function or a weakref.WeakMethod) and invoke it with the
        # given settings, isolating any exception so one bad callback cannot break the others (or the
        # exporter constructing during a registration replay). Returns True when the callback is a
        # dead WeakMethod whose owner has been garbage collected, so the caller can prune it.
        if isinstance(callback, weakref.WeakMethod):
            # Only bound-method callbacks (e.g. the per-exporter local-storage callback) are stored as
            # WeakMethod, so they must be resolved back to a live bound method here. Module-level
            # function callbacks (live metrics, sdkstats) are stored directly and hit the else branch.
            resolved = callback()
            if resolved is None:
                return True
            target = resolved
        else:
            target = callback
        try:
            target(settings)
        except Exception as ex:  # pylint: disable=broad-except
            logger.debug("Callback failed: %s", ex)
        return False

    def _notify_callbacks(self, settings: Dict[str, str]):
        # Notify all registered callbacks of configuration changes.
        # Snapshot the list first so a concurrent register_callback on another thread can't trigger
        # "list changed size during iteration". list.append and list(...) are individually atomic
        # under the GIL, so no lock is needed here (and _state_lock stays scoped to config state).
        callbacks = list(self._callbacks)
        # Invoke each callback; _invoke_callback reports back any dead weak references to prune.
        dead = [cb for cb in callbacks if self._invoke_callback(cb, settings)]
        # Prune dead weak references so _callbacks does not grow unbounded under exporter churn.
        # list.remove is atomic under the GIL; swallow ValueError if another thread already removed it.
        for cb in dead:
            try:
                self._callbacks.remove(cb)
            except ValueError:
                pass

    def _is_transient_error(self, response: OneSettingsResponse) -> bool:
        """Check if the response indicates a transient error.

        :param response: OneSettingsResponse object from OneSettings request
        :type response: OneSettingsResponse
        :return: True if the error is transient and refresh interval should be increased
        :rtype: bool
        """
        # Check for exception indicator or retryable HTTP status codes
        return response.has_exception or response.status_code in _RETRYABLE_STATUS_CODES

    def get_configuration_and_refresh_interval(self, query_dict: Optional[Dict[str, str]] = None) -> int:
        """Fetch configuration, releasing startup callbacks even when the first attempt fails.

        :param query_dict: Optional OneSettings query parameters.
        :type query_dict: Optional[Dict[str, str]]
        :return: Refresh interval in seconds.
        :rtype: int
        """
        try:
            return self._get_configuration_and_refresh_interval(query_dict)
        finally:
            # Empty, invalid and failed responses must release SDKStats startup too.
            self._complete_initial_fetch()

    # pylint: disable=too-many-statements, too-many-branches
    def _get_configuration_and_refresh_interval(self, query_dict: Optional[Dict[str, str]] = None) -> int:
        """Fetch configuration from OneSettings and update local cache atomically.

        This method implements the change detection mechanism per the OneSettings spec:
        - Polls CHANGE endpoint (e2) with cached ETag via if-none-match header.
          - If 304 Not Modified: no settings fetched; the refresh interval (and echoed ETag)
            are updated from the response headers.
          - If 200 (new ETag or no cached ETag): fetch from CONFIG endpoint (e1) for settings.
            If the e1 fetch fails, the new ETag is dropped so the change is re-attempted on the
            next poll rather than being silently marked as applied.

        When transient errors are encountered (timeouts, network exceptions, or retryable
        HTTP status codes) from the CHANGE endpoint, the method applies progressive exponential
        backoff from a fixed base (3600s, then 7200s, 14400s, ... capped at 24 hours), tracked
        via a consecutive-failure counter that resets on the next non-transient response, and
        returns immediately. Non-retryable HTTP errors keep the cached configuration, do not
        advance the ETag, and slow-poll at the max interval (24 hours).

        :param query_dict: Optional query parameters to include in the OneSettings request.
        :type query_dict: Optional[Dict[str, str]]

        :return: Updated refresh interval in seconds for the next configuration check.
        :rtype: int
        """
        query_dict = query_dict or {}
        headers: Dict[str, str] = {}

        # Read current state atomically
        with self._state_lock:
            current_state = self._current_state
            if current_state.etag:
                headers["If-None-Match"] = current_state.etag
            if current_state.refresh_interval_s:
                # refresh_interval_s is stored in seconds internally; the header expects minutes.
                headers["x-ms-onesetinterval"] = str(current_state.refresh_interval_s // 60)

        # Poll CHANGE endpoint (e2)
        response = make_onesettings_request(_ONE_SETTINGS_CHANGE_URL, query_dict, headers)

        # Check for transient errors - apply exponential backoff and return
        if self._is_transient_error(response):
            with self._state_lock:
                # Progressive exponential backoff from a fixed base, capped at the max interval.
                # Schedule (per spec): 1st failure -> 3600s, then 7200s, 14400s, ... up to 86400s.
                self._backoff_attempts += 1
                backoff_interval = min(
                    _ONE_SETTINGS_BACKOFF_BASE_SECONDS * int(2 ** (self._backoff_attempts - 1)),
                    _ONE_SETTINGS_MAX_REFRESH_INTERVAL_SECONDS,
                )

            if response.has_exception:
                error_description = "network error"
            else:
                error_description = f"HTTP {response.status_code}"

            logger.debug(
                "OneSettings CHANGE request failed with transient error (%s). "
                "Backing off (attempt %d) for %d seconds.",
                error_description,
                self._backoff_attempts,
                backoff_interval,
            )
            return backoff_interval

        # Non-transient response from the CHANGE endpoint counts as a success: reset backoff counter
        with self._state_lock:
            self._backoff_attempts = 0

        # Prepare new state updates
        new_state_updates: Dict[str, Any] = {}
        if response.etag is not None:
            new_state_updates["etag"] = response.etag
        if response.refresh_interval_s and response.refresh_interval_s > 0:  # type: ignore
            new_state_updates["refresh_interval_s"] = response.refresh_interval_s  # type: ignore

        if response.status_code == 304:
            # Not modified: no configuration changes published
            pass
        elif response.status_code == 200:
            # New ETag (or first call with no cached ETag) - fetch config from e1
            config_response = make_onesettings_request(_ONE_SETTINGS_CONFIG_URL, query_dict)
            if (
                config_response.status_code == 200
                and isinstance(config_response.settings, dict)
                and config_response.settings
            ):
                new_state_updates["settings_cache"] = config_response.settings
            else:
                logger.debug("Unexpected response status from CONFIG endpoint: %d", config_response.status_code)
                # Do not update etag to allow retry on next call
                new_state_updates.pop("etag", None)
        else:
            # Non-retryable HTTP error from the CHANGE endpoint (e.g. 400/404/414). Retryable errors
            # (network/timeout and _RETRYABLE_STATUS_CODES) are already handled as transient above.
            # These remaining errors are effectively permanent from the SDK's perspective and won't be
            # resolved by retrying at the normal cadence, so keep the current cached configuration, do
            # not advance the ETag, and slow-poll at the max interval. Config fetching is internal, so
            # this stays silent (debug only) and never surfaces to users.
            logger.debug("Non-retryable response status from CHANGE endpoint: %d", response.status_code)
            return _ONE_SETTINGS_MAX_REFRESH_INTERVAL_SECONDS

        notify_callbacks = False
        current_refresh_interval = _ONE_SETTINGS_DEFAULT_REFRESH_INTERVAL_SECONDS
        state_for_callbacks = None

        # Atomic state update
        with self._state_lock:
            latest_state = self._current_state
            self._current_state = latest_state.with_updates(**new_state_updates)
            current_refresh_interval = self._current_state.refresh_interval_s
            if "settings_cache" in new_state_updates:
                notify_callbacks = True
                state_for_callbacks = self._current_state

        # Handle configuration updates throughout the SDK
        if notify_callbacks and state_for_callbacks is not None and state_for_callbacks.settings_cache:
            self._notify_callbacks(state_for_callbacks.settings_cache)

        return current_refresh_interval  # type: ignore

    def get_settings(self) -> Dict[str, str]:  # pylint: disable=C4741,C4742
        """Get current settings cache."""
        with self._state_lock:
            return self._current_state.settings_cache.copy()  # type: ignore

    def shutdown(self) -> None:
        """Shutdown the configuration worker.

        This is a soft reset (matching the QuickpulseManager convention): the worker is stopped and
        transient state is cleared, but the singleton instance is left intact and reusable so a later
        initialize() can restart polling. The cached configuration (_current_state) is intentionally
        preserved across shutdown so the next initialize() resumes from the cached ETag.
        """
        if self._configuration_worker:
            self._configuration_worker.shutdown()
            self._configuration_worker = None
        # Worker thread is now joined, so no callback notifications are in flight and no other thread
        # is registering callbacks, so we can clear this state directly. Callbacks are cleared so a
        # subsequent initialize()/re-registration does not accumulate duplicates.
        self._initialized = False
        self._callbacks.clear()
        self._initial_fetch_callbacks.clear()
        self._initial_fetch_complete = False
