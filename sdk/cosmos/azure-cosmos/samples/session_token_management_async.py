# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See LICENSE.txt in the project root for
# license information.
# -------------------------------------------------------------------------
import asyncio
import json
import random
import uuid
from contextlib import AsyncExitStack
from typing import Dict, Any

from azure.core import MatchConditions
from azure.cosmos.aio import CosmosClient

import config
from azure.identity.aio import DefaultAzureCredential
from azure.cosmos.http_constants import HttpHeaders

# ----------------------------------------------------------------------------------------------------------
# Prerequisites -
#
# 1. An Azure Cosmos account -
#    https://azure.microsoft.com/documentation/articles/documentdb-create-account/
#
# 2. Microsoft Azure Cosmos PyPi package -
#    https://pypi.python.org/pypi/azure-cosmos/
# ----------------------------------------------------------------------------------------------------------
# Sample - demonstrates how to manage session tokens. By default, the SDK manages session tokens for you. These samples
# are for use cases where you want to manage session tokens yourself.
#
# 1. Storing session tokens in a cache by feed range from the partition key.
#
# 2. Storing session tokens in a cache by feed range from the container.
#
# ----------------------------------------------------------------------------------------------------------
# Note -
#
# Configure an existing database and container partitioned by /pk in config.py.
# The Microsoft Entra identity needs permission to read metadata and create and delete items.
# ----------------------------------------------------------------------------------------------------------

HOST = config.settings['host']
DATABASE_ID = config.settings['database_id']
CONTAINER_ID = config.settings['container_id']

async def storing_session_tokens_pk(container, cleanup):
    print('1. Storing session tokens in a cache by feed range from the partition key.')


    cache: Dict[str, Any] = {}

    # Everything below is just a simulation of what could be run on different machines and clients
    # to store session tokens in a cache by feed range from the partition key.
    # The cache is a Dict here for simplicity but in a real-world scenario, it would be some service.

    # populating cache with session tokens
    for i in range(5):
        item = {
            'id': 'item' + str(uuid.uuid4()),
            'name': 'sample',
            'pk': 'A' + str(random.randint(1, 10))
        }
        target_feed_range = await container.feed_range_from_partition_key(item['pk'])
        await perform_create_item_with_cached_session_token(cache, container, item, target_feed_range, cleanup)

async def perform_create_item_with_cached_session_token(cache, container, item, target_feed_range, cleanup):
    # Serialize the target range so it can be used as a dictionary key.
    target_range_key = json.dumps(target_feed_range)
    session_token = cache.get(target_range_key)
    response = await container.create_item(item, session_token=session_token, no_response=False)
    cleanup.push_async_callback(
        container.delete_item, item=item["id"], partition_key=item["pk"],
        etag=response["_etag"], match_condition=MatchConditions.IfNotModified,
    )
    response_session_token = response.get_response_headers()[HttpHeaders.SessionToken]
    feed_ranges_and_session_tokens = [(json.loads(key), token) for key, token in cache.items()]
    feed_ranges_and_session_tokens.append((target_feed_range, response_session_token))
    latest_session_token = await container.get_latest_session_token(feed_ranges_and_session_tokens, target_feed_range)
    cache[target_range_key] = latest_session_token


async def storing_session_tokens_container_feed_ranges(container, cleanup):
    print('2. Storing session tokens in a cache by feed range from the container.')

    # The cache is a dictionary here for simplicity but in a real-world scenario, it would be some service.
    cache: Dict[str, Any] = {}

    # Everything below is just a simulation of what could be run on different machines and clients
    # to store session tokens in a cache by feed range from the partition key.
    feed_ranges = [feed_range async for feed_range in container.read_feed_ranges()]

    # populating cache with session tokens
    for i in range(5):
        item = {
            'id': 'item' + str(uuid.uuid4()),
            'name': 'sample',
            'pk': 'A' + str(random.randint(1, 10))
        }
        feed_range_from_pk = await container.feed_range_from_partition_key(item['pk'])
        target_feed_range = {}
        for feed_range in feed_ranges:
            if await container.is_feed_range_subset(feed_range, feed_range_from_pk):
                target_feed_range = feed_range
                break
        await perform_create_item_with_cached_session_token(cache, container, item, target_feed_range, cleanup)


async def run_sample():
    async with DefaultAzureCredential() as credential, CosmosClient(HOST, credential) as client:
        container = client.get_database_client(DATABASE_ID).get_container_client(CONTAINER_ID)
        properties = await container.read()
        if properties["partitionKey"]["paths"] != ["/pk"]:
            raise ValueError(f"Container {CONTAINER_ID} must be partitioned by /pk.")

        async with AsyncExitStack() as cleanup:
            await storing_session_tokens_pk(container, cleanup)
            await storing_session_tokens_container_feed_ranges(container, cleanup)

    print("\nrun_sample done")


if __name__ == '__main__':
    asyncio.run(run_sample())
