# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------

# This module replicates the generated arm_ml_service client's LRO/paging machinery against the registry
# data-plane (MFE) endpoint, so it intentionally reaches into client internals (``_config``/``_client``/
# ``_serialize``) and uses long, descriptive helper names.
# pylint: disable=protected-access,docstring-missing-type,docstring-missing-param,name-too-long

import json
import logging
from typing import Optional, Tuple

from typing_extensions import Literal

from azure.ai.ml._azure_environments import (
    _get_aml_resource_provider_domains,
    _get_default_cloud_name,
    _get_registry_discovery_endpoint_from_metadata,
    _get_url_host_text,
    _is_trusted_aml_resource_provider_url,
)
from azure.ai.ml._restclient.arm_ml_service import MachineLearningServicesMgmtClient
from azure.ai.ml._restclient.arm_ml_service._utils.model_base import SdkJSONEncoder
from azure.ai.ml._restclient.model_dataplane import ModelDataplaneClient as ServiceClientModelDataPlane
from azure.ai.ml._restclient.registry_discovery import RegistryDiscoveryClient as ServiceClientRegistryDiscovery
from azure.ai.ml.constants._common import REGISTRY_ASSET_ID
from azure.ai.ml.exceptions import ErrorCategory, ErrorTarget, MlException, ValidationErrorType, ValidationException
from azure.core.exceptions import HttpResponseError, ResourceNotFoundError
from azure.core.paging import ItemPaged
from azure.core.polling import LROPoller
from azure.core.rest import HttpRequest
from azure.mgmt.core.polling.arm_polling import ARMPolling

module_logger = logging.getLogger(__name__)

MFE_PATH_PREFIX = "mferp/managementfrontend"

# API version pinned for the registry data-plane (MFE discovery endpoint). The registry client is a hybrid
# arm_ml_service client constructed against the discovered MFE ``base_url`` (NOT the ARM management plane) so that
# every request stays byte-identical to the legacy v2021_10 msrest client: same URL templates, same api-version.
REGISTRY_DATAPLANE_API_VERSION = "2021-10-01-dataplanepreview"


class RegistryDiscovery:
    def __init__(
        self,
        credential: str,
        registry_name: str,
        service_client_registry_discovery_client: ServiceClientRegistryDiscovery,
        *,
        cloud_name: Optional[str] = None,
        **kwargs,
    ):
        self.credential = credential
        self.registry_name = registry_name
        self.service_client_registry_discovery_client = service_client_registry_discovery_client
        self.kwargs = kwargs
        self._cloud_name = cloud_name
        self._resource_group = None
        self._subscription_id = None
        self._base_url = None
        self.workspace_region = kwargs.get("workspace_location", None)

    def _get_registry_details(self) -> str:
        response = self.service_client_registry_discovery_client.registry_management_non_workspace.get_registry_management_non_workspace(  # pylint: disable=line-too-long
            self.registry_name
        )
        if self.workspace_region:
            _check_region_fqdn(self.workspace_region, response)
            self._base_url = f"https://cert-{self.workspace_region}.experiments.azureml.net/{MFE_PATH_PREFIX}"
        else:
            base_url = f"{response.primary_region_resource_provider_uri}{MFE_PATH_PREFIX}"
            # The registry clients send the caller's credential to this URL, which comes from the discovery response.
            if not _is_trusted_aml_resource_provider_url(base_url, self._cloud_name):
                raise _get_untrusted_registry_url_error(self.registry_name, base_url, self._cloud_name)
            self._base_url = base_url
        self._subscription_id = response.subscription_id
        self._resource_group = response.resource_group

    def get_registry_service_client(self) -> ServiceClientModelDataPlane:
        # The registry data-plane control client is now the arm-MFE hybrid client (see get_registry_arm_service_client);
        # this only builds the model-dataplane client used for the create-with-system-metadata path.
        if self._base_url is None:
            self._get_registry_details()
        self.kwargs.pop("subscription_id", None)
        self.kwargs.pop("resource_group", None)
        service_model_client_10_2021_dataplanepreview = ServiceClientModelDataPlane(
            credential=self.credential,
            subscription_id=self._subscription_id,
            base_url=self._base_url,
            **self.kwargs,
        )
        return service_model_client_10_2021_dataplanepreview

    def get_registry_arm_service_client(self) -> MachineLearningServicesMgmtClient:
        """Build a hybrid arm_ml_service client bound to the discovered registry MFE endpoint.

        The client is pinned to the registry data-plane api-version and the MFE ``base_url`` so that requests issued
        via ``send_request`` are byte-identical to the legacy ``v2021_10_01_dataplanepreview`` msrest client (same host,
        same URL templates, same api-version). Registry operations are driven through hand-built ``HttpRequest`` objects
        rather than the arm-plane registry operation groups (which would target ``management.azure.com``).

        :return: The registry data-plane hybrid client.
        :rtype: ~azure.ai.ml._restclient.arm_ml_service.MachineLearningServicesMgmtClient
        """
        if self._base_url is None:
            self._get_registry_details()
        kwargs = dict(self.kwargs)
        kwargs.pop("subscription_id", None)
        kwargs.pop("resource_group", None)
        kwargs.pop("base_url", None)
        kwargs.pop("workspace_location", None)
        return MachineLearningServicesMgmtClient(
            credential=self.credential,
            subscription_id=self._subscription_id,
            base_url=self._base_url,
            api_version=REGISTRY_DATAPLANE_API_VERSION,
            **kwargs,
        )

    @property
    def subscription_id(self) -> str:
        """The subscription id of the registry.

        :return: Subscription Id
        :rtype: str
        """
        return self._subscription_id

    @property
    def resource_group(self) -> str:
        """The resource group of the registry.

        :return: Resource Group
        :rtype: str
        """
        return self._resource_group


