# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Async versions of the embedding-source tests in sync/test_vector_embedding_source.py."""

import copy
import os
import unittest
import uuid

import pytest

import azure.cosmos.exceptions as exceptions
import test_config
from azure.cosmos import CosmosClient as CosmosSyncClient
from azure.cosmos import PartitionKey
from azure.cosmos.aio import CosmosClient
from create_container.sync.test_vector_embedding_source import EGS_SKIP_REASON, VectorPolicyTestData

@pytest.mark.cosmosSearchQuery
class TestVectorEmbeddingSourceAsync(unittest.IsolatedAsyncioTestCase):
    host = test_config.TestConfig.host
    masterKey = test_config.TestConfig.masterKey
    connectionPolicy = test_config.TestConfig.connectionPolicy

    client: CosmosClient = None
    cosmos_sync_client: CosmosSyncClient = None

    TEST_DATABASE_ID = test_config.TestConfig.TEST_DATABASE_ID

    @classmethod
    def setUpClass(cls):
        if (cls.masterKey == '[YOUR_KEY_HERE]' or
                cls.host == '[YOUR_ENDPOINT_HERE]'):
            raise Exception(
                "You must specify your Azure Cosmos account values for "
                "'masterKey' and 'host' at the top of this class to run the "
                "tests.")
        cls.cosmos_sync_client = CosmosSyncClient(cls.host, cls.masterKey)
        cls.test_db = cls.cosmos_sync_client.create_database(test_config.unique_database_id("vector-policy"))

    @classmethod
    def tearDownClass(cls):
        cls.cosmos_sync_client.delete_database(cls.test_db.id)

    async def asyncSetUp(self):
        # Creating and reading containers needs the account key.
        self.client = CosmosClient(self.host, self.masterKey)
        self.test_db = self.client.get_database_client(self.test_db.id)

    async def asyncTearDown(self):
        await self.client.close()

    @unittest.skipUnless(os.getenv("COSMOS_ENABLE_EGS_TESTS"), EGS_SKIP_REASON)
    async def test_create_vector_embedding_with_embedding_source_async(self):
        for auth_type in ["ApiKey", "Entra"]:
            vector_embedding_policy = copy.deepcopy(
                VectorPolicyTestData["valid_vector_embedding_policy_with_source"])
            vector_embedding_policy["vectorEmbeddings"][0]["embeddingSource"]["authType"] = auth_type
            container_id = "vector_embedding_source_container_" + auth_type.lower() + "_" + str(uuid.uuid4())
            created_container = await self.test_db.create_container(
                id=container_id,
                partition_key=PartitionKey(path="/id"),
                vector_embedding_policy=vector_embedding_policy,
            )
            try:
                properties = await created_container.read()
                assert properties["vectorEmbeddingPolicy"] == vector_embedding_policy
            finally:
                await self.test_db.delete_container(container_id)

    @unittest.skipUnless(os.getenv("COSMOS_ENABLE_EGS_TESTS"), EGS_SKIP_REASON)
    async def test_fail_create_vector_embedding_source_invalid_auth_type_async(self):
        vector_embedding_policy = copy.deepcopy(
            VectorPolicyTestData["valid_vector_embedding_policy_with_source"])
        vector_embedding_policy["vectorEmbeddings"][0]["embeddingSource"]["authType"] = "NotAnAuthType"
        try:
            await self.test_db.create_container(
                id="vector_embedding_source_bad_auth_" + str(uuid.uuid4()),
                partition_key=PartitionKey(path="/id"),
                vector_embedding_policy=vector_embedding_policy,
            )
            pytest.fail("Container creation should have failed for invalid embeddingSource authType.")
        except exceptions.CosmosHttpResponseError as e:
            assert e.status_code == 400
            assert "The auth type provided in the embedding source of vector policy is invalid." \
                in e.http_error_message

    @unittest.skipUnless(os.getenv("COSMOS_ENABLE_EGS_TESTS"), EGS_SKIP_REASON)
    async def test_fail_create_vector_embedding_source_missing_required_fields_async(self):
        for field_name in ["sourcePaths", "endpoint", "deploymentName"]:
            vector_embedding_policy = copy.deepcopy(
                VectorPolicyTestData["valid_vector_embedding_policy_with_source"])
            embedding_source = vector_embedding_policy["vectorEmbeddings"][0]["embeddingSource"]
            if field_name == "sourcePaths":
                embedding_source["sourcePaths"] = []
            else:
                del embedding_source[field_name]

            container_id = "vector_embedding_source_missing_" + field_name.lower() + "_" + str(uuid.uuid4())
            try:
                await self.test_db.create_container(
                    id=container_id,
                    partition_key=PartitionKey(path="/id"),
                    vector_embedding_policy=vector_embedding_policy,
                )
                pytest.fail(
                    "Container creation should have failed for embeddingSource missing '{}'.".format(field_name)
                )
            except exceptions.CosmosHttpResponseError as e:
                assert e.status_code == 400, (
                    "Expected 400 for missing '{}', got {}".format(field_name, e.status_code)
                )


if __name__ == '__main__':
    unittest.main()
