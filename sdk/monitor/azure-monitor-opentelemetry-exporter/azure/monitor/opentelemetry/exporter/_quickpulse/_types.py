# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
# pylint: disable=protected-access
from dataclasses import dataclass, fields
from typing import Dict, no_type_check

from opentelemetry._logs import LogRecord
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.semconv._incubating.attributes import messaging_attributes
from opentelemetry.semconv.attributes.db_attributes import (
    DB_OPERATION_NAME,
    DB_QUERY_TEXT,
    DB_SYSTEM_NAME,
)
from opentelemetry.semconv.attributes.http_attributes import (
    HTTP_REQUEST_METHOD,
    HTTP_RESPONSE_STATUS_CODE,
)
from opentelemetry.semconv.attributes.exception_attributes import (
    EXCEPTION_MESSAGE,
    EXCEPTION_STACKTRACE,
    EXCEPTION_TYPE,
)
from opentelemetry.semconv.attributes.rpc_attributes import RPC_SYSTEM_NAME
from opentelemetry.trace import SpanKind

from azure.monitor.opentelemetry.exporter.export.trace import _utils as trace_utils


@dataclass
class _TelemetryData:
    custom_dimensions: Dict[str, str]

    @staticmethod
    def _from_span(span: ReadableSpan):
        if span.kind in (SpanKind.SERVER, SpanKind.CONSUMER):
            return _RequestData._from_span(span)
        return _DependencyData._from_span(span)

    @staticmethod
    @no_type_check
    def _from_log_record(log_record: LogRecord):
        exc_type = log_record.attributes.get(EXCEPTION_TYPE)
        exc_message = log_record.attributes.get(EXCEPTION_MESSAGE)
        if exc_type is not None or exc_message is not None:
            return _ExceptionData._from_log_record(log_record)
        return _TraceData._from_log_record(log_record)


@dataclass
class _RequestData(_TelemetryData):
    duration: float
    success: bool
    name: str
    response_code: int
    url: str

    @staticmethod
    @no_type_check
    def _from_span(span: ReadableSpan):
        # Logic should match that of exporter to Breeze
        url = ""
        duration_ms = 0
        response_code = 0
        success = True
        attributes = {}
        if span.end_time and span.start_time:
            duration_ms = (span.end_time - span.start_time) / 1e9
        if span.attributes:
            attributes = span.attributes
            url = trace_utils._get_url_for_http_request(attributes)
            status_code = attributes.get(HTTP_RESPONSE_STATUS_CODE) or attributes.get("http.status_code")
            if status_code:
                try:
                    status_code = int(status_code)
                except ValueError:
                    status_code = 0
            else:
                status_code = 0
            success = span.status.is_ok and status_code and status_code not in range(400, 500)
            response_code = status_code
        return _RequestData(
            duration=duration_ms,
            success=success,
            name=span.name,
            response_code=response_code,
            url=url or "",
            custom_dimensions=attributes,
        )


