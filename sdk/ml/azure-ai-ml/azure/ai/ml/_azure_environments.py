# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------

"""Metadata to interact with different Azure clouds."""

import logging
import os
from typing import Dict, List, Optional
from urllib.parse import urlsplit

from azure.ai.ml._utils.utils import _get_mfe_url_override
from azure.ai.ml.constants._common import AZUREML_CLOUD_ENV_NAME, ArmConstants
from azure.ai.ml.exceptions import MlException
from azure.core.rest import HttpRequest
from azure.mgmt.core import ARMPipelineClient

module_logger = logging.getLogger(__name__)


class AzureEnvironments:
    ENV_DEFAULT = "AzureCloud"
    ENV_US_GOVERNMENT = "AzureUSGovernment"
    ENV_CHINA = "AzureChinaCloud"


class EndpointURLS:  # pylint: disable=too-few-public-methods
    AZURE_PORTAL_ENDPOINT = "azure_portal"
    RESOURCE_MANAGER_ENDPOINT = "resource_manager"
    ACTIVE_DIRECTORY_ENDPOINT = "active_directory"
    AML_RESOURCE_ID = "aml_resource_id"
    STORAGE_ENDPOINT = "storage_endpoint"
    REGISTRY_DISCOVERY_ENDPOINT = "registry_discovery_endpoint"


class CloudArgumentKeys:
    CLOUD_METADATA = "cloud_metadata"


_environments = {
    AzureEnvironments.ENV_DEFAULT: {
        EndpointURLS.AZURE_PORTAL_ENDPOINT: "https://portal.azure.com/",
        EndpointURLS.RESOURCE_MANAGER_ENDPOINT: "https://management.azure.com/",
        EndpointURLS.ACTIVE_DIRECTORY_ENDPOINT: "https://login.microsoftonline.com/",
        EndpointURLS.AML_RESOURCE_ID: "https://ml.azure.com/",
        EndpointURLS.STORAGE_ENDPOINT: "core.windows.net",
        EndpointURLS.REGISTRY_DISCOVERY_ENDPOINT: "https://eastus.api.azureml.ms/",
    },
    AzureEnvironments.ENV_CHINA: {
        EndpointURLS.AZURE_PORTAL_ENDPOINT: "https://portal.azure.cn/",
        EndpointURLS.RESOURCE_MANAGER_ENDPOINT: "https://management.chinacloudapi.cn/",
        EndpointURLS.ACTIVE_DIRECTORY_ENDPOINT: "https://login.chinacloudapi.cn/",
        EndpointURLS.AML_RESOURCE_ID: "https://ml.azure.cn/",
        EndpointURLS.STORAGE_ENDPOINT: "core.chinacloudapi.cn",
        EndpointURLS.REGISTRY_DISCOVERY_ENDPOINT: "https://chinaeast2.api.ml.azure.cn/",
    },
    AzureEnvironments.ENV_US_GOVERNMENT: {
        EndpointURLS.AZURE_PORTAL_ENDPOINT: "https://portal.azure.us/",
        EndpointURLS.RESOURCE_MANAGER_ENDPOINT: "https://management.usgovcloudapi.net/",
        EndpointURLS.ACTIVE_DIRECTORY_ENDPOINT: "https://login.microsoftonline.us/",
        EndpointURLS.AML_RESOURCE_ID: "https://ml.azure.us/",
        EndpointURLS.STORAGE_ENDPOINT: "core.usgovcloudapi.net",
        EndpointURLS.REGISTRY_DISCOVERY_ENDPOINT: "https://usgovarizona.api.ml.azure.us/",
    },
}

# Clouds loaded from the ARM metadata URL. They are kept apart from _environments, so that a cloud that was loaded
# from ARM can still be added later with explicit metadata, which then takes precedence.
_arm_clouds: Dict[str, Dict[str, str]] = {}


def _get_cloud(cloud: str) -> Dict[str, str]:
    if cloud in _environments:
        return _environments[cloud]
    if cloud in _arm_clouds:
        return _arm_clouds[cloud]
    arm_url = os.environ.get(ArmConstants.METADATA_URL_ENV_NAME, ArmConstants.DEFAULT_URL)
    arm_clouds = _get_clouds_by_metadata_url(arm_url)
    try:
        new_cloud = arm_clouds[cloud]
        _arm_clouds[cloud] = new_cloud
        return new_cloud
    except KeyError as e:
        msg = 'Unknown cloud environment "{0}".'.format(cloud)
        raise MlException(message=msg, no_personal_data_message=msg) from e


