# Migrate from azure-cosmos 4.x to 5.0.0b1

This guide calls azure-cosmos 4.x **v4** and azure-cosmos 5.0.0b1 **vNext**.

This guide uses a `sales` database with an `orders` container partitioned by
`/customerId`. The examples read and update order `order-42` for `customer-17`.
Substitute your own database, container, item ID, and partition key.

**Before upgrading**, check whether your app uses a feature that vNext
doesn't support. If you process the change feed, [choose where to start reading](#5-restart-the-change-feed-and-save-new-continuation-tokens)
before switching versions. You can't resume from a v4 continuation token.

Use a test account when running the [samples](../samples/README.md).
Some examples create and delete databases.

## 1. Check whether you can upgrade

Use CPython 3.10 or later. Prebuilt packages (wheels) are planned for Windows
x64 and ARM64, Linux x64 and ARM64 with glibc 2.28 or later, and macOS ARM64.
If pip can't find a compatible wheel, it may try to build from source. The
build needs a Rust toolchain, a C compiler and linker, and access to the
Rust dependencies on crates.io. A source build isn't guaranteed to work on
an unlisted platform.

Conflict APIs are not available in vNext. If your app depends on them,
continue using v4.

Stay on v4 for now if your app depends on any of the following and you can't
change that part of the app:

- Containers created without a partition key.
- Resource tokens or user and permission management.
- Executing stored procedures, invoking triggers or managing scripts through
  the Python client. Queries can still call user-defined functions that
  already exist on the container.
- Custom HTTP transports, custom client certificates, or hooks that modify raw
  HTTP requests or responses.
- Patch operations that must run in the same transaction as other batch operations.

Install vNext in a separate environment:

```console
python -m pip install "azure-cosmos==5.0.0b1"
```

## 2. Update your client settings

Use your account endpoint and an account key or Microsoft Entra credential.
Create one client and reuse it. The examples assume `endpoint` and `credential`
come from your app's configuration.

```python
from azure.cosmos import CosmosClient

client = CosmosClient(endpoint, credential=credential, timeout=15)
orders = client.get_database_client("sales").get_container_client("orders")
```

Creating the client doesn't contact Cosmos DB. In v4, a wrong key or unreachable
account failed when the app created a sync client or entered `async with`. In
vNext, it fails on the first operation, so handle those errors there. To check
access before accepting traffic, run an operation your app depends on, such as
reading a known item. `orders.read()` checks the container's settings, not
permission to read its items.

Close the client with `client.close()` when the app shuts down. Sending a new
request after `close()` raises `RuntimeError` in vNext. v4 raised `ValueError`.

Pass your account key exactly as Azure issued it. v4 ignored spaces, line breaks
and straight quotes in an otherwise valid key. In vNext, these cause
`ValueError` on the first request. If you read the key from a file, use
`key.strip()` to remove surrounding whitespace. It won't remove quotes or spaces
inside the key. If you use a connection string from a file, call `strip()` on it
too.

Pass the key as text. v4 accepted bytes in `{"masterKey": key}`. vNext raises
`TypeError`. If your key is in bytes, use `key.decode()`.

Both vNext clients raise `TypeError` when you create a `CosmosClient` with an
unknown keyword. If you set a preferred region, use `preferred_locations=["East US"]`,
not `preferred_location=["East US"]`.

Remove unsupported arguments entirely. Passing `None` or `False` can still raise
`TypeError`.

| If your app uses | What to do in vNext |
|---|---|
| `connection_mode="Direct"` | Omit `connection_mode` or use `"Gateway"`. `"Direct"` raises `ValueError`. |
| `If-Match` or `If-None-Match` in the client's `headers` | Remove it. vNext raises `TypeError`, because an ETag belongs to one item and the client works with many. Set `etag` and `match_condition` on the call that needs the condition. |
| `CosmosClient.from_connection_string(connection_string, credential=...)` | In v4, the sync client used the separate key, but the async client used the key in the connection string. Both clients now raise `TypeError` even for `credential=None`. Omit `credential` to use the key in the connection string. For a separate key or Microsoft Entra credential, use `CosmosClient(endpoint, credential=credential)`. |
| `read_timeout`, or `ReadTimeout`, `DBAReadTimeout` or `RecoveryReadTimeout` on `ConnectionPolicy` | Remove them. There's no direct replacement for limiting how long the app waits for response data. To limit one HTTP attempt, set `data_http_request_timeout` for data requests or `metadata_http_request_timeout` for metadata requests on the runtime's `ConnectionPoolOptions`. |
| `request_timeout` | In v4, `request_timeout` limited how long the client waited to open a connection, in milliseconds. Divide by 1,000 to convert to seconds. For example, replace `request_timeout=3000` with `ConnectionPoolOptions(connection_timeout=3)` on the runtime shown below. Don't use `timeout=3` for this: it limits the whole operation, including retries and waits. |
| `connection_timeout` on the client | Set it on `ConnectionPoolOptions` as shown below. |
| `ContainerProxy.semantic_rerank()` or `ConnectionPolicy.InferenceRequestTimeout` | Remove both. In v4, this method sent documents to a separate service. In vNext, send the documents directly to a reranking service and set the timeout there. |
| `RequestTimeout`, `DBAConnectionTimeout` or `MaxBackoff` on `ConnectionPolicy` | Remove them. To limit how long opening a connection takes, set `connection_timeout` on the runtime's `ConnectionPoolOptions`. |
| The `ConnectionRetryPolicy` import or the `ConnectionPolicy` fields `ConnectionRetryConfiguration` and `RetryNonIdempotentWrites` | Remove them. The client retries failed connections and chooses which writes to retry. |
| `RetryOptions` with a fixed retry interval or a positional wait limit | Remove the interval and pass the wait limit by name, for example `RetryOptions(9, max_wait_time_in_seconds=30)`. |
| `retry_throttle_total=0` | In v4, `0` used a nonzero `retry_total` if set, otherwise the retry policy's count (9 by default). To keep that behavior, set the count v4 actually used. In vNext, `0` stops the item request at the first 429, but a new client can still retry a [partition range lookup](api-review.md#throttle-threshold). Use `timeout` to limit the whole `read_item()` call or each `query_items()` page fetch. |
| `retry_throttle_backoff_max` | Rename `retry_throttle_backoff_max` to `throttle_retry_wait_threshold_seconds`. Keep the same value in seconds unless you passed `0`. In that case, v4 used a nonzero `retry_backoff_max` if set, otherwise the retry policy's wait threshold (30 seconds by default). To preserve that behavior, use the value v4 actually used. In vNext, a wait threshold of `0` doesn't turn retries off. |
| `retry_total`, `retry_backoff_max`, or other general retry settings | Remove them. In v4, `retry_total` and `retry_backoff_max` also applied to HTTP 429 retries if you didn't set the throttle settings. For HTTP 429 retries, keep any nonzero throttle-specific value. Otherwise, use the corresponding nonzero general setting: `retry_total` becomes `retry_throttle_total`, and `retry_backoff_max` becomes `throttle_retry_wait_threshold_seconds`. If neither was set to a nonzero value, keep the retry policy's defaults. These settings don't control other failures. |
| `consistency_level` | Remove it, including when it's the third positional argument, as in `CosmosClient(endpoint, key, "Session")`. Choose `read_consistency_strategy` on the client or a supported read. The values don't map one-to-one. For example, use `"Session"` to read your own recent writes within a session. |
| The client options `enable_endpoint_discovery` and `multiple_write_locations` or the `ConnectionPolicy` fields `EnableEndpointDiscovery` and `UseMultipleWriteLocations` | Remove these settings. Use `preferred_locations` and `excluded_locations` to guide regional routing. |
| `preferred_locations` or `excluded_locations` | Use a list or tuple, not a set, single string, or byte string. For example, replace `excluded_locations={"East US"}` or `excluded_locations="East US"` with `excluded_locations=["East US"]`. List preferred regions in order of preference. Remove `None` and blank entries that v4 ignored. |
| `availability_strategy` on `database.read()` | Remove it. v4 accepted it but never used it for this call. |
| `threshold_steps_ms` | Remove it. vNext raises `TypeError` if you pass it. vNext sends at most one hedged request per eligible request, not additional hedges to third or later regions. |
| `threshold_ms` | To set the delay before trying a second region, use a positive integer such as `100` in `availability_strategy={"threshold_ms": 100}`. vNext raises `TypeError` for floats such as `100.0` or `100.5` and for unknown keys in the dictionary. Zero and negative integers raise `ValueError`. |
| Write hedging | vNext doesn't hedge writes, even on accounts with multiple writable regions. It can still [retry a write after a failure](#retry-a-write-without-applying-the-same-change-twice). |
| `AZURE_COSMOS_ENABLE_CIRCUIT_BREAKER` | vNext ignores this setting, and the circuit breaker is on by default. To keep it off, set `AZURE_COSMOS_PPCB_ENABLED=false` before starting the app. This setting doesn't turn it off on accounts with per-partition automatic failover. |
| `availability_strategy_executor` or `availability_strategy_max_concurrency` | Remove them. vNext manages requests to other regions itself and raises `TypeError` for both. |
| A custom `User-Agent` in the client's `headers`, or `user_agent_overwrite` | Remove both. vNext ignores the custom header without an error and raises `TypeError` for `user_agent_overwrite`. To add your app's name, set `user_agent_suffix`. |
| `user_agent_suffix` | Use at most 25 characters: ASCII letters, digits, `-`, `_`, `.` or `~`. v4 accepted other values, such as `alpha orders` or `alpha/1.0`. vNext raises `ValueError` when you create the client. |
| `proxies` or `proxy_config` | Configure the proxy in the environment and set `AZURE_COSMOS_CONNECTION_POOL_IS_PROXY_ALLOWED=true` to allow it for the process. |
| `connection_verify`, `ssl_config`, `connection_cert`, or `transport` | Remove these arguments. Make sure your environment trusts the account's certificate. |
| `network_span_namer` | Remove it. This preview doesn't record a separate trace entry for each HTTP request, so there are no request entries to name. To find specific calls in a trace, pass `tracing_attributes` on the call. |
| `AZURE_COSMOS_CHARSET_DECODER_ERROR_ACTION_ON_MALFORMED_INPUT` | This environment variable no longer has any effect. To replace invalid UTF-8 in responses, as `REPLACE` did, set `utf8_decoding_mode="Lossy"` on the client or on a call that supports it. There is no equivalent to `IGNORE`, which dropped the invalid bytes. |

