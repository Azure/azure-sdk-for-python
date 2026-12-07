# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
import getpass
import logging
import math
import os
import tempfile
import time
import sys
import threading
from contextlib import ExitStack
from pathlib import Path
from enum import Enum
from threading import Lock
from typing import Dict, FrozenSet, List, Optional, Any
from urllib.parse import urlparse
import psutil

from opentelemetry.context import _SUPPRESS_INSTRUMENTATION_KEY, attach, detach, set_value

from azure.core.exceptions import HttpResponseError, ServiceRequestError, ServiceResponseError
from azure.core.pipeline.policies import (
    ContentDecodePolicy,
    HttpLoggingPolicy,
    HTTPPolicy,
    RedirectPolicy,
    RequestIdPolicy,
    SansIOHTTPPolicy,
)
from azure.identity import ManagedIdentityCredential
from azure.monitor.opentelemetry.exporter._generated.exporter import AzureMonitorClient
from azure.monitor.opentelemetry.exporter._generated.exporter._configuration import (
    AzureMonitorClientConfiguration,
)
from azure.monitor.opentelemetry.exporter._generated.exporter.models import (
    TelemetryItem,
)
from azure.monitor.opentelemetry.exporter._constants import (
    _ALLOWED_REDIRECT_DOMAIN_SUFFIX_GROUPS,
    _AZURE_MONITOR_DISTRO_VERSION_ARG,
    _APPLICATIONINSIGHTS_AUTHENTICATION_STRING,
    _APPLICATIONINSIGHTS_EXPERIMENTAL_FEATURES,
    _APPLICATIONINSIGHTS_MULTI_ENDPOINT_AAD_AUDIENCE,
    _INVALID_STATUS_CODES,
    _REACHED_INGESTION_STATUS_CODES,
    _REDIRECT_STATUS_CODES,
    _REQ_DURATION_NAME,
    _REQ_EXCEPTION_NAME,
    _REQ_FAILURE_NAME,
    _REQ_RETRY_NAME,
    _REQ_SUCCESS_NAME,
    _REQ_THROTTLE_NAME,
    _RETRYABLE_STATUS_CODES,
    _THROTTLE_STATUS_CODES,
    _ONE_SETTINGS_FEATURE_LOCAL_STORAGE,
    _SUPPORTED_EXPERIMENTAL_FEATURES,
    DropCode,
    _exception_categories,
)
from azure.monitor.opentelemetry.exporter._connection_string_parser import (
    ConnectionStringParser,
)
from azure.monitor.opentelemetry.exporter._routing import _is_trusted_routed_redirect, _RoutedRedirectPolicy
from azure.monitor.opentelemetry.exporter._storage import LocalFileStorage, StorageExportResult, _get_capacity_lock
from azure.monitor.opentelemetry.exporter._configuration._state import (
    get_configuration_manager,
)
from azure.monitor.opentelemetry.exporter._configuration._utils import (
    evaluate_feature,
)
from azure.monitor.opentelemetry.exporter._utils import (
    PeriodicTask,
    _get_auth_policy,
    _get_sha256_hash,
    _get_retry_delay_from_headers,
    _get_os_name,
    _get_rp_name,
    _get_attach_type_name,
)
from azure.monitor.opentelemetry.exporter._version import VERSION as ext_version
from azure.monitor.opentelemetry.exporter.export._rate_limiter import (
    _TokenBucketRateLimiter,
    _DEFAULT_MAX_ENVELOPES_PER_SECOND,
)
from azure.monitor.opentelemetry.exporter.statsbeat._state import (
    get_statsbeat_initial_success,
    get_statsbeat_shutdown,
    increment_and_check_statsbeat_failure_count,
    get_statsbeat_manager,
    is_statsbeat_enabled,
    set_statsbeat_initial_success,
    set_statsbeat_gen_ai_input_output_limit_increase_feature_set,
    set_statsbeat_multi_endpoint_routing_feature_set,
)
from azure.monitor.opentelemetry.exporter.statsbeat._utils import (
    _get_region_from_endpoint,
    _update_requests_map,
)
from azure.monitor.opentelemetry.exporter.statsbeat.customer._utils import (
    track_dropped_items_from_storage,
    track_dropped_items,
    track_retry_items,
    track_successful_items,
)
from azure.monitor.opentelemetry.exporter.statsbeat.customer._state import (
    get_customer_stats_manager,
)

logger = logging.getLogger(__name__)

_AZURE_TEMPDIR_PREFIX = "Microsoft-AzureMonitor-"
_TEMPDIR_PREFIX = "opentelemetry-python-"
_SERVICE_API_LATEST = "2020-09-15_Preview"
_CUSTOMER_REDIRECT_LOCK = threading.RLock()
_MAX_ROUTE_STORAGE_PARTITIONS = 64
_MAX_CACHED_ROUTE_EXPORTERS = _MAX_ROUTE_STORAGE_PARTITIONS
_ROUTING_REUSED_NAMED_POLICY_OPTIONS = (
    "headers_policy",
    "user_agent_policy",
    "proxy_policy",
    "custom_hook_policy",
    "logging_policy",
    "http_logging_policy",
)

_enabled_experimental_features: Optional[FrozenSet[str]] = None
_experimental_features_lock = Lock()


class ExportResult(Enum):
    SUCCESS = 0
    FAILED_RETRYABLE = 1
    FAILED_NOT_RETRYABLE = 2