def _get_default_cloud_name() -> str:
    """
    :return: Configured cloud, defaults to 'AzureCloud' if
    AZUREML_CURRENT_CLOUD and ARM_CLOUD_METADATA_URL are not set to dynamically retrieve cloud info.
    AZUREML_CURRENT_CLOUD is also set by the SDK based on ARM_CLOUD_METADATA_URL.
    :rtype: str
    """
    current_cloud_env = os.getenv(AZUREML_CLOUD_ENV_NAME)
    if current_cloud_env is not None:
        return current_cloud_env
    arm_metadata_url = os.getenv(ArmConstants.METADATA_URL_ENV_NAME)
    if arm_metadata_url is not None:
        clouds = _get_clouds_by_metadata_url(arm_metadata_url)  # prefer ARM metadata url when set
        for cloud_name in clouds:  # pylint: disable=consider-using-dict-items
            if clouds[cloud_name][EndpointURLS.RESOURCE_MANAGER_ENDPOINT] in arm_metadata_url:
                _set_cloud(cloud_name)
                return cloud_name
    return AzureEnvironments.ENV_DEFAULT


def _get_cloud_details(cloud_name: Optional[str] = None) -> Dict[str, str]:
    """Returns a Cloud endpoints object for the specified Azure Cloud.

    :param cloud_name: cloud name
    :type cloud_name: str
    :return: azure environment endpoint.
    :rtype: Dict[str, str]
    """
    if cloud_name is None:
        cloud_name = _get_default_cloud_name()
        module_logger.debug(
            "Using the default cloud configuration: '%s'.",
            cloud_name,
        )
    return _get_cloud(cloud_name)


def _set_cloud(cloud_name: Optional[str] = None):
    """Sets the current cloud.

    :param cloud_name: cloud name
    :type cloud_name: str
    """
    if cloud_name is not None:
        try:
            _get_cloud(cloud_name)
        except Exception as e:
            msg = 'Unknown cloud environment supplied: "{0}".'.format(cloud_name)
            raise MlException(message=msg, no_personal_data_message=msg) from e
    else:
        cloud_name = _get_default_cloud_name()
    os.environ[AZUREML_CLOUD_ENV_NAME] = cloud_name


def _get_base_url_from_metadata(cloud_name: Optional[str] = None, is_local_mfe: bool = False) -> str:
    """Retrieve the base url for a cloud from the metadata in SDK.

    :param cloud_name: cloud name
    :type cloud_name: Optional[str]
    :param is_local_mfe: Whether is local Management Front End. Defaults to False.
    :type is_local_mfe: bool
    :return: base url for a cloud
    :rtype: str
    """
    base_url = None
    if is_local_mfe:
        base_url = _get_mfe_url_override()
    if base_url is None:
        cloud_details = _get_cloud_details(cloud_name)
        base_url = str(cloud_details.get(EndpointURLS.RESOURCE_MANAGER_ENDPOINT)).strip("/")
    return base_url


def _get_aml_resource_id_from_metadata(cloud_name: Optional[str] = None) -> str:
    """Retrieve the aml_resource_id for a cloud from the metadata in SDK.

    :param cloud_name: cloud name
    :type cloud_name: str
    :return: aml_resource_id for a cloud
    :rtype: str
    """
    cloud_details = _get_cloud_details(cloud_name)
    aml_resource_id = str(cloud_details.get(EndpointURLS.AML_RESOURCE_ID)).strip("/")
    return aml_resource_id


def _get_active_directory_url_from_metadata(cloud_name: Optional[str] = None) -> str:
    """Retrieve the active_directory_url for a cloud from the metadata in SDK.

    :param cloud_name: cloud name
    :type cloud_name: str
    :return: active_directory for a cloud
    :rtype: str
    """
    cloud_details = _get_cloud_details(cloud_name)
    active_directory_url = str(cloud_details.get(EndpointURLS.ACTIVE_DIRECTORY_ENDPOINT)).strip("/")
    return active_directory_url


def _get_storage_endpoint_from_metadata(cloud_name: Optional[str] = None) -> str:
    """Retrieve the storage_endpoint for a cloud from the metadata in SDK.

    :param cloud_name: cloud name
    :type cloud_name: str
    :return: storage_endpoint for a cloud
    :rtype: str
    """
    cloud_details = _get_cloud_details(cloud_name)
    storage_endpoint = cloud_details.get(EndpointURLS.STORAGE_ENDPOINT)
    return str(storage_endpoint)


