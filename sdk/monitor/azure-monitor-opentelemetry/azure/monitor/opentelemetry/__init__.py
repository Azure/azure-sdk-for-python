# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License in the project root for
# license information.
# -------------------------------------------------------------------------

import os as _os
from importlib import import_module as _import_module
from typing import TYPE_CHECKING, Any

from ._version import VERSION

if TYPE_CHECKING:
    from azure.monitor.opentelemetry._configure import configure_azure_monitor

# Populate distro version env var so it flows to the exporter before any exporter submodule loads.
_os.environ["AZURE_MONITOR_DISTRO_VERSION"] = VERSION

__all__ = [
    "configure_azure_monitor",
]
__version__ = VERSION

if not TYPE_CHECKING:

    def __getattr__(name: str) -> Any:
        if name == "configure_azure_monitor":
            value = getattr(_import_module("azure.monitor.opentelemetry._configure"), name)
            globals()[name] = value
            return value
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
