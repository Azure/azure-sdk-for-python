# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

"""Experimental orchestration for ARM external evaluation."""

import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Optional, Union
from urllib.parse import urlsplit

from azure.core.exceptions import AzureError, HttpResponseError
from azure.core.pipeline import Pipeline, PipelineContext, PipelineRequest, PipelineResponse
from azure.core.pipeline.policies import HTTPPolicy
from azure.core.pipeline.transport import (
    HttpRequest as LegacyHttpRequest,
    HttpResponse as LegacyHttpResponse,
)
from azure.core.rest import HttpRequest, HttpResponse

from ..exceptions import ARMErrorFormat

_LOGGER = logging.getLogger(__name__)
_HEADER = "x-ms-policy-external-evaluations"
_SKIP_EXTERNAL_EVALUATION = "_external_evaluation_acquire"
_METHODS = frozenset(("PUT", "PATCH", "POST", "DELETE"))
_SUBSCRIPTION = re.compile(
    r"^/subscriptions/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})(?:/|$)",
    re.IGNORECASE,
)
_RESOURCE_GROUP = re.compile(r"^(/subscriptions/[0-9a-f-]{36}/resourceGroups/[^/]+)(?:/|$)", re.IGNORECASE)
_MANAGEMENT_GROUP = re.compile(r"^(/providers/Microsoft.Management/managementGroups/[^/]+)(?:/|$)", re.IGNORECASE)
_API_VERSION = "2026-07-01"
HTTPRequestType = Union[LegacyHttpRequest, HttpRequest]
HTTPResponseType = Union[LegacyHttpResponse, HttpResponse]


class PolicyTokenAcquisitionError(AzureError):
    """An acquisition failure chained beneath the original ARM denial.

    The response can be HTTP 2xx without a usable token. Its body is buffered.
    Do not log the response or value: acquisition traffic can contain tokens.

    :param response: The acquisition HTTP response, if available.
    :type response: object
    :param value: Parsed acquisition details, if available.
    :type value: object
    """

    def __init__(self, response: Any = None, value: Any = None) -> None:
        super().__init__("Policy-token acquisition did not return a valid token.")
        self.response = response
        self.value = value


def _scope_path(uri: str) -> Optional[str]:
    path = urlsplit(uri).path
    management_group = _MANAGEMENT_GROUP.match(path)
    if management_group:
        return management_group.group(1)
    subscription = _SUBSCRIPTION.match(path)
    if subscription:
        resource_group = _RESOURCE_GROUP.match(path)
        if resource_group:
            return resource_group.group(1)
        return "/subscriptions/" + subscription.group(1)
    return None


def _validate_api_version(api_version: str) -> None:
    if not isinstance(api_version, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:-preview)?", api_version):
        raise ValueError("Invalid policy-token API version.")


@dataclass(frozen=True)
class PolicyTokenRequestContext:
    """Immutable operation details passed to a policy-token provider.

    :param str uri: The complete URI of the guarded operation.
    :param str http_method: The HTTP method of the guarded operation.
    :param str subscription_id: The subscription ID, or empty for management-group scope.
    :param content: The exact UTF-8 JSON body, or None for a bodyless operation.
    :type content: bytes or None
    """

    uri: str
    http_method: str
    subscription_id: str
    content: Optional[bytes]

    def get_acquisition_url(self, api_version: str = _API_VERSION) -> str:
        """Select acquisition scope from the trusted original operation URL.

        :param str api_version: Policy API version.
        :return: Acquisition URL on the original ARM host.
        :rtype: str
        :raises ValueError: If the scope or API version is unsupported.
        """
        _validate_api_version(api_version)
        scope = _scope_path(self.uri)
        if scope is None:
            raise ValueError("Unsupported ARM acquisition scope.")
        url = urlsplit(self.uri)
        return "{}://{}{}/providers/Microsoft.Authorization/acquirePolicyToken?api-version={}".format(
            url.scheme, url.netloc, scope, api_version
        )

    def get_request_body(self) -> bytes:
        """Build the acquisition envelope without reserializing the operation body.

        :return: A JSON body suitable for ``policy_tokens.acquire(BytesIO(body))``.
        :rtype: bytes
        """
        operation = json.dumps({"uri": self.uri, "httpMethod": self.http_method}).encode("utf-8")
        if self.content:
            # Embed the original JSON value, not a parsed model or a JSON string.
            json.loads(self.content)
            operation = operation[:-1] + b',"content":' + self.content + b"}"
        return b'{"operation":' + operation + b"}"


def _eligible(request: HTTPRequestType) -> bool:
    url = urlsplit(request.url)
    return (
        request.method.upper() in _METHODS
        and _HEADER not in request.headers
        and url.scheme.lower() == "https"
        and url.hostname is not None
        and url.username is None
        and url.password is None
        and _scope_path(request.url) is not None
        and not url.path.lower().rstrip("/").endswith("/acquirepolicytoken")
    )