def get_sas_uri_for_registry_asset(service_client, name, version, resource_group, registry, body) -> str:
    """Get sas_uri for registry asset.

    :param service_client: Service client
    :type service_client: AzureMachineLearningWorkspaces
    :param name: Asset name
    :type name: str
    :param version: Asset version
    :type version: str
    :param resource_group: Resource group
    :type resource_group: str
    :param registry: Registry name
    :type registry: str
    :param body: Request body
    :type body: dict
    :rtype: str
    """
    sas_uri = None
    # Byte-identical to the legacy v2021_10 msrest ``temporary_data_references.create_or_get_temporary_data_reference``
    # (same MFE endpoint + api-version); the client is the hybrid arm client bound to the discovered registry base_url.
    subscription_id = service_client._config.subscription_id
    request = HttpRequest(
        "PUT",
        f"/subscriptions/{subscription_id}/resourceGroups/{resource_group}"
        f"/providers/Microsoft.MachineLearningServices/registries/{registry}"
        f"/tempdatarefs/{name}/versions/{version}",
        params={"api-version": REGISTRY_DATAPLANE_API_VERSION},
        headers={"Accept": "application/json"},
        json=body,
    )
    try:
        response = service_client.send_request(request)
        response.raise_for_status()
        res = response.json()
        sas_uri = res["blobReferenceForConsumption"]["credential"]["sasUri"]
    except HttpResponseError as e:
        # "Asset already exists" exception is thrown from service with error code 409, that we need to ignore
        if e.status_code == 409:
            module_logger.debug("Skipping file upload, reason:  %s", str(e.reason))
        else:
            raise e
    return sas_uri


def get_registry_versioned_asset(
    service_client, asset_plural: str, name, version, resource_group, registry_name
) -> dict:
    """Byte-identical registry versioned-asset GET (same MFE endpoint + api-version as the legacy v2021_10 client).

    :param service_client: The hybrid arm client bound to the registry MFE endpoint.
    :param asset_plural: The plural asset segment of the URL (e.g. ``codes``, ``models``, ``data``, ``environments``).
    :type asset_plural: str
    :param name: Asset name.
    :param version: Asset version.
    :param resource_group: Resource group name.
    :param registry_name: Registry name.
    :return: The raw camelCase response body.
    :rtype: dict
    """
    subscription_id = service_client._config.subscription_id
    request = HttpRequest(
        "GET",
        f"/subscriptions/{subscription_id}/resourceGroups/{resource_group}"
        f"/providers/Microsoft.MachineLearningServices/registries/{registry_name}"
        f"/{asset_plural}/{name}/versions/{version}",
        params={"api-version": REGISTRY_DATAPLANE_API_VERSION},
        headers={"Accept": "application/json"},
    )
    response = service_client.send_request(request)
    if response.status_code == 404:
        raise ResourceNotFoundError(response=response)
    response.raise_for_status()
    return response.json()