def _get_azure_portal_id_from_metadata(cloud_name: Optional[str] = None) -> str:
    """Retrieve the azure_portal_id for a cloud from the metadata in SDK.

    :param cloud_name: cloud name
    :type cloud_name: str
    :return: azure_portal_id for a cloud
    :rtype: str
    """
    cloud_details = _get_cloud_details(cloud_name)
    azure_portal_id = cloud_details.get(EndpointURLS.AZURE_PORTAL_ENDPOINT)
    return str(azure_portal_id)


def _get_cloud_information_from_metadata(cloud_name: Optional[str] = None, **kwargs) -> Dict:
    """Retrieve the cloud information from the metadata in SDK.

    :param cloud_name: cloud name
    :type cloud_name: str
    :return: A dictionary of additional configuration parameters required for passing in cloud information.
    :rtype: Dict
    """
    cloud_details = _get_cloud_details(cloud_name)
    credential_scopes = _resource_to_scopes(
        cloud_details.get(EndpointURLS.RESOURCE_MANAGER_ENDPOINT).strip("/")  # type: ignore[union-attr]
    )

    # Update the kwargs with the cloud information
    client_kwargs: Dict = {"cloud": cloud_name}
    if credential_scopes is not None:
        client_kwargs["credential_scopes"] = credential_scopes
    kwargs.update(client_kwargs)
    return kwargs


def _get_registry_discovery_endpoint_from_metadata(cloud_name: Optional[str] = None) -> str:
    """Retrieve the registry_discovery_endpoint for a cloud from the metadata in SDK.

    :param cloud_name: cloud name
    :type cloud_name: str
    :return: registry_discovery_endpoint for a cloud
    :rtype: str
    """
    cloud_details = _get_cloud_details(cloud_name)
    registry_discovery_endpoint = cloud_details.get(EndpointURLS.REGISTRY_DISCOVERY_ENDPOINT)
    return str(registry_discovery_endpoint)


def _get_aml_api_domain(cloud_name: Optional[str] = None) -> str:
    """Retrieve the Azure Machine Learning API domain for a cloud, for example ``api.azureml.ms``.

    Regional and private link API hosts are subdomains of this domain, such as ``eastus.api.azureml.ms`` and
    ``<workspace-id>.workspace.eastus.api.azureml.ms``. The domain comes from the cloud's registry discovery endpoint,
    so custom clouds use their own metadata. A ``<region>.api.<domain>`` host gives ``api.<domain>``. Any other host is
    used as is, so a custom endpoint can't extend trust to the other hosts under its parent domain.

    :param cloud_name: cloud name
    :type cloud_name: Optional[str]
    :return: The Azure Machine Learning API domain, or an empty string if the cloud has no registry discovery endpoint
    :rtype: str
    """
    host = urlsplit(_get_registry_discovery_endpoint_from_metadata(cloud_name)).hostname or ""
    labels = host.split(".")
    return ".".join(labels[1:]) if len(labels) > 3 and labels[1] == "api" else host


# Azure Machine Learning resource provider domains for each known Azure Machine Learning API domain. Registry discovery
# returns a registry's resource provider URL on one of these domains, for example
# ``https://cert-eastus.experiments.azureml.net/``. Registries in the Azure Machine Learning test environments use
# ``experiments.azureml-test.net``, also when they are discovered through the public cloud.
_AML_RESOURCE_PROVIDER_DOMAINS = {
    "api.azureml.ms": ["experiments.azureml.net", "experiments.azureml-test.net"],
    "api.azureml-test.ms": ["experiments.azureml-test.net"],
    "api.ml.azure.cn": ["experiments.ml.azure.cn"],
    "api.ml.azure.us": ["experiments.ml.azure.us"],
}


def _get_aml_resource_provider_domains(cloud_name: Optional[str] = None) -> List[str]:
    """Retrieve the Azure Machine Learning domains that a registry's resource provider URL can use in a cloud.

    These are the cloud's Azure Machine Learning API domain and, if it's a known Azure Machine Learning API domain, its
    resource provider (``experiments``) domains. A cloud with another API domain, such as a custom cloud, only uses its
    API domain.

    :param cloud_name: cloud name
    :type cloud_name: Optional[str]
    :return: The domains, or an empty list if the cloud has no registry discovery endpoint
    :rtype: List[str]
    """
    api_domain = _get_aml_api_domain(cloud_name)
    if not api_domain:
        return []
    return [api_domain, *_AML_RESOURCE_PROVIDER_DOMAINS.get(api_domain, [])]


