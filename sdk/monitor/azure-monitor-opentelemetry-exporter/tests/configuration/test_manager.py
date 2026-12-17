# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
import unittest
from unittest.mock import Mock, patch
import os

from azure.monitor.opentelemetry.exporter._configuration import (
    _ConfigurationManager,
    _ConfigurationState,
)
from azure.monitor.opentelemetry.exporter._configuration import _state
from azure.monitor.opentelemetry.exporter._configuration._state import (
    get_configuration_manager,
)
from azure.monitor.opentelemetry.exporter._configuration._utils import (
    OneSettingsResponse,
)
from azure.monitor.opentelemetry.exporter._constants import (
    _ONE_SETTINGS_DEFAULT_REFRESH_INTERVAL_SECONDS,
    _ONE_SETTINGS_MAX_REFRESH_INTERVAL_SECONDS,
    _ONE_SETTINGS_CHANGE_URL,
    _ONE_SETTINGS_CONFIG_URL,
)


# pylint: disable=unused-argument, too-many-public-methods
class TestConfigurationState(unittest.TestCase):
    """Test cases for _ConfigurationState immutable data class."""

    def test_default_values(self):
        """Test that _ConfigurationState has correct default values."""
        state = _ConfigurationState()

        self.assertEqual(state.etag, "")
        self.assertEqual(state.refresh_interval_s, _ONE_SETTINGS_DEFAULT_REFRESH_INTERVAL_SECONDS)
        self.assertEqual(state.settings_cache, {})

    def test_with_updates_single_field(self):
        """Test updating a single field creates new state object."""
        original_state = _ConfigurationState()
        updated_state = original_state.with_updates(etag="new-etag")

        # Original state unchanged
        self.assertEqual(original_state.etag, "")
        # New state has updated value
        self.assertEqual(updated_state.etag, "new-etag")
        # Other fields preserved
        self.assertEqual(
            updated_state.refresh_interval_s,
            _ONE_SETTINGS_DEFAULT_REFRESH_INTERVAL_SECONDS,
        )

    def test_with_updates_multiple_fields(self):
        """Test updating multiple fields creates new state object."""
        original_state = _ConfigurationState()
        updated_state = original_state.with_updates(
            etag="test-etag", refresh_interval_s=60, settings_cache={"key": "value"}
        )

        # Original state unchanged
        self.assertEqual(original_state.etag, "")
        self.assertEqual(
            original_state.refresh_interval_s,
            _ONE_SETTINGS_DEFAULT_REFRESH_INTERVAL_SECONDS,
        )
        self.assertEqual(original_state.settings_cache, {})

        # New state has all updated values
        self.assertEqual(updated_state.etag, "test-etag")
        self.assertEqual(updated_state.refresh_interval_s, 60)
        self.assertEqual(updated_state.settings_cache, {"key": "value"})

    def test_settings_cache_isolation(self):
        """Test that settings_cache is properly isolated between state objects."""
        original_state = _ConfigurationState()
        original_state.settings_cache["original"] = "value"

        updated_state = original_state.with_updates(settings_cache={"new": "value"})

        # Original and updated states should be isolated
        self.assertEqual(original_state.settings_cache, {"original": "value"})
        self.assertEqual(updated_state.settings_cache, {"new": "value"})


