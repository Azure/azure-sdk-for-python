# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

from typing import Any, Awaitable, Callable, Mapping, Optional, Union
from urllib.parse import urlsplit

from azure.core.exceptions import AzureError, HttpResponseError
from azure.core.pipeline import AsyncPipeline, PipelineRequest, PipelineResponse
from azure.core.pipeline.policies import AsyncHTTPPolicy
from azure.core.pipeline.transport import AsyncHttpResponse as LegacyAsyncHttpResponse
from azure.core.rest import AsyncHttpResponse

from ._external_evaluation import (
    HTTPRequestType,
    PolicyTokenRequestContext,
    _API_VERSION,
    _acquisition_context,
    _acquisition_request,
    _acquisition_token,
    _denied,
    _eligible,
    _get_token,
    _missing_token_details,
    _replay_request,
    _validate_api_version,
)

AsyncHTTPResponseType = Union[LegacyAsyncHttpResponse, AsyncHttpResponse]


class AsyncExternalEvaluationPolicy(AsyncHTTPPolicy[HTTPRequestType, AsyncHTTPResponseType]):
    """Opt in to asynchronous ARM external evaluation using a dedicated pipeline.

    Use ``external_evaluation=True`` on the ARM client to configure acquisition.
    Manual insertion requires a separate async pipeline or an optional provider.
    Streaming bodies and automatic ChangeSafety integration are not supported.

    :param policy_token_provider: Async callback receiving an immutable operation
        context and returning the acquisition response.
    :type policy_token_provider: callable[
        [~azure.mgmt.core.policies.PolicyTokenRequestContext], Awaitable[Mapping[str, Any]]]
    :keyword acquisition_pipeline: A separate pipeline without external evaluation.
    :paramtype acquisition_pipeline: ~azure.core.pipeline.AsyncPipeline
    """

    def __init__(
        self,
        policy_token_provider: Optional[Callable[[PolicyTokenRequestContext], Awaitable[Mapping[str, Any]]]] = None,
        *,
        api_version: str = _API_VERSION,
        acquisition_pipeline: Optional[AsyncPipeline] = None,
    ) -> None:
        if policy_token_provider is not None and not callable(policy_token_provider):
            raise TypeError("policy_token_provider must be callable.")
        _validate_api_version(api_version)
        self._provider = policy_token_provider
        self._api_version = api_version
        self._acquisition_pipeline = acquisition_pipeline

    async def _acquire(
        self,
        request: PipelineRequest,
        context: PolicyTokenRequestContext,
        options: Mapping[str, Any],
        original_response: Any,
    ) -> str:
        acquisition = _acquisition_request(request, context, self._api_version, options)
        if self._acquisition_pipeline is None:
            raise ValueError("Use external_evaluation=True or supply a dedicated acquisition pipeline.")
        response = (
            await self._acquisition_pipeline.run(acquisition.http_request, **acquisition.context.options)
        ).http_response
        try:
            if isinstance(response, AsyncHttpResponse):
                await response.read()
            else:
                load_body = getattr(response, "load_body", None)
                if load_body is not None:
                    await load_body()
            return _acquisition_token(response, original_response)
        finally:
            await response.__aexit__(None, None, None)

    async def send(
        self, request: PipelineRequest[HTTPRequestType]
    ) -> PipelineResponse[HTTPRequestType, AsyncHTTPResponseType]:
        """Acquire and replay once without blocking synchronous acquisition.

        :param request: The pipeline request.
        :type request: ~azure.core.pipeline.PipelineRequest
        :return: The original response or the token-bound replay response.
        :rtype: ~azure.core.pipeline.PipelineResponse
        :raises ~azure.core.exceptions.HttpResponseError: If acquisition or evaluation fails.
        """
        options = dict(request.context.options)
        initially_eligible = _eligible(request.http_request)
        original_origin = urlsplit(request.http_request.url).netloc.lower()
        response = await self.next.send(request)
        http_request = request.http_request
        if (
            not initially_eligible
            or not _eligible(http_request)
            or response.http_response.status_code != 403
            or urlsplit(http_request.url).netloc.lower() != original_origin
        ):
            return response
        if isinstance(response.http_response, AsyncHttpResponse):
            await response.http_response.read()
        else:
            load_body = getattr(response.http_response, "load_body", None)
            if load_body is not None:
                await load_body()
        hints = _missing_token_details(response.http_response.text())
        if not hints:
            return response
        context = _acquisition_context(http_request, response.http_response, hints)
        try:
            token = (
                _get_token(await self._provider(context), response.http_response)
                if self._provider is not None
                else await self._acquire(request, context, options, response.http_response)
            )
        except AzureError as error:
            if isinstance(error, HttpResponseError) and error.response is response.http_response:
                raise
            raise _denied(
                response.http_response,
                "Policy-token acquisition failed; see the chained exception.",
            ) from error
        await response.http_response.__aexit__(None, None, None)
        request.http_request = _replay_request(http_request, context, token)
        request.context.options.update(permit_redirects=False, logging_enable=False)
        return await self.next.send(request)
