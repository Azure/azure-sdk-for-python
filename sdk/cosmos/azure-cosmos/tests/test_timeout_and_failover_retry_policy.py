# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import unittest
import uuid

import pytest

import azure.cosmos.cosmos_client as cosmos_client
import azure.cosmos.exceptions as exceptions
import test_config
from _failover_test_gateway import failover_gateway
from azure.cosmos import _retry_utility, PartitionKey
from azure.cosmos._request_object import RequestObject

COLLECTION = "created_collection"


@pytest.fixture(scope="class")
def setup():
    if (TestTimeoutRetryPolicy.masterKey == '[YOUR_KEY_HERE]' or
            TestTimeoutRetryPolicy.host == '[YOUR_ENDPOINT_HERE]'):
        raise Exception(
            "You must specify your Azure Cosmos account values for "
            "'masterKey' and 'host' at the top of this class to run the "
            "tests.")

    client = cosmos_client.CosmosClient(TestTimeoutRetryPolicy.host, TestTimeoutRetryPolicy.masterKey, read_consistency_strategy="Session",
                                            connection_policy=TestTimeoutRetryPolicy.connectionPolicy)
    created_database = client.get_database_client(TestTimeoutRetryPolicy.TEST_DATABASE_ID)
    created_collection = created_database.create_container(TestTimeoutRetryPolicy.TEST_CONTAINER_SINGLE_PARTITION_ID,
                                                               partition_key=PartitionKey("/pk"))
    yield {
        COLLECTION: created_collection
    }

    created_database.delete_container(TestTimeoutRetryPolicy.TEST_CONTAINER_SINGLE_PARTITION_ID)


def error_codes():
    return [408, 500, 502, 503]


@pytest.mark.cosmosEmulator
@pytest.mark.unittest
class TestTimeoutRetryPolicy:
    host = test_config.TestConfig.host
    masterKey = test_config.TestConfig.masterKey
    connectionPolicy = test_config.TestConfig.connectionPolicy
    TEST_DATABASE_ID = test_config.TestConfig.TEST_DATABASE_ID
    TEST_CONTAINER_SINGLE_PARTITION_ID = "test-timeout-retry-policy-container-" + str(uuid.uuid4())

    @pytest.mark.parametrize("error_code", error_codes())
    def test_cross_region_retry(self, monkeypatch, error_code):
        with failover_gateway(monkeypatch, error_code) as (options, attempts, item):
            with cosmos_client.CosmosClient(**options) as client:
                container = client.get_database_client("db").get_container_client("coll")
                assert container.read_item(item["id"], item["pk"], timeout=10) == item
            assert attempts == [("East US", error_code), ("West US", 200)]

    @pytest.mark.parametrize("error_code", error_codes())
    def test_timeout_failover_retry_policy_for_read_failure(self, monkeypatch, error_code):
        with failover_gateway(monkeypatch, error_code, always_fail=True) as (options, attempts, item):
            with cosmos_client.CosmosClient(**options) as client:
                container = client.get_database_client("db").get_container_client("coll")
                with pytest.raises(exceptions.CosmosHttpResponseError, match="injected read fault") as err:
                    container.read_item(item["id"], item["pk"], timeout=10)
            assert err.value.status_code == error_code
            assert attempts[:2] == [("East US", error_code), ("West US", error_code)]

    @pytest.mark.parametrize("error_code", error_codes())
    def test_timeout_failover_retry_policy_for_write_failure(self, setup, error_code):
        document_definition = {'id': 'failoverDoc' + str(uuid.uuid4()),
                               'pk': 'pk',
                               'name': 'sample document',
                               'key': 'value'}

        self.original_execute_function = _retry_utility.ExecuteFunction
        num_exceptions_503 = max(2, len(setup[COLLECTION].client_connection._global_endpoint_manager.location_cache.write_regional_routing_contexts))
        try:
            # timeouts should fail immediately for writes - except for 503s, which should retry on every preferred location
            num_exceptions = num_exceptions_503 if error_code == 503 else 0
            mf = self.MockExecuteFunction(self.original_execute_function, num_exceptions, error_code)
            _retry_utility.ExecuteFunction = mf
            try:
                setup[COLLECTION].create_item(body=document_definition)
                pytest.fail("Exception was not raised.")
            except exceptions.CosmosHttpResponseError as err:
                assert err.status_code == error_code
        finally:
            _retry_utility.ExecuteFunction = self.original_execute_function

    class MockExecuteFunction(object):
        def __init__(self, org_func, num_exceptions, status_code):
            self.org_func = org_func
            self.counter = 0
            self.num_exceptions = num_exceptions
            self.status_code = status_code

        def __call__(self, func, *args, **kwargs):
            if args and isinstance(args[1], RequestObject):
                request_obj = args[1]
                if request_obj.resource_type == "docs" and request_obj.operation_type == "Query" or \
                        request_obj.resource_type == "pkranges" and request_obj.operation_type == "ReadFeed":
                    # Ignore query or ReadFeed requests
                    return self.org_func(func, *args, **kwargs)
                if self.counter != 0 and self.counter >= self.num_exceptions:
                    return self.org_func(func, *args, **kwargs)
                else:
                    self.counter += 1
                    raise exceptions.CosmosHttpResponseError(
                        status_code=self.status_code,
                        message="Some Exception",
                        response=test_config.FakeResponse({}))
            return self.org_func(func, *args, **kwargs)


if __name__ == '__main__':
    unittest.main()
