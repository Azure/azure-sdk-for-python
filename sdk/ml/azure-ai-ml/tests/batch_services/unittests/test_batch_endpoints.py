import json
from pathlib import Path
from typing import Callable, Optional
from unittest.mock import Mock, patch

import pytest
from pytest_mock import MockFixture
from requests import Response

from azure.ai.ml import load_batch_endpoint
from azure.ai.ml._azure_environments import AzureEnvironments
from azure.ai.ml._restclient.arm_ml_service.models import BatchEndpoint as BatchEndpointData
from azure.ai.ml._restclient.arm_ml_service.models import BatchEndpointProperties as RestBatchEndpoint
from azure.ai.ml._scope_dependent_operations import OperationConfig, OperationScope
from azure.ai.ml.constants._common import AssetTypes, AzureMLResourceType
from azure.ai.ml.constants._endpoint import EndpointInvokeFields, EndpointYamlFields
from azure.ai.ml.entities._endpoint.batch_endpoint import BatchEndpoint
from azure.ai.ml.entities._inputs_outputs import Input
from azure.ai.ml.exceptions import ValidationException
from azure.ai.ml.operations import (
    BatchEndpointOperations,
    DatastoreOperations,
    EnvironmentOperations,
    ModelOperations,
    WorkspaceOperations,
)
from azure.ai.ml.operations._code_operations import CodeOperations
from azure.core.exceptions import ClientAuthenticationError, HttpResponseError
from azure.core.polling import LROPoller
from azure.identity import DefaultAzureCredential


@pytest.fixture()
def mock_delete_poller() -> LROPoller:
    poller = Mock(spec_set=LROPoller)
    poller.result = lambda timeout: None
    poller.done = lambda: True
    yield poller


@pytest.fixture
def create_yaml_happy_path(tmp_path: Path) -> Path:
    content = """
name: myBatchEndpoint2 # required
description: my sample batch endpoint
auth_mode: aad_token # required
"""
    p = tmp_path / "create_happy_path.yaml"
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
    mock_aml_services_2022_10_01: Mock,
    mock_datastore_operations: DatastoreOperations,
) -> CodeOperations:
    yield CodeOperations(
        operation_scope=mock_workspace_scope,
        operation_config=mock_operation_config,
        service_client=mock_aml_services_2022_10_01,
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
    mock_aml_services_2022_10_01: Mock,
    mock_machinelearning_client: Mock,
    mock_aml_services_workspace_dataplane: Mock,
) -> WorkspaceOperations:
    yield WorkspaceOperations(
        operation_scope=mock_workspace_scope,
        service_client=mock_aml_services_2022_10_01,
        all_operations=mock_machinelearning_client._operation_container,
        dataplane_client=mock_aml_services_workspace_dataplane,
        requests_pipeline=mock_machinelearning_client._requests_pipeline,
    )


@pytest.fixture
def mock_local_endpoint_helper() -> Mock:
    yield Mock()


@pytest.fixture
def mock_batch_endpoint_operations(
    mock_workspace_scope: OperationScope,
    mock_operation_config: OperationConfig,
    mock_aml_services_2023_10_01: Mock,
    mock_aml_services_2020_09_01_dataplanepreview: Mock,
    mock_machinelearning_client: Mock,
    mock_environment_operations: Mock,
    mock_model_operations: Mock,
    mock_code_assets_operations: Mock,
    mock_data_operations: Mock,
    mock_workspace_operations: Mock,
) -> BatchEndpointOperations:
    mock_machinelearning_client._operation_container.add(AzureMLResourceType.CODE, mock_code_assets_operations)
    mock_machinelearning_client._operation_container.add(AzureMLResourceType.MODEL, mock_code_assets_operations)
    mock_machinelearning_client._operation_container.add(AzureMLResourceType.ENVIRONMENT, mock_code_assets_operations)
    mock_machinelearning_client._operation_container.add(AzureMLResourceType.DATA, mock_data_operations)
    mock_machinelearning_client._operation_container.add(AzureMLResourceType.WORKSPACE, mock_workspace_operations)

    kwargs = {"service_client_09_2020_dataplanepreview": mock_aml_services_2020_09_01_dataplanepreview}

    yield BatchEndpointOperations(
        operation_scope=mock_workspace_scope,
        operation_config=mock_operation_config,
        service_client_10_2023=mock_aml_services_2023_10_01,
        all_operations=mock_machinelearning_client._operation_container,
        requests_pipeline=mock_machinelearning_client._requests_pipeline,
        **kwargs,
    )


