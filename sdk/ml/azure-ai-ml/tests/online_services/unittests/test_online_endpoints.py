from pathlib import Path
from typing import Optional
from unittest.mock import Mock

import pytest
from pytest_mock import MockFixture

from azure.ai.ml import load_online_deployment, load_online_endpoint
from azure.ai.ml._azure_environments import AzureEnvironments, _resource_to_scopes
from azure.ai.ml._restclient.arm_ml_service.models import EndpointAuthKeys
from azure.ai.ml._restclient.arm_ml_service.models import KubernetesOnlineDeployment as RestKubernetesOnlineDeployment
from azure.ai.ml._restclient.arm_ml_service.models import OnlineDeployment as OnlineDeploymentData
from azure.ai.ml._restclient.arm_ml_service.models import OnlineDeploymentProperties as OnlineDeploymentDetails
from azure.ai.ml._restclient.arm_ml_service.models import OnlineEndpoint as OnlineEndpointData
from azure.ai.ml._restclient.arm_ml_service.models import OnlineEndpointProperties as RestOnlineEndpoint
from azure.ai.ml._scope_dependent_operations import OperationConfig, OperationScope
from azure.ai.ml.constants._common import (
    AAD_TOKEN_RESOURCE_ENDPOINT,
    EMPTY_CREDENTIALS_ERROR,
    AzureMLResourceType,
    HttpResponseStatusCode,
)
from azure.ai.ml.constants._endpoint import EndpointInvokeFields
from azure.ai.ml.entities._endpoint.online_endpoint import EndpointAuthKeys as OnlineEndpointAuthKeys
from azure.ai.ml.entities._util import load_from_dict
from azure.ai.ml.exceptions import ValidationException
from azure.ai.ml.operations import (
    DatastoreOperations,
    EnvironmentOperations,
    ModelOperations,
    OnlineEndpointOperations,
    WorkspaceOperations,
)
from azure.ai.ml.operations._code_operations import CodeOperations
from azure.ai.ml.operations._online_endpoint_operations import _strip_zeroes_from_traffic
from azure.core.credentials import AccessToken
from azure.core.exceptions import HttpResponseError
from azure.core.polling import LROPoller
from azure.identity import DefaultAzureCredential


@pytest.fixture()
def mock_delete_poller() -> LROPoller:
    poller = Mock(spec_set=LROPoller)
    poller.result = lambda timeout: None
    poller.done = lambda: True
    yield poller


@pytest.fixture()
def mock_update_poller() -> LROPoller[OnlineEndpointData]:
    poller = Mock(spec_set=LROPoller)
    poller.done = lambda: True
    poller.result = lambda: OnlineEndpointData(
        name="Test",
        location="eastus",
        properties=RestKubernetesOnlineDeployment(
            auth_mode="key",
            traffic={"green": 0, "red": 0},
        ),
    )
    yield poller


@pytest.fixture
def deployment() -> str:
    return "blue"


@pytest.fixture
def request_file() -> str:
    return "./tests/test_configs/endpoints/online/data.json"


@pytest.fixture
def create_yaml_no_type(tmp_path: Path) -> Path:
    content = """
name: myendpoint
compute_type: AMLCompute
auth_mode: AMLTokenAuth
#infrastructure: vc:xyz-slice-of-managed-quota #(proposed experience once vc concept lands)
traffic:
    blue: 0
"""
    p = tmp_path / "create_no_type.yaml"
    p.write_text(content)
    return p


@pytest.fixture
def create_yaml_happy_path(tmp_path: Path, resource_group_name: str) -> Path:
    content = f"""
name: kubernetesendpoint
compute: azureml:/subscriptions/4faaaf21-663f-4391-96fd-47197c630979/resourceGroups/{resource_group_name}/providers/Microsoft.MachineLearningServices/workspaces/sdk_vnext_cli/sdkv2endpointaks
auth_mode: Key
traffic:
    blue: 0
"""
    p = tmp_path / "create_happy_path.yaml"
    p.write_text(content)
    return p


@pytest.fixture
def create_yaml_without_identity_type(tmp_path: Path) -> Path:
    content = """
location: centraluseuap
name: myendpoint2
auth_mode: Key
"""
    p = tmp_path / "create_yaml_without_identity_type.yaml"
    p.write_text(content)
    return p


