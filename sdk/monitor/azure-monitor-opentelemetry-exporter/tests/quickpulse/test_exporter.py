# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import unittest
from unittest import mock

from opentelemetry.sdk.metrics.export import (
    AggregationTemporality,
    Metric,
    MetricExportResult,
    MetricsData as OTMetricsData,
    NumberDataPoint,
    ResourceMetrics,
    ScopeMetrics,
    Sum,
)
from opentelemetry.sdk.util.instrumentation import InstrumentationScope
from opentelemetry.sdk.resources import Resource
from opentelemetry.semconv.attributes.service_attributes import SERVICE_INSTANCE_ID, SERVICE_NAME
from azure.core.exceptions import HttpResponseError
from azure.monitor.opentelemetry.exporter._quickpulse._generated.livemetrics.models import (
    MonitoringDataPoint,
)
from azure.monitor.opentelemetry.exporter._quickpulse._exporter import (
    _POST_INTERVAL_SECONDS,
    _QuickpulseExporter,
    _QuickpulseMetricReader,
    _Response,
    _UnsuccessfulQuickPulsePostError,
)
from azure.monitor.opentelemetry.exporter._quickpulse._state import (
    _get_global_quickpulse_state,
    _get_quickpulse_etag,
    _set_global_quickpulse_state,
    _set_quickpulse_etag,
    _QuickpulseState,
)


def throw(exc_type, *args, **kwargs):
    def func(*_args, **_kwargs):
        raise exc_type(*args, **kwargs)

    return func