def _missing_token_details(text: str) -> list[Mapping[str, Any]]:
    try:
        payload = json.loads(text)
    except (ValueError, UnicodeError):
        _LOGGER.warning("Unable to parse the ARM policy response; external evaluation was not attempted.")
        return []
    if not isinstance(payload, Mapping):
        return []
    error = payload.get("error")
    if not isinstance(error, Mapping) or error.get("code") != "RequestDisallowedByPolicy":
        return []

    hints = []

    def collect(node: Mapping[str, Any]) -> bool:
        additional_info = node.get("additionalInfo", [])
        if not isinstance(additional_info, list):
            return False
        for entry in additional_info:
            if not isinstance(entry, Mapping):
                return False
            if entry.get("type") != "PolicyViolation":
                continue
            info = entry.get("info")
            evaluation = info.get("evaluationDetails") if isinstance(info, Mapping) else None
            hint = evaluation.get("missingPolicyTokenDetails") if isinstance(evaluation, Mapping) else None
            if not isinstance(hint, Mapping) or hint.get("shouldDeny") is not True:
                return False
            hints.append(hint)
        details = node.get("details", [])
        if not isinstance(details, list):
            return False
        for detail in details:
            if (
                not isinstance(detail, Mapping)
                or detail.get("code", "RequestDisallowedByPolicy") != "RequestDisallowedByPolicy"
                or not collect(detail)
            ):
                return False
        return True

    return hints if collect(error) else []


def _denied(response: Any, message: str) -> HttpResponseError:
    def error_format(payload: Mapping[str, Any]) -> ARMErrorFormat:
        error = ARMErrorFormat(payload)
        error.message = "{}\n{}".format(error.message or "", message)
        return error

    return HttpResponseError(message=message, response=response, error_format=error_format)


def _acquisition_context(
    request: HTTPRequestType, response: Any, hints: list[Mapping[str, Any]]
) -> PolicyTokenRequestContext:
    if any(hint.get("isChangeReferenceRequired", False) is not False for hint in hints):
        raise _denied(
            response,
            "External evaluation requires a change reference. Automatic ChangeSafety integration is not supported.",
        )
    body = request.content if isinstance(request, HttpRequest) else request.body
    if isinstance(body, str):
        body = body.encode("utf-8")
    if body is not None and not isinstance(body, bytes):
        raise _denied(
            response,
            "External evaluation supports only in-memory JSON bodies and bodyless operations.",
        )
    if body:
        content_type = request.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json" and not content_type.endswith("+json"):
            raise _denied(
                response,
                "External evaluation requires a JSON content type for requests with a body.",
            )
        try:
            json.loads(body)
        except (ValueError, UnicodeError) as error:
            raise _denied(response, "External evaluation requires a valid UTF-8 JSON body.") from error
        try:
            body.decode("utf-8")
        except UnicodeError as error:
            raise _denied(response, "External evaluation requires a valid UTF-8 JSON body.") from error
    match = _SUBSCRIPTION.match(urlsplit(request.url).path)
    return PolicyTokenRequestContext(request.url, request.method, match.group(1) if match else "", body)


def _get_token(result: Any, response: Any, acquisition_response: Any = None) -> str:
    token = result.get("token") if isinstance(result, Mapping) else None
    if not isinstance(token, str) or not token.strip() or "\r" in token or "\n" in token:
        raise _denied(
            response, "Policy-token acquisition did not return a valid token."
        ) from PolicyTokenAcquisitionError(acquisition_response, result)
    return token


def _acquisition_request(
    request: PipelineRequest, context: PolicyTokenRequestContext, api_version: str, options: Mapping[str, Any]
) -> PipelineRequest:
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    body = context.get_request_body()
    url = context.get_acquisition_url(api_version)
    http_request: HTTPRequestType
    if isinstance(request.http_request, HttpRequest):
        http_request = HttpRequest("POST", url, headers=headers, content=body)
    else:
        http_request = LegacyHttpRequest("POST", url, headers=headers, data=body)
    acquisition_options = dict(options)
    for name in ("raw_response_hook", "raw_request_hook", "request_id"):
        acquisition_options.pop(name, None)
    acquisition_options.update(
        stream=False,
        logging_enable=False,
        permit_redirects=False,
        **{_SKIP_EXTERNAL_EVALUATION: True},
    )
    return PipelineRequest(http_request, PipelineContext(request.context.transport, **acquisition_options))


def _acquisition_token(acquisition_response: Any, original_response: Any) -> str:
    try:
        value = json.loads(acquisition_response.text())
    except (ValueError, UnicodeError):
        value = None
    if not 200 <= acquisition_response.status_code < 300:
        raise _denied(original_response, "Policy-token acquisition failed; see the chained response.") from (
            PolicyTokenAcquisitionError(acquisition_response, value)
        )
    return _get_token(value, original_response, acquisition_response)