In v4, `excluded_locations="East US"` didn't exclude East US, so requests
could still go there. v4 logged a warning if you set the string on the client,
but not on an individual call. In vNext, both raise `TypeError`. To exclude
only East US, pass `excluded_locations=["East US"]`.
The same rules apply to the client and individual calls. For example,
change `excluded_locations=["", "East US"]` to `excluded_locations=["East US"]`.
When you create the client or pass exclusions on a call, a set, a single string
or byte string, or a non-string entry raises `TypeError`. An empty or
whitespace-only region name raises `ValueError`.

When at least two regions can serve a read, vNext can send the same read to a
second region while the first request is still in progress. This is called
**hedging**. It's on by default for eligible reads and can cost more request units.

If your app relies on hedging, check which reads it uses. vNext can hedge
`read_item()` and `query_items()` with a complete partition key, but not
cross-partition queries. For `read_items()`, a request for one item in a
physical partition can be hedged if you supplied its complete partition key.
A request that groups several items in the same physical partition can't.

Remove `availability_strategy` from `query_items_change_feed()`. Passing it
raises `TypeError`. Enabling hedging on the client doesn't hedge change feed
requests.

To turn hedging off, set `availability_strategy=False` on `CosmosClient`.
Check your deployment settings too. `AZURE_COSMOS_HEDGING_ENABLED=true` can
turn hedging back on. If set, `AZURE_COSMOS_HEDGING_ENABLED_OVERRIDE` takes
precedence over both. Turning hedging off doesn't disable retries after a failure.

