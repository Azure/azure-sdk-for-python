import os

import mock
import pytest
from mock import MagicMock, patch

from azure.ai.ml._azure_environments import (
    AzureEnvironments,
    CloudArgumentKeys,
    EndpointURLS,
    _add_cloud_to_environments,
    _arm_clouds,
    _environments,
    _get_aml_inference_domain,
    _get_azure_portal_id_from_metadata,
    _get_base_url_from_metadata,
    _get_cloud_details,
    _get_cloud_information_from_metadata,
    _get_default_cloud_name,
    _get_registry_discovery_endpoint_from_metadata,
    _get_storage_endpoint_from_metadata,
    _is_trusted_aml_api_url,
    _is_trusted_aml_resource_provider_url,
    _is_trusted_aml_scoring_url,
    _set_cloud,
)
from azure.ai.ml.constants._common import AZUREML_CLOUD_ENV_NAME, ArmConstants
from azure.mgmt.core import ARMPipelineClient


def mocked_send_request_get(*args, **kwargs):
    class MockResponse:
        def __init__(self):
            self.status_code = 201

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return

        def json(self):
            return [
                {
                    "name": "TEST_ENV",
                    "portal": "testportal.azure.com",
                    "resourceManager": "testresourcemanager.azure.com",
                    "authentication": {"loginEndpoint": "testdirectoryendpoint.azure.com"},
                    "suffixes": {"storage": "teststorageendpoint"},
                },
                {
                    "name": "TEST_ENV2",
                    "portal": "testportal.azure.windows.net",
                    "resourceManager": "testresourcemanager.azure.com",
                    "authentication": {"loginEndpoint": "testdirectoryendpoint.azure.com"},
                    "suffixes": {"storage": "teststorageendpoint"},
                },
                {"name": "MISCONFIGURED"},
            ]

    return MockResponse()