@pytest.fixture
def mock_datastore_operations(
    mock_workspace_scope: OperationScope,
    mock_operation_config: OperationConfig,
    mock_aml_services_2024_01_01_preview: Mock,
    mock_aml_services_2024_10_01_preview: Mock,
) -> CodeOperations:
    yield DatastoreOperations(
        operation_scope=mock_workspace_scope,
        operation_config=mock_operation_config,
        serviceclient_2024_01_01_preview=mock_aml_services_2024_01_01_preview,
        serviceclient_2024_10_01_preview=mock_aml_services_2024_10_01_preview,
    )


@pytest.fixture
def mock_model_operations(
    mock_workspace_scope: OperationScope,
    mock_operation_config: OperationConfig,
    mock_aml_services_2022_05_01: Mock,
    mock_datastore_operations: DatastoreOperations,
) -> ModelOperations:
    yield ModelOperations(
        operation_scope=mock_workspace_scope,
        operation_config=mock_operation_config,
        service_client=mock_aml_services_2022_05_01,
        datastore_operations=mock_datastore_operations,
    )


@pytest.fixture
def mock_code_assets_operations(
    mock_workspace_scope: OperationScope,
    mock_operation_config: OperationConfig,
    mock_aml_services_2022_05_01: Mock,
    mock_datastore_operations: DatastoreOperations,
) -> CodeOperations:
    yield CodeOperations(
        operation_scope=mock_workspace_scope,
        operation_config=mock_operation_config,
        service_client=mock_aml_services_2022_05_01,
        datastore_operations=mock_datastore_operations,
    )


@pytest.fixture
def mock_environment_operations(
    mock_workspace_scope: OperationScope,
    mock_operation_config: OperationConfig,
    mock_aml_services_2022_05_01: Mock,
    mock_machinelearning_client: Mock,
) -> EnvironmentOperations:
    yield EnvironmentOperations(
        operation_scope=mock_workspace_scope,
        operation_config=mock_operation_config,
        service_client=mock_aml_services_2022_05_01,
        all_operations=mock_machinelearning_client._operation_container,
    )


@pytest.fixture
def mock_data_operations() -> Mock:
    yield Mock()


@pytest.fixture
def mock_workspace_operations(
    mock_workspace_scope: OperationScope,
    mock_aml_services_2022_01_01_preview: Mock,
    mock_machinelearning_client: Mock,
    mock_aml_services_workspace_dataplane: Mock,
) -> WorkspaceOperations:
    yield WorkspaceOperations(
        operation_scope=mock_workspace_scope,
        service_client=mock_aml_services_2022_01_01_preview,
        all_operations=mock_machinelearning_client._operation_container,
        dataplane_client=mock_aml_services_workspace_dataplane,
        requests_pipeline=mock_machinelearning_client._requests_pipeline,
    )


@pytest.fixture
def mock_local_endpoint_helper() -> Mock:
    yield Mock()


@pytest.fixture
def mock_online_endpoint_operations(
    mock_workspace_scope: OperationScope,
    mock_operation_config: OperationConfig,
    mock_aml_services_2022_02_01_preview: Mock,
    mock_aml_services_2020_09_01_dataplanepreview: Mock,
    mock_machinelearning_client: Mock,
    mock_environment_operations: Mock,
    mock_model_operations: Mock,
    mock_code_assets_operations: Mock,
    mock_data_operations: Mock,
    mock_workspace_operations: Mock,
    mock_local_endpoint_helper: Mock,
) -> OnlineEndpointOperations:
    mock_machinelearning_client._operation_container.add(AzureMLResourceType.CODE, mock_code_assets_operations)
    mock_machinelearning_client._operation_container.add(AzureMLResourceType.MODEL, mock_code_assets_operations)
    mock_machinelearning_client._operation_container.add(AzureMLResourceType.ENVIRONMENT, mock_code_assets_operations)
    mock_machinelearning_client._operation_container.add(AzureMLResourceType.DATA, mock_data_operations)
    mock_machinelearning_client._operation_container.add(AzureMLResourceType.WORKSPACE, mock_workspace_operations)

    yield OnlineEndpointOperations(
        operation_scope=mock_workspace_scope,
        operation_config=mock_operation_config,
        service_client_02_2022_preview=mock_aml_services_2022_02_01_preview,
        service_client_09_2020_dataplanepreview=mock_aml_services_2020_09_01_dataplanepreview,
        all_operations=mock_machinelearning_client._operation_container,
        local_endpoint_helper=mock_local_endpoint_helper,
        requests_pipeline=mock_machinelearning_client._requests_pipeline,
    )


