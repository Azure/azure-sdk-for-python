# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------

import json
from unittest.mock import AsyncMock, Mock
from urllib.parse import parse_qs, urlparse

import pytest
from azure.core.pipeline.transport import AsyncHttpTransport, HttpResponse, HttpTransport
from azure.mgmt.containerregistry import ContainerRegistryManagementClient, models
from azure.mgmt.containerregistry.aio import ContainerRegistryManagementClient as AsyncContainerRegistryManagementClient
from devtools_testutils import FakeTokenCredential


@pytest.fixture(scope="session", autouse=True)
def add_sanitizers():
    """These offline tests replace the service-test sanitizer fixture; no proxy is needed."""


@pytest.mark.parametrize("model_type", [models.RegistryProperties, models.RegistryPropertiesUpdateParameters])
@pytest.mark.parametrize(
    "value",
    [
        models.RegistrySingleRegionWrite.ENABLED,
        models.RegistrySingleRegionWrite.DISABLED,
        "Enabled",
        "Disabled",
        "FutureValue",
    ],
)
def test_single_region_write_round_trip(model_type, value):
    wire = model_type(single_region_write=value).as_dict()
    assert wire == {"singleRegionWrite": value}
    restored = model_type(wire)
    assert restored.single_region_write == value
    assert restored.as_dict() == wire


@pytest.mark.parametrize("model_type", [models.RegistryProperties, models.RegistryPropertiesUpdateParameters])
def test_single_region_write_omission(model_type):
    properties = model_type()
    assert properties.single_region_write is None
    assert "singleRegionWrite" not in properties.as_dict()


@pytest.mark.parametrize("model_type", [models.Registry, models.RegistryUpdateParameters])
def test_single_region_write_flattened_model(model_type):
    assert "singleRegionWrite" not in model_type().as_dict().get("properties", {})
    model = model_type(single_region_write=models.RegistrySingleRegionWrite.DISABLED)
    assert model.as_dict()["properties"]["singleRegionWrite"] == "Disabled"
    restored = model_type(model.as_dict())
    assert restored.single_region_write == "Disabled"


class RegistryResponse(HttpResponse):
    def __init__(self, request, body):
        super().__init__(request, None)
        self.status_code = 200
        self.headers = {"Content-Type": "application/json"}
        self.content_type = "application/json"
        self._body = json.dumps(body).encode()

    def body(self):
        return self._body

    def json(self):
        return json.loads(self._body)

    def iter_bytes(self):
        yield self._body

    def iter_raw(self):
        yield self._body

    def read(self):
        return self._body

    def close(self):
        pass


def registry_client(response_body):
    transport = Mock(spec=HttpTransport)
    transport.send.side_effect = lambda request, **kwargs: RegistryResponse(request, response_body)
    client = ContainerRegistryManagementClient(
        FakeTokenCredential(), "00000000-0000-0000-0000-000000000000", transport=transport
    )
    return client, transport


class AsyncRegistryResponse(RegistryResponse):
    async def read(self):
        return self._body

    async def close(self):
        pass


@pytest.mark.parametrize("operation", ["create", "update"])
@pytest.mark.parametrize("value", [None, "Enabled", "Disabled"])
def test_single_region_write_request_body(operation, value):
    client, transport = registry_client({"location": "westus", "properties": {"provisioningState": "Succeeded"}})
    properties = {} if value is None else {"single_region_write": value}
    if operation == "create":
        parameters = models.Registry(
            location="westus",
            sku=models.Sku(name="Premium"),
            properties=models.RegistryProperties(**properties),
        )
        client.registries.begin_create("resourcegroup", "registry", parameters, polling=False).result()
    else:
        parameters = models.RegistryUpdateParameters(properties=models.RegistryPropertiesUpdateParameters(**properties))
        client.registries.begin_update("resourcegroup", "registry", parameters, polling=False).result()
    request = transport.send.call_args.args[0]
    assert request.method == ("PUT" if operation == "create" else "PATCH")
    assert parse_qs(urlparse(request.url).query)["api-version"] == ["2027-02-01-preview"]
    body = json.loads(request.body)
    if value is None:
        assert "singleRegionWrite" not in body["properties"]
    else:
        assert body["properties"]["singleRegionWrite"] == value
        assert isinstance(body["properties"]["singleRegionWrite"], str)


