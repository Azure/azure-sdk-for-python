# coding=utf-8
# --------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.
# --------------------------------------------------------------------------

from importlib import import_module as _import_module
from typing import TYPE_CHECKING, Any

from ._version import VERSION

if TYPE_CHECKING:
    from azure.monitor.opentelemetry.exporter.export.logs._exporter import AzureMonitorLogExporter
    from azure.monitor.opentelemetry.exporter.export.metrics._exporter import AzureMonitorMetricExporter
    from azure.monitor.opentelemetry.exporter.export.trace._exporter import AzureMonitorTraceExporter
    from azure.monitor.opentelemetry.exporter.export.trace._rate_limited_sampling import RateLimitedSampler
    from azure.monitor.opentelemetry.exporter.export.trace._sampling import ApplicationInsightsSampler

__all__ = [
    "ApplicationInsightsSampler",
    "RateLimitedSampler",
    "AzureMonitorMetricExporter",
    "AzureMonitorLogExporter",
    "AzureMonitorTraceExporter",
]
__version__ = VERSION

_EXPORTS = {
    "ApplicationInsightsSampler": "azure.monitor.opentelemetry.exporter.export.trace._sampling",
    "RateLimitedSampler": "azure.monitor.opentelemetry.exporter.export.trace._rate_limited_sampling",
    "AzureMonitorMetricExporter": "azure.monitor.opentelemetry.exporter.export.metrics._exporter",
    "AzureMonitorLogExporter": "azure.monitor.opentelemetry.exporter.export.logs._exporter",
    "AzureMonitorTraceExporter": "azure.monitor.opentelemetry.exporter.export.trace._exporter",
}

if not TYPE_CHECKING:

    def __getattr__(name: str) -> Any:
        module_name = _EXPORTS.get(name)
        if module_name is not None:
            value = getattr(_import_module(module_name), name)
            globals()[name] = value
            return value
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