class TestConfigurationManager(unittest.TestCase):
    """Test cases for _ConfigurationManager class."""

    def setUp(self):
        """Reset singleton state before each test."""
        # Clear any existing singleton instance
        from azure.monitor.opentelemetry.exporter._utils import Singleton

        if _ConfigurationManager in Singleton._instances:
            # Shutdown existing instance first
            existing_instance = Singleton._instances[_ConfigurationManager]
            if hasattr(existing_instance, "_configuration_worker") and existing_instance._configuration_worker:
                existing_instance.shutdown()
        if _ConfigurationManager in Singleton._instances:
            del Singleton._instances[_ConfigurationManager]
        # Reset the _state module-level cache too, so both singleton mechanisms start clean
        _state._configuration_manager = None

    def tearDown(self):
        """Clean up after each test."""
        from azure.monitor.opentelemetry.exporter._utils import Singleton

        if _ConfigurationManager in Singleton._instances:
            # Shutdown the instance
            instance = Singleton._instances[_ConfigurationManager]
            if hasattr(instance, "_configuration_worker") and instance._configuration_worker:
                instance.shutdown()
        if _ConfigurationManager in Singleton._instances:
            del Singleton._instances[_ConfigurationManager]
        # Reset the _state module-level cache too, so both singleton mechanisms start clean
        _state._configuration_manager = None

    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    def test_singleton_pattern(self, mock_worker_class):
        """Test that ConfigurationManager follows singleton pattern."""
        # Create first instance
        manager1 = _ConfigurationManager()

        # Create second instance
        manager2 = _ConfigurationManager()

        manager1.initialize()
        manager2.initialize()

        # Should be the same instance
        self.assertIs(manager1, manager2)

        # Worker should only be initialized once
        mock_worker_class.assert_called_once()

    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    def test_initialize_merges_profile_first_wins_across_calls(self, mock_worker_class):
        """A later initialize() contributes new profile fields without overriding earlier ones.

        Supports a component call chain (e.g. distro -> exporter): the first caller sets
        component, and a later caller still supplies ikey/region without clobbering component.
        The worker must start only once across all initialize() calls.
        """
        from azure.monitor.opentelemetry.exporter._configuration._utils import _ConfigurationProfile

        # Reset the module-level profile (class variables persist across tests).
        for _field in ("os", "rp", "attach", "version", "component", "region", "ikey"):
            setattr(_ConfigurationProfile, _field, "")

        manager = _ConfigurationManager()
        # First caller (e.g. the distro) sets the component.
        manager.initialize(component="dst")
        # Second caller (e.g. the exporter) tries a different component but adds ikey/region.
        manager.initialize(component="ext", ikey="my-ikey", region="eastus")

        # First-wins: component stays "dst"; the new fields are filled.
        self.assertEqual(_ConfigurationProfile.component, "dst")
        self.assertEqual(_ConfigurationProfile.ikey, "my-ikey")
        self.assertEqual(_ConfigurationProfile.region, "eastus")
        # Worker started exactly once despite two initialize() calls.
        mock_worker_class.assert_called_once()

    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    def test_shutdown_is_soft_reset_and_reusable(self, mock_worker_class):
        """Test that shutdown() is a soft reset: the singleton instance stays reusable.

        Matching the QuickpulseManager convention, shutdown() stops the worker and clears transient
        state but leaves the singleton instance intact so a later initialize() can restart it.
        """
        # get_configuration_manager caches the instance in the _state module global
        manager = get_configuration_manager()
        manager.initialize()
        self.assertIs(_state._configuration_manager, manager)
        self.assertTrue(manager._initialized)

        # Shut down: worker stopped and transient state cleared, but instance left intact
        manager.shutdown()
        self.assertFalse(manager._initialized)
        self.assertIsNone(manager._configuration_worker)
        self.assertEqual(manager._callbacks, [])
        # The singleton instance is NOT cleared - it stays reusable
        self.assertIs(_state._configuration_manager, manager)

        # A subsequent lookup returns the same instance, which can be re-initialized
        same_manager = get_configuration_manager()
        self.assertIs(same_manager, manager)
        same_manager.initialize()
        self.assertTrue(same_manager._initialized)

    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    def test_register_callback_before_init_is_stored(self, mock_worker_class):
        """Callbacks registered before initialize() are stored (registration is init-independent)."""
        manager = _ConfigurationManager()
        callback = Mock()

        manager.register_callback(callback)

        self.assertIn(callback, manager._callbacks)

    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    def test_register_callback_after_init(self, mock_worker_class):
        """Callbacks registered after initialize() are stored."""
        manager = _ConfigurationManager()
        manager.initialize()
        callback = Mock()

        manager.register_callback(callback)

        self.assertIn(callback, manager._callbacks)

    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    def test_register_callback_replays_cached_settings(self, mock_worker_class):
        """Registering a callback immediately replays the currently cached settings to it, so a
        callback registered after a value was already cached is not left stale until the next change."""
        manager = _ConfigurationManager()
        manager._current_state = manager._current_state.with_updates(settings_cache={"FEATURE": "enabled"})
        callback = Mock()

        manager.register_callback(callback)

        callback.assert_called_once_with({"FEATURE": "enabled"})

    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    def test_register_callback_empty_cache_no_replay(self, mock_worker_class):
        """When the cache is empty (worker has not fetched yet), registration does not invoke the
        callback (the replay is a no-op)."""
        manager = _ConfigurationManager()
        callback = Mock()

        manager.register_callback(callback)

        callback.assert_not_called()

    @patch("azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request")
    def test_initial_fetch_callbacks_wait_for_config_and_replay(self, request):
        """Waiting callbacks run only after the first fetch, receive its settings and follow later changes.

        A callback registered after that fetch receives the cached settings immediately.
        """
        manager = _ConfigurationManager()
        callback = Mock()
        manager.register_callback(callback, wait_for_initial_fetch=True)
        callback.assert_not_called()
        settings = {"DEFAULT_STATS_CONNECTION_STRING": "configured-destination"}

        def respond(url, *args):
            # Simulate a CHANGE then CONFIG response, checking the callback has not run mid-fetch.
            callback.assert_not_called()
            if url == _ONE_SETTINGS_CHANGE_URL:
                return OneSettingsResponse(etag="new")
            self.assertEqual(url, _ONE_SETTINGS_CONFIG_URL)
            return OneSettingsResponse(settings=settings)

        request.side_effect = respond
        manager.get_configuration_and_refresh_interval()
        self.assertEqual(request.call_count, 2)
        callback.assert_called_once_with(settings)

        late_callback = Mock()
        manager.register_callback(late_callback, wait_for_initial_fetch=True)
        late_callback.assert_called_once_with(settings)
        manager._notify_callbacks({"updated": "value"})
        callback.assert_called_with({"updated": "value"})
        late_callback.assert_called_with({"updated": "value"})

    @patch("azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request")
    def test_initial_fetch_callbacks_release_on_failure_or_empty_config(self, request):
        """Failed, unchanged, empty or malformed first fetches still release callbacks with {}.

        This lets SDKStats start with its built-in destination instead of waiting indefinitely.
        """
        responses = (
            [OneSettingsResponse(has_exception=True)],
            [OneSettingsResponse(status_code=500)],
            [OneSettingsResponse(status_code=404)],
            [OneSettingsResponse(status_code=304)],
            [OneSettingsResponse(), OneSettingsResponse(status_code=500)],
            [OneSettingsResponse(), OneSettingsResponse()],
            [OneSettingsResponse(), OneSettingsResponse(settings=["invalid"])],
        )
        manager = _ConfigurationManager()
        for response in responses:
            with self.subTest(response=response):
                manager.shutdown()
                callback = Mock()
                manager.register_callback(callback, wait_for_initial_fetch=True)
                request.side_effect = response
                manager.get_configuration_and_refresh_interval()
                callback.assert_called_once_with({})
                late_callback = Mock()
                manager.register_callback(late_callback, wait_for_initial_fetch=True)
                late_callback.assert_called_once_with({})

    @patch("azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request")
    def test_initial_fetch_exception_releases_callbacks(self, request):
        """An unexpected exception during the first fetch still releases waiting callbacks with {}."""
        manager = _ConfigurationManager()
        callback = Mock()
        manager.register_callback(callback, wait_for_initial_fetch=True)
        request.side_effect = RuntimeError("request failed")
        with self.assertRaises(RuntimeError):
            manager.get_configuration_and_refresh_interval()
        callback.assert_called_once_with({})

    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    def test_register_callback_replay_isolates_exception(self, mock_worker_class):
        """A callback that raises during the registration replay is isolated: registration still
        succeeds and the callback is stored (matching notification-time exception isolation)."""
        manager = _ConfigurationManager()
        manager._current_state = manager._current_state.with_updates(settings_cache={"FEATURE": "enabled"})
        callback = Mock(side_effect=ValueError("boom"))

        manager.register_callback(callback)

        callback.assert_called_once_with({"FEATURE": "enabled"})
        self.assertIn(callback, manager._callbacks)

    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    def test_register_callback_replays_to_bound_method(self, mock_worker_class):
        """The replay resolves a WeakMethod-stored bound method and invokes it with cached settings."""
        sink = []

        class _Holder:
            def __init__(self, sink):
                self._sink = sink

            def on_settings(self, settings):
                self._sink.append(settings)

        manager = _ConfigurationManager()
        manager._current_state = manager._current_state.with_updates(settings_cache={"FEATURE": "enabled"})
        holder = _Holder(sink)

        manager.register_callback(holder.on_settings)

        self.assertEqual(sink, [{"FEATURE": "enabled"}])

    def test_bound_method_callback_stored_weakly(self):
        """A bound-method callback is wrapped in weakref.WeakMethod so its owner is not pinned."""
        import weakref

        class _Holder:
            def on_settings(self, settings):
                pass

        holder = _Holder()
        manager = _ConfigurationManager()
        manager.register_callback(holder.on_settings)

        self.assertEqual(len(manager._callbacks), 1)
        self.assertIsInstance(manager._callbacks[0], weakref.WeakMethod)

    def test_function_callback_stored_directly(self):
        """A plain function callback is stored as-is (not weakly): it lives for the process anyway."""
        import weakref

        def on_settings(settings):
            pass

        manager = _ConfigurationManager()
        manager.register_callback(on_settings)

        self.assertEqual(len(manager._callbacks), 1)
        self.assertNotIsInstance(manager._callbacks[0], weakref.WeakMethod)
        self.assertIs(manager._callbacks[0], on_settings)

    def test_dead_bound_method_not_notified_and_pruned(self):
        """When a bound method's owner is garbage collected, _notify_callbacks skips it and prunes
        the dead weak reference, so a discarded exporter is not retained or re-invoked."""
        import gc

        sink = []

        class _Holder:
            def __init__(self, sink):
                self._sink = sink

            def on_settings(self, settings):
                self._sink.append(settings)

        manager = _ConfigurationManager()
        holder = _Holder(sink)
        manager.register_callback(holder.on_settings)
        self.assertEqual(len(manager._callbacks), 1)

        # Drop the only strong reference to the owner and force collection.
        del holder
        gc.collect()

        manager._notify_callbacks({"FEATURE": "x"})

        # The dead callback was neither invoked nor left behind.
        self.assertEqual(sink, [])
        self.assertEqual(manager._callbacks, [])

    def test_live_bound_method_still_notified(self):
        """A bound method whose owner is still alive is resolved and invoked normally."""
        sink = []

        class _Holder:
            def __init__(self, sink):
                self._sink = sink

            def on_settings(self, settings):
                self._sink.append(settings)

        manager = _ConfigurationManager()
        holder = _Holder(sink)
        manager.register_callback(holder.on_settings)

        manager._notify_callbacks({"FEATURE": "x"})

        self.assertEqual(sink, [{"FEATURE": "x"}])
        self.assertEqual(len(manager._callbacks), 1)

    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    def test_worker_initialization(self, mock_worker_class):
        """Test that ConfigurationWorker is initialized properly."""
        mock_worker_instance = Mock()
        mock_worker_class.return_value = mock_worker_instance

        manager = _ConfigurationManager()
        manager.initialize()

        # Verify worker was created with manager and default refresh interval
        mock_worker_class.assert_called_once_with(manager, _ONE_SETTINGS_DEFAULT_REFRESH_INTERVAL_SECONDS)
        self.assertEqual(manager._configuration_worker, mock_worker_instance)

    @patch("azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request")
    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    def test_get_configuration_basic_success(self, mock_worker_class, mock_request):
        """Test basic successful configuration retrieval (first call, no cached etag)."""
        manager = _ConfigurationManager()
        manager.initialize()

        # First call: no etag cached, e2 returns 200 → triggers e1 fetch
        change_response = OneSettingsResponse(etag="change-etag", refresh_interval_s=1800, status_code=200)
        config_response = OneSettingsResponse(settings={"key": "value"}, status_code=200)

        def mock_request_side_effect(url, query_dict, headers=None):
            if url == _ONE_SETTINGS_CHANGE_URL:
                return change_response
            if url == _ONE_SETTINGS_CONFIG_URL:
                return config_response
            return OneSettingsResponse()

        mock_request.side_effect = mock_request_side_effect

        # Execute
        result = manager.get_configuration_and_refresh_interval({"param": "value"})

        # Verify return value
        self.assertEqual(result, 1800)

        # Verify two requests were made (e2 then e1)
        self.assertEqual(mock_request.call_count, 2)
        first_call = mock_request.call_args_list[0]
        self.assertEqual(first_call[0][0], _ONE_SETTINGS_CHANGE_URL)
        second_call = mock_request.call_args_list[1]
        self.assertEqual(second_call[0][0], _ONE_SETTINGS_CONFIG_URL)

        # Verify settings cached
        self.assertEqual(manager.get_settings(), {"key": "value"})

    @patch("azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request")
    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    def test_etag_headers_included(self, mock_worker_class, mock_request):
        """Test that etag is included in request headers on subsequent calls."""
        manager = _ConfigurationManager()
        manager.initialize()

        # Simulate state after startup (etag already cached)
        with manager._state_lock:
            manager._current_state = manager._current_state.with_updates(etag="test-etag", refresh_interval_s=1800)

        # Setup - subsequent call should include etag in headers
        mock_response = OneSettingsResponse(etag="new-etag", refresh_interval_s=2400, status_code=304)
        mock_request.return_value = mock_response

        # Execute
        manager.get_configuration_and_refresh_interval()

        # Verify call included etag in headers
        mock_request.assert_called_once()
        call_args = mock_request.call_args
        self.assertEqual(call_args[0][0], _ONE_SETTINGS_CHANGE_URL)
        headers = call_args[0][2]  # headers parameter
        self.assertEqual(headers["If-None-Match"], "test-etag")
        # refresh_interval is stored as 1800 seconds; the header echoes it back in minutes (1800 / 60 = 30)
        self.assertEqual(headers["x-ms-onesetinterval"], "30")

    @patch("azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request")
    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    def test_etag_change_triggers_config_fetch(self, mock_worker_class, mock_request):
        """Test that a 200 from CHANGE endpoint triggers CONFIG endpoint fetch."""
        manager = _ConfigurationManager()
        manager.initialize()

        # Simulate state after startup (etag already cached)
        with manager._state_lock:
            manager._current_state = manager._current_state.with_updates(
                etag="old-etag",
                refresh_interval_s=1800,
                settings_cache={"old_key": "old_value"},
            )

        # Mock responses for CHANGE (200 = new config) and CONFIG endpoints
        change_response = OneSettingsResponse(etag="new-etag", refresh_interval_s=1800, status_code=200)
        config_response = OneSettingsResponse(settings={"key": "config_value"}, status_code=200)

        # Configure mock to return different responses for different URLs
        def mock_request_side_effect(url, query_dict, headers=None):
            if url == _ONE_SETTINGS_CHANGE_URL:
                return change_response
            if url == _ONE_SETTINGS_CONFIG_URL:
                return config_response
            return OneSettingsResponse()

        mock_request.side_effect = mock_request_side_effect

        # Execute
        result = manager.get_configuration_and_refresh_interval()

        # Verify both endpoints were called
        self.assertEqual(mock_request.call_count, 2)

        # Verify first call was to CHANGE endpoint
        first_call = mock_request.call_args_list[0]
        self.assertEqual(first_call[0][0], _ONE_SETTINGS_CHANGE_URL)

        # Verify second call was to CONFIG endpoint
        second_call = mock_request.call_args_list[1]
        self.assertEqual(second_call[0][0], _ONE_SETTINGS_CONFIG_URL)

        # Verify state was updated with CONFIG response
        self.assertEqual(manager.get_settings(), {"key": "config_value"})
        self.assertEqual(result, 1800)

    @patch("azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request")
    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    def test_config_fetch_failure_keeps_cache_and_etag(self, mock_worker_class, mock_request):
        """Test that a failed CONFIG (e1) fetch keeps cached settings and does not advance the ETag.

        When CHANGE (e2) signals a new config (200) but the subsequent CONFIG (e1) fetch fails,
        the SDK must retain its current cached settings and NOT advance the cached ETag, so that
        the fetch is naturally re-attempted on the next change signal (per spec). The failure must
        not trigger exponential backoff (e1 errors are never retried independently).
        """
        manager = _ConfigurationManager()
        manager.initialize()

        # Simulate state after startup (etag + settings already cached)
        with manager._state_lock:
            manager._current_state = manager._current_state.with_updates(
                etag="old-etag",
                refresh_interval_s=1800,
                settings_cache={"old_key": "old_value"},
            )

        # CHANGE signals a new config, but CONFIG fetch fails with a server error
        change_response = OneSettingsResponse(etag="new-etag", refresh_interval_s=1800, status_code=200)
        config_response = OneSettingsResponse(status_code=500, has_exception=False)

        def mock_request_side_effect(url, query_dict, headers=None):
            if url == _ONE_SETTINGS_CHANGE_URL:
                return change_response
            if url == _ONE_SETTINGS_CONFIG_URL:
                return config_response
            return OneSettingsResponse()

        mock_request.side_effect = mock_request_side_effect

        # Execute
        result = manager.get_configuration_and_refresh_interval()

        # Both endpoints were called
        self.assertEqual(mock_request.call_count, 2)

        # Cached settings must be retained (not cleared or overwritten)
        self.assertEqual(manager.get_settings(), {"old_key": "old_value"})
        # ETag must NOT be advanced, so the fetch is re-attempted on the next change signal
        self.assertEqual(manager._current_state.etag, "old-etag")
        # e1 failures must not trigger exponential backoff
        self.assertEqual(manager._backoff_attempts, 0)
        # Refresh interval comes from the CHANGE response (normal cadence, not slow-poll)
        self.assertEqual(result, 1800)

    @patch("azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request")
    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    def test_304_no_config_fetch(self, mock_worker_class, mock_request):
        """Test that 304 Not Modified does not trigger CONFIG fetch."""
        manager = _ConfigurationManager()
        manager.initialize()

        # Simulate state after startup (etag already cached)
        with manager._state_lock:
            manager._current_state = manager._current_state.with_updates(etag="old-etag", refresh_interval_s=2500)

        # 304 response from CHANGE endpoint
        not_modified_response = OneSettingsResponse(etag="old-etag", refresh_interval_s=2500, status_code=304)
        mock_request.return_value = not_modified_response
        result = manager.get_configuration_and_refresh_interval()

        # Verify that only CHANGE endpoint was called
        mock_request.assert_called_once()
        call_args = mock_request.call_args
        self.assertEqual(call_args[0][0], _ONE_SETTINGS_CHANGE_URL)

        self.assertEqual(result, 2500)

    @patch("azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request")
    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    def test_304_not_modified_preserves_state(self, mock_worker_class, mock_request):
        """Test handling of 304 Not Modified response preserves existing state."""
        manager = _ConfigurationManager()
        manager.initialize()

        # Simulate state after startup
        with manager._state_lock:
            manager._current_state = manager._current_state.with_updates(
                etag="test-etag",
                refresh_interval_s=1800,
                settings_cache={"key": "config_value"},
            )

        # 304 response
        not_modified_response = OneSettingsResponse(etag="test-etag", refresh_interval_s=1800, status_code=304)
        mock_request.return_value = not_modified_response

        # Execute
        result = manager.get_configuration_and_refresh_interval()

        # Verify 304 response preserves previous refresh interval
        self.assertEqual(result, 1800)

        # Verify only CHANGE endpoint was called
        mock_request.assert_called_once()
        call_args = mock_request.call_args
        self.assertEqual(call_args[0][0], _ONE_SETTINGS_CHANGE_URL)

        # Verify etag was included in headers
        headers = call_args[0][2]
        self.assertEqual(headers["If-None-Match"], "test-etag")

        # Verify settings are preserved
        self.assertEqual(manager.get_settings(), {"key": "config_value"})

    @patch("azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request")
    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    @patch("azure.monitor.opentelemetry.exporter._configuration.logger")
    def test_transient_error_timeout(self, mock_logger, mock_worker_class, mock_request):
        """Test transient error handling for timeout."""
        manager = _ConfigurationManager()
        manager.initialize()

        # Set initial state with etag (simulates post-startup)
        with manager._state_lock:
            manager._current_state = manager._current_state.with_updates(etag="existing-etag", refresh_interval_s=1800)

        # Setup timeout response
        timeout_response = OneSettingsResponse(
            has_exception=True, status_code=200  # Default status when exception occurs
        )
        mock_request.return_value = timeout_response

        # Execute
        result = manager.get_configuration_and_refresh_interval()

        # Verify refresh interval was doubled
        self.assertEqual(result, 3600)  # 1800 * 2

        # Verify only CHANGE endpoint was called (no CONFIG fetch on error)
        mock_request.assert_called_once()
        call_args = mock_request.call_args
        self.assertEqual(call_args[0][0], _ONE_SETTINGS_CHANGE_URL)

        # Verify debug message was logged
        mock_logger.debug.assert_called()
        debug_message = mock_logger.debug.call_args[0][0]
        self.assertIn("transient error", debug_message)

    @patch("azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request")
    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    @patch("azure.monitor.opentelemetry.exporter._configuration.logger")
    def test_transient_error_network_exception(self, mock_logger, mock_worker_class, mock_request):
        """Test transient error handling for network exception."""
        manager = _ConfigurationManager()
        manager.initialize()

        # Set initial state with etag (simulates post-startup)
        with manager._state_lock:
            manager._current_state = manager._current_state.with_updates(etag="existing-etag", refresh_interval_s=900)

        # Setup network exception response
        exception_response = OneSettingsResponse(has_exception=True, status_code=200)
        mock_request.return_value = exception_response

        # Execute
        result = manager.get_configuration_and_refresh_interval()

        # Verify first backoff interval (base 3600s * 2**0)
        self.assertEqual(result, 3600)

        # Verify debug message was logged with correct error type
        mock_logger.debug.assert_called()
        debug_message = mock_logger.debug.call_args[0][0]
        self.assertIn("transient error", debug_message)

    @patch("azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request")
    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    @patch("azure.monitor.opentelemetry.exporter._configuration.logger")
    def test_transient_error_http_status_codes(self, mock_logger, mock_worker_class, mock_request):
        """Test transient error handling for various HTTP status codes."""
        manager = _ConfigurationManager()
        manager.initialize()

        # Test various retryable status codes
        test_cases = [429, 500, 502, 503, 504, 408, 401, 403]

        for status_code in test_cases:
            with self.subTest(status_code=status_code):
                # Reset mock and set initial state with etag
                mock_request.reset_mock()
                mock_logger.reset_mock()

                with manager._state_lock:
                    manager._current_state = manager._current_state.with_updates(
                        etag="existing-etag", refresh_interval_s=1200
                    )
                # Reset backoff counter so each status code is treated as an independent first failure
                manager._backoff_attempts = 0

                # Setup HTTP error response
                http_error_response = OneSettingsResponse(
                    status_code=status_code,
                    has_exception=False,
                )
                mock_request.return_value = http_error_response

                # Execute
                result = manager.get_configuration_and_refresh_interval()

                # Verify first backoff interval (base 3600s * 2**0)
                self.assertEqual(result, 3600)

                # Verify debug message was logged with correct status code
                mock_logger.debug.assert_called()
                debug_message = mock_logger.debug.call_args[0][0]
                self.assertIn("transient error", debug_message)

    @patch("azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request")
    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    @patch("azure.monitor.opentelemetry.exporter._configuration.logger")
    def test_transient_error_refresh_interval_cap(self, mock_logger, mock_worker_class, mock_request):
        """Test that the exponential backoff interval is capped at 24 hours."""
        manager = _ConfigurationManager()
        manager.initialize()

        with manager._state_lock:
            manager._current_state = manager._current_state.with_updates(etag="existing-etag")
        # Simulate many prior consecutive failures so the next backoff would exceed the cap
        manager._backoff_attempts = 10

        # Setup timeout response
        timeout_response = OneSettingsResponse(has_exception=True, status_code=200)
        mock_request.return_value = timeout_response

        # Execute
        result = manager.get_configuration_and_refresh_interval()

        # Verify refresh interval was capped at 24 hours (3600 * 2**10 = 3,686,400 -> capped)
        self.assertEqual(result, _ONE_SETTINGS_MAX_REFRESH_INTERVAL_SECONDS)

        # Verify debug message was logged mentioning transient error
        mock_logger.debug.assert_called()
        debug_message = mock_logger.debug.call_args[0][0]
        self.assertIn("transient", debug_message)

    @patch("azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request")
    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    def test_transient_error_progressive_backoff(self, mock_worker_class, mock_request):
        """Test that consecutive transient errors produce a progressive exponential backoff."""
        manager = _ConfigurationManager()
        manager.initialize()

        with manager._state_lock:
            manager._current_state = manager._current_state.with_updates(etag="existing-etag")

        # Every call to the CHANGE endpoint fails transiently
        mock_request.return_value = OneSettingsResponse(has_exception=True, status_code=200)

        # Consecutive failures double the interval from the fixed 3600s base
        self.assertEqual(manager.get_configuration_and_refresh_interval(), 3600)
        self.assertEqual(manager.get_configuration_and_refresh_interval(), 7200)
        self.assertEqual(manager.get_configuration_and_refresh_interval(), 14400)
        self.assertEqual(manager.get_configuration_and_refresh_interval(), 28800)

    @patch("azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request")
    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    def test_backoff_resets_after_success(self, mock_worker_class, mock_request):
        """Test that the backoff counter resets after a successful response."""
        manager = _ConfigurationManager()
        manager.initialize()

        with manager._state_lock:
            manager._current_state = manager._current_state.with_updates(etag="existing-etag", refresh_interval_s=900)

        error_response = OneSettingsResponse(has_exception=True, status_code=200)
        success_response = OneSettingsResponse(etag="existing-etag", refresh_interval_s=900, status_code=304)

        # Two consecutive failures advance the backoff
        mock_request.return_value = error_response
        self.assertEqual(manager.get_configuration_and_refresh_interval(), 3600)
        self.assertEqual(manager.get_configuration_and_refresh_interval(), 7200)

        # A success resets the counter and returns the server-provided interval
        mock_request.return_value = success_response
        self.assertEqual(manager.get_configuration_and_refresh_interval(), 900)
        self.assertEqual(manager._backoff_attempts, 0)

        # The next failure starts the backoff over from the base
        mock_request.return_value = error_response
        self.assertEqual(manager.get_configuration_and_refresh_interval(), 3600)

    @patch("azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request")
    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    def test_non_transient_error_no_backoff(self, mock_worker_class, mock_request):
        """Test that non-retryable HTTP errors slow-poll at the max interval without backoff."""
        manager = _ConfigurationManager()
        manager.initialize()

        # Non-retryable client errors (not in _RETRYABLE_STATUS_CODES): malformed request, missing
        # set, URI too long. All should slow-poll silently rather than back off.
        for status_code in (400, 404, 414):
            with self.subTest(status_code=status_code):
                mock_request.reset_mock()

                # Reset state with etag (simulates post-startup) and clear any prior backoff
                with manager._state_lock:
                    manager._current_state = manager._current_state.with_updates(
                        etag="existing-etag", refresh_interval_s=1800
                    )
                manager._backoff_attempts = 0

                bad_response = OneSettingsResponse(
                    status_code=status_code,
                    has_exception=False,
                    refresh_interval_s=1800,
                )
                mock_request.return_value = bad_response

                result = manager.get_configuration_and_refresh_interval()

                # Non-retryable errors slow-poll at the max interval (no backoff, cached config kept)
                self.assertEqual(result, _ONE_SETTINGS_MAX_REFRESH_INTERVAL_SECONDS)
                # Backoff counter must not be incremented for non-retryable errors
                self.assertEqual(manager._backoff_attempts, 0)
                # Cached ETag must not be advanced
                self.assertEqual(manager._current_state.etag, "existing-etag")
                # Only the CHANGE endpoint was called (no CONFIG fetch)
                mock_request.assert_called_once()

    @patch("azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request")
    @patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker")
    def test_successful_request_after_transient_error(self, mock_worker_class, mock_request):
        """Test that successful requests don't double refresh interval."""
        manager = _ConfigurationManager()
        manager.initialize()

        # Set initial state with etag (simulates post-startup)
        with manager._state_lock:
            manager._current_state = manager._current_state.with_updates(etag="existing-etag", refresh_interval_s=1800)

        # Setup successful 304 response
        success_response = OneSettingsResponse(
            etag="existing-etag",
            refresh_interval_s=1800,
            status_code=304,
            has_exception=False,
        )
        mock_request.return_value = success_response

        # Execute
        result = manager.get_configuration_and_refresh_interval()

        # Verify refresh interval is not doubled (uses response value)
        self.assertEqual(result, 1800)

    @patch.dict(os.environ, {"APPLICATIONINSIGHTS_CONTROLPLANE_DISABLED": "true"})
    def test_configuration_manager_disabled(self):
        """Test that configuration manager is disabled when environment variable is set."""

        # When controlplane is disabled, get_configuration_manager should return None and log a debug message
        with self.assertLogs("azure.monitor.opentelemetry.exporter._configuration._state", level="DEBUG") as log_ctx:
            manager = get_configuration_manager()
        self.assertIsNone(manager)
        self.assertTrue(
            any("control plane disabled" in message for message in log_ctx.output),
            log_ctx.output,
        )

    @patch.dict(os.environ, {"APPLICATIONINSIGHTS_CONTROLPLANE_DISABLED": "false"})
    def test_configuration_manager_enabled(self):
        """Test that configuration manager is enabled when environment variable is false."""

        # When controlplane is not disabled, get_configuration_manager should return instance
        manager = get_configuration_manager()
        self.assertIsNotNone(manager)
        self.assertIsInstance(manager, _ConfigurationManager)

    def test_configuration_manager_enabled_by_default(self):
        """Test that configuration manager is enabled by default when no environment variable is set."""

        # Ensure env var is not set
        if "APPLICATIONINSIGHTS_CONTROLPLANE_DISABLED" in os.environ:
            del os.environ["APPLICATIONINSIGHTS_CONTROLPLANE_DISABLED"]

        # When no env var is set, get_configuration_manager should return instance
        manager = get_configuration_manager()
        self.assertIsNotNone(manager)
        self.assertIsInstance(manager, _ConfigurationManager)


if __name__ == "__main__":
    unittest.main()