# pylint: disable=broad-except
# pylint: disable=too-many-instance-attributes
# pylint: disable=too-many-statements
# pylint: disable=C0301
class BaseExporter:
    """Azure Monitor base exporter for OpenTelemetry."""

    def __init__(self, **kwargs: Any) -> None:
        """Azure Monitor base exporter for OpenTelemetry.

        :keyword str api_version: The service API version used. Defaults to latest.
        :keyword str connection_string: The connection string used for your Application Insights resource. Optional when multi-endpoint routing is enabled.
        :keyword ManagedIdentityCredential/ClientSecretCredential credential: Token credential, such as ManagedIdentityCredential or ClientSecretCredential, used for Azure Active Directory (AAD) authentication. Defaults to None.
        :keyword bool disable_offline_storage: Determines whether to disable storing failed telemetry records for retry. Defaults to `False`.
        :keyword str storage_directory: Storage path in which to store retry files. Defaults to `<tempfile.gettempdir()>/opentelemetry-python-<your-instrumentation-key>`.
        :keyword int max_envelopes_per_second: Maximum number of telemetry envelopes sent per second. Acts as a client-side safety cap to prevent overloading shared ingestion infrastructure during telemetry bursts. Defaults to 10000. Set to 0 to disable rate limiting.
        :rtype: None
        """
        route: Optional[tuple[str, bool]] = kwargs.pop("_route", None)
        routed_aad_audience: Optional[str] = kwargs.pop("_routed_aad_audience", None)
        connection_string_parser: Optional[ConnectionStringParser] = kwargs.pop("_connection_string_parser", None)
        self._enable_multi_endpoint_routing = (
            self._is_experimental_feature_enabled("multi_endpoint_routing")
            and not self._is_stats_exporter()
            and not self._is_customer_sdkstats_exporter()
        )
        if self._enable_multi_endpoint_routing and kwargs.get("pipeline") is not None:
            raise ValueError(
                "Custom pipelines are not supported with multi-endpoint routing. Pass a custom transport instead."
            )
        if self._enable_multi_endpoint_routing and kwargs.get("retry_policy") is not None:
            raise ValueError(
                "Custom retry policies are not supported with multi-endpoint routing. "
                "Configure retries with retry options instead."
            )
        if self._enable_multi_endpoint_routing:
            _validate_routing_policy_options(kwargs)
            self._temporary_route_lock = threading.Lock()
        self._route = route
        self._route_exporters: Dict[tuple[str, bool], BaseExporter] = {}
        self._route_lock = threading.RLock()
        self._transmit_lock = threading.Lock()
        self._routing_shutdown = False
        self._route_retry_task: Optional[PeriodicTask] = None
        self._route_options = kwargs.copy()
        self._routes_share_http_state = any(kwargs.get(name) is not None for name in ("transport", "session"))
        self._local_storage_enabled: Optional[bool] = None
        parsed_connection_string = connection_string_parser or ConnectionStringParser(
            kwargs.get("connection_string"), _allow_missing=self._enable_multi_endpoint_routing
        )
        self._connection_string_parser = parsed_connection_string

        self._api_version = kwargs.get("api_version") or _SERVICE_API_LATEST
        # We do not need to use entra Id if this is a sdkStats exporter
        if self._is_stats_exporter():
            self._credential = None
        else:
            # We use the credential on a regular exporter or customer sdkStats exporter
            self._credential = _get_authentication_credential(**kwargs)
        # Internal Statsbeat redirects must not wait on a customer route update
        # that is itself waiting for an in-flight Statsbeat export.
        self._redirect_lock = (
            threading.RLock() if self._is_stats_exporter() or self._route is not None else _CUSTOMER_REDIRECT_LOCK
        )
        self._routed_redirect_policy = _RoutedRedirectPolicy()
        self._disable_offline_storage = kwargs.get("disable_offline_storage", False)
        self._connection_string = parsed_connection_string._connection_string
        self._endpoint = route[0].rstrip("/") if route is not None else parsed_connection_string.endpoint
        self._region: Optional[str] = parsed_connection_string.region
        self._instrumentation_key = parsed_connection_string.instrumentation_key
        self._routed_aad_audience = ""
        if self._enable_multi_endpoint_routing:
            self._routed_aad_audience = (
                routed_aad_audience
                if routed_aad_audience is not None
                else os.environ.get(_APPLICATIONINSIGHTS_MULTI_ENDPOINT_AAD_AUDIENCE, "").strip()
            )
        self._aad_audience = self._routed_aad_audience if route is not None else parsed_connection_string.aad_audience
        self._storage_maintenance_period = kwargs.get(
            "storage_maintenance_period", 60
        )  # Maintenance interval in seconds.
        self._storage_max_size = kwargs.get(
            "storage_max_size", 50 * 1024 * 1024
        )  # Maximum size in bytes (default 50MiB)
        self._storage_min_retry_interval = kwargs.get(
            "storage_min_retry_interval", 60
        )  # minimum retry interval in seconds
        if "storage_directory" in kwargs:
            self._storage_directory = kwargs.get("storage_directory")
        elif not self._disable_offline_storage:
            self._storage_directory = _get_storage_directory(self._instrumentation_key or "")
        else:
            self._storage_directory = None
        self._storage_retention_period = kwargs.get(
            "storage_retention_period", 48 * 60 * 60
        )  # Retention period in seconds (default 48 hrs)
        self._timeout = kwargs.get("timeout", 10.0)  # networking timeout in seconds
        max_eps = kwargs.get("max_envelopes_per_second", _DEFAULT_MAX_ENVELOPES_PER_SECOND)
        if max_eps is not None and max_eps < 0:
            raise ValueError("max_envelopes_per_second must be non-negative (0 disables rate limiting)")
        # Each exporter instance gets its own rate limiter. This is intentional:
        # different telemetry types (traces, logs, metrics) have different
        # ingestion characteristics and burst profiles, so per-exporter caps
        # provide more predictable behaviour than a shared process-wide bucket.
        if max_eps and max_eps > 0:
            self._rate_limiter: Optional[_TokenBucketRateLimiter] = _TokenBucketRateLimiter(max_eps)
        else:
            self._rate_limiter = None
        self._distro_version = kwargs.get(
            _AZURE_MONITOR_DISTRO_VERSION_ARG, ""
        )  # If set, indicates the exporter is instantiated via Azure monitor OpenTelemetry distro. Versions corresponds to distro version.
        # specifies whether current exporter is used for collection of instrumentation metrics
        self._instrumentation_collection = kwargs.get("instrumentation_collection", False)
        self._retry_after_delay_seconds: Optional[int] = None
        self._route_retry_at = 0.0

        config = AzureMonitorClientConfiguration(self._endpoint, **kwargs)
        policies = [
            RequestIdPolicy(**kwargs),
            config.headers_policy,
            config.user_agent_policy,
            config.proxy_policy,
            ContentDecodePolicy(**kwargs),
            # Handle redirects in exporter, set new endpoint if redirected
            RedirectPolicy(permit_redirects=False),
            config.retry_policy,
            _get_auth_policy(self._credential, config.authentication_policy, self._aad_audience),
            config.custom_hook_policy,
            config.logging_policy,
            # Explicitly disabling to avoid infinite loop of Span creation when data is exported
            # DistributedTracingPolicy(**kwargs),
        ]
        if route is not None:
            policies.insert(0, self._routed_redirect_policy)

        # Exclude HttpLoggingPolicy for the sdkstats exporter so its HTTP
        # traffic does not appear in the user's logs.
        if not self._is_stats_exporter():
            policies.append(config.http_logging_policy or HttpLoggingPolicy(**kwargs))

        self.client: AzureMonitorClient = AzureMonitorClient(
            host=self._endpoint,
            connection_timeout=self._timeout,
            policies=policies,
            **kwargs,
        )
        self.storage: Optional[LocalFileStorage] = None
        if not self._disable_offline_storage:
            self._enable_local_storage()

        # Register a OneSettings callback so local (offline) storage can be toggled remotely via the
        # FEATURE_LOCAL_STORAGE feature flag. The customer-sdkstats exporter participates because it
        # writes to the same on-disk folder as the main exporter (keyed on the customer's ikey), so it
        # must follow the same remote kill-switch; its own manager still applies the user's static
        # disable_offline_storage, and the callback's hard gate never re-enables a user opt-out. The
        # statsbeat exporter is skipped: it never persists to disk (isolated Microsoft-ikey folder) and
        # does not participate in the remote toggle.
        # get_configuration_manager() returns None when the control plane is disabled via env var,
        # in which case OneSettings is skipped entirely and storage keeps its statically configured
        # state.
        if not self._is_stats_exporter() and self._route is None:
            config_manager = get_configuration_manager()
            if config_manager:
                is_hostless_routing = self._enable_multi_endpoint_routing and self._instrumentation_key is None
                # Start the control-plane worker (idempotent) and describe this process to OneSettings
                # so feature flags can be targeted (os/rp/attach/component/version/region/ikey).
                config_manager.initialize(
                    os=_get_os_name(),
                    rp=_get_rp_name(),
                    attach=_get_attach_type_name(),
                    component="ext",
                    version=ext_version,
                    region="" if is_hostless_routing else self._region,
                    ikey="" if is_hostless_routing else self._instrumentation_key,
                )
                # register_callback also replays any already-cached configuration to this callback,
                # so a late-created exporter immediately honors an existing kill-switch. The replay is
                # centralized in the configuration manager; no feature-specific handling is needed here.
                config_manager.register_callback(self._local_storage_configuration_callback)

        # statsbeat initialization
        if self._should_collect_stats():
            try:
                # Import here to avoid circular dependencies
                from azure.monitor.opentelemetry.exporter.statsbeat._statsbeat import (
                    collect_statsbeat_metrics,
                )

                collect_statsbeat_metrics(self)
            except Exception as e:  # pylint: disable=broad-except
                logger.warning(  # pylint: disable=do-not-log-exceptions-if-not-debug
                    "Failed to initialize statsbeat metrics: %s", e
                )

        # customer sdkstats initialization
        if self._should_collect_customer_sdkstats():
            from azure.monitor.opentelemetry.exporter.statsbeat.customer import (
                collect_customer_sdkstats,
            )

            # Collect customer sdkstats metrics
            collect_customer_sdkstats(self)

    def _is_experimental_feature_enabled(self, feature_name: str) -> bool:
        # Return whether the named experimental feature was explicitly enabled at startup.
        return feature_name.strip().lower() in _get_experimental_features()

    @staticmethod
    def _try_reserve_route_partition(path: str) -> bool:
        root = os.path.dirname(path)
        try:
            with _get_capacity_lock(os.path.normcase(os.path.realpath(root))):
                if os.path.isdir(path):
                    return True
                os.makedirs(root, exist_ok=True)
                with os.scandir(root) as entries:
                    count = sum(entry.is_dir() for entry in entries)
                if count >= _MAX_ROUTE_STORAGE_PARTITIONS:
                    logger.warning(
                        "Multi-endpoint routing: The %s offline storage partition limit has been reached. "
                        "Using a short-lived client without offline storage; existing partitions are retained.",
                        _MAX_ROUTE_STORAGE_PARTITIONS,
                    )
                    return False
                os.makedirs(path, exist_ok=True)
                return True
        except OSError:
            logger.error(
                "Multi-endpoint routing: Could not admit a storage partition. "
                "Using a short-lived client without offline storage; check storage access."
            )
            return False

    def _get_route_exporter(self, endpoint: str, is_aad: bool) -> tuple["BaseExporter", bool]:
        # pylint: disable=protected-access
        key = endpoint, is_aad
        if key in self._route_exporters:
            return self._route_exporters[key], False
        if is_aad and self._credential is None:
            raise ValueError("An AAD route requires an exporter credential.")
        temporary = len(self._route_exporters) >= _MAX_CACHED_ROUTE_EXPORTERS
        storage_directory: Optional[str] = None
        if not self._disable_offline_storage:
            if temporary:
                logger.warning(
                    "Multi-endpoint routing: The %s cached route and offline storage partition limit has been reached. "
                    "Using a short-lived client without offline storage; reduce destination cardinality.",
                    _MAX_CACHED_ROUTE_EXPORTERS,
                )
            else:
                if self._storage_directory is None:
                    self._storage_directory = _get_storage_directory(self._instrumentation_key or "")
                storage_directory = os.path.join(
                    os.path.abspath(self._storage_directory) + "-routes",
                    _get_sha256_hash(f"{endpoint}|{is_aad}"),
                )
                temporary = not self._try_reserve_route_partition(storage_directory)
        options = {
            **self._route_options,
            "connection_string": self._connection_string,
            "credential": self._credential if is_aad else None,
            "authentication_policy": None,
            "_routed_aad_audience": self._routed_aad_audience,
            "max_envelopes_per_second": 0,
        }
        if temporary:
            options["disable_offline_storage"] = True
        elif storage_directory is not None:
            options["storage_directory"] = storage_directory
        exporter = BaseExporter(_route=key, _connection_string_parser=self._connection_string_parser, **options)
        exporter._rate_limiter = self._rate_limiter
        if self._local_storage_enabled is False:
            exporter._disable_local_storage()
        if not temporary:
            self._route_exporters[key] = exporter
            if self._route_retry_task is None and exporter.storage and exporter.storage._enabled:
                self._route_retry_task = PeriodicTask(
                    interval=self._storage_maintenance_period,
                    function=self._transmit_routes_from_storage,
                    name="{} Routed Retry".format(self.__class__.__name__),
                )
                self._route_retry_task.daemon = True
                self._route_retry_task.start()
        return exporter, temporary

    def _close_temporary_route_exporter(self, exporter: "BaseExporter") -> None:
        if not any(self._route_options.get(name) is not None for name in ("transport", "session")):
            exporter.client.close()

    def _transmit_routes_from_storage(self) -> None:
        # pylint: disable=protected-access,consider-using-with
        # Do not wait on the lock: shutdown holds it while joining this worker.
        if not self._route_lock.acquire(blocking=False):
            return
        try:
            if self._routing_shutdown:
                return
            exporters = tuple(self._route_exporters.values())
        finally:
            self._route_lock.release()
        token = attach(set_value(_SUPPRESS_INSTRUMENTATION_KEY, True))
        try:
            for exporter in exporters:
                with ExitStack() as locks:
                    if self._routes_share_http_state:
                        locks.enter_context(self._transmit_lock)
                    locks.enter_context(exporter._transmit_lock)
                    if self._routing_shutdown:
                        return
                    if not exporter.storage or exporter._route_retry_at > time.monotonic():
                        continue
                    try:
                        exporter._transmit_from_storage()
                    except Exception:  # pylint: disable=broad-except
                        logger.error(
                            "Multi-endpoint routing: Pending telemetry remains in storage after a retry failure. "
                            "Check storage access and exporter configuration.",
                        )
        finally:
            detach(token)

    def _transmit_routed(self, groups: Dict[tuple[str, bool], List[TelemetryItem]]) -> ExportResult:
        # pylint: disable=protected-access
        result = ExportResult.SUCCESS
        for (endpoint, is_aad), envelopes in groups.items():
            temporary = False
            with ExitStack() as locks:
                with self._route_lock:
                    if self._routing_shutdown:
                        logger.error("Multi-endpoint routing: Cannot export routed telemetry after shutdown.")
                        return ExportResult.FAILED_NOT_RETRYABLE
                    exporter = self._route_exporters.get((endpoint, is_aad))
                if exporter is None:
                    locks.enter_context(self._temporary_route_lock)
                    with self._route_lock:
                        if self._routing_shutdown:
                            logger.error("Multi-endpoint routing: Cannot export routed telemetry after shutdown.")
                            return ExportResult.FAILED_NOT_RETRYABLE
                        try:
                            exporter, temporary = self._get_route_exporter(endpoint, is_aad)
                        except ValueError:
                            if is_aad and self._credential is None:
                                logger.error(
                                    "Multi-endpoint routing: An AAD route requires an exporter credential. "
                                    "Configure an exporter credential for microsoft.ingestion_auth=aad."
                                )
                            else:
                                logger.error(
                                    "Multi-endpoint routing: Cannot initialize a routed exporter. "
                                    "Check exporter configuration."
                                )
                            result = ExportResult.FAILED_NOT_RETRYABLE
                            continue
                    if not temporary:
                        # Cached clients only occupy the temporary slot during construction.
                        locks.close()
                try:
                    if temporary or self._routes_share_http_state:
                        locks.enter_context(self._transmit_lock)
                    locks.enter_context(exporter._transmit_lock)
                    if self._routing_shutdown:
                        logger.error("Multi-endpoint routing: Cannot export routed telemetry after shutdown.")
                        result = ExportResult.FAILED_NOT_RETRYABLE
                        continue
                    route_result = exporter._transmit(envelopes)
                    exporter._handle_transmit_from_storage(envelopes, route_result)
                    if route_result != ExportResult.SUCCESS:
                        result = ExportResult.FAILED_NOT_RETRYABLE
                finally:
                    if temporary:
                        self._close_temporary_route_exporter(exporter)
        return result

    def _shutdown_route_exporters(self) -> None:
        # pylint: disable=protected-access
        with self._route_lock:
            if self._routing_shutdown:
                return
            self._routing_shutdown = True
            if self._route_retry_task is not None:
                self._route_retry_task.cancel()
                self._route_retry_task.join()
            with ExitStack() as cleanup:
                cleanup.enter_context(self._transmit_lock)
                cleanup.callback(self.client.close)
                for exporter in self._route_exporters.values():
                    cleanup.enter_context(exporter._transmit_lock)
                    cleanup.callback(exporter.client.close)
                    if exporter.storage:
                        cleanup.callback(exporter.storage.close)
                self._route_exporters.clear()

    # Maximum number of blobs to drain from storage per invocation.
    # Prevents a retry storm when many blobs have accumulated during
    # sustained throttling (e.g. 429).
    _MAX_STORAGE_DRAIN_BATCH = 10

    def _transmit_from_storage(self) -> None:
        # self.storage is None only when the user opted out of offline storage (it is constructed
        # once at init and never nulled by the remote toggle, which only flips it active/inactive).
        storage = self.storage
        if not storage:
            return
        drained = 0
        for blob in storage.gets():
            if drained >= self._MAX_STORAGE_DRAIN_BATCH:
                break
            # give a few more seconds for blob lease operation
            # to reduce the chance of race (for perf consideration)
            if blob.lease(self._timeout + 5):
                blob_data = blob.get()
                if blob_data is not None:
                    envelopes = [TelemetryItem(x) for x in blob_data]
                    result = self._transmit(envelopes)
                    if result == ExportResult.FAILED_RETRYABLE:
                        blob.lease(1)
                        # Stop draining: the service is still under
                        # pressure.  Remaining blobs will be retried on
                        # the next successful export cycle, avoiding a
                        # burst of requests that re-triggers throttling.
                        break
                    blob.delete()
                else:
                    # If blob.get() returns None, delete the corrupted blob
                    if self._route is not None:
                        logger.error(
                            "Multi-endpoint routing: Deleting an unreadable retry blob. Check retry storage integrity.",
                        )
                    blob.delete()
                drained += 1

    def _handle_transmit_from_storage(self, envelopes: List[TelemetryItem], result: ExportResult) -> None:
        # self.storage is None only when the user opted out of offline storage (it is constructed
        # once at init and never nulled by the remote toggle, which only flips it active/inactive).
        storage = self.storage
        if storage:
            if result == ExportResult.FAILED_RETRYABLE:
                envelopes_to_store = [x.as_dict() for x in envelopes]
                if self._retry_after_delay_seconds is not None:
                    result_from_storage_put = storage.put(
                        envelopes_to_store, lease_period=self._retry_after_delay_seconds
                    )
                else:
                    result_from_storage_put = storage.put(envelopes_to_store)
                if self._route is not None and result_from_storage_put != StorageExportResult.LOCAL_FILE_BLOB_SUCCESS:
                    logger.error(
                        "Multi-endpoint routing: Could not store telemetry for retry. "
                        "Check storage permissions, storage_max_size, "
                        "and offline storage configuration."
                    )
                if self._should_collect_customer_sdkstats():
                    track_dropped_items_from_storage(result_from_storage_put, envelopes)
                self._retry_after_delay_seconds = None
            elif result == ExportResult.SUCCESS:
                # Try to send any cached events
                self._transmit_from_storage()

        else:
            if self._route is not None and result == ExportResult.FAILED_RETRYABLE:
                logger.error(
                    "Multi-endpoint routing: Retryable telemetry dropped because offline storage is disabled. "
                    "Enable offline storage."
                )
            # Track items that would have been retried but are dropped since client has local storage disabled
            if self._should_collect_customer_sdkstats():
                track_dropped_items(envelopes, DropCode.CLIENT_STORAGE_DISABLED)

    # pylint: disable=too-many-branches
    # pylint: disable=too-many-nested-blocks
    # pylint: disable=too-many-statements
    # pylint: disable=too-many-locals
    def _transmit(
        self, envelopes: List[TelemetryItem], _skip_rate_limit: bool = False, _redirect_count: int = 0
    ) -> ExportResult:
        # pylint: disable=protected-access
        """
        Transmit the data envelopes to the ingestion service.

        Returns an ExportResult, this function should never
        throw an exception.
        :param envelopes: The list of telemetry items to transmit.
        :type envelopes: list of ~azure.monitor.opentelemetry.exporter._generated.exporter.models.TelemetryItem
        :param _skip_rate_limit: Internal flag to skip rate limiting on recursive calls (e.g. redirects).
        :type _skip_rate_limit: bool
        :param _redirect_count: Number of redirects followed by this export chain.
        :type _redirect_count: int
        :return: The result of the export.
        :rtype: ~azure.monitor.opentelemetry.exporter.export._base._ExportResult
        """
        if len(envelopes) > 0:
            if self._route is not None and self.storage and self.storage._enabled and self.storage._active:
                remaining = self._route_retry_at - time.monotonic()
                if remaining > 0:
                    self._retry_after_delay_seconds = math.ceil(remaining)
                    logger.debug(
                        "Multi-endpoint routing: Deferring telemetry to offline storage "
                        "until the destination retry window expires.",
                    )
                    return ExportResult.FAILED_RETRYABLE
            # Client-side rate limiting: cap send rate to protect shared ingestion infrastructure.
            # Stats exporters bypass rate limiting to ensure observability data is not lost.
            # Skip rate limiting on recursive calls (e.g. 307/308 redirects) to avoid
            # double-consuming tokens for the same batch.
            if (
                not _skip_rate_limit
                and self._rate_limiter
                and not self._is_stats_exporter()
                and not self._is_customer_sdkstats_exporter()
            ):
                granted = self._rate_limiter.try_consume(len(envelopes))
                if self._route is not None and granted < len(envelopes):
                    logger.warning(
                        "Multi-endpoint routing: Rate limit reached; deferring telemetry for retry. "
                        "Check max_envelopes_per_second and offline storage capacity.",
                    )
                if granted == 0:
                    logger.warning(
                        "Rate limiter rejected entire batch of %d envelopes. Routing to local storage for retry.",
                        len(envelopes),
                    )
                    return ExportResult.FAILED_RETRYABLE
                if granted < len(envelopes):
                    # Send what we can, route the rest to local storage.
                    # We mutate the list in-place so that the caller's reference
                    # (used later in _handle_transmit_from_storage) only sees
                    # the admitted envelopes, preventing double-persist of the
                    # overflow on a subsequent retryable failure.
                    overflow = envelopes[granted:]
                    del envelopes[granted:]
                    logger.info(
                        "Rate limiter admitted %d of %d envelopes; %d envelopes deferred to local storage.",
                        granted,
                        granted + len(overflow),
                        len(overflow),
                    )
                    storage = self.storage
                    if storage:
                        storage_result = storage.put([x.as_dict() for x in overflow])
                        if self._route is not None and storage_result != StorageExportResult.LOCAL_FILE_BLOB_SUCCESS:
                            logger.error(
                                "Multi-endpoint routing: Could not store rate-limited telemetry. "
                                "Check storage permissions, storage_max_size, "
                                "and offline storage configuration."
                            )
                    else:
                        logger.warning(
                            "Rate limiter deferred %d envelopes but offline "
                            "storage is disabled; these envelopes are dropped.",
                            len(overflow),
                        )

            result = ExportResult.SUCCESS
            # Track whether or not exporter has successfully reached ingestion
            # Currently only used for statsbeat exporter to detect shutdown cases
            reach_ingestion = False
            start_time = time.time()
            final_result = None
            retry_after_delay_seconds = None
            resend_envelopes: List[TelemetryItem] = []
            try:
                track_result = self.client.track(
                    envelopes,
                    cls=lambda pipeline_response, deserialized, _: (
                        deserialized,
                        pipeline_response.http_response.headers,
                    ),
                )
                response_headers: Any = {}
                if isinstance(track_result, tuple) and len(track_result) == 2:
                    track_response, response_headers = track_result
                else:
                    track_response = track_result
                if not track_response.errors:  # 200
                    if not self._is_stats_exporter():
                        logger.info(
                            "Transmission succeeded: Item received: %s. Items accepted: %s",
                            track_response.items_received,
                            track_response.items_accepted,
                        )
                    if self._should_collect_stats():
                        _update_requests_map(_REQ_SUCCESS_NAME[1], 1)
                    reach_ingestion = True
                    result = ExportResult.SUCCESS

                    # Track successful items in customer sdkstats
                    if self._should_collect_customer_sdkstats():
                        track_successful_items(envelopes)
                else:  # 206
                    reach_ingestion = True
                    for error in track_response.errors:
                        status_code = error.status_code if isinstance(error.status_code, int) else "unknown"
                        # Check for sampling rejection - these should not be retried
                        # because the server will always reject them based on sampling rules
                        if _is_sampling_rejection(error.message):
                            if self._route is not None:
                                logger.info(
                                    "Multi-endpoint routing: Telemetry dropped by ingestion sampling.",
                                )
                            elif not self._is_stats_exporter():
                                logger.info(
                                    "Data dropped due to ingestion sampling: %s %s.",
                                    error.message,
                                    (envelopes[error.index] if error.index is not None else ""),
                                )
                        elif _is_retryable_code(error.status_code):
                            if error.status_code == 429 and response_headers != {}:
                                delay = _get_retry_delay_from_headers(response_headers)
                                if delay is not None and delay > 0:
                                    retry_after_delay_seconds = delay

                            resend_envelopes.append(envelopes[error.index])  # type: ignore
                            # Track retried items in customer sdkstats
                            if self._should_collect_customer_sdkstats():
                                track_retry_items(resend_envelopes, error)
                            if self._route is not None:
                                logger.warning(
                                    "Multi-endpoint routing: Ingestion rejected an item for retry. "
                                    "Check service availability and throttling. "
                                    "HTTP status: %s.",
                                    status_code,
                                )
                        else:
                            if not self._is_stats_exporter():
                                # Track dropped items in customer sdkstats, non-retryable scenario
                                if self._should_collect_customer_sdkstats():
                                    if (
                                        error is not None
                                        and hasattr(error, "index")
                                        and error.index is not None
                                        and isinstance(error.status_code, int)
                                    ):
                                        track_dropped_items([envelopes[error.index]], error.status_code)
                                if self._route is not None:
                                    logger.error(
                                        "Multi-endpoint routing: Ingestion rejected an item permanently. "
                                        "Check telemetry format and destination configuration. HTTP status: %s.",
                                        status_code,
                                    )
                                else:
                                    logger.error(
                                        "Data drop %s: %s %s.",
                                        error.status_code,
                                        error.message,
                                        (envelopes[error.index] if error.index is not None else ""),
                                    )
                    storage = self.storage
                    if storage and resend_envelopes:
                        envelopes_to_store = [x.as_dict() for x in resend_envelopes]
                        lease_period = (
                            retry_after_delay_seconds
                            if retry_after_delay_seconds is not None
                            else self._storage_min_retry_interval
                        )
                        result_from_storage = storage.put(envelopes_to_store, lease_period)
                        if (
                            self._route is not None
                            and result_from_storage != StorageExportResult.LOCAL_FILE_BLOB_SUCCESS
                        ):
                            logger.error(
                                "Multi-endpoint routing: Could not store rejected telemetry for retry. "
                                "Check storage permissions, "
                                "storage_max_size, and offline storage configuration."
                            )
                        if self._should_collect_customer_sdkstats():
                            track_dropped_items_from_storage(result_from_storage, resend_envelopes)
                    elif resend_envelopes:
                        # Track items that would have been retried but are dropped since client has local storage disabled
                        if self._route is not None:
                            logger.error(
                                "Multi-endpoint routing: Retryable telemetry dropped because offline storage is disabled. "
                                "Enable offline storage."
                            )
                        if self._should_collect_customer_sdkstats():
                            track_dropped_items(resend_envelopes, DropCode.CLIENT_STORAGE_DISABLED)
                    # Mark as not retryable because we already write to storage here
                    result = ExportResult.FAILED_NOT_RETRYABLE
            except HttpResponseError as response_error:
                if self._route is not None and not _is_redirect_code(response_error.status_code):
                    status_code = (
                        response_error.status_code if isinstance(response_error.status_code, int) else "unknown"
                    )
                    logger.error(
                        "Multi-endpoint routing: Ingestion returned HTTP status: %s. "
                        "Check destination configuration, authentication, service availability, and throttling.",
                        status_code,
                    )
                # HttpResponseError is raised when a response is received
                if _reached_ingestion_code(response_error.status_code):
                    reach_ingestion = True
                if _is_retryable_code(response_error.status_code):
                    if self._should_collect_stats():
                        _update_requests_map(_REQ_RETRY_NAME[1], value=response_error.status_code)
                    result = ExportResult.FAILED_RETRYABLE
                    # Log error for 401: Unauthorized, 403: Forbidden to assist with customer troubleshooting
                    if not self._is_stats_exporter():
                        if self._should_collect_customer_sdkstats():
                            track_retry_items(envelopes, response_error)
                        if response_error.status_code == 401 and self._route is None:
                            logger.error(
                                "Retryable server side error: %s. "
                                "Your Application Insights resource may be configured to use entra ID authentication. "
                                "Please make sure your application is configured to use the correct token credential.",
                                response_error.message,
                            )
                        elif response_error.status_code == 403 and self._route is None:
                            logger.error(
                                "Retryable server side error: %s. "
                                "Your application may be configured with a token credential "
                                "but your Application Insights resource may be configured incorrectly. Please make sure "
                                "your Application Insights resource has enabled entra Id authentication and "
                                "has the correct `Monitoring Metrics Publisher` role assigned.",
                                response_error.message,
                            )
                        elif response_error.status_code == 429:
                            headers = None
                            if response_error.response and response_error.response.headers:  # type: ignore
                                headers = response_error.response.headers  # type: ignore
                            retry_after_delay_seconds = _get_retry_delay_from_headers(headers)
                elif _is_throttle_code(response_error.status_code):
                    if self._should_collect_stats():
                        _update_requests_map(_REQ_THROTTLE_NAME[1], value=response_error.status_code)
                    result = ExportResult.FAILED_NOT_RETRYABLE

                    if not self._is_stats_exporter():
                        if self._should_collect_customer_sdkstats() and isinstance(response_error.status_code, int):
                            track_dropped_items(envelopes, response_error.status_code)
                elif _is_redirect_code(response_error.status_code):
                    result = self._handle_redirect(response_error, envelopes, _redirect_count + 1)
                    if self._route is not None:
                        retry_after_delay_seconds = self._retry_after_delay_seconds
                else:
                    # Any other status code counts as failure (non-retryable)
                    # 400 - Invalid - The server cannot or will not process the request due to the invalid telemetry (invalid data, iKey, etc.)
                    # 404 - Ingestion is allowed only from stamp specific endpoint - must update connection string
                    if self._should_collect_stats():
                        _update_requests_map(_REQ_FAILURE_NAME[1], value=response_error.status_code)
                    if not self._is_stats_exporter():
                        if self._route is None:
                            logger.error("Non-retryable server side error: %s.", response_error.message)
                        # Track dropped items in customer sdkstats, non-retryable scenario
                        if self._should_collect_customer_sdkstats() and isinstance(response_error.status_code, int):
                            track_dropped_items(envelopes, response_error.status_code)
                        if _is_invalid_code(response_error.status_code) and self._route is None:
                            # Shutdown statsbeat on invalid code from customer endpoint
                            # Import here to avoid circular dependencies
                            from azure.monitor.opentelemetry.exporter.statsbeat._statsbeat import (
                                shutdown_statsbeat_metrics,
                            )
                            from azure.monitor.opentelemetry.exporter.statsbeat.customer import (
                                shutdown_customer_sdkstats_metrics,
                            )

                            # permanent=True also covers SDKStats that has not started yet because it
                            # is still waiting for OneSettings, so it never starts for this key.
                            shutdown_statsbeat_metrics(permanent=True)
                            # Also shutdown customer sdkstats on invalid code
                            shutdown_customer_sdkstats_metrics()
                    result = ExportResult.FAILED_NOT_RETRYABLE
            except ServiceRequestError as request_error:
                # Errors when we're fairly sure that the server did not receive the
                # request, so it should be safe to retry.
                # ServiceRequestError is raised by azure.core for these cases
                if self._route is not None:
                    logger.warning(
                        "Multi-endpoint routing: Retrying a network request failure. "
                        "Check connectivity and destination configuration.",
                    )
                else:
                    logger.warning("Retrying due to server request error: %s.", request_error.message)

                # Track retry items in customer sdkstats for client-side exceptions
                if self._should_collect_customer_sdkstats():
                    track_retry_items(envelopes, request_error)

                if self._should_collect_stats():
                    exc_type = request_error.exc_type
                    if exc_type is None or exc_type is type(None):  # pylint: disable=unidiomatic-typecheck
                        exc_type = request_error.__class__.__name__  # type: ignore
                    _update_requests_map(_REQ_EXCEPTION_NAME[1], value=exc_type)
                result = ExportResult.FAILED_RETRYABLE
            except ServiceResponseError as response_error:
                # The request was sent but the client failed to receive a response
                # (e.g. read timeout).
                if self._route is not None:
                    logger.warning(
                        "Multi-endpoint routing: Retrying an incomplete response. "
                        "Check connectivity and service availability.",
                    )
                else:
                    logger.warning("Retrying due to server response error: %s.", response_error.message)

                # Track retry items in customer sdkstats for client-side exceptions
                if self._should_collect_customer_sdkstats():
                    track_retry_items(envelopes, response_error)

                if self._should_collect_stats():
                    exc_type = response_error.exc_type
                    if exc_type is None or exc_type is type(None):  # pylint: disable=unidiomatic-typecheck
                        exc_type = response_error.__class__.__name__  # type: ignore
                    _update_requests_map(_REQ_EXCEPTION_NAME[1], value=exc_type)
                result = ExportResult.FAILED_RETRYABLE
            except Exception as ex:
                if self._route is not None:
                    logger.error(
                        "Multi-endpoint routing: Telemetry dropped after an unexpected export failure. "
                        "Check exporter configuration.",
                    )
                else:
                    logger.exception(  # pylint: disable=do-not-log-exceptions-if-not-debug, do-not-use-logging-exception
                        "Envelopes could not be exported and are not retryable: %s.", ex
                    )

                # Track dropped items in customer sdkstats for general exceptions
                if self._should_collect_customer_sdkstats():
                    track_dropped_items(
                        envelopes,
                        DropCode.CLIENT_EXCEPTION,
                        _exception_categories.CLIENT_EXCEPTION.value,
                    )

                if self._should_collect_stats():
                    _update_requests_map(_REQ_EXCEPTION_NAME[1], value=ex.__class__.__name__)
                result = ExportResult.FAILED_NOT_RETRYABLE
            finally:
                if self._should_collect_stats():
                    end_time = time.time()
                    _update_requests_map("count", 1)
                    _update_requests_map(_REQ_DURATION_NAME[1], value=end_time - start_time)
                if self._is_statsbeat_initializing_state():
                    # Update statsbeat initial success state if reached ingestion
                    if reach_ingestion:
                        set_statsbeat_initial_success(True)
                    else:
                        # if didn't reach ingestion, increment and check if failure threshold
                        # has been reached during attempting statsbeat initialization
                        if increment_and_check_statsbeat_failure_count():
                            # Import here to avoid circular dependencies
                            from azure.monitor.opentelemetry.exporter.statsbeat._statsbeat import (
                                shutdown_statsbeat_metrics,
                            )

                            shutdown_statsbeat_metrics()
                            final_result = ExportResult.FAILED_NOT_RETRYABLE

                if final_result is None:
                    final_result = result
                if self._route is not None:
                    if final_result == ExportResult.FAILED_RETRYABLE or resend_envelopes:
                        delay = (
                            retry_after_delay_seconds
                            if retry_after_delay_seconds is not None
                            else self._storage_min_retry_interval
                        )
                        self._route_retry_at = max(self._route_retry_at, time.monotonic() + delay)
                    elif final_result == ExportResult.SUCCESS:
                        self._route_retry_at = 0.0
                if final_result == ExportResult.FAILED_RETRYABLE:
                    self._retry_after_delay_seconds = retry_after_delay_seconds
                else:
                    self._retry_after_delay_seconds = None
            return final_result

        # No spans to export
        return ExportResult.SUCCESS

    def _handle_redirect(
        self, error: HttpResponseError, envelopes: List[TelemetryItem], redirect_count: int
    ) -> ExportResult:
        # Serialize validation, both routes, and the matching retry, including
        # nested redirects, across customer exporters sharing Statsbeat.
        with self._redirect_lock:
            if redirect_count >= self.client._config.redirect_policy.max_redirects:  # pylint: disable=protected-access
                if self._route is not None:
                    message = (
                        "Multi-endpoint routing: Too many consecutive redirects. "
                        "Configure the correct HTTPS ingestion endpoint."
                    )
                else:
                    message = (
                        "Error sending telemetry because of circular redirects. "
                        "Please check the integrity of your connection string."
                    )
                if self._should_collect_stats():
                    _update_requests_map(_REQ_EXCEPTION_NAME[1], value="Circular Redirect")
            else:
                headers = getattr(error.response, "headers", None)
                location = headers.get("location") if headers else None
                try:
                    url = urlparse(location) if isinstance(location, str) else None
                    current_url = urlparse(self.client._config.host)  # pylint: disable=protected-access
                    if self._route is not None:
                        allowed = isinstance(location, str) and _is_trusted_routed_redirect(
                            self.client._config.host, location  # pylint: disable=protected-access
                        )
                    else:
                        allowed = (
                            url is not None
                            and url.scheme == "https"
                            and url.username is None
                            and url.password is None
                            and self._is_same_registered_domain(current_url.netloc, url.netloc)
                        )
                except ValueError:
                    allowed = False
                if allowed and url is not None:
                    endpoint = "{}://{}".format(url.scheme, url.netloc)
                    try:
                        # Report the route even while SDKStats is shut down (for example, disabled by
                        # OneSettings) or still waiting to start, so it starts on the latest redirect.
                        if self._should_route_stats():
                            get_statsbeat_manager()._update_endpoint(endpoint)  # pylint: disable=protected-access
                    except Exception:  # pylint: disable=broad-except
                        logger.warning("Failed to update Statsbeat after an ingestion redirect.", exc_info=True)
                        return ExportResult.FAILED_RETRYABLE
                    if self._route is not None:
                        self._routed_redirect_policy.redirect_url = location
                    self.client._config.host = endpoint  # pylint: disable=protected-access
                    if self._route is None:
                        self._endpoint = endpoint
                        self._region = _get_region_from_endpoint(endpoint)
                    return self._transmit(envelopes, _skip_rate_limit=True, _redirect_count=redirect_count)
                if self._route is not None:
                    message = (
                        "Multi-endpoint routing: Refusing an invalid or untrusted routed redirect. "
                        "Configure the correct HTTPS ingestion endpoint."
                    )
                else:
                    message = "Refusing invalid or untrusted ingestion redirect."

            if not self._is_stats_exporter():
                if self._should_collect_customer_sdkstats():
                    track_dropped_items(
                        envelopes, DropCode.CLIENT_EXCEPTION, _exception_categories.CLIENT_EXCEPTION.value
                    )
                logger.error(message)
            return ExportResult.FAILED_NOT_RETRYABLE

    def _statsbeat_configuration_callback(self, settings: Dict[str, str]) -> None:
        """Apply OneSettings configuration to SDKStats for this exporter.

        First runs when the initial OneSettings attempt completes, creating SDKStats with the configured
        destination or the built-in fallback, then on every later configuration change. Registered as a
        bound method so the configuration manager holds it weakly and does not keep the exporter alive.

        :param settings: OneSettings configuration, or an empty dictionary if the first attempt failed.
        :type settings: Dict[str, str]
        """
        from azure.monitor.opentelemetry.exporter.statsbeat._manager import StatsbeatConfig
        from azure.monitor.opentelemetry.exporter.statsbeat._statsbeat import get_statsbeat_configuration_callback

        # Read the effective endpoint after any redirects accepted while fetching config.
        with self._redirect_lock:
            get_statsbeat_configuration_callback(settings, StatsbeatConfig.from_exporter(self))

    # OneSettings configuration-change callback: toggles local (offline) storage.
    def _local_storage_configuration_callback(self, settings: Dict[str, str]) -> None:
        # pylint: disable=protected-access
        """Toggle local (offline) storage in response to a OneSettings configuration change.

        OneSettings acts as a remote kill-switch via the FEATURE_LOCAL_STORAGE feature flag:
        it can force storage off, and re-enable it only when the user did not explicitly opt out
        with ``disable_offline_storage=True``. A user opt-out is a hard gate that OneSettings can
        never override.

        :param settings: Configuration settings from OneSettings.
        :type settings: dict[str, str]
        """
        # The user's explicit opt-out is a hard gate - never override it.
        if self._disable_offline_storage:
            return
        local_storage_enabled = evaluate_feature(_ONE_SETTINGS_FEATURE_LOCAL_STORAGE, settings)
        # None means the flag is absent/invalid; leave the current storage state unchanged.
        if local_storage_enabled is None:
            return
        with self._route_lock:
            self._local_storage_enabled = local_storage_enabled
            if local_storage_enabled:
                self._enable_local_storage()
            else:
                self._disable_local_storage()
            for exporter in self._route_exporters.values():
                with exporter._transmit_lock:
                    exporter._local_storage_configuration_callback(settings)

    def _enable_local_storage(self) -> None:
        if self._route is None and self._instrumentation_key is None:
            return
        # Construct the local file storage once (on first enable / exporter init), then keep the
        # instance for the exporter's lifetime. A remote re-enable just flips the toggle back on
        # rather than recreating storage or its maintenance thread.
        if self.storage is not None:
            self.storage.enable()
            return
        if self._storage_directory is None:
            self._storage_directory = _get_storage_directory(self._instrumentation_key or "")
        storage_options: Dict[str, Any] = {}
        if self._route is not None:
            storage_options["capacity_path"] = os.path.dirname(self._storage_directory)
        self.storage = LocalFileStorage(  # pyright: ignore
            path=self._storage_directory,  # type: ignore
            max_size=self._storage_max_size,
            maintenance_period=self._storage_maintenance_period,
            retention_period=self._storage_retention_period,
            name="{} Storage".format(self.__class__.__name__),
            lease_period=self._storage_min_retry_interval,
            **storage_options,
        )

    def _disable_local_storage(self) -> None:
        # Flip the remote toggle off so put()/gets() no-op. The storage instance and its maintenance
        # thread are left running (torn down only at exporter shutdown), and any telemetry already
        # persisted to disk is left in place so it can still be retried if storage is re-enabled.
        if self.storage is not None:
            self.storage.disable()

    # check to see whether its the case of stats collection
    def _should_collect_stats(self):
        return self._should_route_stats() and not get_statsbeat_shutdown()

    # check whether this exporter's accepted redirects should update the SDKStats route. Unlike
    # _should_collect_stats, this ignores SDKStats shutdown so the route stays current while it is off.
    def _should_route_stats(self):
        return (
            self._route is None
            and self._instrumentation_key is not None
            and is_statsbeat_enabled()
            and not self._is_stats_exporter()
            and not self._is_customer_sdkstats_exporter()
            and not self._instrumentation_collection
        )

    # check to see whether its the case of customer sdkstats collection
    def _should_collect_customer_sdkstats(self):
        manager = get_customer_stats_manager()
        return (
            self._route is None
            and self._instrumentation_key is not None
            and manager.is_enabled
            and not manager.is_shutdown
            and not self._is_stats_exporter()
            and not self._is_customer_sdkstats_exporter()
            and not self._instrumentation_collection
        )

    # check to see if statsbeat is in "attempting to be initialized" state
    def _is_statsbeat_initializing_state(self):
        return self._is_stats_exporter() and not get_statsbeat_shutdown() and not get_statsbeat_initial_success()

    def _is_stats_exporter(self):
        return getattr(self, "_is_sdkstats", False)

    def _is_customer_sdkstats_exporter(self):
        return getattr(self, "_is_customer_sdkstats", False)

    # Keep the redirect safety checks as explicit early returns.
    # pylint: disable=too-many-return-statements
    def _is_same_registered_domain(self, current_netloc: str, redirect_netloc: str) -> bool:
        """Return True if the redirect target is safe to follow.

        Used to gate redirects so an attacker-controlled ``Location`` header
        cannot cause the exporter (and its credential-bearing pipeline) to
        send telemetry and the Authorization header to an unrelated host.

        A redirect is permitted only when the target equals the currently
        configured host exactly, or when both the current host and the
        redirect target are under trusted Azure Monitor ingestion host suffixes
        in the same cloud (see ``_ALLOWED_REDIRECT_DOMAIN_SUFFIX_GROUPS``). Customers
        with a custom (non-Azure) ingestion host will therefore not have
        server-issued cross-host redirects followed; such deployments should
        configure their proxy to terminate redirects locally.

        :param str current_netloc: The netloc of the currently-configured ingestion endpoint.
        :param str redirect_netloc: The netloc of the redirect target from the server's location header.
        :return: True if the redirect target is considered safe to follow.
        :rtype: bool
        """

        if not current_netloc or not redirect_netloc:
            return False
        try:
            current = urlparse("https://" + current_netloc)
            redirect = urlparse("https://" + redirect_netloc)
            if any(
                value is not None
                for value in (current.username, current.password, redirect.username, redirect.password)
            ):
                return False
            current_host = (current.hostname or "").rstrip(".")
            redirect_host = (redirect.hostname or "").rstrip(".")
            current_port = current.port if current.port is not None else 443
            redirect_port = redirect.port if redirect.port is not None else 443
        except ValueError:
            return False
        if not current_host or not redirect_host:
            return False
        if current_host == redirect_host:
            return current_port == redirect_port
        if current_port != 443 or redirect_port != 443:
            return False
        for group in _ALLOWED_REDIRECT_DOMAIN_SUFFIX_GROUPS:
            if any(current_host.endswith(suffix) for suffix in group) and any(
                redirect_host.endswith(suffix) for suffix in group
            ):
                return True
        return False


