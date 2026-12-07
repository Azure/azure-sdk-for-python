# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
import logging
import os
import threading
import time
from typing import Callable, Iterable, List, Optional, Any, Dict, TYPE_CHECKING
from urllib.parse import urlparse

from opentelemetry.metrics import CallbackOptions, Observation
from opentelemetry.sdk.metrics import MeterProvider, MetricsTimeoutError
from opentelemetry.sdk.metrics.export import (
    MetricExporter,
    MetricExportResult,
    MetricsData,
    PeriodicExportingMetricReader,
)
from opentelemetry.sdk.resources import Resource

from azure.monitor.opentelemetry.exporter._connection_string_parser import ConnectionStringParser
from azure.monitor.opentelemetry.exporter._configuration._state import get_configuration_manager
from azure.monitor.opentelemetry.exporter._constants import _APPLICATIONINSIGHTS_STATS_CONNECTION_STRING_ENV_NAME
from azure.monitor.opentelemetry.exporter.statsbeat._statsbeat_metrics import _StatsbeatMetrics
from azure.monitor.opentelemetry.exporter.statsbeat._state import (
    is_statsbeat_enabled,
    is_statsbeat_permanently_disabled,
    set_statsbeat_shutdown,  # Add this import
)
from azure.monitor.opentelemetry.exporter.statsbeat._utils import (
    _get_stats_connection_string,
    _get_stats_long_export_interval,
    _get_stats_short_export_interval,
    _get_connection_string_for_region_from_config,
    _get_region_from_endpoint,
)
from azure.monitor.opentelemetry.exporter._utils import Singleton

if TYPE_CHECKING:
    from azure.monitor.opentelemetry.exporter.export.metrics._exporter import AzureMonitorMetricExporter

logger = logging.getLogger(__name__)

_STATSBEAT_INITIAL_EXPORT_WARMUP_SECONDS = 15  # 15 second warmup delay


class _StatsbeatExporter(MetricExporter):
    """Keep the metric reader alive while replacing its destination."""

    def __init__(self, exporter: "AzureMonitorMetricExporter") -> None:
        super().__init__(
            preferred_temporality=exporter._preferred_temporality,  # pylint: disable=protected-access
            preferred_aggregation=exporter._preferred_aggregation,  # pylint: disable=protected-access
        )
        self._exporter = exporter
        self._lock = threading.RLock()
        self._shutdown = False

    def export(self, metrics_data: MetricsData, timeout_millis: float = 10_000, **kwargs: Any) -> MetricExportResult:
        with self._lock:
            if self._shutdown:
                return MetricExportResult.FAILURE
            return self._exporter.export(metrics_data, timeout_millis=timeout_millis, **kwargs)

    def force_flush(self, timeout_millis: float = 10_000) -> bool:
        with self._lock:
            return not self._shutdown and self._exporter.force_flush(timeout_millis)

    def shutdown(self, timeout_millis: float = 30_000, **kwargs: Any) -> None:
        with self._lock:
            if not self._shutdown:
                self._shutdown = True
                try:
                    self._exporter.shutdown(timeout_millis=timeout_millis, **kwargs)
                finally:
                    self._exporter.client.close()

    def update_connection_string(self, config: "StatsbeatConfig") -> None:
        # The caller holds _lock through the corresponding dimension/config update.
        from azure.monitor.opentelemetry.exporter.export.metrics._exporter import AzureMonitorMetricExporter

        replacement = AzureMonitorMetricExporter(
            connection_string=config.connection_string,
            disable_offline_storage=True,
            is_sdkstats=True,
        )
        try:
            self._exporter.shutdown()
            self._exporter.client.close()
        except Exception:
            replacement.shutdown()
            replacement.client.close()
            raise
        self._exporter = replacement


