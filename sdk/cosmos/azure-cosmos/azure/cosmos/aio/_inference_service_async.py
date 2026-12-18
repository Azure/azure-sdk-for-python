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

import json
import os
from typing import Any, cast, Optional
from urllib.parse import urlparse

from azure.core import AsyncPipelineClient
from azure.core.exceptions import DecodeError, ServiceRequestError, ServiceResponseError
from azure.core.pipeline.policies import (AsyncRetryPolicy, ContentDecodePolicy,
                                          DistributedTracingPolicy, HeadersPolicy,
                                          NetworkTraceLoggingPolicy, UserAgentPolicy)
from azure.core.pipeline.transport import HttpRequest
from azure.core.utils import CaseInsensitiveDict

from ._inference_auth_policy_async import AsyncInferenceServiceBearerTokenPolicy
from .. import exceptions
from .._constants import _Constants as Constants
from .._diagnostic_logging import record_response, record_timeout
from .._cosmos_responses import CosmosDict
from .._response_decoding import decode_response_body_for_status
from ..http_constants import HttpHeaders


# cspell:ignore rerank reranker reranking
# pylint: disable=protected-access,line-too-long


class _InferenceRetryPolicy(AsyncRetryPolicy):
    """Retry connection failures, not HTTP responses from the ranking service."""

    closed = False

    async def send(self, request):
        """Send a reranking request.

        :param request: The request to send.
        :type request: ~azure.core.pipeline.PipelineRequest
        :return: The ranking service response.
        :rtype: ~azure.core.pipeline.PipelineResponse
        """
        settings = self.configure_retries(request.context.options)
        while not self.closed:
            try:
                response = await self.next.send(request)
            except (ServiceRequestError, ServiceResponseError) as exc:
                if isinstance(exc, ServiceResponseError):
                    # pylint: disable=networking-import-outside-azure-core-transport
                    from aiohttp.client_exceptions import ClientConnectionError
                    if not isinstance(exc.inner_exception, ClientConnectionError):
                        raise
                if self.closed or not self.increment(settings, response=request, error=exc):
                    raise
                await self.sleep(settings, request.context.transport)
            else:
                self.update_context(response.context, settings)
                return response
        raise RuntimeError("The Cosmos client is closed.")


