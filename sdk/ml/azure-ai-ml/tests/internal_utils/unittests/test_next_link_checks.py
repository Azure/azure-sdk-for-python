# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------

import io
import json
import time
from types import SimpleNamespace
from typing import Any, List, NamedTuple
from unittest.mock import MagicMock, Mock

import pytest
import requests
from urllib3.response import HTTPResponse

from azure.ai.ml._restclient.arm_ml_service import MachineLearningServicesMgmtClient
from azure.ai.ml._utils._endpoint_utils import TrustedAzureMLHostPolicy
from azure.ai.ml._utils._registry_utils import list_registry_assets
from azure.ai.ml.constants._common import WorkspaceDiscoveryUrlKey
from azure.ai.ml.exceptions import ValidationException
from azure.ai.ml.operations._azure_openai_deployment_operations import AzureOpenAIDeploymentOperations
from azure.ai.ml.operations._deployment_template_operations import DeploymentTemplateOperations
from azure.ai.ml.operations._index_operations import IndexOperations
from azure.core.credentials import AccessToken
from azure.core.exceptions import HttpResponseError
from azure.core.pipeline import PipelineContext, PipelineRequest
from azure.core.pipeline.policies import SansIOHTTPPolicy
from azure.core.rest import HttpRequest

AML_ENDPOINT = "https://eastus.api.azureml.ms"
ARM_ENDPOINT = "https://management.azure.com"
UNTRUSTED_URL = "https://attacker.example/collect"


class _FakeCredential:
    def get_token(self, *scopes: str, **kwargs: Any) -> AccessToken:
        return AccessToken("fake-token", int(time.time()) + 3600)


class _RecordingPolicy(SansIOHTTPPolicy):
    def __init__(self) -> None:
        super().__init__()
        self.urls: List[str] = []

    def on_request(self, request: PipelineRequest) -> None:
        self.urls.append(request.http_request.url)


def _arm_client(endpoint: str) -> MachineLearningServicesMgmtClient:
    """Create the generated client that the registry asset and Azure OpenAI deployment lists send requests with."""
    return MachineLearningServicesMgmtClient(credential=_FakeCredential(), subscription_id="sub", base_url=endpoint)


def _list_registry_models(endpoint: str) -> Any:
    return list_registry_assets(
        _arm_client(endpoint),
        asset_plural="models",
        name=None,
        resource_group="rg",
        registry_name="registry",
        arm_cls=SimpleNamespace(_deserialize=lambda obj, _: obj),
        from_rest_fn=lambda obj: obj["name"],
    )


def _list_azure_openai_deployments(endpoint: str, scope: Any, config: Any) -> Any:
    connections = Mock()
    connections.get.return_value = SimpleNamespace(target="https://contoso.openai.azure.com/")
    return AzureOpenAIDeploymentOperations(scope, config, _arm_client(endpoint), connections).list("connection")


class _Redirect(NamedTuple):
    """A response that redirects the request to another URL."""

    location: str


@pytest.fixture
def fake_http(mocker):
    """Serve JSON pages or redirects, and record each request URL with its Authorization header."""
    pages: List[Any] = []
    sent: List[tuple] = []

    def request(session, method, url, headers=None, **kwargs):
        sent.append((url, (headers or {}).get("Authorization")))
        page = pages.pop(0) if pages else {"value": []}
        response = requests.Response()
        if isinstance(page, _Redirect):
            status, body = 307, b""
            response.headers["Location"] = page.location
        else:
            status, body = 200, json.dumps(page).encode("utf-8")
            response.headers["Content-Type"] = "application/json"
        response.status_code = status
        response.raw = HTTPResponse(body=io.BytesIO(body), status=status, preload_content=False)
        response._content = body
        response.url = url
        return response

    mocker.patch.object(requests.Session, "request", autospec=True, side_effect=request)
    return SimpleNamespace(pages=pages, sent=sent)