def _get_https_url_host(url: object) -> Optional[str]:
    """Get the host of an HTTPS URL that uses the default port and has no user info.

    :param url: The URL
    :type url: object
    :return: The host in lowercase, or None if the URL isn't such an HTTPS URL
    :rtype: Optional[str]
    """
    if not isinstance(url, str) or "\\" in url or any(ord(char) <= 32 or ord(char) == 127 for char in url):
        return None
    try:
        parsed = urlsplit(url)
        if (
            parsed.scheme != "https"
            or parsed.username is not None
            or parsed.password is not None
            or parsed.port not in (None, 443)
        ):
            return None
    except ValueError:
        return None
    return parsed.hostname or None


def _is_host_in_domains(host: str, domains: List[str]) -> bool:
    """Check whether a host is one of the domains or a subdomain of one.

    :param host: The host
    :type host: str
    :param domains: The domains. Empty domains are ignored.
    :type domains: List[str]
    :return: True if the host is one of the domains or a subdomain of one. Otherwise False.
    :rtype: bool
    """
    return any(domain and (host == domain or host.endswith("." + domain)) for domain in domains)


def _get_url_host_text(url: object) -> str:
    """Get the host of a URL for an error message.

    :param url: The URL
    :type url: object
    :return: `` (host '<host>')``, or an empty string if the URL has no host
    :rtype: str
    """
    try:
        host = urlsplit(url).hostname if isinstance(url, str) else None
    except ValueError:
        host = None
    return f" (host {host!r})" if host else ""


def _is_trusted_aml_api_url(url: object, cloud_name: Optional[str] = None) -> bool:
    """Check whether a URL is an HTTPS URL on the cloud's Azure Machine Learning API domain.

    :param url: The URL to check
    :type url: object
    :param cloud_name: cloud name
    :type cloud_name: Optional[str]
    :return: True if the URL uses HTTPS on the default port without user info, and its host is the cloud's Azure
        Machine Learning API domain or a subdomain of it. Otherwise False.
    :rtype: bool
    """
    host = _get_https_url_host(url)
    return host is not None and _is_host_in_domains(host, [_get_aml_api_domain(cloud_name)])


def _is_trusted_aml_resource_provider_url(url: object, cloud_name: Optional[str] = None) -> bool:
    """Check whether a URL is an HTTPS URL on one of the cloud's Azure Machine Learning resource provider domains.

    :param url: The URL to check
    :type url: object
    :param cloud_name: cloud name
    :type cloud_name: Optional[str]
    :return: True if the URL uses HTTPS on the default port without user info, and its host is one of the domains from
        ``_get_aml_resource_provider_domains`` or a subdomain of one. Otherwise False.
    :rtype: bool
    """
    host = _get_https_url_host(url)
    return host is not None and _is_host_in_domains(host, _get_aml_resource_provider_domains(cloud_name))


# Set this environment variable to ``true`` to also trust the domains of the Azure Machine Learning test environments
# for the Execution Service URL of a local run, when the workspace is used through the public cloud. Local runs send an
# Azure Resource Manager token to that URL, so these domains aren't trusted by default.
ALLOW_TEST_ENVIRONMENT_URLS_ENV_VAR = "AZUREML_ALLOW_TEST_ENVIRONMENT_URLS"

# Domains of the Azure Machine Learning test environments, for example ``https://master.api.azureml-test.ms/``, for each
# known Azure Machine Learning API domain.
_AML_TEST_ENVIRONMENT_DOMAINS = {"api.azureml.ms": ["api.azureml-test.ms", "experiments.azureml-test.net"]}


def _get_aml_execution_service_domains(cloud_name: Optional[str] = None) -> List[str]:
    """Retrieve the Azure Machine Learning domains that the Execution Service URL of a local run can use in a cloud.

    These are the domains from ``_get_aml_resource_provider_domains``. The public cloud's domains of the Azure Machine
    Learning test environments are only included if the ``AZUREML_ALLOW_TEST_ENVIRONMENT_URLS`` environment variable is
    ``true``. A cloud whose own API domain is a test environment domain, such as a custom cloud, keeps its domains.

    :param cloud_name: cloud name
    :type cloud_name: Optional[str]
    :return: The domains, or an empty list if the cloud has no registry discovery endpoint
    :rtype: List[str]
    """
    test_domains = _AML_TEST_ENVIRONMENT_DOMAINS.get(_get_aml_api_domain(cloud_name), [])
    domains = [domain for domain in _get_aml_resource_provider_domains(cloud_name) if domain not in test_domains]
    if os.environ.get(ALLOW_TEST_ENVIRONMENT_URLS_ENV_VAR, "").strip().lower() in ("1", "true", "yes"):
        domains.extend(test_domains)
    return domains


