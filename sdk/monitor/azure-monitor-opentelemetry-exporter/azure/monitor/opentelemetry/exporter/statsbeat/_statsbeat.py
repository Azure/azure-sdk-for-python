# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
import logging
from typing import Dict, Optional, TYPE_CHECKING

from azure.monitor.opentelemetry.exporter.statsbeat._manager import (
    StatsbeatConfig,
)
from azure.monitor.opentelemetry.exporter.statsbeat._state import (
    get_statsbeat_manager,
    set_statsbeat_permanently_disabled,
    set_statsbeat_shutdown,
)
from azure.monitor.opentelemetry.exporter._configuration._state import get_configuration_manager
from azure.monitor.opentelemetry.exporter._configuration._utils import evaluate_feature
from azure.monitor.opentelemetry.exporter._constants import _ONE_SETTINGS_FEATURE_SDK_STATS

if TYPE_CHECKING:
    from azure.monitor.opentelemetry.exporter.export._base import BaseExporter


logger = logging.getLogger(__name__)


# pyright: ignore
def collect_statsbeat_metrics(exporter: "BaseExporter") -> None:  # pyright: ignore
    manager = get_statsbeat_manager()
    config_manager = get_configuration_manager()
    if config_manager is None:
        config = StatsbeatConfig.from_exporter(exporter)
        if config:
            manager.initialize(config)
        return

    config_manager.register_callback(
        exporter._statsbeat_configuration_callback, wait_for_initial_fetch=True  # pylint: disable=protected-access
    )


def get_statsbeat_configuration_callback(settings: Dict[str, str], initial_config: Optional[StatsbeatConfig] = None):
    """Callback function invoked when configuration changes.

    This function handles dynamic enabling/disabling of statbeat based on configuration.
    Also updates statsbeat config if ingestion endpoint changes.

    :param settings: Configuration settings from onesettings. Empty when the first OneSettings
        attempt failed or returned no usable configuration.
    :type settings: Dict[str, str]
    :param initial_config: Configuration to use before the first SDKStats initialization.
    :type initial_config: Optional[StatsbeatConfig]
    """
    manager = get_statsbeat_manager()

    # Check if SDK stats should be enabled based on configuration. OneSettings settings must explicitly
    # enable FEATURE_SDK_STATS; a missing or unreadable value disables SDKStats.
    # Empty settings are the exception: they mean the first OneSettings attempt failed, and the spec
    # requires SDKStats to start with the built-in destination in that case.
    sdk_stats_enabled = evaluate_feature(_ONE_SETTINGS_FEATURE_SDK_STATS, settings)
    if not settings or sdk_stats_enabled:
        current_config = manager.get_current_config() or initial_config
        # Since config is preserved between shutdowns,
        # It will only be None if never initialized
        if not current_config:
            return
        # Get updated config from settings
        updated_config = StatsbeatConfig.from_config(current_config, settings)
        if updated_config:
            manager.initialize(updated_config)
    else:
        # Disable statsbeat
        manager.shutdown()


def shutdown_statsbeat_metrics(permanent: bool = False) -> bool:
    """Shut down SDKStats.

    :param permanent: Keep SDKStats off for the rest of the process. Used when the customer's ingestion
        endpoint rejects telemetry as invalid. Without it, a later OneSettings change can restart SDKStats.
    :type permanent: bool
    :return: True if running SDKStats was shut down, False if it was not running.
    :rtype: bool
    """
    if permanent:
        # SDKStats may still be waiting for the first OneSettings response, in which case the manager
        # has nothing to shut down and would not record anything. Record the decision first so the pending
        # OneSettings callback, or any later configuration change, cannot start SDKStats. Also set SHUTDOWN
        # so exporters stop collecting request statistics, as when a running SDKStats is shut down.
        set_statsbeat_permanently_disabled()
        set_statsbeat_shutdown(True)
    return get_statsbeat_manager().shutdown()
