# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import unittest
import uuid
from unittest.mock import MagicMock

import pytest

import test_config
from azure.cosmos import CosmosClient, PartitionKey, ContainerProxy, DatabaseProxy
from azure.cosmos.http_constants import HttpHeaders


# TODO: add more tests in this file once we have response headers in control plane operations
# TODO: add query tests once those changes are available

@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestCosmosResponses(unittest.TestCase):
    """Python Cosmos Responses Tests.
    """

    configs = test_config.TestConfig
    host = configs.host
    masterKey = configs.masterKey
    client: CosmosClient = None
    data_client: CosmosClient = None
    test_database: DatabaseProxy = None
    data_test_database: DatabaseProxy = None
    TEST_DATABASE_ID = configs.TEST_DATABASE_ID

    @classmethod
    def setUpClass(cls):
        if (cls.masterKey == '[YOUR_KEY_HERE]' or
                cls.host == '[YOUR_ENDPOINT_HERE]'):
            raise Exception(
                "You must specify your Azure Cosmos account values for "
                "'masterKey' and 'host' at the top of this class to run the "
                "tests.")
        # Key/data client setup (partial migration â€” most tests in this file are
        # control-plane response-shape tests that fundamentally exercise
        # `client.create_database` / `create_container` / `replace_throughput`,
        # which cannot run under an AAD data-plane token).
        cls.client = CosmosClient(cls.host, cls.masterKey)
        cls.addClassCleanup(cls.client.__exit__, None, None, None)
        cls.test_database = cls.client.get_database_client(cls.TEST_DATABASE_ID)
        cls.data_client = test_config.TestConfig.create_data_client()
        cls.addClassCleanup(cls.data_client.__exit__, None, None, None)
        cls.data_test_database = cls.data_client.get_database_client(cls.TEST_DATABASE_ID)

    def test_point_operation_headers(self):
        # Container create stays on key-auth (control-plane); data ops route through AAD.
        container_id = "responses_test" + str(uuid.uuid4())
        self.test_database.create_container(id=container_id,
                                            partition_key=PartitionKey(path="/company"))
        self.addCleanup(test_config.retry_control_plane, self.test_database.delete_container, container_id)
        container = self.data_test_database.get_container_client(container_id)
        first_response = container.upsert_item({"id": str(uuid.uuid4()), "company": "Microsoft"})
        lsn = first_response.get_response_headers()['lsn']

        create_response = container.create_item({"id": str(uuid.uuid4()), "company": "Microsoft"})
        assert len(create_response.get_response_headers()) > 0
        assert int(lsn) + 1 == int(create_response.get_response_headers()['lsn'])
        lsn = create_response.get_response_headers()['lsn']

        read_response = container.read_item(create_response['id'], create_response['company'])
        assert len(read_response.get_response_headers()) > 0

        upsert_response = container.upsert_item({"id": str(uuid.uuid4()), "company": "Microsoft"})
        assert len(upsert_response.get_response_headers()) > 0
        assert int(lsn) + 1 == int(upsert_response.get_response_headers()['lsn'])
        lsn = upsert_response.get_response_headers()['lsn']

        upsert_response['replace'] = True
        replace_response = container.replace_item(upsert_response['id'], upsert_response)
        assert replace_response['replace'] is not None
        assert len(replace_response.get_response_headers()) > 0
        assert int(lsn) + 1 == int(replace_response.get_response_headers()['lsn'])

        batch = []
        for i in range(50):
            batch.append(("create", ({"id": "item" + str(i), "company": "Microsoft"},)))
        batch_response = container.execute_item_batch(batch_operations=batch, partition_key="Microsoft")
        assert len(batch_response.get_response_headers()) > 0
        assert int(lsn) + 1 < int(batch_response.get_response_headers()['lsn'])

    def test_create_database_headers(self):
        first_response = self.client.create_database(id=test_config.unique_database_id("responses"), return_properties=True)
        self.addCleanup(test_config.retry_control_plane, self.client.delete_database, first_response[0])

        assert len(first_response[1].get_response_headers()) > 0

    def test_create_database_returns_database_proxy(self):
        first_response = self.client.create_database(id=test_config.unique_database_id("responses"))
        self.addCleanup(test_config.retry_control_plane, self.client.delete_database, first_response)
        assert isinstance(first_response, DatabaseProxy)

    def test_create_database_if_not_exists_headers(self):
        first_response = self.client.create_database_if_not_exists(id=test_config.unique_database_id("responses"), return_properties=True)
        self.addCleanup(test_config.retry_control_plane, self.client.delete_database, first_response[0])
        assert len(first_response[1].get_response_headers()) > 0

    def test_create_database_if_not_exists_headers_negative(self):
        # Both calls must target the same id so the second one exercises the
        # already-exists path; the id is run-scoped so a leftover database from another
        # run can't make the first call take that path too.
        database_id = test_config.unique_database_id("responses-negative")
        first_response = self.client.create_database_if_not_exists(id=database_id, return_properties=True)
        self.addCleanup(test_config.retry_control_plane, self.client.delete_database, first_response[0])
        second_response = self.client.create_database_if_not_exists(id=database_id, return_properties=True)
        assert len(second_response[1].get_response_headers()) > 0

    def test_create_container_headers(self):
        first_response = self.test_database.create_container(id="responses_test" + str(uuid.uuid4()),
                                                             partition_key=PartitionKey(path="/company"), return_properties=True)
        self.addCleanup(test_config.retry_control_plane, self.test_database.delete_container, first_response[0])
        assert len(first_response[1].get_response_headers()) > 0

    def test_create_container_returns_container_proxy(self):
        first_response = self.test_database.create_container(id="responses_test" + str(uuid.uuid4()),
                                                        partition_key=PartitionKey(path="/company"))
        self.addCleanup(test_config.retry_control_plane, self.test_database.delete_container, first_response)
        assert isinstance(first_response, ContainerProxy)

    def test_create_container_if_not_exists_headers(self):
        first_response = self.test_database.create_container_if_not_exists(id="responses_test" + str(uuid.uuid4()),
                                                        partition_key=PartitionKey(path="/company"), return_properties=True)
        self.addCleanup(test_config.retry_control_plane, self.test_database.delete_container, first_response[0])
        assert len(first_response[1].get_response_headers()) > 0

    def test_create_container_if_not_exists_headers_negative(self):
        container_id = "responses_test" + str(uuid.uuid4())
        first_response = self.test_database.create_container_if_not_exists(id=container_id,
                                                        partition_key=PartitionKey(path="/company"), return_properties=True)
        self.addCleanup(test_config.retry_control_plane, self.test_database.delete_container, first_response[0])
        second_response = self.test_database.create_container_if_not_exists(id=container_id,
                                                        partition_key=PartitionKey(path="/company"), return_properties=True)
        assert len(second_response[1].get_response_headers()) > 0

    def test_replace_container_headers(self):
        first_response = self.test_database.create_container_if_not_exists(id="responses_test" + str(uuid.uuid4()),
                                                        partition_key=PartitionKey(path="/company"))
        self.addCleanup(test_config.retry_control_plane, self.test_database.delete_container, first_response)
        second_response = self.test_database.replace_container(first_response.id,
                                                               partition_key=PartitionKey(path="/company"), return_properties=True)
        assert len(second_response[1].get_response_headers()) > 0

    def test_database_read_headers(self):
        db = self.client.create_database(id=test_config.unique_database_id("responses"))
        self.addCleanup(test_config.retry_control_plane, self.client.delete_database, db)
        first_response = db.read()
        assert len(first_response.get_response_headers()) > 0

    def test_container_read_headers(self):
        container = self.test_database.create_container(id="responses_test" + str(uuid.uuid4()),
                                                             partition_key=PartitionKey(path="/company"))
        self.addCleanup(test_config.retry_control_plane, self.test_database.delete_container, container)
        first_response = container.read()
        assert len(first_response.get_response_headers()) > 0

    def test_container_replace_throughput(self):
        container = self.test_database.create_container(id="responses_test" + str(uuid.uuid4()),
                                                        partition_key=PartitionKey(path="/company"), offer_throughput=400)
        self.addCleanup(test_config.retry_control_plane, self.test_database.delete_container, container)
        replace_throughput_value = 500
        first_response = container.replace_throughput(replace_throughput_value)
        assert len(first_response.get_response_headers()) > 0
        assert replace_throughput_value == container.get_throughput().offer_throughput

    def test_database_replace_throughput(self):
        db = self.client.create_database(id=test_config.unique_database_id("responses"), offer_throughput=400)
        self.addCleanup(test_config.retry_control_plane, self.client.delete_database, db)
        replace_throughput_value = 500
        first_response = db.replace_throughput(replace_throughput_value)
        assert len(first_response.get_response_headers()) > 0
        assert replace_throughput_value == db.get_throughput().offer_throughput

@pytest.mark.cosmosEmulator
@pytest.mark.parametrize("resource", ["database", "container"])
@pytest.mark.parametrize("assertion_fails", [False, True])
def test_response_resources_cleaned_up(resource, assertion_fails):
    case = TestCosmosResponses("test_create_{}_headers".format(resource))
    proxy = MagicMock()
    properties = MagicMock()
    properties.get_response_headers.return_value = {} if assertion_fails else {"header": "value"}
    owner = MagicMock()
    getattr(owner, "create_{}".format(resource)).return_value = (proxy, properties)
    if resource == "database":
        case.client = owner
    else:
        case.test_database = owner
    result = unittest.TestResult()

    case.run(result)

    assert not result.errors
    assert len(result.failures) == int(assertion_fails)
    getattr(owner, "delete_{}".format(resource)).assert_called_once_with(proxy)


if __name__ == '__main__':
    unittest.main()