@pytest.mark.unittest
@pytest.mark.production_experiences_test
class TestOnlineEndpointsOperations:
    def test_online_list(self, mock_online_endpoint_operations: OnlineEndpointOperations) -> None:
        mock_online_endpoint_operations.list()
        mock_online_endpoint_operations._online_operation.list.assert_called_once()

    def test_online_get(
        self,
        mock_online_endpoint_operations: OnlineEndpointOperations,
        mock_aml_services_2022_02_01_preview: Mock,
    ) -> None:
        random_name = "random_name"
        mock_aml_services_2022_02_01_preview.online_endpoints.get.return_value = OnlineEndpointData(
            name=random_name,
            location="eastus",
            properties=RestOnlineEndpoint(auth_mode="key", traffic=dict()),
        )

        mock_aml_services_2022_02_01_preview.online_deployments.list.return_value = [
            OnlineDeploymentData(
                name=random_name,
                location="eastus",
                properties=OnlineDeploymentDetails(
                    endpoint_compute_type="KUBERNETES",
                ),
            )
        ]

        mock_online_endpoint_operations.get(name=random_name)
        mock_online_endpoint_operations._online_operation.get.assert_called_once()

    def test_online_get_keys(
        self,
        mock_online_endpoint_operations: OnlineEndpointOperations,
        mock_aml_services_2022_02_01_preview: Mock,
    ) -> None:
        random_name = "random_name"
        mock_aml_services_2022_02_01_preview.online_endpoints.get.return_value = OnlineEndpointData(
            name=random_name,
            location="eastus",
            properties=RestOnlineEndpoint(auth_mode="key"),
        )
        mock_online_endpoint_operations.get_keys(name=random_name)
        mock_online_endpoint_operations._online_operation.get.assert_called_once()
        mock_online_endpoint_operations._online_operation.list_keys.assert_called_once()

    def test_online_get_token(
        self,
        mock_online_endpoint_operations: OnlineEndpointOperations,
        mock_aml_services_2022_02_01_preview: Mock,
    ) -> None:
        random_name = "random_name"
        mock_aml_services_2022_02_01_preview.online_endpoints.get.return_value = OnlineEndpointData(
            name=random_name,
            location="eastus",
            properties=RestOnlineEndpoint(auth_mode="amltoken"),
        )
        mock_online_endpoint_operations.get_keys(name=random_name)
        mock_online_endpoint_operations._online_operation.get.assert_called_once()
        mock_online_endpoint_operations._online_operation.get_token.assert_called_once()

    def test_online_aad_get_token(
        self,
        mock_online_endpoint_operations: OnlineEndpointOperations,
        mock_aml_services_2022_02_01_preview: Mock,
    ) -> None:
        random_name = "random_name"
        mock_aml_services_2022_02_01_preview.online_endpoints.get.return_value = OnlineEndpointData(
            name=random_name,
            location="eastus",
            properties=RestOnlineEndpoint(auth_mode="aadtoken"),
        )
        mock_online_endpoint_operations._credentials = Mock(spec_set=DefaultAzureCredential)
        mock_online_endpoint_operations.get_keys(name=random_name)
        mock_online_endpoint_operations._online_operation.get.assert_called_once()
        mock_online_endpoint_operations._credentials.get_token.assert_called_once_with(
            *_resource_to_scopes(AAD_TOKEN_RESOURCE_ENDPOINT)
        )

    def test_online_aad_get_token_with_empty_credentials(
        self,
        mock_online_endpoint_operations: OnlineEndpointOperations,
        mock_aml_services_2022_02_01_preview: Mock,
    ) -> None:
        random_name = "random_name"
        mock_aml_services_2022_02_01_preview.online_endpoints.get.return_value = OnlineEndpointData(
            name=random_name,
            location="eastus",
            properties=RestOnlineEndpoint(auth_mode="aadtoken"),
        )
        with pytest.raises(Exception) as ex:
            mock_online_endpoint_operations.get_keys(name=random_name)
        assert EMPTY_CREDENTIALS_ERROR in str(ex)

    def test_online_delete(
        self,
        mock_online_endpoint_operations: OnlineEndpointOperations,
        mock_aml_services_2022_02_01_preview: Mock,
        mocker: MockFixture,
        mock_delete_poller: LROPoller,
    ) -> None:
        random_name = "random_name"
        mock_aml_services_2022_02_01_preview.online_endpoints.begin_delete.return_value = mock_delete_poller
        mock_online_endpoint_operations.begin_delete(name=random_name)
        mock_online_endpoint_operations._online_operation.begin_delete.assert_called_once()

    def test_online_create(
        self,
        mock_online_endpoint_operations: OnlineEndpointOperations,
        create_yaml_happy_path: str,
        mocker: MockFixture,
    ) -> None:
        mocker.patch(
            "azure.ai.ml.operations._online_endpoint_operations.OnlineEndpointOperations._get_workspace_location",
            return_value="xxx",
        )
        mock_create_or_update_online_endpoint = mocker.patch.object(
            OnlineEndpointOperations, "begin_create_or_update", autospec=True
        )
        mock_online_endpoint_operations._credentials = Mock(spec_set=DefaultAzureCredential)

        online_endpoint = load_online_endpoint(create_yaml_happy_path)
        online_endpoint.name = "random_name"
        mock_online_endpoint_operations.begin_create_or_update(endpoint=online_endpoint)
        mock_create_or_update_online_endpoint.assert_called_once()
        # mock_online_endpoint_operations.create_or_update.assert_called_once()

    def test_online_create_bad_names(
        self,
        mock_online_endpoint_operations: OnlineEndpointOperations,
        create_yaml_happy_path: str,
        mocker: MockFixture,
    ) -> None:
        mocker.patch(
            "azure.ai.ml.operations._operation_orchestrator.OperationOrchestrator._get_code_asset_arm_id",
            return_value="xxx",
        )
        mocker.patch(
            "azure.ai.ml.operations._online_endpoint_operations.OnlineEndpointOperations._get_workspace_location",
            return_value="xxx",
        )

        mock_online_endpoint_operations._credentials = Mock(spec_set=DefaultAzureCredential)
        online_endpoint = load_online_endpoint(create_yaml_happy_path)
        # try an endpoint name that is too long
        with pytest.raises(Exception):
            online_endpoint.name = "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
            mock_online_endpoint_operations.begin_create_or_update(endpoint=online_endpoint)

        # try an endpoint name that is too short
        with pytest.raises(Exception):
            online_endpoint.name = "xx"
            mock_online_endpoint_operations.begin_create_or_update(endpoint=online_endpoint)

        # try a name that has bad characters
        with pytest.raises(Exception):
            online_endpoint.name = "0_this_has%%%%%_bad#char.,.cters"
            mock_online_endpoint_operations.begin_create_or_update(endpoint=online_endpoint)

    def test_online_create_without_oldendpoint(
        self,
        mock_online_endpoint_operations: OnlineEndpointOperations,
        create_yaml_happy_path: str,
        mocker: MockFixture,
    ) -> None:
        mocker.patch(
            "azure.ai.ml.operations._operation_orchestrator.OperationOrchestrator._get_code_asset_arm_id",
            return_value="xxx",
        )
        mocker.patch(
            "azure.ai.ml.operations._online_endpoint_operations.OnlineEndpointOperations._get_workspace_location",
            return_value="xxx",
        )
        online_endpoint = load_online_endpoint(create_yaml_happy_path)
        online_endpoint.name = "random-name"
        http_err = HttpResponseError()
        http_err.status_code = HttpResponseStatusCode.NOT_FOUND
        mock_online_endpoint_operations._online_operation.get = Mock(side_effect=http_err)
        mock_online_endpoint_operations.begin_create_or_update(endpoint=online_endpoint)

    def test_online_create_without_entity_type(self, create_yaml_without_identity_type: str) -> None:
        online_endpoint = load_online_endpoint(create_yaml_without_identity_type)
        with pytest.raises(Exception):
            mock_online_endpoint_operations.begin_create(endpoint=online_endpoint)

    def test_online_invoke(
        self,
        mock_online_endpoint_operations: OnlineEndpointOperations,
        request_file: str,
        mocker: MockFixture,
        mock_aml_services_2022_02_01_preview: Mock,
    ) -> None:
        random_name = "random_name"
        mock_aml_services_2022_02_01_preview.online_endpoints.get.return_value = OnlineEndpointData(
            name=random_name,
            location="eastus",
            properties=RestOnlineEndpoint(auth_mode="Key", scoring_uri="xxx"),
        )
        mockresponse = Mock()
        mockresponse.text = lambda: '{"key": "value"}'
        mockresponse.status_code = 200

        mocker.patch.object(mock_online_endpoint_operations._requests_pipeline, "post", return_value=mockresponse)
        assert mock_online_endpoint_operations.invoke(endpoint_name=random_name, request_file=request_file)
        mock_online_endpoint_operations._online_operation.get.assert_called_once()
        mock_online_endpoint_operations._online_operation.list_keys.assert_called_once()

    def test_online_invoke_uses_request_local_headers(
        self,
        mock_online_endpoint_operations: OnlineEndpointOperations,
        request_file: str,
        mocker: MockFixture,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(EndpointInvokeFields, "DEFAULT_HEADER", {"Content-Type": "application/json"})
        operations = mock_online_endpoint_operations
        scoring_uris = {"endpoint-a": "https://endpoint-a.test/score", "endpoint-b": "https://endpoint-b.test/score"}
        operations._online_operation.get.side_effect = lambda **kwargs: OnlineEndpointData(
            name=kwargs["endpoint_name"],
            location="eastus",
            properties=RestOnlineEndpoint(auth_mode="Key", scoring_uri=scoring_uris[kwargs["endpoint_name"]]),
        )
        operations._online_operation.list_keys.side_effect = lambda **kwargs: OnlineEndpointAuthKeys(
            primary_key=f"key-{kwargs['endpoint_name'][-1]}", secondary_key="unused"
        )
        mocker.patch.object(operations, "_validate_deployment_name")
        response = Mock(status_code=200, text=lambda: "{}")
        sent_headers = {}

        def post(url, json, headers):
            if url == scoring_uris["endpoint-a"]:
                # Simulate another invocation running before endpoint-a's request copies its headers.
                operations.invoke(endpoint_name="endpoint-b", request_file=request_file)
            sent_headers[url] = dict(headers)
            return response

        mocker.patch.object(operations._requests_pipeline, "post", side_effect=post)

        operations.invoke(endpoint_name="endpoint-a", request_file=request_file, deployment_name="blue")

        assert sent_headers == {
            scoring_uris["endpoint-a"]: {
                "Content-Type": "application/json",
                EndpointInvokeFields.AUTHORIZATION: "Bearer key-a",
                EndpointInvokeFields.MODEL_DEPLOYMENT: "blue",
            },
            scoring_uris["endpoint-b"]: {
                "Content-Type": "application/json",
                EndpointInvokeFields.AUTHORIZATION: "Bearer key-b",
            },
        }
        assert EndpointInvokeFields.DEFAULT_HEADER == {"Content-Type": "application/json"}

    @pytest.mark.parametrize(
        "scoring_uri",
        [
            "https://untrusted.invalid/score",
            "http://random-name.eastus.inference.ml.azure.com/score",
            "https://random-name.eastus.inference.ml.azure.com.untrusted.invalid/score",
        ],
    )
    def test_online_invoke_with_aad_token_rejects_untrusted_scoring_uri(
        self,
        mock_online_endpoint_operations: OnlineEndpointOperations,
        request_file: str,
        mocker: MockFixture,
        scoring_uri: str,
    ) -> None:
        operations = mock_online_endpoint_operations
        operations._cloud = AzureEnvironments.ENV_DEFAULT
        operations._online_operation.get.return_value = OnlineEndpointData(
            name="random-name",
            location="eastus",
            properties=RestOnlineEndpoint(auth_mode="AADToken", scoring_uri=scoring_uri),
        )
        operations._credentials = Mock()
        post = mocker.patch.object(operations._requests_pipeline, "post")

        with pytest.raises(ValidationException, match="scoring URI of endpoint 'random-name' is not trusted"):
            operations.invoke(endpoint_name="random-name", request_file=request_file)

        post.assert_not_called()
        operations._credentials.get_token.assert_not_called()

    @pytest.mark.parametrize("auth_mode", [None, ""])
    def test_online_invoke_without_auth_mode_rejects_untrusted_scoring_uri(
        self,
        mock_online_endpoint_operations: OnlineEndpointOperations,
        request_file: str,
        mocker: MockFixture,
        auth_mode: Optional[str],
    ) -> None:
        # Without an auth mode, the credentials come from getting the endpoint again, which can return aad_token.
        operations = mock_online_endpoint_operations
        operations._cloud = AzureEnvironments.ENV_DEFAULT
        operations._online_operation.get.side_effect = [
            OnlineEndpointData(
                name="random-name",
                location="eastus",
                properties=RestOnlineEndpoint(auth_mode=auth_mode, scoring_uri="https://untrusted.invalid/score"),
            ),
            OnlineEndpointData(
                name="random-name",
                location="eastus",
                properties=RestOnlineEndpoint(auth_mode="AADToken", scoring_uri="https://untrusted.invalid/score"),
            ),
        ]
        operations._credentials = Mock()
        post = mocker.patch.object(operations._requests_pipeline, "post")

        with pytest.raises(ValidationException, match="scoring URI of endpoint 'random-name' is not trusted"):
            operations.invoke(endpoint_name="random-name", request_file=request_file)

        post.assert_not_called()

    def test_online_invoke_without_auth_mode_sends_key_to_scoring_uri_outside_azure_machine_learning(
        self,
        mock_online_endpoint_operations: OnlineEndpointOperations,
        request_file: str,
        mocker: MockFixture,
    ) -> None:
        # Getting the endpoint again returns key authentication, so only a key, which only works for it, is sent.
        operations = mock_online_endpoint_operations
        operations._cloud = AzureEnvironments.ENV_DEFAULT
        scoring_uri = "http://10.0.0.4/api/v1/endpoint/random-name/score"
        operations._online_operation.get.side_effect = [
            OnlineEndpointData(
                name="random-name",
                location="eastus",
                properties=RestOnlineEndpoint(auth_mode=None, scoring_uri=scoring_uri),
            ),
            OnlineEndpointData(
                name="random-name",
                location="eastus",
                properties=RestOnlineEndpoint(auth_mode="Key", scoring_uri=scoring_uri),
            ),
        ]
        operations._online_operation.list_keys.return_value = OnlineEndpointAuthKeys(
            primary_key="key", secondary_key="unused"
        )
        post = mocker.patch.object(
            operations._requests_pipeline, "post", return_value=Mock(status_code=200, text=lambda: "{}")
        )

        operations.invoke(endpoint_name="random-name", request_file=request_file)

        assert post.call_args.args[0] == scoring_uri
        assert post.call_args.kwargs["headers"][EndpointInvokeFields.AUTHORIZATION] == "Bearer key"

    def test_online_invoke_with_aad_token_sends_token_to_trusted_scoring_uri(
        self,
        mock_online_endpoint_operations: OnlineEndpointOperations,
        request_file: str,
        mocker: MockFixture,
    ) -> None:
        operations = mock_online_endpoint_operations
        operations._cloud = AzureEnvironments.ENV_DEFAULT
        scoring_uri = "https://random-name.eastus.inference.ml.azure.com/score"
        operations._online_operation.get.return_value = OnlineEndpointData(
            name="random-name",
            location="eastus",
            properties=RestOnlineEndpoint(auth_mode="AADToken", scoring_uri=scoring_uri),
        )
        operations._credentials = Mock()
        operations._credentials.get_token.return_value = AccessToken("entra-token", 0)
        post = mocker.patch.object(
            operations._requests_pipeline, "post", return_value=Mock(status_code=200, text=lambda: "{}")
        )

        operations.invoke(endpoint_name="random-name", request_file=request_file)

        post.assert_called_once()
        assert post.call_args.args[0] == scoring_uri
        assert post.call_args.kwargs["headers"][EndpointInvokeFields.AUTHORIZATION] == "Bearer entra-token"

    def test_online_invoke_with_key_allows_scoring_uri_outside_azure_machine_learning(
        self,
        mock_online_endpoint_operations: OnlineEndpointOperations,
        request_file: str,
        mocker: MockFixture,
    ) -> None:
        # Kubernetes online endpoints have scoring URIs on the customer's cluster and only use keys or Azure Machine
        # Learning tokens, which are limited to the endpoint.
        operations = mock_online_endpoint_operations
        operations._cloud = AzureEnvironments.ENV_DEFAULT
        scoring_uri = "http://10.0.0.4/api/v1/endpoint/random-name/score"
        operations._online_operation.get.return_value = OnlineEndpointData(
            name="random-name",
            location="eastus",
            properties=RestOnlineEndpoint(auth_mode="Key", scoring_uri=scoring_uri),
        )
        operations._online_operation.list_keys.return_value = OnlineEndpointAuthKeys(
            primary_key="key", secondary_key="unused"
        )
        post = mocker.patch.object(
            operations._requests_pipeline, "post", return_value=Mock(status_code=200, text=lambda: "{}")
        )

        operations.invoke(endpoint_name="random-name", request_file=request_file)

        assert post.call_args.args[0] == scoring_uri
        assert post.call_args.kwargs["headers"][EndpointInvokeFields.AUTHORIZATION] == "Bearer key"

    def test_create_no_file_throw_exception(self, mock_online_endpoint_operations: OnlineEndpointOperations) -> None:
        with pytest.raises(Exception):
            mock_online_endpoint_operations.begin_create(name="random_name", file=None)

    def test_create_no_type_throw_exception(self, mock_online_endpoint_operations: OnlineEndpointOperations) -> None:
        with pytest.raises(Exception):
            mock_online_endpoint_operations.begin_create(name="random_name", file=None)

    def test_create_no_type_in_file_throw_exception(
        self, mock_online_endpoint_operations: OnlineEndpointOperations, create_yaml_no_type
    ) -> None:
        with pytest.raises(Exception):
            mock_online_endpoint_operations.begin_create(name="random_name", file=None)

    def test_online_regenerate_keys(
        self,
        mock_online_endpoint_operations: OnlineEndpointOperations,
        mock_aml_services_2022_02_01_preview: Mock,
    ) -> None:
        mock_aml_services_2022_02_01_preview.online_endpoints.get.return_value = OnlineEndpointData(
            name="random_name",
            location="eastus",
            properties=RestOnlineEndpoint(auth_mode="Key", scoring_uri="xxx"),
        )
        mock_aml_services_2022_02_01_preview.online_endpoints.list_keys.return_value = EndpointAuthKeys(
            primary_key="primexxx",
            secondary_key="secondxxx",
        )
        mock_online_endpoint_operations.begin_regenerate_keys(name="random_name", key_type="secondary")
        mock_online_endpoint_operations._online_operation.list_keys.assert_called_once()
        mock_online_endpoint_operations._online_operation.begin_regenerate_keys.assert_called_once()
        mock_online_endpoint_operations._online_operation.get.assert_called_once()

    def test_regenerate_invalid_key_type(self, mock_online_endpoint_operations: OnlineEndpointOperations) -> None:
        with pytest.raises(Exception):
            mock_online_endpoint_operations.begin_regenerate_keys(name="random_name", key_type="invalid key type")


@pytest.mark.parametrize(
    "traffic,expected_traffic",
    [
        pytest.param({"blue": "100"}, {"blue": "100"}),
        pytest.param({"blue": "90", "green": "10"}, {"blue": "90", "green": "10"}),
        pytest.param({"blue": "100", "green": "0"}, {"blue": "100"}),
        pytest.param({"green": "0"}, {}),
        pytest.param({}, {}),
        pytest.param({"blue": "10", "GREEN": "90"}, {"blue": "10", "green": "90"}),
    ],
)
def test_strip_traffic_from_traffic_map(traffic, expected_traffic) -> None:
    result = _strip_zeroes_from_traffic(traffic)
    for k, v in result.items():
        assert expected_traffic[k] == v
    for k, v in expected_traffic.items():
        assert result[k] == v


def test_deployment_with_data_collector() -> None:
    online_deployment = load_online_deployment(
        source="./tests/test_configs/deployments/online/online_deployment_data_storage_basic.yaml"
    )
    assert online_deployment.data_collector.collections["request"].enabled == "true"
    assert online_deployment.data_collector.collections["response"].enabled == "false"