def _is_trusted_aml_execution_service_url(url: object, cloud_name: Optional[str] = None) -> bool:
    """Check whether a URL is an HTTPS URL on one of the domains that the Execution Service URL of a local run can use.

    :param url: The URL to check
    :type url: object
    :param cloud_name: cloud name
    :type cloud_name: Optional[str]
    :return: True if the URL uses HTTPS on the default port without user info, and its host is one of the domains from
        ``_get_aml_execution_service_domains`` or a subdomain of one. Otherwise False.
    :rtype: bool
    """
    host = _get_https_url_host(url)
    return host is not None and _is_host_in_domains(host, _get_aml_execution_service_domains(cloud_name))


def _get_aml_inference_domain(cloud_name: Optional[str] = None) -> str:
    """Retrieve the domain of the cloud's Azure Machine Learning endpoint scoring URLs, for example
    ``inference.ml.azure.com``.

    Managed online and batch endpoints have scoring URLs such as
    ``https://<endpoint>.<region>.inference.ml.azure.com``. The domain is ``inference.`` followed by the host of the
    cloud's Azure Machine Learning resource ID, so custom clouds use their own metadata.

    :param cloud_name: cloud name
    :type cloud_name: Optional[str]
    :return: The inference domain, or an empty string if the cloud has no Azure Machine Learning resource ID
    :rtype: str
    """
    host = urlsplit(_get_aml_resource_id_from_metadata(cloud_name)).hostname or ""
    return f"inference.{host}" if host else ""


def _is_trusted_aml_scoring_url(url: object, cloud_name: Optional[str] = None) -> bool:
    """Check whether a URL is an HTTPS URL on the cloud's Azure Machine Learning inference or API domain.

    Managed online and batch endpoints have scoring URLs on the inference domain. Older batch endpoints have scoring
    URLs on the API domain.

    :param url: The URL to check
    :type url: object
    :param cloud_name: cloud name
    :type cloud_name: Optional[str]
    :return: True if the URL uses HTTPS on the default port without user info, and its host is the cloud's Azure Machine
        Learning inference or API domain or a subdomain of one. Otherwise False.
    :rtype: bool
    """
    host = _get_https_url_host(url)
    return host is not None and _is_host_in_domains(
        host, [_get_aml_inference_domain(cloud_name), _get_aml_api_domain(cloud_name)]
    )


def _resource_to_scopes(resource: str) -> List[str]:
    """Convert the resource ID to scopes by appending the /.default suffix and return a list. For example:
    'https://management.core.windows.net/' ->

    ['https://management.core.windows.net//.default']

    :param resource: The resource ID
    :type resource: str
    :return: A list of scopes
    :rtype: List[str]
    """
    scope = resource + "/.default"
    return [scope]


def _get_registry_discovery_url(cloud: dict, cloud_suffix: str = "") -> str:
    """Get or generate the registry discovery url.

    :param cloud: configuration of the cloud to get the registry_discovery_url from
    :type cloud: dict
    :param cloud_suffix: the suffix to use for the cloud, in the case that the registry_discovery_url
        must be generated
    :type cloud_suffix: str
    :return: string of discovery url
    :rtype: str
    """
    cloud_name = cloud["name"]
    if cloud_name in _environments:
        return _environments[cloud_name][EndpointURLS.REGISTRY_DISCOVERY_ENDPOINT]
    registry_discovery_from_env = os.getenv(ArmConstants.REGISTRY_ENV_URL)
    if registry_discovery_from_env is not None:
        return registry_discovery_from_env
    registry_discovery_region = os.environ.get(
        ArmConstants.REGISTRY_DISCOVERY_REGION_ENV_NAME,
        ArmConstants.REGISTRY_DISCOVERY_DEFAULT_REGION,
    )
    return f"https://{cloud_name.lower()}{registry_discovery_region}.api.ml.azure.{cloud_suffix}/"


