# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
import asyncio
import os

from azure.cosmos import PartitionKey, ThroughputProperties, exceptions
from azure.cosmos.aio import CosmosClient as AsyncClient
from azure.cosmos.http_constants import SubStatusCodes

from workload_configs import (
    COSMOS_CONTAINER,
    COSMOS_DATABASE,
    COSMOS_KEY,
    COSMOS_URI,
    MAX_ITEM_INDEX,
    PARTITION_KEY,
    PREFERRED_LOCATIONS,
)
from workload_utils import create_logger, create_seed_item, get_user_agent_suffix


async def write_item_concurrently_initial(container, num_upserts):
    for start in range(0, num_upserts, 100):
        tasks = []
        for i in range(start, min(start + 100, num_upserts)):
            item = create_seed_item(i)
            tasks.append(container.upsert_item(item))
        await asyncio.gather(*tasks)


async def run_workload(client_id: str):
    if not COSMOS_URI or not COSMOS_KEY:
        raise ValueError("Set COSMOS_URI and COSMOS_KEY before creating workload resources.")
    throughput = os.environ.get("COSMOS_THROUGHPUT", "")
    if not throughput.isascii() or not throughput.isdecimal() or throughput.startswith("0"):
        raise ValueError("Set COSMOS_THROUGHPUT to the intended positive RU/s before creating a container.")
    # Key always needs to be used for the initial setup to create the database and container as aad for control plane
    # operations using the dataplane sdk is not supported.
    async with AsyncClient(COSMOS_URI, COSMOS_KEY, preferred_locations=PREFERRED_LOCATIONS,
                           logger=logger, user_agent_suffix=get_user_agent_suffix(client_id)) as client:
        try:
            db = await client.create_database(COSMOS_DATABASE)
        except exceptions.CosmosResourceExistsError:
            db = client.get_database_client(COSMOS_DATABASE)
        key = PartitionKey("/" + PARTITION_KEY)
        try:
            cont = await db.create_container(
                COSMOS_CONTAINER, key, offer_throughput=ThroughputProperties(int(throughput))
            )
        except exceptions.CosmosResourceExistsError:
            cont = db.get_container_client(COSMOS_CONTAINER)
            for attempt in range(10):
                try:
                    properties = await cont.read()
                    break
                except exceptions.CosmosResourceNotFoundError as error:
                    if error.sub_status != SubStatusCodes.CONTAINER_CREATE_IN_PROGRESS or attempt == 9:
                        raise
                    await asyncio.sleep(min(0.1 * 2**attempt, 1))
            if properties["partitionKey"]["paths"] != key["paths"]:
                raise ValueError(f"Unexpected partition key for {COSMOS_CONTAINER}")
        await asyncio.sleep(1)

        try:
            # MAX_ITEM_INDEX is inclusive: suffixes 0 through N require N + 1 items.
            await write_item_concurrently_initial(cont, MAX_ITEM_INDEX + 1)
        except Exception as e:
            logger.error(e)
            raise e


if __name__ == "__main__":
    file_name = os.path.basename(__file__)
    prefix, logger = create_logger(file_name)
    asyncio.run(run_workload(prefix))