def get_registry_container_asset(service_client, asset_plural: str, name, resource_group, registry_name) -> dict:
    """Byte-identical registry container GET (same MFE endpoint + api-version as the legacy v2021_10 client).

    :param service_client: The hybrid arm client bound to the registry MFE endpoint.
    :param asset_plural: The plural asset segment of the URL (e.g. ``codes``, ``models``, ``data``, ``environments``).
    :type asset_plural: str
    :param name: Container name.
    :param resource_group: Resource group name.
    :param registry_name: Registry name.
    :return: The raw camelCase response body.
    :rtype: dict
    """
    subscription_id = service_client._config.subscription_id
    request = HttpRequest(
        "GET",
        f"/subscriptions/{subscription_id}/resourceGroups/{resource_group}"
        f"/providers/Microsoft.MachineLearningServices/registries/{registry_name}"
        f"/{asset_plural}/{name}",
        params={"api-version": REGISTRY_DATAPLANE_API_VERSION},
        headers={"Accept": "application/json"},
    )
    response = service_client.send_request(request)
    if response.status_code == 404:
        raise ResourceNotFoundError(response=response)
    response.raise_for_status()
    return response.json()


def list_registry_assets(
    service_client,
    asset_plural: str,
    name,
    resource_group,
    registry_name,
    arm_cls,
    from_rest_fn,
    list_view_type=None,
    properties=None,
    order_by=None,
    top=None,
) -> ItemPaged:
    """Byte-identical registry versioned-asset / container list (same MFE endpoint + api-version + paging contract).

    :param service_client: The hybrid arm client bound to the registry MFE endpoint.
    :param asset_plural: The plural asset segment of the URL (e.g. ``codes``, ``models``, ``data``, ``environments``).
    :type asset_plural: str
    :param name: Container name for a versions list, or ``None`` for a containers list.
    :param resource_group: Resource group name.
    :param registry_name: Registry name.
    :param arm_cls: The arm hybrid model class to deserialize each response item into.
    :param from_rest_fn: Callable mapping a deserialized arm model to an SDK entity.
    :param list_view_type: Optional ``listViewType`` query value.
    :param properties: Optional ``properties`` filter query value.
    :return: An iterator of SDK entities.
    :rtype: ~azure.core.paging.ItemPaged
    """
    subscription_id = service_client._config.subscription_id
    prefix = (
        f"/subscriptions/{subscription_id}/resourceGroups/{resource_group}"
        f"/providers/Microsoft.MachineLearningServices/registries/{registry_name}/{asset_plural}"
    )
    url_path = f"{prefix}/{name}/versions" if name else prefix
    params = {"api-version": REGISTRY_DATAPLANE_API_VERSION}
    if list_view_type is not None:
        params["listViewType"] = list_view_type
    if properties is not None:
        params["properties"] = properties
    if order_by is not None:
        params["$orderBy"] = order_by
    if top is not None:
        params["$top"] = top
    # Imported here because _endpoint_utils imports this module.
    from azure.ai.ml._utils._endpoint_utils import get_trusted_next_link  # pylint: disable=import-outside-toplevel

    # send_request sends the first page to the endpoint of the client.
    endpoint = service_client._config.base_url

    def get_next(continuation_token=None):
        # The pipeline adds the caller's token to every request, so a next page link from the response, or a
        # continuation token from the caller, must be on the host of the first page.
        next_link = get_trusted_next_link(continuation_token, endpoint, ErrorTarget.REGISTRY)
        if next_link:
            request = HttpRequest("GET", next_link, headers={"Accept": "application/json"})
        else:
            request = HttpRequest("GET", url_path, params=params, headers={"Accept": "application/json"})
        # A redirect would take the request to a host that wasn't checked, so redirects aren't followed.
        response = service_client.send_request(request, permit_redirects=False)
        if 300 <= response.status_code < 400:
            raise HttpResponseError(
                message="The service redirected the list request. Redirects aren't followed when listing.",
                response=response,
            )
        response.raise_for_status()
        return response

    def extract_data(response):
        body = response.json()
        items = [from_rest_fn(arm_cls._deserialize(obj, [])) for obj in body.get("value", [])]
        return body.get("nextLink") or None, iter(items)

    return ItemPaged(get_next, extract_data)


