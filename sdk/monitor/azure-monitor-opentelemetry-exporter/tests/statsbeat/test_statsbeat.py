# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
import os
import json
import unittest
from datetime import datetime
from unittest import mock

from azure.core.exceptions import HttpResponseError
from azure.core.pipeline.transport import HttpResponse
from azure.monitor.opentelemetry.exporter._configuration import _ConfigurationManager
from azure.monitor.opentelemetry.exporter._configuration._utils import OneSettingsResponse
from azure.monitor.opentelemetry.exporter._connection_string_parser import ConnectionStringParser
from azure.monitor.opentelemetry.exporter._generated.exporter.models import TelemetryItem, TrackResponse
from azure.monitor.opentelemetry.exporter.export._base import BaseExporter, ExportResult
from azure.monitor.opentelemetry.exporter._constants import (
    _DEFAULT_NON_EU_STATS_CONNECTION_STRING,
    _DEFAULT_EU_STATS_CONNECTION_STRING,
)
from azure.monitor.opentelemetry.exporter.statsbeat import StatsbeatConfig, _statsbeat
from azure.monitor.opentelemetry.exporter.statsbeat._manager import StatsbeatManager
from azure.monitor.opentelemetry.exporter.statsbeat._utils import _get_stats_connection_string
from azure.monitor.opentelemetry.exporter.statsbeat._statsbeat_metrics import _StatsbeatFeature, _StatsbeatMetrics
from azure.monitor.opentelemetry.exporter.statsbeat._state import (
    _REQUESTS_MAP,
    _STATSBEAT_STATE,
    _STATSBEAT_STATE_LOCK,
)
from azure.monitor.opentelemetry.exporter._constants import (
    _APPLICATIONINSIGHTS_STATSBEAT_DISABLED_ALL,
    _APPLICATIONINSIGHTS_STATS_CONNECTION_STRING_ENV_NAME,
    _APPLICATIONINSIGHTS_STATS_SHORT_EXPORT_INTERVAL_ENV_NAME,
    _APPLICATIONINSIGHTS_STATS_LONG_EXPORT_INTERVAL_ENV_NAME,
)

# cSpell:disable

_StatsbeatMetrics_FEATURE_ATTRIBUTES = dict(_StatsbeatMetrics._FEATURE_ATTRIBUTES)

_EU_ENDPOINT = "https://westeurope-5.in.applicationinsights.azure.com"
# OneSettings routing like the production config, with distinct test destinations for each data boundary.
_EU_ROUTING_SETTINGS = {
    "FEATURE_SDK_STATS": json.dumps({"default": "enabled"}),
    "SUPPORTED_DATA_BOUNDARIES": json.dumps(["EU", "DEFAULT"]),
    "EU_REGIONS": json.dumps(["westeurope"]),
    "EU_STATS_CONNECTION_STRING": "InstrumentationKey=8765dcba-4321-4fed-8cba-0987654321ba;"
    "IngestionEndpoint=https://eu.example",
    "DEFAULT_STATS_CONNECTION_STRING": "InstrumentationKey=4321abcd-5678-4efa-8abc-1234567890ab;"
    "IngestionEndpoint=https://default.example",
}


