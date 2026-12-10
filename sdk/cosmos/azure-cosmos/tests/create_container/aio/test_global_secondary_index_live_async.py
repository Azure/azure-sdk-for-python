# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Create global secondary index containers.

A global secondary index container is a container that the service fills from
a source container using a query. These tests need a separate account set in
GSI_ACCOUNT_HOST and GSI_ACCOUNT_KEY.
"""

import os
import unittest
import uuid

import pytest
from azure.cosmos import GlobalSecondaryIndexDefinition, PartitionKey
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from test_config import unique_database_id


@pytest.mark.cosmosGSI
class TestGlobalSecondaryIndexLiveAsync(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        client = AsyncCosmosClient(
            os.environ["GSI_ACCOUNT_HOST"],
            os.environ["GSI_ACCOUNT_KEY"],
        )
        self.addAsyncCleanup(client.close)
        await client.__aenter__()
        self.test_db = await client.create_database(unique_database_id("gsi"))
        self.addAsyncCleanup(client.delete_database, self.test_db.id)

    async def test_create_gsi_container_async(self):
        """Create a global secondary index container from a GlobalSecondaryIndexDefinition
        and check the stored definition.
        """
        source_container = await self.test_db.create_container(
            id="source-container-" + str(uuid.uuid4())[:8],
            partition_key=PartitionKey(path="/id"),
        )
        gsi_definition = GlobalSecondaryIndexDefinition(
            source_container_id=source_container.id,
            definition="SELECT c.id, c.email, c.name FROM c",
        )
        gsi_container, create_properties = await self.test_db.create_container(
            id="gsi-container-" + str(uuid.uuid4())[:8],
            partition_key=PartitionKey(path="/id"),
            global_secondary_index=gsi_definition,
            return_properties=True,
        )
        self.assertIn("globalSecondaryIndexDefinition", create_properties)
        self.assertNotIn("materializedViewDefinition", create_properties)
        properties = await gsi_container.read()
        self.assertIn("globalSecondaryIndexDefinition", properties)
        self.assertNotIn("materializedViewDefinition", properties)
        gsi_props = properties["globalSecondaryIndexDefinition"]
        self.assertEqual(gsi_props["sourceCollectionId"], source_container.id)
        self.assertEqual(gsi_props["definition"], "SELECT c.id, c.email, c.name FROM c")
        if "status" in gsi_props:
            self.assertIsNotNone(gsi_props["status"])
        await self.test_db.delete_container(gsi_container.id)
        await self.test_db.delete_container(source_container.id)

    async def test_create_gsi_container_with_dict_async(self):
        """Same check, but pass the definition as a plain dict."""
        source_container = await self.test_db.create_container(
            id="source-dict-" + str(uuid.uuid4())[:8],
            partition_key=PartitionKey(path="/id"),
        )
        gsi_dict = {
            "sourceCollectionId": source_container.id,
            "definition": "SELECT c.id, c.category FROM c",
        }
        gsi_container = await self.test_db.create_container(
            id="gsi-dict-" + str(uuid.uuid4())[:8],
            partition_key=PartitionKey(path="/id"),
            global_secondary_index=gsi_dict,
        )
        properties = await gsi_container.read()
        self.assertIn("globalSecondaryIndexDefinition", properties)
        await self.test_db.delete_container(gsi_container.id)
        await self.test_db.delete_container(source_container.id)

    async def test_create_gsi_container_if_not_exists_async(self):
        source_container = await self.test_db.create_container(
            id="source-notexist-" + str(uuid.uuid4())[:8],
            partition_key=PartitionKey(path="/id"),
        )
        gsi_definition = GlobalSecondaryIndexDefinition(
            source_container_id=source_container.id,
            definition="SELECT c.id, c.timestamp FROM c",
        )
        container_id = "gsi-notexist-" + str(uuid.uuid4())[:8]

        gsi_container = await self.test_db.create_container_if_not_exists(
            id=container_id,
            partition_key=PartitionKey(path="/id"),
            global_secondary_index=gsi_definition,
        )
        self.assertEqual(gsi_container.id, container_id)

        gsi_container_again = await self.test_db.create_container_if_not_exists(
            id=container_id,
            partition_key=PartitionKey(path="/id"),
            global_secondary_index=gsi_definition,
        )
        self.assertEqual(gsi_container_again.id, container_id)

        await self.test_db.delete_container(gsi_container.id)
        await self.test_db.delete_container(source_container.id)