def _get_clouds_by_metadata_url(metadata_url: str) -> Dict[str, Dict[str, str]]:
    """Get all the clouds by the specified metadata url.

    :param metadata_url: The metadata url
    :type metadata_url: str
    :return: A dictionary of cloud name to various relevant endpoints/uris
    :rtype: Dict[str, Dict[str, str]]
    """
    try:
        module_logger.debug("Start : Loading cloud metadata from the url specified by %s", metadata_url)
        client = ARMPipelineClient(base_url=metadata_url, policies=[])
        HttpRequest("GET", metadata_url)
        with client.send_request(HttpRequest("GET", metadata_url)) as meta_response:
            arm_cloud_dict = meta_response.json()
            cli_cloud_dict = _convert_arm_to_cli(arm_cloud_dict)
            module_logger.debug(
                "Finish : Loading cloud metadata from the url specified by %s",
                metadata_url,
            )
            return cli_cloud_dict
    except Exception as ex:  # pylint: disable=broad-except
        module_logger.warning(
            "Error: Azure ML was unable to load cloud metadata from the metadata url."
            "This may be due to a misconfiguration of networking controls. Azure Machine Learning Python "
            "SDK requires outbound access to Azure Resource Manager. Please contact your networking team "
            "to configure outbound access to Azure Resource Manager on both Network Security Group and "
            "Firewall. For more details on required configurations, see "
            "https://learn.microsoft.com/azure/machine-learning/how-to-access-azureml-behind-firewall."
        )
        module_logger.debug(
            "Metadata url: %s. %s",
            metadata_url,
            ex,
        )
        return {}


def _convert_arm_to_cli(arm_cloud_metadata) -> Dict[str, Dict[str, str]]:
    cli_cloud_metadata_dict = {}
    if isinstance(arm_cloud_metadata, dict):
        arm_cloud_metadata = [arm_cloud_metadata]

    for cloud in arm_cloud_metadata:
        try:
            cloud_name = cloud["name"]
            portal_endpoint = cloud["portal"]
            cloud_suffix = ".".join(portal_endpoint.split(".")[2:]).replace("/", "")
            registry_discovery_url = _get_registry_discovery_url(cloud, cloud_suffix)
            cli_cloud_metadata_dict[cloud_name] = {
                EndpointURLS.AZURE_PORTAL_ENDPOINT: cloud["portal"],
                EndpointURLS.RESOURCE_MANAGER_ENDPOINT: cloud["resourceManager"],
                EndpointURLS.ACTIVE_DIRECTORY_ENDPOINT: cloud["authentication"]["loginEndpoint"],
                EndpointURLS.AML_RESOURCE_ID: "https://ml.azure.{}".format(cloud_suffix),
                EndpointURLS.STORAGE_ENDPOINT: cloud["suffixes"]["storage"],
                EndpointURLS.REGISTRY_DISCOVERY_ENDPOINT: registry_discovery_url,
            }
        except KeyError as ex:
            module_logger.warning("Property on cloud not found in arm cloud metadata")
            module_logger.debug("%s", ex)
            continue
    return cli_cloud_metadata_dict


def _add_cloud_to_environments(kwargs):
    cloud_name = kwargs["cloud"]
    if cloud_name in _environments:
        raise AttributeError(f"Cannot overwrite existing cloud: {cloud_name}")
    cloud_metadata = kwargs[CloudArgumentKeys.CLOUD_METADATA]
    if cloud_metadata is None:
        raise LookupError(f"{CloudArgumentKeys.CLOUD_METADATA} not present in kwargs, no environment to add!")
    _environments[kwargs["cloud"]] = {
        EndpointURLS.AZURE_PORTAL_ENDPOINT: cloud_metadata[EndpointURLS.AZURE_PORTAL_ENDPOINT],
        EndpointURLS.RESOURCE_MANAGER_ENDPOINT: cloud_metadata[EndpointURLS.RESOURCE_MANAGER_ENDPOINT],
        EndpointURLS.ACTIVE_DIRECTORY_ENDPOINT: cloud_metadata[EndpointURLS.ACTIVE_DIRECTORY_ENDPOINT],
        EndpointURLS.AML_RESOURCE_ID: cloud_metadata[EndpointURLS.AML_RESOURCE_ID],
        EndpointURLS.STORAGE_ENDPOINT: cloud_metadata[EndpointURLS.STORAGE_ENDPOINT],
        EndpointURLS.REGISTRY_DISCOVERY_ENDPOINT: cloud_metadata[EndpointURLS.REGISTRY_DISCOVERY_ENDPOINT],
    }
