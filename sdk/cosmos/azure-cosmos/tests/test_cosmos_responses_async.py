# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import unittest
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

import test_config
from azure.cosmos import PartitionKey
from azure.cosmos.aio import CosmosClient, ContainerProxy, DatabaseProxy
from azure.cosmos.http_constants import HttpHeaders


# TODO: add more tests in this file once we have response headers in control plane operations
# TODO: add query tests once those changes are available

@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestCosmosResponsesAsync(unittest.IsolatedAsyncioTestCase):
    """Python Cosmos Responses Tests.
    """

    configs = test_config.TestConfig
    host = configs.host
    masterKey = configs.masterKey
    TEST_DATABASE_ID = configs.TEST_DATABASE_ID

    @classmethod
    def setUpClass(cls):
        if (cls.masterKey == '[YOUR_KEY_HERE]' or
                cls.host == '[YOUR_ENDPOINT_HERE]'):
            raise Exception(
                "You must specify your Azure Cosmos account values for "
                "'masterKey' and 'host' at the top of this class to run the "
                "tests.")

    async def asyncSetUp(self):
        # Key/data client setup (partial migration â€” most tests in this file are
        # control-plane response-shape tests that fundamentally exercise
        # `client.create_database` / `create_container` / `replace_throughput`,
        # which cannot run under an AAD data-plane token).
        self.client = CosmosClient(self.host, self.masterKey)
        self.addAsyncCleanup(self.client.close)
        self.test_database = self.client.get_database_client(self.TEST_DATABASE_ID)
        self.data_client = test_config.TestConfig.create_data_client_async()
        self.addAsyncCleanup(self.data_client.close)
        self.data_test_database = self.data_client.get_database_client(self.TEST_DATABASE_ID)

    async def _create_database_for_test(self, *, id=None, if_not_exists=False, **kwargs):
        database_id = id or test_config.unique_database_id("responses")
        self.addAsyncCleanup(test_config.TestConfig.try_delete_database_with_id_async, self.client, database_id)
        create = self.client.create_database_if_not_exists if if_not_exists else self.client.create_database
        return await create(id=database_id, **kwargs)

    async def _create_container_for_test(self, *, id=None, if_not_exists=False, **kwargs):
        container_id = id or "responses_test" + str(uuid.uuid4())
        self.addAsyncCleanup(test_config.TestConfig.try_delete_container_with_id_async, self.test_database, container_id)
        create = (
            self.test_database.create_container_if_not_exists if if_not_exists else self.test_database.create_container
        )
        return await create(id=container_id, **kwargs)

    async def test_point_operation_headers_async(self):
        # Container create stays on key-auth (control-plane); data ops route through AAD.
        container_id = "responses_test" + str(uuid.uuid4())
        await self._create_container_for_test(id=container_id, partition_key=PartitionKey(path="/company"))
        container = self.data_test_database.get_container_client(container_id)
        first_response = await container.upsert_item({"id": str(uuid.uuid4()), "company": "Microsoft"})
        lsn = first_response.get_response_headers()['lsn']

        create_response = await container.create_item({"id": str(uuid.uuid4()), "company": "Microsoft"})
        assert len(create_response.get_response_headers()) > 0
        assert int(lsn) + 1 == int(create_response.get_response_headers()['lsn'])
        lsn = create_response.get_response_headers()['lsn']

        read_response = await container.read_item(create_response['id'], create_response['company'])
        assert len(read_response.get_response_headers()) > 0

        upsert_response = await container.upsert_item({"id": str(uuid.uuid4()), "company": "Microsoft"})
        assert len(upsert_response.get_response_headers()) > 0
        assert int(lsn) + 1 == int(upsert_response.get_response_headers()['lsn'])
        lsn = upsert_response.get_response_headers()['lsn']

        upsert_response['replace'] = True
        replace_response = await container.replace_item(upsert_response['id'], upsert_response)
        assert replace_response['replace'] is not None
        assert len(replace_response.get_response_headers()) > 0
        assert int(lsn) + 1 == int(replace_response.get_response_headers()['lsn'])

        batch = []
        for i in range(50):
            batch.append(("create", ({"id": "item" + str(i), "company": "Microsoft"},)))
        batch_response = await container.execute_item_batch(batch_operations=batch, partition_key="Microsoft")
        assert len(batch_response.get_response_headers()) > 0
        assert int(lsn) + 1 < int(batch_response.get_response_headers()['lsn'])

    async def test_create_database_headers_async(self):
        first_response = await self._create_database_for_test(return_properties=True)

        assert len(first_response[1].get_response_headers()) > 0

    async def test_create_database_returns_database_proxy_async(self):
        first_response = await self._create_database_for_test()
        assert isinstance(first_response, DatabaseProxy)

    async def test_create_database_if_not_exists_headers_async(self):
        first_response = await self._create_database_for_test(if_not_exists=True, return_properties=True)
        assert len(first_response[1].get_response_headers()) > 0

    async def test_create_database_if_not_exists_headers_negative_async(self):
        # Both calls must target the same id so the second one exercises the
        # already-exists path; the id is run-scoped so a leftover database from another
        # run can't make the first call take that path too.
        database_id = test_config.unique_database_id("responses-negative")
        first_response = await self._create_database_for_test(id=database_id, if_not_exists=True, return_properties=True)
        second_response = await self.client.create_database_if_not_exists(id=database_id, return_properties=True)
        assert len(second_response[1].get_response_headers()) > 0

    async def test_create_container_headers_async(self):
        first_response = await self._create_container_for_test(
            partition_key=PartitionKey(path="/company"), return_properties=True
        )
        assert len(first_response[1].get_response_headers()) > 0

    async def test_create_container_returns_container_proxy_async(self):
        first_response = await self._create_container_for_test(partition_key=PartitionKey(path="/company"))
        assert isinstance(first_response, ContainerProxy)

    async def test_create_container_if_not_exists_headers_async(self):
        first_response = await self._create_container_for_test(
            if_not_exists=True, partition_key=PartitionKey(path="/company"), return_properties=True
        )
        assert len(first_response[1].get_response_headers()) > 0

    async def test_create_container_if_not_exists_headers_negative_async(self):
        container_id = "responses_test" + str(uuid.uuid4())
        first_response = await self._create_container_for_test(
            id=container_id, if_not_exists=True, partition_key=PartitionKey(path="/company"), return_properties=True
        )
        second_response = await self.test_database.create_container_if_not_exists(
            id=container_id, partition_key=PartitionKey(path="/company"), return_properties=True
        )
        assert len(second_response[1].get_response_headers()) > 0

    async def test_replace_container_headers_async(self):
        first_response = await self._create_container_for_test(
            if_not_exists=True, partition_key=PartitionKey(path="/company")
        )
        second_response = await self.test_database.replace_container(first_response.id,
                                                               partition_key=PartitionKey(path="/company"), return_properties=True)
        assert len(second_response[1].get_response_headers()) > 0

    async def test_database_read_headers_async(self):
        db = await self._create_database_for_test()
        first_response = await db.read()
        assert len(first_response.get_response_headers()) > 0

    async def test_container_read_headers_async(self):
        container = await self._create_container_for_test(partition_key=PartitionKey(path="/company"))
        first_response = await container.read()
        assert len(first_response.get_response_headers()) > 0

    async def test_container_replace_throughput_async(self):
        container = await self._create_container_for_test(
            partition_key=PartitionKey(path="/company"), offer_throughput=400
        )
        replace_throughput_value = 500
        first_response = await container.replace_throughput(replace_throughput_value)
        assert len(first_response.get_response_headers()) > 0
        new_throughput = await container.get_throughput()
        assert replace_throughput_value == new_throughput.offer_throughput

    async def test_database_replace_throughput_async(self):
        db = await self._create_database_for_test(offer_throughput=400)
        replace_throughput_value = 500
        first_response = await db.replace_throughput(replace_throughput_value)
        assert len(first_response.get_response_headers()) > 0
        new_throughput = await db.get_throughput()
        assert replace_throughput_value == new_throughput.offer_throughput


