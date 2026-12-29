# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See LICENSE.txt in the project root for
# license information.
# -------------------------------------------------------------------------
import time
from uuid import uuid4

from azure.core import MatchConditions
import azure.cosmos.cosmos_client as cosmos_client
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
# Sample - demonstrates how to configure custom user agents for Azure Cosmos DB clients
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


def create_client_with_default_user_agent():
    """
    Create a Cosmos DB client with the default user agent.
    
    The default user agent includes information about the SDK version and Python version.
    """
    print('\n1. Creating client with default user agent')
    
    client = cosmos_client.CosmosClient(HOST, {'masterKey': MASTER_KEY})
    
    print('Client created with default user agent')
    print('The default user agent includes SDK version, Python version, and platform information')
    
    return client


def create_client_with_custom_user_agent():
    """
    Create a Cosmos DB client with a custom user agent suffix.
    
    The user_agent_suffix parameter appends a custom string to the default user agent,
    allowing you to identify your specific application or service.
    """
    print('\n2. Creating client with custom user agent')
    
    # Add a custom suffix to identify your application
    custom_user_agent = "MyApplication-1.0.0"
    
    client = cosmos_client.CosmosClient(
        HOST,
        {'masterKey': MASTER_KEY},
        user_agent_suffix=custom_user_agent
    )
    
    print(f'Client created with custom user agent: {custom_user_agent}')
    print('This will appear as: [default-user-agent] {}'.format(custom_user_agent))
    
    return client


def create_client_with_detailed_user_agent():
    """
    Create a client with a detailed custom user agent including multiple identifiers.
    
    You can include several pieces of information to make diagnostics more useful,
    such as the application name, version and environment. The suffix can be at most
    25 characters long and can contain only letters, digits, '-', '_', '.' and '~'.
    """
    print('\n3. Creating client with detailed custom user agent')
    
    # Include detailed information about your application
    app_name = "OrderService"
    app_version = "2.3.1"
    environment = "prod"
    
    detailed_user_agent = f"{app_name}-{app_version}-{environment}"
    
    client = cosmos_client.CosmosClient(
        HOST,
        {'masterKey': MASTER_KEY},
        user_agent_suffix=detailed_user_agent
    )
    
    print(f'Client created with detailed user agent: {detailed_user_agent}')
    print('The User-Agent header identifies the application and environment')
    
    return client


def create_multiple_clients_with_different_user_agents():
    """
    Demonstrate creating multiple clients with different user agents.
    
    This is useful when you have multiple services or components in your application
    that need to be tracked separately in diagnostics.
    """
    print('\n4. Creating multiple clients with different user agents')
    
    # Client for data ingestion service
    ingestion_client = cosmos_client.CosmosClient(
        HOST,
        {'masterKey': MASTER_KEY},
        user_agent_suffix="DataIngestion-1.0.0"
    )
    print('Created client for data ingestion: DataIngestion-1.0.0')
    
    # Client for query service
    query_client = cosmos_client.CosmosClient(
        HOST,
        {'masterKey': MASTER_KEY},
        user_agent_suffix="QueryService-1.0.0"
    )
    print('Created client for queries: QueryService-1.0.0')
    
    # Client for analytics service
    analytics_client = cosmos_client.CosmosClient(
        HOST,
        {'masterKey': MASTER_KEY},
        user_agent_suffix="AnalyticsService-1.0.0"
    )
    print('Created client for analytics: AnalyticsService-1.0.0')
    
    print('\nEach service uses a different User-Agent header')
    
    return ingestion_client, query_client, analytics_client