def begin_create_or_update_registry_versioned_asset(
    service_client,
    asset_plural: str,
    name,
    version,
    resource_group,
    registry_name,
    body,
    *,
    polling_cls=ARMPolling,
    polling_interval=None,
    wait=True,
):
    """Byte-identical registry versioned-asset create-or-update LRO (same MFE endpoint + api-version + wire body).

    Mirrors the arm ``begin_create_or_update`` machinery (initial PUT via the pipeline + ``LROPoller``/``ARMPolling``)
    but pins the URL template + api-version to the legacy v2021_10 registry data-plane contract.

    :param service_client: The hybrid arm client bound to the registry MFE endpoint.
    :param asset_plural: The plural asset segment of the URL (e.g. ``codes``, ``models``, ``data``, ``environments``).
    :type asset_plural: str
    :param name: Asset name.
    :param version: Asset version.
    :param resource_group: Resource group name.
    :param registry_name: Registry name.
    :param body: The arm hybrid version model to serialize as the request body.
    :keyword polling_cls: The polling method class (defaults to ``ARMPolling``; pass ``AzureMLPolling`` to match callers
        that stream progress).
    :keyword polling_interval: Optional poll interval override (defaults to the client config's polling interval).
    :keyword wait: When ``True`` (default) the LRO is awaited and the final body dict is returned; when ``False`` the
        ``LROPoller`` is returned so the caller can drive it (e.g. via ``polling_wait``).
    :return: The raw camelCase final response body, or the ``LROPoller`` when ``wait`` is ``False``.
    :rtype: dict or ~azure.core.polling.LROPoller
    """
    subscription_id = service_client._config.subscription_id
    content = json.dumps(body, cls=SdkJSONEncoder, exclude_readonly=True)
    request = HttpRequest(
        "PUT",
        f"/subscriptions/{subscription_id}/resourceGroups/{resource_group}"
        f"/providers/Microsoft.MachineLearningServices/registries/{registry_name}"
        f"/{asset_plural}/{name}/versions/{version}",
        params={"api-version": REGISTRY_DATAPLANE_API_VERSION},
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        content=content,
    )
    path_format_arguments = {
        "endpoint": service_client._serialize.url(
            "self._config.base_url", service_client._config.base_url, "str", skip_quote=True
        ),
    }
    request.url = service_client._client.format_url(request.url, **path_format_arguments)
    raw_result = service_client._client._pipeline.run(request, stream=True)
    response = raw_result.http_response
    response.read()
    if response.status_code not in [200, 201]:
        response.raise_for_status()

    def get_long_running_output(pipeline_response):
        return pipeline_response.http_response.json()

    interval = polling_interval if polling_interval is not None else service_client._config.polling_interval
    polling_method = polling_cls(interval, path_format_arguments=path_format_arguments)
    poller = LROPoller(service_client._client, raw_result, get_long_running_output, polling_method)
    if wait:
        return poller.result()
    return poller


def begin_create_or_update_registry_container(
    service_client, asset_plural: str, name, resource_group, registry_name, body, *, polling_interval=None, wait=True
):
    """Byte-identical registry container create-or-update LRO (``.../registries/{registry}/{plural}/{name}``).

    :param service_client: The hybrid arm client bound to the registry MFE endpoint.
    :param asset_plural: The plural asset segment of the URL (e.g. ``codes``, ``models``, ``data``, ``environments``).
    :type asset_plural: str
    :param name: Container name.
    :param resource_group: Resource group name.
    :param registry_name: Registry name.
    :param body: The arm hybrid container model to serialize as the request body.
    :keyword polling_interval: Optional poll interval override.
    :keyword wait: When ``True`` (default) the LRO is awaited and the final body dict returned.
    :return: The raw camelCase final response body, or the ``LROPoller`` when ``wait`` is ``False``.
    :rtype: dict or ~azure.core.polling.LROPoller
    """
    subscription_id = service_client._config.subscription_id
    content = json.dumps(body, cls=SdkJSONEncoder, exclude_readonly=True)
    request = HttpRequest(
        "PUT",
        f"/subscriptions/{subscription_id}/resourceGroups/{resource_group}"
        f"/providers/Microsoft.MachineLearningServices/registries/{registry_name}"
        f"/{asset_plural}/{name}",
        params={"api-version": REGISTRY_DATAPLANE_API_VERSION},
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        content=content,
    )
    path_format_arguments = {
        "endpoint": service_client._serialize.url(
            "self._config.base_url", service_client._config.base_url, "str", skip_quote=True
        ),
    }
    request.url = service_client._client.format_url(request.url, **path_format_arguments)
    raw_result = service_client._client._pipeline.run(request, stream=True)
    response = raw_result.http_response
    response.read()
    if response.status_code not in [200, 201]:
        response.raise_for_status()

    def get_long_running_output(pipeline_response):
        return pipeline_response.http_response.json()

    interval = polling_interval if polling_interval is not None else service_client._config.polling_interval
    polling_method = ARMPolling(interval, path_format_arguments=path_format_arguments)
    poller = LROPoller(service_client._client, raw_result, get_long_running_output, polling_method)
    if wait:
        return poller.result()
    return poller