@pytest.mark.unittest
@pytest.mark.core_sdk_test
class TestRegistryAssetListNextLinks:
    def test_follows_next_link_on_endpoint_host(self, fake_http):
        next_link = AML_ENDPOINT + "/subscriptions/sub/models?$skipToken=page2"
        fake_http.pages.extend([{"value": [{"name": "a"}], "nextLink": next_link}, {"value": [{"name": "b"}]}])

        assert list(_list_registry_models(AML_ENDPOINT)) == ["a", "b"]
        first_url, next_url = [url for url, _ in fake_http.sent]
        assert first_url.startswith(AML_ENDPOINT + "/subscriptions/sub/resourceGroups/rg/")
        assert next_url == next_link

    @pytest.mark.parametrize("next_link", [UNTRUSTED_URL, "http://eastus.api.azureml.ms/next"])
    def test_rejects_next_link_off_endpoint_host(self, fake_http, next_link):
        fake_http.pages.append({"value": [{"name": "a"}], "nextLink": next_link})

        with pytest.raises(ValidationException, match="next page link"):
            list(_list_registry_models(AML_ENDPOINT))
        assert len(fake_http.sent) == 1

    def test_rejects_continuation_token_off_endpoint_host(self, fake_http):
        with pytest.raises(ValidationException, match="next page link"):
            next(_list_registry_models(AML_ENDPOINT).by_page(continuation_token=UNTRUSTED_URL))
        assert fake_http.sent == []

    def test_does_not_follow_redirect(self, fake_http):
        fake_http.pages.append(_Redirect(UNTRUSTED_URL))

        with pytest.raises(HttpResponseError, match="redirected"):
            list(_list_registry_models(AML_ENDPOINT))
        assert len(fake_http.sent) == 1


@pytest.mark.unittest
@pytest.mark.core_sdk_test
class TestAzureOpenAIDeploymentListNextLinks:
    def test_follows_next_link_on_endpoint_host(self, fake_http, mock_workspace_scope, mock_operation_config):
        next_link = ARM_ENDPOINT + "/subscriptions/sub/deployments?$skipToken=page2"
        fake_http.pages.extend([{"value": [], "nextLink": next_link}, {"value": []}])

        assert list(_list_azure_openai_deployments(ARM_ENDPOINT, mock_workspace_scope, mock_operation_config)) == []
        first_url, next_url = [url for url, _ in fake_http.sent]
        assert first_url.startswith(ARM_ENDPOINT + "/subscriptions/")
        assert next_url == next_link

    def test_rejects_next_link_off_endpoint_host(self, fake_http, mock_workspace_scope, mock_operation_config):
        fake_http.pages.append({"value": [], "nextLink": UNTRUSTED_URL})

        with pytest.raises(ValidationException, match="next page link"):
            list(_list_azure_openai_deployments(ARM_ENDPOINT, mock_workspace_scope, mock_operation_config))
        assert len(fake_http.sent) == 1

    def test_rejects_continuation_token_off_endpoint_host(self, fake_http, mock_workspace_scope, mock_operation_config):
        deployments = _list_azure_openai_deployments(ARM_ENDPOINT, mock_workspace_scope, mock_operation_config)

        with pytest.raises(ValidationException, match="next page link"):
            next(deployments.by_page(continuation_token=UNTRUSTED_URL))
        assert fake_http.sent == []

    def test_does_not_follow_redirect(self, fake_http, mock_workspace_scope, mock_operation_config):
        fake_http.pages.append(_Redirect(UNTRUSTED_URL))

        with pytest.raises(HttpResponseError, match="redirected"):
            list(_list_azure_openai_deployments(ARM_ENDPOINT, mock_workspace_scope, mock_operation_config))
        assert len(fake_http.sent) == 1


@pytest.mark.unittest
@pytest.mark.core_sdk_test
class TestTrustedAzureMLHostPolicy:
    @pytest.mark.parametrize(
        "url", [AML_ENDPOINT + "/genericasset/page2", "https://westus2.api.azureml.ms/operations/1"]
    )
    def test_allows_endpoint_host_and_azure_ml_api_domain(self, url):
        policy = TrustedAzureMLHostPolicy(AML_ENDPOINT, "AzureCloud", "Index")

        policy.on_request(PipelineRequest(HttpRequest("GET", url), PipelineContext(None)))

    @pytest.mark.parametrize(
        "url", [UNTRUSTED_URL, "http://eastus.api.azureml.ms/page2", "https://api.azureml.ms.attacker.example/page2"]
    )
    def test_rejects_other_urls(self, url):
        policy = TrustedAzureMLHostPolicy(AML_ENDPOINT, "AzureCloud", "Index")

        with pytest.raises(ValidationException, match="request URL is not trusted"):
            policy.on_request(PipelineRequest(HttpRequest("GET", url), PipelineContext(None)))