def demonstrate_user_agent_in_operations(client, created, custom_suffix="DemoClient-1.0.0"):
    """
    Perform operations with a custom user agent and show how it helps with diagnostics.
    
    The user agent will appear in:
    - Azure Monitor logs
    - Cosmos DB diagnostic logs
    - Request headers sent to the service
    - Performance and usage analytics

    Adds "database" and "container" to created when this sample creates them.
    """
    print('\n5. Demonstrating user agent in operations')
    
    try:
        # Create database
        try:
            db = client.create_database(id=DATABASE_ID)
            created.add("database")
        except exceptions.CosmosResourceExistsError:
            db = client.get_database_client(DATABASE_ID)
        print(f'Database created/accessed with user agent: {custom_suffix}')
        
        # Create container
        try:
            container = db.create_container(
                id=CONTAINER_ID,
                partition_key=PartitionKey(path='/id')
            )
            created.add("container")
        except exceptions.CosmosResourceExistsError:
            container = db.get_container_client(CONTAINER_ID)
            for attempt in range(10):
                try:
                    properties = container.read()
                    break
                except exceptions.CosmosResourceNotFoundError as error:
                    if error.sub_status != SubStatusCodes.CONTAINER_CREATE_IN_PROGRESS or attempt == 9:
                        raise
                    time.sleep(min(0.1 * 2**attempt, 1))
            if properties["partitionKey"]["paths"] != ["/id"]:
                raise ValueError(f"Unexpected partition key for {CONTAINER_ID}")
        print(f'Container created/accessed with user agent: {custom_suffix}')
        
        item_id = str(uuid4())
        item = {
            'id': item_id,
            'name': 'Sample Item',
            'description': 'Created with custom user agent'
        }
        created_item = container.create_item(body=item, no_response=False)
        try:
            print(f'Item created with user agent: {custom_suffix}')
            items = list(container.query_items(
                query="SELECT * FROM c WHERE c.id = @id",
                parameters=[{"name": "@id", "value": item_id}],
                partition_key=item_id,
            ))
            print(f'Query executed with user agent: {custom_suffix}')
            print(f'Found {len(items)} item(s)')
            print('\nThese requests include your custom User-Agent suffix')
        finally:
            container.delete_item(
                item=item_id,
                partition_key=item_id,
                etag=created_item["_etag"],
                match_condition=MatchConditions.IfNotModified,
            )
            print('\nCleanup: Deleted sample item')
        
    except Exception as e:
        print(f'Error during operations: {e}')
        raise

def demonstrate_operations_with_multiple_user_agents():
    """
    Show how different user agents help track multiple operations.
    """
    print('\n6. Demonstrating Multiple operations with different user agents')

    def operation_with_user_agent(user_agent_suffix, operation_name):
        """Helper function to perform operation with specific user agent."""
        client = cosmos_client.CosmosClient(
                HOST,
                {'masterKey': MASTER_KEY},
            user_agent_suffix=user_agent_suffix
        )
        client.get_database_client(DATABASE_ID).read()
        print(f'{operation_name} completed with user agent: {user_agent_suffix}')

    # Run multiple operations with different user agents
    operation_with_user_agent("Worker1-1.0.0", "Worker 1")
    operation_with_user_agent("Worker2-1.0.0", "Worker 2")
    operation_with_user_agent("Worker3-1.0.0", "Worker 3")

    print('\nEach worker uses a different User-Agent suffix')

def delete_created_resources(client, created):
    """
    Delete only the database or container that this sample created.
    """
    if "database" in created:
        # Deleting the database also deletes its container.
        client.delete_database(DATABASE_ID)
        print(f'\nCleanup: Deleted database {DATABASE_ID}')
    elif "container" in created:
        client.get_database_client(DATABASE_ID).delete_container(CONTAINER_ID)
        print(f'\nCleanup: Deleted container {CONTAINER_ID}')

def run_sample():
    """
    Run all user agent examples.
    """
    print('=' * 70)
    print('Azure Cosmos DB - User Agent Management Sample')
    print('=' * 70)
    
    # Example 1: Default user agent
    default_client = create_client_with_default_user_agent()
    
    # Example 2: Simple custom user agent
    custom_client = create_client_with_custom_user_agent()
    
    # Example 3: Detailed user agent
    detailed_client = create_client_with_detailed_user_agent()
    
    # Example 4: Multiple clients with different user agents
    ingestion_client, query_client, analytics_client = create_multiple_clients_with_different_user_agents()
    
    created = set()
    try:
        # Example 5: Show user agent in operations
        demonstrate_user_agent_in_operations(detailed_client, created, "OrderService-2.3.1-prod")

        # Example 6: Operations with different user agents
        demonstrate_operations_with_multiple_user_agents()
    finally:
        delete_created_resources(detailed_client, created)

    print('\n' + '=' * 70)
    print('Sample completed!')
    print('=' * 70)

if __name__ == '__main__':
    run_sample()
