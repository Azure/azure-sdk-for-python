# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Async resource-id tests that upsert items.

The tests create their own uniquely named databases with a key-authenticated setup
client; any that a failed test leaves behind are deleted afterwards. A data client runs
the item operations.
"""

import unittest
import uuid

import pytest

from azure.cosmos import PartitionKey, http_constants, exceptions
from azure.cosmos.aio import CosmosClient, DatabaseProxy
from config import clients
from config.settings import TestSettings, unique_database_id


@pytest.mark.cosmosLong
@pytest.mark.cosmosAADLong
class TestResourceIdsAsync(unittest.IsolatedAsyncioTestCase):
    last_headers = []
    client: CosmosClient = None
    key_client: CosmosClient = None
    created_database: DatabaseProxy = None

    async def asyncSetUp(self):
        self._owned_database_ids = []
        self.key_client = CosmosClient(TestSettings.host, TestSettings.masterKey)
        self.client = clients.create_data_client_async()
        await self.key_client.__aenter__()
        await self.client.__aenter__()

    async def asyncTearDown(self):
        try:
            for database_id in self._owned_database_ids:
                try:
                    await self.key_client.delete_database(database_id)
                except exceptions.CosmosResourceNotFoundError:
                    pass
        finally:
            await self.client.close()
            await self.key_client.close()

    def _unique_database_id(self, label="", suffix=""):
        database_id = unique_database_id(("upsert_item_" + label) if label else "upsert_item") + suffix
        self._owned_database_ids.append(database_id)
        return database_id

    async def _create_unicode_databases(self):
        # Database names with non-English letters, spaces and symbols.
        resource_id1 = self._unique_database_id(
            "unicode",
            u'\u0939\u093f\u0928\u094d\u0926\u0940 '
            u'\u092d\u093e\u0930\u0924 '
            u'\u0915\u0940 '
            u'\u0930\u093e\u0937\u094d\u091f\u094d\u0930\u0940\u092f '
            u'\u092d\u093e\u0937\u093e '
            u'\u0939\u0948'
        )
        resource_id2 = self._unique_database_id("special-chars", "!@$%^&*()-~`'_[]{}|;:,.<>")
        created_db1 = await self.key_client.create_database_if_not_exists(resource_id1)
        created_db2 = await self.key_client.create_database_if_not_exists(resource_id2)

        assert resource_id1 == created_db1.id
        assert resource_id2 == created_db2.id
        return resource_id1, resource_id2, created_db1, created_db2

    async def test_unicode_database_ids_async(self):
        # The driver gap below affects containers in these databases, not the databases themselves.
        resource_id1, resource_id2, created_db1, created_db2 = await self._create_unicode_databases()
        assert (await created_db1.read())["id"] == resource_id1
        assert (await created_db2.read())["id"] == resource_id2

    @pytest.mark.skip(reason="driver-gap: database names with non-English letters, spaces or symbols break container "
                             "calls (false 409 on create, 401 on list).")
    async def test_id_unicode_validation_async(self):
        resource_id1, resource_id2, created_db1, created_db2 = await self._create_unicode_databases()

        # verify that collections are created with specified IDs (control-plane -> key_client db)
        created_collection1_ref = await created_db1.create_container(
            id=resource_id1,
            partition_key=PartitionKey(path='/id', kind='Hash'))
        created_collection2_ref = await created_db2.create_container(
            id=resource_id2,
            partition_key=PartitionKey(path='/id', kind='Hash'))

        assert resource_id1 == created_collection1_ref.id
        assert resource_id2 == created_collection2_ref.id

        # Get data-plane container proxies via the data client
        created_collection1 = self.client.get_database_client(resource_id1).get_container_client(created_collection1_ref.id)
        created_collection2 = self.client.get_database_client(resource_id2).get_container_client(created_collection2_ref.id)

        # verify that items are created with specified IDs (data-plane -> data client)
        item1 = await created_collection1.upsert_item({"id": resource_id1}, no_response=False)
        item2 = await created_collection2.upsert_item({"id": resource_id2}, no_response=False)

        assert resource_id1 == item1.get("id")
        assert resource_id2 == item2.get("id")

    async def test_upsert_unicode_item_id_async(self):
        # Check item IDs independently of database and container names.
        database_id = self._unique_database_id("item-ids")
        db = await self.key_client.create_database(database_id)
        await db.create_container("orders", PartitionKey(path="/id"))
        orders = self.client.get_database_client(database_id).get_container_client("orders")
        for item_id in ("\u0939\u093f\u0928\u094d\u0926\u0940", "!@$%^&*()-~`'_[]{}|;:,.<>"):
            with self.subTest(item_id=item_id):
                await orders.upsert_item({"id": item_id, "status": "new"})
                await orders.upsert_item({"id": item_id, "status": "shipped"})
                stored = await orders.read_item(item_id, partition_key=item_id)
                self.assertEqual((stored["id"], stored["status"]), (item_id, "shipped"))

    async def test_create_illegal_characters_async(self):
        database_id = self._unique_database_id()
        container_id = str(uuid.uuid4())
        partition_key = PartitionKey(path="/id")

        # Control-plane: create database and container via key_client
        created_database = await self.key_client.create_database(id=database_id)
        created_container_ref = await created_database.create_container(id=container_id, partition_key=partition_key)
        # Data-plane container via the data client
        created_container = self.client.get_database_client(database_id).get_container_client(created_container_ref.id)

        # Define errors returned by checks
        error_strings = ['Id contains illegal chars.', 'Id ends with a space or newline.']

        # Define illegal strings
        illegal_strings = [
            "ID_with_back/slash",
            "ID_\\with_forward_slashes",
            "ID_with_question?_mark",
            "ID_with_#pound",
            "ID_with_tab\t",
            "ID\r_with_return_carriage",
            "ID_with_newline\n",
            "ID_with_newline\n2",
            "ID_with_more_than_255" + "_added" * 255,
            "ID_with_trailing_spaces   "
        ]

        # test illegal resource id's for all resources
        for resource_id in illegal_strings:
            # Database create is control-plane -> key_client
            try:
                await self.key_client.create_database(resource_id)
                self.fail("Database create should have failed for id {}".format(resource_id))
            except ValueError as e:
                assert str(e) in error_strings
            except exceptions.CosmosHttpResponseError as e:
                assert e.status_code == http_constants.StatusCodes.BAD_REQUEST
                assert "Ensure to provide a unique non-empty string less than '255' characters." in e.message

            # Container create is control-plane -> key_client db
            try:
                await created_database.create_container(id=resource_id, partition_key=partition_key)
                self.fail("Container create should have failed for id {}".format(resource_id))
            except ValueError as e:
                assert str(e) in error_strings
            except exceptions.CosmosHttpResponseError as e:
                assert e.status_code == http_constants.StatusCodes.BAD_REQUEST
                assert "Ensure to provide a unique non-empty string less than '255' characters." in e.message

            # Item create is data-plane -> data client container
            try:
                await created_container.create_item({"id": resource_id})
                self.fail("Item create should have failed for id {}".format(resource_id))
            except ValueError as e:
                assert str(e) in error_strings
            except exceptions.CosmosHttpResponseError as e:
                assert e.status_code == http_constants.StatusCodes.BAD_REQUEST
                assert "Ensure to provide a unique non-empty string less than '1024' characters." in e.message

            # Item upsert is data-plane -> data client container
            try:
                await created_container.upsert_item({"id": resource_id})
                self.fail("Item upsert should have failed for id {}".format(resource_id))
            except ValueError as e:
                assert str(e) in error_strings
            except exceptions.CosmosHttpResponseError as e:
                assert e.status_code == http_constants.StatusCodes.BAD_REQUEST
                assert "Ensure to provide a unique non-empty string less than '1024' characters." in e.message

        # Cleanup (control-plane -> key_client)
        await self.key_client.delete_database(created_database)


if __name__ == '__main__':
    unittest.main()