**Check existing `timeout` values on the client and on individual calls.**
A write that succeeded in v4 can now raise `CosmosClientTimeoutError`.
For example, with `timeout=2`, both vNext clients can stop waiting after two
seconds even if the successful response arrives after three. A timeout
doesn't undo the write. Check the saved order before repeating the change.
See [how sync and async timeouts changed](api-review.md#timeout-settings-are-explicit-about-their-scope).

Pass options directly by name. For example, replace
`database.read(request_options={"timeout": 2})` with `database.read(timeout=2)`.
v4 didn't apply the nested timeout to this read. vNext rejects
`request_options` and `feed_options` with `TypeError`.

If your app passes a Boolean as a timeout, replace it with a number of seconds.
v4 accepted `True` and treated `False` as zero. vNext raises
`TypeError` for both. To use the client's default timeout, omit `timeout` or
pass `None` on the call.

`timeout` accepts fractions of a second, on the client or on a call:
`timeout=0.25` is 250 ms. `timeout=0` means no time is left, so the call raises
`CosmosClientTimeoutError` without sending a request. Negative values raise
`ValueError`. The first call to a container may also need to look up its
details. If the app uses a timeout below one second, consider making one
read with a longer timeout at startup.

To allow three seconds to open a connection and 15 seconds for the whole
operation, create the client this way instead:

```python
from azure.cosmos import ConnectionPoolOptions, CosmosClient, CosmosRuntime

runtime = CosmosRuntime.create(
    connection_pool=ConnectionPoolOptions(connection_timeout=3)
)
client = CosmosClient(endpoint, credential=credential, runtime=runtime, timeout=15)
```

Each page fetch gets its own `timeout`. If the client skips empty
responses to find the next page of results, those requests share that page's
time limit. `read_items` returns one list, so its timeout covers the entire call.

Remove `content_type` from database and container listings, all queries,
`read_items()`, `query_items_change_feed()`, `patch_item()` and
`delete_all_items_by_partition_key()`. vNext raises `TypeError` even for
`content_type=None`. The client sets the content type when needed.

If your app passes `max_item_count=0` on any of these paged reads, omit the
option or pass `-1` or a positive integer. In vNext, `0` raises `ValueError`.

See how to [share connection settings between clients](../samples/runtime_configuration.py),
configure throttling retries ([sync](../samples/client_user_configs.py) | [async](../samples/client_user_configs_async.py)),
or use Session consistency with a connection string
([sync](../samples/client_from_connection_string.py) | [async](../samples/client_from_connection_string_async.py)).

### Check database and container IDs

If your sync app passes properties such as `{"id": 123}` to
`get_database_client()` or `get_container_client()`, compare `database.id`
or `container.id` with `"123"` instead of `123`. Both clients now store the
ID as text. Use string IDs throughout your app.

### Create a database or container

vNext removes `create_database_if_not_exists()` and
`create_container_if_not_exists()` from both clients. These methods couldn't
reliably return an existing resource when multiple instances of an app tried
to create it at the same time in a multi-region account.

Create databases and containers as part of your deployment. Replace the v4
calls with:

```python
# v4
database = client.create_database_if_not_exists("sales")
orders = database.create_container_if_not_exists(
    "orders", PartitionKey(path="/customerId")
)

# vNext, after creating the resources
database = client.get_database_client("sales")
orders = database.get_container_client("orders")
```

Neither `get` method checks whether the resource exists. Call `read()` to
check its settings. Before reusing an existing container, check that its
partition key paths match what your app expects, in the same order.

If your app creates resources at runtime, use `create_database()` or
`create_container()`. Catch `CosmosResourceExistsError` (HTTP 409) if
another instance might create the resource first. In a multi-region account,
the resource might not be immediately visible to a subsequent read.

**Microsoft Entra ID:** As in v4, creating or modifying databases and
containers through `azure-cosmos` requires an account key. To manage these
resources with Microsoft Entra ID, use `azure-mgmt-cosmosdb` with the
appropriate Azure permissions.

When creating a database, set either manual or autoscale throughput, not both.
Setting both, or passing an empty `ThroughputProperties()`, raises `ValueError`.
Omit `offer_throughput` if the database doesn't need shared throughput.

In vNext, `create_container()` and `replace_container()` raise `TypeError`
for `partition_key=None` or a string before sending a request. Pass a `PartitionKey` object, such
as `PartitionKey(path="/customerId")`. When replacing a container, you can
also pass the `partitionKey` dictionary from its properties. If the partition
key lists no paths, vNext raises `ValueError`.

### Pass container options by name

If you use the synchronous v4 client, update these calls before
upgrading. Both vNext clients raise `TypeError` for the calls on the left.
The asynchronous v4 client already rejected them.

| v4 sync | vNext |
|---|---|
| `db.create_container("orders", pk, policy)` | `db.create_container("orders", pk, indexing_policy=policy)` |
| `db.replace_container("orders", pk, policy)` | `db.replace_container("orders", pk, indexing_policy=policy)` |
| `db.list_containers(5)` | `db.list_containers(max_item_count=5)` |
| `db.query_containers(query, params, 5)` | `db.query_containers(query, parameters=params, max_item_count=5)` |
| `container.read(None, True, True)` | `container.read(populate_partition_key_range_statistics=True, populate_quota_info=True)` |
| `db.delete_container("orders", True)` | `db.delete_container("orders")` |

Remove `populate_query_metrics` from these calls. It was the first argument
to `container.read()` and the second argument to `db.delete_container()`.

In v4, the sync client let you omit `query` from `client.query_databases()`
and `db.query_containers()`. The async client already required it. In vNext,
both clients raise `TypeError` if you omit `query`.

To list everything, use `client.list_databases()` or `db.list_containers()`.
Passing `query=None` still lists all resources, but passing `parameters`
with it, even `[]`, raises `ValueError`.

### Read throughput and account settings

Replace `read_offer()` with `get_throughput()`. Check for `None` before reading
capacity. If the container shares database throughput, read the setting from
the database:

```python
throughput = orders.get_throughput()
if throughput is None:
    throughput = client.get_database_client("sales").get_throughput()
```

`None` means the resource has no throughput setting of its own, not that it has
zero capacity. For manual throughput, read `throughput.offer_throughput`.
For autoscale, read `throughput.auto_scale_max_throughput`.

See how to read and update autoscale throughput:
[Sync example](../samples/autoscale_throughput_management.py) |
[Async example](../samples/autoscale_throughput_management_async.py).

If you used `get_database_account()` to read account settings, use
[the account settings example](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/cosmos/azure-mgmt-cosmosdb/generated_samples/cosmos_db_database_account_get.py)
from `azure-mgmt-cosmosdb`. Call `database_accounts.get()` on a `CosmosDBManagementClient`
with a Microsoft Entra credential. An account key doesn't work for that call.

### Replace throughput

Replace `replace_throughput()` with `begin_replace_throughput()` and call
`result()` on the returned poller.

**v4**

```python
throughput = orders.replace_throughput(1000)
```

**vNext**

```python
poller = orders.begin_replace_throughput(1000)
throughput = poller.result()
```

**vNext async**

```python
poller = await orders.begin_replace_throughput(1000)
throughput = await poller.result()
```

The same change applies to database throughput.

Use the resource's current mode. When passing `ThroughputProperties`, set
`offer_throughput` for manual capacity or `auto_scale_max_throughput` for
autoscale, not both. If you set `auto_scale_increment_percent`, include
the autoscale maximum.

In v4, the result depended on the resource's current mode:

- With manual throughput, requesting autoscale or supplying both settings
  raised `KeyError: 'offerAutopilotSettings'`.
- With autoscale, requesting manual throughput reported success without
  changing capacity. Supplying both settings changed the autoscale maximum
  but kept the resource in autoscale mode.
- In either mode, an empty `ThroughputProperties()` or a percentage alone
  reported success without changing capacity.

In all these cases, vNext raises `ValueError` before sending the replacement.
To detect a mode switch, vNext first reads the current throughput settings.

Pass integers, not strings or booleans, for `offer_throughput`,
`auto_scale_max_throughput`, and `auto_scale_increment_percent`. vNext
raises `TypeError` before sending a request if any of these values has the
wrong type.

If waiting for the result times out, the throughput change may still be in
progress. Wait again on the same poller rather than submitting another
replacement.

If you resume polling after restarting your app, use the same account and
resource. Check the returned settings against your app's requirements.
Another change may have taken effect while your app was offline.

### Combine session tokens

You can now use `get_latest_session_token()` to combine simple tokens with
each other or with vector tokens, which can also record progress by region.
v4 could return a simple token on its own but failed when combining it
with another token. When you combine a simple token and a vector token
for the same partition, the vector token takes precedence.

For the same partition, `get_latest_session_token()` still rejects vector
tokens with the same version but different region IDs. If your app handles
this error, catch `ValueError` instead of `CosmosHttpResponseError`.

After a partition split, a newer token version can have a smaller progress
number. By default, `get_latest_session_token()` uses the higher version
when comparing vector tokens. If your app sets
`AZURE_COSMOS_SESSION_TOKEN_FALSE_PROGRESS_MERGE=false`, it continues to
compare global progress numbers instead.

Pass feed ranges returned by the client unchanged. vNext rejects malformed
hexadecimal bounds that v4 could accept.

### Manage session tokens yourself (optional)

vNext adds `session_capturing_disabled`, which v4 didn't have. Leave it out to
keep automatic session tokens. Set it to `True` only if your app will save
session tokens and pass them itself. See
[Manage session tokens in your app](../README.md#manage-session-tokens-in-your-app).

## 3. Update item reads and writes

Check any dictionary of options your app shares across calls. Only
`query_items()` accepts `populate_query_metrics` in vNext. Remove it from
other calls, even if its value is `False` or `None`.

Check positional arguments too. In legacy Python v4,
`orders.upsert_item(order, False)` set `populate_query_metrics=False` on the
sync client. In vNext, it raises `TypeError`. Use `orders.upsert_item(order)`
instead. If the app also needs the saved order back, use
`orders.upsert_item(order, no_response=False)`.

Pass a mapping such as a `dict` to `create_item`, `upsert_item` and `replace_item`,
including their batch equivalents. If you have JSON text, use `json.loads` to
convert it to a mapping first.

Remove `enable_automatic_id_generation` from `create_item()` calls, even if
you set it to `False`. vNext raises `TypeError` if you pass it. Set `id` to
a nonempty string before the first call. A missing ID now raises `ValueError`
instead of `CosmosHttpResponseError` (400).

When automatic ID generation was enabled, v4 generated an ID on a copy of the
order. If the response was lost and your app submitted the original dictionary
again, v4 could generate a different ID and create a second order. Choose the
ID once and reuse it with the same partition key on retries.

If your sync code passed `indexing_directive` by position, use
`orders.create_item(order, indexing_directive=directive)`. Only `body` can
now be passed by position.

If the container is partitioned by `/customerId` and the order has
`customerId="customer-17"`, omit `partition_key` on `create_item`,
`upsert_item`, and `replace_item`. vNext takes the key from the order.
In v4, these methods didn't accept `partition_key`.

Passing `partition_key="customer-18"` routes the write to customer-18
without changing the order's `customerId`. Create and upsert fail with
HTTP 400. Replace fails with HTTP 404 if customer-18 has no order with
that ID, or HTTP 400 if it does.

`create_item`, `upsert_item`, and `replace_item` return an empty result by
default. In v4, you could pass the default result of `create_item()` to
`read_item()`. In vNext, that result contains neither `_self` nor `id`, so
`read_item()` raises `KeyError`. Pass the original ID and partition key
instead. This works in both versions.

```python
order = {"id": "order-42", "customerId": "customer-17", "status": "new", "quantity": 2}
orders.create_item(order)
order = orders.read_item(item=order["id"], partition_key=order["customerId"])
```

If you need the saved item immediately, use
`orders.create_item(order, no_response=False)` instead of making a separate read.

In v4, passing a dictionary with `id` but no `_self` to `read_item()` raised
`KeyError`. In vNext, `read_item()` uses the `id` from the dictionary and
the `partition_key` you pass separately. If the dictionary says `customer-17`
but you pass `customer-18`, you'll read customer-18's order if it has the same ID.

If you pass a saved item with `_self`, both versions use that link instead
of `id`. If you delete the order and create another with the same ID and
partition key, the old link returns 404. Pass the ID to read the new order.

If you use `max_integrated_cache_staleness_in_ms` on `read_item()`, pass a
whole number of milliseconds, such as `5`. v4 accepted `5.0` and `True`;
vNext raises `TypeError` for both. `0` and `None` send no age limit. Setting
`0` doesn't force a fresh read.

To request bodies by default, pass `no_response_on_write=False` when creating
the client. `patch_item` returns the updated item by default.

Two [environment variables](../README.md#defaults-set-by-environment-variables) can
change these defaults without a code change:

- `AZURE_COSMOS_CONTENT_RESPONSE_ON_WRITE=false` makes `patch_item` return an
  empty result. The update is saved, but reading `result["quantity"]` raises
  `KeyError`. If you need the updated item, pass `no_response=False` on the patch.
- If `AZURE_COSMOS_READ_CONSISTENCY_STRATEGY` is set to a valid value, leaving out
  `read_consistency_strategy` or passing `None` doesn't use the account default.
  To use it, pass `"Default"`.

After `delete_database()`, `delete_container()` or `delete_item()`, don't
check for `None`. A successful delete returns an empty `CosmosDict`. You can
still read its response headers.

Remove `no_response` from `delete_item()` calls. v4 accepted it but never
returned the deleted item. vNext raises `TypeError` even if you pass
`no_response=False` or `no_response=None`.

Pass a list or tuple of `(item ID, partition key)` pairs to `read_items()`.
If your app passes a generator, convert it first with `orders.read_items(list(pairs))`.
v4 accepted a generator; vNext raises `TypeError`.

```python
items = orders.read_items([("order-42", "customer-17")])
```

Check that every ID is a nonempty string. In v4, a numeric or empty ID could
look like a missing order because the call still returned the other orders.
vNext rejects the entire call before reading any orders. A non-string ID
raises `TypeError`; an empty string raises `ValueError`.

Remove `max_concurrency` and the sync client's `executor`, even if you pass
`None`. vNext manages parallel requests. Don't replace `max_concurrency` with
`max_fan_out`: `max_fan_out` limits how many physical partitions the read can
reach, not how many requests run at once.

If your app expects at most one order per pair, pass the complete partition
key. v4 required the complete key. vNext also accepts a *prefix*, so
accidentally leaving out the last value of a hierarchical key can return
more orders than you intended.

For example, if the key is `/customerId` followed by `/region`,
`("order-42", ["customer-17", "East"])` selects only the East order.
`("order-42", ["customer-17"])` selects every `order-42` for that customer
across all regions. If you pass both pairs, the East order appears only once.

Missing items are omitted, and results may arrive in a different order. Match each
result by its ID and complete partition key, not by its position in the list.

Unlike `read_items`, `read_item` requires the complete partition key. Pass one
value for each path in the order defined by the container.

Suppose the container uses `/tenant` followed by `/department`. In v4,
`create_item` treated a missing `department` field as JSON `null`, and Cosmos DB
rejected the write with HTTP 400. In vNext, `create_item`, `upsert_item`,
and `replace_item` distinguish a missing field from an explicit `null` when
they take the partition key from the order.

In v4, `read_item` raised `TypeError` if you used `NonePartitionKeyValue`
or `NullPartitionKeyValue` inside a partition key list. vNext accepts both.
The following calls read different orders even though the tenant and order ID
are the same:

```python
from azure.cosmos.partition_key import NonePartitionKeyValue, NullPartitionKeyValue

# The order has no department field.
missing = orders.read_item(
    partition_key=["tenant-1", NonePartitionKeyValue], item="order-42"
)

# The order has a department field set to null.
explicit_null = orders.read_item(
    partition_key=["tenant-1", NullPartitionKeyValue], item="order-42"
)
```

If you already use `["tenant-1", None]` for an explicit `null`, keep it.
It works in v4 and vNext.

**Check how your app handles invalid partition keys.** If your app catches only
`ValueError` or only `CosmosHttpResponseError`, review these cases before upgrading:

| Value passed to `read_item` | v4 sync | v4 async | vNext sync and async |
|---|---|---|---|
| `[]` or `float("inf")` | `CosmosHttpResponseError` (400) | `CosmosHttpResponseError` (400) | `ValueError` |
| Two values for a single-path key, such as `["customer-17", "West"]` for `/customerId` | `CosmosHttpResponseError` (400, substatus `1001`) | `CosmosHttpResponseError` (400, substatus `1001`) | `CosmosHttpResponseError` (400, substatus `20101`) |
| Three values for a two-level key | `ValueError` when the client uses Session consistency and automatically looks up a cached token for the container; otherwise `CosmosHttpResponseError` (400, substatus `1001`) | `CosmosHttpResponseError` (400, substatus `1001`) | `CosmosHttpResponseError` (400, substatus `20101`) |

For a single-path key, the same substatus change applies to `patch_item` and
`delete_item`. Pass one value per partition-key path.

See how to read multiple items by ID and partition key:
[Sync example](../samples/read_items_sample.py) |
[Async example](../samples/read_items_sample_async.py).

### Retry a write without applying the same change twice

Remove `retry_write`. There's no per-call replacement. vNext can retry a
write even if you didn't enable retries in v4. For `patch_item()`, use
`patch_strategy` to choose where the change is applied.

Suppose `order-42` contains two units of a product. The customer adds one more.

```python
orders.patch_item(
    item="order-42",
    partition_key="customer-17",
    patch_operations=[{"op": "incr", "path": "/quantity", "value": 1}],
)
```

If the service saves `quantity = 3` but the reply is lost, sending the same
increment again could raise the quantity to **4 instead of 3**.

To have Cosmos DB apply the increment directly as in v4, pass
`patch_strategy="ServerSide"`. Prefer it for counters that many workers
update or when apps in different write regions patch different fields of
the same order. The default unfiltered increment replaces the whole order.
Unlike two server-side patches to different fields, that replacement can
conflict with a change in another region. See [Choosing a patch strategy](api-review.md#containerproxypatch_item).

| `patch_strategy` | What happens to this increment |
|---|---|
| `"Auto"` | The client chooses `"ClientSide"` because applying the increment twice changes the result. This is the default when you omit `filter_predicate`. |
| `"ClientSide"` | The client reads the order, changes the quantity from 2 to 3, and replaces the order only if it hasn't changed since the read. It stores a tracking ID in `_azsdkPatchTracking` to recognize a retry of the same increment. The read and replacement can cost more request units than a single patch. |
| `"ServerSide"` | The client sends the increment directly to the service without adding a tracking field. If the reply is lost and the outcome is uncertain, the client won't automatically resend the increment. |

Passing `filter_predicate=""` has the same effect as omitting it.
Replace whitespace-only filters such as `" "`: v4 accepted them, but
vNext returns HTTP 400.
If you supply a SQL condition, use `"ServerSide"` or omit `patch_strategy`.
`"ClientSide"` can’t evaluate a SQL condition. Explicitly choosing `"Auto"`
for this filtered increment fails.

Only client-side patches use `patch_tracking_id`. If your app may need to retry
an increment, create and save a UUID before the first call and pass it as
`patch_tracking_id`. Reuse it only for the same increment while the item
retains the tracking entry.

If other workers keep changing the order, a client-side increment can
raise HTTP 412 even without an ETag from your app. For that conflict,
wait briefly and retry with the same saved ID. If you supplied an ETag
or a filter, check the condition instead of automatically retrying.

If you cancel an async patch, the change may have
been saved and `asyncio.CancelledError` won't include the ID. Without a
usable ID, don't repeat the increment unless you know it wasn't applied.

If your app rejects unknown fields, allow `_azsdkPatchTracking` in item reads,
whole-item queries and change feed records. Preserve that field unchanged when
you replace or upsert the whole item. Editing the item returned by `read_item`
and sending it back keeps the field. See [Write retries](../README.md#write-retries)
for how long the client keeps tracking IDs and when it removes them.

See how to [retry an increment and read the updated order in a batch](../samples/order_write_retries.py).

### Check patch input and errors

Skip `patch_item` if there are no changes. An empty list now raises `ValueError`;
v4 treated it as a successful call that changed nothing.

On `patch_item()`, also remove the `Content-Type` header from `initial_headers`.
v4 ignored this header. vNext raises `TypeError` because the client builds
the request body and sets the header.

v4 rejected a patch with more than 10 operations. Without a filter, the default
strategy now applies it client-side. Keep filtered and `"ServerSide"` patches
to 10 operations or fewer.

If your app checks for invalid patches, don't match v4 message text or rely on
a particular substatus. For example, incrementing a string still raises
`CosmosHttpResponseError` with status 400, but the message can differ from v4.

### Check conditional reads

**Pass each condition once.** If your app supplies an ETag through `etag` and
`match_condition`, remove the corresponding header from `initial_headers`.
For example, if `read_item()` gets one ETag from `etag` and a different one
from `If-None-Match`, v4 used the named arguments. vNext raises `TypeError`
before sending the request.

v4 returned the database properties even with a stale `If-Match` value.
vNext rejects `If-Match`, `MatchConditions.IfNotModified`, and
`MatchConditions.IfPresent` with `TypeError` before sending the request.
Call `database.read()` without arguments to get the current properties.
To read them only if they changed, use
`database.read(etag=saved_etag, match_condition=MatchConditions.IfModified)`.

v4 ignored `If-None-Match` in `initial_headers` on `read_item()`.
vNext honors it. If the ETag matches, the result is empty. Keep the saved
order instead of replacing it with the empty result.

You can use `MatchConditions.IfModified` in v4 and vNext:

```python
result = orders.read_item(
    partition_key="customer-17",
    item="order-42",
    etag=order["_etag"],
    match_condition=MatchConditions.IfModified,
)
if result:
    order = result
```

If you used `MatchConditions.IfPresent` in v4 to retrieve an existing
order, omit it in vNext. An ordinary read returns the order or raises
`CosmosResourceNotFoundError` (404). Don't substitute `MatchConditions.IfMissing`:
it returns an empty result when the order **exists**.

v4 returned the current order even when `MatchConditions.IfNotModified`
was paired with an outdated ETag. vNext rejects `IfNotModified`, `IfPresent`,
and the `If-Match` header on reads with `TypeError`. To prevent overwriting a
newer order, pass the saved ETag with `MatchConditions.IfNotModified` on the
write itself.

### Check conditional writes

Remove `If-Match` and `If-None-Match` from `initial_headers` on `create_item()`.
vNext rejects both with `TypeError`. You don't need a condition to prevent an
overwrite: `create_item()` already fails with 409 if the same ID exists in
that partition.

vNext rejects `If-None-Match` on `upsert_item`, `replace_item`, `patch_item` and
`delete_item`, including `MatchConditions.IfMissing` and `MatchConditions.IfModified`.
Use `create_item` to avoid overwriting an existing item.

Check whether your app sets `If-Match` in `initial_headers` on `replace_item()`
or `delete_item()`. v4 could replace or delete an order even when the ETag no
longer matched. vNext checks the ETag and raises `CosmosAccessConditionFailedError`
(412) if the order has changed.

To replace or delete only the version your app read, pass `etag=order["_etag"]`
and `match_condition=MatchConditions.IfNotModified`. This works in both versions.

**An ETag doesn't stop `upsert_item` from recreating a deleted item.** Suppose
your app reads `order-42`, and then another app changes or deletes it. With
`IfNotModified` and the ETag you read:

| What happened to `order-42` | `upsert_item` | `replace_item`, `patch_item`, `delete_item` |
|---|---|---|
| It was changed | Fails with 412. The other app's change is kept. | Fails with 412. The other app's change is kept. |
| It was deleted | **Succeeds and recreates the order.** | Fails with 404. The order stays deleted. |

Use `replace_item` if a deleted order must stay deleted.

**Check cleanup jobs that call `delete_database()` or `delete_container()`.**
In v4, passing `MatchConditions.IfModified` could delete the database or
container even when its ETag matched. In vNext, both methods raise `TypeError`
before sending the request. To delete the resource only if its properties
haven’t changed, pass `etag=saved_etag` and
`match_condition=MatchConditions.IfNotModified`. Omit the condition only if
you intend to delete the resource unconditionally.

A database ETag doesn't change when someone adds a container or an order. A
container ETag doesn't change when someone adds an order. A matching ETag
therefore doesn't mean the contents are unchanged.

**Check header dictionaries shared across operations.** Remove
`x-ms-documentdb-is-upsert` and `x-ms-documentdb-isquery` from client `headers`
and per-call `initial_headers`. Choose the operation by calling `create_item()`,
`upsert_item()` or `query_items()`. On item writes, remove query media types
such as `application/query+json` from `Content-Type` and `content_type`.
vNext rejects these settings with `TypeError` before sending the request.

In v4, `delete_database()` deleted the database even when
`initial_headers` contained a stale `If-Match` value. vNext sends the
header, so the service rejects the delete and the client raises
`CosmosAccessConditionFailedError` (HTTP 412).

Concurrent increments can also return 412 even if you didn't supply an ETag.

**A create can succeed even if your app receives `CosmosResourceExistsError`
(HTTP 409).** Suppose the service saves `order-42`, but the response is lost.
If vNext retries the create, the service returns 409 because the
order already exists. Store a unique operation ID with the order. Before
repeating the business operation, read the order by item ID and partition key
and compare the operation IDs. If they match, the first create succeeded.
If they differ or you can’t verify the result, investigate before trying again.

If the service saved the change but the response was lost, the retry can
fail with 412 because the first attempt changed the ETag. A retried delete
can return 404 because the first attempt already deleted the order.
Check whether your change was saved before you repeat it or undo related work.

For example, generate a unique confirmation ID before confirming an order.
Save it with the order's status. If the write returns 412, read the order
again. A matching confirmation ID tells you that your change was saved.
The status `confirmed` alone doesn't tell you which application server
confirmed it.

See how to read, write, and patch items:
[Sync example](../samples/document_management.py) |
[Async example](../samples/document_management_async.py).

## 4. Replace `read_all_items` and update queries

### Check for a missing customer ID before you query

In `query_items()`, passing `partition_key=None` is the same as omitting
`partition_key`. Without another filter, `SELECT * FROM c` can return every
customer's orders.

In v4, the sync client rejected this cross-partition query with HTTP 400
unless you passed `enable_cross_partition_query=True`. The async client
already ran it. In vNext, both clients run it. **Check your queries even if
your app never used that flag.**

Remove `enable_cross_partition_query`. If you used `False` to keep a query
within one partition, specify the partition key rather than just removing
the flag. If your app requires a customer ID, check it before querying:

```python
if customer_id is None:
    raise ValueError("customer_id is required")

for order in orders.query_items("SELECT * FROM c", partition_key=customer_id):
    print(order["id"])
```

`None` doesn't mean the same thing in every call:

| Call | What `partition_key=None` selects in vNext |
|---|---|
| `read_item()` | The item with the requested ID and a JSON `null` partition key. |
| `query_items()` | No partition-key restriction. The query can return items for any key. |
| `query_items_change_feed()` when starting a new feed | Only changes for the JSON `null` key. In v4, the feed included changes for every key. |

To query only the JSON `null` key, pass `NullPartitionKeyValue` from
`azure.cosmos.partition_key`. To start a change feed for every key, omit
`partition_key`.

A partition key selects data. It doesn't check permissions. Your app must
still verify that the signed-in user can view that customer's orders.

### Read every item

To read every order, replace `orders.read_all_items()` with:

```python
for order in orders.query_items("SELECT * FROM c", max_item_count=10):
    print(order["id"])
```

`max_item_count` sets the page size, not the total number of results.
Start the query from the beginning. A saved
`read_all_items` continuation token can't resume it.

vNext honors `x-ms-max-item-count` in `initial_headers`, so an app that reads
only the first page can now miss results. Replace the header with
`max_item_count` and [iterate over all pages](api-review.md#sdk-set-headers).

A new query, a `read_items` call, or a new change feed can cover up to 100
physical partitions by default. If you need to read 150, pass `max_fan_out=150`.
This setting limits the number of partitions covered, not the number of
simultaneous requests. If the container uses `/customerId`, a SQL filter
such as `WHERE c.customerId = 'customer-17'` can narrow the query to one
physical partition even without `partition_key`.

For vector or hybrid queries that need to buffer more than 1,000 rows, set
`max_buffered_query_window` on the query. The hybrid search default is still
1,000, but unlike v4, vNext counts rows skipped by `OFFSET` too. For example,
`OFFSET 1000 LIMIT 1` needs a window of at least 1,001.
Unset `AZURE_COSMOS_MAX_ITEM_BUFFER_VECTOR_SEARCH` and
`AZURE_COSMOS_HYBRID_SEARCH_MAX_ITEMS`.

### Check which queries run and what they return

In v4, `SELECT DISTINCT VALUE c.status FROM c` returned all distinct order
statuses across partitions. In vNext, iterating over this query raises
`ValueError` before you get any rows unless you pass a **complete partition
key**. A SQL filter alone isn't enough. For a hierarchical key of `/customerId`
and `/region`, `partition_key=["customer-17"]` includes all that customer's
regions. The limit still applies. `partition_key=["customer-17", "West"]`
is a complete key and selects only that region.

To get every status across customers, keep the result shape your app expects:

| If the app expects | Use |
|---|---|
| Strings such as `"open"` | `SELECT DISTINCT VALUE c.status FROM c ORDER BY c.status` |
| Objects such as `{"status": "open"}` | `SELECT c.status FROM c GROUP BY c.status` |
| One row per status and customer | `SELECT c.status, c.customerId FROM c GROUP BY c.status, c.customerId` |

Without `VALUE`, adding `ORDER BY c.status` to the `DISTINCT` query isn't
enough. `GROUP BY` doesn't guarantee sorted results and can't resume across
partitions from a [continuation token](#resume-a-query). If you expect more
than 1,000 groups, raise `max_buffered_query_window` to avoid `ValueError`.

If you only need some values, use `TOP` or `OFFSET ... LIMIT`. The number
of rows skipped plus the number requested must fit within
`max_buffered_query_window` (1,000 by default).

If no orders match a cross-partition `SELECT VALUE` query, `MIN`, `MAX` and
`AVG` now return `[]` instead of `[None]`. `COUNT` and `SUM` still return
`[0]`. To keep getting `None` for an empty result, use `next(iter(results), None)`
on the sync client or `await anext(aiter(results), None)` on the async client.

### Resume a query

After upgrading, restart all saved queries, including single-partition
queries. Don't rely on v4 continuation tokens to resume them in vNext.

In v4, `by_page("")` could restart the query and return items your app had
already processed. In vNext, `by_page()` and `query_items()` raise `ValueError`
if the continuation token is empty or contains only whitespace. If a saved
token is blank, don't restart unless it's safe to process the same items again.

To start from the beginning, omit `continuation` when you create the query.
Calling `by_page()` or `by_page(None)` on a query created with a saved token
resumes from that token.

If your app saves query progress, read `pages.continuation_token` after
processing the whole page and before requesting the next one. Don't rely on
finding a continuation token in the response headers. To resume, pass the saved continuation token
unchanged to `by_page(continuation_token=token)` with the same query and
partition scope.

Some queries that span partitions can return rows but can't resume from a
continuation token. For example, a `GROUP BY` query can return one row per
order status, but reading `pages.continuation_token` while more groups
remain raises `ValueError`. Keep reading from the same page iterator instead.
The same restriction applies to unordered `DISTINCT` queries with a total
limit and to vector or hybrid search. A single aggregate without `GROUP BY`,
such as `SELECT VALUE COUNT(1) FROM c`, returns at most one row. Once you've
read it, there's nothing left to resume.

See how to page through query results using continuation tokens:
[Sync example](../samples/document_management.py) |
[Async example](../samples/document_management_async.py).

See how to set the buffer limit for a vector search:
[Sync example](../samples/index_management.py) |
[Async example](../samples/index_management_async.py).

## 5. Restart the change feed and save new continuation tokens

**Don't pass a v4 continuation token or a raw service ETag to vNext.** Choose a
starting point for your first `LatestVersion` read:

- Use `start_time="Beginning"` if you can safely process changes again.
- Use `start_time="Now"` to read only new changes. This skips changes made
  between the last v4 poll and the start of the vNext feed.
- Pass a `datetime` as `start_time` if you have a known time from which to
  resume processing.

Pass a `datetime` with a time zone, such as `datetime.now(timezone.utc)`.
Without one, the client uses the local time zone of the machine running your
app. This can skip or repeat hours of changes. Don't use `datetime.utcnow()`,
because its result has no time zone.

A new `AllVersionsAndDeletes` feed must start at `"Now"`.

Remove `x-ms-documentdb-partitionkeyrangeid` from `initial_headers` on
`query_items_change_feed()`. It raises `TypeError`. To limit the feed to
part of the container, pass `partition_key` or `feed_range` instead.

`LatestVersion` returns a change record. Read the item ID from
`change["current"]["id"]` instead of `item["id"]`. If you used `item["_lsn"]`,
read `lsn` from the change metadata when available.

If your v4 worker slept after a `by_page()` loop, it may never reach that
sleep in vNext. `by_page()` keeps requesting pages even when there are no
changes. To read what's available and then wait, loop over `feed` directly.
After the `for` or `async for` loop finishes normally, save
`feed.get_response_headers()["x-ms-continuation"]`. Don't save this token
after an early `break`: it can point past orders you haven't processed.
See the [polling example](api-review.md#how-does-fulfillment-check-for-new-orders).

If the worker rarely catches up, use `by_page()` and save
`pages.continuation_token` after each successful page instead:

```python
feed = orders.query_items_change_feed(
    start_time="Beginning", partition_key="customer-17"
)
pages = feed.by_page()
page = next(pages)

for change in page:
    order = change["current"]
    lsn = change.get("metadata", {}).get("lsn")
    print(order["id"], lsn)

token = pages.continuation_token
```

Save the token somewhere that survives a restart, even if the page was empty.
An empty page doesn't mean every partition is caught up.

Resume on the same container with the saved continuation token unchanged:

```python
feed = orders.query_items_change_feed(continuation=token)
```

The continuation token restores the mode and partition scope. If the container
was deleted and recreated, handle `CosmosHttpResponseError` rather than
catching only `ValueError`. If the error confirms the token belongs to the old
container, choose a new starting point.

To start a new feed for all customers, omit `partition_key`. In v4, passing
`None`, `NullPartitionKeyValue`, `""`, `0` or `False` could return changes for
every customer. In vNext, `None` and `NullPartitionKeyValue` select only the
JSON `null` key. `""`, `0` and `False` each select their own key.

See how to save a continuation token and resume the change feed:
[Sync example](../samples/change_feed_management.py) |
[Async example](../samples/change_feed_management_async.py).

## 6. Update transactional batches and partition deletes

In v4, a successful batch read returned the item by default. In vNext,
**even a batch with just one `read` can return `statusCode` 200 without
the item**. Pass `no_response=False` to `execute_item_batch` if you need
the item. This setting applies to the whole batch, so if the batch also
writes items, you get the write bodies too. To get item bodies from every
batch and item write, set `no_response_on_write=False` on the client.

If an order must be created only when it doesn't already exist, use `create`
instead of `upsert` with `if_none_match_etag="*"`. Don't just remove the
condition: an unconditional `upsert` can overwrite an existing order. If the
order already exists, `create` fails with a conflict (409) and the service
rolls back that batch attempt.

To change an order only if it hasn't changed since you read it, pass
`if_match_etag` on the individual `replace`, `delete` or `upsert` entry.
Use `replace` if the order must already exist. A batch `upsert` can create a
missing order even with `if_match_etag`.

In v4, an ETag condition on `execute_item_batch` didn't protect the whole batch.
vNext raises `TypeError` if you pass `etag` and `match_condition` on the call or set
`If-Match` or `If-None-Match` in `initial_headers`. Put `if_match_etag` on each
`upsert`, `replace` or `delete` entry you need to protect.

To write without checking the version, omit `if_match_etag`. Don't pass `None`
or an empty string. v4 accepted both and wrote without a check; vNext raises
`TypeError` for `None` and `ValueError` for an empty string.

`create` and `read` don't accept either condition. No batch entry accepts
`if_none_match_etag`. An unsupported condition raises `TypeError` before any
operation runs.

If Cosmos DB saves a batch but the response is lost, vNext can send it again. A
failed retry doesn't undo the first attempt. For example, a retried `delete` can fail
with 404 because the first attempt already deleted the order.

A retry can also succeed and overwrite another app's change. If a batch upserts an
order as Paid and another app then marks it Shipped, the retry can change it back to
Paid. With the original ETag in `if_match_etag`, the retry fails with 412 and the
order stays Shipped.

After a timeout, `ServiceResponseError`, `DecodeError`, or an unexpected 404, 409 or
412, check what was saved before repeating the batch.

vNext rejects `patch` entries in `execute_item_batch()`. If your batch uses
`patch` to update an order and `create` to save a receipt, use `patch_item()`
separately only if it's acceptable for the order to change without a receipt.

To keep both changes in one transaction, read the order, update it in your app,
and include `replace` and `create` in the same batch. Set `if_match_etag` on
`replace` to the order's `_etag` from the read. If another app changed the
order in the meantime, the replacement fails with 412 and the batch doesn't
create the receipt.

Check the IDs your app uses in batches. v4 could save an item with an ID such
as `order/42`. vNext rejects the entire batch with HTTP 400 if an ID contains
`/`, `\`, `?`, `#`, a tab, a line feed or a carriage return, or is exactly
`.` or `..`.

See how to run a transactional batch:
[Sync example](../samples/transactional_batch.py) |
[Async example](../samples/transactional_batch_async.py).

A successful `delete_all_items_by_partition_key()` call now returns an empty
`CosmosDict` instead of `None`. Don't use the return value to decide whether
all the items are gone. Cosmos DB deletes them in the background.

Pass the full partition key through `partition_key`. If your app passes an
empty list (`[]`), vNext raises `ValueError` before sending the request.
v4 sent the request and raised `CosmosHttpResponseError` (400). Update any
error handling that expects only the service error.

Remove `no_response`, `utf8_decoding_mode`, and headers that
specify a partition key or partition-key range.

An item's ETag can't protect a partition-wide delete. v4 accepted `etag` with
`MatchConditions.IfNotModified`, but deleted the orders even when the ETag was
stale. vNext raises `TypeError` and keeps the orders. To delete only the version
of an order you read, use `delete_item` with `etag=order["_etag"]` and
`match_condition=MatchConditions.IfNotModified`.

The [order sample](../samples/order_write_retries.py) deletes only its test item
by default. On a test account with the feature enabled, pass `--delete-partition`
to start deleting the sample's randomly named partition in the background.

## 7. Replace response hooks and configure logging

Remove `response_hook`, `raw_request_hook`, and `raw_response_hook`.
If your app used a hook to change an HTTP request or response, vNext
has no direct replacement. Use `tracing_options` to control tracing and
`tracing_attributes` to add labels to a trace. Pass these to individual
calls, not to `CosmosClient`. Neither changes the request or response.

Remove uses of `client_connection.last_response_headers`. Code that reads it
now raises `AttributeError`. If you need an ETag for a batch, read it from the
item response: `order.get_response_headers()["etag"]`. For the change feed,
[save a continuation token](#5-restart-the-change-feed-and-save-new-continuation-tokens),
not an ETag.

Successful responses expose selected headers, not every HTTP header.
Don't depend on headers such as `Date` being present. To read the request
charge or elapsed time, use the result directly:

```python
order = orders.read_item("order-42", partition_key="customer-17")
charge = order.get_response_headers().get("x-ms-request-charge")
print(charge)
if order.diagnostics is not None:
    print(order.diagnostics.duration_ms)
```

For `create_database()` and `create_container()`,
pass `return_properties=True` to get the properties alongside the database
or container client.

`get_throughput()` can succeed and return `None`. In that case, there's no
result object to read headers from. If you then call `database.get_throughput()`
to find the shared capacity, its headers describe only the database call, not
the earlier container call.

To inspect both calls, pass a function as `diagnostics_handler` when you
create `CosmosClient`. The handler receives a report even when
`get_throughput()` returns `None`. A missing charge means
unknown, not zero.

```python
from azure.cosmos.diagnostics import CosmosDiagnostics

def observe(details: CosmosDiagnostics) -> None:
    if details.operation_name == "get_throughput":
        print("Request charge (RU):", details.request_charge)

client = CosmosClient(endpoint, credential=credential, diagnostics_handler=observe)
```

For `begin_replace_throughput()`, the handler reports submission and each
background status check separately. The final result already includes those
charges. Resuming starts a new total.

For queries, change feeds and `read_feed_ranges()`, the pager's diagnostics
describe the latest fetch. To [measure the whole query](api-review.md#request-charge),
use `diagnostics_handler` so the total includes fetches that return no page.
Don't add the response header charge to the report's charge.

If your app uses `populate_query_metrics=True`, read
`x-ms-documentdb-query-metrics` from `results.get_response_headers()` after
each page fetch. [Query metrics](api-review.md#query-metrics) can cover only
part of a page that combines results from several partitions. Use
`results.diagnostics.duration_ms` for elapsed time and
`results.diagnostics.request_charge` for the known cost of that fetch.

For service and batch failures, read `error.headers` and `error.diagnostics`.
A timeout or connection failure can also have a [diagnostics report](api-review.md#response-headers-and-diagnostics)
even when there's no response.

See how to read response headers:
[Sync example](../samples/cosmos_responses_management.py) |
[Async example](../samples/cosmos_responses_management_async.py).

**Check log filters and alerts before upgrading**

- **Existing alerts can go silent.** A v4 filter that checks for `record.duration`
  drops every vNext summary. Use `record.duration_ms` instead. On failure
  summaries, `sub_status_code` is now `sub_status`. Check for `status_code=None`
  before comparing it with a number. See the [log field changes and levels](api-review.md#logging).
- **Check how alerts are grouped.** Update `operation_type` filters from values
  such as `Read` to `read_item`. vNext no longer includes `database_name` or
  `collection_name` in log records. If alerts need to distinguish `orders` from
  `returns`, add a label in the customer app.
- **Expected 404s can trigger new alerts.** Even if the customer app never
  enabled Cosmos DB logging, a Python logging handler that accepts `WARNING`
  can now receive warnings for missing orders. Filter expected reads rather
  than setting the logger to `ERROR`, which hides other failures too.

Remove `enable_diagnostics_logging` and `logging_enable` from both client and
operation calls. Both raise `TypeError` in vNext. Diagnostics are available
even when logging is off.

To log summaries, configure `azure.cosmos.diagnostics` or pass your own
`logger` when you create `CosmosClient`. Don't pass `logger` or
`diagnostics_handler` to individual calls such as `read_item()`. Both raise
`TypeError` there.

```python
import logging

logging.basicConfig()
logger = logging.getLogger("orders.cosmos")
logger.setLevel(logging.INFO)
client = CosmosClient(endpoint, credential=credential, logger=logger)
```

For failure counts or slow successful reads, use `diagnostics_handler` rather
than counting logs. vNext limits summaries and doesn't log ordinary successes.
Keep the handler short and synchronous, even on the async client.
`request_count` counts attempts, not retries, and can be `None`.

See how to [configure logging and inspect diagnostics for reads, query pages, and errors](../samples/operation_diagnostics.py).
Run the sample with `--async` for the async client.

### Update error handling

If your app handles HTTP 404 or 403, check for these failures under HTTP 503
after retries:

| Legacy Python v4: status / sub-status | vNext: status / sub-status | What happened after recovery failed |
|---|---|---|
| `404 / 1002` | `503 / 20310` | The client couldn't read a version recent enough to satisfy the session token. |
| `403 / 3` | `503 / 20311` | No eligible region accepted the write. |
| `403 / 1008` | `503 / 20312` | The service reported that the account wasn't found. |

An ordinary read of a missing order still raises `CosmosResourceNotFoundError`
with HTTP 404. If your app also caught that exception when a region hadn't
caught up with a recent write, handle that case separately. Catch
`CosmosHttpResponseError` and check for `error.status_code == 503` and
`error.sub_status == 20310`. Don't treat it as a missing order or
automatically retry every 503.

## 8. Update async code

Use `azure.cosmos.aio.CosmosClient`. Await individual reads and writes.
Iterate over queries and change feeds with `async for` rather than awaiting
the call that creates the pager.

```python
from azure.cosmos.aio import CosmosClient


async def read_orders(orders, customer_id):
    async for item in orders.query_items("SELECT * FROM c", partition_key=customer_id):
        print(item["id"])


async def main(endpoint, credential):
    async with CosmosClient(endpoint, credential=credential) as client:
        orders = client.get_database_client("sales").get_container_client("orders")
        order = await orders.read_item("order-42", partition_key="customer-17")
        print(order["id"])
        await read_orders(orders, "customer-17")
        await read_orders(orders, "customer-18")
```

## 9. Check your app before switching traffic

- Run the app in its deployment environment and verify that it can access the
  database through your network and proxy settings.
- Check that every write that reads the saved item requests a response body.
- If the app needs an item from a batch read, pass `no_response=False` to
  `execute_item_batch()` and verify that the result includes `resourceBody`,
  not just `statusCode` 200.
- Confirm that queries intended for one customer return only that customer's orders.
- Stop and restart your change-feed processor using a new continuation token. Check that
  replaying a page doesn't duplicate a business action, such as sending an order
  confirmation.
- Verify that your monitoring still captures request charges and failures
  without relying on response hooks.
