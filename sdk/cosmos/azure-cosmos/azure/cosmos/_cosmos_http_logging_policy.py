# -*- coding: utf-8 -*-
# The MIT License (MIT)
# Copyright (c) 2014 Microsoft Corporation

# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:

# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.

# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.


"""Http Logging Policy for Azure SDK"""

import sys
import json
import logging
import time
import os
import urllib.parse
from logging import Logger
from typing import Optional, Union, TYPE_CHECKING, Set, Tuple, Type
import types

from azure.core.pipeline import PipelineRequest, PipelineResponse
from azure.core.pipeline.policies import HttpLoggingPolicy
from azure.core.exceptions import ServiceRequestError, ServiceResponseError

from .http_constants import HttpHeaders, _cosmos_allow_list
from .exceptions import CosmosHttpResponseError

if TYPE_CHECKING:
    from azure.core.rest import HttpRequest, HttpResponse, AsyncHttpResponse
    from azure.core.pipeline.transport import (  # pylint: disable=no-legacy-azure-core-http-response-import
        HttpRequest as LegacyHttpRequest,
        HttpResponse as LegacyHttpResponse,
        AsyncHttpResponse as LegacyAsyncHttpResponse,
    )
    from azure.core.pipeline.transport._base import _HttpResponseBase as LegacySansIOHttpResponse
    from azure.core.rest._rest_py3 import _HttpResponseBase as SansIOHttpResponse

HTTPRequestType = Union["LegacyHttpRequest", "HttpRequest"]
HTTPResponseType = Union["LegacyHttpResponse", "HttpResponse", "LegacyAsyncHttpResponse",
"AsyncHttpResponse", "SansIOHttpResponse", "LegacySansIOHttpResponse"]


def _redact_header(key: str, value: str) -> str:
    if key.lower() in _cosmos_allow_list:
        return value
    return HttpLoggingPolicy.REDACTED_PLACEHOLDER


def _format_error(payload: str) -> str:
    try:
        output = json.loads(payload)
        ret_str = "\n\t" + "Code: " + output['code'] + "\n"
        message = output["message"].replace("\r\n", "\n\t\t").replace(",", ",\n\t\t")
        ret_str += "\t" + message + "\n"
    except (json.JSONDecodeError, KeyError):
        try:
            ret_str = "\t" + payload.replace("\r\n", "\n\t\t").replace(",", ",\n\t\t") + "\n"
        except AttributeError:
            ret_str = str(payload)
    return ret_str


def _iter_loggers(logger):
    while logger:
        yield logger
        logger = logger.parent if logger.parent else None