def _replay_request(request: HTTPRequestType, context: PolicyTokenRequestContext, token: str) -> HTTPRequestType:
    headers = dict(request.headers)
    headers[_HEADER] = token
    if context.content is not None:
        headers["Content-Length"] = str(len(context.content))
    if isinstance(request, HttpRequest):
        return HttpRequest(context.http_method, context.uri, headers=headers, content=context.content)
    return LegacyHttpRequest(context.http_method, context.uri, headers=headers, data=context.content)


class ExternalEvaluationPolicy(HTTPPolicy[HTTPRequestType, HTTPResponseType]):
    """Orchestrate ARM external evaluation by re-entering the ARM pipeline.

    Enabled by default on SDK-built ARM clients; pass ``disable_external_evaluation=True``
    to opt out. Manual insertion requires an ``acquisition_pipeline`` or an optional
    provider. Only in-memory JSON and bodyless write requests are supported.
    ChangeSafety is not automated.

    :param policy_token_provider: Optional callback returning the opaque ``token``.
    :type policy_token_provider: callable[
        [~azure.mgmt.core.policies.PolicyTokenRequestContext], Mapping[str, Any]]
    :keyword acquisition_pipeline: Pipeline used to send ``acquirePolicyToken`` requests.
        May be the same ARM pipeline; external evaluation is bypassed during acquisition.
    :paramtype acquisition_pipeline: ~azure.core.pipeline.Pipeline
    """

    def __init__(
        self,
        policy_token_provider: Optional[Callable[[PolicyTokenRequestContext], Mapping[str, Any]]] = None,
        *,
        api_version: str = _API_VERSION,
        acquisition_pipeline: Optional[Pipeline] = None,
        _pipeline_getter: Optional[Callable[[], Optional[Pipeline]]] = None,
    ) -> None:
        if policy_token_provider is not None and not callable(policy_token_provider):
            raise TypeError("policy_token_provider must be callable.")
        _validate_api_version(api_version)
        self._provider = policy_token_provider
        self._api_version = api_version
        self._acquisition_pipeline = acquisition_pipeline
        self._pipeline_getter = _pipeline_getter

    def _resolve_acquisition_pipeline(self) -> Pipeline:
        pipeline = self._acquisition_pipeline
        if pipeline is None and self._pipeline_getter is not None:
            pipeline = self._pipeline_getter()
        if pipeline is None:
            raise ValueError("Use an ARM client with external evaluation enabled or supply an acquisition pipeline.")
        return pipeline

    def _acquire(
        self,
        request: PipelineRequest,
        context: PolicyTokenRequestContext,
        options: Mapping[str, Any],
        original_response: Any,
    ) -> str:
        acquisition = _acquisition_request(request, context, self._api_version, options)
        pipeline = self._resolve_acquisition_pipeline()
        response = pipeline.run(acquisition.http_request, **acquisition.context.options).http_response
        try:
            if isinstance(response, HttpResponse):
                response.read()
            return _acquisition_token(response, original_response)
        finally:
            if isinstance(response, HttpResponse):
                response.close()

    def send(self, request: PipelineRequest[HTTPRequestType]) -> PipelineResponse[HTTPRequestType, HTTPResponseType]:
        """Acquire and replay once when ARM reports a missing policy token.

        :param request: The pipeline request.
        :type request: ~azure.core.pipeline.PipelineRequest
        :return: The original response or the response from the token-bound replay.
        :rtype: ~azure.core.pipeline.PipelineResponse
        :raises ~azure.core.exceptions.HttpResponseError: If acquisition or evaluation fails.
        """
        if request.context.options.pop(_SKIP_EXTERNAL_EVALUATION, False):
            return self.next.send(request)
        options = dict(request.context.options)
        initially_eligible = _eligible(request.http_request)
        original_origin = urlsplit(request.http_request.url).netloc.lower()
        response = self.next.send(request)
        http_request = request.http_request
        if (
            not initially_eligible
            or not _eligible(http_request)
            or response.http_response.status_code != 403
            or urlsplit(http_request.url).netloc.lower() != original_origin
        ):
            return response
        if isinstance(response.http_response, HttpResponse):
            response.http_response.read()
        hints = _missing_token_details(response.http_response.text())
        if not hints:
            return response
        context = _acquisition_context(http_request, response.http_response, hints)
        try:
            token = (
                _get_token(self._provider(context), response.http_response)
                if self._provider is not None
                else self._acquire(request, context, options, response.http_response)
            )
        except AzureError as error:
            if isinstance(error, HttpResponseError) and getattr(error, "response", None) is response.http_response:
                raise
            raise _denied(
                response.http_response,
                "Policy-token acquisition failed; see the chained exception.",
            ) from error
        request.http_request = _replay_request(http_request, context, token)
        # Do not forward the token through a redirect or expose it in debug body/header logs.
        request.context.options.update(permit_redirects=False, logging_enable=False)
        return self.next.send(request)
