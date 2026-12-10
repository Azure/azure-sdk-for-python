# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Log item operation diagnostics without changing the outcome of the operation."""

import logging


_LOGGER = logging.getLogger("azure.cosmos.diagnostics")


class ItemDiagnosticsLog:
    def __init__(self, defaults, kwargs, operation="read_item"):
        self.operation = operation
        self.logger = kwargs.get("logger", defaults.get("logger"))
        self.level = (logging.INFO if defaults.get("enable_diagnostics_logging") else
                      logging.DEBUG if kwargs.get("logging_enable", defaults.get("logging_enable")) else None)

    def log(self, response):
        if self.level is None or response.diagnostics is None:
            return
        try:
            logger = self.logger if self.logger is not None else _LOGGER
            if logger.isEnabledFor(self.level):
                logger.log(self.level, "Cosmos %s response status=%s diagnostics=%s",
                           self.operation, response.status_code, response.diagnostics,
                           extra={"operation_type": self.operation, "status_code": response.status_code,
                                  "sub_status_code": response.sub_status, "diagnostics": response.diagnostics})
        except Exception:  # pylint: disable=broad-exception-caught
            try:
                _LOGGER.warning("Cosmos diagnostic logging failed; the operation result is unchanged.")
            except Exception:  # pylint: disable=broad-exception-caught
                pass  # Customer log handlers must not replace the operation's exception.