@pytest.mark.parametrize("operation", ["get", "list", "list_by_resource_group"])
@pytest.mark.parametrize("value", [None, "Enabled", "Disabled", "FutureValue"])
def test_single_region_write_response(operation, value):
    properties = {} if value is None else {"singleRegionWrite": value}
    registry = {"location": "westus", "properties": properties}
    client, transport = registry_client(registry if operation == "get" else {"value": [registry]})
    if operation == "get":
        result = client.registries.get("resourcegroup", "registry")
    elif operation == "list":
        result = next(iter(client.registries.list()))
    else:
        result = next(iter(client.registries.list_by_resource_group("resourcegroup")))
    assert result.properties.single_region_write == value
    if value is None:
        assert "singleRegionWrite" not in result.as_dict()["properties"]
    else:
        assert result.as_dict()["properties"]["singleRegionWrite"] == value
    request = transport.send.call_args.args[0]
    assert parse_qs(urlparse(request.url).query)["api-version"] == ["2027-02-01-preview"]


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["create", "update", "get", "list", "list_by_resource_group"])
async def test_single_region_write_async_operations(operation):
    registry = {"location": "westus", "properties": {"singleRegionWrite": "Disabled"}}
    transport = AsyncMock(spec=AsyncHttpTransport)
    transport.send.side_effect = lambda request, **kwargs: AsyncRegistryResponse(
        request, {"value": [registry]} if operation.startswith("list") else registry
    )
    client = AsyncContainerRegistryManagementClient(
        FakeTokenCredential(), "00000000-0000-0000-0000-000000000000", transport=transport
    )
    if operation == "create":
        parameters = models.Registry(
            location="westus",
            sku=models.Sku(name="Premium"),
            properties=models.RegistryProperties(single_region_write=models.RegistrySingleRegionWrite.DISABLED),
        )
        poller = await client.registries.begin_create("resourcegroup", "registry", parameters, polling=False)
        result = await poller.result()
    elif operation == "update":
        parameters = models.RegistryUpdateParameters(
            properties=models.RegistryPropertiesUpdateParameters(single_region_write="Disabled")
        )
        poller = await client.registries.begin_update("resourcegroup", "registry", parameters, polling=False)
        result = await poller.result()
    elif operation == "get":
        result = await client.registries.get("resourcegroup", "registry")
    elif operation == "list":
        result = await anext(client.registries.list())
    else:
        result = await anext(client.registries.list_by_resource_group("resourcegroup"))
    assert result.properties.single_region_write == "Disabled"
    request = transport.send.call_args.args[0]
    assert parse_qs(urlparse(request.url).query)["api-version"] == ["2027-02-01-preview"]
    if operation in ("create", "update"):
        assert json.loads(request.body)["properties"]["singleRegionWrite"] == "Disabled"


def test_preview_features_and_regional_endpoint_alignment():
    registry = models.RegistryProperties(
        single_region_write=models.RegistrySingleRegionWrite.DISABLED,
        regional_endpoints=models.RegionalEndpoints.ENABLED,
        metadata_search=models.MetadataSearch.ENABLED,
        writable_cache_repos=models.WritableCacheRepos.ENABLED,
    )
    assert registry.as_dict() == {
        "singleRegionWrite": "Disabled",
        "regionalEndpoints": "Enabled",
        "metadataSearch": "Enabled",
        "writableCacheRepos": "Enabled",
    }
    connected = models.ConnectedRegistry(
        identity=models.ManagedServiceIdentity(type="SystemAssigned"),
        properties=models.ConnectedRegistryProperties(
            parent=models.ParentProperties(
                sync_properties=models.SyncProperties(auth_type=models.AuthType.MANAGED_IDENTITY)
            )
        ),
    )
    assert connected.as_dict()["properties"]["parent"]["syncProperties"]["authType"] == "ManagedIdentity"
    assert connected.as_dict()["identity"]["type"] == "SystemAssigned"
    client, _ = registry_client({})
    for group in ("archives", "archive_versions", "export_pipelines", "import_pipelines", "pipeline_runs"):
        assert getattr(client, group) is not None