class CosmosHttpLoggingPolicy(HttpLoggingPolicy):

    def __init__(
            self,
            logger: Optional[logging.Logger] = None,
            *,
            enable_diagnostics_logging: bool = False,
            **kwargs
    ):
        super().__init__(logger, **kwargs)
        self.logger: logging.Logger = logger or logging.getLogger("azure.cosmos._cosmos_http_logging_policy")
        self._enable_diagnostics_logging = enable_diagnostics_logging
        # The list of headers we do not want to log, it needs to be updated if any new headers should not be logged
        cosmos_allow_list = _cosmos_allow_list
        self.allowed_header_names = set(cosmos_allow_list)
        # For optimizing header redaction. We create the set with lower case allowed headers
        self.lower_case_allowed_header_names: Set[str] = {header.lower() for header in self.allowed_header_names}
        self.lower_case_allowed_query_params: Set[str] = {param.lower() for param in self.allowed_query_params}

    def _redact_query_param(self, key: str, value: str) -> str:
        return value if key.lower() in self.lower_case_allowed_query_params else HttpLoggingPolicy.REDACTED_PLACEHOLDER

    def _redact_header(self, key: str, value: str) -> str:
        return _redact_header(key, value)

    def on_request(
            # pylint: disable=too-many-return-statements, too-many-statements, too-many-nested-blocks, too-many-branches
            # pylint: disable=too-many-locals
            self, request: PipelineRequest[HTTPRequestType]
    ) -> None:
        """Logs HTTP method, url and headers.
        :param request: The PipelineRequest object.
        :type request: ~azure.core.pipeline.PipelineRequest
        """
        if self._enable_diagnostics_logging:

            http_request = request.http_request
            if "start_time" not in request.context:
                request.context["start_time"] = time.time()
            options = request.context.options
            # Get logger in my context first (request has been retried)
            # then read from kwargs (pop if that's the case)
            # then use my instance logger
            logger = request.context.setdefault("logger", options.pop("logger", self.logger))
            # If filtered is applied, and we are not calling on request from on response, just return to avoid logging
            # the request again
            filter_applied = any(
                bool(current_logger.filters) or any(bool(h.filters) for h in current_logger.handlers)
                for current_logger in _iter_loggers(logger))
            if filter_applied and 'logger_attributes' not in request.context:
                return
            operation_type = http_request.headers.get('x-ms-thinclient-proxy-operation-type', "")
            try:
                url = request.http_request.url
            except AttributeError:
                url = None
            database_name = None
            collection_name = None
            resource_type = http_request.headers.get('x-ms-thinclient-proxy-resource-type', "")
            if url:
                url_parts = url.split('/')
                if 'dbs' in url_parts:
                    dbs_index = url_parts.index('dbs')
                    if dbs_index + 1 < len(url_parts):
                        database_name = url_parts[url_parts.index('dbs') + 1]
                if 'colls' in url_parts:
                    colls_index = url_parts.index('colls')
                    if colls_index + 1 < len(url_parts):
                        collection_name = url_parts[url_parts.index('colls') + 1]

            if not logger.isEnabledFor(logging.INFO):
                return
            try:
                parsed_url = list(urllib.parse.urlparse(http_request.url))
                parsed_qp = urllib.parse.parse_qsl(parsed_url[4], keep_blank_values=True)
                filtered_qp = [(key, self._redact_query_param(key, value)) for key, value in parsed_qp]
                # 4 is query
                parsed_url[4] = "&".join(["=".join(part) for part in filtered_qp])
                redacted_url = urllib.parse.urlunparse(parsed_url)

                multi_record = os.environ.get(HttpLoggingPolicy.MULTI_RECORD_LOG, False)

                if filter_applied and 'logger_attributes' in request.context:
                    cosmos_logger_attributes = request.context['logger_attributes']
                    cosmos_logger_attributes['activity_id'] = http_request.headers.get(HttpHeaders.ActivityId, "")
                    cosmos_logger_attributes['is_request'] = True
                else:
                    cosmos_logger_attributes = {
                        'activity_id': http_request.headers.get(HttpHeaders.ActivityId, ""),
                        'duration': None,
                        'status_code': None,
                        'sub_status_code': None,
                        'verb': http_request.method,
                        'url': redacted_url,
                        'database_name': database_name,
                        'collection_name': collection_name,
                        'resource_type': resource_type,
                        'operation_type': operation_type,
                        'exception_type': "",
                        'is_request': True}

                if multi_record:
                    logger.info("Request URL: %r", redacted_url, extra=cosmos_logger_attributes)
                    logger.info("Request method: %r", http_request.method, extra=cosmos_logger_attributes)
                    logger.info("Request Activity ID: %r", http_request.headers.get(HttpHeaders.ActivityId, ""),
                                extra=cosmos_logger_attributes)
                    logger.info("Request headers:", extra=cosmos_logger_attributes)
                    for header, value in http_request.headers.items():
                        value = self._redact_header(header, value)
                        if value and value != HttpLoggingPolicy.REDACTED_PLACEHOLDER:
                            logger.info("    %r: %r", header, value, extra=cosmos_logger_attributes)
                    if isinstance(http_request.body, types.GeneratorType):
                        logger.info("File upload", extra=cosmos_logger_attributes)
                        return
                    try:
                        if isinstance(http_request.body, types.AsyncGeneratorType):
                            logger.info("File upload", extra=cosmos_logger_attributes)
                            return
                    except AttributeError:
                        pass
                    if http_request.body:
                        logger.info("A body is sent with the request", extra=cosmos_logger_attributes)
                        return
                    logger.info("No body was attached to the request", extra=cosmos_logger_attributes)
                    return
                log_string = "Request URL: '{}'".format(redacted_url)
                log_string += "\nRequest method: '{}'".format(http_request.method)
                log_string += "\nRequest Activity ID: '{}'".format(http_request.headers.get(HttpHeaders.ActivityId, ""))
                log_string += "\nRequest headers:"
                for header, value in http_request.headers.items():
                    value = self._redact_header(header, value)
                    if value and value != HttpLoggingPolicy.REDACTED_PLACEHOLDER:
                        log_string += "\n    '{}': '{}'".format(header, value)
                if isinstance(http_request.body, types.GeneratorType):
                    log_string += "\nFile upload"
                    logger.info(log_string, extra=cosmos_logger_attributes)
                    return
                try:
                    if isinstance(http_request.body, types.AsyncGeneratorType):
                        log_string += "\nFile upload"
                        logger.info(log_string, extra=cosmos_logger_attributes)
                        return
                except AttributeError:
                    pass
                if http_request.body:
                    log_string += "\nA body is sent with the request"
                    logger.info(log_string, extra=cosmos_logger_attributes)
                    return
                log_string += "\nNo body was attached to the request"
                logger.info(log_string, extra=cosmos_logger_attributes)
                request.context.pop("logger_attributes", None)

            except Exception as err:  # pylint: disable=broad-except
                logger.warning(  # pylint: disable=do-not-log-exceptions-if-not-debug
                    "Failed to log request: %s", repr(err))
            return
        super().on_request(request)

    def on_response(  # pylint: disable=too-many-statements, too-many-branches, too-many-locals
            self,
            request: PipelineRequest[HTTPRequestType],
            response: PipelineResponse[HTTPRequestType, HTTPResponseType],
    ) -> None:

        if self._enable_diagnostics_logging:
            context = request.context
            http_response = response.http_response
            headers = request.http_request.headers
            sub_status_str = http_response.headers.get("x-ms-substatus")
            sub_status_code: Optional[int] = int(sub_status_str) if sub_status_str else 0
            url_obj = request.http_request.url  # type: ignore[attr-defined, union-attr]
            duration = (time.time() - context["start_time"]) * 1000 \
                    if "start_time" in context else ""  # type: ignore[union-attr, arg-type]

            log_data = {"activity_id": headers.get(HttpHeaders.ActivityId, ""),
                        "duration": duration,
                        "status_code": http_response.status_code, "sub_status_code": sub_status_code,
                        "verb": request.http_request.method,
                        "operation_type": headers.get('x-ms-thinclient-proxy-operation-type', ""),
                        "url": str(url_obj), "database_name": "", "collection_name": "",
                        "resource_type": headers.get('x-ms-thinclient-proxy-resource-type', ""),
                        "exception_type": "",
                        "is_request": False}  # type: ignore[assignment]
            log_data["exception_type"] = CosmosHttpResponseError.__name__ if log_data["status_code"] and \
                                                                             isinstance(log_data["status_code"],
                                                                                        int) and log_data[
                                                                                 "status_code"] >= 400 else ""
            if log_data["url"]:
                url_parts: list[str] = log_data["url"].split('/')  # type: ignore[union-attr]
                if 'dbs' in url_parts:
                    dbs_index = url_parts.index('dbs')
                    if dbs_index + 1 < len(url_parts):
                        log_data["database_name"] = url_parts[dbs_index + 1]
                if 'colls' in url_parts:
                    colls_index = url_parts.index('colls')
                    if colls_index + 1 < len(url_parts):
                        log_data["collection_name"] = url_parts[colls_index + 1]

            options = context.options
            logger = context.setdefault("logger", options.pop("logger", self.logger))
            filter_applied = any(
                bool(current_logger.filters) or any(bool(h.filters) for h in current_logger.handlers)
                for current_logger in _iter_loggers(logger))
            if filter_applied:
                context["logger_attributes"] = log_data.copy()
                self.on_request(request)

            try:
                if not logger.isEnabledFor(logging.INFO):
                    return

                multi_record = os.environ.get(HttpLoggingPolicy.MULTI_RECORD_LOG, False)
                if multi_record:
                    logger.info("Response status: %r", log_data["status_code"], extra=log_data)
                    logger.info(
                        "\nResponse Activity ID: {}".format(http_response.headers.get(HttpHeaders.ActivityId,
                                                                                      log_data["activity_id"])),
                        extra=log_data)
                    logger.info("Response headers:", extra=log_data)
                    for res_header, value in http_response.headers.items():
                        value = self._redact_header(res_header, value)
                        if value and value != HttpLoggingPolicy.REDACTED_PLACEHOLDER:
                            logger.info("    %r: %r", res_header, value, extra=log_data)
                    if "start_time" in context and duration:
                        seconds = duration / 1000  # type: ignore[operator]
                        logger.info(f"Elapsed time in seconds: {seconds:.6f}".rstrip('0').rstrip('.'),
                                    extra=log_data)
                    else:
                        logger.info("Elapsed time in seconds: unknown", extra=log_data)
                    if isinstance(log_data["status_code"], int) and log_data["status_code"] >= 400:
                        logger.info("\nResponse error message: %r", _format_error(http_response.text()),
                                    extra=log_data)
                    return
                log_string = "\nResponse status: {}".format(log_data["status_code"])
                log_string += "\nResponse Activity ID: {}".format(http_response.headers.get(HttpHeaders.ActivityId, ""))
                log_string += "\nResponse headers:"
                for res_header, value in http_response.headers.items():
                    value = self._redact_header(res_header, value)
                    if value and value != HttpLoggingPolicy.REDACTED_PLACEHOLDER:
                        log_string += "\n    '{}': '{}'".format(res_header, value)
                if "start_time" in context and duration:
                    seconds = duration / 1000  # type: ignore[operator]
                    log_string += f"\nElapsed time in seconds: {seconds:.6f}".rstrip('0').rstrip('.')
                else:
                    log_string += "\nElapsed time in seconds: unknown"
                if isinstance(log_data["status_code"], int) and log_data["status_code"] >= 400:
                    log_string += "\nResponse error message: {}".format(_format_error(http_response.text()))
                logger.info(log_string, extra=log_data)
            except Exception as err:  # pylint: disable=broad-except
                logger.warning(  # pylint: disable=do-not-log-exceptions-if-not-debug
                    "Failed to log response: %s", repr(err), extra=log_data)
            return
        super().on_response(request, response)

    def on_exception( # pylint: disable=too-many-statements
            self,
            request: PipelineRequest[HTTPRequestType],
    ) -> None:

        """Handles exceptions raised during the pipeline request.

               Logs the exception details if diagnostics logging is enabled.
        :param request: The PipelineRequest object.
        :type request: ~azure.core.pipeline.PipelineRequest
        """

        exc_info: Tuple[
            Optional[Type[BaseException]], Optional[BaseException],
            Optional[types.TracebackType]] = sys.exc_info()

        if self._enable_diagnostics_logging and exc_info[0] in (CosmosHttpResponseError, ServiceRequestError,
                                                             ServiceResponseError):
            exc_type: Optional[Type[Union[CosmosHttpResponseError, ServiceRequestError,
            ServiceResponseError]]] = exc_info[0]  # type: ignore[assignment]
            exc_value: Optional[Union[CosmosHttpResponseError,
            ServiceRequestError, ServiceResponseError]] = exc_info[1]  # type: ignore[assignment]
            logger: Logger = self.logger
            filter_applied: bool = any(
                bool(current_logger.filters) or any(bool(h.filters) for h in current_logger.handlers)
                for current_logger in _iter_loggers(logger)
            )
            logger_attributes: dict = {}
            duration: Union[float, int, str] = ""
            context: dict = {}
            if request:
                logger = request.context.setdefault("logger", request.context.options.pop("logger", self.logger))
                filter_applied = any(
                    bool(current_logger.filters) or any(bool(h.filters) for h in current_logger.handlers)
                    for current_logger in _iter_loggers(logger))
                context = request.context
                duration = (time.time() - context["start_time"]) * 1000 \
                    if "start_time" in context else ""  # type: ignore[union-attr, arg-type]
                logger_attributes["duration"] = duration
                logger_attributes["activity_id"] = request.http_request.headers.get(HttpHeaders.ActivityId, "")
                logger_attributes["verb"] = request.http_request.method
                logger_attributes["url"] = request.http_request.url
                logger_attributes["operation_type"] = request.http_request.headers.get(
                    'x-ms-thinclient-proxy-operation-type')
                logger_attributes["resource_type"] = request.http_request.headers.get(
                    'x-ms-thinclient-proxy-resource-type')
                if logger_attributes["url"]:
                    url_parts = logger_attributes["url"].split('/')
                    if 'dbs' in url_parts:
                        dbs_index = url_parts.index('dbs')
                        if dbs_index + 1 < len(url_parts):
                            logger_attributes["database_name"] = url_parts[dbs_index + 1]
                    if 'colls' in url_parts:
                        colls_index = url_parts.index('colls')
                        if colls_index + 1 < len(url_parts):
                            logger_attributes["collection_name"] = url_parts[colls_index + 1]
            if exc_value:
                if hasattr(exc_value, 'status_code'):
                    logger_attributes["status_code"] = exc_value.status_code
                if hasattr(exc_value, 'sub_status'):
                    logger_attributes["sub_status_code"] = exc_value.sub_status
            logger_attributes["exception_type"] = exc_type.__name__ if exc_type else "UnknownException"
            if filter_applied:
                context["logger_attributes"] = logger_attributes.copy()
                self.on_request(request)
            log_string = "\nException without response occurred during the request processing."

            log_string += "\nActivity ID: {}".format(logger_attributes["activity_id"])

            if "start_time" in context and duration:
                seconds = duration / 1000  # type: ignore[operator]
                log_string += f"\nElapsed time in seconds from initial request: {seconds:.6f}".rstrip('0').rstrip('.')
            else:
                log_string += "\nElapsed time in seconds from initial request: unknown"
            log_string += "\nResponse status: {}".format(logger_attributes.get("status_code", ""))
            message = exc_value.message if hasattr(exc_value, 'message') else str(exc_value)  # type: ignore[union-attr]
            log_string += "\nResponse error message: {}".format(_format_error(message))
            logger.info(log_string, extra=logger_attributes)
        else:
            super().on_exception(request)