class _StatsbeatMetricReader(PeriodicExportingMetricReader):
    """Keep observable collection and export on the same Statsbeat route."""

    def __init__(self, exporter: _StatsbeatExporter, export_interval_millis: float) -> None:
        self._collection_lock = exporter._lock  # pylint: disable=protected-access
        super().__init__(exporter, export_interval_millis=export_interval_millis)

    # MetricReader.collect is final, so synchronize its periodic and flush entry points.
    def _ticker(self) -> None:
        interval_seconds = self._export_interval_millis / 1000
        while not self._shutdown_event.wait(interval_seconds):
            self._collect_and_export(self._export_timeout_millis)
        self._collect_and_export(self._export_interval_millis)

    def _collect_and_export(self, timeout_millis: float) -> None:
        try:
            with self._collection_lock:
                self.collect(timeout_millis=timeout_millis)
        except MetricsTimeoutError:
            logger.warning("Statsbeat metric collection timed out.", exc_info=True)

    def force_flush(self, timeout_millis: float = 10_000) -> bool:
        with self._collection_lock:
            flushed: bool = super().force_flush(timeout_millis=timeout_millis)
            return flushed


class StatsbeatConfig:
    """Configuration class for Statsbeat metrics collection."""

    def __init__(
        self,
        endpoint: str,
        region: Optional[str],
        instrumentation_key: str,
        disable_offline_storage: bool = False,
        credential: Optional[Any] = None,
        distro_version: Optional[str] = None,
        connection_string: Optional[str] = None,
    ) -> None:
        # Customer specific information
        self.endpoint = endpoint
        self.region = region
        self.instrumentation_key = instrumentation_key

        # features
        # ``disable_offline_storage`` mirrors the user's setting and is used ONLY to report the
        # DISK_RETRY statsbeat feature bit (telemetry about the customer's config). Statsbeat's own
        # exporter never persists to disk, independent of the user (see _do_initialize).
        self.disable_offline_storage = disable_offline_storage
        self.credential = credential
        self.distro_version = distro_version
        self.connection_string: str = ""

        # Use provided connection_string or generate from endpoint
        if connection_string:
            try:
                parser = ConnectionStringParser(connection_string)
                values = parser._parse_connection_string(connection_string)  # pylint: disable=protected-access
                stats_endpoint = urlparse(values.get("ingestionendpoint") or "")
                if (
                    not values.get("instrumentationkey")
                    or stats_endpoint.scheme not in ("http", "https")
                    or not stats_endpoint.hostname
                ):
                    raise ValueError("SDKStats configuration must provide an instrumentation key and endpoint.")
                self.connection_string = connection_string
            except Exception:  # pylint: disable=broad-except
                logger.error("Invalid connection string obtained from config. Reverting to default.")
                self.connection_string = _get_stats_connection_string(endpoint)
        else:
            self.connection_string = _get_stats_connection_string(endpoint)

    @classmethod
    # pylint: disable=protected-access
    def from_exporter(cls, exporter: Any) -> Optional["StatsbeatConfig"]:
        # Create configuration from an exporter instance
        # Validate required fields from exporter
        if not hasattr(exporter, "_instrumentation_key") or not exporter._instrumentation_key:
            logger.warning("Exporter is missing a valid instrumentation key.")
            return None
        if not hasattr(exporter, "_endpoint") or not exporter._endpoint:
            logger.warning("Exporter is missing a valid endpoint.")
            return None
        return cls(
            endpoint=exporter._endpoint,
            region=getattr(exporter, "_region", None),
            instrumentation_key=exporter._instrumentation_key,
            # Carry the user's setting only to report the DISK_RETRY feature bit. Statsbeat's own
            # exporter never persists to disk (see _do_initialize), regardless of the user's setting.
            disable_offline_storage=exporter._disable_offline_storage,
            credential=exporter._credential,
            distro_version=exporter._distro_version,
        )

    @classmethod
    def from_config(cls, base_config: "StatsbeatConfig", config_dict: Dict[str, str]) -> Optional["StatsbeatConfig"]:
        """Update configuration from a dictionary. Used in conjunction with OneSettings control plane.

        Creates a new StatsbeatConfig instance with the same base configuration but an updated
        `connection_string` from the provided dictionary. The customer's `disable_offline_storage`
        setting is preserved for DISK_RETRY reporting; sdkstats's own storage is always disabled
        (it never persists to disk) and is not controlled by OneSettings.

        :param base_config: Base configuration to update
        :type base_config: StatsbeatConfig
        :param config_dict: Dictionary containing configuration values
        :type config_dict: Dict[str, str]
        :return: Updated StatsbeatConfig instance
        :rtype: StatsbeatConfig
        """
        # Validate required fields
        if not base_config.instrumentation_key:
            logger.warning("Base configuration is missing a valid instrumentation key.")
            return None
        if not base_config.endpoint:
            logger.warning("Base configuration is missing a valid endpoint.")
            return None

        connection_string = _get_connection_string_for_region_from_config(base_config.region or "", config_dict)
        if connection_string is None:
            # If something went wrong in fetching connection string, fall back to the original
            connection_string = base_config.connection_string

        return cls(
            endpoint=base_config.endpoint,
            region=base_config.region,
            instrumentation_key=base_config.instrumentation_key,
            # Preserve the customer's setting across reconfigures (used only for DISK_RETRY reporting).
            disable_offline_storage=base_config.disable_offline_storage,
            credential=base_config.credential,
            distro_version=base_config.distro_version,
            connection_string=connection_string,
        )

    def __eq__(self, other: object) -> bool:
        # Compare two configurations for equality based on what can be changed via control plane.
        if not isinstance(other, StatsbeatConfig):
            return False
        return (
            str(self.connection_string) == str(other.connection_string)
            and self.disable_offline_storage == other.disable_offline_storage
        )

    def __hash__(self) -> int:
        # Hash based on connection string and offline storage setting.
        return hash((str(self.connection_string), self.disable_offline_storage))


