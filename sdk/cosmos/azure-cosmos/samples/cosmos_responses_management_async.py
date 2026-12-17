# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See LICENSE.txt in the project root for
# license information.
# -------------------------------------------------------------------------
import uuid

from azure.cosmos.aio import CosmosClient
import azure.cosmos.exceptions as exceptions
from azure.cosmos.partition_key import PartitionKey
from azure.cosmos import ThroughputProperties

import asyncio
import config

# ----------------------------------------------------------------------------------------------------------
# Prerequisites -
#
# 1. An Azure Cosmos account -
#    https://azure.microsoft.com/documentation/articles/documentdb-create-account/
#
# 2. Microsoft Azure Cosmos PyPi package -
#    https://pypi.python.org/pypi/azure-cosmos/
# ----------------------------------------------------------------------------------------------------------
# Sample - demonstrates the basic CRUD operations for Control Plane responses for Azure Cosmos
#
# 1. Create Database
#    1.1 - Basic Create Database
#    1.2 - Create Database if not previously existing
#    1.3 - Database Read
#    1.4 - Database Replace Throughput
#
# 2. Create Container
#    2.1 - Basic Create Container
#    2.2 - Create container if not previously existing
#    2.3 - Container Read
#    2.4 - Container Replace Throughput
#
# ----------------------------------------------------------------------------------------------------------
# Note -
#
# Running this sample will create (and delete) multiple Containers on your account.
# Each time a Container is created the account will be billed for 1 hour of usage based on
# the provisioned throughput (RU/s) of that account.
# ----------------------------------------------------------------------------------------------------------

HOST = config.settings['host']
MASTER_KEY = config.settings['master_key']
DATABASE_ID = config.settings['database_id'] + str(uuid.uuid4())
CONTAINER_ID = config.settings['container_id'] + str(uuid.uuid4())


async def create_db_if_not_exists(client, id):
    print("\n1.2 Create Database if not exists")

    try:
        response_properties = await client.create_database_if_not_exists(id=id, return_properties=True)
        print('Database with id \'{0}\' created or retrieved'.format(id))
        print(response_properties[1].get_response_headers())
    except exceptions.CosmosHttpResponseError as e:
        print('Error creating database: {0}'.format(e.message))
        raise


def observe_read(details):
    if details.operation_name == "read_database":
        print(f"Database read: status={details.status_code}, duration={details.duration_ms} ms")


async def read_db(client, id):
    print("\n1.3 Read Database")

    try:
        database = client.get_database_client(id)
        properties = await database.read()
        print('Database with id \'{0}\' was found'.format(id))
        print(properties.get_response_headers())
        if properties.diagnostics is not None:
            print(properties.diagnostics)
    except exceptions.CosmosResourceNotFoundError as error:
        print('A database with id \'{0}\' does not exist'.format(id))
        if error.diagnostics is not None:
            print(error.diagnostics)


async def replace_throughput_db(client, id):
    print("\n1.4 Replace Database Throughput")

    database = None
    try:
        database = await client.create_database(id=id+"1", offer_throughput=400)
        replace_throughput_value = 500
        poller = await database.begin_replace_throughput(replace_throughput_value)
        properties = await poller.result()
        print('Database throughput changed to {0} RU/s'.format(properties.offer_throughput))
        print(properties.get_response_headers())
    except exceptions.CosmosResourceNotFoundError:
        print('Database with id \'{0}\' does not exist'.format(id))
    except exceptions.CosmosHttpResponseError as e:
        print('Error changing database throughput: {0}'.format(e.message))
        raise
    finally:
        if database is not None:
            await client.delete_database(database.id)


async def create_container(db, id):
    """ Execute basic container creation.
    This will create containers with 400 RUs with different indexing, partitioning, and storage options """

    partition_key = PartitionKey(path='/id', kind='Hash')
    print("\n2.1 Create Container - Basic")

    try:
        response_properties = await db.create_container(id=id, partition_key=partition_key, return_properties=True)
        print('Container with id \'{0}\' created'.format(id))
        print(response_properties[1].get_response_headers())
    except exceptions.CosmosResourceExistsError:
        print('A container with id \'{0}\' already exists'.format(id))


async def create_container_if_not_exists(db, id):
    print("\n2.2 Create Container if not exists")

    partition_key = PartitionKey(path='/id', kind='Hash')
    try:
        response_properties = await db.create_container_if_not_exists(id=id, partition_key=partition_key, return_properties=True)
        print('Container with id \'{0}\' created or retrieved'.format(id))
        print(response_properties[1].get_response_headers())
    except exceptions.CosmosHttpResponseError as e:
        print('Error creating container: {0}'.format(e.message))
        raise


async def read_container(db, id):
    print("\n2.3 Get a Container by id")

    try:
        container = db.get_container_client(id)
        properties = await container.read()
        print('Container with id \'{0}\' was found, it\'s link is {1}'.format(container.id, container.container_link))
    except exceptions.CosmosResourceNotFoundError:
        print('A container with id \'{0}\' does not exist'.format(id))


async def replace_throughput_container(db, id):
    print("\n2.4 Replace Container Throughput")

    container = None
    try:
        container = await db.create_container(id=id,  partition_key=PartitionKey(path="/company"), offer_throughput=400)
        replace_throughput_value = 500
        poller = await container.begin_replace_throughput(replace_throughput_value)
        properties = await poller.result()
        print('Container throughput changed to {0} RU/s'.format(properties.offer_throughput))
        print(properties.get_response_headers())
    except exceptions.CosmosResourceNotFoundError:
        print('Container with id \'{0}\' does not exist'.format(id))
    except exceptions.CosmosHttpResponseError as e:
        print('Error changing container throughput: {0}'.format(e.message))
        raise
    finally:
        if container is not None:
            await db.delete_container(container.id)


async def run_sample():
    async with CosmosClient(HOST, {'masterKey': MASTER_KEY}, diagnostics_handler=observe_read) as client:
        throughput_properties = ThroughputProperties(500)
        print("\n=== Database Operations ===")
        print("\n1.1 Create Database")
        db, properties = await client.create_database(
            id=DATABASE_ID, offer_throughput=throughput_properties, return_properties=True
        )
        try:
            print(f"Database with id '{db.id}' created")
            print(properties.get_response_headers())

            # Retrieve the database this run just created.
            await create_db_if_not_exists(client, db.id)

            # read from database
            await read_db(client, DATABASE_ID)
            await read_db(client, DATABASE_ID + "_missing")

            # replace throughput for database
            await replace_throughput_db(client, DATABASE_ID)

            # demonstrate container operations
            print("\n=== Container Operations ===")

            # create a container
            await create_container(db, CONTAINER_ID)

            # create container if not exists
            await create_container_if_not_exists(db, CONTAINER_ID + "_demo")

            # get a container using its id
            await read_container(db, CONTAINER_ID)

            # replace container throughput
            await replace_throughput_container(db, CONTAINER_ID + "demo")
        finally:
            try:
                await client.delete_database(db)
            except exceptions.CosmosResourceNotFoundError:
                pass

    print("\nrun_sample done")


if __name__ == '__main__':
    asyncio.run(run_sample())