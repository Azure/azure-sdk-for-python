# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See LICENSE.txt in the project root for
# license information.
# -------------------------------------------------------------------------
# These examples are ingested by the documentation system, and are
# displayed in the SDK reference documentation. When editing these
# example snippets, take into consideration how this might affect
# the readability and usability of the reference documentation.

import os
from azure.cosmos import PartitionKey, ThroughputProperties
from azure.cosmos.aio import CosmosClient
import asyncio
import time

# Specify information to connect to the client.
CLEAR_DATABASE = True
CONN_STR = os.environ['CONN_STR']
# Specify information for Database and container.
DB_ID = "Cosmos_Concurrency_DB"
CONT_ID = "Cosmos_Concurrency_Cont"
BATCH_COUNT = 2
ITEMS_PER_BATCH = 4
# specify partition key for the container
pk = PartitionKey(path="/id")

async def wait_for_all(operations):
    # Finish outstanding writes before the caller starts cleanup.
    for result in await asyncio.gather(*operations, return_exceptions=True):
        if isinstance(result, BaseException):
            raise result


# Batch the creation of items for better optimization on performance.
# Note: While the Word `Batch` here is used to describe the subsets of data being created, it is not referring
# to batch operations such as `Transactional Batching` which is a feature of Cosmos DB.
async def create_all_the_items(prefix, c, i):
    await wait_for_all(c.create_item({"id": prefix + str(j)}) for j in range(ITEMS_PER_BATCH))
    print(f"Batch {i} done!")

# The following demonstrates the performance difference between using sequential item creation,
# sequential item creation in batches, and concurrent item creation in batches. This is to show best practice
# in using Cosmos DB for performance.
# It’s important to note that batching a bunch of operations can affect throughput/RUs.
# To avoid using resources, it’s recommended to test things on the emulator of Cosmos DB first.
# The performance improvement shown on the emulator is relative to what you will see on a live account
async def main():
    async with CosmosClient.from_connection_string(CONN_STR) as client:
        # Use a new database so cleanup never deletes a database that was already there.
        # For higher emulator throughput, pass offer_throughput=ThroughputProperties(auto_scale_max_throughput=5000).
        db = await client.create_database(id=DB_ID)
        try:
            container = await db.create_container_if_not_exists(CONT_ID, partition_key=pk)

            # A: Sequential without batching
            timer = time.time()
            print("Starting Sequential Item Creation.")
            for i in range(BATCH_COUNT):
                for j in range(ITEMS_PER_BATCH):
                    await container.create_item({"id": f"{i}-sequential-{j}"})
                print(f"{(i + 1) * ITEMS_PER_BATCH} items created!")
            sequential_item_time = time.time() - timer
            print("Time taken: " + str(sequential_item_time))


            # B: Sequential batches
            # Batching operations can improve performance by dealing with multiple operations at a time.
            timer = time.time()
            print("Starting Sequential Batched Item Creation.")
            for i in range(BATCH_COUNT):
                await create_all_the_items(f"{i}-sequential-Batch-", container, i)
            sequential_batch_time = time.time() - timer
            print("Time taken: " + str(sequential_batch_time))

            # C: Concurrent batches
            # By using asyncio with batching, we can create multiple batches of items concurrently, which means that
            # while one connection is waiting for IO (like waiting for data to arrive),
            # Python can switch context to another connection and make progress there.
            # This can lead to better utilization of system resources and can give the appearance of parallelism,
            # as multiple connections are making progress seemingly at the same time
            timer = time.time()
            print("Starting Concurrent Batched Item Creation.")
            await wait_for_all(create_all_the_items(f"{i}-concurrent-Batch-", container, i) for i in range(BATCH_COUNT))
            concurrent_batch_time = time.time() - timer
            print("Time taken: " + str(concurrent_batch_time))

            # Calculate performance improvement on time metrics.
            sequential_per = 100 * (sequential_item_time - sequential_batch_time) / sequential_item_time
            print(f"Time saved by sequential batching compared with sequential item creation: {sequential_per:.2f}%")
            concurrent_per = 100 * (sequential_item_time - concurrent_batch_time) / sequential_item_time
            print(f"Time saved by concurrent batching compared with sequential item creation: {concurrent_per:.2f}%")

            item_list = [i async for i in container.query_items("SELECT * FROM c")]
            print(f"End of the test. Read {len(item_list)} items.")

        finally:
            if CLEAR_DATABASE:
                await client.delete_database(db.id)
                print(f"Deleted {db.id} database.")


if __name__ == "__main__":
    asyncio.run(main())