def _is_invalid_code(response_code: Optional[int]) -> bool:
    """Determine if response is a invalid response.

    :param int response_code: HTTP response code
    :return: True if response is a invalid response
    :rtype: bool
    """
    return response_code in _INVALID_STATUS_CODES


def _is_redirect_code(response_code: Optional[int]) -> bool:
    """Determine if response is a redirect response.

    :param int response_code: HTTP response code
    :return: True if response is a redirect response
    :rtype: bool
    """
    return response_code in _REDIRECT_STATUS_CODES


def _is_retryable_code(response_code: Optional[int]) -> bool:
    """Determine if response is retryable.

    :param int response_code: HTTP response code
    :return: True if response is retryable
    :rtype: bool
    """
    return response_code in _RETRYABLE_STATUS_CODES


def _is_throttle_code(response_code: Optional[int]) -> bool:
    """Determine if response is throttle response.

    :param int response_code: HTTP response code
    :return: True if response is throttle response
    :rtype: bool
    """
    return response_code in _THROTTLE_STATUS_CODES


def _reached_ingestion_code(response_code: Optional[int]) -> bool:
    """Determine if response indicates ingestion service has been reached.

    :param int response_code: HTTP response code
    :return: True if response indicates ingestion service has been reached
    :rtype: bool
    """
    return response_code in _REACHED_INGESTION_STATUS_CODES


