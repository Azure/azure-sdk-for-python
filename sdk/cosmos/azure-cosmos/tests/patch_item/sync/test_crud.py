# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Original sync CRUD tests that patch items, re-run on the Rust path.

Source: ``tests/test_crud.py::TestCRUDOperations``. Each method keeps the
original steps and assertions; only setup changed. Both clients use
``_backend="rust"``. A key client creates a uniquely named database with the
``/pk`` multi-partition container the original class setup provided, and
deletes it afterwards; the data client (AAD in AAD lanes) does the item work.
"""

import pytest
from types import SimpleNamespace
import unittest
import uuid

import azure.cosmos.exceptions as exceptions
from azure.cosmos.http_constants import StatusCodes
from azure.cosmos.partition_key import PartitionKey
from config.clients import create_data_client, create_setup_client


class _PatchSetup(unittest.TestCase):

    no_response_on_write = False

    def setUp(self):
        # Key client owns the database and container; the data client (AAD in
        # AAD lanes) does item work, as in the original.
        self.key_client = create_setup_client(_backend="rust")
        self.addCleanup(self.key_client.close)
        self.client = create_data_client(_backend="rust", no_response_on_write=self.no_response_on_write)
        self.addCleanup(self.client.close)
        self._db_id = "patch_item_crud_" + uuid.uuid4().hex
        key_database = self.key_client.create_database(self._db_id)
        self.addCleanup(self.key_client.delete_database, self._db_id)
        self.configs = SimpleNamespace(TEST_MULTI_PARTITION_CONTAINER_ID="multi_partition_" + uuid.uuid4().hex[:8])
        key_database.create_container(
            id=self.configs.TEST_MULTI_PARTITION_CONTAINER_ID, partition_key=PartitionKey(path="/pk"))
        self.databaseForTest = self.client.get_database_client(self._db_id)


@pytest.mark.cosmosEmulator
class TestNoneOptions(_PatchSetup):
    def test_patch_item_none_options_rust(self):
        # Source: tests/test_none_options.py::TestNoneOptions.test_patch_item_none_options
        orders = self.databaseForTest.get_container_client(self.configs.TEST_MULTI_PARTITION_CONTAINER_ID)
        item = orders.create_item({"id": "order", "pk": "customer"})
        for trigger in ("pre_trigger_include", "post_trigger_include"):
            with pytest.raises(TypeError, match="trigger"):
                orders.patch_item(item["id"], item["pk"], [{"op": "add", "path": "/patched", "value": True}],
                                  **{trigger: None})
        result = orders.patch_item(item["id"], item["pk"], [{"op": "add", "path": "/patched", "value": True}],
                                   filter_predicate=None, session_token=None, etag=None, match_condition=None,
                                   priority=None, no_response=None, retry_write=None, throughput_bucket=None)
        assert result["patched"] is True


@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosLong
@pytest.mark.cosmosAADCircuitBreaker
class TestCRUDOperations(_PatchSetup):
    def test_patch_operations_rust(self):
        # Source: tests/test_crud.py::TestCRUDOperations.test_patch_operations
        created_container = self.databaseForTest.get_container_client(self.configs.TEST_MULTI_PARTITION_CONTAINER_ID)

        pkValue = "patch_item_pk" + str(uuid.uuid4())
        # Create item to patch
        item = {
            "id": "patch_item",
            "pk": pkValue,
            "prop": "prop1",
            "address": {
                "city": "Redmond"
            },
            "company": "Microsoft",
            "number": 3}
        created_container.create_item(item)
        # Define and run patch operations
        operations = [
            {"op": "add", "path": "/color", "value": "yellow"},
            {"op": "remove", "path": "/prop"},
            {"op": "replace", "path": "/company", "value": "CosmosDB"},
            {"op": "set", "path": "/address/new_city", "value": "Atlanta"},
            {"op": "incr", "path": "/number", "value": 7},
            {"op": "move", "from": "/color", "path": "/favorite_color"}
        ]
        patched_item = created_container.patch_item(item="patch_item", partition_key=pkValue,
                                                    patch_operations=operations)
        # Verify results from patch operations
        self.assertNotIn("color", patched_item)
        self.assertNotIn("prop", patched_item)
        self.assertEqual(patched_item.get("company"), "CosmosDB")
        self.assertEqual(patched_item.get("address").get("new_city"), "Atlanta")
        self.assertEqual(patched_item.get("number"), 10)
        self.assertEqual(patched_item.get("favorite_color"), "yellow")

        stored_item = created_container.read_item("patch_item", partition_key=pkValue)
        self.assertNotIn("color", stored_item)
        self.assertNotIn("prop", stored_item)
        self.assertEqual(stored_item.get("favorite_color"), "yellow")

        # Negative test - attempt to replace non-existent field
        operations = [{"op": "replace", "path": "/wrong_field", "value": "wrong_value"}]
        with self.assertRaises(exceptions.CosmosHttpResponseError) as caught:
            created_container.patch_item(item="patch_item", partition_key=pkValue, patch_operations=operations)
        self.assertEqual(caught.exception.status_code, StatusCodes.BAD_REQUEST)

        # Negative test - attempt to remove non-existent field
        operations = [{"op": "remove", "path": "/wrong_field"}]
        with self.assertRaises(exceptions.CosmosHttpResponseError) as caught:
            created_container.patch_item(item="patch_item", partition_key=pkValue, patch_operations=operations)
        self.assertEqual(caught.exception.status_code, StatusCodes.BAD_REQUEST)

        # Negative test - attempt to increment non-number field
        operations = [{"op": "incr", "path": "/company", "value": 3}]
        with self.assertRaises(exceptions.CosmosHttpResponseError) as caught:
            created_container.patch_item(item="patch_item", partition_key=pkValue, patch_operations=operations)
        self.assertEqual(caught.exception.status_code, StatusCodes.BAD_REQUEST)

        # Negative test - attempt to move from non-existent field
        operations = [{"op": "move", "from": "/wrong_field", "path": "/other_field"}]
        with self.assertRaises(exceptions.CosmosHttpResponseError) as caught:
            created_container.patch_item(item="patch_item", partition_key=pkValue, patch_operations=operations)
        self.assertEqual(caught.exception.status_code, StatusCodes.BAD_REQUEST)

    def test_conditional_patching_rust(self):
        # Source: tests/test_crud.py::TestCRUDOperations.test_conditional_patching
        created_container = self.databaseForTest.get_container_client(self.configs.TEST_MULTI_PARTITION_CONTAINER_ID)
        # Create item to patch
        pkValue = "patch_item_pk" + str(uuid.uuid4())
        item = {
            "id": "conditional_patch_item",
            "pk": pkValue,
            "prop": "prop1",
            "address": {
                "city": "Redmond"
            },
            "company": "Microsoft",
            "number": 3}
        created_container.create_item(item)

        # Define patch operations
        operations = [
            {"op": "add", "path": "/color", "value": "yellow"},
            {"op": "remove", "path": "/prop"},
            {"op": "replace", "path": "/company", "value": "CosmosDB"},
            {"op": "set", "path": "/address/new_city", "value": "Atlanta"},
            {"op": "incr", "path": "/number", "value": 7},
            {"op": "move", "from": "/color", "path": "/favorite_color"}
        ]

        # Run patch operations with wrong filter
        num_false = item.get("number") + 1
        filter_predicate = "from root where root.number = " + str(num_false)
        with self.assertRaises(exceptions.CosmosHttpResponseError) as caught:
            created_container.patch_item(item="conditional_patch_item", partition_key=pkValue,
                                         patch_operations=operations, filter_predicate=filter_predicate)
        self.assertEqual(caught.exception.status_code, StatusCodes.PRECONDITION_FAILED)
        unchanged = created_container.read_item(item["id"], partition_key=pkValue)
        self.assertEqual({key: unchanged[key] for key in item}, item)
        self.assertNotIn("color", unchanged)
        self.assertNotIn("favorite_color", unchanged)

        # Run patch operations with correct filter
        filter_predicate = "from root where root.number = " + str(item.get("number"))
        patched_item = created_container.patch_item(item="conditional_patch_item", partition_key=pkValue,
                                                    patch_operations=operations, filter_predicate=filter_predicate)
        # Verify results from patch operations
        self.assertTrue(patched_item.get("color") is None)
        self.assertTrue(patched_item.get("prop") is None)
        self.assertEqual(patched_item.get("company"), "CosmosDB")
        self.assertEqual(patched_item.get("address").get("new_city"), "Atlanta")
        self.assertEqual(patched_item.get("number"), 10)
        self.assertEqual(patched_item.get("favorite_color"), "yellow")

        expected = {
            "id": item["id"], "pk": item["pk"], "company": "CosmosDB",
            "address": {"city": "Redmond", "new_city": "Atlanta"},
            "number": 10, "favorite_color": "yellow",
        }
        self.assertEqual({key: patched_item[key] for key in expected}, expected)
        stored = created_container.read_item(item["id"], partition_key=pkValue)
        self.assertEqual({key: stored[key] for key in expected}, expected)
        for result in (patched_item, stored):
            self.assertNotIn("color", result)
            self.assertNotIn("prop", result)


@pytest.mark.cosmosLong
@pytest.mark.cosmosAADLong
class TestPatchWithoutResponse(_PatchSetup):
    no_response_on_write = True

    def test_patch_operations_rust(self):
        # Source: tests/test_crud_response_payload_on_write_disabled.py::TestCRUDOperationsResponsePayloadOnWriteDisabled.test_patch_operations
        created_container = self.databaseForTest.get_container_client(self.configs.TEST_MULTI_PARTITION_CONTAINER_ID)

        # Create item to patch
        pkValue = "patch_item_pk" + str(uuid.uuid4())
        item = {
            "id": "patch_item",
            "pk": pkValue,
            "prop": "prop1",
            "address": {
                "city": "Redmond"
            },
            "company": "Microsoft",
            "number": 3}
        created_container.create_item(item)
        # Define and run patch operations
        operations = [
            {"op": "add", "path": "/color", "value": "yellow"},
            {"op": "remove", "path": "/prop"},
            {"op": "replace", "path": "/company", "value": "CosmosDB"},
            {"op": "set", "path": "/address/new_city", "value": "Atlanta"},
            {"op": "incr", "path": "/number", "value": 7},
            {"op": "move", "from": "/color", "path": "/favorite_color"}
        ]
        none_response = created_container.patch_item(item="patch_item", partition_key=pkValue,
                                                    patch_operations=operations)
        self.assertDictEqual(none_response, {})

        patched_item = created_container.read_item(item="patch_item", partition_key=pkValue)

        # Verify results from patch operations
        self.assertTrue(patched_item.get("color") is None)
        self.assertTrue(patched_item.get("prop") is None)
        self.assertEqual(patched_item.get("company"), "CosmosDB")
        self.assertEqual(patched_item.get("address").get("new_city"), "Atlanta")
        self.assertEqual(patched_item.get("number"), 10)
        self.assertEqual(patched_item.get("favorite_color"), "yellow")

        # Negative test - attempt to replace non-existent field
        operations = [{"op": "replace", "path": "/wrong_field", "value": "wrong_value"}]
        try:
            created_container.patch_item(item="patch_item", partition_key=pkValue, patch_operations=operations)
        except exceptions.CosmosHttpResponseError as e:
            self.assertEqual(e.status_code, StatusCodes.BAD_REQUEST)

        # Negative test - attempt to remove non-existent field
        operations = [{"op": "remove", "path": "/wrong_field"}]
        try:
            created_container.patch_item(item="patch_item", partition_key=pkValue, patch_operations=operations)
        except exceptions.CosmosHttpResponseError as e:
            self.assertEqual(e.status_code, StatusCodes.BAD_REQUEST)

        # Negative test - attempt to increment non-number field
        operations = [{"op": "incr", "path": "/company", "value": 3}]
        try:
            created_container.patch_item(item="patch_item", partition_key=pkValue, patch_operations=operations)
        except exceptions.CosmosHttpResponseError as e:
            self.assertEqual(e.status_code, StatusCodes.BAD_REQUEST)

        # Negative test - attempt to move from non-existent field
        operations = [{"op": "move", "from": "/wrong_field", "path": "/other_field"}]
        try:
            created_container.patch_item(item="patch_item", partition_key=pkValue, patch_operations=operations)
        except exceptions.CosmosHttpResponseError as e:
            self.assertEqual(e.status_code, StatusCodes.BAD_REQUEST)

    def test_conditional_patching_rust(self):
        # Source: tests/test_crud_response_payload_on_write_disabled.py::TestCRUDOperationsResponsePayloadOnWriteDisabled.test_conditional_patching
        created_container = self.databaseForTest.get_container_client(self.configs.TEST_MULTI_PARTITION_CONTAINER_ID)
        # Create item to patch
        pkValue = "patch_item_pk" + str(uuid.uuid4())
        item = {
            "id": "conditional_patch_item",
            "pk": pkValue,
            "prop": "prop1",
            "address": {
                "city": "Redmond"
            },
            "company": "Microsoft",
            "number": 3}
        created_container.create_item(item)

        # Define patch operations
        operations = [
            {"op": "add", "path": "/color", "value": "yellow"},
            {"op": "remove", "path": "/prop"},
            {"op": "replace", "path": "/company", "value": "CosmosDB"},
            {"op": "set", "path": "/address/new_city", "value": "Atlanta"},
            {"op": "incr", "path": "/number", "value": 7},
            {"op": "move", "from": "/color", "path": "/favorite_color"}
        ]

        # Run patch operations with wrong filter
        num_false = item.get("number") + 1
        filter_predicate = "from root where root.number = " + str(num_false)
        try:
            created_container.patch_item(item="conditional_patch_item", partition_key=pkValue,
                                         patch_operations=operations, filter_predicate=filter_predicate)
        except exceptions.CosmosHttpResponseError as e:
            self.assertEqual(e.status_code, StatusCodes.PRECONDITION_FAILED)

        # Run patch operations with correct filter
        headers = {}
        filter_predicate = "from root where root.number = " + str(item.get("number"))
        none_Response = created_container.patch_item(item="conditional_patch_item",
                                                    partition_key=pkValue,
                                                    patch_operations=operations,
                                                    filter_predicate=filter_predicate,
                                                    response_hook=lambda response_headers, _: headers.update(response_headers))
        self.assertDictEqual(none_Response, {})

        patched_item = created_container.read_item(item="conditional_patch_item", partition_key=pkValue)
        self.assertEqual(headers['etag'], patched_item['_etag'])

        # Verify results from patch operations
        self.assertTrue(patched_item.get("color") is None)
        self.assertTrue(patched_item.get("prop") is None)
        self.assertEqual(patched_item.get("company"), "CosmosDB")
        self.assertEqual(patched_item.get("address").get("new_city"), "Atlanta")
        self.assertEqual(patched_item.get("number"), 10)
        self.assertEqual(patched_item.get("favorite_color"), "yellow")
