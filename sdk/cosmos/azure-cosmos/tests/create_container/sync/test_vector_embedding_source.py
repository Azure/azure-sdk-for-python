# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Create containers whose vector embedding policy names an embedding source, so the service
can create embeddings from item fields, and check that incomplete sources are rejected.
"""

import copy
import os
import unittest
import uuid

import pytest

import azure.cosmos.exceptions as exceptions
import test_config
from azure.cosmos import CosmosClient, PartitionKey

EGS_SKIP_REASON = (
    "Set COSMOS_ENABLE_EGS_TESTS=1 to run. Needs an account where the service can create "
    "embeddings from item fields (a preview feature)."
)


VectorPolicyTestData = {
    "valid_vector_embedding_policy_with_source": {
        "vectorEmbeddings": [
            {
                "path": "/embedding",
                "dataType": "float32",
                "dimensions": 1536,
                "distanceFunction": "cosine",
                "embeddingSource": {
                    "sourcePaths": [
                        "/journal_title",
                        "/title",
                        "/toc_abstract",
                        "/abstract",
                        "/full_text",
                    ],
                    "deploymentName": "text-embedding-3-small",
                    "modelName": "text-embedding-3-small",
                    "endpoint": "https://example.com",
                    "authType": "ApiKey",
                },
            }
        ]
    },
}

@pytest.mark.cosmosSearchQuery
class TestVectorEmbeddingSource(unittest.TestCase):
    client: CosmosClient = None
    host = test_config.TestConfig.host
    masterKey = test_config.TestConfig.masterKey
    connectionPolicy = test_config.TestConfig.connectionPolicy

    @classmethod
    def setUpClass(cls):
        if (cls.masterKey == '[YOUR_KEY_HERE]' or
                cls.host == '[YOUR_ENDPOINT_HERE]'):
            raise Exception(
                "You must specify your Azure Cosmos account values for "
                "'masterKey' and 'host' at the top of this class to run the "
                "tests.")

        cls.client = CosmosClient(cls.host, cls.masterKey)
        cls.test_db = cls.client.create_database(test_config.unique_database_id("vector-policy"))

    @classmethod
    def tearDownClass(cls):
        test_config.TestConfig.try_delete_database_with_id(cls.client, cls.test_db.id)

    @unittest.skipUnless(os.getenv("COSMOS_ENABLE_EGS_TESTS"), EGS_SKIP_REASON)
    def test_create_vector_embedding_with_embedding_source(self):
        for auth_type in ["ApiKey", "Entra"]:
            vector_embedding_policy = copy.deepcopy(
                VectorPolicyTestData["valid_vector_embedding_policy_with_source"])
            vector_embedding_policy["vectorEmbeddings"][0]["embeddingSource"]["authType"] = auth_type
            container_id = "vector_embedding_source_container_" + auth_type.lower() + "_" + str(uuid.uuid4())
            created_container = self.test_db.create_container(
                id=container_id,
                partition_key=PartitionKey(path="/id"),
                vector_embedding_policy=vector_embedding_policy,
            )
            try:
                properties = created_container.read()
                assert properties["vectorEmbeddingPolicy"] == vector_embedding_policy
            finally:
                self.test_db.delete_container(container_id)

    @unittest.skipUnless(os.getenv("COSMOS_ENABLE_EGS_TESTS"), EGS_SKIP_REASON)
    def test_fail_create_vector_embedding_source_invalid_auth_type(self):
        vector_embedding_policy = copy.deepcopy(
            VectorPolicyTestData["valid_vector_embedding_policy_with_source"])
        vector_embedding_policy["vectorEmbeddings"][0]["embeddingSource"]["authType"] = "NotAnAuthType"

        try:
            self.test_db.create_container(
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
    def test_fail_create_vector_embedding_source_missing_required_fields(self):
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
                self.test_db.create_container(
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
