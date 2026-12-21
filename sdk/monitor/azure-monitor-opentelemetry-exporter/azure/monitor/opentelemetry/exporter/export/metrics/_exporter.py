# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
import logging
import os

from typing import Dict, List, Optional, Union, Any

from opentelemetry.environment_variables import OTEL_METRICS_EXPORTER
from opentelemetry.util.types import Attributes
from opentelemetry.sdk.environment_variables import OTEL_EXPORTER_OTLP_METRICS_ENDPOINT
from opentelemetry.sdk.metrics import (
    Counter,
    Histogram,
    ObservableCounter,
    ObservableGauge,
    ObservableUpDownCounter,
    UpDownCounter,
)
from opentelemetry.sdk.metrics.export import (
    AggregationTemporality,
    DataPointT,
    ExponentialHistogramDataPoint,
    HistogramDataPoint,
    MetricExporter,
    MetricExportResult,
    MetricsData as OTMetricsData,
    NumberDataPoint,
)
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.util.instrumentation import InstrumentationScope
from opentelemetry.semconv.attributes.http_attributes import HTTP_RESPONSE_STATUS_CODE
from opentelemetry.semconv._incubating.attributes.user_agent_attributes import USER_AGENT_SYNTHETIC_TYPE
from opentelemetry.semconv.metrics.http_metrics import (
    HTTP_CLIENT_REQUEST_DURATION,
    HTTP_SERVER_REQUEST_DURATION,
)

from azure.monitor.opentelemetry.exporter._constants import (
    _APPLICATIONINSIGHTS_METRICS_TO_LOGANALYTICS_ENABLED,
    _APPLICATIONINSIGHTS_METRIC_NAMESPACE_OPT_IN,
    _AUTOCOLLECTED_INSTRUMENT_NAMES,
    _EXPORTER_DOMAIN_SCHEMA_VERSION,
    _CUSTOMER_SDKSTATS_METRIC_NAME_MAPPINGS,
    _METRIC_ENVELOPE_NAME,
    _MULTI_ENDPOINT_ROUTING_ATTRIBUTES,
    _STATSBEAT_METRIC_NAME_MAPPINGS,
)
from azure.monitor.opentelemetry.exporter import _utils
from azure.monitor.opentelemetry.exporter._routing import (
    _get_cloud_role,
    _get_ingestion_endpoint,
    _get_instrumentation_key,
    _is_aad_route,
    _is_valid_route,
)
from azure.monitor.opentelemetry.exporter._generated.exporter.models import (
    ContextTagKeys,
    MetricDataPoint,
    MetricsData,
    MonitorBase,
    TelemetryItem,
)
from azure.monitor.opentelemetry.exporter.export._base import (
    BaseExporter,
    ExportResult,
)
from azure.monitor.opentelemetry.exporter.export.trace import _utils as trace_utils
from azure.monitor.opentelemetry.exporter._performance_counters._constants import (
    _PERFORMANCE_COUNTER_METRIC_NAME_MAPPINGS,
)

_logger = logging.getLogger(__name__)

__all__ = ["AzureMonitorMetricExporter"]


APPLICATION_INSIGHTS_METRIC_TEMPORALITIES = {
    Counter: AggregationTemporality.DELTA,
    Histogram: AggregationTemporality.DELTA,
    ObservableCounter: AggregationTemporality.DELTA,
    ObservableGauge: AggregationTemporality.CUMULATIVE,
    ObservableUpDownCounter: AggregationTemporality.CUMULATIVE,
    UpDownCounter: AggregationTemporality.CUMULATIVE,
}