# pylint: disable=protected-access, unused-argument
class TestStatsbeat(unittest.TestCase):
    def setUp(self):
        control_plane = mock.patch(
            "azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.get_configuration_manager", return_value=None
        )
        control_plane.start()
        self.addCleanup(control_plane.stop)
        os.environ[_APPLICATIONINSIGHTS_STATSBEAT_DISABLED_ALL] = "false"
        os.environ[_APPLICATIONINSIGHTS_STATS_LONG_EXPORT_INTERVAL_ENV_NAME] = "30"
        os.environ[_APPLICATIONINSIGHTS_STATS_SHORT_EXPORT_INTERVAL_ENV_NAME] = "15"
        # Reset singleton state - only clear StatsbeatManager instances
        if StatsbeatManager in StatsbeatManager._instances:
            del StatsbeatManager._instances[StatsbeatManager]
        manager = mock.patch(
            "azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.get_statsbeat_manager",
            side_effect=StatsbeatManager,
        )
        manager.start()
        self.addCleanup(manager.stop)
        with _STATSBEAT_STATE_LOCK:
            _STATSBEAT_STATE["INITIAL_FAILURE_COUNT"] = 0
            _STATSBEAT_STATE["INITIAL_SUCCESS"] = False
            _STATSBEAT_STATE["SHUTDOWN"] = False
            _STATSBEAT_STATE["CUSTOM_EVENTS_FEATURE_SET"] = False
            _STATSBEAT_STATE["LIVE_METRICS_FEATURE_SET"] = False
            _STATSBEAT_STATE["CUSTOMER_SDKSTATS_FEATURE_SET"] = False
            _STATSBEAT_STATE["FEATURE_ATTRIBUTE_BITS"] = 0
            _STATSBEAT_STATE["PERMANENTLY_DISABLED"] = False
        _StatsbeatMetrics._FEATURE_ATTRIBUTES = dict(_StatsbeatMetrics_FEATURE_ATTRIBUTES)

    def tearDown(self):
        """Clean up after tests."""
        StatsbeatManager().shutdown()
        os.environ.pop(_APPLICATIONINSIGHTS_STATSBEAT_DISABLED_ALL, None)
        os.environ.pop(_APPLICATIONINSIGHTS_STATS_SHORT_EXPORT_INTERVAL_ENV_NAME, None)
        os.environ.pop(_APPLICATIONINSIGHTS_STATS_LONG_EXPORT_INTERVAL_ENV_NAME, None)
        # Reset singleton state - only clear StatsbeatManager instances
        if StatsbeatManager in StatsbeatManager._instances:
            del StatsbeatManager._instances[StatsbeatManager]

    def test_stats_connection_string_uses_hostname_region(self):
        cases = (
            ("https://germanynorth-1.in.applicationinsights.azure.com", _DEFAULT_EU_STATS_CONNECTION_STRING),
            ("https://WESTEUROPE-5.in.applicationinsights.azure.com", _DEFAULT_EU_STATS_CONNECTION_STRING),
            ("https://northeurope-2.livediagnostics.monitor.azure.com", _DEFAULT_EU_STATS_CONNECTION_STRING),
            ("https://eastus-1.in.applicationinsights.azure.com/westeurope", _DEFAULT_NON_EU_STATS_CONNECTION_STRING),
            ("https://dc.services.visualstudio.com/?region=westeurope", _DEFAULT_NON_EU_STATS_CONNECTION_STRING),
            ("https://notwesteurope.in.applicationinsights.azure.com", _DEFAULT_NON_EU_STATS_CONNECTION_STRING),
            ("not a url", _DEFAULT_NON_EU_STATS_CONNECTION_STRING),
            ("https://[invalid", _DEFAULT_NON_EU_STATS_CONNECTION_STRING),
        )
        with mock.patch.dict(os.environ, {_APPLICATIONINSIGHTS_STATS_CONNECTION_STRING_ENV_NAME: ""}):
            for endpoint, expected in cases:
                with self.subTest(endpoint=endpoint):
                    self.assertEqual(_get_stats_connection_string(endpoint), expected)

    def _create_pending_exporter(self):
        """Create a real exporter whose SDKStats setup is waiting for the first OneSettings fetch.

        The worker thread, warmup timer, VM metadata lookup and ingestion transport are mocked.

        :return: The exporter, SDKStats manager, configuration manager, Timer mock and track mock.
        :rtype: tuple
        """
        patches = (
            mock.patch("azure.monitor.opentelemetry.exporter._configuration._worker._ConfigurationWorker"),
            mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager.threading.Timer"),
            mock.patch(
                "azure.monitor.opentelemetry.exporter.statsbeat._statsbeat_metrics."
                "_StatsbeatMetrics._get_azure_compute_metadata",
                return_value=False,
            ),
            mock.patch(
                "azure.monitor.opentelemetry.exporter._generated.exporter.AzureMonitorClient.track",
                return_value=TrackResponse(items_received=1, items_accepted=1, errors=[]),
            ),
            mock.patch.dict(os.environ, {_APPLICATIONINSIGHTS_STATS_CONNECTION_STRING_ENV_NAME: ""}),
            # Customer SDKStats is not under test. Its process-wide manager may already be running from earlier
            # tests and would flush recorded exports to the real ingestion endpoint after these mocks are removed.
            mock.patch(
                "azure.monitor.opentelemetry.exporter.export._base.BaseExporter._should_collect_customer_sdkstats",
                return_value=False,
            ),
            # The redirect path reaches the manager through export._base; use the same singleton as the test.
            mock.patch(
                "azure.monitor.opentelemetry.exporter.export._base.get_statsbeat_manager",
                side_effect=StatsbeatManager,
            ),
        )
        mocks = []
        for patcher in patches:
            mocks.append(patcher.start())
            self.addCleanup(patcher.stop)
        config_manager = _ConfigurationManager()
        with mock.patch(
            "azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.get_configuration_manager",
            return_value=config_manager,
        ):
            exporter = BaseExporter(
                connection_string="InstrumentationKey=1aa11111-bbbb-1ccc-8ddd-eeeeffff3334;"
                "IngestionEndpoint=https://westus-1.in.applicationinsights.azure.com/",
                disable_offline_storage=True,
            )
        self.addCleanup(exporter.client.close)
        return exporter, StatsbeatManager(), config_manager, mocks[1], mocks[3]

    def test_startup_waits_for_config_and_first_export_uses_configured_route(self):
        """No SDKStats setup or export happens before OneSettings responds.

        The first export, including long-interval Attach and Feature metrics, uses the configured destination.
        """
        exporter, manager, config_manager, timer, track = self._create_pending_exporter()
        self.assertFalse(manager.is_initialized())
        self.assertIsNone(manager._meter_provider)
        timer.assert_not_called()
        track.assert_not_called()
        connection_string = (
            "InstrumentationKey=4321abcd-5678-4efa-8abc-1234567890ab;IngestionEndpoint=https://custom.example"
        )
        settings = {
            "FEATURE_SDK_STATS": json.dumps({"default": "enabled"}),
            "DEFAULT_STATS_CONNECTION_STRING": connection_string,
        }
        _STATSBEAT_STATE["CUSTOM_EVENTS_FEATURE_SET"] = True

        def respond(*args):
            # Check that nothing is set up or exported while the request is in flight.
            self.assertFalse(manager.is_initialized())
            track.assert_not_called()
            return OneSettingsResponse(settings=settings)

        with mock.patch(
            "azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request", side_effect=respond
        ):
            config_manager.get_configuration_and_refresh_interval()
        self.assertTrue(manager.is_initialized())
        self.assertEqual(manager.get_current_config().connection_string, connection_string)
        timer.call_args.args[1]()
        track.assert_called_once()
        envelopes = track.call_args.args[0]
        self.assertTrue(envelopes)
        names = {envelope.data.base_data.metrics[0].name for envelope in envelopes}
        self.assertTrue({"Attach", "Feature"}.issubset(names))
        self.assertTrue(
            all(envelope.instrumentation_key == "4321abcd-5678-4efa-8abc-1234567890ab" for envelope in envelopes)
        )
        self.assertEqual(manager._exporter._exporter._endpoint, "https://custom.example")
        self.assertEqual(manager.get_current_config().endpoint, exporter._endpoint)

    def test_startup_failure_falls_back_to_effective_endpoint_boundary(self):
        """A failed first fetch uses the built-in destination for the exporter's current endpoint.

        An endpoint updated while waiting (here EU) selects the EU destination.
        """
        exporter, manager, config_manager, timer, track = self._create_pending_exporter()
        exporter._endpoint = "https://westeurope-5.in.applicationinsights.azure.com"
        exporter._region = "westeurope"
        with mock.patch(
            "azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request",
            return_value=OneSettingsResponse(has_exception=True),
        ):
            config_manager.get_configuration_and_refresh_interval()
        self.assertTrue(manager.is_initialized())
        self.assertEqual(manager.get_current_config().connection_string, _DEFAULT_EU_STATS_CONNECTION_STRING)
        timer.call_args.args[1]()
        track.assert_called_once()

    def test_startup_disable_prevents_setup_and_can_be_reenabled(self):
        """When OneSettings disables SDKStats at startup, nothing is set up or exported.

        A later enable starts SDKStats without restarting the app.
        """
        exporter, manager, config_manager, timer, track = self._create_pending_exporter()
        with mock.patch(
            "azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request",
            return_value=OneSettingsResponse(settings={"FEATURE_SDK_STATS": json.dumps({"default": "disabled"})}),
        ):
            config_manager.get_configuration_and_refresh_interval()
        self.assertFalse(manager.is_initialized())
        timer.assert_not_called()
        track.assert_not_called()
        self.assertIsNotNone(exporter)
        config_manager._notify_callbacks({"FEATURE_SDK_STATS": json.dumps({"default": "enabled"})})
        self.assertTrue(manager.is_initialized())

    def test_startup_disable_pauses_request_counting_until_reenabled(self):
        """A OneSettings disable before SDKStats starts pauses request counting; a later enable resumes it.

        Requests sent while SDKStats is disabled are not counted, so they are not exported after re-enabling.
        """
        for patcher in (mock.patch.dict(_STATSBEAT_STATE), mock.patch.dict(_REQUESTS_MAP, clear=True)):
            patcher.start()
            self.addCleanup(patcher.stop)
        exporter, manager, config_manager, timer, track = self._create_pending_exporter()
        self.assertTrue(exporter._should_collect_stats())
        with mock.patch(
            "azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request",
            return_value=OneSettingsResponse(settings={"FEATURE_SDK_STATS": json.dumps({"default": "disabled"})}),
        ):
            config_manager.get_configuration_and_refresh_interval()
        self.assertFalse(manager.is_initialized())
        self.assertTrue(_STATSBEAT_STATE["SHUTDOWN"])
        self.assertFalse(exporter._should_collect_stats())
        exporter._transmit([TelemetryItem(name="Test", time=datetime.now())])
        self.assertNotIn("count", _REQUESTS_MAP)

        config_manager._notify_callbacks({"FEATURE_SDK_STATS": json.dumps({"default": "enabled"})})
        self.assertTrue(manager.is_initialized())
        self.assertFalse(_STATSBEAT_STATE["SHUTDOWN"])
        self.assertTrue(exporter._should_collect_stats())
        exporter._transmit([TelemetryItem(name="Test", time=datetime.now())])
        self.assertEqual(_REQUESTS_MAP["count"], 1)

    def test_startup_settings_without_sdkstats_feature_keep_sdkstats_off(self):
        """OneSettings settings that do not enable FEATURE_SDK_STATS keep SDKStats off at startup.

        Only empty settings, from a failed or unusable first fetch, fall back to the built-in destination.
        """
        connection_string = (
            "InstrumentationKey=4321abcd-5678-4efa-8abc-1234567890ab;IngestionEndpoint=https://custom.example"
        )
        for feature in (None, "not-json"):
            with self.subTest(feature=feature):
                exporter, manager, config_manager, timer, track = self._create_pending_exporter()
                settings = {"DEFAULT_STATS_CONNECTION_STRING": connection_string}
                if feature is not None:
                    settings["FEATURE_SDK_STATS"] = feature
                with mock.patch(
                    "azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request",
                    return_value=OneSettingsResponse(settings=settings),
                ):
                    config_manager.get_configuration_and_refresh_interval()
                self.assertFalse(manager.is_initialized())
                timer.assert_not_called()
                track.assert_not_called()
                self.assertIsNotNone(exporter)
                # Reset the shared configuration manager so the next case waits for its own first fetch.
                config_manager.shutdown()

    def test_late_exporter_reuses_completed_config_without_default_setup(self):
        """An exporter created after the first fetch reuses its result without another request.

        It never starts with the built-in destination first.
        """
        exporter, manager, config_manager, timer, track = self._create_pending_exporter()
        config_manager.get_configuration_and_refresh_interval = mock.Mock()
        connection_string = (
            "InstrumentationKey=4321abcd-5678-4efa-8abc-1234567890ab;IngestionEndpoint=https://custom.example"
        )
        with mock.patch(
            "azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request",
            return_value=OneSettingsResponse(
                settings={
                    "FEATURE_SDK_STATS": json.dumps({"default": "enabled"}),
                    "DEFAULT_STATS_CONNECTION_STRING": connection_string,
                }
            ),
        ):
            _ConfigurationManager.get_configuration_and_refresh_interval(config_manager)
        with mock.patch(
            "azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.get_configuration_manager",
            return_value=config_manager,
        ):
            _statsbeat.collect_statsbeat_metrics(exporter)
        self.assertEqual(manager.get_current_config().connection_string, connection_string)
        timer.assert_called_once()
        track.assert_not_called()
        config_manager.get_configuration_and_refresh_interval.assert_not_called()

    def _accept_redirect(self, exporter, track):
        """Make one customer export that ingestion redirects to West Europe, where it then succeeds.

        :param exporter: Customer exporter that accepts the redirect.
        :type exporter: BaseExporter
        :param track: Active mock of the ingestion client's track method.
        :type track: mock.Mock
        """
        response = HttpResponse(None, None)
        response.status_code = 308
        response.headers = {"location": _EU_ENDPOINT + "/v2.1/track"}
        track.side_effect = [
            HttpResponseError(response=response),
            TrackResponse(items_received=1, items_accepted=1, errors=[]),
        ]
        self.assertEqual(exporter._transmit([TelemetryItem(name="Test", time=datetime.now())]), ExportResult.SUCCESS)
        track.side_effect = None
        track.reset_mock()
        self.assertEqual(exporter._endpoint, _EU_ENDPOINT)

    def _assert_redirect_while_waiting_sets_start_route(self, onesettings_response, expected_connection_string):
        """Check SDKStats starts on a redirect that a second exporter accepted while SDKStats was waiting.

        :param onesettings_response: Response returned by the first OneSettings request.
        :type onesettings_response: OneSettingsResponse
        :param expected_connection_string: SDKStats destination expected for the redirected endpoint.
        :type expected_connection_string: str
        """
        requests = mock.patch.dict(_REQUESTS_MAP, clear=True)
        requests.start()
        self.addCleanup(requests.stop)
        # first_exporter registers first, so its callback runs first and it is never redirected.
        first_exporter, manager, config_manager, _, _ = self._create_pending_exporter()
        second_exporter, _, _, timer, track = self._create_pending_exporter()
        self._accept_redirect(second_exporter, track)
        self.assertFalse(manager.is_initialized())

        with mock.patch(
            "azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request",
            return_value=onesettings_response,
        ):
            config_manager.get_configuration_and_refresh_interval()
        self.assertNotEqual(first_exporter._endpoint, _EU_ENDPOINT)
        config = manager.get_current_config()
        self.assertEqual(config.endpoint, _EU_ENDPOINT)
        self.assertEqual(config.region, "westeurope")
        self.assertEqual(config.connection_string, expected_connection_string)
        timer.call_args.args[1]()
        envelopes = track.call_args.args[0]
        expected_key = ConnectionStringParser(expected_connection_string).instrumentation_key
        self.assertTrue(all(envelope.instrumentation_key == expected_key for envelope in envelopes))

    def test_redirect_while_waiting_sets_configured_start_route(self):
        """A redirect seen by only one exporter during the OneSettings wait selects the EU destination.

        The other exporter's callback runs first and still points at the pre-redirect endpoint.
        """
        self._assert_redirect_while_waiting_sets_start_route(
            OneSettingsResponse(settings=_EU_ROUTING_SETTINGS), _EU_ROUTING_SETTINGS["EU_STATS_CONNECTION_STRING"]
        )

    def test_redirect_while_waiting_sets_fallback_start_route(self):
        """A redirect seen during the OneSettings wait selects the built-in EU destination if the fetch fails."""
        self._assert_redirect_while_waiting_sets_start_route(
            OneSettingsResponse(has_exception=True), _DEFAULT_EU_STATS_CONNECTION_STRING
        )

    def test_redirect_while_disabled_sets_route_after_reenable(self):
        """A redirect accepted while OneSettings has SDKStats disabled is used when it is re-enabled.

        Without it, SDKStats would restart on its pre-redirect destination, and the redirected exporter
        would never redirect again to correct it.
        """
        requests = mock.patch.dict(_REQUESTS_MAP, clear=True)
        requests.start()
        self.addCleanup(requests.stop)
        exporter, manager, config_manager, _, track = self._create_pending_exporter()
        with mock.patch(
            "azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request",
            return_value=OneSettingsResponse(settings=_EU_ROUTING_SETTINGS),
        ):
            config_manager.get_configuration_and_refresh_interval()
        self.assertEqual(
            manager.get_current_config().connection_string, _EU_ROUTING_SETTINGS["DEFAULT_STATS_CONNECTION_STRING"]
        )
        config_manager._notify_callbacks(
            dict(_EU_ROUTING_SETTINGS, FEATURE_SDK_STATS=json.dumps({"default": "disabled"}))
        )
        self.assertFalse(manager.is_initialized())

        self._accept_redirect(exporter, track)
        config_manager._notify_callbacks(_EU_ROUTING_SETTINGS)
        self.assertTrue(manager.is_initialized())
        config = manager.get_current_config()
        self.assertEqual(config.endpoint, _EU_ENDPOINT)
        self.assertEqual(config.connection_string, _EU_ROUTING_SETTINGS["EU_STATS_CONNECTION_STRING"])
        self.assertEqual(manager._exporter._exporter._endpoint, "https://eu.example")

    def _assert_invalid_key_while_waiting_keeps_sdkstats_off(self, onesettings_response):
        """Reject a customer export with 400 before OneSettings answers, then check SDKStats never starts.

        :param onesettings_response: Response returned by the first OneSettings request.
        :type onesettings_response: OneSettingsResponse
        """
        # Restore the shared SDKStats state flags after the test so the permanent shutdown cannot leak.
        state = mock.patch.dict(_STATSBEAT_STATE)
        state.start()
        self.addCleanup(state.stop)
        # Customer SDKStats is a separate process-wide manager that the same 400 shuts down; keep it out
        # of this test so later tests do not inherit a shut-down customer SDKStats manager.
        customer_shutdown = mock.patch(
            "azure.monitor.opentelemetry.exporter.statsbeat.customer.shutdown_customer_sdkstats_metrics"
        )
        customer_shutdown.start()
        self.addCleanup(customer_shutdown.stop)
        exporter, manager, config_manager, timer, track = self._create_pending_exporter()
        self.assertTrue(exporter._should_collect_stats())

        # 400 means invalid telemetry or instrumentation key; SDKStats has not started yet.
        response = HttpResponse(None, None)
        response.status_code = 400
        track.side_effect = HttpResponseError(response=response)
        exporter._transmit([TelemetryItem(name="Test", time=datetime.now())])
        track.side_effect = None
        track.reset_mock()
        self.assertTrue(_STATSBEAT_STATE["SHUTDOWN"])
        self.assertFalse(exporter._should_collect_stats())

        with mock.patch(
            "azure.monitor.opentelemetry.exporter._configuration.make_onesettings_request",
            return_value=onesettings_response,
        ):
            config_manager.get_configuration_and_refresh_interval()
        self.assertFalse(manager.is_initialized())

        # A later OneSettings change that enables SDKStats must not undo the permanent shutdown.
        config_manager._notify_callbacks({"FEATURE_SDK_STATS": json.dumps({"default": "enabled"})})
        self.assertFalse(manager.is_initialized())
        timer.assert_not_called()
        track.assert_not_called()

    def test_invalid_customer_key_while_waiting_blocks_configured_start(self):
        """A 400 during the OneSettings wait keeps SDKStats off when OneSettings then answers."""
        self._assert_invalid_key_while_waiting_keeps_sdkstats_off(
            OneSettingsResponse(settings={"FEATURE_SDK_STATS": json.dumps({"default": "enabled"})})
        )

    def test_invalid_customer_key_while_waiting_blocks_fallback_start(self):
        """A 400 during the OneSettings wait keeps SDKStats off when the request then fails."""
        self._assert_invalid_key_while_waiting_keeps_sdkstats_off(OneSettingsResponse(has_exception=True))

    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager._StatsbeatMetrics")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager.MeterProvider")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager._StatsbeatMetricReader")
    @mock.patch("azure.monitor.opentelemetry.exporter.AzureMonitorMetricExporter")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager.threading.Timer")
    def test_collect_statsbeat_metrics(
        self, mock_timer_class, mock_exporter, mock_reader, mock_meter_provider, mock_statsbeat_metrics
    ):
        """Test that collect_statsbeat_metrics properly initializes statsbeat collection."""
        # Arrange
        exporter = mock.Mock()
        exporter._endpoint = "https://westus-1.in.applicationinsights.azure.com/"
        exporter._instrumentation_key = "1aa11111-bbbb-1ccc-8ddd-eeeeffff3334"
        exporter._disable_offline_storage = False
        exporter._credential = None
        exporter._distro_version = ""

        # Set up mock returns
        mock_exporter_instance = mock.Mock()
        mock_exporter.return_value = mock_exporter_instance

        mock_reader_instance = mock.Mock()
        mock_reader.return_value = mock_reader_instance

        mock_meter_provider_instance = mock.Mock()
        mock_meter_provider.return_value = mock_meter_provider_instance
        flush_mock = mock.Mock()
        mock_meter_provider_instance.force_flush = flush_mock

        mock_timer = mock.Mock()
        mock_timer_class.return_value = mock_timer

        mock_statsbeat_metrics_instance = mock.Mock()
        mock_statsbeat_metrics.return_value = mock_statsbeat_metrics_instance

        manager = StatsbeatManager()
        self.assertFalse(manager._initialized)

        # Act
        _statsbeat.collect_statsbeat_metrics(exporter)

        # Simulate warmup timer callback execution.
        timer_callback = mock_timer_class.call_args[0][1]
        timer_callback()

        # Assert - verify manager is initialized
        self.assertTrue(manager._initialized)
        self.assertEqual(manager._metrics, mock_statsbeat_metrics_instance)
        self.assertEqual(manager._meter_provider, mock_meter_provider_instance)
        self.assertIsInstance(manager._config, StatsbeatConfig)

        # Verify configuration was created correctly from exporter
        config = manager._config
        self.assertEqual(config.endpoint, exporter._endpoint)
        self.assertEqual(config.instrumentation_key, exporter._instrumentation_key)
        self.assertEqual(config.disable_offline_storage, exporter._disable_offline_storage)
        self.assertEqual(config.credential, exporter._credential)
        self.assertEqual(config.distro_version, exporter._distro_version)

        # Verify statsbeat metrics creation
        _metrics = manager._metrics
        mock_statsbeat_metrics.assert_called_once_with(
            mock_meter_provider_instance,
            exporter._instrumentation_key,
            exporter._endpoint,
            exporter._disable_offline_storage,
            2,
            False,
            exporter._distro_version,
        )

        # Verify initialization methods were called
        flush_mock.assert_called_once()
        mock_statsbeat_metrics_instance.init_non_initial_metrics.assert_called_once()

    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.get_configuration_manager")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.get_statsbeat_manager")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager.MeterProvider")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager._StatsbeatMetricReader")
    @mock.patch("azure.monitor.opentelemetry.exporter.AzureMonitorMetricExporter")
    def test_collect_statsbeat_metrics_registers_configuration_callback(
        self, mock_exporter, mock_reader, mock_meter_provider, mock_get_manager, mock_get_configuration_manager
    ):
        """Register a deferred callback without creating a Statsbeat exporter."""
        # Arrange
        exporter = mock.Mock()
        exporter._endpoint = "https://westus-1.in.applicationinsights.azure.com/"
        exporter._instrumentation_key = "1aa11111-bbbb-1ccc-8ddd-eeeeffff3334"
        exporter._disable_offline_storage = False
        exporter._credential = None
        exporter._distro_version = ""

        # Set up mock returns
        mock_exporter_instance = mock.Mock()
        mock_exporter.return_value = mock_exporter_instance

        mock_reader_instance = mock.Mock()
        mock_reader.return_value = mock_reader_instance

        mock_meter_provider_instance = mock.Mock()
        mock_meter_provider.return_value = mock_meter_provider_instance
        flush_mock = mock.Mock()
        mock_meter_provider_instance.force_flush = flush_mock

        manager = mock.Mock()
        manager.initialize.return_value = True
        manager.get_current_config.return_value = None
        mock_get_manager.return_value = manager

        mock_config_manager_instance = mock.Mock()
        mock_get_configuration_manager.return_value = mock_config_manager_instance

        # Act
        _statsbeat.collect_statsbeat_metrics(exporter)

        manager.initialize.assert_not_called()

        # Verify that the configuration manager callback was registered
        mock_config_manager_instance.register_callback.assert_called_once()

        self.assertTrue(mock_config_manager_instance.register_callback.call_args.kwargs["wait_for_initial_fetch"])
        registered_callback = mock_config_manager_instance.register_callback.call_args[0][0]
        self.assertEqual(registered_callback, exporter._statsbeat_configuration_callback)

    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.evaluate_feature")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.get_statsbeat_manager")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.StatsbeatConfig")
    def test_get_statsbeat_configuration_callback_successful_update(
        self, mock_statsbeat_config_cls, mock_get_manager, mock_evaluate_feature
    ):
        """Test that configuration callback successfully updates configuration when statsbeat is initialized."""
        # Arrange
        mock_manager_instance = mock.Mock()
        mock_get_manager.return_value = mock_manager_instance

        # Create mock current config
        current_config = mock.Mock()
        mock_manager_instance.get_current_config.return_value = current_config

        # Create mock updated config
        updated_config = mock.Mock()
        mock_statsbeat_config_cls.from_config.return_value = updated_config

        # mock evaluate_feature to return True (indicating SDK stats should be enabled)
        mock_evaluate_feature.return_value = True

        settings = {"disable_offline_storage": "true"}

        # Act
        _statsbeat.get_statsbeat_configuration_callback(settings)

        # Assert
        mock_evaluate_feature.assert_called_once()
        mock_get_manager.assert_called_once()
        mock_manager_instance.get_current_config.assert_called_once()
        mock_statsbeat_config_cls.from_config.assert_called_once_with(current_config, settings)
        mock_manager_instance.initialize.assert_called_once_with(updated_config)
        mock_manager_instance.shutdown.assert_not_called()

    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.evaluate_feature")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.get_statsbeat_manager")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.StatsbeatConfig")
    def test_get_statsbeat_configuration_callback_disable_sdkstats(
        self, mock_statsbeat_config_cls, mock_get_manager, mock_evaluate_feature
    ):
        """Test that configuration callback successfully updates configuration when statsbeat is initialized."""
        # Arrange
        mock_manager_instance = mock.Mock()
        mock_get_manager.return_value = mock_manager_instance

        # Create mock current config
        current_config = mock.Mock()
        mock_manager_instance.get_current_config.return_value = current_config

        # Create mock updated config
        updated_config = mock.Mock()
        mock_statsbeat_config_cls.from_config.return_value = updated_config

        # mock evaluate_feature to return False (indicating SDK stats should be disabled)
        mock_evaluate_feature.return_value = False

        settings = {"disable_offline_storage": "true"}

        # Act
        _statsbeat.get_statsbeat_configuration_callback(settings)

        # Assert
        mock_evaluate_feature.assert_called_once()
        mock_get_manager.assert_called_once()
        mock_manager_instance.get_current_config.assert_not_called()
        mock_statsbeat_config_cls.from_config.assert_not_called()
        mock_manager_instance.initialize.assert_not_called()
        mock_manager_instance.shutdown.assert_called_once()

    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.evaluate_feature")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.get_statsbeat_manager")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.StatsbeatConfig")
    def test_get_statsbeat_configuration_callback_not_initialized(
        self, mock_statsbeat_config_cls, mock_get_manager, mock_evaluate_feature
    ):
        """Test that configuration callback handles case when statsbeat is not initialized."""
        # Arrange
        mock_manager_instance = mock.Mock()
        mock_get_manager.return_value = mock_manager_instance
        mock_manager_instance.get_current_config.return_value = None
        # mock evaluate_feature to return True (indicating SDK stats should be enabled)
        mock_evaluate_feature.return_value = True

        settings = {"disable_offline_storage": "true"}

        # Act
        _statsbeat.get_statsbeat_configuration_callback(settings)

        # Assert
        mock_get_manager.assert_called_once()
        mock_manager_instance.get_current_config.assert_called_once()
        mock_statsbeat_config_cls.from_config.assert_not_called()
        mock_manager_instance.initialize.assert_not_called()

    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.evaluate_feature")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.get_statsbeat_manager")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.StatsbeatConfig")
    def test_get_statsbeat_configuration_callback_no_updated_config(
        self, mock_statsbeat_config_cls, mock_get_manager, mock_evaluate_feature
    ):
        """Test that configuration callback handles case when StatsbeatConfig.from_config returns None."""
        # Arrange
        mock_manager_instance = mock.Mock()
        mock_get_manager.return_value = mock_manager_instance

        # Create mock current config
        current_config = mock.Mock()
        mock_manager_instance.get_current_config.return_value = current_config

        # mock evaluate_feature to return True (indicating SDK stats should be enabled)
        mock_evaluate_feature.return_value = True

        # Mock from_config to return False (indicating no valid update)
        mock_statsbeat_config_cls.from_config.return_value = False

        settings = {"disable_offline_storage": "invalid_value"}

        # Act
        _statsbeat.get_statsbeat_configuration_callback(settings)

        # Assert
        mock_statsbeat_config_cls.from_config.assert_called_once_with(current_config, settings)
        mock_get_manager.assert_called_once()
        mock_manager_instance.initialize.assert_not_called()

    @mock.patch("azure.monitor.opentelemetry.exporter._configuration._ConfigurationManager")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager._StatsbeatMetrics")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager.MeterProvider")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager._StatsbeatMetricReader")
    @mock.patch("azure.monitor.opentelemetry.exporter.AzureMonitorMetricExporter")
    def test_collect_statsbeat_metrics_no_callback_when_init_fails(
        self, mock_exporter, mock_reader, mock_meter_provider, mock_statsbeat_metrics, mock_config_manager_cls
    ):
        """Test that configuration callback is not registered when initialization fails."""
        # Arrange
        exporter = mock.Mock()
        exporter._endpoint = ""  # Invalid endpoint to cause initialization failure
        exporter._instrumentation_key = ""  # Invalid key
        exporter._disable_offline_storage = False
        exporter._credential = None
        exporter._distro_version = ""

        mock_config_manager_instance = mock.Mock()
        mock_config_manager_cls.return_value = mock_config_manager_instance

        manager = StatsbeatManager()
        self.assertFalse(manager._initialized)

        # Act
        _statsbeat.collect_statsbeat_metrics(exporter)

        # Assert - verify manager is still not initialized
        self.assertFalse(manager._initialized)

        # Verify that the configuration manager callback was NOT registered
        mock_config_manager_instance.register_callback.assert_not_called()

    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.get_statsbeat_manager")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager._StatsbeatMetrics")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager.MeterProvider")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager._StatsbeatMetricReader")
    @mock.patch("azure.monitor.opentelemetry.exporter.export.metrics._exporter.AzureMonitorMetricExporter")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager.threading.Timer")
    def test_collect_statsbeat_metrics_exists(
        self,
        mock_timer_class,
        mock_exporter,
        mock_reader,
        mock_meter_provider,
        mock_statsbeat_metrics,
        mock_get_manager,
    ):
        """Test that collect_statsbeat_metrics reuses existing configuration when called multiple times with same config."""  # pylint: disable=line-too-long
        # Arrange
        exporter = mock.Mock()
        exporter._endpoint = "test endpoint"
        exporter._instrumentation_key = "test ikey"
        exporter._disable_offline_storage = False
        exporter._credential = None
        exporter._distro_version = ""

        # Set up mock returns
        mock_exporter_instance = mock.Mock()
        mock_exporter.return_value = mock_exporter_instance

        mock_reader_instance = mock.Mock()
        mock_reader.return_value = mock_reader_instance

        mock_meter_provider_instance = mock.Mock()
        mock_meter_provider.return_value = mock_meter_provider_instance
        flush_mock = mock.Mock()
        mock_meter_provider_instance.force_flush = flush_mock

        mock_timer = mock.Mock()
        mock_timer_class.return_value = mock_timer

        mock_statsbeat_metrics_instance = mock.Mock()
        mock_statsbeat_metrics.return_value = mock_statsbeat_metrics_instance

        manager = StatsbeatManager()
        self.assertFalse(manager._initialized)
        mock_get_manager.return_value = manager

        # Act - Initialize first time
        _statsbeat.collect_statsbeat_metrics(exporter)
        timer_callback = mock_timer_class.call_args[0][1]
        timer_callback()
        first_metrics = manager._metrics
        self.assertTrue(manager._initialized)
        self.assertEqual(first_metrics, mock_statsbeat_metrics_instance)

        # Verify first initialization called the mocks
        self.assertEqual(mock_statsbeat_metrics.call_count, 1)
        self.assertEqual(mock_meter_provider.call_count, 1)

        # Act - Initialize second time with same config
        _statsbeat.collect_statsbeat_metrics(exporter)
        second_metrics = manager._metrics

        # Assert - should reuse existing config since it's the same
        self.assertTrue(manager._initialized)
        self.assertIsNotNone(second_metrics)
        self.assertEqual(first_metrics, second_metrics)

        # Verify mocks were NOT called again since config is the same
        self.assertEqual(mock_statsbeat_metrics.call_count, 1)  # Still only called once
        self.assertEqual(mock_meter_provider.call_count, 1)  # Still only called once

        # Verify only one call to flush (from first initialization)
        flush_mock.assert_called_once()
        mock_statsbeat_metrics_instance.init_non_initial_metrics.assert_called_once()

    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.get_statsbeat_manager")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager.MeterProvider")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager._StatsbeatMetricReader")
    @mock.patch("azure.monitor.opentelemetry.exporter.export.metrics._exporter.AzureMonitorMetricExporter")
    def test_collect_statsbeat_metrics_non_eu(self, mock_exporter, mock_reader, mock_meter_provider, mock_get_manager):
        """Test collect_statsbeat_metrics with non-EU endpoint uses correct connection string."""
        # Arrange
        exporter = mock.Mock()
        exporter._instrumentation_key = "1aa11111-bbbb-1ccc-8ddd-eeeeffff3333"
        exporter._endpoint = "https://westus-0.in.applicationinsights.azure.com/"
        exporter._disable_offline_storage = False
        exporter._credential = None
        exporter._distro_version = ""

        # Set up mock returns
        mock_exporter_instance = mock.Mock()
        mock_exporter.return_value = mock_exporter_instance

        mock_reader_instance = mock.Mock()
        mock_reader.return_value = mock_reader_instance

        mock_meter_provider_instance = mock.Mock()
        mock_meter_provider.return_value = mock_meter_provider_instance
        flush_mock = mock.Mock()
        mock_meter_provider_instance.force_flush = flush_mock

        manager = StatsbeatManager()
        self.assertFalse(manager._initialized)
        mock_get_manager.return_value = manager

        with mock.patch.dict(
            os.environ,
            {
                _APPLICATIONINSIGHTS_STATS_CONNECTION_STRING_ENV_NAME: "",
            },
        ):
            # Act
            _statsbeat.collect_statsbeat_metrics(exporter)

        # Assert
        self.assertTrue(manager._initialized)
        self.assertIsNotNone(manager._metrics)

        # Verify that AzureMonitorMetricExporter was called with the correct connection string
        mock_exporter.assert_called_once()
        call_args = mock_exporter.call_args
        # The connection string should be the non-EU default since the endpoint is non-EU
        expected_connection_string = call_args[1]["connection_string"]
        self.assertIn(_DEFAULT_NON_EU_STATS_CONNECTION_STRING.split(";", maxsplit=1)[0], expected_connection_string)

    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.get_statsbeat_manager")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager.MeterProvider")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager._StatsbeatMetricReader")
    @mock.patch("azure.monitor.opentelemetry.exporter.export.metrics._exporter.AzureMonitorMetricExporter")
    def test_collect_statsbeat_metrics_eu(self, mock_exporter, mock_reader, mock_meter_provider, mock_get_manager):
        """Test collect_statsbeat_metrics with EU endpoint uses correct connection string."""
        # Arrange
        exporter = mock.Mock()
        exporter._instrumentation_key = "1aa11111-bbbb-1ccc-8ddd-eeeeffff3333"
        exporter._endpoint = "https://northeurope-0.in.applicationinsights.azure.com/"
        exporter._disable_offline_storage = False
        exporter._credential = None
        exporter._distro_version = ""

        # Set up mock returns
        mock_exporter_instance = mock.Mock()
        mock_exporter.return_value = mock_exporter_instance

        mock_reader_instance = mock.Mock()
        mock_reader.return_value = mock_reader_instance

        mock_meter_provider_instance = mock.Mock()
        mock_meter_provider.return_value = mock_meter_provider_instance
        flush_mock = mock.Mock()
        mock_meter_provider_instance.force_flush = flush_mock

        manager = StatsbeatManager()
        self.assertFalse(manager._initialized)
        mock_get_manager.return_value = manager

        with mock.patch.dict(
            os.environ,
            {
                _APPLICATIONINSIGHTS_STATS_CONNECTION_STRING_ENV_NAME: "",
            },
        ):
            # Act
            _statsbeat.collect_statsbeat_metrics(exporter)

        # Assert
        self.assertTrue(manager._initialized)
        self.assertIsNotNone(manager._metrics)

        # Verify that AzureMonitorMetricExporter was called with the correct connection string
        mock_exporter.assert_called_once()
        call_args = mock_exporter.call_args
        # The connection string should be the EU default since the endpoint is EU
        expected_connection_string = call_args[1]["connection_string"]
        self.assertIn(_DEFAULT_EU_STATS_CONNECTION_STRING.split(";", maxsplit=1)[0], expected_connection_string)

    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.get_statsbeat_manager")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager.MeterProvider")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager._StatsbeatMetricReader")
    @mock.patch("azure.monitor.opentelemetry.exporter.AzureMonitorMetricExporter")
    def test_collect_statsbeat_metrics_aad(self, mock_exporter, mock_reader, mock_meter_provider, mock_get_manager):
        """Test collect_statsbeat_metrics with AAD credentials."""
        # Arrange
        exporter = mock.Mock()
        TEST_ENDPOINT = "test endpoint"
        TEST_IKEY = "test ikey"
        TEST_CREDENTIAL = "test credential"
        exporter._endpoint = TEST_ENDPOINT
        exporter._instrumentation_key = TEST_IKEY
        exporter._disable_offline_storage = False
        exporter._credential = TEST_CREDENTIAL
        exporter._distro_version = ""
        mp_mock = mock.Mock()
        mock_meter_provider.return_value = mp_mock
        manager = StatsbeatManager()
        self.assertFalse(manager._initialized)
        mock_get_manager.return_value = manager

        # Act
        _statsbeat.collect_statsbeat_metrics(exporter)

        # Assert - Verify _StatsbeatMetrics was called with correct parameters
        self.assertIsNotNone(manager._metrics)
        self.assertEqual(manager._metrics._ikey, TEST_IKEY)
        self.assertTrue(manager._metrics._feature >= _StatsbeatFeature.AAD)

    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.get_statsbeat_manager")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager.MeterProvider")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager._StatsbeatMetricReader")
    @mock.patch("azure.monitor.opentelemetry.exporter.AzureMonitorMetricExporter")
    def test_collect_statsbeat_metrics_no_aad(self, mock_exporter, mock_reader, mock_meter_provider, mock_get_manager):
        """Test collect_statsbeat_metrics without AAD credentials."""
        # Arrange
        exporter = mock.Mock()
        TEST_ENDPOINT = "test endpoint"
        TEST_IKEY = "test ikey"
        TEST_CREDENTIAL = None
        exporter._endpoint = TEST_ENDPOINT
        exporter._instrumentation_key = TEST_IKEY
        exporter._disable_offline_storage = False
        exporter._credential = TEST_CREDENTIAL
        exporter._distro_version = ""
        mp_mock = mock.Mock()
        mock_meter_provider.return_value = mp_mock
        manager = StatsbeatManager()
        self.assertFalse(manager._initialized)
        mock_get_manager.return_value = manager

        # Act
        _statsbeat.collect_statsbeat_metrics(exporter)

        # Assert - Verify _StatsbeatMetrics was called with correct parameters
        self.assertIsNotNone(manager._metrics)
        self.assertEqual(manager._metrics._ikey, TEST_IKEY)
        self.assertTrue(manager._metrics._feature < _StatsbeatFeature.AAD)

    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.get_statsbeat_manager")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager.MeterProvider")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager._StatsbeatMetricReader")
    @mock.patch("azure.monitor.opentelemetry.exporter.AzureMonitorMetricExporter")
    def test_collect_statsbeat_metrics_distro_version(
        self, mock_exporter, mock_reader, mock_meter_provider, mock_get_manager
    ):
        """Test collect_statsbeat_metrics with distribution version."""
        # Arrange
        exporter = mock.Mock()
        TEST_ENDPOINT = "test endpoint"
        TEST_IKEY = "test ikey"
        TEST_CREDENTIAL = None
        exporter._endpoint = TEST_ENDPOINT
        exporter._instrumentation_key = TEST_IKEY
        exporter._disable_offline_storage = False
        exporter._credential = TEST_CREDENTIAL
        exporter._distro_version = "1.0.0"
        mp_mock = mock.Mock()
        mock_meter_provider.return_value = mp_mock
        manager = StatsbeatManager()
        self.assertFalse(manager._initialized)
        mock_get_manager.return_value = manager

        # Act
        _statsbeat.collect_statsbeat_metrics(exporter)

        # Assert - Verify _StatsbeatMetrics was called with correct parameters
        self.assertIsNotNone(manager._metrics)
        self.assertEqual(manager._metrics._ikey, TEST_IKEY)
        self.assertTrue(manager._metrics._feature > _StatsbeatFeature.DISTRO)

    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.get_statsbeat_manager")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager.MeterProvider")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager._StatsbeatMetricReader")
    @mock.patch("azure.monitor.opentelemetry.exporter.AzureMonitorMetricExporter")
    def test_collect_statsbeat_metrics_local_storage(
        self, mock_exporter, mock_reader, mock_meter_provider, mock_get_manager
    ):
        """Test collect_statsbeat_metrics with local storage."""
        # Arrange
        exporter = mock.Mock()
        TEST_ENDPOINT = "test endpoint"
        TEST_IKEY = "test ikey"
        TEST_CREDENTIAL = None
        exporter._endpoint = TEST_ENDPOINT
        exporter._instrumentation_key = TEST_IKEY
        exporter._disable_offline_storage = False
        exporter._credential = TEST_CREDENTIAL
        exporter._distro_version = ""
        mp_mock = mock.Mock()
        mock_meter_provider.return_value = mp_mock
        manager = StatsbeatManager()
        self.assertFalse(manager._initialized)
        mock_get_manager.return_value = manager

        # Act
        _statsbeat.collect_statsbeat_metrics(exporter)

        # Assert - Verify _StatsbeatMetrics was called with correct parameters
        self.assertIsNotNone(manager._metrics)
        self.assertEqual(manager._metrics._ikey, TEST_IKEY)
        self.assertTrue(manager._metrics._feature >= _StatsbeatFeature.DISK_RETRY)

    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat_metrics._StatsbeatMetrics")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager.MeterProvider")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._manager._StatsbeatMetricReader")
    @mock.patch("azure.monitor.opentelemetry.exporter.AzureMonitorMetricExporter")
    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.get_statsbeat_manager")
    def test_shutdown_statsbeat_metrics(
        self, mock_get_manager, mock_exporter, mock_reader, mock_meter_provider, mock_statsbeat_metrics
    ):
        """Test shutdown_statsbeat_metrics after initialization."""
        # Arrange - First initialize statsbeat
        exporter = mock.Mock()
        exporter._endpoint = "test endpoint"
        exporter._region = "testregion"  # Add missing region
        exporter._instrumentation_key = "test ikey"
        exporter._disable_offline_storage = False
        exporter._credential = None
        exporter._distro_version = ""

        # Set up mock returns
        mock_exporter_instance = mock.Mock()
        mock_exporter.return_value = mock_exporter_instance

        mock_reader_instance = mock.Mock()
        mock_reader.return_value = mock_reader_instance

        mock_meter_provider_instance = mock.Mock()
        mock_meter_provider.return_value = mock_meter_provider_instance
        flush_mock = mock.Mock()
        shutdown_mock = mock.Mock(return_value=True)
        mock_meter_provider_instance.force_flush = flush_mock
        mock_meter_provider_instance.shutdown = shutdown_mock

        mock_statsbeat_metrics_instance = mock.Mock()
        mock_statsbeat_metrics.return_value = mock_statsbeat_metrics_instance

        # Create a real manager instance for initialization
        manager = StatsbeatManager()

        # Mock get_statsbeat_manager to return our initialized manager
        mock_get_manager.return_value = manager

        # Act - Initialize first
        _statsbeat.collect_statsbeat_metrics(exporter)
        self.assertTrue(manager.is_initialized())
        self.assertFalse(_STATSBEAT_STATE["SHUTDOWN"])

        # Act - Test shutdown
        result = _statsbeat.shutdown_statsbeat_metrics()

        # Assert
        self.assertTrue(result)
        self.assertFalse(manager.is_initialized())
        self.assertTrue(_STATSBEAT_STATE["SHUTDOWN"])
        assert mock_get_manager.call_count == 2

    @mock.patch("azure.monitor.opentelemetry.exporter.statsbeat._statsbeat.get_statsbeat_manager")
    def test_shutdown_statsbeat_metrics_not_initialized(self, mock_get_manager):
        """Test shutdown when statsbeat is not initialized."""
        # Arrange
        manager = StatsbeatManager()
        self.assertFalse(manager.is_initialized())

        # Mock get_statsbeat_manager to return our uninitialized manager
        mock_get_manager.return_value = manager

        # Act - Test shutdown when not initialized
        result = _statsbeat.shutdown_statsbeat_metrics()

        # Assert
        self.assertFalse(result)  # Should return False when not initialized
        # Request counting is paused even though nothing was running.
        self.assertTrue(_STATSBEAT_STATE["SHUTDOWN"])
        self.assertFalse(manager.is_initialized())
        mock_get_manager.assert_called_once()


# cSpell:enable
