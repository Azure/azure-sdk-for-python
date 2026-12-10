# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import unittest
import uuid

import pytest

import azure.cosmos.cosmos_client as cosmos_client
import azure.cosmos.exceptions as exceptions
import test_config
from azure.cosmos import http_constants, DatabaseProxy
from azure.cosmos.partition_key import PartitionKey

@pytest.mark.cosmosCircuitBreaker
@pytest.mark.cosmosQuery
@pytest.mark.cosmosAADQuery
class TestCrossPartitionQuery(unittest.TestCase):
    """Test to ensure escaping of non-ascii characters from partition key"""

    created_db: DatabaseProxy = None
    key_db: DatabaseProxy = None
    client: cosmos_client.CosmosClient = None
    config = test_config.TestConfig
    host = config.host
    masterKey = config.masterKey
    connectionPolicy = config.connectionPolicy
    TEST_DATABASE_ID = config.TEST_DATABASE_ID
    TEST_CONTAINER_ID_PREFIX = "Multi Partition Test Collection With Custom PK "

    @classmethod
    def setUpClass(cls):
        if (cls.masterKey == '[YOUR_KEY_HERE]' or
                cls.host == '[YOUR_ENDPOINT_HERE]'):
            raise Exception(
                "You must specify your Azure Cosmos account values for "
                "'masterKey' and 'host' at the top of this class to run the "
                "tests.")

        cls.key_client, cls.key_db, cls.client, cls.created_db = (
            test_config.TestConfig.create_test_clients(cls.TEST_DATABASE_ID))

    def setUp(self):
        self.container_id = self.TEST_CONTAINER_ID_PREFIX + str(uuid.uuid4())
        created_container_ref = self.key_db.create_container(
            id=self.container_id,
            partition_key=PartitionKey(path="/pk"),
            offer_throughput=test_config.TestConfig.THROUGHPUT_FOR_5_PARTITIONS)
        self.created_container = self.created_db.get_container_client(created_container_ref.id)
        # Use key auth for test writes. This avoids flaky failures where a later change feed
        # read can hit a replica that has not finished RBAC propagation for AAD yet.
        self.key_container = self.key_db.get_container_client(created_container_ref.id)

    def tearDown(self):
        try:
            self.key_db.delete_container(self.container_id)
        except exceptions.CosmosHttpResponseError:
            pass


    def test_query_change_feed_with_pk(self):
        # The test targets partition #3
        partition_key = "pk"

        # Read change feed without passing any options
        iter_list = list(self.created_container.query_items_change_feed())
        self.assertEqual(len(iter_list), 0)

        # Read change feed from current should return an empty list
        iter_list = list(self.created_container.query_items_change_feed(partition_key=partition_key))
        self.assertEqual(len(iter_list), 0)
        self.assertTrue('etag' in self.created_container.client_connection.last_response_headers)
        self.assertNotEqual(self.created_container.client_connection.last_response_headers['etag'], '')

        # Read change feed from beginning should return an empty list
        pages = self.created_container.query_items_change_feed(
            is_start_from_beginning=True,
            partition_key=partition_key
        ).by_page()
        iter_list = [item for page in pages for item in page]
        self.assertEqual(len(iter_list), 0)
        self.assertTrue('etag' in self.created_container.client_connection.last_response_headers)
        continuation1 = pages.continuation_token
        self.assertNotEqual(continuation1, '')

        # Create a document. Read change feed should return be able to read that document
        document_definition = {'pk': 'pk', 'id': 'doc1'}
        self.key_container.create_item(body=document_definition)
        pages = self.created_container.query_items_change_feed(
            is_start_from_beginning=True,
            partition_key=partition_key
        ).by_page()
        iter_list = [item for page in pages for item in page]
        self.assertEqual(len(iter_list), 1)
        self.assertEqual(iter_list[0]['id'], 'doc1')
        self.assertTrue('etag' in self.created_container.client_connection.last_response_headers)
        continuation2 = pages.continuation_token
        self.assertNotEqual(continuation2, '')
        self.assertNotEqual(continuation2, continuation1)

        # Create two new documents. Verify that change feed contains the 2 new documents
        # with page size 1 and page size 100
        document_definition = {'pk': 'pk', 'id': 'doc2'}
        self.key_container.create_item(body=document_definition)
        document_definition = {'pk': 'pk', 'id': 'doc3'}
        self.key_container.create_item(body=document_definition)

        for pageSize in [1, 100]:
            # verify iterator
            iter_list = list(self.created_container.query_items_change_feed(
                continuation=continuation2,
                max_item_count=pageSize,
                partition_key=partition_key
            ))
            actual_ids = ''
            for item in iter_list:
                actual_ids += item['id'] + '.'
            self.assertEqual(actual_ids, 'doc2.doc3.')

            # verify by_page
            # the options is not copied, therefore it need to be restored
            pages = self.created_container.query_items_change_feed(
                continuation=continuation2,
                max_item_count=pageSize,
                partition_key=partition_key,
            ).by_page()
            count = 0
            expected_count = 2
            all_fetched_res = []
            for page in pages:
                fetched_res = list(page)
                self.assertEqual(len(fetched_res), min(pageSize, expected_count - count))
                count += len(fetched_res)
                all_fetched_res.extend(fetched_res)

            actual_ids = ''
            for item in all_fetched_res:
                actual_ids += item['id'] + '.'
            self.assertEqual(actual_ids, 'doc2.doc3.')

        # verify reading change feed from the beginning
        pages = self.created_container.query_items_change_feed(
            is_start_from_beginning=True,
            partition_key=partition_key
        ).by_page()
        iter_list = [item for page in pages for item in page]
        expected_ids = ['doc1', 'doc2', 'doc3']
        for i in range(0, len(expected_ids)):
            self.assertEqual(iter_list[i]['id'], expected_ids[i])
        self.assertTrue('etag' in self.created_container.client_connection.last_response_headers)
        continuation3 = pages.continuation_token

        # verify reading empty change feed
        iter_list = list(self.created_container.query_items_change_feed(
            continuation=continuation3,
            is_start_from_beginning=True,
            partition_key=partition_key
        ))
        self.assertEqual(len(iter_list), 0)


if __name__ == "__main__":
    unittest.main()