class AzureMonitorMetricExporter(BaseExporter, MetricExporter):
    """Azure Monitor Metric exporter for OpenTelemetry."""

    def __init__(self, **kwargs: Any) -> None:
        self._is_sdkstats = kwargs.get("is_sdkstats", False)
        self._is_customer_sdkstats = kwargs.get("is_customer_sdkstats", False)
        self._metrics_to_log_analytics = self._determine_metrics_to_log_analytics()
        BaseExporter.__init__(self, **kwargs)
        MetricExporter.__init__(
            self,
            preferred_temporality=APPLICATION_INSIGHTS_METRIC_TEMPORALITIES,  # type: ignore
            preferred_aggregation=kwargs.get("preferred_aggregation"),  # type: ignore
        )

    # pylint: disable=R1702
    def export(
        self,
        metrics_data: OTMetricsData,
        timeout_millis: float = 10_000,
        **kwargs: Any,
    ) -> MetricExportResult:
        """Exports a batch of metric data

        :param metrics_data: OpenTelemetry Metric(s) to export.
        :type metrics_data: Sequence[~opentelemetry.sdk.metrics._internal.point.MetricsData]
        :param timeout_millis: The maximum amount of time to wait for each export. Not currently used.
        :type timeout_millis: float
        :return: The result of the export.
        :rtype: ~opentelemetry.sdk.metrics.export.MetricExportResult
        """
        envelopes = []
        groups: Dict[tuple[str, bool], List[TelemetryItem]] = {}
        if metrics_data is None:
            return MetricExportResult.SUCCESS
        for resource_metric in metrics_data.resource_metrics:
            for scope_metric in resource_metric.scope_metrics:
                for metric in scope_metric.metrics:
                    for point in metric.data.data_points:
                        if point is not None:
                            if self._enable_multi_endpoint_routing and not _is_valid_route(point.attributes):
                                continue
                            envelope = self._point_to_envelope(
                                point,
                                metric.name,
                                resource_metric.resource,
                                scope_metric.scope,
                            )
                            if envelope is not None:
                                if self._enable_multi_endpoint_routing:
                                    key = _get_ingestion_endpoint(point.attributes), _is_aad_route(point.attributes)
                                    groups.setdefault(key, []).append(envelope)
                                else:
                                    envelopes.append(envelope)
        try:
            if self._enable_multi_endpoint_routing:
                result = self._transmit_routed(groups)
            else:
                result = self._transmit(envelopes)
                self._handle_transmit_from_storage(envelopes, result)
            return _get_metric_export_result(result)
        except Exception:  # pylint: disable=broad-except
            if self._enable_multi_endpoint_routing:
                _logger.error(
                    "Multi-endpoint routing: Failed to export routed metrics. Check exporter configuration.",
                )
            else:
                _logger.exception("Exception occurred while exporting the data.")  # pylint: disable=C4769
            return _get_metric_export_result(ExportResult.FAILED_NOT_RETRYABLE)

    def force_flush(
        self,
        timeout_millis: float = 10_000,
    ) -> bool:
        # Ensure that export of any metrics currently received by the exporter are completed as soon as possible.

        return True

    def shutdown(
        self,
        timeout_millis: float = 30_000,
        **kwargs: Any,
    ) -> None:
        """Shuts down the exporter.

        Called when the SDK is shut down.

        :param timeout_millis: The maximum amount of time to wait for shutdown. Not currently used.
        :type timeout_millis: float
        """
        try:
            if self._enable_multi_endpoint_routing:
                self._shutdown_route_exporters()
        finally:
            if self.storage:
                self.storage.close()

    # pylint: disable=protected-access
    def _point_to_envelope(
        self,
        point: DataPointT,
        name: str,
        resource: Optional[Resource] = None,
        scope: Optional[InstrumentationScope] = None,
    ) -> Optional[TelemetryItem]:
        # When Metrics to Log Analytics is disabled, only send Standard metrics and _OTELRESOURCE_
        if not self._metrics_to_log_analytics and name not in _AUTOCOLLECTED_INSTRUMENT_NAMES:
            return None

        # Apply statsbeat metric name mapping if this is a statsbeat exporter
        final_metric_name = name
        if self._is_sdkstats and name in _STATSBEAT_METRIC_NAME_MAPPINGS:
            final_metric_name = _STATSBEAT_METRIC_NAME_MAPPINGS[name]
        # Apply customer sdkstats metric name mapping if this is a customer sdkstats exporter
        if self._is_customer_sdkstats and name in _CUSTOMER_SDKSTATS_METRIC_NAME_MAPPINGS:
            final_metric_name = _CUSTOMER_SDKSTATS_METRIC_NAME_MAPPINGS[name]

        envelope = _convert_point_to_envelope(
            point,
            final_metric_name,
            resource,
            scope,
            increase_truncation_limit=self._is_experimental_feature_enabled("gen_ai_input_output_limit_increase"),
            exclude_routing_attributes=self._enable_multi_endpoint_routing,
        )
        if self._enable_multi_endpoint_routing:
            assert envelope.tags is not None
            envelope.tags[ContextTagKeys.AI_CLOUD_ROLE] = _get_cloud_role(point.attributes)
        # Note that Performance Counters are not counted as "Autocollected standard metrics"
        if name in _AUTOCOLLECTED_INSTRUMENT_NAMES:
            envelope = _handle_std_metric_envelope(envelope, name, point.attributes)  # type: ignore
        if envelope is not None:
            envelope.instrumentation_key = (
                _get_instrumentation_key(point.attributes)
                if self._enable_multi_endpoint_routing
                else self._instrumentation_key
            )
            # Only set SentToAMW on AKS Attach
            if _utils._is_on_aks() and _utils._is_attach_enabled() and not self._is_stats_exporter():
                if OTEL_EXPORTER_OTLP_METRICS_ENDPOINT in os.environ and "otlp" in os.environ.get(
                    OTEL_METRICS_EXPORTER, ""
                ):
                    envelope.data.base_data.properties["_MS.SentToAMW"] = "True"  # type: ignore
                else:
                    envelope.data.base_data.properties["_MS.SentToAMW"] = "False"  # type: ignore

        return envelope

    # pylint: disable=protected-access
    def _determine_metrics_to_log_analytics(self) -> bool:
        """
        Determines whether metrics should be sent to Log Analytics.

        :return: False if metrics should not be sent to Log Analytics, True otherwise.
        :rtype: bool
        """
        # If sdkStats exporter, always send to LA
        if self._is_sdkstats:
            return True
        # Disabling metrics to Log Analytics via env var is currently only specified for AKS Attach scenarios.
        if not _utils._is_on_aks() or not _utils._is_attach_enabled():
            return True
        env_var = os.environ.get(_APPLICATIONINSIGHTS_METRICS_TO_LOGANALYTICS_ENABLED)
        if not env_var:
            return True
        return env_var.lower().strip() != "false"

    # pylint: disable=docstring-keyword-should-match-keyword-only
    @classmethod
    def from_connection_string(cls, conn_str: str, **kwargs: Any) -> "AzureMonitorMetricExporter":
        """
        Create an AzureMonitorMetricExporter from a connection string. This is
        the recommended way of instantiation if a connection string is passed in
        explicitly. If a user wants to use a connection string provided by
        environment variable, the constructor of the exporter can be called
        directly.

        :param str conn_str: The connection string to be used for
            authentication.
        :keyword str api_version: The service API version used. Defaults to
            latest.
        :return: An instance of ~AzureMonitorMetricExporter
        :rtype: ~azure.monitor.opentelemetry.exporter.AzureMonitorMetricExporter
        """
        return cls(connection_string=conn_str, **kwargs)


