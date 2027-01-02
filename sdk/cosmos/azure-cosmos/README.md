# Azure Cosmos DB SQL API client library for Python

Azure Cosmos DB is a globally distributed, multi-model database service that supports document, key-value, wide-column, and graph databases.

Use the Azure Cosmos DB SQL API SDK for Python to manage databases and the JSON documents they contain in this NoSQL database service. High level capabilities are:

* Create Cosmos DB **databases** and modify their settings
* Create and modify **containers** to store collections of JSON documents
* Create, read, update, and delete the **items** (JSON documents) in your containers
* Query the documents in your database using **SQL-like syntax**

[SDK source code][source_code]
| [Package (PyPI)][cosmos_pypi]
| [Package (Conda)](https://anaconda.org/microsoft/azure-cosmos/)
| [API reference documentation][ref_cosmos_sdk]
| [Product documentation][cosmos_docs]
| [Samples][cosmos_samples]

> This SDK is used for the [SQL API](https://learn.microsoft.com/azure/cosmos-db/sql-query-getting-started). For all other APIs, please check the [Azure Cosmos DB documentation](https://learn.microsoft.com/azure/cosmos-db/introduction) to evaluate the best SDK for your project.

## Getting started

Upgrading from 4.x? Read the [migration guide][migration_guide]
before installing the preview.

### Features not included in this release

This release does not include the features below. They still exist in the
Azure Cosmos DB service, and your data is not changed.

- **Scripts.** You can't manage stored procedures, triggers or user-defined
  functions, or run stored procedures. Queries can still call existing
  user-defined functions, for example `SELECT VALUE udf.band(c.total) FROM c`.
- **Conflicts.** You can't list, query, read or delete conflicts. You can still
  set `conflict_resolution_policy` when creating a container.
- **Trigger options.** `pre_trigger_include` and `post_trigger_include` raise
  `TypeError`.
- **Users, permissions and resource tokens.** Sign in with an account key or a
  Microsoft Entra ID credential.
- **Containers without a partition key.**

### Prerequisites

* Azure subscription - [Create a free account][azure_sub]
* Azure [Cosmos DB account][cosmos_account] - SQL API

If you need a Cosmos DB SQL API account, you can create one with this [Azure CLI][azure_cli] command:

```Bash
az cosmosdb create --resource-group <resource-group-name> --name <cosmos-account-name>
```

### Install the package

This preview requires [CPython 3.10 or later][python]. To install version
5.0.0b1 from PyPI once it's published, run:

```bash
python -m pip install azure-cosmos==5.0.0b1
```

If `pip` can’t find a compatible wheel, it tries to build the package from
source. You’ll need a C compiler and linker, plus access to the Rust
dependencies on crates.io or a mirror. We recommend public Rust 1.97.
To install it with `rustup`, run `rustup toolchain install 1.97 --profile minimal`.

The build uses the Rust standard library for your target platform and the
compiler’s license notices to list the libraries included in the wheel.
To find the Rust installation directory, run `rustup run 1.97 rustc --print sysroot`.
The notices file is `share/doc/rust/COPYRIGHT-library.html` under that directory.

If the file is missing, repair or reinstall the Rust 1.97 toolchain. If the
file is present but the build still can’t identify a dependency or its
license, report the full error to the Azure Cosmos DB Python team.

#### Configure a virtual environment (optional)

Although not required, you can keep your base system and Azure SDK environments isolated from one another if you use a virtual environment. Execute the following commands to configure and then enter a virtual environment with [venv][venv]:

```Bash
python3 -m venv azure-cosmosdb-sdk-environment
source azure-cosmosdb-sdk-environment/bin/activate
```

### Authenticate the client

Interaction with Cosmos DB starts with an instance of the [CosmosClient][ref_cosmosclient] class. You need an **account**, its **URI**, and one of its **account keys** to instantiate the client object.

Use the Azure CLI snippet below to populate two environment variables with the database account URI and its primary master key (you can also find these values in the Azure portal). The snippet is formatted for the Bash shell.

```Bash
RES_GROUP=<resource-group-name>
ACCT_NAME=<cosmos-db-account-name>

export ACCOUNT_URI=$(az cosmosdb show --resource-group $RES_GROUP --name $ACCT_NAME --query documentEndpoint --output tsv)
export ACCOUNT_KEY=$(az cosmosdb list-keys --resource-group $RES_GROUP --name $ACCT_NAME --query primaryMasterKey --output tsv)
```

### Create the client

Once you've populated the `ACCOUNT_URI` and `ACCOUNT_KEY` environment variables, you can create the [CosmosClient][ref_cosmosclient].

```python
from azure.cosmos import CosmosClient

import os
URL = os.environ['ACCOUNT_URI']
KEY = os.environ['ACCOUNT_KEY']
client = CosmosClient(URL, credential=KEY)
```

### Connection settings and timeouts

**Upgrading from v4?** Check existing `timeout` values on `CosmosClient` and
on individual calls. Both sync and async calls can now raise `CosmosClientTimeoutError`
for operations that succeeded in v4.

Use `timeout` to limit how long one operation can take, in seconds, including its retries.
Set it on the client, on a single call, or both. Fractions work: `timeout=0.25` is 250 ms.
`timeout=0` means no time is left, so the call raises `CosmosClientTimeoutError`
without sending a request. A client created with `timeout=0` fails every call that
doesn't set its own timeout. A negative value raises `ValueError`.
For queries, each page gets its own `timeout`.

The first call to a container also looks up the container's details. If the customer
app uses a timeout below one second, make one read with a longer timeout at startup,
such as `timeout=10`. Otherwise, the first calls can keep timing out.

A timeout doesn't undo a write. Check whether the service saved the change
before repeating it.

To change connection settings, create a `CosmosRuntime` and pass it to one or
more clients:

```python
from azure.cosmos import ConnectionPoolOptions, CosmosClient, CosmosRuntime

runtime = CosmosRuntime.create(connection_pool=ConnectionPoolOptions(connection_timeout=3))
client = CosmosClient(URL, credential=KEY, runtime=runtime, timeout=10)
```

| Setting | What it limits | Default |
|---|---|---|
| `connection_timeout` | Opening a connection (0.1 to 6 seconds) | 5 seconds |
| `data_http_request_timeout` | One try of an item request | 6 seconds |
| `metadata_http_request_timeout` | One try of an account, database or container request (0.1 to 65 seconds) | 65 seconds |
| `idle_connection_timeout` | How long an unused connection stays open. If you set it explicitly, the minimum is 300 seconds. | 90 seconds if omitted |
| `max_idle_connections_per_endpoint` | Unused connections kept per endpoint | 1000 |
| `proxy_allowed` | Use the system proxy | `False` |

Async code can use `await CosmosRuntime.create_async(...)`. See
[runtime_configuration.py][cosmos_runtime_configuration_sample]. The client no
longer accepts `connection_timeout`, `request_timeout` or `read_timeout`.

### Compact UTF-8 item writes

By default, the client escapes non-ASCII characters in JSON item bodies, so each such character is sent as a
`\uXXXX` escape sequence. A CJK character that occupies 3 bytes as UTF-8 therefore occupies 6 bytes on the wire, and
a 4-byte emoji occupies 12. For Unicode-heavy items this expansion increases the size of the request sent over the
network and can push a request past the 2 MiB request size limit. Applications writing such items can opt in to
compact UTF-8 serialization when creating the client:

```python
client = CosmosClient(
    URL,
    credential=KEY,
    enable_compact_utf8_item_writes=True,
)
```

The option is disabled by default and applies to create, upsert, replace, patch, and transactional batch item
bodies. Queries, control-plane requests, and responses are unchanged. Semantic request headers - including the
partition-key header - are also unchanged; body-derived headers such as `Content-Length` necessarily reflect the
compact byte count and are recalculated accordingly. Both representations describe the
same JSON document, so the values stored in the service and returned on reads are identical - only the encoding of
the outgoing request body differs. See the [synchronous][sample_compact_utf8_item_writes] and
[asynchronous][sample_compact_utf8_item_writes_async] samples for complete examples.

### AAD Authentication

You can also authenticate a client utilizing your service principal's AAD credentials and the azure identity package. 
You can directly pass in the credentials information to ClientSecretCredential, or use the DefaultAzureCredential:
```python
from azure.cosmos import CosmosClient
from azure.identity import ClientSecretCredential, DefaultAzureCredential

import os
url = os.environ['ACCOUNT_URI']
tenant_id = os.environ['TENANT_ID']
client_id = os.environ['CLIENT_ID']
client_secret = os.environ['CLIENT_SECRET']

# Using ClientSecretCredential
aad_credentials = ClientSecretCredential(
    tenant_id=tenant_id,
    client_id=client_id,
    client_secret=client_secret)

# Using DefaultAzureCredential (recommended)
aad_credentials = DefaultAzureCredential()

client = CosmosClient(url, aad_credentials)
```
Always ensure that the managed identity you use for AAD authentication has `readMetadata` permissions. <br>
More information on how to set up AAD authentication: [Set up RBAC for AAD authentication](https://learn.microsoft.com/azure/cosmos-db/how-to-setup-rbac) <br>
More information on allowed operations for AAD authenticated clients: [RBAC Permission Model](https://aka.ms/cosmos-native-rbac)

### Preferred Locations 
To enable multi-region support in CosmosClient, set the `preferred_locations` parameter. 
Writes go to a region that accepts writes. If you don't set `preferred_locations`, reads use the account's regions in the order that Cosmos DB returns them.
The `preferred_locations` parameter accepts a list of regions for read requests.
Requests are sent to the first region in the list, and if it fails, they move to the next region.

For example, to set West US as the read region, and Central US as the backup read region, the code would look like this:
```python
from azure.cosmos import CosmosClient

import os
URL = os.environ['ACCOUNT_URI']
KEY = os.environ['ACCOUNT_KEY']
client = CosmosClient(URL, credential=KEY, preferred_locations=["West US", "Central US"])
```
If all the regions in the list fail, reads can go to the account's other regions, in the order that Cosmos DB returns them. To keep requests away from a region, use `excluded_locations`. If you exclude every preferred region, the client can still use the write region.

## Key concepts

Once you've initialized a [CosmosClient][ref_cosmosclient], you can interact with the primary resource types in Cosmos DB:

* [Database][ref_database]: A Cosmos DB account can contain multiple databases. When you create a database, you specify the API you'd like to use when interacting with its documents: SQL, MongoDB, Gremlin, Cassandra, or Azure Table. Use the [DatabaseProxy][ref_database] object to manage its containers.

* [Container][ref_container]: A container is a collection of JSON documents. You create (insert), read, update, and delete items in a container by using methods on the [ContainerProxy][ref_container] object.

* Item: An Item is the dictionary-like representation of a JSON document stored in a container. Each Item you add to a container must include an `id` key with a value that uniquely identifies the item within the container.

For more information about these resources, see [Working with Azure Cosmos databases, containers and items][cosmos_resources].


## Read every item in a container

Use `container.query_items("SELECT * FROM c")` on both sync and async clients.
To read only one logical partition, pass its `partition_key`.

A new query can cover up to 100 physical partitions by default. If your container
has 150 physical partitions and you need to read all of them, pass `max_fan_out=150`.

## Note on using queries by id

When using queries that try to find items based on an **id** value, always make sure you are passing in a string type variable. Azure Cosmos DB only allows string id values and if you use any other datatype, this SDK will return no results and no error messages.

## Read consistency strategies

Clients use the account's consistency level by default. Pass
`read_consistency_strategy` on the client or on a read to change it. Accepted
values are `"Default"`, `"Eventual"`, `"Session"`, `"LatestCommitted"` and
`"GlobalStrong"` (only for accounts with Strong consistency).
`consistency_level` is not supported.
```python
from azure.cosmos import CosmosClient

import os
URL = os.environ['ACCOUNT_URI']
KEY = os.environ['ACCOUNT_KEY']
client = CosmosClient(URL, credential=KEY, read_consistency_strategy='Session')
```

### Defaults set by environment variables

For these two settings, the client uses the first value supplied: the call option,
the client option, the environment variable, then the built-in default. `None` leaves a Python option
unset. The runtime reads these variables when it starts. Later changes don't
affect clients that share that runtime. Unrecognized environment values are ignored.

| Environment variable | Effect when the Python options are unset |
|---|---|
| `AZURE_COSMOS_CONTENT_RESPONSE_ON_WRITE` | `true` returns the saved item for create, upsert, replace and patch. It also returns item bodies for reads and writes in a batch, except deletes. `false` suppresses those bodies, including patch results. If unset, only `patch_item` returns the updated item by default. Use `true` or `false`, not `1` or `0`. |
| `AZURE_COSMOS_READ_CONSISTENCY_STRATEGY` | Sets the strategy for calls that accept `read_consistency_strategy`, including database and container reads, queries and the change feed. It doesn't apply to a read inside a batch. To use the account default explicitly, pass `read_consistency_strategy="Default"`. |

### Manage session tokens in your app

A session token marks the changes that a later read must include. With Session
consistency, the client saves the token from each response and sends it on later
reads of the same partition. This lets your app read its own writes.

When several users share one client, one user's read can be delayed until
another user's change is available, if their items are in the same partition.
To avoid this, set `session_capturing_disabled=True`. The client then stops
saving tokens and stops sending saved ones. Your app keeps the token from each
write and passes it on the reads that need that write:
```python
client = CosmosClient(
    URL,
    credential=KEY,
    read_consistency_strategy='Session',
    session_capturing_disabled=True,
)
orders = client.get_database_client('sales').get_container_client('orders')

result = orders.upsert_item({'id': 'order-42', 'customerId': 'customer-17', 'status': 'paid'})
token = result.get_response_headers()['x-ms-session-token']

order = orders.read_item('order-42', partition_key='customer-17', session_token=token)
```

If you leave out `session_token`, the read may not show the update.

You can also set the option on one item call. That value overrides the client
setting for that call only. Leave the option out to keep automatic session tokens.

## Limitations

Currently, the features below are **not supported**. For alternatives options, check the **Workarounds** section below.

### Data Plane Limitations:

* Some cross-partition queries can return multiple pages but can't resume from a continuation token.
  For example, while a `GROUP BY` query still has groups to return, reading `pages.continuation_token`
  raises `ValueError`. Keep reading from the same iterator.
* To count distinct values across partitions, use `SELECT VALUE COUNT(1) FROM (SELECT DISTINCT VALUE c.status FROM c)`.
  The form `SELECT COUNT(1) FROM (SELECT DISTINCT c.status FROM c)` isn't supported.
* Direct TCP Mode access
* Change Feed: Processor
* Change Feed: Read multiple partitions key values

### Control Plane Limitations:

* Get CollectionSizeUsage, DatabaseUsage, and DocumentUsage metrics
* Get the connection string
* Get the minimum RU/s of a container

## Workarounds

### Control Plane Limitations Workaround

Typically, you can use [Azure Portal](https://portal.azure.com/), [Azure Cosmos DB Resource Provider REST API](https://learn.microsoft.com/rest/api/cosmos-db-resource-provider), [Azure CLI](https://learn.microsoft.com/cli/azure/azure-cli-reference-for-cosmos-db) or [PowerShell](https://learn.microsoft.com/azure/cosmos-db/manage-with-powershell) for the control plane unsupported limitations.

### Using The Async Client as a Workaround to Bulk
While the SDK supports transactional batch, support for bulk requests is not yet implemented in the Python SDK. You can use the async client along with this [concurrency sample][cosmos_concurrency_sample] we have developed as a reference for a possible workaround. 
>[WARNING]
> Using the asynchronous client for concurrent operations like shown in this sample will consume a lot of RUs very fast. We **strongly recommend** testing this out against the cosmos emulator first to verify your code works well and avoid incurring charges.



## Boolean Data Type

While the Python language [uses](https://docs.python.org/3/library/stdtypes.html?highlight=boolean#truth-value-testing) "True" and "False" for boolean types, Cosmos DB [accepts](https://learn.microsoft.com/azure/cosmos-db/sql-query-is-bool) "true" and "false" only. In other words, the Python language uses Boolean values with the first uppercase letter and all other lowercase letters, while Cosmos DB and its SQL language use only lowercase letters for those same Boolean values. How to deal with this challenge?

* Your JSON documents created with Python must use "True" and "False", to pass the language validation. The SDK will convert it to "true" and "false" for you. Meaning that "true" and "false" is what will be stored in Cosmos DB.
* If you retrieve those documents with the Cosmos DB Portal's Data Explorer, you will see "true" and "false".
* If you retrieve those documents with this Python SDK, "true" and "false" values will be automatically converted to "True" and "False".

## SQL Queries x FROM Clause Subitems

This SDK uses the [query_items](https://learn.microsoft.com/python/api/azure-cosmos/azure.cosmos.containerproxy?preserve-view=true&view=azure-python#query-items-query--parameters-none--partition-key-none--enable-cross-partition-query-none--max-item-count-none--enable-scan-in-query-none--populate-query-metrics-none----kwargs-) method to submit SQL queries to Azure Cosmos DB.

Cosmos DB SQL language allows you to [get subitems by using the FROM clause](https://learn.microsoft.com/azure/cosmos-db/sql-query-from#get-subitems-by-using-the-from-clause), to reduce the source to a smaller subset. As an example, you can use `select * from Families.children` instead of `select * from Families`. But please note that:

* If you omit `partition_key`, the query can run across multiple partitions. A filter on the partition key can
  narrow it to one partition. For example, if the container's partition key is `/tenantId`,
  `WHERE c.tenantId = 'tenant-a'` can target just that tenant's partition. You can also pass `feed_range`
  to restrict the query to a specific range.
* If you are getting subitems and specifying the `partition_key`, please make sure that your partition key is included in the subitems, which is not true for most of the cases.

## Max Item Count

This is a parameter of the query_items method, an integer indicating the maximum number of items to be returned per page. The `None` value can be specified to let the service determine the optimal item count. This is the recommended configuration value, and the default behavior of this SDK when it is not set.

## Examples

The following sections provide several code snippets covering some of the most common Cosmos DB tasks, including:

* [Create a database](#create-a-database "Create a database")
* [Create a container](#create-a-container "Create a container")
* [Create an analytical store enabled container](#create-an-analytical-store-enabled-container "Create a container")
* [Get an existing container](#get-an-existing-container "Get an existing container")
* [Insert data](#insert-data "Insert data")
* [Read one item](#read-one-item "Read one item")
* [Delete data](#delete-data "Delete data")
* [Query the database](#query-the-database "Query the database")
* [Get database properties](#get-database-properties "Get database properties")
* [Get database and container throughputs](#get-database-and-container-throughputs "Get database and container throughputs")
* [Change database or container throughput](#change-database-or-container-throughput "Change database or container throughput")
* [Modify container properties](#modify-container-properties "Modify container properties")
* [Using the asynchronous client](#using-the-asynchronous-client "Using the asynchronous client")

### Create a database

The following examples use an account key to create a database and a
container. If you use Microsoft Entra ID, create these resources as part of
your deployment using `azure-mgmt-cosmosdb` with the appropriate Azure
permissions. You can use `azure-cosmos` with Microsoft Entra ID to read and
write items.

```python
from azure.cosmos import CosmosClient
import os

URL = os.environ['ACCOUNT_URI']
KEY = os.environ['ACCOUNT_KEY']
client = CosmosClient(URL, credential=KEY)
database = client.create_database("testDatabase")
```

If `testDatabase` already exists, [`create_database()`][ref_cosmosclient_create_database]
raises `CosmosResourceExistsError` (HTTP 409). To use the existing database,
replace the last line with:

```python
database = client.get_database_client("testDatabase")
```

### Create a container

Suppose your application needs a `products` container in `testDatabase`.

```python
from azure.cosmos import PartitionKey

container = database.create_container(
    id="products",
    partition_key=PartitionKey(path="/productName"),
    offer_throughput=400,
)
```

This example creates a `products` container with dedicated manual throughput of
400 RU/s. The throughput examples below use this container.

If `products` already exists, `create_container()` raises
`CosmosResourceExistsError` (HTTP 409). To use the existing container instead:

```python
container = database.get_container_client("products")
```

Neither `get_database_client()` nor `get_container_client()` contacts the
service. Call `read()` to check whether the resource exists or inspect its
settings.

### Create an analytical store enabled container

This example creates a container with [Analytical Store](https://learn.microsoft.com/azure/cosmos-db/analytical-store-introduction) enabled, for reporting, BI, AI, and Advanced Analytics with [Azure Synapse Link](https://learn.microsoft.com/azure/cosmos-db/synapse-link).

The options for analytical_storage_ttl are:

+ 0 or Null or not informed: Not enabled.
+ -1: The data will be stored infinitely.
+ Any other number: the actual ttl, in seconds.


```python
from azure.cosmos import exceptions

CONTAINER_NAME = 'products'
try:
    container = database.create_container(id=CONTAINER_NAME, partition_key=PartitionKey(path="/productName"),analytical_storage_ttl=-1)
except exceptions.CosmosResourceExistsError:
    container = database.get_container_client(CONTAINER_NAME)
except exceptions.CosmosHttpResponseError:
    raise
```

For more information on error handling and troubleshooting, see the [Troubleshooting](#troubleshooting "Troubleshooting") section.

### Get an existing container

Retrieve an existing container from the database:

```python
from azure.cosmos import CosmosClient
import os

URL = os.environ['ACCOUNT_URI']
KEY = os.environ['ACCOUNT_KEY']
client = CosmosClient(URL, credential=KEY)
DATABASE_NAME = 'testDatabase'
database = client.get_database_client(DATABASE_NAME)
CONTAINER_NAME = 'products'
container = database.get_container_client(CONTAINER_NAME)
```

### Insert data

Pass a dictionary to [ContainerProxy.upsert_item][ref_container_upsert_item]. Each item needs a nonempty
string `id` that's unique within its logical partition. Two items can have the same `id` if their
partition key values differ. If both the `id` and partition key match an existing item, upsert replaces it.

This example inserts several items into the container, each with a unique `id`:

```python
from azure.cosmos import CosmosClient
import os

URL = os.environ['ACCOUNT_URI']
KEY = os.environ['ACCOUNT_KEY']
client = CosmosClient(URL, credential=KEY)
DATABASE_NAME = 'testDatabase'
database = client.get_database_client(DATABASE_NAME)
CONTAINER_NAME = 'products'
container = database.get_container_client(CONTAINER_NAME)

for i in range(1, 10):
    container.upsert_item({
            'id': 'item{0}'.format(i),
            'productName': 'Widget',
            'productModel': 'Model {0}'.format(i)
        }
    )
```

### Read one item

When you know the item ID and partition key value, use `read_item()` to fetch the item directly
without writing a query. This is called a *point read*.

The `products` container uses `/productName` as its partition key path. To read `item1` from the
previous example, pass `"Widget"`, the value of `productName`, not the path `"/productName"`.

```python
product = container.read_item(partition_key="Widget", item="item1")
print(product["productModel"])  # Model 1
```

### Delete data

To delete items from a container, use [ContainerProxy.delete_item][ref_container_delete_item]. The SQL API in Cosmos DB does not support the SQL `DELETE` statement.

```python
from azure.cosmos import CosmosClient
import os

URL = os.environ['ACCOUNT_URI']
KEY = os.environ['ACCOUNT_KEY']
client = CosmosClient(URL, credential=KEY)
DATABASE_NAME = 'testDatabase'
database = client.get_database_client(DATABASE_NAME)
CONTAINER_NAME = 'products'
container = database.get_container_client(CONTAINER_NAME)

for item in container.query_items(
        query='SELECT * FROM products p WHERE p.productModel = "Model 2"'):
    container.delete_item(item, partition_key='Widget')
```

> NOTE: If you are using partitioned collection, the value of the `partitionKey` in the example code above, should be set to the value of the partition key for this particular item, not the name of the partition key column in your collection. This holds true for both point reads and deletes.

### Query the database

A Cosmos DB SQL API database supports querying the items in a container with [ContainerProxy.query_items][ref_container_query_items] using SQL-like syntax.

This example queries a container for items with a specific `id`:

```python
from azure.cosmos import CosmosClient
import os

URL = os.environ['ACCOUNT_URI']
KEY = os.environ['ACCOUNT_KEY']
client = CosmosClient(URL, credential=KEY)
DATABASE_NAME = 'testDatabase'
database = client.get_database_client(DATABASE_NAME)
CONTAINER_NAME = 'products'
container = database.get_container_client(CONTAINER_NAME)

# Enumerate the returned items
import json
for item in container.query_items(
        query='SELECT * FROM mycontainer r WHERE r.id="item3"'):
    print(json.dumps(item, indent=True))
```

> NOTE: Although you can specify any value for the container name in the `FROM` clause, we recommend you use the container name for consistency.

Perform parameterized queries by passing a dictionary containing the parameters and their values to [ContainerProxy.query_items][ref_container_query_items]:

```python
discontinued_items = container.query_items(
    query='SELECT * FROM products p WHERE p.productModel = @model',
    parameters=[
        dict(name='@model', value='Model 7')
    ]
)
for item in discontinued_items:
    print(json.dumps(item, indent=True))
```

For more information on querying Cosmos DB databases using the SQL API, see [Query Azure Cosmos DB data with SQL queries][cosmos_sql_queries].

### Get database properties

Get and display the properties of a database:

```python
from azure.cosmos import CosmosClient
import os
import json

URL = os.environ['ACCOUNT_URI']
KEY = os.environ['ACCOUNT_KEY']
client = CosmosClient(URL, credential=KEY)
DATABASE_NAME = 'testDatabase'
database = client.get_database_client(DATABASE_NAME)
properties = database.read()
print(json.dumps(properties))
```

### Get database and container throughputs

Read shared throughput from the database and dedicated throughput from the container.
`get_throughput()` returns `None` when the resource exists but has no throughput
setting of its own. A missing database or container raises `CosmosResourceNotFoundError`.

```python
from azure.cosmos import CosmosClient
import os

with CosmosClient(os.environ['ACCOUNT_URI'], credential=os.environ['ACCOUNT_KEY']) as client:
    database = client.get_database_client('testDatabase')
    container = database.get_container_client('products')

    for resource in (database, container):
        settings = resource.get_throughput()
        if settings is None:
            print(f"{resource.id}: no throughput configured at this level")
        elif settings.auto_scale_max_throughput is not None:
            print(f"{resource.id}: autoscale maximum {settings.auto_scale_max_throughput} RU/s")
        else:
            print(f"{resource.id}: {settings.offer_throughput} RU/s")
```

### Reading changes to products

To process all available changes, iterate over the change feed directly. In the default
`LatestVersion` mode, `change["current"]` contains the latest version of the product.

To start a feed for the whole container, omit `partition_key` and the range options.
Passing `partition_key=None` selects only changes for the JSON `null` key.
In contrast, `query_items()` with `partition_key=None` doesn't restrict the query
by partition key.

```python
import os
from azure.cosmos import CosmosClient

with CosmosClient(os.environ['ACCOUNT_URI'], credential=os.environ['ACCOUNT_KEY']) as client:
    database = client.get_database_client('testDatabase')
    products = database.get_container_client('products')
    feed = products.query_items_change_feed(start_time="Beginning")
    for change in feed:
        print(change["current"]["id"])
```

An empty page means one partition has no changes to return. Other partitions may still have changes.
Direct iteration keeps reading until every partition in the requested range has reported no changes
since the last item.

If the same range returns three empty pages in a row without moving forward, direct iteration raises
`DecodeError`. To resume, pass `error.continuation_token` as `continuation` to a new
`query_items_change_feed` call.

Use `pages = feed.by_page()` to save progress after each page. Unlike direct iteration,
`by_page()` keeps polling, so the app decides when to stop. Don't stop at the first
empty page. Save `pages.continuation_token` after successfully processing each page,
including empty ones.

### Change database or container throughput

`begin_replace_throughput()` changes capacity, not the throughput mode.
For manual throughput, pass an integer such as `1000`. For autoscale, pass
`ThroughputProperties(auto_scale_max_throughput=5000)`.

The service can accept a change before the new throughput is available.

The method returns a poller. A poller checks whether the service has finished
applying the change without submitting it again.

If the change is still pending, the Python client checks its status in the
background every five seconds, even if you never call `wait()` or `result()`.
Each check can consume request units. A timeout stops your app from waiting,
not the background checks. Calling `done()` or `status()` does not send
another request.

If `status()` returns `Failed`, the client couldn't confirm the change. The
service may already have applied it. Check `get_throughput()` before submitting
another change.

```python
import os
from azure.cosmos import CosmosClient

with CosmosClient(os.environ['ACCOUNT_URI'], credential=os.environ['ACCOUNT_KEY']) as client:
    database = client.get_database_client('testDatabase')
    container = database.get_container_client('products')
    poller = container.begin_replace_throughput(1000)
    result = poller.result()
    print(result.offer_throughput)
```

To change a container's existing manual throughput to 50,000 RU/s and wait
up to 30 seconds:

```python
import os
from azure.cosmos import CosmosClient

with CosmosClient(os.environ['ACCOUNT_URI'], credential=os.environ['ACCOUNT_KEY']) as client:
    database = client.get_database_client('testDatabase')
    container = database.get_container_client('products')
    poller = container.begin_replace_throughput(50000)
    poller.wait(timeout=30)
    if poller.done():
        result = poller.result()
        print(f"Confirmed throughput: {result.offer_throughput} RU/s")
    else:
        token = poller.continuation_token()
    print(poller.get_response_headers().get('x-ms-request-charge'))
```

If the wait expires, the change continues. Save the continuation token and pass
it to `begin_replace_throughput()` on the same account and resource. Resuming
does not submit another change.

Suppose you request 800 RU/s and another app then changes the throughput to
900 RU/s. When you resume, `poller.result()` raises `AzureError` because the
current throughput differs from what you requested.

Use the same methods on the database to change shared throughput. On the async client, await
`begin_replace_throughput()`, `wait()` and `result()`.

The token lets you check the current settings, not whether your original change
took effect. If your app needs at least 50,000 RU/s, save that requirement with
the token. If `poller.result()` raises `AzureError`, call `get_throughput()`. If
it returns settings, `is_replace_pending` is `False`, and the throughput meets
your requirement, discard the token and continue. If a change is still pending
or the read fails, keep the token and check again later.

`get_response_headers()` reports the total request charge in request units
(RU) for the operation. This includes resource lookups, all pages of throughput
settings, recovery reads, the replacement and subsequent status checks.
It also includes charges reported on retries.

If a response does not report its charge, the total is unknown. The returned
headers omit `x-ms-request-charge`, and `diagnostics.request_charge` is `None`.
A reported charge of zero is included in the total.

A resumed poller counts only the requests made since it resumed, including
the requests that verify the resource and its throughput settings.

`diagnostics_handler` reports submission and each background status check
separately. Each `read_offer` event includes only that check's charge. Use
either the sum of the events or the poller's total, not both.

### Modify container properties

Certain properties of an existing container can be modified. This example sets the default time to live (TTL) for items in the container to 10 seconds:

```python
from azure.cosmos import CosmosClient, PartitionKey
import os
import json

URL = os.environ['ACCOUNT_URI']
KEY = os.environ['ACCOUNT_KEY']
client = CosmosClient(URL, credential=KEY)
DATABASE_NAME = 'testDatabase'
database = client.get_database_client(DATABASE_NAME)
CONTAINER_NAME = 'products'
container = database.get_container_client(CONTAINER_NAME)

database.replace_container(
    container,
    partition_key=PartitionKey(path="/productName"),
    default_ttl=10,
)
# Display the new TTL setting for the container
container_props = container.read()
print(json.dumps(container_props['defaultTtl']))
```

For more information on TTL, see [Time to Live for Azure Cosmos DB data][cosmos_ttl].

### Using item point operation response headers

Response headers include metadata information from the executed operations like `etag`, which allows for optimistic concurrency scenarios, or `x-ms-request-charge` which lets you know how many RUs were consumed by the request.
This applies to all item point operations in both the sync and async clients - and can be used by referencing the `get_response_headers()` method of any response as such:
```python
from azure.cosmos import CosmosClient
import os

URL = os.environ['ACCOUNT_URI']
KEY = os.environ['ACCOUNT_KEY']
DATABASE_NAME = 'testDatabase'
CONTAINER_NAME = 'products'
client = CosmosClient(URL, credential=KEY)
database = client.get_database_client(DATABASE_NAME)
container = database.get_container_client(CONTAINER_NAME)

# Create returns headers without the item body by default.
operation_response = container.create_item({"id": "test_item", "productName": "test_item"})
operation_headers = operation_response.get_response_headers()
etag_value = operation_headers['etag']
request_charge = operation_headers['x-ms-request-charge']
```

`create_item`, `upsert_item`, and `replace_item` return an empty `CosmosDict`
by default. Pass `no_response=False` when you need the saved item, or set
`no_response_on_write=False` on the client to keep the v4 behavior across
calls. `patch_item` returns the updated item by default. On all four calls,
`no_response=True` skips the body but keeps the headers. An
[environment variable](#defaults-set-by-environment-variables) can change these defaults.

`execute_item_batch` also honors the client setting or a per-call `no_response`.
It still returns each operation's status. Pass `no_response=False` if your
application needs item bodies from the batch, even if the batch contains only reads.

### Using the asynchronous client

The asynchronous cosmos client is a separate client that looks and works in a similar fashion to the existing synchronous client. However, the async client needs to be imported separately and its methods need to be used with the async/await keywords.
The Async client needs to be initialized and closed after usage, which can be done manually or with the use of a context manager. The example below shows how to do so manually.

```python
from azure.cosmos.aio import CosmosClient
import os

URL = os.environ['ACCOUNT_URI']
KEY = os.environ['ACCOUNT_KEY']
DATABASE_NAME = 'testDatabase'
CONTAINER_NAME = 'products'    

async def create_products():
    client = CosmosClient(URL, credential=KEY)
    database = client.get_database_client(DATABASE_NAME)
    container = database.get_container_client(CONTAINER_NAME)
    for i in range(10):
        await container.upsert_item({
                'id': 'item{0}'.format(i),
                'productName': 'Widget',
                'productModel': 'Model {0}'.format(i)
            }
        )
    await client.close() # the async client must be closed manually if it's not initialized in a with statement
```

Instead of manually opening and closing the client, it is highly recommended to use the `async with` keywords. This creates a context manager that will close the client once you're out of the statement. The example below shows how to do so.

```python
from azure.cosmos.aio import CosmosClient
import os

URL = os.environ['ACCOUNT_URI']
KEY = os.environ['ACCOUNT_KEY']
DATABASE_NAME = 'testDatabase'
CONTAINER_NAME = 'products'

async def create_products():
    async with CosmosClient(URL, credential=KEY) as client: # the with statement will automatically initialize and close the async client
        database = client.get_database_client(DATABASE_NAME)
        container = database.get_container_client(CONTAINER_NAME)
        for i in range(10):
            await container.upsert_item({
                    'id': 'item{0}'.format(i),
                    'productName': 'Widget',
                    'productModel': 'Model {0}'.format(i)
                }
            )
```

### Queries with the asynchronous client

The async client follows the same partition routing rules as the sync client.

`query_items()` returns a pager. Use `async for` to fetch results. Don't await the
pager or the individual items. To collect the results in a list, use an async
list comprehension:

```python
from azure.cosmos.aio import CosmosClient
import os

URL = os.environ['ACCOUNT_URI']
KEY = os.environ['ACCOUNT_KEY']

async def list_products():
    async with CosmosClient(URL, credential=KEY) as client:
        database = client.get_database_client("testDatabase")
        container = database.get_container_client("products")
        results = container.query_items("SELECT * FROM p WHERE p.productModel = 'Model 2'")
        return [item async for item in results]
```

### Using Integrated Cache

Point reads and queries served from the integrated cache cost **0 request units (RUs)**.
If the dedicated gateway can't serve the request from its cache, it forwards the
request to the database and the usual RU charge applies.

[How to configure the Azure Cosmos DB integrated cache][cosmos_configure_integrated_cache]

Set `ACCOUNT_URI` to the dedicated gateway endpoint. This example reads `item1`
from the `Widget` partition of the `products` container created above.

```python
import os
from azure.cosmos import CosmosClient

with CosmosClient(os.environ["ACCOUNT_URI"], credential=os.environ["ACCOUNT_KEY"]) as client:
    database = client.get_database_client("testDatabase")
    container = database.get_container_client("products")
    item = container.read_item("item1", partition_key="Widget", max_integrated_cache_staleness_in_ms=30000)
    results = container.query_items(
        "SELECT c.id FROM c", partition_key="Widget", max_integrated_cache_staleness_in_ms=30000
    )
    for result in results:
        print(result["id"])
```
For more information on Integrated Cache, see [Azure Cosmos DB integrated cache - Overview][cosmos_integrated_cache].

### Using Transactional Batch
Transactional batch requests allow you to send several operations to be executed at once within the same partition key.
If all operations succeed in the order they're described within the transactional batch operation, the transaction will be committed.
However, if any operation fails, the entire transaction is rolled back.

Transactional batches have a limit of 100 operations per batch, and a total size limit of 2 MB for the
batch operations being passed in.

A transactional batch supports `create`, `upsert`, `read`, `replace`, and `delete`. Each entry is
`(operation, arguments)` or `(operation, arguments, options)`. Patch is not supported in a batch
in vNext. A separate `patch_item` call is not part of the transaction.

To change an item only if it still has the version you read, pass its ETag on the `upsert`, `replace`,
or `delete` entry. An `upsert` entry still recreates a deleted item, even with an ETag. Use `replace`
if a deleted item must stay deleted. Omit `if_match_etag` for an unconditional write; do not pass `None`.

By default, a batch `read` can return `statusCode` 200 without a `resourceBody`.
Pass `no_response=False` to `execute_item_batch()` when the app needs the item,
as in the example below. This also returns the bodies of writes in the same batch.

```python
results = container.execute_item_batch(
    batch_operations=[
        ("replace", (item_id, updated_item), {"if_match_etag": etag}),
        ("read", (item_id,)),
    ],
    partition_key=partition_key,
    no_response=False,
)
saved_item = results[1]["resourceBody"]
```

We also have some samples showing these transactional batch operations in action with both the [sync][sample_document_mgmt]
and [async][sample_document_mgmt_async] clients.

If there is a failure for an operation within the batch, the SDK will raise a `CosmosBatchOperationError` letting you know which operation failed,
as well as containing the list of failed responses for the failed request.

For more information on Transactional Batch, see [Azure Cosmos DB Transactional Batch][cosmos_transactional_batch].

### Write retries

Both v5 Python clients can retry a write automatically. Remove `retry_write`
from your calls. Passing it raises `TypeError`.

If the service confirms a write, v5 Python returns the result even if the
timeout expires while Python processes the response. If the connection drops
before confirmation arrives, the write may still have succeeded.

**A conflict doesn’t always mean the create failed.** Suppose your app calls
`create_item` for `order-42`. Cosmos DB saves the order, but the response is
lost. If the client retries the create, the order already exists, so your
app receives `CosmosResourceExistsError` (HTTP 409).

Before creating the order, generate a unique ID for this business operation
and store it with the order. If you receive a 409, read the order using its
item ID and partition key. Compare the stored operation ID with the one you
generated. If they match, the create succeeded. Don’t repeat it. If they
differ or you can’t verify the result, investigate before repeating the
business operation.

Suppose you increment an order's quantity from 2 to 3. If the service saves the
change but the reply is lost, repeating the increment could raise the quantity to 4.

Without a `filter_predicate`, patches that use `add`, `remove`, `incr`, or `move`
run on the client by default. The same applies when `set` appends to an array
at a path such as `/tags/-` or a patch changes both a field and a field inside
it, such as `/address` and `/address/city`.

The client reads the item, applies the changes,
and replaces the item. It saves a tracking ID in the item's `_azsdkPatchTracking`
field so it can recognize a retry and skip an increment it already applied.
A simple `set` doesn't add this field by default. A client-side patch with an
explicit `patch_tracking_id` adds an entry even for `set`.

The field adds to the item's size and can appear in point reads, queries that
return the whole item, and change feed records. Don't edit or remove it.
Preserve it when you replace or upsert the whole item.

If your app may need to retry a client-side increment, create a UUID, save it,
and pass it as `patch_tracking_id` on the first call. If the call times out,
the error may not include an ID that the client generated.

If your app retries a client-side increment, reuse the same `patch_tracking_id`.
Use a new ID for a new increment. Each entry has a five-minute retention window.
The client removes expired entries when it adds a new one, not on a timer.
Each item holds at most 1,024 entries. At that limit, adding a new entry removes
the oldest one, even if it's less than five minutes old. Once the ID is gone,
retrying the increment can apply it again.

With `patch_strategy="ServerSide"`, the service applies the patch directly.
Omitting the strategy with a `filter_predicate` also selects `"ServerSide"`.
Server-side patches ignore tracking IDs. If the outcome is unknown, the client
won't resend a server-side patch that is unsafe to repeat or has a filter
predicate.

Cancelling an async patch doesn't mean the change failed. `asyncio.CancelledError`
doesn't include a tracking ID. If you saved an ID before a client-side patch,
reuse it for the same change while the tracking entry is retained. Otherwise,
don't repeat an increment unless you can tell it wasn't applied. Reading the
quantity alone isn't enough if other apps can change it.

### Vector Embeddings and Vector Indexes
We have added new capabilities to utilize vector embeddings and vector indexing for users to leverage vector
search utilizing our Cosmos SDK. These two container-level configurations have to be turned on at the account-level
before you can use them.

Each vector embedding should have a path to the relevant vector field in your items being stored, a supported data type
(float32, int8, uint8), the vector's dimensions, and the distance function being used for that embedding. Vectors indexed 
with the flat index type can be at most 505 dimensions. Vectors indexed with the quantizedFlat index type can be at most 4,096 dimensions.
A sample vector embedding policy would look like this:
```python
vector_embedding_policy = {
    "vectorEmbeddings": [
        {
            "path": "/vector1",
            "dataType": "float32",
            "dimensions": 256,
            "distanceFunction": "euclidean"
        },
        {
            "path": "/vector2",
            "dataType": "int8",
            "dimensions": 200,
            "distanceFunction": "dotproduct"
        },
        {
            "path": "/vector3",
            "dataType": "uint8",
            "dimensions": 400,
            "distanceFunction": "cosine"
        }
    ]
}
```

### Public Preview - Embedding Generation Service (EGS)

A vector embedding may optionally include an `embeddingSource` describing how the embedding is generated by the
service. The source specifies the item paths whose values are embedded (`sourcePaths`), the embedding model
deployment (`deploymentName`, `modelName`), the embedding service `endpoint`, and the `authType` used to call
that endpoint (one of `ApiKey` or `Entra`).

The `endpoint` is the HTTPS URL of the Azure AI Foundry / Azure OpenAI resource that hosts the embedding model
deployment named by `deploymentName` (for example, `https://<resource>.openai.azure.com/`). This is the
model-serving endpoint, not the Cosmos account endpoint.

When `authType` is `Entra`, the Cosmos account's managed identity is used to call the embedding endpoint; that
identity must be granted the appropriate role on the embedding resource (for example, `Cognitive Services OpenAI
User`). The SDK is not in the call path, so role assignments on the application's identity do not affect this
flow.

A vector embedding policy that includes an embedding source looks like this:
```python
vector_embedding_policy = {
    "vectorEmbeddings": [
        {
            "path": "/embedding",
            "dataType": "float32",
            "dimensions": 1536,
            "distanceFunction": "cosine",
            "embeddingSource": {
                "sourcePaths": [
                    "/journal_title",
                    "/title",
                    "/toc_abstract",
                    "/abstract",
                    "/full_text"
                ],
                "deploymentName": "text-embedding-3-small",
                "modelName": "text-embedding-3-small",
                "endpoint": "https://<resource>.openai.azure.com/",
                "authType": "ApiKey"
            }
        }
    ]
}
```

A few service-side invariants are worth keeping in mind when using EGS:

* **`vectorIndexes[*].path` must match the embedding's `path`, not any `sourcePaths` entry.** In the example above,
  the indexable path is `/embedding`; the `sourcePaths` (`/journal_title`, `/title`, ...) are only the inputs that
  the service reads to compute the vector stored at `/embedding`.
* **`embeddingSource` should be treated as fixed at container creation.** The vector embedding paths themselves
  are immutable via `replace_container`; the SDK currently does not test or guarantee that the sub-fields of
  `embeddingSource` (`sourcePaths`, `deploymentName`, `modelName`, `endpoint`, `authType`) can be safely modified
  after creation. Plan to set them once at creation time.
* **RU cost on the write path.** When `embeddingSource` is configured, every insert and upsert incurs the
  additional work of calling the embedding endpoint, persisting the generated vector, and indexing it. This is a
  non-trivial new RU charge that should be accounted for during capacity planning.

Separately, vector indexes have been added to the already existing indexing_policy and only require two fields per index:
the path to the relevant field to be used, and the type of index from the possible options - flat, quantizedFlat, or diskANN.
A sample indexing policy with vector indexes would look like this:
```python
indexing_policy = {
        "automatic": True,
        "indexingMode": "consistent",
        "compositeIndexes": [
            [
                {"path": "/numberField", "order": "ascending"},
                {"path": "/stringField", "order": "descending"}
            ]
        ],
        "spatialIndexes": [
            {"path": "/location/*", "types": [
                "Point",
                "Polygon"]}
        ],
        "vectorIndexes": [
            {"path": "/vector1", "type": "flat"},
            {"path": "/vector2", "type": "quantizedFlat"},
            {"path": "/vector3", "type": "diskANN"}
        ]
    }
```

For vector index types of diskANN and quantizedFlat, there are additional options available as well. These are:

quantizationByteSize - the number of bytes used in product quantization of the vectors. A larger value may result in better recall for vector searches at the expense of latency. This applies to index types diskANN and quantizedFlat. The allowed range is between 1 and the minimum between 512 and the vector dimensions. The default value is 64.

indexingSearchListSize - which represents the size of the candidate list of approximate neighbors stored while building the diskANN index as part of the optimization processes. This applies only to index type diskANN. The allowed range is between 25 and 500.

vectorIndexShardKey - a list of strings containing the shard keys used for partitioning vector indexes. The maximum allowed size for this array is 1, meaning that there is only one allowed path. This applies to index types diskANN and quantizedFlat.
```python
indexing_policy = {
        "automatic": True,
        "indexingMode": "consistent",
        "vectorIndexes": [
            {"path": "/vector1", "type": "quantizedFlat", "quantizationByteSize": 8},
            {"path": "/vector2", "type": "diskANN", "indexingSearchListSize": 50},
            {"path": "/vector3", "type": "diskANN", "vectorIndexShardKey": ["/country/city"]}
        ]
    }
```

You would then pass in the relevant policies to your container creation method to ensure these configurations are used by it.
The operation will fail if you pass new vector indexes to your indexing policy but forget to pass in an embedding policy.
```python
database.create_container(id=container_id, partition_key=PartitionKey(path="/id"),
                          indexing_policy=indexing_policy, vector_embedding_policy=vector_embedding_policy)
```
***Note: vector embeddings and vector indexes CANNOT be edited by container replace operations. They are only available directly through creation.***

### Vector Search

Use `ORDER BY VectorDistance(...)` to rank items by similarity. For a vector
search across partitions, include `TOP` or `LIMIT`. By default, the number of
rows to skip plus the number to return cannot exceed 1,000.

For example, `TOP 1001` exceeds the default even if fewer than 1,001 items
match. To allow that query, pass `max_buffered_query_window=1001` to
`container.query_items()`. This changes the limit for that query only,
not the page size.

The query syntax for these operations looks like this:
```text
VectorDistance(<embedding1>, <embedding2> [, <exact_search> [, <specification>]])
```
Embeddings 1 and 2 are the arrays of values for the relevant embeddings, `exact_search` is an optional boolean indicating whether
to do an exact search vs. an approximate one (default value of false), and `specification` is an optional Json snippet with embedding
specs that can include `dataType`, `dimensions` and `distanceFunction`. The specifications within the query will take precedence
to any configurations previously set by a vector embedding policy.
A sample vector search query would look something like this:
```python
distance = f"VectorDistance(c.embedding, [{embeddings_string}])"
query = f"SELECT TOP 10 c.title, {distance} AS SimilarityScore FROM c ORDER BY {distance}"
```
Or if you'd like to add the optional parameters to the vector distance, you could do this:
```python
distance = (
    f"VectorDistance(c.embedding, [{embeddings_string}], true, "
    '{"dataType": "float32", "distanceFunction": "cosine"})'
)
query = f"SELECT TOP 10 c.title, {distance} AS SimilarityScore FROM c ORDER BY {distance}"
```
The `embeddings_string` above would be your string made from your vector embeddings.
You can find our sync samples [here][cosmos_index_sample] and our async samples [here][cosmos_index_sample_async] as well to help yourself out.

### Public Preview - Full Text Policy and Full Text Indexes
We have added new capabilities to utilize full text policies and full text indexing for users to leverage full text search
utilizing our Cosmos SDK. These two container-level configurations have to be turned on at the account-level
before you can use them.

A full text policy allows the user to define the default language to be used for all full text paths, or to set
a language for each path individually in case the user would like to use full text search on data containing different
languages in different fields.

A sample full text policy would look like this:
```python
full_text_policy = {
    "defaultLanguage": "en-US",
    "fullTextPaths": [
        {
            "path": "/text1",
            "language": "en-US"
        },
        {
            "path": "/text2",
            "language": "en-US"
        }
    ]
}
```
Currently, the only supported language is `en-US` - using the relevant ISO-639 language code to ISO-3166 country code.
Any non-supported language or code will return an exception when trying to use it - which will also include the list of supported languages.
This list will include more options in the future; for more information on supported languages, please see [here][cosmos_fts].

Full text search indexes have been added to the already existing indexing_policy and only require the path to the
relevant field to be used.
A sample indexing policy with full text search indexes would look like this:
```python
indexing_policy = {
        "automatic": True,
        "indexingMode": "consistent",
        "compositeIndexes": [
            [
                {"path": "/numberField", "order": "ascending"},
                {"path": "/stringField", "order": "descending"}
            ]
        ],
        "fullTextIndexes": [
            {"path": "/abstract"}
        ]
    }
```
Modifying the index in a container is an asynchronous operation that can take a long time to finish. See [here][cosmos_index_policy_change] for more information.
For more information on using full text policies and full text indexes, see [here][cosmos_fts].

### Public Preview - Full Text Search and Hybrid Search

With the addition of the full text indexing and full text policies, the SDK can now perform full text search and hybrid search queries.
These queries can utilize the new query functions `FullTextContains()`, `FullTextContainsAll`, and `FullTextContainsAny` to efficiently
search for the given terms within your item fields.

Beyond these, you can also utilize the new `Order By RANK` and `Order By RANK RRF` along with `FullTextScore` to execute the [BM25][BM25] scoring algorithm
or [Reciprocal Rank Fusion][RRF] (RRF) on your query, finding the items with the highest relevance to the terms you are looking for.
All of these mentioned queries would look something like this:

- `SELECT TOP 10 c.id, c.text FROM c WHERE FullTextContains(c.text, 'quantum')`


- `SELECT TOP 10 c.id, c.text FROM c WHERE FullTextContainsAll(c.text, 'quantum', 'theory')`


- `SELECT TOP 10 c.id, c.text FROM c WHERE FullTextContainsAny(c.text, 'quantum', 'theory')`


- `SELECT TOP 10 c.id, c.text FROM c ORDER BY RANK FullTextScore(c.text, ['quantum', 'theory'])`


- `SELECT TOP 10 c.id, c.text FROM c ORDER BY RANK RRF(FullTextScore(c.text, ['quantum', 'theory']), FullTextScore(c.text, ['model']))`


- `SELECT TOP 10 c.id, c.text FROM c ORDER BY RANK RRF(FullTextScore(c.text, ['quantum', 'theory']), FullTextScore(c.text, ['model']), VectorDistance(c.embedding, {item_embedding}))"`

You can also use Weighted Reciprocal Rank Fusion to assign different weights to the different scores being used in the RRF function.
This is done by passing in a list of weights to the RRF function in the query. **NOTE: If more weights are given than there are components of the RRF function, or if weights are missing a BAD REQUEST exception will occur.**
- `SELECT TOP 10 c.id, c.text FROM c ORDER BY RANK RRF(FullTextScore(c.text, ['quantum', 'theory']), FullTextScore(c.text, ['model']), VectorDistance(c.embedding, {item_embedding}), [0.5, 0.3, 0.2])`


- `SELECT TOP 10 c.id, c.text FROM c ORDER BY RANK RRF(FullTextScore(c.text, ['quantum', 'theory']), FullTextScore(c.text, ['model']), VectorDistance(c.embedding, {item_embedding}), [-0.5, 0.3, 0.2])`

For a hybrid search across partitions, include `TOP` or `LIMIT`. The default
limit of 1,000 rows includes rows skipped by `OFFSET`. For example,
`OFFSET 500 LIMIT 600` requires a window of 1,100 rows. Pass
`max_buffered_query_window=1100` to `container.query_items()` for that query.
Raising the limit does not remove the need for `TOP` or `LIMIT`.

You can find our sync samples [here][cosmos_index_sample] and our async samples [here][cosmos_index_sample_async] as well for additional guidance.

### Throughput Buckets
When multiple workloads share the same Azure Cosmos DB container, resource contention can lead to throttling, increased latency, and potential business impact.
To address this, Cosmos DB allows you to allocate throughput buckets, which help manage resource consumption for workloads sharing a Cosmos DB container by limiting the maximum throughput a bucket can consume.
However, throughput isn't reserved for any bucket, it remains shared across all workloads.

Up to five (5) throughput buckets can be configured per container, with an ID ranging from 1-5. Each bucket has a maximum throughput percentage, capping the fraction of the container’s total throughput that it can consume.
Requests assigned to a bucket can consume throughput only up to this limit. If the bucket exceeds its configured limit, subsequent requests are throttled. 
This ensures that no single workload consumes excessive throughput and impacts others.

Throughput bucket configurations can be changed once every 10 minutes, otherwise the request is throttled with an HTTP 429 status code and substatus code 3213.
Also, requests with an invalid bucket ID (less than 1 or greater than 5) results in an error, as only bucket IDs 1 to 5 are valid.

See [here][cosmos_throughput_bucket_configuration] for instructions on configuring throughput buckets through the Azure portal.
After throughput buckets have been configured, you can find our sync samples [here][cosmos_throughput_bucket_sample] and our async samples [here][cosmos_throughput_bucket_sample_async] as well for additional guidance.

### Per Partition Circuit Breaker

When one partition keeps failing in one region, the per-partition circuit breaker sends later
requests for that partition to another region, without avoiding the whole region. It applies to
reads, and to writes on accounts with more than one write region. It needs more than one region
that can serve the request.

Set these environment variables before starting the app:

| Environment variable | What it controls |
|---|---|
| `AZURE_COSMOS_PPCB_ENABLED` | Turns the circuit breaker on or off. Default: `true`. |
| `AZURE_COSMOS_PPCB_READ_FAILURE_THRESHOLD` | Read failures before the partition moves to another region. Default: `10`; minimum: `1`. |
| `AZURE_COSMOS_PPCB_WRITE_FAILURE_THRESHOLD` | Write failures before the partition moves to another region. Default: `5`; minimum: `1`. |

The values are read when the client starts. Setting `AZURE_COSMOS_PPCB_ENABLED=false` does not
turn the circuit breaker off when the account uses per-partition automatic failover.

### Per Partition Automatic Failover (Public Preview)
Per partition automatic failover enables the SDK to automatically redirect write requests at the partition level to another region based on service-side signals. This feature is available 
only for single write region accounts that have at least one read-only region. Turning it on also turns on the per partition circuit breaker. It does not turn on hedging.
To enable this feature on your account, follow the guide [here](https://learn.microsoft.com/azure/cosmos-db/how-to-configure-per-partition-automatic-failover).

### Cross Region Hedging Availability Strategy

Hedging is on by default for supported reads when at least two regions can serve the request.
If the first region takes too long to respond, the client sends the same read to a second region.
Cross-partition queries, change-feed reads and writes are never hedged.

#### Configure cross-region hedging

Set `availability_strategy` on `CosmosClient` or on an individual request:

- **`None` or omitted:** On `CosmosClient`, hedging is on. The client waits one second or half
  the operation timeout, whichever is shorter. Without a timeout, it waits one second.
  This default wait is never less than 500 ms, so a read with a timeout of 500 ms or less
  doesn't try a second region.
  On an individual request, `None` or omission inherits the client setting, even if hedging is off.
- **`True`:** On `CosmosClient`, enable hedging with a 500 ms delay. On an individual request,
  enable hedging with the client's configured delay, or 500 ms if the client has none.
- **`False`:** Disable hedging.
- **`dict`:** Set the delay with `{"threshold_ms": 150}` for 150 ms. An empty dictionary uses
  500 ms, even if the client has a different delay configured.

`ContainerProxy.read()` reads the container's properties. When hedging is enabled
for this call, the client waits 1.5 seconds before trying a second region.
`threshold_ms` doesn't change that delay.

The `AZURE_COSMOS_HEDGING_ENABLED` environment variable overrides the on/off setting in code.
For example, setting it to `true` enables hedging for supported reads even if the app passes `availability_strategy=False`.

#### Client-level configuration

```python
from azure.cosmos import CosmosClient

# Enable hedging with a 500 ms delay
client = CosmosClient(
    "<account-uri>",
    "<account-key>",
    availability_strategy=True
)

# Enable with custom values
client = CosmosClient(
    "<account-uri>",
    "<account-key>",
    availability_strategy={"threshold_ms": 150}
)
```

#### Request-level configuration

```python
# Enable hedging and keep the client's 150 ms delay.
container.read_item(
    item="item_id",
    partition_key="pk_value",
    availability_strategy=True,
)

# Use 500 ms for this read instead of the client's 150 ms delay.
container.read_item(
    item="item_id",
    partition_key="pk_value",
    availability_strategy={},
)
```

#### Disable availability strategy on request level

```python
# Disable cross region hedging for a specific request, even if enabled at client level
container.read_item(
    item="item_id",
    partition_key="pk_value",
    availability_strategy=False
)
```

### Cross Region Hedging - Best Practices

1. Configure appropriate thresholds based on your application's needs:
   - Lower thresholds: More aggressive hedging, potentially higher costs
   - Higher thresholds: More conservative, may impact latency

2. Use request-level overrides judiciously:
   - Disable hedging for non-critical operations
   - Use custom thresholds for latency-sensitive operations

3. Monitor usage:
   - Track hedging patterns
   - Adjust thresholds based on observed performance

4. Enable multiple write regions when write availability is critical

## Troubleshooting

### General

When you interact with Cosmos DB using the Python SDK, exceptions returned by the service correspond to the same HTTP status codes returned for REST API requests:

[HTTP Status Codes for Azure Cosmos DB][cosmos_http_status_codes]

For example, if you try to create a container using an ID (name) that's already in use in your Cosmos DB database, a `409` error is returned, indicating the conflict. In the following snippet, the error is handled gracefully by catching the exception and displaying additional information about the error.

```python
try:
    database.create_container(id=CONTAINER_NAME, partition_key=PartitionKey(path="/productName"))
except exceptions.CosmosResourceExistsError:
    print("""Error creating container
HTTP status code 409: The ID (name) provided for the container is already in use.
The container name must be unique within the database.""")

```
### Logging Diagnostics

Suppose an order read takes two seconds. The read succeeds, but you want to know whether the client
retried it or contacted another region. You don't need to turn on logging before the read. Inspect the result:

```python
order = orders.read_item("order-42", partition_key="customer-17")
if order.diagnostics is not None:
    print(order.diagnostics.request_charge)
    print(order.diagnostics)
```

Printing `order.diagnostics` builds a troubleshooting report. When available, it includes the regions
contacted, request attempts, and request charge. The report format can change. Use properties such as
`order.diagnostics.duration_ms` in application code instead of parsing the report.

`order.diagnostics.request_charge` includes known charges from all attempts.
For example, if a throttled attempt costs 0.75 RU and the retry costs 1.50 RU,
the read costs 2.25 RU. Don't add the response header to this total.

If the service rejects the read, inspect `diagnostics` on the `CosmosHttpResponseError` exception.
For queries and change feeds, inspect `pager.diagnostics` and `pager.get_response_headers()`
before fetching the next page. The header reports the charge returned with the page.
`pager.diagnostics.request_charge` includes known charges for the whole fetch, including
retries. For `AllVersionsAndDeletes` starting at `Now`, the first fetch also includes
the cost of establishing a starting position for each selected partition range.

**Log failures and retries**

The client uses Python's [logging](https://docs.python.org/3/library/logging.html) library.
In an application that hasn't configured logging, add a handler and set the level for Cosmos DB summaries:

```python
import logging

logging.basicConfig()
logging.getLogger("azure.cosmos.diagnostics").setLevel(logging.INFO)
```

| Level | When the client writes a summary |
| --- | --- |
| `WARNING` | An operation fails, including a read that raises a 404 error. |
| `INFO` | An operation is cancelled or succeeds after a retry, throttling, or a region switch. |
| No summary | An operation succeeds without any of these events, even if it takes two seconds. |

The client writes at most one summary per operation or page fetch, not one per request attempt.
It doesn't log the full report. Without a logging handler on the logger or an ancestor that receives
its records, the client prints nothing.

Each client logs up to 100 summaries per 60-second window and reserves up to 10 additional summaries
for different failures. The next summary reports how many records were suppressed. These limits don't
affect `diagnostics_handler`.

To silence these summaries without changing other Cosmos DB logs, set `azure.cosmos.diagnostics` to `ERROR`.
If you pass `logger=` to `CosmosClient`, set the level on that logger instead.

**Inspect operations and page fetches**

To find successful reads that took at least two seconds, pass a synchronous function to `CosmosClient`:

```python
from azure.cosmos import CosmosClient

def inspect_read(details):
    if details.operation_name == "read_item" and details.status_code == 200 and details.duration_ms >= 2000:
        print(details)

client = CosmosClient(URL, credential=KEY, diagnostics_handler=inspect_read)
```

The function receives operation and page-fetch reports, even when logging is off.
Getting a container client or creating a query pager doesn't produce a report.
Fetching several pages can produce several reports. If `get_throughput()` returns `None`,
the function still receives the report even though there's no result to inspect.

`request_count` counts attempts for the operation or page fetch, not retries or all HTTP traffic.
Both `request_count` and `request_charge` can be `None`, for example after a timeout.

The function runs before your application receives the result or exception. Keep it short.
On a shared sync client, several threads can call it at once. On an async client, it blocks the event loop.

If your handler raises an exception, the client issues a Python warning, and your app still gets the
operation's result or error. If the client rejects an argument before the operation starts,
the handler doesn't run.

If the handler starts another Cosmos DB operation, that operation still gets diagnostics but doesn't
invoke the same handler again. This also applies to async tasks created inside the handler.

If your handler saves a diagnostics object, it also keeps a snapshot of up to 16 request attempts.
To limit memory use, save only the properties you need.

### Telemetry
Azure Core provides the ability for our Python SDKs to use OpenTelemetry with them. The only packages that need to be installed
to use this functionality are the following:
```bash
pip install azure-core-tracing-opentelemetry
pip install opentelemetry-sdk
```
For more information on this, we recommend taking a look at this [document](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/core/azure-core-tracing-opentelemetry/README.md) 
from Azure Core describing how to set it up. We have also added a [sample file][telemetry_sample] to show how it can
be used with our SDK. This works the same way regardless of the Cosmos client you are using.

## Next steps

For more extensive documentation on the Cosmos DB service, see the [Azure Cosmos DB documentation][cosmos_docs] on learn.microsoft.com.

<!-- LINKS -->
[azure_cli]: https://learn.microsoft.com/cli/azure
[azure_portal]: https://portal.azure.com
[azure_sub]: https://azure.microsoft.com/free/
[cloud_shell]: https://learn.microsoft.com/azure/cloud-shell/overview
[cosmos_account_create]: https://learn.microsoft.com/azure/cosmos-db/how-to-manage-database-account
[cosmos_account]: https://learn.microsoft.com/azure/cosmos-db/account-overview
[cosmos_container]: https://learn.microsoft.com/azure/cosmos-db/databases-containers-items#azure-cosmos-containers
[cosmos_database]: https://learn.microsoft.com/azure/cosmos-db/databases-containers-items#azure-cosmos-databases
[cosmos_docs]: https://learn.microsoft.com/azure/cosmos-db/
[migration_guide]: https://github.com/Azure/azure-sdk-for-python/blob/16ad357ca2d96e8874833f27b2d2f6d66ef6a337/sdk/cosmos/azure-cosmos/docs/migration-guide.md
[cosmos_samples]: https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/cosmos/azure-cosmos/samples
[cosmos_pypi]: https://pypi.org/project/azure-cosmos/
[cosmos_http_status_codes]: https://learn.microsoft.com/rest/api/cosmos-db/http-status-codes-for-cosmosdb
[cosmos_item]: https://learn.microsoft.com/azure/cosmos-db/databases-containers-items#azure-cosmos-items
[cosmos_request_units]: https://learn.microsoft.com/azure/cosmos-db/request-units
[cosmos_resources]: https://learn.microsoft.com/azure/cosmos-db/databases-containers-items
[cosmos_sql_queries]: https://learn.microsoft.com/azure/cosmos-db/how-to-sql-query
[cosmos_ttl]: https://learn.microsoft.com/azure/cosmos-db/time-to-live
[cosmos_integrated_cache]: https://learn.microsoft.com/azure/cosmos-db/integrated-cache
[cosmos_configure_integrated_cache]: https://learn.microsoft.com/azure/cosmos-db/how-to-configure-integrated-cache
[python]: https://www.python.org/downloads/
[ref_container_delete_item]: https://aka.ms/azsdk-python-cosmos-ref-delete-item
[ref_container_query_items]: https://aka.ms/azsdk-python-cosmos-ref-query-items
[ref_container_upsert_item]: https://aka.ms/azsdk-python-cosmos-ref-upsert-item
[ref_container]: https://aka.ms/azsdk-python-cosmos-ref-container
[ref_cosmos_sdk]: https://aka.ms/azsdk-python-cosmos-ref
[ref_cosmosclient_create_database]: https://aka.ms/azsdk-python-cosmos-ref-create-database
[ref_cosmosclient]: https://aka.ms/azsdk-python-cosmos-ref-cosmos-client
[ref_database]: https://aka.ms/azsdk-python-cosmos-ref-database
[ref_httpfailure]: https://aka.ms/azsdk-python-cosmos-ref-http-failure
[sample_database_mgmt]: https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/cosmos/azure-cosmos/samples/database_management.py
[sample_compact_utf8_item_writes]: https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/cosmos/azure-cosmos/samples/compact_utf8_item_writes.py
[sample_compact_utf8_item_writes_async]: https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/cosmos/azure-cosmos/samples/compact_utf8_item_writes_async.py
[sample_document_mgmt]: https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/cosmos/azure-cosmos/samples/document_management.py
[sample_document_mgmt_async]: https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/cosmos/azure-cosmos/samples/document_management_async.py
[sample_examples_misc]: https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/cosmos/azure-cosmos/samples/examples.py
[source_code]: https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/cosmos/azure-cosmos
[venv]: https://docs.python.org/3/library/venv.html
[virtualenv]: https://virtualenv.pypa.io
[telemetry_sample]: https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/cosmos/azure-cosmos/samples/tracing_open_telemetry.py
[timeouts_document]: https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/cosmos/azure-cosmos/docs/TimeoutAndRetriesConfig.md
[cosmos_transactional_batch]: https://learn.microsoft.com/azure/cosmos-db/transactional-batch
[cosmos_concurrency_sample]: https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/cosmos/azure-cosmos/samples/concurrency_sample.py
[cosmos_index_sample]: https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/cosmos/azure-cosmos/samples/index_management.py
[cosmos_index_sample_async]: https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/cosmos/azure-cosmos/samples/index_management_async.py
[RRF]: https://learn.microsoft.com/azure/search/hybrid-search-ranking
[BM25]: https://learn.microsoft.com/azure/search/index-similarity-and-scoring
[cosmos_fts]: https://aka.ms/cosmosfulltextsearch
[cosmos_index_policy_change]: https://learn.microsoft.com/azure/cosmos-db/index-policy#modifying-the-indexing-policy
[cosmos_throughput_bucket_sample]: https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/cosmos/azure-cosmos/samples/throughput_bucket_management.py
[cosmos_throughput_bucket_sample_async]: https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/cosmos/azure-cosmos/samples/throughput_bucket_management_async.py
[cosmos_runtime_configuration_sample]: https://github.com/Azure/azure-sdk-for-python/blob/2c688d2c5e2e9b7cfd6747e2275da4c4422d9279/sdk/cosmos/azure-cosmos/samples/runtime_configuration.py
[cosmos_throughput_bucket_configuration]: https://learn.microsoft.com/azure/cosmos-db/nosql/throughput-buckets#configuring-throughput-buckets

## Contributing

This project welcomes contributions and suggestions.  Most contributions require you to agree to a
Contributor License Agreement (CLA) declaring that you have the right to, and actually do, grant us
the rights to use your contribution. For details, visit https://cla.microsoft.com.

When you submit a pull request, a CLA-bot will automatically determine whether you need to provide
a CLA and decorate the PR appropriately (e.g., label, comment). Simply follow the instructions
provided by the bot. You will only need to do this once across all repos using our CLA.

This project has adopted the [Microsoft Open Source Code of Conduct](https://opensource.microsoft.com/codeofconduct/).
For more information see the [Code of Conduct FAQ](https://opensource.microsoft.com/codeofconduct/faq/) or
contact [opencode@microsoft.com](mailto:opencode@microsoft.com) with any additional questions or comments.