@dataclass
class _DependencyData(_TelemetryData):
    duration: float
    success: bool
    name: str
    result_code: int
    target: str
    type: str
    data: str

    @staticmethod
    @no_type_check
    def _from_span(span: ReadableSpan):
        # Logic should match that of exporter to Breeze
        url = ""
        duration_ms = 0
        result_code = 0
        attributes = {}
        dependency_type = "InProc"
        data = ""
        target = ""
        if span.end_time and span.start_time:
            duration_ms = (span.end_time - span.start_time) / 1e9
        if span.attributes:
            attributes = span.attributes
            target = trace_utils._get_target_for_dependency_from_peer(attributes)
            messaging_system = attributes.get(messaging_attributes.MESSAGING_SYSTEM_NAME) or attributes.get(
                "messaging.system"
            )
            rpc_system = attributes.get(RPC_SYSTEM_NAME) or attributes.get("rpc.system")
            gen_ai_provider = trace_utils._get_gen_ai_provider(attributes)
            if span.kind is SpanKind.CLIENT:
                if HTTP_REQUEST_METHOD in attributes or "http.method" in attributes:
                    dependency_type = "HTTP"
                    url = trace_utils._get_url_for_http_dependency(attributes)
                    target, _ = trace_utils._get_target_and_path_for_http_dependency(
                        attributes,
                        url,
                    )
                    data = url
                elif DB_SYSTEM_NAME in attributes or "db.system" in attributes:
                    db_system = attributes.get(DB_SYSTEM_NAME) or attributes.get("db.system")
                    dependency_type = db_system
                    target = trace_utils._get_target_for_db_dependency(
                        target,
                        db_system,
                        attributes,
                    )
                    # Use query text when available, otherwise fall back to the operation name.
                    # Support both stable and deprecated semantic conventions.
                    if DB_QUERY_TEXT in attributes:
                        data = attributes[DB_QUERY_TEXT]
                    elif "db.statement" in attributes:
                        data = attributes["db.statement"]
                    elif DB_OPERATION_NAME in attributes:
                        data = attributes[DB_OPERATION_NAME]
                    elif "db.operation" in attributes:
                        data = attributes["db.operation"]
                elif messaging_system:
                    dependency_type = messaging_system
                    target = trace_utils._get_target_for_messaging_dependency(
                        target,
                        attributes,
                    )
                elif rpc_system:
                    dependency_type = rpc_system
                    target = trace_utils._get_target_for_rpc_dependency(
                        target,
                        attributes,
                    )
                elif gen_ai_provider:
                    dependency_type = gen_ai_provider
            elif span.kind is SpanKind.PRODUCER:
                dependency_type = "Queue Message"
                if messaging_system:
                    dependency_type += " | {}".format(messaging_system)
            else:
                dependency_type = "InProc"

        return _DependencyData(
            duration=duration_ms,
            success=span.status.is_ok,
            name=span.name,
            result_code=result_code,
            target=target,
            type=str(dependency_type),
            data=data,
            custom_dimensions=attributes,
        )


@dataclass
class _ExceptionData(_TelemetryData):
    message: str
    stack_trace: str

    @staticmethod
    @no_type_check
    def _from_log_record(log_record: LogRecord):
        return _ExceptionData(
            message=str(log_record.attributes.get(EXCEPTION_MESSAGE, "")),
            stack_trace=str(log_record.attributes.get(EXCEPTION_STACKTRACE, "")),
            custom_dimensions=log_record.attributes,
        )

    @staticmethod
    @no_type_check
    def _from_span_event(span_event: LogRecord):
        return _ExceptionData(
            message=str(span_event.attributes.get(EXCEPTION_MESSAGE, "")),
            stack_trace=str(span_event.attributes.get(EXCEPTION_STACKTRACE, "")),
            custom_dimensions=span_event.attributes,
        )


@dataclass
class _TraceData(_TelemetryData):
    message: str

    @staticmethod
    @no_type_check
    def _TraceData(log_record: LogRecord):
        return _TraceData(
            message=str(log_record.body),
            custom_dimensions=log_record.attributes,
        )

    @staticmethod
    @no_type_check
    def _from_log_record(log_record: LogRecord):
        return _TraceData(
            message=str(log_record.body),
            custom_dimensions=log_record.attributes,
        )


def _get_field_names(data_type: type):
    field_map = {}
    for field in fields(data_type):
        field_map[field.name.replace("_", "").lower()] = field.name
    return field_map


_DEPENDENCY_DATA_FIELD_NAMES = _get_field_names(_DependencyData)
_EXCEPTION_DATA_FIELD_NAMES = _get_field_names(_ExceptionData)
_REQUEST_DATA_FIELD_NAMES = _get_field_names(_RequestData)
_TRACE_DATA_FIELD_NAMES = _get_field_names(_TraceData)
_DATA_FIELD_NAMES = {
    _DependencyData: _DEPENDENCY_DATA_FIELD_NAMES,
    _ExceptionData: _EXCEPTION_DATA_FIELD_NAMES,
    _RequestData: _REQUEST_DATA_FIELD_NAMES,
    _TraceData: _TRACE_DATA_FIELD_NAMES,
}
_KNOWN_STRING_FIELD_NAMES = (
    "Url",
    "Name",
    "Target",
    "Type",
    "Data",
    "Message",
    "Exception.Message",
    "Exception.StackTrace",
)