@pytest.mark.unittest
@pytest.mark.core_sdk_test
class TestCloudEnvironments:
    @mock.patch.dict(os.environ, {AZUREML_CLOUD_ENV_NAME: AzureEnvironments.ENV_DEFAULT}, clear=True)
    def test_set_valid_cloud_details_china(self):
        cloud_environment = AzureEnvironments.ENV_CHINA
        _set_cloud(cloud_environment)
        cloud_details = _get_cloud_information_from_metadata(cloud_environment)
        assert cloud_details.get("cloud") == cloud_environment
        assert "default" in str(cloud_details.get("credential_scopes"))
        assert "https://management.chinacloudapi.cn" in str(cloud_details.get("credential_scopes"))

    def test_set_valid_cloud_details_us_gov(self):
        cloud_environment = AzureEnvironments.ENV_US_GOVERNMENT
        _set_cloud(cloud_environment)
        cloud_details = _get_cloud_information_from_metadata(cloud_environment)
        assert cloud_details.get("cloud") == cloud_environment
        assert "default" in str(cloud_details.get("credential_scopes"))
        assert "https://management.usgovcloudapi.net" in str(cloud_details.get("credential_scopes"))

    @mock.patch.dict(os.environ, {AZUREML_CLOUD_ENV_NAME: AzureEnvironments.ENV_DEFAULT}, clear=True)
    def test_get_base_url_from_default_environment(self):
        cloud_environment = None
        _set_cloud(cloud_environment)
        base_url = _get_base_url_from_metadata(cloud_environment)
        assert "https://management.azure.com" in base_url

    def test_get_base_url_from_us_gov(self):
        cloud_environment = AzureEnvironments.ENV_US_GOVERNMENT
        _set_cloud(cloud_environment)
        base_url = _get_base_url_from_metadata(cloud_environment)
        assert "https://management.usgovcloudapi.net" in base_url

    def test_get_azure_portal_id_from_us_gov(self):
        cloud_environment = AzureEnvironments.ENV_US_GOVERNMENT
        _set_cloud(cloud_environment)
        base_url = _get_azure_portal_id_from_metadata(cloud_environment)
        assert "https://portal.azure.us" in base_url

    def test_get_storage_endpoint_from_us_gov(self):
        cloud_environment = AzureEnvironments.ENV_US_GOVERNMENT
        _set_cloud(cloud_environment)
        base_url = _get_storage_endpoint_from_metadata(cloud_environment)
        assert "core.usgovcloudapi.net" in base_url

    def test_set_invalid_cloud(self):
        with pytest.raises(Exception) as e:
            _set_cloud("yadadada")
        assert "Unknown cloud environment supplied" in str(e)

    def test_get_default_cloud(self):
        with mock.patch("os.environ", {AZUREML_CLOUD_ENV_NAME: "yadadada"}):
            cloud_name = _get_default_cloud_name()
            assert cloud_name == "yadadada"

    def test_get_registry_endpoint_from_public(self):
        cloud_environment = AzureEnvironments.ENV_DEFAULT
        _set_cloud(cloud_environment)
        base_url = _get_registry_discovery_endpoint_from_metadata(cloud_environment)
        assert "https://eastus.api.azureml.ms/" in base_url

    def test_get_registry_endpoint_from_china(self):
        cloud_environment = AzureEnvironments.ENV_CHINA
        _set_cloud(cloud_environment)
        base_url = _get_registry_discovery_endpoint_from_metadata(cloud_environment)
        assert "https://chinaeast2.api.ml.azure.cn/" in base_url

    def test_get_registry_endpoint_from_us_gov(self):
        cloud_environment = AzureEnvironments.ENV_US_GOVERNMENT
        _set_cloud(cloud_environment)
        base_url = _get_registry_discovery_endpoint_from_metadata(cloud_environment)
        assert "https://usgovarizona.api.ml.azure.us/" in base_url

    @mock.patch.dict(os.environ, {}, clear=True)
    @mock.patch("azure.mgmt.core.ARMPipelineClient.send_request", side_effect=mocked_send_request_get)
    def test_get_cloud_from_arm(self, mock_arm_pipeline_client_send_request):
        _set_cloud("TEST_ENV")
        cloud_details = _get_cloud_information_from_metadata("TEST_ENV")
        assert cloud_details.get("cloud") == "TEST_ENV"

    @mock.patch.dict(os.environ, {}, clear=True)
    @mock.patch("azure.mgmt.core.ARMPipelineClient.send_request", side_effect=mocked_send_request_get)
    def test_all_endpointurls_used(self, mock_get):
        cloud_details = _get_cloud_details("TEST_ENV")
        endpoint_urls = [a for a in dir(EndpointURLS) if not a.startswith("__")]
        for url in endpoint_urls:
            try:
                cloud_details[EndpointURLS.__dict__[url]]
            except:
                assert False, "Url not found: {}".format(EndpointURLS.__dict__[url])
        assert True

    @mock.patch.dict(os.environ, {}, clear=True)
    @mock.patch("azure.mgmt.core.ARMPipelineClient.send_request", side_effect=mocked_send_request_get)
    def test_metadata_registry_endpoint(self, mock_get):
        cloud_details = _get_cloud_details("TEST_ENV2")
        assert (
            cloud_details.get(EndpointURLS.REGISTRY_DISCOVERY_ENDPOINT)
            == "https://test_env2west.api.ml.azure.windows.net/"
        )

    @mock.patch.dict(os.environ, {}, clear=True)
    @mock.patch("azure.mgmt.core.ARMPipelineClient.send_request", side_effect=mocked_send_request_get)
    def test_arm_misconfigured(self, mock_get):
        with pytest.raises(Exception) as e_info:
            _set_cloud("MISCONFIGURED")

    @pytest.mark.parametrize(
        "cloud_name, url, trusted",
        [
            (AzureEnvironments.ENV_DEFAULT, "https://eastus.api.azureml.ms/discovery", True),
            (AzureEnvironments.ENV_DEFAULT, "https://0a1b2c3d.workspace.eastus.api.azureml.ms", True),
            (AzureEnvironments.ENV_CHINA, "https://chinaeast2.api.ml.azure.cn/discovery", True),
            (AzureEnvironments.ENV_US_GOVERNMENT, "https://usgovvirginia.api.ml.azure.us/discovery", True),
            (AzureEnvironments.ENV_DEFAULT, "http://eastus.api.azureml.ms/discovery", False),
            (AzureEnvironments.ENV_DEFAULT, "https://untrusted.invalid/discovery", False),
            (AzureEnvironments.ENV_DEFAULT, "https://eastus.api.azureml.ms.untrusted.invalid/discovery", False),
            (AzureEnvironments.ENV_DEFAULT, "https://eastusapi.azureml.ms/discovery", False),
            (AzureEnvironments.ENV_DEFAULT, "https://eastus.api.azureml.ms@untrusted.invalid/discovery", False),
            (AzureEnvironments.ENV_DEFAULT, "https://untrusted.invalid\\@eastus.api.azureml.ms/discovery", False),
            (AzureEnvironments.ENV_DEFAULT, "https://eastus.api.azureml.ms:8443/discovery", False),
            (AzureEnvironments.ENV_CHINA, "https://eastus.api.azureml.ms/discovery", False),
            (AzureEnvironments.ENV_DEFAULT, None, False),
        ],
    )
    def test_is_trusted_aml_api_url(self, cloud_name, url, trusted):
        assert _is_trusted_aml_api_url(url, cloud_name) is trusted

    @mock.patch.dict(os.environ, {}, clear=True)
    @pytest.mark.parametrize(
        "registry_discovery_url, trusted_url, untrusted_url",
        [
            (None, "https://westus.api.ml.azure.windows.net/discovery", "https://eastus.api.azureml.ms/discovery"),
            (
                "https://master.api.azureml-test.ms/",
                "https://master.api.azureml-test.ms/discovery",
                "https://eastus.api.azureml.ms/discovery",
            ),
            (
                "https://registry.westeurope.cloudapp.azure.com/",
                "https://registry.westeurope.cloudapp.azure.com/discovery",
                "https://other.westeurope.cloudapp.azure.com/discovery",
            ),
        ],
    )
    def test_is_trusted_aml_api_url_for_custom_cloud(self, registry_discovery_url, trusted_url, untrusted_url):
        if registry_discovery_url:
            os.environ[ArmConstants.REGISTRY_ENV_URL] = registry_discovery_url
        with mock.patch.dict(_environments), mock.patch.dict(_arm_clouds, clear=True), mock.patch(
            "azure.mgmt.core.ARMPipelineClient.send_request", side_effect=mocked_send_request_get
        ):
            _environments.pop("TEST_ENV2", None)
            assert _is_trusted_aml_api_url(trusted_url, "TEST_ENV2")
            assert not _is_trusted_aml_api_url(untrusted_url, "TEST_ENV2")

    @pytest.mark.parametrize(
        "cloud_name, url, trusted",
        [
            (
                AzureEnvironments.ENV_DEFAULT,
                "https://cert-eastus.experiments.azureml.net/mferp/managementfrontend",
                True,
            ),
            (
                AzureEnvironments.ENV_DEFAULT,
                "https://cert-int.experiments.azureml-test.net/mferp/managementfrontend",
                True,
            ),
            (AzureEnvironments.ENV_DEFAULT, "https://eastus.api.azureml.ms/mferp/managementfrontend", True),
            (
                AzureEnvironments.ENV_CHINA,
                "https://cert-chinaeast2.experiments.ml.azure.cn/mferp/managementfrontend",
                True,
            ),
            (
                AzureEnvironments.ENV_US_GOVERNMENT,
                "https://cert-usgovarizona.experiments.ml.azure.us/mferp/managementfrontend",
                True,
            ),
            (
                AzureEnvironments.ENV_DEFAULT,
                "http://cert-eastus.experiments.azureml.net/mferp/managementfrontend",
                False,
            ),
            (AzureEnvironments.ENV_DEFAULT, "https://untrusted.invalid/mferp/managementfrontend", False),
            (
                AzureEnvironments.ENV_DEFAULT,
                "https://cert-eastus.experiments.azureml.net.untrusted.invalid/mferp/managementfrontend",
                False,
            ),
            (AzureEnvironments.ENV_DEFAULT, "https://certexperiments.azureml.net/mferp/managementfrontend", False),
            (
                AzureEnvironments.ENV_DEFAULT,
                "https://cert-eastus.experiments.azureml.net@untrusted.invalid/mferp/managementfrontend",
                False,
            ),
            (
                AzureEnvironments.ENV_DEFAULT,
                "https://cert-eastus.experiments.azureml.net:8443/mferp/managementfrontend",
                False,
            ),
            (
                AzureEnvironments.ENV_DEFAULT,
                "https://cert-eastus.experiments.azureml.netmferp/managementfrontend",
                False,
            ),
            (
                AzureEnvironments.ENV_DEFAULT,
                "https://cert-chinaeast2.experiments.ml.azure.cn/mferp/managementfrontend",
                False,
            ),
            (
                AzureEnvironments.ENV_CHINA,
                "https://cert-eastus.experiments.azureml.net/mferp/managementfrontend",
                False,
            ),
            (AzureEnvironments.ENV_DEFAULT, None, False),
        ],
    )
    def test_is_trusted_aml_resource_provider_url(self, cloud_name, url, trusted):
        assert _is_trusted_aml_resource_provider_url(url, cloud_name) is trusted

    @mock.patch.dict(os.environ, {}, clear=True)
    @pytest.mark.parametrize(
        "registry_discovery_url, trusted_url, untrusted_url",
        [
            (
                None,
                "https://westus.api.ml.azure.windows.net/mferp/managementfrontend",
                "https://cert-westus.experiments.ml.azure.windows.net/mferp/managementfrontend",
            ),
            (
                "https://api.westeurope.cloudapp.azure.com/",
                "https://api.westeurope.cloudapp.azure.com/mferp/managementfrontend",
                "https://experiments.westeurope.cloudapp.azure.com/mferp/managementfrontend",
            ),
            (
                "https://master.api.azureml-test.ms/",
                "https://cert-master.experiments.azureml-test.net/mferp/managementfrontend",
                "https://cert-eastus.experiments.azureml.net/mferp/managementfrontend",
            ),
        ],
    )
    def test_is_trusted_aml_resource_provider_url_for_custom_cloud(
        self, registry_discovery_url, trusted_url, untrusted_url
    ):
        if registry_discovery_url:
            os.environ[ArmConstants.REGISTRY_ENV_URL] = registry_discovery_url
        with mock.patch.dict(_environments), mock.patch.dict(_arm_clouds, clear=True), mock.patch(
            "azure.mgmt.core.ARMPipelineClient.send_request", side_effect=mocked_send_request_get
        ):
            _environments.pop("TEST_ENV2", None)
            assert _is_trusted_aml_resource_provider_url(trusted_url, "TEST_ENV2")
            assert not _is_trusted_aml_resource_provider_url(untrusted_url, "TEST_ENV2")

    @pytest.mark.parametrize(
        "cloud_name, inference_domain",
        [
            (AzureEnvironments.ENV_DEFAULT, "inference.ml.azure.com"),
            (AzureEnvironments.ENV_CHINA, "inference.ml.azure.cn"),
            (AzureEnvironments.ENV_US_GOVERNMENT, "inference.ml.azure.us"),
        ],
    )
    def test_get_aml_inference_domain(self, cloud_name, inference_domain):
        assert _get_aml_inference_domain(cloud_name) == inference_domain

    @pytest.mark.parametrize(
        "cloud_name, url, trusted",
        [
            (AzureEnvironments.ENV_DEFAULT, "https://my-endpoint.eastus.inference.ml.azure.com/score", True),
            (AzureEnvironments.ENV_DEFAULT, "https://my-endpoint.eastus.inference.ml.azure.com/jobs", True),
            (
                AzureEnvironments.ENV_DEFAULT,
                "https://eastus2euap.api.azureml.ms/mferp/managementfrontend/subscriptions/sub/batchEndpoints/be/jobs",
                True,
            ),
            (AzureEnvironments.ENV_CHINA, "https://my-endpoint.chinaeast2.inference.ml.azure.cn/score", True),
            (
                AzureEnvironments.ENV_US_GOVERNMENT,
                "https://my-endpoint.usgovvirginia.inference.ml.azure.us/score",
                True,
            ),
            (AzureEnvironments.ENV_DEFAULT, "http://my-endpoint.eastus.inference.ml.azure.com/score", False),
            (AzureEnvironments.ENV_DEFAULT, "https://untrusted.invalid/score", False),
            (
                AzureEnvironments.ENV_DEFAULT,
                "https://my-endpoint.eastus.inference.ml.azure.com.untrusted.invalid/",
                False,
            ),
            (AzureEnvironments.ENV_DEFAULT, "https://my-endpointinference.ml.azure.com/score", False),
            (
                AzureEnvironments.ENV_DEFAULT,
                "https://my-endpoint.eastus.inference.ml.azure.com@untrusted.invalid/",
                False,
            ),
            (AzureEnvironments.ENV_DEFAULT, "https://my-endpoint.eastus.inference.ml.azure.com:8443/score", False),
            (AzureEnvironments.ENV_DEFAULT, "https://ml.azure.com/score", False),
            (AzureEnvironments.ENV_CHINA, "https://my-endpoint.eastus.inference.ml.azure.com/score", False),
            (AzureEnvironments.ENV_DEFAULT, None, False),
        ],
    )
    def test_is_trusted_aml_scoring_url(self, cloud_name, url, trusted):
        assert _is_trusted_aml_scoring_url(url, cloud_name) is trusted

    @mock.patch.dict(os.environ, {}, clear=True)
    def test_is_trusted_aml_scoring_url_for_cloud_loaded_from_arm(self):
        with mock.patch.dict(_environments), mock.patch.dict(_arm_clouds, clear=True), mock.patch(
            "azure.mgmt.core.ARMPipelineClient.send_request", side_effect=mocked_send_request_get
        ):
            _environments.pop("TEST_ENV2", None)
            assert _get_aml_inference_domain("TEST_ENV2") == "inference.ml.azure.windows.net"
            assert _is_trusted_aml_scoring_url("https://ep.westus.inference.ml.azure.windows.net/score", "TEST_ENV2")
            assert not _is_trusted_aml_scoring_url("https://ep.eastus.inference.ml.azure.com/score", "TEST_ENV2")

    @mock.patch.dict(os.environ, {}, clear=True)
    def test_custom_cloud_metadata_is_cached(self):
        with mock.patch.dict(_environments), mock.patch.dict(_arm_clouds, clear=True), mock.patch(
            "azure.mgmt.core.ARMPipelineClient.send_request", side_effect=mocked_send_request_get
        ) as mock_send_request:
            _environments.pop("TEST_ENV2", None)
            cloud_details = _get_cloud_details("TEST_ENV2")
            assert _get_cloud_details("TEST_ENV2") == cloud_details
            assert mock_send_request.call_count == 1

    @mock.patch.dict(os.environ, {}, clear=True)
    def test_cloud_metadata_is_used_for_cloud_loaded_from_arm(self):
        with mock.patch.dict(_environments), mock.patch.dict(_arm_clouds, clear=True), mock.patch(
            "azure.mgmt.core.ARMPipelineClient.send_request", side_effect=mocked_send_request_get
        ):
            arm_cloud = _get_cloud_details("TEST_ENV2")
            cloud_metadata = dict(arm_cloud)
            cloud_metadata[EndpointURLS.REGISTRY_DISCOVERY_ENDPOINT] = "https://westus.api.ml.example.test/"

            # Explicit metadata for a cloud that was already loaded from ARM, for example by an earlier client.
            _add_cloud_to_environments({"cloud": "TEST_ENV2", CloudArgumentKeys.CLOUD_METADATA: cloud_metadata})

            assert _get_cloud_details("TEST_ENV2") == cloud_metadata
            assert _is_trusted_aml_api_url("https://westus.api.ml.example.test/discovery", "TEST_ENV2")