@pytest.mark.unittest
@pytest.mark.production_experiences_test
class TestBatchEndpointOperations:
    def test_batch_endpoint_create(
        self,
        mock_batch_endpoint_operations: BatchEndpointOperations,
        create_yaml_happy_path: str,
        mocker: MockFixture,
    ) -> None:
        mocker.patch(
            "azure.ai.ml.operations._batch_endpoint_operations.BatchEndpointOperations._get_workspace_location",
            return_value="xxx",
        )
        mock_create_or_update_batch_endpoint = mocker.patch.object(
            BatchEndpointOperations, "begin_create_or_update", autospec=True
        )
        mock_batch_endpoint_operations._credentials = Mock(spec_set=DefaultAzureCredential)

        online_endpoint = load_batch_endpoint(create_yaml_happy_path)
        online_endpoint.name = "random_name"
        mock_batch_endpoint_operations.begin_create_or_update(endpoint=online_endpoint)
        mock_create_or_update_batch_endpoint.assert_called_once()
        # mock_batch_endpoint_operations.create_or_update.assert_called_once()

    def test_batch_invoke_uses_request_local_headers(
        self,
        mock_batch_endpoint_operations: BatchEndpointOperations,
        mocker: MockFixture,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(EndpointInvokeFields, "DEFAULT_HEADER", {"Content-Type": "application/json"})
        operations = mock_batch_endpoint_operations
        operations._cloud = AzureEnvironments.ENV_DEFAULT
        scoring_uris = {
            "endpoint-a": "https://endpoint-a.eastus.inference.ml.azure.com/jobs",
            "endpoint-b": "https://endpoint-b.eastus.inference.ml.azure.com/jobs",
        }
        operations._batch_operation.get.side_effect = lambda **kwargs: Mock(
            properties=Mock(scoring_uri=scoring_uris[kwargs["endpoint_name"]])
        )
        operations._credentials = Mock()
        operations._credentials.get_token.side_effect = [Mock(token="token-a"), Mock(token="token-b")]
        mocker.patch.object(operations, "_validate_deployment_name")
        mocker.patch("azure.ai.ml.operations._batch_endpoint_operations.BatchJob._from_rest_object")
        response = Mock(status_code=200, text=lambda: "{}")
        sent_headers = {}

        def post(url, json, headers):
            if url == scoring_uris["endpoint-a"]:
                # Simulate another invocation running before endpoint-a's request copies its headers.
                operations.invoke(endpoint_name="endpoint-b")
            sent_headers[url] = dict(headers)
            return response

        mocker.patch.object(operations._requests_pipeline, "post", side_effect=post)

        operations.invoke(endpoint_name="endpoint-a", deployment_name="blue")

        endpoint_a_headers = sent_headers[scoring_uris["endpoint-a"]]
        endpoint_b_headers = sent_headers[scoring_uris["endpoint-b"]]
        assert endpoint_a_headers[EndpointInvokeFields.AUTHORIZATION] == "Bearer token-a"
        assert endpoint_a_headers[EndpointInvokeFields.MODEL_DEPLOYMENT] == "blue"
        assert endpoint_b_headers[EndpointInvokeFields.AUTHORIZATION] == "Bearer token-b"
        assert EndpointInvokeFields.MODEL_DEPLOYMENT not in endpoint_b_headers
        assert (
            endpoint_a_headers[EndpointInvokeFields.REPEATABILITY_REQUEST_ID]
            != endpoint_b_headers[EndpointInvokeFields.REPEATABILITY_REQUEST_ID]
        )
        assert EndpointInvokeFields.DEFAULT_HEADER == {"Content-Type": "application/json"}

    @pytest.mark.parametrize(
        "scoring_uri",
        [
            "https://untrusted.invalid/jobs",
            "http://endpoint-a.eastus.inference.ml.azure.com/jobs",
            "https://endpoint-a.eastus.inference.ml.azure.com.untrusted.invalid/jobs",
        ],
    )
    def test_batch_invoke_rejects_untrusted_scoring_uri(
        self, mock_batch_endpoint_operations: BatchEndpointOperations, mocker: MockFixture, scoring_uri: str
    ) -> None:
        operations = mock_batch_endpoint_operations
        operations._cloud = AzureEnvironments.ENV_DEFAULT
        operations._batch_operation.get.return_value = Mock(properties=Mock(scoring_uri=scoring_uri))
        operations._credentials = Mock()
        post = mocker.patch.object(operations._requests_pipeline, "post")

        with pytest.raises(ValidationException, match="scoring URI of endpoint 'endpoint-a' is not trusted"):
            operations.invoke(endpoint_name="endpoint-a")

        post.assert_not_called()
        operations._credentials.get_token.assert_not_called()

    @pytest.mark.parametrize("scoring_uri", [None, ""])
    def test_batch_invoke_rejects_endpoint_without_scoring_uri(
        self, mock_batch_endpoint_operations: BatchEndpointOperations, mocker: MockFixture, scoring_uri: Optional[str]
    ) -> None:
        operations = mock_batch_endpoint_operations
        operations._cloud = AzureEnvironments.ENV_DEFAULT
        operations._batch_operation.get.return_value = Mock(properties=Mock(scoring_uri=scoring_uri))
        operations._credentials = Mock()
        post = mocker.patch.object(operations._requests_pipeline, "post")

        with pytest.raises(ValidationException, match="Endpoint 'endpoint-a' doesn't have a scoring URI yet"):
            operations.invoke(endpoint_name="endpoint-a")

        post.assert_not_called()
        operations._credentials.get_token.assert_not_called()

    def test_batch_invoke_checks_scoring_uri_before_resolving_inputs(
        self, mock_batch_endpoint_operations: BatchEndpointOperations, mocker: MockFixture
    ) -> None:
        operations = mock_batch_endpoint_operations
        operations._cloud = AzureEnvironments.ENV_DEFAULT
        operations._batch_operation.get.return_value = Mock(
            properties=Mock(scoring_uri="https://untrusted.invalid/jobs")
        )
        resolve_input = mocker.patch.object(operations, "_resolve_input")

        with pytest.raises(ValidationException, match="scoring URI of endpoint 'endpoint-a' is not trusted"):
            operations.invoke(
                endpoint_name="endpoint-a", input=Input(path="./local-folder", type=AssetTypes.URI_FOLDER)
            )

        resolve_input.assert_not_called()

    @pytest.mark.skip(reason="invoke is going to change in the next pr until then it is commented")
    @patch.object(BatchEndpoint, "_from_rest_object")
    def test_batch_invoke(
        self,
        mock_from_rest,
        mock_batch_endpoint_operations: BatchEndpointOperations,
        mocker: MockFixture,
        randint: Callable[[], int],
    ) -> None:
        data_name = "data_name"
        data_version = randint()
        endpoint_name = "myBatchEndpoint"
        deployment_name = "myDeployment"
        mock_batch_endpoint_operations._credentials = Mock(spec_set=DefaultAzureCredential)

        mockresponse = Mock()
        mockresponse.text = '{"key": "value"}'
        mockresponse.status_code = 200
        mocker.patch("requests.post", return_value=mockresponse)
        mock_batch_endpoint_operations.invoke(
            endpoint_name=endpoint_name,
            input=(":".join((data_name, str(data_version)))),
        )
        mock_batch_endpoint_operations._batch_operation.get.assert_called_once()

        # Invoke with output configs
        params_override = [
            {EndpointYamlFields.BATCH_JOB_OUTPUT_PATH: "/tests/"},
            {EndpointYamlFields.BATCH_JOB_OUTPUT_DATSTORE: "azureml:bla"},
        ]

        mock_batch_endpoint_operations.invoke(
            endpoint_name=endpoint_name,
            deployment_name=deployment_name,
            input=(":".join((data_name, str(data_version)))),
            params_override=params_override,
        )
        assert mock_batch_endpoint_operations._batch_operation.get.call_count == 2

    @patch.object(BatchEndpoint, "_from_rest_object")
    @pytest.mark.skip(reason="non-functional test")
    def test_batch_invoke_failed(
        self,
        mock_from_rest,
        mock_batch_endpoint_operations: BatchEndpointOperations,
        mocker: MockFixture,
    ) -> None:
        input_path = "https://foo/bar/train.csv"
        endpoint_name = "myBatchEndpoint"
        deployment_name = "myDeployment"
        mock_batch_endpoint_operations._credentials = Mock(spec_set=DefaultAzureCredential)

        def mock_failed_response(status_code, error_message):
            mock_response = Response()
            mock_response.status_code = status_code
            mock_response.encoding = "utf-8"
            data = {"error": {"code": "UserError", "message": error_message}}
            mock_response._content = json.dumps(data).encode("utf-8")
            return mock_response

        mocker.patch(
            "azure.ai.ml.operations._batch_endpoint_operations.BatchEndpointOperations._validate_deployment_name",
            return_value="xxxxxx",
        )

        response = mock_failed_response(401, "Authorization failed.")
        mocker.patch("requests.post", return_value=response)
        with pytest.raises(ClientAuthenticationError):
            mock_batch_endpoint_operations.invoke(
                endpoint_name=endpoint_name,
                deployment_name=deployment_name,
                input=Input(path=input_path, type=AssetTypes.URI_FILE),
            )

        error_message = "Bad bad request."
        response = mock_failed_response(400, error_message)
        mocker.patch("requests.post", return_value=response)
        with pytest.raises(HttpResponseError, match="{}".format(error_message)):
            mock_batch_endpoint_operations.invoke(
                endpoint_name=endpoint_name,
                deployment_name=deployment_name,
                input=Input(path=input_path, type=AssetTypes.URI_FILE),
            )

    def test_batch_list(self, mock_batch_endpoint_operations: BatchEndpointOperations) -> None:
        mock_batch_endpoint_operations.list()
        mock_batch_endpoint_operations._batch_operation.list.assert_called_once()

    def test_list_endpoint_jobs(
        self, mock_batch_endpoint_operations: BatchEndpointOperations, mocker: MockFixture
    ) -> None:
        mocker.patch(
            "azure.ai.ml.operations._batch_endpoint_operations._get_mfe_base_url_from_discovery_service",
            return_value="https://some-url.com",
        )
        mockresponse = Mock()
        mockresponse.text = Mock(return_value='{"value": [], "nextLink": null}')
        mockresponse.status_code = 200
        # list_jobs pages the MFE endpoint via the raw requests pipeline (no arm equivalent for the
        # v2020_09 dataplane op), so mock that pipeline rather than the old client method.
        mocker.patch.object(mock_batch_endpoint_operations._requests_pipeline, "get", return_value=mockresponse)

        mock_batch_endpoint_operations.list_jobs(endpoint_name="ept")
        mock_batch_endpoint_operations._requests_pipeline.get.assert_called_once()

    def test_list_jobs_rejects_untrusted_discovery_url(
        self, mock_batch_endpoint_operations: BatchEndpointOperations, mocker: MockFixture
    ) -> None:
        workspace_operations = mock_batch_endpoint_operations._all_operations.all_operations[
            AzureMLResourceType.WORKSPACE
        ]
        mocker.patch.object(
            workspace_operations, "get", return_value=Mock(discovery_url="http://untrusted.invalid/discovery")
        )
        discovery_response = Mock(status_code=200)
        discovery_response.text.return_value = '{"api": "https://untrusted.invalid"}'
        requests_pipeline = Mock()
        requests_pipeline.with_policies.return_value.get.return_value = discovery_response
        requests_pipeline.get.return_value = Mock(
            status_code=200, text=Mock(return_value='{"value": [], "nextLink": null}')
        )
        mock_batch_endpoint_operations._requests_pipeline = requests_pipeline
        mock_batch_endpoint_operations._credentials = Mock()
        mock_batch_endpoint_operations._cloud = AzureEnvironments.ENV_DEFAULT

        with pytest.raises(ValidationException):
            mock_batch_endpoint_operations.list_jobs(endpoint_name="ept")

        requests_pipeline.with_policies.return_value.get.assert_not_called()
        requests_pipeline.get.assert_not_called()
        mock_batch_endpoint_operations._credentials.get_token.assert_not_called()

    @pytest.mark.parametrize(
        "untrusted_next_link",
        [
            "https://untrusted.invalid/jobs?page=3",
            "http://eastus.api.azureml.ms/jobs?page=3",
            "https://eastus.api.azureml.ms@untrusted.invalid/jobs?page=3",
            "/jobs?page=3",
        ],
    )
    def test_list_jobs_only_follows_next_links_on_the_first_page_host(
        self, mock_batch_endpoint_operations: BatchEndpointOperations, mocker: MockFixture, untrusted_next_link: str
    ) -> None:
        mocker.patch(
            "azure.ai.ml.operations._batch_endpoint_operations._get_mfe_base_url_from_discovery_service",
            return_value="https://eastus.api.azureml.ms/mferp/managementfrontend",
        )
        trusted_next_link = "https://eastus.api.azureml.ms/jobs?page=2"
        pages = [
            Mock(status_code=200, text=Mock(return_value=json.dumps({"value": [], "nextLink": trusted_next_link}))),
            Mock(status_code=200, text=Mock(return_value=json.dumps({"value": [], "nextLink": untrusted_next_link}))),
        ]
        get = mocker.patch.object(mock_batch_endpoint_operations._requests_pipeline, "get", side_effect=pages)

        with pytest.raises(ValidationException, match="next page link of the list is not trusted"):
            mock_batch_endpoint_operations.list_jobs(endpoint_name="ept")

        assert get.call_count == 2
        assert get.call_args_list[1].args[0] == trusted_next_link

    def test_list_deployment_jobs(
        self, mock_batch_endpoint_operations: BatchEndpointOperations, mocker: MockFixture
    ) -> None:
        mocker.patch(
            "azure.ai.ml.operations._batch_endpoint_operations._get_mfe_base_url_from_discovery_service",
            return_value="https://some-url.com",
        )
        mockresponse = Mock()
        mockresponse.text = Mock(return_value='{"value": [], "nextLink": null}')
        mockresponse.status_code = 200
        # list_jobs pages the MFE endpoint via the raw requests pipeline (no arm equivalent for the
        # v2020_09 dataplane op), so mock that pipeline rather than the old client method.
        mocker.patch.object(mock_batch_endpoint_operations._requests_pipeline, "get", return_value=mockresponse)

        mock_batch_endpoint_operations.list_jobs(endpoint_name="ept")
        mock_batch_endpoint_operations._requests_pipeline.get.assert_called_once()

    def test_batch_get(
        self,
        mock_batch_endpoint_operations: BatchEndpointOperations,
        mock_aml_services_2023_10_01: Mock,
    ) -> None:
        random_name = "random_name"
        mock_aml_services_2023_10_01.batch_endpoints.get.return_value = BatchEndpointData(
            name=random_name,
            location="eastus",
            properties=RestBatchEndpoint(auth_mode="AADToken"),
        )
        mock_batch_endpoint_operations.get(name=random_name)
        mock_batch_endpoint_operations._batch_operation.get.assert_called_once()

    def test_delete_batch_endpoint(
        self,
        mock_batch_endpoint_operations: BatchEndpointOperations,
        mock_aml_services_2023_10_01: Mock,
        mocker: MockFixture,
        mock_delete_poller: LROPoller,
    ) -> None:
        random_name = "random_name"
        mock_aml_services_2023_10_01.batch_endpoints.begin_delete.return_value = mock_delete_poller
        mock_batch_endpoint_operations.begin_delete(name=random_name)
        mock_batch_endpoint_operations._batch_operation.begin_delete.assert_called_once()