def begin_package_registry_model(
    service_client, name, version, resource_group, registry_name, body, *, polling_interval=None
) -> dict:
    """Byte-identical registry model ``begin_package`` LRO (POST ``.../models/{name}/versions/{version}/package``).

    :param service_client: The hybrid arm client bound to the registry MFE endpoint.
    :param name: Model name.
    :param version: Model version.
    :param resource_group: Resource group name.
    :param registry_name: Registry name.
    :param body: The camelCase package-request wire dict.
    :keyword polling_interval: Optional poll interval override.
    :return: The raw camelCase final ``PackageResponse`` body.
    :rtype: dict
    """
    subscription_id = service_client._config.subscription_id
    request = HttpRequest(
        "POST",
        f"/subscriptions/{subscription_id}/resourceGroups/{resource_group}"
        f"/providers/Microsoft.MachineLearningServices/registries/{registry_name}"
        f"/models/{name}/versions/{version}/package",
        params={"api-version": REGISTRY_DATAPLANE_API_VERSION},
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        json=body,
    )
    path_format_arguments = {
        "endpoint": service_client._serialize.url(
            "self._config.base_url", service_client._config.base_url, "str", skip_quote=True
        ),
    }
    request.url = service_client._client.format_url(request.url, **path_format_arguments)
    raw_result = service_client._client._pipeline.run(request, stream=True)
    response = raw_result.http_response
    response.read()
    if response.status_code not in [200, 201, 202]:
        response.raise_for_status()

    def get_long_running_output(pipeline_response):
        http_response = pipeline_response.http_response
        return http_response.json() if http_response.text() else None

    interval = polling_interval if polling_interval is not None else service_client._config.polling_interval
    polling_method = ARMPolling(interval, path_format_arguments=path_format_arguments)
    return LROPoller(service_client._client, raw_result, get_long_running_output, polling_method).result()


def begin_package_workspace_model(
    service_client, name, version, resource_group, workspace_name, body, *, polling_interval=None
) -> dict:
    """Byte-identical workspace model ``begin_package`` LRO.

    POST ``.../workspaces/{workspace_name}/models/{name}/versions/{version}/package`` at api-version
    2023-08-01-preview. Mirrors the legacy v2023_08 ``ModelVersionsOperations.begin_package`` (same URL,
    api-version, JSON body, and 200/202 LRO handling) using the shared arm hybrid client's ``send_request``
    pipeline, so no per-version msrest client is required.

    :param service_client: The hybrid arm client bound to the workspace control-plane endpoint.
    :param name: Model name.
    :param version: Model version.
    :param resource_group: Resource group name.
    :param workspace_name: Workspace name.
    :param body: The camelCase package-request wire dict.
    :keyword polling_interval: Optional poll interval override.
    :return: The raw camelCase final ``PackageResponse`` body.
    :rtype: dict
    """
    subscription_id = service_client._config.subscription_id
    request = HttpRequest(
        "POST",
        f"/subscriptions/{subscription_id}/resourceGroups/{resource_group}"
        f"/providers/Microsoft.MachineLearningServices/workspaces/{workspace_name}"
        f"/models/{name}/versions/{version}/package",
        params={"api-version": "2023-08-01-preview"},
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        json=body,
    )
    path_format_arguments = {
        "endpoint": service_client._serialize.url(
            "self._config.base_url", service_client._config.base_url, "str", skip_quote=True
        ),
    }
    request.url = service_client._client.format_url(request.url, **path_format_arguments)
    raw_result = service_client._client._pipeline.run(request, stream=True)
    response = raw_result.http_response
    response.read()
    if response.status_code not in [200, 202]:
        response.raise_for_status()

    def get_long_running_output(pipeline_response):
        http_response = pipeline_response.http_response
        return http_response.json() if http_response.text() else None

    interval = polling_interval if polling_interval is not None else service_client._config.polling_interval
    polling_method = ARMPolling(interval, path_format_arguments=path_format_arguments)
    return LROPoller(service_client._client, raw_result, get_long_running_output, polling_method).result()


