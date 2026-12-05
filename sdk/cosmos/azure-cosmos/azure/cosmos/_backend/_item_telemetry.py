# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Report item request diagnostics without changing the operation outcome."""

from contextvars import ContextVar
from functools import wraps
from inspect import iscoroutinefunction
import logging

from azure.core.settings import settings


_CALLER = ContextVar("cosmos_item_caller", default=None)
_LOGGER = logging.getLogger("azure.cosmos.diagnostics")
_PREFIX = "azure.cosmosdb.operation."


def _report(message):
    try:
        _LOGGER.warning(message)
    except Exception:
        pass  # Customer log handlers must not replace the operation's exception.


def _caller_context(kwargs):
    try:
        enabled = kwargs.get("tracing_options", {}).get("enabled")
        tracing_enabled = getattr(settings, "tracing_enabled", settings.tracing_implementation)
        if enabled is False or (enabled is None and not tracing_enabled()):
            return None
        from opentelemetry import trace

        return trace.get_current_span().get_span_context()
    except Exception:  # Tracing is optional.
        return None


def capture_item_caller(traced):
    """Capture the caller *outside* Azure Core's distributed tracing decorator.

    Core can suppress the operation span for a nested call. In that case,
    do not attach the request attempts to the application's span.
    """
    if iscoroutinefunction(traced):
        @wraps(traced)
        async def async_wrapper(*args, **kwargs):
            token = _CALLER.set(_caller_context(kwargs))
            try:
                return await traced(*args, **kwargs)
            finally:
                _CALLER.reset(token)

        return async_wrapper

    @wraps(traced)
    def wrapper(*args, **kwargs):
        token = _CALLER.set(_caller_context(kwargs))
        try:
            return traced(*args, **kwargs)
        finally:
            _CALLER.reset(token)

    return wrapper


class ItemTelemetry:
    def __init__(self, defaults, kwargs, container_link, operation="read_item"):
        self.operation = operation
        self.logger = kwargs.get("logger", defaults.get("logger"))
        self.level = (logging.INFO if defaults.get("enable_diagnostics_logging") else
                      logging.DEBUG if kwargs.get("logging_enable", defaults.get("logging_enable")) else None)
        self.parent = None
        caller = _CALLER.get()
        if caller is not None:
            try:
                from opentelemetry import trace

                parent = trace.get_current_span()
                if parent.is_recording() and parent.get_span_context() != caller:
                    self.attributes = {
                        **kwargs.get("tracing_attributes", defaults.get("tracing_attributes") or {}),
                        **kwargs.get("tracing_options", {}).get("attributes", {}),
                    }
                    parent.set_attribute("db.system.name", "azure.cosmosdb")
                    parent.set_attribute("db.operation.name", operation)
                    parts = container_link.strip("/").split("/")
                    if len(parts) == 4 and parts[::2] == ["dbs", "colls"]:
                        parent.set_attribute("db.namespace", parts[1])
                        parent.set_attribute("db.collection.name", parts[3])
                    self.parent = parent
            except Exception:
                _report("Cosmos could not capture the operation span; request attempts will not be traced.")

    def request_options(self, timeout):
        options = {"timeout_seconds": timeout} if timeout is not None else {}
        if self.parent is not None:
            options["include_attempts"] = True
        return options

    def response(self, raw):
        if self.parent is not None and isinstance(raw, tuple) and raw and isinstance(raw[0], tuple):
            if len(raw) == 2:
                self._attempts(raw[1])
            return raw[0]
        return raw

    def error(self, exc):
        if self.parent is not None:
            payload = BaseException.__dict__["__dict__"].__get__(exc).get("_cosmos_attempt_payload")
            self._attempts(payload)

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
        except Exception:
            _report("Cosmos diagnostic logging failed; the operation result is unchanged.")

    def _attempts(self, payload):
        if payload is None:
            return
        try:
            from opentelemetry import trace

            if not isinstance(payload, dict) or payload.get("schema_version") != 2 or payload.get("error") is not None:
                raise ValueError("Invalid diagnostics schema")
            attempts = payload["attempts"]
            if (not isinstance(attempts, list) or len(attempts) != payload["retained_request_count"]
                    or len(attempts) > payload["request_count"]):
                raise ValueError("Invalid diagnostics counts")
            parent = self.parent
            complete = payload["complete"]
            reasons = payload["incomplete_reasons"]
            if not isinstance(complete, bool) or not isinstance(reasons, list) or complete == bool(reasons):
                raise ValueError("Invalid diagnostics coverage")
            parent.set_attribute(_PREFIX + "diagnostics_complete", complete)
            if complete:
                parent.set_attribute(_PREFIX + "request_count", payload["request_count"])
                parent.set_attribute(_PREFIX + "retained_request_count", len(attempts))
            else:
                parent.set_attribute(_PREFIX + "diagnostics_incomplete_reasons", tuple(reasons))
            if payload.get("status_code") is not None:
                parent.set_attribute("db.response.status_code", str(payload["status_code"]))
            for key, attribute in (("sub_status_code", "azure.cosmosdb.response.sub_status_code"),
                                   ("machine_id", "azure.cosmosdb.machine_id"),
                                   ("request_charge", _PREFIX + "request_charge"),
                                   ("contacted_regions", _PREFIX + "contacted_regions")):
                if payload.get(key) is not None:
                    parent.set_attribute(attribute, payload[key])
            if payload.get("hedging_started"):
                for key in ("hedging_started", "hedge_region", "hedge_terminal_state", "requested_regions",
                            "requested_regions_total", "responded_regions", "responded_regions_total"):
                    if payload.get(key) is not None:
                        parent.set_attribute(_PREFIX + key, payload[key])
            tracer = trace.get_tracer("azure.cosmos")
            context = trace.set_span_in_context(parent)
            for row in attempts:
                if row["end_ns"] is None or row["end_ns"] < row["start_ns"]:
                    continue
                status = str(row["driver_status_code"])
                attributes = {**self.attributes, "db.system.name": "azure.cosmosdb",
                              "db.operation.name": row.get("operation_name") or self.operation,
                              "db.response.status_code": status, _PREFIX + "request_charge": row["request_charge"],
                              "azure.cosmosdb.request.execution_context": row["execution_context"]}
                for key, attribute in (("server_address", "server.address"),
                                       ("activity_id", "azure.cosmosdb.request.activity_id"),
                                       ("sub_status_code", "azure.cosmosdb.response.sub_status_code")):
                    if row.get(key) is not None:
                        attributes[attribute] = row[key]
                if row.get("region"):
                    attributes[_PREFIX + "contacted_regions"] = (row["region"],)
                if row["execution_context"] == "hedging":
                    attributes["azure.cosmosdb.request.hedge"] = True
                if row["failed"]:
                    attributes["error.type"] = status
                span = tracer.start_span("cosmosdb.request", context=context, kind=trace.SpanKind.CLIENT,
                                         start_time=row["start_ns"], attributes=attributes)
                try:
                    if row["failed"]:
                        span.set_status(trace.Status(trace.StatusCode.ERROR, "request failed"))
                finally:
                    span.end(end_time=row["end_ns"])
        except Exception:
            _report("Cosmos could not trace all request attempts; the operation result is unchanged.")
