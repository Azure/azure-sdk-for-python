# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See LICENSE.txt in the project root for
# license information.
# -------------------------------------------------------------------------
import asyncio
from uuid import uuid4

from azure.core import MatchConditions
from azure.cosmos.aio import CosmosClient
from azure.cosmos import exceptions
from azure.cosmos.http_constants import SubStatusCodes
from azure.cosmos.partition_key import PartitionKey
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
# Sample - demonstrates how to configure custom user agents for async Azure Cosmos DB clients
#
# User agents help identify which application or process is making requests to Cosmos DB.
# Custom user agents are particularly useful for:
#   - Identifying different applications using the same Cosmos DB account
#   - Distinguishing between different versions of your application
#   - Tracking requests from specific microservices or processes
#   - Debugging and monitoring application behavior in diagnostics
#   - Analyzing usage patterns across different client applications
#
# user_agent_suffix identifies your application in the User-Agent header sent to Azure Cosmos DB.
# It doesn't appear in the Python diagnostics report or automatic log summary.
# ----------------------------------------------------------------------------------------------------------
# Note -
#
# This sample creates the configured database and container if they don't exist, and deletes the ones
# it created when it finishes. A database or container that already existed is kept.
# Each time a Container is created the account will be billed for 1 hour of usage based on
# the provisioned throughput (RU/s) of that container.
# ----------------------------------------------------------------------------------------------------------

HOST = config.settings['host']
MASTER_KEY = config.settings['master_key']
DATABASE_ID = config.settings['database_id']
CONTAINER_ID = config.settings['container_id']


async def create_client_with_default_user_agent():
    """
    Create an async Cosmos DB client with the default user agent.
    
    The default user agent includes information about the SDK version and Python version.
    """
    print('\n1. Creating async client with default user agent')
    
    async with CosmosClient(HOST, {'masterKey': MASTER_KEY}):
        print('Async client created with default user agent')
        print('The default user agent includes SDK version, Python version, and platform information')


async def create_client_with_custom_user_agent():
    """
    Create an async Cosmos DB client with a custom user agent suffix.
    
    The user_agent_suffix parameter appends a custom string to the default user agent,
    allowing you to identify your specific application or service.
    """
    print('\n2. Creating async client with custom user agent')
    
    # Add a custom suffix to identify your application
    custom_user_agent = "MyAsyncApplication-1.0.0"
    
    async with CosmosClient(
        HOST,
        {'masterKey': MASTER_KEY},
        user_agent_suffix=custom_user_agent
    ):
        print(f'Async client created with custom user agent: {custom_user_agent}')
        print('This will appear as: [default-user-agent] {}'.format(custom_user_agent))


async def create_client_with_detailed_user_agent():
    """
    Create an async client with a detailed custom user agent including multiple identifiers.
    
    You can include several pieces of information to make diagnostics more useful,
    such as the application name, version and environment. The suffix can be at most
    25 characters long and can contain only letters, digits, '-', '_', '.' and '~'.
    """
    print('\n3. Creating async client with detailed custom user agent')
    
    # Include detailed information about your application
    app_name = "AsyncOrders"
    app_version = "2.3.1"
    environment = "prod"
    
    detailed_user_agent = f"{app_name}-{app_version}-{environment}"
    
    async with CosmosClient(
        HOST,
        {'masterKey': MASTER_KEY},
        user_agent_suffix=detailed_user_agent
    ):
        print(f'Async client created with detailed user agent: {detailed_user_agent}')
        print('The User-Agent header identifies the application and environment')