@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("resource", ["database", "container"])
@pytest.mark.parametrize("assertion_fails", [False, True])
def test_response_resources_cleaned_up_before_clients_close(monkeypatch, resource, assertion_fails):
    events = []
    client = MagicMock()
    client.close = AsyncMock(side_effect=lambda: events.append("close-control"))
    data_client = MagicMock()
    data_client.close = AsyncMock(side_effect=lambda: events.append("close-data"))
    monkeypatch.setattr(test_config.TestConfig, "create_data_client_async", lambda: data_client)
    monkeypatch.setattr(__name__ + ".CosmosClient", lambda *args: client)
    owner = client if resource == "database" else client.get_database_client.return_value
    proxy = MagicMock()
    properties = MagicMock()
    properties.get_response_headers.return_value = {} if assertion_fails else {"header": "value"}
    setattr(owner, "create_{}".format(resource), AsyncMock(return_value=(proxy, properties)))
    delete = AsyncMock(side_effect=lambda *args: events.append("delete"))
    setattr(owner, "delete_{}".format(resource), delete)
    case = TestCosmosResponsesAsync("test_create_{}_headers_async".format(resource))
    result = unittest.TestResult()

    case.run(result)

    assert not result.errors
    assert len(result.failures) == int(assertion_fails)
    resource_id = getattr(owner, "create_{}".format(resource)).call_args.kwargs["id"]
    delete.assert_awaited_once_with(resource_id)
    assert events == ["delete", "close-data", "close-control"]


if __name__ == '__main__':
    unittest.main()
