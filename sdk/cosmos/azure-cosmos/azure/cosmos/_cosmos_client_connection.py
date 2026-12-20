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

"""Client-wide settings shared by the database, container and item objects."""
import threading
import uuid
from typing import Any, Optional, Union

from typing_extensions import TypedDict

from azure.core.credentials import TokenCredential
from azure.core.utils import CaseInsensitiveDict

from . import _utils
from . import http_constants
from ._availability_strategy_config import CrossRegionHedgingStrategy, validate_client_hedging_strategy
from ._backend.item_client import ItemOperationClient
from ._diagnostic_logging import DiagnosticLogging
from ._inference_service import _InferenceService
from .documents import ConnectionPolicy


class CredentialDict(TypedDict, total=False):
    masterKey: str
    clientSecretCredential: TokenCredential


class CosmosClientConnection:  # pylint: disable=too-many-instance-attributes
    """Holds the account address, credential and client-wide settings.

    This object sends no requests. Operations read their settings from it.
    """

    def __init__(
        self,
        url_connection: str,
        auth: CredentialDict,
        item_client: ItemOperationClient,
        connection_policy: Optional[ConnectionPolicy] = None,
        availability_strategy: Union[bool, dict[str, Any]] = False,
        enable_compact_utf8_item_writes: bool = False,
        **kwargs: Any
    ) -> None:
        """
        :param str url_connection: The account URL.
        :param dict auth: Contains 'masterKey', the account key, or 'clientSecretCredential',
            a Microsoft Entra token credential.
        :param item_client: Runs the operations for this client.
        :type item_client: ~azure.cosmos._backend.item_client.ItemOperationClient
        :param documents.ConnectionPolicy connection_policy: The connection policy for the client.
        :param availability_strategy: The settings for sending a read to another region when the
            first region is slow.
        :type availability_strategy: Union[bool, dict[str, Any]]
        :param bool enable_compact_utf8_item_writes: Whether item write bodies use compact UTF-8.
        :keyword int throughput_bucket: The throughput bucket for every request from this client.
        :keyword Literal["High", "Low"] priority: The priority for every request from this client.
        :keyword str user_agent_suffix: Text added to the end of the user agent.
        :keyword logging.Logger logger: Logger for operation and page summaries. Defaults to
            ``azure.cosmos.diagnostics``.
        :keyword diagnostics_handler: Synchronous function that receives diagnostics for each
            completed operation or page fetch, independently of logging.
        :kwtype diagnostics_handler: Callable[[~azure.cosmos.diagnostics.CosmosDiagnostics], None]
        """
        self._enable_compact_utf8_item_writes = _utils._validate_enable_compact_utf8_item_writes(
            enable_compact_utf8_item_writes
        )
        self.client_id = str(uuid.uuid4())
        self.url_connection = url_connection
        self.item_client = item_client
        self.availability_strategy: Optional[CrossRegionHedgingStrategy] = \
            validate_client_hedging_strategy(availability_strategy)
        self.master_key: Optional[str] = auth.get("masterKey")
        self.aad_credentials: Optional[TokenCredential] = auth.get("clientSecretCredential")
        self.connection_policy = connection_policy or ConnectionPolicy()
        self.__container_properties_cache: dict[str, dict[str, Any]] = {}
        self.default_headers = CaseInsensitiveDict({
            http_constants.HttpHeaders.CacheControl: "no-cache",
            http_constants.HttpHeaders.Version: http_constants.Versions.CurrentVersion,
            http_constants.HttpHeaders.IsContinuationExpected: False,
        })
        throughput_bucket = kwargs.pop("throughput_bucket", None)
        if throughput_bucket is not None:
            self.default_headers[http_constants.HttpHeaders.ThroughputBucket] = throughput_bucket
        priority = kwargs.pop("priority", None)
        if priority:
            self.default_headers[http_constants.HttpHeaders.PriorityLevel] = priority
        # The headers of the latest response from the service.
        self.last_response_headers: CaseInsensitiveDict = CaseInsensitiveDict()
        self._user_agent: str = _utils.get_user_agent(kwargs.pop("user_agent_suffix", None))
        self._diagnostic_logging = DiagnosticLogging(
            kwargs.pop("logger", None), kwargs.pop("diagnostics_handler", None)
        )
        self._inference_service: Optional[_InferenceService] = None
        self._inference_service_lock = threading.Lock()
        self._closed = False

    @property
    def _container_properties_cache(self) -> dict[str, dict[str, Any]]:
        """The saved container properties, keyed by container link and by resource ID.

        :returns: The container properties cache for the client.
        :rtype: dict[str, dict[str, Any]]
        """
        return self.__container_properties_cache

    def _set_container_properties_cache(self, container_link: str, properties: Optional[dict[str, Any]]) -> None:
        """Save the properties of one container.

        :param str container_link: The container link, used as a cache key.
        :param properties: The container properties to save. The resource ID is also used as a key.
        :type properties: Optional[dict[str, Any]]
        """
        if properties:
            self.__container_properties_cache[container_link] = properties
            self.__container_properties_cache[properties["_rid"]] = properties
        else:
            self.__container_properties_cache[container_link] = {}

    def _get_inference_service(self) -> Optional[_InferenceService]:
        """Create the semantic reranking service on first use.

        :returns: The service, or None when the client uses an account key.
        :rtype: Optional[_InferenceService]
        """
        with self._inference_service_lock:
            if self._closed:
                raise RuntimeError("The Cosmos client is closed.")
            if self._inference_service is None and self.aad_credentials:
                self._inference_service = _InferenceService(self)
            return self._inference_service

    def close(self) -> None:
        """Release the item client and any semantic reranking service created by this connection."""
        with self._inference_service_lock:
            if self._closed:
                return
            self._closed = True
            service, self._inference_service = self._inference_service, None
        try:
            self.item_client.close()
        finally:
            if service is not None:
                service.close()
