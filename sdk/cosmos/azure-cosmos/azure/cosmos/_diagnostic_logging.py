# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Log operation diagnostic summaries separately from HTTP requests."""

from __future__ import annotations

from dataclasses import dataclass, replace
import logging
from typing import Any, Mapping, Optional

from ._backend.contracts import BackendResponse

_LOGGER = logging.getLogger("azure.cosmos.diagnostics")


@dataclass(frozen=True)
class DiagnosticLogging:
    """Diagnostic logging settings for a client or an individual call."""

    logger: Optional[logging.Logger] = None
    enable_diagnostics_logging: bool = False
    logging_enable: bool = False

    def for_operation(self, options: Mapping[str, Any]) -> DiagnosticLogging:
        """Resolve per-call overrides without changing the client defaults.

        :param options: Call options that may override logger and logging_enable.
        :type options: Mapping[str, Any]
        :return: Existing configuration or a copy containing the supplied overrides.
        :rtype: DiagnosticLogging
        """
        if "logger" not in options and "logging_enable" not in options:
            return self
        return replace(
            self,
            logger=options.get("logger", self.logger),
            logging_enable=options.get("logging_enable", self.logging_enable),
        )

    @property
    def level(self) -> Optional[int]:
        """Return the log level for summaries.

        INFO when enable_diagnostics_logging is on, even if logging_enable is also on.
        DEBUG when only logging_enable is on. None when neither is on, so nothing is logged.

        :return: The log level, or None.
        :rtype: int or None
        """
        if self.enable_diagnostics_logging:
            return logging.INFO
        if self.logging_enable:
            return logging.DEBUG
        return None

    def record(self, operation: str, response: BackendResponse) -> None:
        """Log the summary if logging is on and the response has one.

        Extra fields on the log record let logging filters read the operation,
        status code, sub-status code and summary.

        :param str operation: Operation name included in the log record.
        :param response: Operation response containing status codes and an optional diagnostic summary.
        :type response: ~azure.cosmos._backend.contracts.BackendResponse
        """
        level = self.level
        logger = self.logger if self.logger is not None else _LOGGER
        if level is None or response.diagnostics is None or not logger.isEnabledFor(level):
            return
        diagnostics = str(response.diagnostics)
        logger.log(
            level,
            "Cosmos %s response status=%s diagnostics=%s",
            operation,
            response.status_code,
            diagnostics,
            extra={
                "operation_type": operation,
                "status_code": response.status_code,
                "sub_status_code": response.sub_status,
                "diagnostics": diagnostics,
            },
        )
