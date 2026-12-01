# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Configure and share the semantic reranking service for a client."""

from dataclasses import dataclass
from threading import Lock
from typing import Callable, Generic, Optional, TypeVar, Union

from urllib3.util.retry import Retry

from azure.core.credentials import TokenCredential
from azure.core.credentials_async import AsyncTokenCredential
from azure.core.pipeline.policies import AsyncHTTPPolicy, HTTPPolicy

from .exceptions import CosmosHttpResponseError
from .http_constants import StatusCodes

_ServiceT = TypeVar("_ServiceT")
_CredentialT = TypeVar("_CredentialT", TokenCredential, AsyncTokenCredential)


@dataclass(frozen=True)
class InferenceClientSettings(Generic[_CredentialT]):
    """Credentials and request settings for semantic reranking."""

    aad_credentials: Optional[_CredentialT]
    request_timeout: float
    retry_configuration: Optional[Union[HTTPPolicy, AsyncHTTPPolicy, int, Retry]]
    user_agent: str
    enable_diagnostics_logging: bool


# Internal helper, not a public service client, so the public-client pylint rules do not apply.
class InferenceClient(Generic[_CredentialT, _ServiceT]):  # pylint: disable=client-accepts-api-version-keyword
    """Create the inference service the first time it is needed.

    One service is shared by every database and container object of the same client.
    """

    def __init__(  # pylint: disable=missing-client-constructor-parameter-credential,missing-client-constructor-parameter-kwargs
        self,
        settings: InferenceClientSettings[_CredentialT],
        service_factory: Callable[[InferenceClientSettings[_CredentialT]], _ServiceT],
    ) -> None:
        self._settings: InferenceClientSettings[_CredentialT] = settings
        self._service_factory: Callable[[InferenceClientSettings[_CredentialT]], _ServiceT] = service_factory
        self._service: Optional[_ServiceT] = None
        self._lock = Lock()

    def get_service(self) -> Optional[_ServiceT]:
        """Return the inference service, creating it on the first call.

        :return: The service, or None when the client has no Microsoft Entra ID credential.
        :rtype: object or None
        :raises ~azure.cosmos.exceptions.CosmosHttpResponseError: Status 400 if initialization
            fails with a ValueError, for example when the service endpoint is not configured.
        """
        if self._service is None and self._settings.aad_credentials:
            with self._lock:
                if self._service is None:
                    try:
                        self._service = self._service_factory(self._settings)
                    except ValueError as exc:
                        raise CosmosHttpResponseError(
                            message=f"Failed to initialize inference service: {exc}",
                            response=None,
                            status_code=StatusCodes.BAD_REQUEST,
                        ) from exc
        return self._service
