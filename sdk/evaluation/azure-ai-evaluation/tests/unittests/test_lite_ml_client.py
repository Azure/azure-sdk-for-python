import logging
from typing import Any, Dict, Optional
from unittest.mock import MagicMock

import pytest
from azure.core.credentials import AccessToken, AzureSasCredential

from azure.ai.evaluation._azure._clients import LiteMLClient
from azure.ai.evaluation._exceptions import EvaluationException


def _response(status_code: int, body: Dict[str, Any]) -> MagicMock:
    response = MagicMock()
    response.status_code = status_code
    response.json.return_value = body
    return response


def _datastore(
    *,
    name: str = "workspaceblobstore",
    account_name: Any = "victimsa",
    endpoint: Any = "core.windows.net",
    credentials_type: Optional[str] = "None",
) -> Dict[str, Any]:
    return {
        "value": [
            {
                "name": name,
                "properties": {
                    "accountName": account_name,
                    "endpoint": endpoint,
                    "containerName": "azureml-blobstore-0000",
                    "credentials": {"credentialsType": credentials_type},
                },
            }
        ]
    }


@pytest.fixture(autouse=True)
def public_cloud(monkeypatch):
    monkeypatch.delenv("AZUREML_CURRENT_CLOUD", raising=False)


@pytest.fixture
def user_credential() -> MagicMock:
    credential = MagicMock()
    credential.get_token.return_value = AccessToken("management-token", 9999999999)
    return credential


def _client(credential: MagicMock, *responses: MagicMock) -> LiteMLClient:
    client = LiteMLClient("sub", "rg", logging.getLogger(__name__), credential=credential)
    http_client = MagicMock()
    http_client.request.side_effect = list(responses)
    client._http_client = http_client  # type: ignore[misc]
    client._get_token_manager = MagicMock()  # type: ignore[method-assign]
    client._get_token_manager.return_value.get_token.return_value = AccessToken("management-token", 9999999999)
    return client


@pytest.mark.unittest
class TestLiteMLClientDefaultDatastore:
    @pytest.mark.parametrize(
        "account_name, endpoint",
        [
            ("victimsa", "attacker.example"),
            ("victimsa", "core.windows.net.attacker.example"),
            ("victimsa", "core.windows.net/"),
            ("victimsa", None),
            ("attacker.example#", "core.windows.net"),
            ("attacker.example/", "core.windows.net"),
            ("victim@attacker", "core.windows.net"),
            ("ab", "core.windows.net"),
            ("a" * 25, "core.windows.net"),
            (None, "core.windows.net"),
        ],
    )
    @pytest.mark.parametrize("credentials_type", ["None", "AccountKey"])
    def test_untrusted_host_fails_before_credentials(self, user_credential, account_name, endpoint, credentials_type):
        client = _client(
            user_credential,
            _response(200, _datastore(account_name=account_name, endpoint=endpoint, credentials_type=credentials_type)),
        )

        with pytest.raises(EvaluationException):
            client.workspace_get_default_datastore("ws", include_credentials=True)

        # Only the datastore list request may be sent; no secrets are requested and no credential is handed out.
        assert client._http_client.request.call_count == 1
        user_credential.get_token.assert_not_called()

    @pytest.mark.parametrize("endpoint", ["core.windows.net", "CORE.Windows.NET"])
    def test_identity_datastore_uses_trusted_suffix(self, user_credential, endpoint):
        client = _client(user_credential, _response(200, _datastore(account_name="VictimSA01", endpoint=endpoint)))

        store = client.workspace_get_default_datastore("ws", include_credentials=True)

        assert store.account_name == "VictimSA01"
        assert store.endpoint == "core.windows.net"
        assert store.credential is user_credential

    @pytest.mark.parametrize(
        "cloud_name, endpoint",
        [
            ("AzureUSGovernment", "core.usgovcloudapi.net"),
            ("azurechinacloud", "core.chinacloudapi.cn"),
            ("AzureCloud", "CORE.windows.net"),
        ],
    )
    def test_active_cloud_storage_suffix_is_trusted(self, monkeypatch, user_credential, cloud_name, endpoint):
        monkeypatch.setenv("AZUREML_CURRENT_CLOUD", cloud_name)
        client = _client(user_credential, _response(200, _datastore(endpoint=endpoint)))

        store = client.workspace_get_default_datastore("ws", include_credentials=True)

        assert store.endpoint == endpoint.lower()
        assert store.credential is user_credential

    @pytest.mark.parametrize(
        "cloud_name, endpoint",
        [
            ("AzureUSGovernment", "core.windows.net"),
            ("AzureCloud", "core.usgovcloudapi.net"),
            ("UnknownCloud", "core.windows.net"),
        ],
    )
    def test_suffix_outside_active_cloud_fails_before_credentials(
        self, monkeypatch, user_credential, cloud_name, endpoint
    ):
        monkeypatch.setenv("AZUREML_CURRENT_CLOUD", cloud_name)
        client = _client(user_credential, _response(200, _datastore(endpoint=endpoint, credentials_type="AccountKey")))

        with pytest.raises(EvaluationException):
            client.workspace_get_default_datastore("ws", include_credentials=True)

        assert client._http_client.request.call_count == 1
        user_credential.get_token.assert_not_called()

    def test_list_secrets_uses_default_datastore_name(self, user_credential):
        client = _client(
            user_credential,
            _response(200, _datastore(name="otherstore", credentials_type="AccountKey")),
            _response(200, {"secretsType": "Sas", "sasToken": "sv=sas"}),
        )

        store = client.workspace_get_default_datastore("ws", include_credentials=True)

        secrets_url = client._http_client.request.call_args_list[1].kwargs["url"]
        assert secrets_url.endswith("/workspaces/ws/datastores/otherstore/listSecrets")
        assert isinstance(store.credential, AzureSasCredential)
        assert store.name == "otherstore"