def _is_sampling_rejection(message: Optional[str]) -> bool:
    """Determine if error message indicates ingestion-side sampling rejection.

    When the server rejects telemetry due to ingestion sampling, the error message
    will be "Telemetry sampled out." These items should not be retried or persisted
    because the server will always reject them based on sampling rules.

    :param str message: Error message from the server
    :return: True if the error indicates a sampling rejection
    :rtype: bool
    """
    if message is None:
        return False
    return message.lower() == "telemetry sampled out."


# mypy: disable-error-code="union-attr"
def _get_authentication_credential(
    **kwargs: Any,
) -> Optional[ManagedIdentityCredential]:
    if "credential" in kwargs:
        return kwargs.get("credential")
    auth_string = os.getenv(_APPLICATIONINSIGHTS_AUTHENTICATION_STRING, "")
    try:
        if _APPLICATIONINSIGHTS_AUTHENTICATION_STRING in os.environ:
            kv_pairs = auth_string.split(";")
            auth_string_d = dict(s.split("=") for s in kv_pairs)
            auth_string_d = {key.lower(): value for key, value in auth_string_d.items()}
            if "authorization" in auth_string_d and auth_string_d["authorization"] == "AAD":
                if "clientid" in auth_string_d:
                    credential = ManagedIdentityCredential(client_id=auth_string_d["clientid"])
                    return credential
                credential = ManagedIdentityCredential()
                return credential
    except ValueError as exc:
        logger.error(  # pylint: disable=do-not-log-exceptions-if-not-debug
            "APPLICATIONINSIGHTS_AUTHENTICATION_STRING, %s, has invalid format: %s",
            auth_string,
            exc,
        )
    except Exception as e:
        logger.error(  # pylint: disable=do-not-log-exceptions-if-not-debug
            "Failed to get authentication credential and enable AAD: %s", e
        )
    return None