class _InferenceService:
    """Internal client for inference service."""

    inference_service_default_scope = Constants.INFERENCE_SERVICE_DEFAULT_SCOPE

    def __init__(self, cosmos_client_connection):
        """Initialize inference service with credentials and endpoint information.

        :param cosmos_client_connection: Optional reference to cosmos client connection for accessing settings
        :type cosmos_client_connection: Optional[CosmosClientConnection]
        """
        self._client_connection = cosmos_client_connection
        self._aad_credentials = self._client_connection.aad_credentials
        self._token_scope = self.inference_service_default_scope

        semantic_reranking_inference_endpoint = os.environ.get(Constants.SEMANTIC_RERANKER_INFERENCE_ENDPOINT)

        if not semantic_reranking_inference_endpoint:
            raise ValueError(
                f"Set {Constants.SEMANTIC_RERANKER_INFERENCE_ENDPOINT} to the ranking service endpoint."
            )

        self._inference_endpoint = f"{semantic_reranking_inference_endpoint}/inference/semanticReranking"
        self._inference_request_timeout = self._client_connection.connection_policy.InferenceRequestTimeout
        self._inference_pipeline_client = self._create_inference_pipeline_client()

    def _create_inference_pipeline_client(self) -> AsyncPipelineClient:
        """Create a pipeline for inference requests.

        :returns: An AsyncPipelineClient configured for inference calls.
        :rtype: ~azure.core.AsyncPipelineClient
        """
        access_token = self._aad_credentials
        auth_policy = AsyncInferenceServiceBearerTokenPolicy(access_token, self._token_scope)

        self._retry_policy = _InferenceRetryPolicy(retry_total=3, retry_backoff_max=120, retry_backoff_factor=0.8)

        self._user_agent: str = self._client_connection._user_agent

        policies = [
            HeadersPolicy(),
            UserAgentPolicy(base_user_agent=self._get_user_agent()),
            ContentDecodePolicy(),
            self._retry_policy,
            auth_policy,
            NetworkTraceLoggingPolicy(),
            DistributedTracingPolicy(),
        ]

        return AsyncPipelineClient(
            base_url=self._inference_endpoint,
            policies=policies
        )

    def _get_user_agent(self) -> str:
        """Return the user agent string for inference pipeline.

        :returns: User agent string.
        :rtype: str
        """
        if self._client_connection and hasattr(self._client_connection, '_user_agent'):
            return self._client_connection._user_agent + "_inference"
        return "azure-cosmos-python-sdk-inference"

    def _get_ssl_verification_setting(self) -> bool:
        """Determine whether SSL verification should be enabled for inference endpoint.

        Certificate checks are turned off only when the endpoint host is localhost or 127.0.0.1.

        :returns: True if SSL verification is enabled, otherwise False.
        :rtype: bool
        """
        parsed = urlparse(self._inference_endpoint)
        return parsed.hostname not in ("localhost", "127.0.0.1")

    async def close(self) -> None:
        """Close the HTTP client used for semantic reranking."""
        self._retry_policy.closed = True
        await self._inference_pipeline_client.close()

    async def rerank(
        self,
        reranking_context: str,
        documents: list[str],
        semantic_reranking_options: Optional[dict[str, Any]] = None,
    ) -> CosmosDict:
        """Rerank documents using the semantic reranking service (async).

        :param str reranking_context: The context or query string to use for reranking the documents.
        :param list[str] documents: A list of documents (as strings) to be reranked.
        :param dict[str, Any] semantic_reranking_options: Optional dictionary of additional options to customize the semantic reranking process.

         Supported options:

         * **return_documents** (bool): Whether to return the document text in the response. If False, only scores and indices are returned. Default is True.
         * **top_k** (int): Maximum number of documents to return in the reranked results. If not specified, all documents are returned.
         * **batch_size** (int): Number of documents to process in each batch. Used for optimizing performance with large document sets.
         * **sort** (bool): Whether to sort the results by relevance score in descending order. Default is True.
         * **document_type** (str): Type of documents being reranked. Supported values are "string" and "json".
         * **target_paths** (str): If document_type is "json", the list of JSON paths to extract text from for reranking. Comma-separated string.

        :type semantic_reranking_options: Optional[dict[str, Any]]
        :returns: A CosmosDict containing the reranking results. The structure typically includes results list with reranked documents and their relevance scores. Each result contains index, relevance_score, and optionally document.
        :rtype: ~azure.cosmos.CosmosDict[str, Any]
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: If the semantic reranking operation fails.
        """
        try:
            body = {
                "query": reranking_context,
                "documents": documents,
            }

            if semantic_reranking_options:
                body.update(semantic_reranking_options)

            headers = {
                HttpHeaders.ContentType: "application/json"
            }

            request = HttpRequest(
                method="POST",
                url=self._inference_endpoint,
                headers=headers,
                data=json.dumps(body, separators=(",", ":"))
            )

            is_ssl_enabled = self._get_ssl_verification_setting()

            # Send request through the inference-specific pipeline
            record_timeout(self._inference_request_timeout)
            pipeline_response = await self._inference_pipeline_client._pipeline.run(
                request,
                connection_verify=is_ssl_enabled,
                connection_timeout=self._inference_request_timeout,
                read_timeout=self._inference_request_timeout,
            )
            response = pipeline_response.http_response
            response_headers = cast(CaseInsensitiveDict, response.headers)
            record_response(response.status_code, None, response_headers, None)

            data = response.body()
            if data:
                try:
                    data = decode_response_body_for_status(
                        data, response.status_code, "inference_request"
                    )
                except UnicodeDecodeError as decode_err:
                    # Only reachable when status is < 400 and strict decode
                    # is still in effect. ``decode_response_body_for_status``
                    # never lets malformed UTF-8 escape on status >= 400, and
                    # it honors REPLACE/IGNORE env fallback before this point.
                    # Surface as a typed SDK decode exception so wire status
                    # (e.g. 200) and response metadata are preserved verbatim;
                    # the decoder error remains available via __cause__.
                    raise DecodeError(
                        message="Failed to decode response body as UTF-8: {0}".format(decode_err.reason),
                        response=response,
                        error=decode_err,
                    ) from decode_err

            if response.status_code >= 400:
                raise exceptions.CosmosHttpResponseError(message=data, response=response)

            result = None
            if data:
                try:
                    result = json.loads(data)
                except Exception as e:
                    raise DecodeError(
                        message="Failed to decode JSON data: {}".format(e),
                        response=response,
                        error=e) from e

            return CosmosDict(result, response_headers=response_headers)

        except (ServiceRequestError, ServiceResponseError) as e:
            if self._retry_policy.closed:
                raise RuntimeError("The Cosmos client is closed.") from e
            raise exceptions.CosmosHttpResponseError(
                status_code=408,
                message="Inference Service Request Timeout",
                response=None
            ) from e
        except Exception as e:
            if self._retry_policy.closed and isinstance(e, (RuntimeError, ValueError)):
                raise RuntimeError("The Cosmos client is closed.") from e
            # ``DecodeError`` is a typed SDK exception (raised by the
            # decode wrap a few lines up, or by ``json.loads`` failures
            # below it) that already carries the original response and
            # the underlying decoder error via ``__cause__``. Treat it
            # the same as the Cosmos-typed exceptions and let it pass
            # through unchanged so its diagnostic context is preserved.
            if isinstance(e, (exceptions.CosmosHttpResponseError,
                              exceptions.CosmosResourceNotFoundError,
                              DecodeError)):
                raise
            raise exceptions.CosmosHttpResponseError(
                message=f"Semantic reranking failed: {str(e)}",
                response=None
            ) from e
