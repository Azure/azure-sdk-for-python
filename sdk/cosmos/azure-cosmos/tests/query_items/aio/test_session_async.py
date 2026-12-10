# -*- coding: utf-8 -*-
# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

import unittest
import uuid

import pytest

from _fault_injection_transport_async import FaultInjectionTransportAsync
import test_config
from _write_settings_assertions import expect_write_settings
from azure.cosmos.aio import CosmosClient, DatabaseProxy
from azure.cosmos import PartitionKey
from azure.cosmos.http_constants import HttpHeaders
from azure.cosmos._change_feed.feed_range_internal import FeedRangeInternalEpk
from azure.cosmos._routing.routing_range import Range
from azure.core.pipeline.transport._aiohttp import AioHttpTransportResponse
from azure.core.rest import HttpRequest, AsyncHttpResponse
from typing import Awaitable, Callable

AAD_MWR_SKIP_REASON = (
    "MWR topology fault-injection test uses localhost secondary endpoint and is emulator-only."
)


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestSessionAsync(unittest.IsolatedAsyncioTestCase):
    """Test to ensure escaping of non-ascii characters from partition key"""

    created_db: DatabaseProxy = None
    client: CosmosClient = None
    host = test_config.TestConfig.host
    masterKey = test_config.TestConfig.masterKey
    connectionPolicy = test_config.TestConfig.connectionPolicy
    configs = test_config.TestConfig
    TEST_DATABASE_ID = configs.TEST_DATABASE_ID
    TEST_COLLECTION_ID = configs.TEST_MULTI_PARTITION_CONTAINER_ID

    @classmethod
    def setUpClass(cls):
        if cls.masterKey == '[YOUR_KEY_HERE]' or cls.host == '[YOUR_ENDPOINT_HERE]':
            raise Exception("You must specify your Azure Cosmos account values for "
                            "'masterKey' and 'host' at the top of this class to run the "
                            "tests.")

    async def asyncSetUp(self):
        # key-auth client for control-plane operations
        self.key_client, self.key_db, self.client, self.created_db = (
            test_config.TestConfig.create_test_clients_async(self.TEST_DATABASE_ID))
        await self.key_client.__aenter__()
        await self.client.__aenter__()
        self.created_container = self.created_db.get_container_client(self.TEST_COLLECTION_ID)

    async def asyncTearDown(self):
        await self.client.close()
        await self.key_client.close()


    async def test_session_token_with_space_in_container_name_async(self):
        test_container_ref = await self.key_db.create_container(
            "Container with space" + str(uuid.uuid4()),
            PartitionKey(path="/pk"),
        )
        # Data-plane proxy for data operations
        test_container = self.created_db.get_container_client(test_container_ref.id)
        try:
            # Writes send no session token unless the caller gives one
            with expect_write_settings('create_item_async', session_token=None):
                created_document = await test_container.create_item(body={'id': '1' + str(uuid.uuid4()), 'pk': 'mypk'})
            response_session_token = created_document.get_response_headers().get(HttpHeaders.SessionToken)
            read_item = await test_container.read_item(item=created_document['id'], partition_key='mypk')
            query_iterable = test_container.query_items(
                "SELECT * FROM c WHERE c.id = '" + str(created_document['id']) + "'",
                partition_key='mypk')
            rows = [row async for row in query_iterable]
            assert [row["id"] for row in rows] == [created_document["id"]]

            assert (read_item.get_response_headers().get(HttpHeaders.SessionToken) ==
                    response_session_token)
        finally:
            await self.key_db.delete_container(test_container_ref)  # control-plane