def _validate_routing_policy_options(options: Dict[str, Any]) -> None:
    if options.get("authentication_policy") is not None:
        raise ValueError(
            "Custom authentication policies are not supported with multi-endpoint routing. "
            "Pass a token credential and use microsoft.ingestion_auth instead."
        )
    for name in _ROUTING_REUSED_NAMED_POLICY_OPTIONS:
        if isinstance(options.get(name), HTTPPolicy):
            raise ValueError(
                f"HTTPPolicy instances are not supported for {name} with multi-endpoint routing. "
                "Use a SansIOHTTPPolicy instance instead."
            )
    for name in ("per_call_policies", "per_retry_policies"):
        value = options.get(name)
        if value is None or isinstance(value, SansIOHTTPPolicy):
            continue
        if isinstance(value, HTTPPolicy):
            policies = (value,)
        else:
            try:
                policies = tuple(value)
            except TypeError:
                continue
            options[name] = policies
        if any(isinstance(policy, HTTPPolicy) for policy in policies):
            raise ValueError(
                "HTTPPolicy instances in per_call_policies or per_retry_policies are not supported "
                "with multi-endpoint routing. Use SansIOHTTPPolicy instances instead."
            )


def _get_storage_directory(instrumentation_key: str) -> str:
    """Return the deterministic local storage path for a given instrumentation key.

    On shared Linux hosts the first user to create ``/tmp/Microsoft/AzureMonitor`` can
    block others because the directory inherits that user's ``umask``. This is avoided by
    inserting a hash of the instrumentation key, user name, process name, and
    application directory, giving each user their own subdirectory, e.g.
    ``/tmp/Microsoft-AzureMonitor-1234...../opentelemetry-python-<ikey>``.

    :param str instrumentation_key: Application Insights instrumentation key.
    :return: Absolute path to the storage directory.
    :rtype: str
    """

    def _safe_psutil_call(func, default=""):
        try:
            return func() or default
        except psutil.Error:
            return default

    shared_root = tempfile.gettempdir()

    process = None
    try:
        process = psutil.Process()
    except psutil.Error:
        pass

    process_name = _safe_psutil_call(process.name) if process else ""
    candidate_path = _safe_psutil_call(process.cwd) if process else ""

    if not candidate_path:
        candidate_path = sys.argv[0] if sys.argv else ""

    try:
        application_directory = Path(candidate_path or ".").resolve()
    except Exception:
        application_directory = Path(shared_root)

    try:
        user_segment = getpass.getuser()
    except Exception:
        user_segment = ""

    hash_input = ";".join(
        [
            instrumentation_key,
            user_segment,
            process_name,
            os.fspath(application_directory),  # cspell:disable-line
        ]
    )
    subdirectory = _get_sha256_hash(hash_input)
    storage_directory = os.path.join(
        shared_root,
        _AZURE_TEMPDIR_PREFIX + subdirectory,
        _TEMPDIR_PREFIX + instrumentation_key,
    )
    return storage_directory