class TestQuickpulse(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _set_global_quickpulse_state(_QuickpulseState.PING_SHORT)
        cls._resource = Resource.create(
            {
                SERVICE_INSTANCE_ID: "test_instance",
                SERVICE_NAME: "test_service",
            }
        )
        cls._metrics_data = OTMetricsData(
            resource_metrics=ResourceMetrics(
                resource=cls._resource,
                scope_metrics=ScopeMetrics(
                    scope=InstrumentationScope("test_scope"),
                    metrics=[
                        Metric(
                            name="azureMonitor.memoryCommittedBytes",
                            description="test_desc",
                            unit="test_unit",
                            data=Sum(
                                data_points=[
                                    NumberDataPoint(
                                        attributes={},
                                        start_time_unix_nano=0,
                                        time_unix_nano=0,
                                        value=5,
                                    )
                                ],
                                aggregation_temporality=AggregationTemporality.DELTA,
                                is_monotonic=True,
                            ),
                        )
                    ],
                    schema_url="test_url",
                ),
                schema_url="test_url",
            )
        )
        cls._data_point = MonitoringDataPoint(
            version="test_version",
            invariant_version=1,
            instance="test_instance",
            role_name="test_role_name",
            machine_name="test_machine_name",
            stream_id="test_stream_id",
            is_web_app=False,
            performance_collection_supported=True,
        )
        cls._exporter = _QuickpulseExporter(
            connection_string=(
                "InstrumentationKey=4321abcd-5678-4efa-8abc-1234567890ac;"
                "LiveEndpoint=https://eastus.livediagnostics.monitor.azure.com/"
            )
        )
        cls._reader = _QuickpulseMetricReader(
            cls._exporter,
            cls._data_point,
        )

    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter.LiveMetricsClient")
    def test_init(self, client_mock):
        exporter = _QuickpulseExporter(
            connection_string=(
                "InstrumentationKey=4321abcd-5678-4efa-8abc-1234567890ab;"
                "LiveEndpoint=https://eastus.livediagnostics.monitor.azure.com/"
            )
        )
        self.assertEqual(exporter._live_endpoint, "https://eastus.livediagnostics.monitor.azure.com/")
        self.assertEqual(exporter._instrumentation_key, "4321abcd-5678-4efa-8abc-1234567890ab")
        self.assertIs(exporter._client, client_mock.return_value)
        client_mock.assert_called_once()
        call_kwargs = client_mock.call_args
        self.assertEqual(
            call_kwargs.kwargs["endpoint"],
            "https://eastus.livediagnostics.monitor.azure.com/",
        )

    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter.LiveMetricsClient")
    def test_init_credential_single_auth_policy(self, client_mock):
        """Ensure only one BearerTokenCredentialPolicy exists when credential is provided.

        Regression test for #46013: the TypeSpec-generated LiveMetricsClientConfiguration
        auto-creates an auth policy, which was previously duplicated alongside _get_auth_policy().
        """
        from azure.core.pipeline.policies import BearerTokenCredentialPolicy

        class _FakeCredential:
            def get_token(self, *scopes, **kwargs):  # pylint: disable=unused-argument
                return mock.MagicMock(token="fake", expires_on=9999999999)

        credential = _FakeCredential()
        exporter = _QuickpulseExporter(
            connection_string=(
                "InstrumentationKey=4321abcd-5678-4efa-8abc-1234567890ab;"
                "LiveEndpoint=https://eastus.livediagnostics.monitor.azure.com/"
            ),
            credential=credential,
        )
        client_mock.assert_called_once()
        policies = client_mock.call_args.kwargs["policies"]
        bearer_policies = [p for p in policies if isinstance(p, BearerTokenCredentialPolicy)]
        self.assertEqual(
            len(bearer_policies),
            1,
            "Expected exactly one BearerTokenCredentialPolicy in the pipeline",
        )
        self.assertEqual(
            bearer_policies[0]._scopes,
            ("https://monitor.azure.com//.default",),
            "Auth policy scope must use double-slash format",
        )

    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter.LiveMetricsClient")
    @mock.patch("azure.monitor.opentelemetry.exporter.export._base.ManagedIdentityCredential")
    def test_init_credential_from_auth_string_env_var(self, cred_mock, client_mock):
        """Live Metrics resolves AAD credential from APPLICATIONINSIGHTS_AUTHENTICATION_STRING."""
        with mock.patch.dict(
            "os.environ",
            {"APPLICATIONINSIGHTS_AUTHENTICATION_STRING": "Authorization=AAD;ClientId=test-client-id"},
        ):
            exporter = _QuickpulseExporter(
                connection_string=(
                    "InstrumentationKey=4321abcd-5678-4efa-8abc-1234567890ab;"
                    "LiveEndpoint=https://eastus.livediagnostics.monitor.azure.com/"
                )
            )
        cred_mock.assert_called_once_with(client_id="test-client-id")
        self.assertIs(exporter._credential, cred_mock.return_value)
        self.assertIs(client_mock.call_args.kwargs["credential"], cred_mock.return_value)

    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter.LiveMetricsClient")
    def test_init_credential_kwarg_takes_precedence_over_env_var(self, client_mock):
        """An explicit credential kwarg wins over the env-var convention."""

        class _FakeCredential:
            def get_token(self, *scopes, **kwargs):  # pylint: disable=unused-argument
                return mock.MagicMock(token="fake", expires_on=9999999999)

        credential = _FakeCredential()
        with mock.patch.dict(
            "os.environ",
            {"APPLICATIONINSIGHTS_AUTHENTICATION_STRING": "Authorization=AAD;ClientId=test-client-id"},
        ):
            exporter = _QuickpulseExporter(
                connection_string=(
                    "InstrumentationKey=4321abcd-5678-4efa-8abc-1234567890ab;"
                    "LiveEndpoint=https://eastus.livediagnostics.monitor.azure.com/"
                ),
                credential=credential,
            )
        self.assertIs(exporter._credential, credential)

    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter.LiveMetricsClient")
    def test_init_credential_none_without_kwarg_or_env_var(self, client_mock):
        """Without a credential kwarg or the auth-string env var, credential stays None."""
        with mock.patch.dict("os.environ", {}, clear=True):
            exporter = _QuickpulseExporter(
                connection_string=(
                    "InstrumentationKey=4321abcd-5678-4efa-8abc-1234567890ab;"
                    "LiveEndpoint=https://eastus.livediagnostics.monitor.azure.com/"
                )
            )
        self.assertIsNone(exporter._credential)

    def test_export_missing_data_point(self):
        result = self._exporter.export(OTMetricsData(resource_metrics=[]))
        self.assertEqual(result, MetricExportResult.FAILURE)

    @mock.patch(
        "azure.monitor.opentelemetry.exporter._quickpulse._generated.livemetrics._client.LiveMetricsClient.publish"
    )
    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter._metric_to_quick_pulse_data_points")
    def test_export_subscribed_false(self, convert_mock, post_mock):
        post_response = _Response(
            mock.Mock(),
            None,
            {
                "x-ms-qps-subscribed": "false",
            },
        )
        convert_mock.return_value = [self._data_point]
        post_mock.return_value = post_response
        result = self._exporter.export(self._metrics_data, base_monitoring_data_point=self._data_point)
        self.assertEqual(result, MetricExportResult.FAILURE)

    @mock.patch(
        "azure.monitor.opentelemetry.exporter._quickpulse._generated.livemetrics._client.LiveMetricsClient.publish"
    )
    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter._metric_to_quick_pulse_data_points")
    def test_export_subscribed_none(self, convert_mock, post_mock):
        post_response = None
        convert_mock.return_value = [self._data_point]
        post_mock.return_value = post_response
        result = self._exporter.export(self._metrics_data, base_monitoring_data_point=self._data_point)
        self.assertEqual(result, MetricExportResult.FAILURE)

    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter._metric_to_quick_pulse_data_points")
    def test_export_exception(self, convert_mock):
        convert_mock.return_value = [self._data_point]
        with mock.patch(
            "azure.monitor.opentelemetry.exporter._quickpulse._generated.livemetrics._client.LiveMetricsClient.publish",
            throw(Exception),
        ):  # noqa: E501
            result = self._exporter.export(self._metrics_data, base_monitoring_data_point=self._data_point)
            self.assertEqual(result, MetricExportResult.FAILURE)

    @mock.patch(
        "azure.monitor.opentelemetry.exporter._quickpulse._generated.livemetrics._client.LiveMetricsClient.publish"
    )
    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter._metric_to_quick_pulse_data_points")
    def test_export_subscribed_true(self, convert_mock, post_mock):
        post_response = _Response(
            mock.Mock(),
            None,
            {
                "x-ms-qps-subscribed": "true",
            },
        )
        convert_mock.return_value = [self._data_point]
        post_mock.return_value = post_response
        result = self._exporter.export(self._metrics_data, base_monitoring_data_point=self._data_point)
        self.assertEqual(result, MetricExportResult.SUCCESS)

    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter._update_filter_configuration")
    @mock.patch(
        "azure.monitor.opentelemetry.exporter._quickpulse._generated.livemetrics._client.LiveMetricsClient.publish"
    )
    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter._metric_to_quick_pulse_data_points")
    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter._get_quickpulse_etag")
    def test_export_subscribed_true_etag_changed(self, etag_mock, convert_mock, post_mock, update_filter_mock):
        pipeline_response = mock.Mock()
        config = {"test-config": "test-config-value"}
        pipeline_response.http_response.content = config
        post_response = _Response(
            pipeline_response,
            None,
            {
                "x-ms-qps-subscribed": "true",
                "x-ms-qps-configuration-etag": "new-etag",
            },
        )
        convert_mock.return_value = [self._data_point]
        post_mock.return_value = post_response
        etag_mock.return_value = "old-etag"
        result = self._exporter.export(self._metrics_data, base_monitoring_data_point=self._data_point)
        self.assertEqual(result, MetricExportResult.SUCCESS)
        update_filter_mock.assert_called_once_with("new-etag", config)

    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter._update_filter_configuration")
    @mock.patch(
        "azure.monitor.opentelemetry.exporter._quickpulse._generated.livemetrics._client.LiveMetricsClient.publish"
    )
    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter._metric_to_quick_pulse_data_points")
    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter._get_quickpulse_etag")
    def test_export_subscribed_true_etag_same(self, etag_mock, convert_mock, post_mock, update_filter_mock):
        pipeline_response = mock.Mock()
        config = {"test-config": "test-config-value"}
        pipeline_response.http_response.content = config
        post_response = _Response(
            pipeline_response,
            None,
            {
                "x-ms-qps-subscribed": "true",
                "x-ms-qps-configuration-etag": "old-etag",
            },
        )
        convert_mock.return_value = [self._data_point]
        post_mock.return_value = post_response
        etag_mock.return_value = "old-etag"
        result = self._exporter.export(self._metrics_data, base_monitoring_data_point=self._data_point)
        self.assertEqual(result, MetricExportResult.SUCCESS)
        update_filter_mock.assert_not_called()

    @mock.patch(
        "azure.monitor.opentelemetry.exporter._quickpulse._generated.livemetrics._client.LiveMetricsClient.is_subscribed"  # pylint: disable=line-too-long
    )
    def test_ping(self, ping_mock):
        ping_response = _Response(
            mock.Mock(),
            None,
            {
                "x-ms-qps-subscribed": "false",
            },
        )
        ping_mock.return_value = ping_response
        response = self._exporter._ping(monitoring_data_point=self._data_point)
        self.assertEqual(response, ping_response)

    def test_ping_exception(self):
        with mock.patch(
            "azure.monitor.opentelemetry.exporter._quickpulse._generated.livemetrics._client.LiveMetricsClient.is_subscribed",  # pylint: disable=line-too-long
            throw(HttpResponseError),
        ):  # noqa: E501
            response = self._exporter._ping(monitoring_data_point=self._data_point)
            self.assertIsNone(response)

    @mock.patch(
        "azure.monitor.opentelemetry.exporter._quickpulse._generated.livemetrics._client.LiveMetricsClient.is_subscribed"  # pylint: disable=line-too-long
    )
    def test_ping_etag_response(self, ping_mock):
        ping_response = _Response(
            mock.Mock(),
            None,
            {
                "x-ms-qps-subscribed": "false",
                "x-ms-qps-configuration-etag": "new-etag",
            },
        )
        ping_mock.return_value = ping_response
        response = self._exporter._ping(monitoring_data_point=self._data_point)
        self.assertEqual(response, ping_response)
        self.assertEqual(response._response_headers["x-ms-qps-configuration-etag"], "new-etag")

    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter.PeriodicTask")
    def test_quickpulsereader_init(self, task_mock):
        task_inst_mock = mock.Mock()
        task_mock.return_value = task_inst_mock
        reader = _QuickpulseMetricReader(
            self._exporter,
            self._data_point,
        )
        self.assertEqual(reader._exporter, self._exporter)
        self.assertEqual(_get_global_quickpulse_state(), _QuickpulseState.PING_SHORT)
        self.assertEqual(reader._base_monitoring_data_point, self._data_point)
        self.assertEqual(reader._elapsed_num_seconds, 0)
        self.assertEqual(reader._worker, task_inst_mock)
        task_mock.assert_called_with(
            interval=_POST_INTERVAL_SECONDS,
            function=reader._ticker,
            name="QuickpulseMetricReader",
        )
        self.assertTrue(reader._worker.daemon)
        task_inst_mock.start.assert_called_once()

    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter._QuickpulseExporter._ping")
    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter.PeriodicTask")
    def test_quickpulsereader_ticker_ping_true(self, task_mock, ping_mock):
        task_inst_mock = mock.Mock()
        task_mock.return_value = task_inst_mock
        reader = _QuickpulseMetricReader(
            self._exporter,
            self._data_point,
        )
        _set_global_quickpulse_state(_QuickpulseState.PING_SHORT)
        reader._elapsed_num_seconds = _QuickpulseState.PING_SHORT.value
        ping_mock.return_value = _Response(None, None, {"x-ms-qps-subscribed": "true"})
        reader._ticker()
        ping_mock.assert_called_once_with(
            self._data_point,
        )
        self.assertEqual(_get_global_quickpulse_state(), _QuickpulseState.POST_SHORT)
        self.assertEqual(reader._elapsed_num_seconds, 1)

    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter._QuickpulseExporter._ping")
    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter.PeriodicTask")
    def test_quickpulsereader_ticker_ping_false_backoff(self, task_mock, ping_mock):
        task_inst_mock = mock.Mock()
        task_mock.return_value = task_inst_mock
        reader = _QuickpulseMetricReader(
            self._exporter,
            self._data_point,
        )
        _set_global_quickpulse_state(_QuickpulseState.PING_SHORT)
        reader._elapsed_num_seconds = 60
        ping_mock.return_value = _Response(None, None, {"x-ms-qps-subscribed": "false"})
        reader._ticker()
        ping_mock.assert_called_once_with(
            self._data_point,
        )
        self.assertEqual(_get_global_quickpulse_state(), _QuickpulseState.PING_LONG)
        self.assertEqual(reader._elapsed_num_seconds, _QuickpulseState.PING_LONG.value + 1)
        self.assertEqual(_get_quickpulse_etag(), "")

    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter._QuickpulseExporter._ping")
    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter.PeriodicTask")
    def test_ticker_erroneous_no_response_backoff(self, task_mock, ping_mock):
        _set_global_quickpulse_state(_QuickpulseState.PING_SHORT)
        _set_quickpulse_etag("old-etag")
        task_inst_mock = mock.Mock()
        task_mock.return_value = task_inst_mock
        reader = _QuickpulseMetricReader(
            self._exporter,
            self._data_point,
        )
        reader._elapsed_num_seconds = 60
        ping_mock.return_value = None
        reader._ticker()
        self.assertEqual(_get_global_quickpulse_state(), _QuickpulseState.PING_LONG)
        self.assertEqual(_get_quickpulse_etag(), "")

    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter._QuickpulseMetricReader.collect")
    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter.PeriodicTask")
    def test_ticker_post_state(self, task_mock, collect_mock):
        _set_global_quickpulse_state(_QuickpulseState.POST_SHORT)
        task_inst_mock = mock.Mock()
        task_mock.return_value = task_inst_mock
        reader = _QuickpulseMetricReader(
            self._exporter,
            self._data_point,
        )
        reader._elapsed_num_seconds = 0
        reader._ticker()
        collect_mock.assert_called_once()
        self.assertEqual(_get_global_quickpulse_state(), _QuickpulseState.POST_SHORT)
        self.assertEqual(reader._elapsed_num_seconds, 1)

    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter._QuickpulseMetricReader.collect")
    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter.PeriodicTask")
    def test_ticker_post_unsuccessful_backoff(self, task_mock, _collect_mock):
        _set_global_quickpulse_state(_QuickpulseState.POST_SHORT)
        task_inst_mock = mock.Mock()
        task_mock.return_value = task_inst_mock
        reader = _QuickpulseMetricReader(
            self._exporter,
            self._data_point,
        )
        reader._elapsed_num_seconds = 20
        with mock.patch(
            "azure.monitor.opentelemetry.exporter._quickpulse._exporter._QuickpulseMetricReader.collect",
            throw(_UnsuccessfulQuickPulsePostError),
        ):  # noqa: E501
            reader._ticker()
            self.assertEqual(_get_global_quickpulse_state(), _QuickpulseState.PING_SHORT)
            self.assertEqual(reader._elapsed_num_seconds, 1)

    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter._QuickpulseExporter.export")
    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter.PeriodicTask")
    def test_quickpulsereader_receive_metrics(self, task_mock, export_mock):
        task_inst_mock = mock.Mock()
        task_mock.return_value = task_inst_mock
        reader = _QuickpulseMetricReader(
            self._exporter,
            self._data_point,
        )
        export_mock.return_value = MetricExportResult.SUCCESS
        reader._receive_metrics(
            self._metrics_data,
            20_000,
        )
        export_mock.assert_called_once_with(
            self._metrics_data,
            timeout_millis=20_000,
            base_monitoring_data_point=self._data_point,
        )

    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter._QuickpulseExporter.export")
    @mock.patch("azure.monitor.opentelemetry.exporter._quickpulse._exporter.PeriodicTask")
    def test_quickpulsereader_receive_metrics_exception(self, task_mock, export_mock):
        task_inst_mock = mock.Mock()
        task_mock.return_value = task_inst_mock
        reader = _QuickpulseMetricReader(
            self._exporter,
            self._data_point,
        )
        export_mock.return_value = MetricExportResult.FAILURE
        with self.assertRaises(_UnsuccessfulQuickPulsePostError):
            reader._receive_metrics(
                self._metrics_data,
                20_000,
            )
            export_mock.assert_called_once_with(
                self._metrics_data,
                timeout_millis=20_000,
                base_monitoring_data_point=self._data_point,
                documents=[],
            )
