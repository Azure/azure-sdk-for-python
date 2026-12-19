---
page_type: sample
languages:
  - python
products:
  - azure
  - azure-cosmos-db
urlFragment: cosmos-db-samples
---

# Azure Cosmos DB SQL API client library for Python Samples

The following are code samples that show common scenario operations with the Azure Cosmos DB SQL API client library. Note that the samples use the terms 'Document' and 'Item' interchangably.

Neither the synchronous nor the asynchronous client can create, change, or
run stored procedures or triggers.

Use another tool to create or change a user-defined function (UDF). Once the
UDF exists in the container, either client can call it in a `query_items`
query, for example `SELECT udf.reviewBand(c.total) FROM c`.

Authentication samples use an account key or Microsoft Entra ID (AAD).
Resource tokens, and Cosmos DB users and permissions, are not supported by
either client. Entra ID identities and role assignments are separate from
Cosmos DB users and permissions, so the AAD samples remain.

* [cosmos_responses_management.py](cosmos_responses_management.py) and
  [cosmos_responses_management_async.py](cosmos_responses_management_async.py) -
  Read response headers and diagnostics after a database read, inspect a failed read,
  and use a synchronous callback to observe both outcomes.

* [client_from_connection_string.py](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/cosmos/azure-cosmos/samples/client_from_connection_string.py) and
  [client_from_connection_string_async.py](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/cosmos/azure-cosmos/samples/client_from_connection_string_async.py) -
  Create a client from a connection string, read an existing order, and close
  the client using `with` or `async with`.

* `runtime_configuration.py` - Create a runtime with custom connection and
  HTTP request time limits, share it between two clients, and give each client
  its own default time limit for whole operations. Run with `--async` to create
  the runtime without blocking the event loop. Other samples do not pass
  `runtime` and use the default runtime.

* [examples.py](https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/cosmos/azure-cosmos/samples/examples.py) - Examples of common tasks:
    * Create Database
    * Create Container
    * CRUD operations on Items in Container
    * Query a Container for Items

* [database_management.py](https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/cosmos/azure-cosmos/samples/database_management.py) - Example demonstrating:
    * Basic CRUD operations on a Database resource
    * Query for Database
    * List all Database resources on an account

* [container_management.py](https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/cosmos/azure-cosmos/samples/container_management.py) - Example demonstrating:
    * Basic CRUD operations on a Container resource
    * Query for Container
    * Manage Container Provisioned Throughput
    * List all Container resources in a Database


* [document_management.py](https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/cosmos/azure-cosmos/samples/document_management.py) - Example demonstrating basic CRUD operations on an Item resource.


* [index_management.py](index_management.py) and [index_management_async.py](index_management_async.py) - Configure indexing policies and run vector searches.

* [operation_diagnostics.py](operation_diagnostics.py) - Read request charges and diagnostics for an item and each query page. Run with `--async` for the async client.

* [order_write_retries.py](order_write_retries.py) - Retry an increment with the same tracking ID and read the updated order in a batch. Use a test container. The optional `--delete-partition` flag requests deletion of the sample's randomly named partition.


* [change_feed_management.py](change_feed_management.py) and [change_feed_management_async.py](change_feed_management_async.py) - Read the change feed and resume from a bookmark. Add `--all-versions` only if your account supports `AllVersionsAndDeletes`.

* [feed_range_management.py](https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/cosmos/azure-cosmos/samples/feed_range_management.py) - Example demonstrating feed range operations including:
    * Reading feed ranges from a container
    * Getting a feed range for a specific partition key
    * Checking feed range subset relationships
    * Querying items scoped to a feed range
    * Comparing queries scoped to feed ranges with `partition_key`-based queries
    * Consuming change feed scoped to a feed range
    * Parallel change feed processing using feed ranges

* **Multi-region writes** (`MultiMasterOperations/Program.py`) - Use a dedicated test database on an account with at least two write regions. The sample writes from each region and reads the item to check the outcome of the container's last-writer-wins policy. It does not read or delete conflict records; those APIs are deferred for preview.

* [tracing-open-telemetry](https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/cosmos/azure-cosmos/samples/tracing_open_telemetry.py) - Example demonstrating how to use OpenTelemetry tracing with our SDK.


* [compact_utf8_item_writes.py](https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/cosmos/azure-cosmos/samples/compact_utf8_item_writes.py) - Example demonstrating the `enable_compact_utf8_item_writes` client option:
    * Sending item write bodies as compact UTF-8 instead of `\uXXXX` escape sequences
    * Comparing the resulting request body size for Unicode-heavy items
    * Async version: [compact_utf8_item_writes_async.py](https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/cosmos/azure-cosmos/samples/compact_utf8_item_writes_async.py)

## Prerequisites
* Python 3.10+
* You must have an [Azure subscription](https://azure.microsoft.com/free/) and an
[Azure Cosmos DB account](https://learn.microsoft.com/azure/cosmos-db/create-sql-api-python#create-a-database-account) to run these samples.

## Setup

1. Clone or download this repository.
2. Follow the [installation instructions for 5.0.0b1](../docs/migration-guide.md#1-check-whether-you-can-upgrade)
   or [build the package from source](../CONTRIBUTING.md).
3. Open the sample folder in Visual Studio Code or your IDE of choice.

## Running the samples

1. Open a terminal window and `cd` to the directory that the samples are saved in.
2. Set the environment variables specified in the sample file you wish to run.
3. Follow the usage described in the file, e.g. `python database_management.py`

### Connection-string samples

Set `AZURE_COSMOS_CONNECTION_STRING` to a string containing `AccountEndpoint`
and `AccountKey`. The `sales` database and `orders` container must already
contain an item with ID `order-42` and partition key value `customer-17`.
These samples only read that item; they do not create or delete resources.

Run `python client_from_connection_string.py` or
`python client_from_connection_string_async.py`.

The connection string supplies the account and key. Pass optional client
settings, such as `read_consistency_strategy="Session"`, as keyword arguments, not
inside the connection string. A separate `credential` is not accepted.
For Microsoft Entra authentication, use `CosmosClient(endpoint, credential=...)`
instead.

## Next steps

Check out the [API reference documentation](https://aka.ms/azsdk-python-cosmos-ref) to learn more about
what you can do with the Azure Cosmos DB SQL API client library.