def _get_experimental_features() -> FrozenSet[str]:
    """Read and freeze the enabled features on the first internal lookup or exporter construction."""
    global _enabled_experimental_features  # pylint: disable=global-statement
    if _enabled_experimental_features is None:
        with _experimental_features_lock:
            if _enabled_experimental_features is None:
                requested_features = frozenset(
                    name.strip().lower()
                    for name in os.environ.get(_APPLICATIONINSIGHTS_EXPERIMENTAL_FEATURES, "").split(",")
                    if name.strip()
                )
                unknown_features = requested_features - _SUPPORTED_EXPERIMENTAL_FEATURES
                if unknown_features:
                    logger.warning(
                        "Ignoring unknown experimental features in %s: %s",
                        _APPLICATIONINSIGHTS_EXPERIMENTAL_FEATURES,
                        ", ".join(sorted(unknown_features)),
                    )
                enabled_features = requested_features & _SUPPORTED_EXPERIMENTAL_FEATURES
                if "gen_ai_input_output_limit_increase" in enabled_features:
                    set_statsbeat_gen_ai_input_output_limit_increase_feature_set()
                if "multi_endpoint_routing" in enabled_features:
                    set_statsbeat_multi_endpoint_routing_feature_set()
                _enabled_experimental_features = enabled_features
    return _enabled_experimental_features