def begin_import_registry_asset(
    service_client, resource_group, registry_name, body, *, polling_cls=ARMPolling, polling_interval=None, wait=True
):
    """Byte-identical registry asset import LRO (``resource_management_asset_reference.begin_import_method``).

    POSTs to ``.../registries/{registry}/import`` against the discovered MFE endpoint + registry data-plane api-version.

    :param service_client: The hybrid arm client bound to the registry MFE endpoint.
    :param resource_group: Resource group name.
    :param registry_name: Registry name.
    :param body: The camelCase import request wire dict.
    :keyword polling_cls: The polling method class (defaults to ``ARMPolling``).
    :keyword polling_interval: Optional poll interval override.
    :keyword wait: When ``True`` (default) the LRO is awaited and the final body (or ``None``) is returned; when
        ``False`` the ``LROPoller`` is returned.
    :return: The raw camelCase final response body (or ``None``), or the ``LROPoller`` when ``wait`` is ``False``.
    :rtype: dict or None or ~azure.core.polling.LROPoller
    """
    subscription_id = service_client._config.subscription_id
    request = HttpRequest(
        "POST",
        f"/subscriptions/{subscription_id}/resourceGroups/{resource_group}"
        f"/providers/Microsoft.MachineLearningServices/registries/{registry_name}/import",
        params={"api-version": REGISTRY_DATAPLANE_API_VERSION},
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        json=body,
    )
    path_format_arguments = {
        "endpoint": service_client._serialize.url(
            "self._config.base_url", service_client._config.base_url, "str", skip_quote=True
        ),
    }
    request.url = service_client._client.format_url(request.url, **path_format_arguments)
    raw_result = service_client._client._pipeline.run(request, stream=True)
    response = raw_result.http_response
    response.read()
    if response.status_code not in [200, 201, 202]:
        response.raise_for_status()

    def get_long_running_output(pipeline_response):
        http_response = pipeline_response.http_response
        return http_response.json() if http_response.text() else None

    interval = polling_interval if polling_interval is not None else service_client._config.polling_interval
    polling_method = polling_cls(interval, path_format_arguments=path_format_arguments)
    poller = LROPoller(service_client._client, raw_result, get_long_running_output, polling_method)
    if wait:
        return poller.result()
    return poller


def get_asset_body_for_registry_storage(
    registry_name: str, asset_type: str, asset_name: str, asset_version: str
) -> dict:
    """Get Asset body for registry.

    :param registry_name: Registry name.
    :type registry_name: str
    :param asset_type: Asset type.
    :type asset_type: str
    :param asset_name: Asset name.
    :type asset_name: str
    :param asset_version: Asset version.
    :type asset_version: str
    :return: The temporary data reference request body (camelCase wire dict).
    :rtype: dict
    """
    body = {
        "assetId": REGISTRY_ASSET_ID.format(registry_name, asset_type, asset_name, asset_version),
        "temporaryDataReferenceType": "TemporaryBlobReference",
    }
    return body