@pytest.mark.unittest
@pytest.mark.core_sdk_test
class TestGeneratedAssetClientNextLinks:
    @pytest.fixture
    def index_operations(self, mocker, mock_workspace_scope, mock_operation_config):
        mocker.patch(
            "azure.ai.ml.operations._index_operations._get_base_urls_from_discovery_service",
            return_value={WorkspaceDiscoveryUrlKey.API: AML_ENDPOINT},
        )
        return IndexOperations(
            operation_scope=mock_workspace_scope,
            operation_config=mock_operation_config,
            credential=_FakeCredential(),
            datastore_operations=Mock(),
            all_operations=MagicMock(),
            requests_pipeline=Mock(),
            cloud="AzureCloud",
        )

    @pytest.fixture
    def deployment_template_operations(self, mocker, mock_registry_scope, mock_operation_config):
        mocker.patch.object(DeploymentTemplateOperations, "_get_registry_endpoint", return_value=AML_ENDPOINT)
        return DeploymentTemplateOperations(
            operation_scope=mock_registry_scope,
            operation_config=mock_operation_config,
            credential=_FakeCredential(),
        )

    def test_index_list_follows_next_link_on_endpoint_host(self, index_operations, fake_http):
        fake_http.pages.extend([{"value": [], "nextLink": AML_ENDPOINT + "/genericasset/page2"}, {"value": []}])

        assert list(index_operations.list()) == []
        first_url, next_url = [url.split("?")[0] for url, _ in fake_http.sent]
        assert first_url.startswith(AML_ENDPOINT + "/genericasset/")
        assert next_url == AML_ENDPOINT + "/genericasset/page2"

    def test_index_list_does_not_send_token_off_azure_ml(self, index_operations, fake_http):
        fake_http.pages.append({"value": [], "nextLink": UNTRUSTED_URL})

        with pytest.raises(ValidationException, match="request URL is not trusted"):
            list(index_operations.list())
        assert len(fake_http.sent) == 1
        assert fake_http.sent[0][0].startswith(AML_ENDPOINT)
        assert fake_http.sent[0][1] == "Bearer fake-token"

    def test_index_client_checks_urls_before_per_call_policies_passed_in(self, index_operations, fake_http):
        policy = _RecordingPolicy()
        index_operations._service_client_kwargs["per_call_policies"] = policy
        fake_http.pages.append({"value": [], "nextLink": UNTRUSTED_URL})

        with pytest.raises(ValidationException, match="request URL is not trusted"):
            list(index_operations.list())
        assert len(policy.urls) == 1

    def test_deployment_template_list_does_not_send_token_off_azure_ml(self, deployment_template_operations, fake_http):
        fake_http.pages.append({"value": [], "nextLink": UNTRUSTED_URL})

        with pytest.raises(ValidationException, match="request URL is not trusted"):
            list(deployment_template_operations.list())
        assert len(fake_http.sent) == 1
        assert fake_http.sent[0][0].startswith(AML_ENDPOINT)

    def test_index_client_follows_redirect_on_endpoint_host(self, index_operations, fake_http):
        fake_http.pages.extend([_Redirect(AML_ENDPOINT + "/genericasset/moved"), {"value": []}])

        assert list(index_operations.list()) == []
        assert fake_http.sent[1] == (AML_ENDPOINT + "/genericasset/moved", "Bearer fake-token")

    def test_index_client_does_not_follow_redirect_off_azure_ml(self, index_operations, fake_http):
        fake_http.pages.append(_Redirect(UNTRUSTED_URL))

        with pytest.raises(ValidationException, match="request URL is not trusted"):
            list(index_operations.list())
        assert len(fake_http.sent) == 1

    def test_deployment_template_client_does_not_follow_redirect_off_azure_ml(
        self, deployment_template_operations, fake_http
    ):
        fake_http.pages.append(_Redirect(UNTRUSTED_URL))

        with pytest.raises(ValidationException, match="request URL is not trusted"):
            list(deployment_template_operations.list())
        assert len(fake_http.sent) == 1