class StatsbeatManager(metaclass=Singleton):  # pylint: disable=too-many-instance-attributes
    """Thread-safe singleton manager for Statsbeat metrics collection with dynamic reconfiguration support."""

    def __init__(self) -> None:
        # Initialize instance attributes. Called only once due to Singleton metaclass.
        self._lock = threading.Lock()
        self._configuration_lock = threading.RLock()
        self._shutdown_generation = 0
        self._shutdown_in_progress = False
        self._initialized: bool = False  # type: ignore
        self._metrics: Optional[_StatsbeatMetrics] = None  # type: ignore
        self._meter_provider: Optional[MeterProvider] = None  # type: ignore
        self._warmup_timer: Optional[threading.Timer] = None
        self._start_time = time.monotonic()
        self._exporter: Optional[_StatsbeatExporter] = None
        self._redirected = False
        # Latest customer ingestion endpoint accepted through a redirect. Recorded even when SDKStats is not
        # running (waiting for OneSettings, or disabled) so the next start uses it; the latest redirect wins.
        self._redirect_endpoint: Optional[str] = None

        # Set during first initialization, preserved in shutdown for potential re-initialization
        self._config: Optional[StatsbeatConfig] = None  # type: ignore

        # Extra observation callbacks contributed by SDKs/distros.
        self._additional_callbacks: Dict[str, List[Callable[[CallbackOptions], Iterable[Observation]]]] = {}

    def add_additional_metric_callbacks(
        self,
        metric_name: str,
        callback: Callable[[CallbackOptions], Iterable[Observation]],
    ) -> None:
        """Register additional callbacks for a built-in statsbeat metric.

        :param metric_name: Name of the built-in statsbeat metric.
        :type metric_name: str
        :param callback: Callback that yields observations for the metric.
        :type callback: Callable[[~opentelemetry.metrics.CallbackOptions], Iterable[~opentelemetry.metrics.Observation]]
        """
        callbacks = self._additional_callbacks.setdefault(metric_name, [])
        if callback not in callbacks:
            callbacks.append(callback)

    def get_additional_metric_callbacks(
        self,
        metric_name: str,
    ) -> Iterable[Callable[[CallbackOptions], Iterable[Observation]]]:
        """Return registered callbacks for a built-in statsbeat metric.

        :param metric_name: Name of the built-in statsbeat metric.
        :type metric_name: str
        :return: Registered callbacks for the provided metric name.
        :rtype: Iterable[Callable[[~opentelemetry.metrics.CallbackOptions], Iterable[~opentelemetry.metrics.Observation]]] # pylint: disable=line-too-long
        """
        return self._additional_callbacks.get(metric_name, ())

    @staticmethod
    def _validate_config(config: Optional[StatsbeatConfig]) -> bool:
        """Validate that a configuration has all required fields.

        :param config: Configuration to validate
        :type config: StatsbeatConfig
        :return: True if config is valid, False otherwise
        :rtype: bool
        """
        if config is None:
            return False
        if not config.instrumentation_key:
            return False
        if not config.endpoint:
            return False
        if not config.connection_string:
            return False
        return True

    def initialize(self, config: StatsbeatConfig) -> bool:  # pyright: ignore
        with self._configuration_lock:
            return self._initialize(config)

    def _initialize(self, config: StatsbeatConfig) -> bool:
        # Initialize statsbeat collection with thread safety.
        if not is_statsbeat_enabled() or not self._validate_config(config):
            return False

        with self._lock:
            # Check under the lock that shutdown() also takes, so a permanent shutdown that runs while
            # SDKStats is still waiting for OneSettings cannot be followed by a fresh initialization.
            if self._shutdown_in_progress or is_statsbeat_permanently_disabled():
                return False
            if self._initialized:
                # Another telemetry exporter may still have the original
                # connection string; it must not undo an accepted route.
                if (
                    self._redirected
                    and self._config
                    and config.instrumentation_key == self._config.instrumentation_key
                    and config.endpoint != self._config.endpoint
                ):
                    return True
                # If already initialized with the same config, return True
                if self._config and self._config == config:
                    return True
            else:
                return self._do_initialize(config)

        # Never wait for an export while holding the manager lock: a failed
        # Statsbeat export can itself request manager shutdown.
        return self._reconfigure(config)

    def _do_initialize(self, config: StatsbeatConfig) -> bool:
        # Internal initialization method.
        try:
            # Start on the latest accepted redirect. It may have arrived while SDKStats was not running, through
            # an exporter other than the one whose configuration started SDKStats, so config can be out of date.
            if self._redirect_endpoint and config.endpoint.rstrip("/") != self._redirect_endpoint.rstrip("/"):
                config = self._config_for_endpoint(config, self._redirect_endpoint)

            # Create statsbeat exporter
            # Use delayed import to avoid circular import
            from azure.monitor.opentelemetry.exporter.export.metrics._exporter import AzureMonitorMetricExporter

            statsbeat_exporter = AzureMonitorMetricExporter(
                connection_string=config.connection_string,
                # Statsbeat never persists its own envelopes to disk. It is best-effort internal
                # diagnostics, so it does not need disk-backed retry, and disabling storage avoids any
                # disk writes for users who opted out. config.disable_offline_storage reflects the
                # customer's config and is used only for DISK_RETRY reporting below.
                disable_offline_storage=True,
                is_sdkstats=True,
            )
            self._exporter = _StatsbeatExporter(statsbeat_exporter)

            # Create metric reader
            reader = _StatsbeatMetricReader(
                self._exporter,
                export_interval_millis=_get_stats_short_export_interval() * 1000,  # 15m by default
            )

            # Create meter provider
            self._meter_provider = MeterProvider(
                metric_readers=[reader],
                resource=Resource.get_empty(),
            )

            # long_interval_threshold represents how many collects for short interval
            # should have passed before a long interval collect
            short_interval = _get_stats_short_export_interval()
            long_interval = _get_stats_long_export_interval()

            long_interval_threshold = long_interval // short_interval

            # Create statsbeat metrics
            self._metrics = _StatsbeatMetrics(
                self._meter_provider,
                config.instrumentation_key,
                config.endpoint,
                config.disable_offline_storage,
                long_interval_threshold,
                config.credential is not None,
                config.distro_version,
            )

            self._metrics.init_non_initial_metrics()

            self._config = config
            self._initialized = True
            # Resume request counting paused by an earlier shutdown, such as a OneSettings disable followed
            # by an enable. A permanent shutdown (invalid customer key) keeps counting off.
            if not is_statsbeat_permanently_disabled():
                set_statsbeat_shutdown(False)
            # A completed warmup can schedule an immediate flush on another thread.
            self._schedule_initial_export_flush()
            return True

        except Exception as e:  # pylint: disable=broad-except
            # Log the error for debugging
            logger.warning(  # pylint: disable=do-not-log-exceptions-if-not-debug
                "Failed to initialize statsbeat: %s", e
            )
            # Clean up on failure
            self._cleanup()
            return False

    @staticmethod
    def _config_for_endpoint(base: StatsbeatConfig, endpoint: str) -> StatsbeatConfig:
        """Return base moved to a customer ingestion endpoint, with the SDKStats destination for its region.

        The destination comes from the stats connection string environment variable, then the OneSettings
        value for the endpoint's data boundary, then the built-in destination for the endpoint.

        :param base: Configuration whose customer settings are kept.
        :type base: StatsbeatConfig
        :param endpoint: Customer ingestion endpoint.
        :type endpoint: str
        :return: Configuration for the endpoint.
        :rtype: StatsbeatConfig
        """
        region = _get_region_from_endpoint(endpoint)
        connection_string = os.environ.get(_APPLICATIONINSIGHTS_STATS_CONNECTION_STRING_ENV_NAME)
        config_manager = get_configuration_manager()
        if not connection_string and config_manager:
            connection_string = _get_connection_string_for_region_from_config(
                region or "", config_manager.get_settings()
            )
        return StatsbeatConfig(
            endpoint=endpoint,
            region=region,
            instrumentation_key=base.instrumentation_key,
            disable_offline_storage=base.disable_offline_storage,
            credential=base.credential,
            distro_version=base.distro_version,
            connection_string=connection_string,
        )

    def _update_endpoint(self, endpoint: str) -> None:
        """Apply an accepted customer ingestion route without resetting collection.

        The route is remembered even when SDKStats is not running, so the next start uses it.

        :param endpoint: Accepted customer ingestion endpoint.
        :type endpoint: str
        """
        with self._configuration_lock:
            with self._lock:
                self._redirect_endpoint = endpoint
                self._redirected = True
                exporter = self._exporter
            if exporter is None:
                # Not running: _do_initialize applies the remembered route when SDKStats starts.
                return

            # Collection and export (including storage replay) must finish before the
            # old destination is retired. Do not hold the manager lock while waiting.
            with exporter._lock:  # pylint: disable=protected-access
                with self._lock:
                    if not self._initialized or self._exporter is not exporter or not self._config or not self._metrics:
                        return
                    config = self._config_for_endpoint(self._config, endpoint)
                    if config.connection_string != self._config.connection_string:
                        exporter.update_connection_string(config)
                    self._metrics.update_endpoint(endpoint)
                    self._config = config

    def _schedule_initial_export_flush(self) -> None:
        def _flush() -> None:
            meter_provider = self._meter_provider
            if not self._initialized or meter_provider is None:
                return
            try:
                meter_provider.force_flush()
            except Exception as e:  # pylint: disable=broad-except
                logger.warning(  # pylint: disable=do-not-log-exceptions-if-not-debug
                    "Failed to force flush statsbeat after warmup: %s", e
                )

        delay = max(0, _STATSBEAT_INITIAL_EXPORT_WARMUP_SECONDS - (time.monotonic() - self._start_time))
        timer = threading.Timer(delay, _flush)
        timer.daemon = True
        self._warmup_timer = timer
        timer.start()

    def _cleanup(self, shutdown_meter_provider: bool = True) -> None:
        # Clean up resources with optional meter provider shutdown
        if hasattr(self, "_warmup_timer") and self._warmup_timer:
            self._warmup_timer.cancel()
            self._warmup_timer = None
        if shutdown_meter_provider and self._meter_provider:
            try:
                self._meter_provider.shutdown()
            except Exception:  # pylint: disable=broad-except
                pass
        # We leave config intact for potential re-initialization
        self._meter_provider = None
        self._metrics = None
        self._exporter = None
        self._initialized = False

    def shutdown(self) -> bool:
        # Shutdown statsbeat collection with thread safety.
        with self._lock:
            self._shutdown_generation += 1
            if not self._initialized:
                # Nothing is running yet, for example when the first OneSettings response disables SDKStats
                # before it starts. Still set SHUTDOWN so exporters stop counting requests that would never
                # be sent, matching a shutdown of running SDKStats. _do_initialize resumes counting if
                # SDKStats is started later.
                set_statsbeat_shutdown(True)
                return False
            self._shutdown_in_progress = True
            meter_provider = self._meter_provider
            self._cleanup(shutdown_meter_provider=False)

        try:
            if meter_provider is not None:
                meter_provider.shutdown()
                with self._lock:
                    if not self._initialized:
                        set_statsbeat_shutdown(True)
                return True
        except Exception:  # pylint: disable=broad-except
            logger.warning("Failed to shut down statsbeat.", exc_info=True)
        finally:
            with self._lock:
                self._shutdown_in_progress = False
        return False

    def _reconfigure(self, new_config: StatsbeatConfig) -> bool:
        with self._lock:
            meter_provider = self._meter_provider
            shutdown_generation = self._shutdown_generation
            self._cleanup(shutdown_meter_provider=False)
        if meter_provider:
            try:
                # Force flush before shutdown to ensure data is sent
                meter_provider.force_flush(timeout_millis=5000)
            except Exception as e:  # pylint: disable=broad-except
                logger.warning(  # pylint: disable=do-not-log-exceptions-if-not-debug
                    "Failed to flush meter provider during reconfiguration: %s", e
                )

            try:
                meter_provider.shutdown(timeout_millis=5000)
            except Exception as e:  # pylint: disable=broad-except
                logger.warning(  # pylint: disable=do-not-log-exceptions-if-not-debug
                    "Failed to shutdown meter provider during reconfiguration: %s", e
                )

        with self._lock:
            if self._shutdown_generation != shutdown_generation:
                return False
            if self._initialized:
                return self._config == new_config
            success: bool = self._do_initialize(new_config)

        if not success:
            # If reinitialization failed, mark as not initialized
            logger.error("Failed to reinitialize statsbeat with new configuration.")
        else:
            logger.info("Statsbeat successfully reconfigured with new settings.")

        return success

    def get_current_config(self) -> Optional[StatsbeatConfig]:
        """Get a copy of the current statsbeat configuration.

        :return: Copy of current StatsbeatConfig instance if initialized, None otherwise
        :rtype: Optional[StatsbeatConfig]
        """
        with self._lock:
            if self._config is None:
                return None
            # Return a copy to prevent external modification
            return StatsbeatConfig(
                endpoint=self._config.endpoint,
                region=self._config.region,
                instrumentation_key=self._config.instrumentation_key,
                disable_offline_storage=self._config.disable_offline_storage,
                credential=self._config.credential,
                distro_version=self._config.distro_version,
                connection_string=self._config.connection_string,
            )

    def is_initialized(self) -> bool:
        """Check if the StatsbeatManager is currently initialized.

        :return: True if initialized, False otherwise
        :rtype: bool
        """
        with self._lock:
            return self._initialized