def get_storage_details_for_registry_assets(
    service_client: MachineLearningServicesMgmtClient,
    asset_type: str,
    asset_name: str,
    asset_version: str,
    rg_name: str,
    reg_name: str,
    uri: str,
) -> Tuple[str, Literal["NoCredentials", "SAS"]]:
    """Get storage details for registry assets.

    :param service_client: AzureMachineLearningWorkspaces service client.
    :type service_client: AzureMachineLearningWorkspaces
    :param asset_type: Asset type.
    :type asset_type: str
    :param asset_name: Asset name.
    :type asset_name: str
    :param asset_version: Asset version.
    :type asset_version: str
    :param rg_name: Resource group name.
    :type rg_name: str
    :param reg_name: Registry name
    :type reg_name: str
    :param uri: asset uri
    :type uri: str
    :return: A 2-tuple of a URI and a string. Either:
      * A blob uri and "NoCredentials"
      * A sas URI and "SAS"
    :rtype: Tuple[str, Literal["NoCredentials", "SAS"]]
    """
    # Byte-identical to the legacy v2021_10 msrest ``data_references.get_blob_reference_sas`` (same MFE endpoint +
    # api-version). NOTE: the ``credential_type == "no_credentials"`` comparison is preserved verbatim from the legacy
    # code path; the wire value is actually "NoCredentials", so this branch never matches (behavior kept identical).
    subscription_id = service_client._config.subscription_id
    body = {
        "assetId": REGISTRY_ASSET_ID.format(reg_name, asset_type, asset_name, asset_version),
        "blobUri": uri,
    }
    request = HttpRequest(
        "POST",
        f"/subscriptions/{subscription_id}/resourceGroups/{rg_name}"
        f"/providers/Microsoft.MachineLearningServices/registries/{reg_name}"
        f"/datarefs/{asset_name}/versions/{asset_version}",
        params={"api-version": REGISTRY_DATAPLANE_API_VERSION},
        headers={"Accept": "application/json"},
        json=body,
    )
    response = service_client.send_request(request)
    response.raise_for_status()
    sas_uri = response.json()
    blob_reference_for_consumption = sas_uri["blobReferenceForConsumption"]
    credential = blob_reference_for_consumption["credential"]
    if credential["credentialType"] == "no_credentials":
        return blob_reference_for_consumption["blobUri"], "NoCredentials"

    return (
        credential["sasUri"],
        "SAS",
    )


def get_registry_client(credential, registry_name, workspace_location: Optional[str] = None, **kwargs):
    # Use one cloud for both the discovery endpoint and the check of the URL that discovery returns. MLClient passes its
    # cloud, because the process-wide default can change when other clients are created.
    cloud_name = kwargs.get("cloud") or _get_default_cloud_name()
    base_url = _get_registry_discovery_endpoint_from_metadata(cloud_name)
    kwargs.pop("base_url", None)

    service_client_registry_discovery_client = ServiceClientRegistryDiscovery(
        credential=credential, base_url=base_url, **kwargs
    )
    if workspace_location:
        workspace_kwargs = {"workspace_location": workspace_location}
        kwargs.update(workspace_kwargs)

    registry_discovery = RegistryDiscovery(
        credential, registry_name, service_client_registry_discovery_client, cloud_name=cloud_name, **kwargs
    )
    service_model_client_10_2021_dataplanepreview = registry_discovery.get_registry_service_client()
    # Byte-identical hybrid client bound to the discovered MFE endpoint + registry data-plane api-version; all registry
    # operations are driven through its ``send_request`` (the legacy v2021_10 msrest client is no longer built).
    service_client_registry_arm = registry_discovery.get_registry_arm_service_client()
    subscription_id = registry_discovery.subscription_id
    resource_group_name = registry_discovery.resource_group
    return (
        service_client_registry_arm,
        resource_group_name,
        subscription_id,
        service_model_client_10_2021_dataplanepreview,
        service_client_registry_arm,
    )


def _check_region_fqdn(workspace_region, response):
    if workspace_region in response["registryFqdns"].keys():
        return
    regions = list(response["registryFqdns"].keys())
    msg = f"Workspace region {workspace_region} not supported by the \
            registry {response.registry_name} regions {regions}"
    raise MlException(message=msg, no_personal_data_message=msg)


def _get_untrusted_registry_url_error(registry_name: str, url: str, cloud_name: Optional[str]) -> ValidationException:
    domains = ", ".join(f"'{domain}'" for domain in _get_aml_resource_provider_domains(cloud_name))
    return ValidationException(
        message=(
            f"The resource provider URL that registry discovery returned for registry '{registry_name}' is not "
            f"trusted{_get_url_host_text(url)}. Azure Machine Learning only uses HTTPS URLs under {domains} for "
            "registries in this cloud."
        ),
        no_personal_data_message="The registry resource provider URL is not trusted for this cloud.",
        target=ErrorTarget.REGISTRY,
        error_category=ErrorCategory.USER_ERROR,
        error_type=ValidationErrorType.INVALID_VALUE,
    )