async def demonstrate_user_agent_in_operations(created):
    """
    Perform async operations with a custom user agent and show how it helps with diagnostics.
    
    The user agent will appear in:
    - Azure Monitor logs
    - Cosmos DB diagnostic logs
    - Request headers sent to the service
    - Performance and usage analytics

    Adds "database" and "container" to created when this sample creates them.
    """
    print('\n4. Demonstrating user agent in async operations')
    
    custom_suffix = "AsyncDemoClient-1.0.0"
    
    async with CosmosClient(
        HOST,
        {'masterKey': MASTER_KEY},
        user_agent_suffix=custom_suffix
    ) as client:
        try:
            # Create database
            try:
                db = await client.create_database(id=DATABASE_ID)
                created.add("database")
            except exceptions.CosmosResourceExistsError:
                db = client.get_database_client(DATABASE_ID)
            print(f'Database created/accessed with user agent: {custom_suffix}')
            
            # Create container
            try:
                container = await db.create_container(
                    id=CONTAINER_ID,
                    partition_key=PartitionKey(path='/id')
                )
                created.add("container")
            except exceptions.CosmosResourceExistsError:
                container = db.get_container_client(CONTAINER_ID)
                for attempt in range(10):
                    try:
                        properties = await container.read()
                        break
                    except exceptions.CosmosResourceNotFoundError as error:
                        if error.sub_status != SubStatusCodes.CONTAINER_CREATE_IN_PROGRESS or attempt == 9:
                            raise
                        await asyncio.sleep(min(0.1 * 2**attempt, 1))
                if properties["partitionKey"]["paths"] != ["/id"]:
                    raise ValueError(f"Unexpected partition key for {CONTAINER_ID}")
            print(f'Container created/accessed with user agent: {custom_suffix}')
            
            item_id = str(uuid4())
            item = {
                'id': item_id,
                'name': 'Async Sample Item',
                'description': 'Created with custom user agent in async operation'
            }
            created_item = await container.create_item(body=item, no_response=False)
            try:
                print(f'Item created with user agent: {custom_suffix}')
                query_iterable = container.query_items(
                    query="SELECT * FROM c WHERE c.id = @id",
                    parameters=[{"name": "@id", "value": item_id}],
                    partition_key=item_id,
                )
                items = [item async for item in query_iterable]
                print(f'Query executed with user agent: {custom_suffix}')
                print(f'Found {len(items)} item(s)')
                print('\nThese requests include your custom User-Agent suffix')
            finally:
                await container.delete_item(
                    item=item_id,
                    partition_key=item_id,
                    etag=created_item["_etag"],
                    match_condition=MatchConditions.IfNotModified,
                )
                print('\nCleanup: Deleted sample item')
            
        except Exception as e:
            print(f'Error during async operations: {e}')
            raise


async def demonstrate_concurrent_operations_with_user_agents():
    """
    Show how different user agents help track concurrent async operations.
    """
    print('\n5. Demonstrating concurrent operations with different user agents')
    
    async def read_database(service, user_agent_suffix):
        async with CosmosClient(
            HOST,
            {'masterKey': MASTER_KEY},
            user_agent_suffix=user_agent_suffix
        ) as client:
            await client.get_database_client(DATABASE_ID).read()
            print(f'{service} read the database with User-Agent suffix: {user_agent_suffix}')
    
    await asyncio.gather(
        read_database("Data ingestion", "AsyncIngestion-1.0.0"),
        read_database("Query service", "AsyncQueryService-1.0.0"),
        read_database("Analytics", "AsyncAnalytics-1.0.0"),
    )


async def delete_created_resources(created):
    """
    Delete only the database or container that this sample created.
    """
    if not created:
        return
    async with CosmosClient(HOST, {'masterKey': MASTER_KEY}) as client:
        if "database" in created:
            # Deleting the database also deletes its container.
            await client.delete_database(DATABASE_ID)
            print(f'\nCleanup: Deleted database {DATABASE_ID}')
        else:
            await client.get_database_client(DATABASE_ID).delete_container(CONTAINER_ID)
            print(f'\nCleanup: Deleted container {CONTAINER_ID}')


async def run_sample():
    """
    Run all async user agent examples.
    """
    print('=' * 70)
    print('Azure Cosmos DB - Async User Agent Management Sample')
    print('=' * 70)
    
    # Example 1: Default user agent
    await create_client_with_default_user_agent()
    
    # Example 2: Simple custom user agent
    await create_client_with_custom_user_agent()
    
    # Example 3: Detailed user agent
    await create_client_with_detailed_user_agent()
    
    created = set()
    try:
        # Example 4: Show user agent in operations
        await demonstrate_user_agent_in_operations(created)

        # Example 5: Concurrent operations
        await demonstrate_concurrent_operations_with_user_agents()
    finally:
        await delete_created_resources(created)
    
    print('\n' + '=' * 70)
    print('Sample completed!')
    print('=' * 70)


if __name__ == '__main__':
    asyncio.run(run_sample())