# pylint: disable=protected-access
def _convert_point_to_envelope(
    point: DataPointT,
    name: str,
    resource: Optional[Resource] = None,
    scope: Optional[InstrumentationScope] = None,
    *,
    increase_truncation_limit: bool = False,
    exclude_routing_attributes: bool = False,
) -> TelemetryItem:
    envelope = _utils._create_telemetry_item(point.time_unix_nano)
    envelope.name = _METRIC_ENVELOPE_NAME
    envelope.tags.update(_utils._populate_part_a_fields(resource))  # type: ignore
    if _utils._is_any_synthetic_source(point.attributes):
        envelope.tags[ContextTagKeys.AI_OPERATION_SYNTHETIC_SOURCE] = "True"  # type: ignore
    namespace = None
    if scope is not None and _is_metric_namespace_opted_in():
        namespace = str(scope.name)[:256]
    value: Union[int, float] = 0
    count = 1
    min_ = None
    max_ = None
    # std_dev = None

    if isinstance(point, NumberDataPoint):
        value = point.value
    elif isinstance(point, (HistogramDataPoint, ExponentialHistogramDataPoint)):
        value = point.sum
        count = int(point.count)
        min_ = point.min
        max_ = point.max

    if name in (HTTP_CLIENT_REQUEST_DURATION, HTTP_SERVER_REQUEST_DURATION):
        # Stable HTTP durations use seconds; Application Insights standard metrics use milliseconds.
        value *= 1000
        min_ = min_ * 1000 if min_ is not None else None
        max_ = max_ * 1000 if max_ is not None else None

    # truncation logic
    properties = _utils._filter_custom_properties(
        point.attributes,
        lambda key, val: not (exclude_routing_attributes and key in _MULTI_ENDPOINT_ROUTING_ATTRIBUTES),
        increase_truncation_limit=increase_truncation_limit,
    )

    # Map OTel-friendly name to Breeze Performance Counter name
    # Note that Performance Counters are not counted as "Autocollected standard metrics"
    if name in _PERFORMANCE_COUNTER_METRIC_NAME_MAPPINGS:
        name = _PERFORMANCE_COUNTER_METRIC_NAME_MAPPINGS.get(name)  # type: ignore

    data_point = MetricDataPoint(
        name=str(name)[:1024],
        namespace=namespace,
        value=value,
        count=count,
        min=min_,
        max=max_,
    )

    data = MetricsData(
        version=_EXPORTER_DOMAIN_SCHEMA_VERSION,
        properties=properties,
        metrics=[data_point],
    )

    envelope.data = MonitorBase(base_data=data, base_type="MetricData")

    return envelope


def _handle_std_metric_envelope(
    envelope: TelemetryItem,
    name: str,
    attributes: Attributes,
) -> Optional[TelemetryItem]:
    properties: Dict[str, str] = {}
    tags = envelope.tags
    if not attributes:
        attributes = {}
    status_code = attributes.get(HTTP_RESPONSE_STATUS_CODE) or attributes.get("http.status_code")
    if status_code:
        try:
            status_code = int(status_code)  # type: ignore
        except ValueError:
            status_code = 0
    else:
        status_code = 0
    if name in (HTTP_CLIENT_REQUEST_DURATION, "http.client.duration"):
        properties["_MS.MetricId"] = "dependencies/duration"
        properties["_MS.IsAutocollected"] = "True"
        properties["Dependency.Type"] = "http"
        properties["Dependency.Success"] = str(_utils._is_status_code_success(status_code))  # type: ignore
        target, _ = trace_utils._get_target_and_path_for_http_dependency(attributes)
        properties["dependency/target"] = target  # type: ignore
        properties["dependency/resultCode"] = str(status_code)
        properties["cloud/roleInstance"] = tags["ai.cloud.roleInstance"]  # type: ignore
        properties["cloud/roleName"] = tags["ai.cloud.role"]  # type: ignore
    elif name in (HTTP_SERVER_REQUEST_DURATION, "http.server.duration"):
        properties["_MS.MetricId"] = "requests/duration"
        properties["_MS.IsAutocollected"] = "True"
        properties["request/resultCode"] = str(status_code)
        if attributes.get(USER_AGENT_SYNTHETIC_TYPE):
            properties["operation/synthetic"] = "True"
        properties["cloud/roleInstance"] = tags["ai.cloud.roleInstance"]  # type: ignore
        properties["cloud/roleName"] = tags["ai.cloud.role"]  # type: ignore
        properties["Request.Success"] = str(_utils._is_status_code_success(status_code))  # type: ignore
    else:
        # Any other autocollected metrics are not supported yet for standard metrics
        # We ignore these envelopes in these cases
        return None

    # TODO: rpc, database, messaging

    envelope.data.base_data.properties = properties  # type: ignore

    return envelope


def _is_metric_namespace_opted_in() -> bool:
    return os.environ.get(_APPLICATIONINSIGHTS_METRIC_NAMESPACE_OPT_IN, "False").lower() == "true"


def _get_metric_export_result(result: ExportResult) -> MetricExportResult:
    if result == ExportResult.SUCCESS:
        return MetricExportResult.SUCCESS
    return MetricExportResult.FAILURE
