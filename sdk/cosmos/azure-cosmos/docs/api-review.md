# Python Cosmos DB SDK - Public API changes for review

This document covers customer-visible API decisions. **v4** is the previous
major release of the Azure Cosmos DB Python SDK. **vNext** is the release
under review.

## Contents

- [Summary for reviewers](#summary-for-reviewers)
- [Rules shared by many APIs](#rules-shared-by-many-apis)
  - [Options a call doesn't support](#unsupported-settings)
  - [Item bodies](#item-bodies)
  - [Raw request and response hooks](#raw-pipeline-hooks-are-removed)
  - [Timeouts](#timeout-settings-are-explicit-about-their-scope)
  - [Hedging: one extra region, one delay](#hedging-uses-one-threshold-not-progressive-threshold-steps)
  - [Response hook](#response-hook-rules)
  - [Custom headers that the SDK also sets](#sdk-set-headers)
  - [Conditions (`If-Match` and `If-None-Match`)](#conditional-requests)
  - [Response headers](#success-responses-expose-selected-headers)
  - [Logging](#logging)
  - [Tracing span names](#request-attempt-spans-retain-customer-tracing-attributes)
  - [Older containers](#older-containers-need-their-existing-partition-key-representation)
- [Client setup and navigation](#client-setup-and-navigation)
  - [`CosmosClient(...)`](#cosmosclient-construction) - Creating a Cosmos client
  - [`CosmosClient.from_connection_string`](#cosmosclientfrom_connection_string) - Connection-string client creation
  - [`CosmosClient.get_database_client`](#cosmosclientget_database_client) - Getting a database client from properties
- [Account and database operations](#account-and-database-operations)
  - [`CosmosClient.create_database`](#cosmosclientcreate_database) - Creating a database
  - [`CosmosClient.create_database_if_not_exists`](#cosmosclientcreate_database_if_not_exists) - Creating a database if it does not exist
  - [`CosmosClient.list_databases`](#cosmosclientlist_databases) - Listing databases
  - [`CosmosClient.query_databases`](#cosmosclientquery_databases) - Querying databases
  - [`CosmosClient.delete_database`](#cosmosclientdelete_database) - Deleting a database
  - [`DatabaseProxy.read`](#databaseproxyread) - Reading database properties
- [Container operations](#container-operations)
  - [`DatabaseProxy.create_container`](#databaseproxycreate_container) - Creating a container
  - [`DatabaseProxy.create_container_if_not_exists`](#databaseproxycreate_container_if_not_exists) - Creating a container if it does not exist
  - [`DatabaseProxy.delete_container`](#databaseproxydelete_container) - Deleting a container
  - [`DatabaseProxy.get_container_client`](#databaseproxyget_container_client) - Using a string container name from properties
  - [`DatabaseProxy.list_containers`](#databaseproxylist_containers) - Listing containers
  - [`DatabaseProxy.query_containers`](#databaseproxyquery_containers) - Querying containers
  - [`DatabaseProxy.replace_container`](#databaseproxyreplace_container) - Replacing container settings
  - [`ContainerProxy.read`](#containerproxyread) - Reading container properties
- [Item operations and queries](#item-operations-and-queries)
  - [`ContainerProxy.create_item`](#containerproxycreate_item) - Creating an item
  - [`ContainerProxy.read_item`](#containerproxyread_item) - Reading an item
  - [`ContainerProxy.read_items`](#containerproxyread_items) - Reading known items
  - [`ContainerProxy.read_all_items`](#containerproxyread_all_items) - Reading every item
  - [`ContainerProxy.query_items`](#containerproxyquery_items) - Query defaults and remaining migration decisions
  - [`ContainerProxy.query_items_change_feed`](#containerproxyquery_items_change_feed) - Polling item changes
  - [`ContainerProxy.upsert_item`](#containerproxyupsert_item) - Creating or replacing an order
  - [`ContainerProxy.replace_item`](#containerproxyreplace_item) - Replacing an existing order
  - [`ContainerProxy.delete_item`](#containerproxydelete_item) - Deleting one order
  - [`ContainerProxy.delete_all_items_by_partition_key`](#containerproxydelete_all_items_by_partition_key) - Deleting all orders for one partition key
  - [`ContainerProxy.patch_item`](#containerproxypatch_item) - Patch compatibility decisions
  - [`ContainerProxy.execute_item_batch`](#containerproxyexecute_item_batch) - Submitting a transactional batch
- [Throughput management](#throughput-management)
  - [`get_throughput` (database and container)](#databaseproxyget_throughput) - Reading database or container capacity
  - [`replace_throughput` (database and container)](#databaseproxyreplace_throughput) - Changing database or container capacity
- [Feed ranges and session consistency](#feed-ranges-and-session-consistency)
  - [`ContainerProxy.read_feed_ranges`](#containerproxyread_feed_ranges) - Discovering ranges for parallel order reads
  - [`ContainerProxy.get_latest_session_token`](#containerproxyget_latest_session_token) - Combining saved session tokens
  - [`ContainerProxy.feed_range_from_partition_key`](#containerproxyfeed_range_from_partition_key) - Getting a feed range for one customer's orders
  - [`ContainerProxy.is_feed_range_subset`](#containerproxyis_feed_range_subset) - Checking which worker owns a key
- [APIs not in this preview](#apis-not-in-this-preview)
  - [`CosmosClient.get_database_account`](#cosmosclientget_database_account) - Removed; use `azure-mgmt-cosmosdb`
  - [`read_offer` (database and container)](#databaseproxyread_offer) - Removed throughput alias
  - [`ContainerProxy.scripts`](#containerproxyscripts) - Removed script navigation
  - [`ContainerProxy.is_system_key`](#containerproxyis_system_key) - Excluding the public system-key property
  - [User and permission APIs removed in vNext](#user-and-permission-apis-removed-in-vnext)
  - [Conflicts](#conflicts)
  - [Script APIs removed in vNext](#script-apis-removed-in-vnext)

## Summary for reviewers

### What this release is

vNext is a **preview** of the next major version of the Azure Cosmos DB
Python SDK, version `5.0.0b1`. It uses the
same `azure-cosmos` package. Customers get the preview only if they ask for
it, with `pip install --pre azure-cosmos` or `azure-cosmos==5.0.0b1`; an
ordinary `pip install -U azure-cosmos` keeps them on v4, which stays the
supported stable release. The API in this preview may still change
before general availability.

The [conflict APIs](#conflicts) (`list_conflicts`, `query_conflicts`,
`get_conflict` and `delete_conflict`) are not in this preview. They are
planned for general availability.

[User and permission APIs](#user-and-permission-apis-removed-in-vnext) and
[stored procedures, triggers and user-defined function management](#script-apis-removed-in-vnext)
are not supported in vNext at this time. Apps that need them should stay on v4.
Queries can still call user-defined functions that already exist on the
container, but the SDK can't create, change or delete them.

### Supported platforms

The preview is published as ready-to-install packages for these machines only:

| Operating system | Processor |
|---|---|
| Windows | x64 and ARM64 |
| Linux with glibc 2.28 or later (for example Ubuntu, Debian or RHEL) | x64 and ARM64 |
| macOS | Apple Silicon (ARM64) |

It needs CPython 3.10 or later; v4 also supports Python 3.9. Intel Macs,
Alpine and other musl-based Linux, PyPy and 32-bit systems are not covered,
and no source package is published, so pip finds no vNext package on those
machines. Customers there should stay on v4. This list applies to the preview
and may change before general availability.

### Breaking changes at a glance

This page lists only changes to `CosmosClient` settings and changes that
affect every API. Changes to a single API, including APIs removed in this
preview, are described in that API's section. Each row links to the full
explanation.

**Settings on `CosmosClient`**

| Change | Who is affected | What to do instead |
|---|---|---|
| Creating the sync client no longer contacts the account, so a wrong key fails at the first operation instead of inside `CosmosClient(...)` | Sync apps that rely on `CosmosClient(...)` to check the key or the account | Expect the error from the first operation. [Details](#cosmosclient-construction) |
| Proxy, certificate and transport options are removed (`proxies`, `connection_verify`, `transport`, and others), and proxies set in the environment are ignored by default | Apps behind a corporate proxy or using a private certificate authority | For a proxy, set `HTTPS_PROXY` and also set `AZURE_COSMOS_CONNECTION_POOL_IS_PROXY_ALLOWED=true` for the whole process, or pass `runtime=CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=True))` to selected clients. Custom certificate and transport settings have no replacement in this preview. [Details](#cosmosclient-construction) |
| General retry options are rejected (`retry_total`, `retry_backoff_max`, `retry_connect`, `retry_read`, `retry_status`, `retry_on_status_codes`, `retry_mode`, `retry_backoff_factor`, `retry_fixed_interval`, `connection_retry_policy`) | Apps that tune or replace retry behavior | Use `retry_throttle_total` and the [throttle retry threshold](#throttle-threshold) for throttling retries only. |
| `connection_timeout` and `request_timeout` are rejected | Apps that limit one connection or one try | Use `timeout` for the whole call, or `ConnectionPoolOptions` on a runtime. [Details](#timeout-settings-are-explicit-about-their-scope) |
| `retry_throttle_backoff_max` is renamed | Apps that set it | Use `throttle_retry_wait_threshold_seconds` with the same value. [Details](#throttle-threshold) |
| `enable_endpoint_discovery` and `multiple_write_locations` are rejected | Apps that turn off region discovery or multi-region writes | Remove them; the SDK picks regions from the account settings. Preferred and excluded regions still work. [Details](#cosmosclient-construction) |
| Resource-token authentication is removed | Apps that give their users limited access with resource tokens | Use account keys or Microsoft Entra credentials. [Details](#cosmosclient-construction) |
| `response_hook` on the client is rejected | Apps that pass `response_hook` to `CosmosClient(...)` | Pass `response_hook` to each operation instead. [Details](#response-hook-rules) |
| `consistency_level` on the client and `consistencyLevel` in a call's `request_options` or `feed_options` are removed | Apps that choose a consistency level | Use `read_consistency_strategy` with `Default`, `Eventual`, `Session`, `LatestCommitted` or `GlobalStrong`. `BoundedStaleness` has no equivalent; `LatestCommitted` is not a substitute. [Details](#read-consistency-strategy) |

**Changes that affect every API**

| Change | Who is affected | What to do instead |
|---|---|---|
| An option a call doesn't support raises `TypeError` naming the option, for any value including `None` and `False`, before any request is sent. v4 accepted many of them and did nothing. Examples: `retry_write` and `connection_timeout` everywhere; `availability_strategy` except on `read_item`, `read_items` and `query_items`; `no_response` except on `create_item`, `upsert_item`, `replace_item` and `patch_item`; `populate_query_metrics` except on `query_items`; `session_token` on database and container calls | Apps that pass options a call ignored, even as `None` | Remove the option. [Details](#options-that-dont-apply) |
| A bad argument raises `TypeError` when its type is wrong and `ValueError` when its value is wrong | Apps that catch one specific exception for bad input | For example, `timeout="5"` raises `TypeError` and `timeout=0` raises `ValueError`. Fix the argument, or catch both. |
| `response_hook` must be a regular function. An `async def` hook, or a value that can't be called, raises `TypeError` before the request. In v4 the request ran and the hook didn't | Async apps with an `async def` hook | Use a regular function. [Details](#response-hook-rules) |
| Raw request and response hooks are removed, on the client and on each call | Apps that inspect or change raw HTTP traffic | Use `response_hook`, tracing or diagnostics. [Details](#raw-pipeline-hooks-are-removed) |
| Headers in `initial_headers` are now sent with the request; v4 never sent them | Apps that pass `initial_headers` | Check that each header is one you want the service to receive. `User-Agent`, `x-ms-version` and other headers the SDK sets keep the SDK's values; `Content-Type` keeps it only on queries and patch. [Details](#sdk-set-headers) |
| An If-Match or If-None-Match condition raises `TypeError` on calls where the service doesn't check it, and when two conditions conflict | Apps that pass a condition the service ignored, for example If-Match on a read | Remove the condition. Conditions keep working where the service checks them. [Details](#conditional-requests) |
| `read_timeout` is removed, on the client and on each call | Apps that limit how long a read waits for data | Use `timeout` for the whole call. [Details](#timeout-settings-are-explicit-about-their-scope) |
| `threshold_steps_ms` in `availability_strategy` is rejected | Apps that set a different delay for each extra region | Use one `threshold_ms` delay. [Details](#hedging-uses-one-threshold-not-progressive-threshold-steps) |
| Response header names are lowercase, `Date`, `Server`, `Content-Type` and some Cosmos DB headers are no longer returned, and a new `x-ms-cosmos-sdk-diagnostics` entry appears | Apps that loop over header names, compare them exactly, or check them against an allowlist | Look headers up by name (lookups ignore case); allow the new entry. [Details](#success-responses-expose-selected-headers) |
| A call on a closed client raises `RuntimeError`, including `is_feed_range_subset`, which only compares two ranges. v4 raised `ValueError` for calls that send a request | Apps that catch `ValueError` around shutdown | Catch `RuntimeError`, or stop using the client before closing it. [Details](#closed-client) |
| Partitionless containers (very old containers created without a partition key) are not supported | Apps using such containers | Stay on v4 for that container, or move its items to a container with a partition key. [Details](#older-containers-need-their-existing-partition-key-representation) |

### Decisions requested

1. **Keep rejecting `retry_connect` and `retry_read`?** Recommendation: yes. [Details](#cosmosclient-construction)
2. **Keep rejecting custom retry policies?** Recommendation: yes. [Details](#cosmosclient-construction)
3. **Keep accepting If-Match on `upsert_item`?** The service checks it only when the item already exists; for a new item, the upsert creates it even with a stale ETag. Recommendation: keep it, as in v4, and document the limit. [Details](#conditional-requests)
4. **Apply one rule to every API: an option that doesn't apply to a call raises `TypeError` for any value, including `None` and `False`?** Recommendation: yes. [Details](#options-that-dont-apply)
5. **Reject `populate_query_metrics` on sync `upsert_item`, `replace_item` and `delete_item`, where v4 sync warned and ignored it?** Recommendation: yes, under rule 4. vNext also rejects it on `create_item` and `read_item`, where v4 sync accepted it too. [Details](#populate-query-metrics-on-writes)
6. **Reject unknown keyword names in `CosmosClient`?** Recommendation: yes. Both vNext clients now raise `TypeError` at construction. [Details](#cosmosclient-construction)

Decisions about a single API are marked in that API's section.

<a id="shared-customer-visible-changes"></a>

## Rules shared by many APIs

API sections don't repeat these rules; each lists only what is specific to
that API. Every rule applies to both the sync and async clients. The examples use the shop's
`orders` container.

<a id="unsupported-settings"></a>
<a id="options-that-dont-apply"></a>

### Options a call doesn't support

The customer app passes options to tell the SDK how to run a call. If vNext
can't do what an option asks on that call, the call raises `TypeError` naming
the option. This applies:

- to any value, including `None` and `False`;
- to the option given directly or inside `request_options` or `feed_options`;
- before any request is sent. Listings and queries raise when they are
  called, before the first page.

| What changed | Why |
|---|---|
| Options that v4 accepted and did nothing with now raise `TypeError`, even as `None` | If the app passes `no_response=True` to `delete_item`, it expects that option to do something. If the SDK did nothing with it, the app would believe the option was in effect when it wasn't. Raising at the call shows the mismatch once, when the app is upgraded |
| Removed options raise on every call, even as `None` | vNext has no way to do what they asked |

Before removing an option, check that the app doesn't need what it did. If it
does, the app can't move to vNext until a replacement exists.

<a id="options-removed-from-every-call"></a>

**Removed from every call.** These raise `TypeError` on every API, on both
clients. v4 accepted them per call.

| Option | What to use instead |
|---|---|
| `retry_total`, `retry_connect`, `retry_read`, `retry_status`, `retry_backoff_factor`, `retry_backoff_max`, `retry_on_methods`, `retry_on_status_codes`, `retry_mode`, `retry_fixed_interval` | Only throttling retries can be tuned, on the client: `retry_throttle_total` and the [throttle retry threshold](#throttle-threshold) |
| `retry_write` | Nothing. The Rust driver retries writes on its own, even a create that may already have reached the service backend, and relies on the service backend's conflict checks to keep the stored data correct |
| `connection_timeout`, `read_timeout` | `timeout` for the whole call, or `ConnectionPoolOptions` on a runtime. See [timeouts](#timeout-settings-are-explicit-about-their-scope) |
| `proxies` | A proxy for the whole process or runtime. See [`CosmosClient(...)`](#cosmosclient-construction) |
| `stream` | Nothing. The SDK always returns the parsed result |
| `raw_request_hook`, `raw_response_hook` | `response_hook`, tracing or diagnostics. See [raw hooks](#raw-pipeline-hooks-are-removed) |
| `network_span_namer` | Nothing. See [tracing span names](#request-attempt-spans-retain-customer-tracing-attributes) |
| `pre_trigger_include`, `post_trigger_include` | Nothing. See [script APIs](#script-apis-removed-in-vnext) |
| `consistency_level`, `consistencyLevel` in `request_options` or `feed_options`, and an `x-ms-consistency-level` header in `initial_headers`. On a read, v4 used them for that call | On a read, `read_consistency_strategy`; an unknown value raises `ValueError`. A consistency level doesn't map one-to-one to a read strategy, so vNext takes the strategy directly. A write, a batch or a throughput call has no read consistency to choose, and rejects `read_consistency_strategy` too. See [read strategy](#read-consistency-strategy) |
| `resource_token_expiry_seconds` | Nothing. See [users and permissions](#user-and-permission-apis-removed-in-vnext) |

<a id="options-only-some-calls-accept"></a>

**Options only some calls accept.** "Yes" means the call accepts the option.
Every other cell raises `TypeError`, on both clients.

| API | `availability_strategy` | `no_response` | `populate_query_metrics` | `session_token` | `max_item_count` |
|---|---|---|---|---|---|
| `list_databases`, `query_databases`, `list_containers`, `query_containers` | | | | | Yes |
| Other database and container calls, and throughput calls | | | | | |
| `create_item`, `upsert_item`, `replace_item`, `patch_item` | | Yes | | Yes | |
| `read_item` | Yes | | | Yes | |
| `read_items` | Yes | | | Yes | Yes |
| `query_items` | Yes | | Yes | Yes | Yes |
| `read_all_items`, `query_items_change_feed` | | | | Yes | Yes |
| `delete_item`, `delete_all_items_by_partition_key`, `execute_item_batch` | | | | Yes | |

| Option | Why only these calls accept it |
|---|---|
| `availability_strategy` | The Rust driver hedges only item reads and queries within one partition key value. It never hedges a write, a change-feed page or a throughput call. See [hedging](#hedging-uses-one-threshold-not-progressive-threshold-steps) |
| `no_response` | Only an item write returns a body that the app may want to skip |
| `populate_query_metrics` | Only a query has query metrics. See [below](#removed-session-and-metrics) |
| `session_token` | A session token tracks writes to the items in one container. See [below](#removed-session-and-metrics) |
| `max_item_count` | It sets a page size, and only these calls return pages |

v4 accepted `retry_write`, `availability_strategy` and `no_response` with any
value on every API we checked, except the database and container
`get_throughput` and `replace_throughput`, which raised `TypeError` for all
three.

<a id="keyword-only-options"></a>

**Options are passed by name.** Only the main arguments, such as `body`,
`item` and `partition_key`, can be passed by position. The one exception is the
sync `query_items`, which keeps v4's order. v4 sync also took options by
position on most calls, for example `create_item(body, populate_query_metrics,
pre_trigger_include, post_trigger_include, indexing_directive)`, so
`orders.create_item(order, 1)` asked for query metrics; it didn't set
`indexing_directive`. Such calls now raise `TypeError`. v4 async already
required names.

<a id="removed-session-and-metrics"></a>

#### `session_token` and `populate_query_metrics`

A session token tracks writes to the items in one container. Item calls still
accept `session_token`. The database and container calls whose sections link
here reject it, as `session_token` or as `sessionToken` in `request_options`.
v4 accepted it.

`populate_query_metrics` asks the service backend for a query's cost
breakdown. Only `query_items` keeps it. Every other call rejects it, as
`populate_query_metrics` or as `populateQueryMetrics` in `request_options`,
including `query_databases`, `query_containers`, `read_all_items` and the
change feed.

<a id="populate-query-metrics-on-writes"></a>

| API | v4 sync | v4 async | vNext, both clients |
|---|---|---|---|
| `create_item`, `read_item`, `upsert_item`, `replace_item`, `delete_item` | Accepted, warned and did nothing | `TypeError` | `TypeError` |
| `patch_item`, `execute_item_batch` | `TypeError` | `TypeError` | `TypeError` |
| `query_databases`, `query_containers`, `read_all_items` | Accepted. `query_databases` warned that it doesn't apply | Not checked | `TypeError` |
| `query_items_change_feed` | `TypeError` from the HTTP layer | Not checked | `TypeError` |

In v4 sync it was also the first optional positional argument on all five item
calls in the first row, so `orders.upsert_item(order, False)` passed
`populate_query_metrics=False`. That call now raises `TypeError`; remove the
argument. Because v4 sync warned instead of failing, the board is asked to
approve this break: see [Decisions requested](#decisions-requested), item 5.

<a id="item-bodies"></a>

### Item bodies

| What changed | Why |
|---|---|
| A `NaN` or infinity value raises `ValueError` before the item is sent: in the body of `create_item`, `upsert_item` or `replace_item`, in a `patch_item` value, or in an `execute_item_batch` entry. v4 sent it, and the service backend returned 400 | JSON has no such numbers. Code that catches `CosmosHttpResponseError` for this case must catch `ValueError` |
| `create_item` and `upsert_item` raise `ValueError` before the item is sent when the body has no `id` or an empty one. `create_item` with `enable_automatic_id_generation=True` creates an id instead. v4 sent the request, and the service backend returned 400 | Same reason |
| A body of the wrong type raises `TypeError` before anything is sent. `create_item` and `upsert_item` accept only a mapping. `replace_item` also accepts the item already encoded as JSON text in `str`, `bytes` or `bytearray`; text that isn't a JSON object raises `ValueError`. In `execute_item_batch`, a `create`, `upsert` or `replace` entry needs a mapping, and the error names the entry's index. v4 raised `AttributeError` for a list or string body on all three writes, including JSON text given to `replace_item`. For `None`, v4 raised `ValueError` ("document is None.") in `create_item` and `upsert_item`, and `AttributeError` in `replace_item`. v4 sent a batch entry with a list or string body, and the service backend rejected the whole batch (400) | The same mistake raises the same error on every write. Code that catches `ValueError` for a `None` body must catch `TypeError` |

<a id="raw-pipeline-hooks-are-removed"></a>

### Raw request and response hooks

In v4, `raw_request_hook` and `raw_response_hook` let the customer app see or
change each HTTP request and response.

| What changed | Why |
|---|---|
| Both raise `TypeError` on the constructor, `from_connection_string` and every call, even as `None` | The Rust driver builds and sends each HTTP request, and offers no way to see or change a request or response along the way. So vNext has nothing to pass to the hook |

To read a response, use the result, its response headers or
[`response_hook`](#response-hook-rules). To investigate requests, use tracing
or diagnostics.

<a id="timeout-settings-are-explicit-about-their-scope"></a>
<a id="per-call-connection-timeout"></a>
<a id="create-item-operation-timeout"></a>
<a id="database-create-operation-timeout"></a>

### Timeouts

The shop's checkout page waits at most 10 seconds for an order to be saved.
`timeout` sets that limit for the whole call, in seconds, including retries.
Set it on the client as a default, or on one call. `None` uses the client's
default.

```python
client = CosmosClient(url, credential=key, timeout=10)
orders = client.get_database_client("shop").get_container_client("orders")
orders.create_item(order, timeout=5)  # This call gets 5 seconds.
```

Limits on a single connection or a single try are set once per runtime, in
`ConnectionPoolOptions`:

```python
runtime = CosmosRuntime.create(
    connection_pool=ConnectionPoolOptions(
        connection_timeout=3,          # opening a new connection
        data_http_request_timeout=4,   # one try of an item read, write or query page
    ),
)
client = CosmosClient(url, credential=key, runtime=runtime, timeout=10)
```

`metadata_http_request_timeout` limits one try of a request about the account,
a database, a container or throughput.

| What changed | Why |
|---|---|
| `timeout` below 1 second raises `ValueError`. v4 accepted `0.5` | The Rust driver raises any shorter timeout to 1 second. vNext raises an error instead of quietly giving the call longer than the app asked for |
| `timeout=True` or `timeout=False` raises `TypeError`. v4 accepted `True`, and treated `False` as zero, so the call failed at once with `CosmosClientTimeoutError` | A timeout is a number of seconds |
| When one call sends more than one request, `timeout` covers all of them together. Examples: `create_container_if_not_exists` (read, create, any reread) and `create_container` with a global secondary index (GSI) whose source container is given by id (source read, create). A timeout doesn't undo a create the service already received: the container may exist. Calling `create_container_if_not_exists` again returns it | v4 gave the get-or-create read and create their own `timeout` each, and didn't apply it to the GSI source read at all. A v4 call could take longer than asked, and could succeed where vNext now times out |
| Per-call `connection_timeout` raises `TypeError`, even as `None` | The Rust driver sets it once for every connection a runtime opens |
| `read_timeout` raises `TypeError` on the constructor, `from_connection_string` and every call, even as `None` | v4's `read_timeout` limited how long one read waited for data. vNext has no setting for that wait. Use `data_http_request_timeout` for one try, or `timeout` for the whole call |

For paged listings, see [what each fetch includes](#database-list-page-timeout).

<a id="hedging-uses-one-threshold-not-progressive-threshold-steps"></a>

### Hedging: one extra region, one delay

The shop's account has more than one region. If reading an order from the
nearest region is slow, `availability_strategy={"threshold_ms": 100}` lets the
SDK send the same read to a second region after 100 milliseconds and use
whichever answer arrives first. This is called hedging. The Rust driver hedges
only when at least two regions can serve the read.

`read_item`, `read_items` and `query_items` all accept `availability_strategy`,
but only some reads send the extra request:

| Read | Extra request to a second region? |
|---|---|
| `read_item` | Yes |
| `query_items` with `partition_key="customer-42"` | Yes |
| `read_items`, for a partition range holding one of the requested orders | Yes |
| `query_items` across all customers | No |
| `read_items`, for a partition range holding two or more of the requested orders, even for one customer | No. The driver reads them with one query, and it never hedges a query that spans more than one customer's partition key value |

| What changed | Why |
|---|---|
| `threshold_steps_ms` raises `TypeError` on the constructor, `from_connection_string` and every call, including inside `request_options`. In v4 it was the extra wait before trying each further region: the third, the fourth, and so on | The Rust driver sends at most one extra request, to one other region. There is no third region to wait for |

<a id="create-item-callback-validation"></a>
<a id="response-hook-rules"></a>

### Response hook

`response_hook` lets the customer app see each response, for example to log
the request charge of every order write. It must be a regular function, on
both the sync and async clients. An `async def` hook, or a value that can't be
called (such as a string), raises `TypeError` before the SDK sends the request.

`response_hook` is passed to each operation, not to `CosmosClient(...)`.
Passing it to the client raises `TypeError`, even as `None`. v4 accepted it
there but called it only once, while the client was being set up.

A regular function such as `lambda h, b: log_charge(h, b)` is different: if it
returns a coroutine, the SDK raises `TypeError` after receiving the response.
A successful write is not rolled back. Don't retry a write solely because its
response hook failed.

Each API section says what the hook receives.

Where v4 passed `None` as the result, vNext passes an empty `dict` or
`CosmosDict`: after an item write with `no_response=True`, and after a read
of an unchanged item (304). Check `if not result` instead of
`if result is None`.

<a id="sdk-set-headers"></a>

### Custom headers that the SDK also sets

`initial_headers` can include headers that the SDK also sets, in any
capitalization. The call does not fail, and the header is passed on with the
request. If the same header is given more than once in different
capitalization, the last one is used. Which value is sent depends on the header:

| Header | Value sent |
|---|---|
| `Accept`, `Cache-Control`, `User-Agent`, `x-ms-version` | Always the SDK's value. |
| `Authorization`, `x-ms-date` | Always the SDK's value. The SDK sets them when it signs the request. |
| `Content-Type` | The SDK's value for queries and patch. For other calls, the app's value. |

For example, `initial_headers={"x-ms-version": "2018-12-31"}` still sends the
SDK's version. `initial_headers={"Content-Type": "application/query+json"}` on
`create_item` is sent, and the service rejects the write because it reads the
body as a query. Other values, such as `text/plain`, `application/xml` or an
invalid value, had no visible effect on a live account: the write succeeded
and the item read back as JSON. To add an application label to `User-Agent`,
set `user_agent_suffix` on the client.

The table applies to item calls, listings, queries and the change feed, on
both clients.

**Named options win over the same header.** When a named option and the
header it controls are both set, the named option's value is used, whichever
comes first. A named option set to `None` counts as not set, so the header is
used. For example, `max_item_count=2` with
`initial_headers={"x-ms-max-item-count": "5"}` returns pages of 2 items. A unit
test checks this for every named option that has a header.

**Session token.** On item calls, an `x-ms-session-token` header in
`initial_headers` is used like `session_token`; if both are set,
`session_token` wins. On `DatabaseProxy.read` the header had no visible
effect. Database and container calls still reject the `session_token`
keyword.

In v4, `initial_headers` was not sent at all, so these headers also kept the
SDK's values. Other custom headers in `initial_headers` are now sent.

<a id="conditional-requests"></a>

### Conditions (`If-Match` and `If-None-Match`)

A condition asks the service to run a call only if the resource's ETag
matches (If-Match) or no longer matches (If-None-Match) a given value. The
rule is: if vNext accepts a condition, the service checks it; for `upsert_item`,
only when the item already exists. Anywhere else, the condition raises
`TypeError` before any request is sent, instead of being silently ignored.

| Call | If-Match | If-None-Match |
|---|---|---|
| `DatabaseProxy.read`, `ContainerProxy.read`, `read_item` | `TypeError` | Accepted. An unchanged resource returns an empty result |
| `replace_item`, `upsert_item`, `patch_item`, `delete_item`, `replace_container`, `delete_container`, `delete_database` | Accepted. A changed resource raises `CosmosAccessConditionFailedError` | `TypeError` |
| Every other call, including creates, `create_*_if_not_exists`, listings, queries, `read_items`, `read_all_items`, the change feed, `execute_item_batch`, `delete_all_items_by_partition_key` and throughput calls | `TypeError` | `TypeError` |

**How each call was classified.** A condition is marked accepted only when a
live test showed both outcomes: the call runs when the condition holds, and
fails with 412 (or returns an empty 304 result on a read) when it does not.
The full table was checked on a live account with the sync client and
spot-checked with the async client. The emulator gave the same results.
Conditions are rejected for one of two reasons:

- The service ignored them. For example, a read with a stale If-Match still
  returned the resource, and a write with If-None-Match and the current ETag
  still ran. `replace_container` with If-None-Match and the current ETag
  still replaced the container when the request changed a setting, such as
  `default_ttl`. It answered 304 only when nothing changed.
- They cannot give the promised result. `create_container_if_not_exists` and
  `create_database_if_not_exists` make two requests, so a condition would
  apply to only one of them. The change feed resumes from `continuation`
  instead.

**Upsert.** If-Match on `upsert_item` is checked only when an item with that
ID exists. If none exists, the upsert creates the item even when the ETag is
stale or is `*` (`MatchConditions.IfPresent`).

**Ways to give a condition.** Every form below is checked, on both clients:

- `etag` with `match_condition`
- the `if_match` or `if_none_match` keyword
- `access_condition`, or `accessCondition` in `request_options` or `feed_options`
- an `If-Match` or `If-None-Match` header in `initial_headers`, or in the
  `initialHeaders` of `request_options` or `feed_options`, in any capitalization
- an `If-Match` or `If-None-Match` key in `request_options` or `feed_options`

The same condition given more than once is accepted when every copy has the
same value. Different values, or If-Match together with If-None-Match, raise
`TypeError`. An empty value, such as `if_match=""`, raises `ValueError`
before sending. The value that is checked is the value the request uses,
whichever form it came from, so other headers or options cannot remove it. A condition keyword (`etag`, `match_condition`, `if_match`,
`if_none_match` or `access_condition`) set to `None` counts as not set, on
every call. Inside `request_options` or `feed_options`, an `accessCondition`
key follows the rule for other keys there: a call that does not support it
raises `TypeError`, even for `None`. An incomplete condition keeps its own error on calls that accept a condition:
for example, `etag` without `match_condition` raises `ValueError` on
`read_item`. On calls that accept no condition, such as the creates, `etag`
alone raises `TypeError` like any other condition. Calls that return an iterator,
such as `query_items_change_feed`, raise when they are called, before the first
request.

**Batches.** These rules cover the arguments of the `execute_item_batch` call
itself. A condition on one entry of the batch is a separate setting, given as
`if_match_etag` in the entry's options. It is accepted on `upsert`, `replace`,
`patch` and `delete` entries; anywhere else it raises `TypeError`. See
[batches](#containerproxyexecute_item_batch).

**Changes from v4**

| What changed | Why |
|---|---|
| A condition on a call in the `TypeError` cells raises. v4 accepted it, and the service ignored it | A condition that is silently ignored looks like a check but isn't one |
| `etag` or `match_condition` on `execute_item_batch` or `delete_all_items_by_partition_key` raises `TypeError`. In v4, either one alone raised `ValueError`; together, v4 warned that they were ignored, and a batch with an outdated ETag still ran | Same reason. For a batch, put the condition on each entry |
| `create_container(match_condition=MatchConditions.IfMissing)` raises `TypeError` before sending. v4 sent it; the container was created, but the call then failed with `KeyError` because the response had no body | The service does not check conditions on a create |
| A condition in `initial_headers` is honored where the call accepts conditions. v4 did not send `initial_headers` | Every form of a condition follows the same rule |
| An empty condition, such as `if_match=""`, raises `ValueError` before sending. v4 sent the call without the condition | A call the app meant to protect must not run unprotected |
| A condition in `feed_options` is used even when `request_options` is also given. v4 ignored `feed_options` then, and a delete with an outdated ETag removed the item | Same reason |
| Conflicting conditions raise `TypeError`. In v4, one value replaced the other without an error | The call cannot tell which condition the app meant |

<a id="success-responses-expose-selected-headers"></a>

### Response headers

The customer app reads response headers with `get_response_headers()` or in
`response_hook`, for example to record `x-ms-request-charge` for each order.
Lookups ignore case in both versions, so
`headers.get("x-ms-global-Committed-lsn")` still works.

| What changed | Why |
|---|---|
| Header names are lowercase. For example, v4's `x-ms-global-Committed-lsn` is now `x-ms-global-committed-lsn`. Only apps that loop over the names, or compare them exactly, see a difference | The Rust driver reads the Cosmos DB headers into named fields. vNext rebuilds the headers from those fields, not from the HTTP response |
| Headers the driver doesn't keep are no longer returned: `Date`, `Server`, `Content-Type`, `Content-Length`, and some Cosmos DB headers such as `x-ms-gatewayversion` and `x-ms-serviceversion`. Item reads now also return `x-ms-cosmos-conflict-resolved-timestamp` | Same reason: vNext returns only the headers the driver reads into its named fields |
| A new entry, `x-ms-cosmos-sdk-diagnostics`, holds a short summary of the call: how long it took, how many requests were sent and their cost. The SDK adds it; the service backend did not send it | It lets the app see what one call cost without turning on tracing. Treat it as text to read, not a format to parse. Apps that check headers against an allowlist must allow it |

Checked on a live account for item reads, item writes, query pages and
database reads.

### Logging

| What changed | Why |
|---|---|
| With `enable_diagnostics_logging=True`, the SDK logs one INFO record per call, or per page for listings and queries. A call that fails with an error from the service backend is logged too. The record holds the same summary as `x-ms-cosmos-sdk-diagnostics`, in its `diagnostics` field. With `logging_enable=True` alone, the same record is logged at DEBUG. The logger is the client's `logger`, or `azure.cosmos.diagnostics` if none is given. v4 logged the client settings, each HTTP request's URL, method and headers, and each response's status and headers | The Rust driver sends the HTTP requests and doesn't hand them to vNext, so vNext has no HTTP request or response to log. It logs the summary of the call instead |

<a id="request-attempt-spans-retain-customer-tracing-attributes"></a>

### Tracing span names

| What changed | Why |
|---|---|
| `network_span_namer` raises `TypeError` on every call, even as `None`. v4 accepted it per call. On the v4 constructor it already failed, with a `TypeError` from the HTTP layer. Spans for each request keep the name `cosmosdb.request` | v4 called it with the full HTTP request. The Rust driver sends the request, so the SDK has none to pass |

<a id="older-containers-need-their-existing-partition-key-representation"></a>

### Older containers

vNext doesn't support partitionless containers: very old containers created
without a partition key, which the service backend marks with
`systemKey: true`. On such a container, `partition_key=NonePartitionKeyValue`
raises `ValueError` naming partitionless containers. Changing SDKs doesn't
migrate data: stay on v4 for that container, or move its items to a new
container with a partition key.

On an ordinary container, `NonePartitionKeyValue` still reads an item that has
no partition-key field, as in v4. For example, an order without
`tenant` in a `/tenant` container.

## Client setup and navigation

<a id="cosmosclient-construction"></a>

### `CosmosClient(...)`

The shop app creates one client when it starts and uses it for every order
request:

```python
client = CosmosClient(
    "https://shop.documents.azure.com",
    credential=key,
    preferred_locations=["East US"],
    read_consistency_strategy="Session",
)
orders = client.get_database_client("sales").get_container_client("orders")
```

The sync client (`azure.cosmos`) and the async client (`azure.cosmos.aio`)
take the same arguments:

```python
CosmosClient(url, credential, *, read_consistency_strategy=None, availability_strategy=False, runtime=None, **kwargs)
```

The credential is an account key, `{"masterKey": key}`, or a Microsoft Entra
token credential (an async one for the async client). Creating the client
doesn't contact the account, and neither does entering `with client:`;
`async with client:` does. The rules below also apply to
[`from_connection_string`](#cosmosclientfrom_connection_string).

| What changed | Why |
|---|---|
| Creating the sync client no longer contacts the account. In v4 it did, so a wrong key raised 401 and a short `timeout` could expire inside `CosmosClient(...)`. Both now happen at the first operation. The async client didn't contact the account in either version | The sync client now behaves like the async client |
| Credential mistakes are caught before any request. A blank key raises `ValueError`; a number or a non-string `masterKey` raises `TypeError`; an async credential on the sync client raises `TypeError`. v4 got 401 from the service backend for a blank key and raised `AttributeError` for an async credential | The error names the mistake |
| Resource tokens are not supported. A credential with `resourceTokens` or `permissionFeed`, or a list of permissions, raises `ValueError`, even alongside `masterKey` | The Rust driver signs requests only with account keys and Entra tokens. Entra roles are not the same as resource permissions, so switching credentials doesn't keep a resource-token app's per-user access rules |
| General retry settings raise `TypeError`, even as `None` or `0`: `retry_total`, `retry_backoff_max`, `retry_connect`, `retry_read`, `retry_status`, `retry_on_status_codes`, `retry_mode`, `retry_backoff_factor`, `retry_fixed_interval` and `connection_retry_policy`. So does setting `ConnectionRetryConfiguration` or a fixed retry interval on a `ConnectionPolicy` | In v4, `retry_total` and `retry_backoff_max` changed both throttle retries and connection retries. vNext lets the app tune only [throttle retries](#throttle-threshold); the SDK decides the rest. Leaving these out uses the SDK's retries; it doesn't turn retries off. See decisions 1 and 2 below |
| `retry_throttle_backoff_max` is renamed `throttle_retry_wait_threshold_seconds`. The old name raises `TypeError` naming the new one, even as `None` or alongside the new name. There is no alias | The new name gives the unit and says it's a threshold, not a hard limit |
| `proxies`, `proxy_config`, `connection_verify`, `ssl_config`, `connection_cert` and `transport` raise `TypeError`, even as `None`. So do `ProxyConfiguration`, `SSLConfiguration` and `DisableSSLVerification` on a `ConnectionPolicy`. The `ProxyConfiguration` and `SSLConfiguration` classes are gone | The Rust driver makes its own connections. This preview has no way to give it a custom certificate or transport |
| Proxies set in the environment, such as `HTTPS_PROXY`, are ignored by default; v4 used them. To use one for every client in the process, also set `AZURE_COSMOS_CONNECTION_POOL_IS_PROXY_ALLOWED=true`. For selected clients, pass `runtime=CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=True))` | The Rust driver turns proxies off unless allowed, because Azure Cosmos DB guarantees no end-to-end SLA through a proxy |
| `enable_endpoint_discovery` and `multiple_write_locations` raise `TypeError` for any value, as do `EnableEndpointDiscovery` and `UseMultipleWriteLocations` on a `ConnectionPolicy` | The SDK picks regions from the account settings. `preferred_locations` and `excluded_locations` still work |
| `connection_timeout`, `request_timeout` and `read_timeout` raise `TypeError`, as does a `ConnectionPolicy.RequestTimeout` other than the default. `timeout` must be at least 1 second | One `timeout` covers the whole call; limits on one connection or one try belong to the runtime. See [timeouts](#timeout-settings-are-explicit-about-their-scope) |
| `consistency_level` raises `TypeError`, even as `None` | Use [`read_consistency_strategy`](#read-consistency-strategy) |
| `raw_request_hook`, `raw_response_hook`, `user_agent`, `user_agent_overwrite`, `network_span_namer`, `retry_write` and `threshold_steps_ms` raise `TypeError`, even as `None`. So does `availability_strategy_executor` on both clients | See [unsupported settings](#unsupported-settings) |
| A bad `user_agent_suffix`, longer than 25 characters or containing anything other than ASCII letters, digits, `-`, `_`, `.` or `~`, raises `ValueError` during construction. v4 accepted it | The suffix is added to every request's User-Agent, so it is checked once, up front |
| A client-level `priority` is checked the same way as a per-call one: a bad value such as `"Medium"` raises `ValueError` during construction. v4 sent it, and the service backend returned 400 on every request. `"high"` or `"LOW"` is accepted and sent as `"High"` or `"Low"` | The mistake shows up where it was made |
| `response_hook` raises `TypeError`, even as `None`. v4 accepted it but called it only once, while the client was being set up, and never for operations | A hook that is accepted but never called gives the app no headers and no error. Pass `response_hook` to each operation instead. See [response hook](#response-hook-rules) |
| Both clients raise `TypeError` for an unknown keyword before contacting the account. v4 sync raised `TypeError` while contacting the account; v4 async accepted unknown names | A typo such as `preferred_location` instead of `preferred_locations` no longer leaves the setting unset without telling the app |
| New settings: `read_consistency_strategy`, `throttle_retry_wait_threshold_seconds`, `runtime` (connection settings that several clients can share), `utf8_decoding_mode` (`"Strict"` rejects invalid UTF-8 in responses, `"Lossy"` replaces it) and `tracing_attributes` (labels added to each request's tracing span). v4 sync raised `TypeError` for them | |

<a id="read-consistency-strategy"></a>

**Choosing how reads see recent writes.** With
`read_consistency_strategy="Session"` on the client, the shop's reads of
`order-42` use Session unless a read passes another value. `"Default"` on one
read uses the account's default for that read only. Leaving it out, or passing
`None`, on both the client and the read also uses the account default.

The names are `Default`, `Eventual`, `Session`, `LatestCommitted` and
`GlobalStrong`. Another name raises `ValueError`; a value that isn't a string
or `None` raises `TypeError`; a write given a strategy raises `TypeError`.
`GlobalStrong` works only on an account whose default consistency is Strong.
On any other account, every read, including `list_databases`, fails with 400
before the read is sent. There is no `BoundedStaleness`, and `LatestCommitted`
is not a substitute: reading the latest data committed in one region doesn't
limit how far that region lags another.

<a id="the-throttle-retry-threshold-is-not-a-hard-limit"></a>
<a id="throttle-threshold"></a>

**Throttle retries.** When the service backend answers 429 (too many requests),
the SDK waits and tries again:

```python
client = CosmosClient(url, credential=key, retry_throttle_total=3, throttle_retry_wait_threshold_seconds=1)
```

A throttled read of `order-42` is retried up to 3 times. Once the SDK has
spent 1 second waiting between those retries, it stops, except that it can
still make one final retry if it has retries left. So the threshold is not a
hard limit; use `timeout` to cap the whole call.

| Setting | Accepted values |
|---|---|
| `retry_throttle_total` | An integer from 0 to `2**32 - 1` |
| `throttle_retry_wait_threshold_seconds` | Seconds, 0 or more and below `2**64` |
| `timeout` | Seconds, 1 or more and below `2**64` |

All three accept `None`. A value of the wrong type, including `True`, raises
`TypeError`; a value out of range or not finite raises `ValueError`.

**Decision 1: keep rejecting `retry_connect` and `retry_read`?** An app that
passes `retry_connect=0` wants no retry after a failed connection. The SDK has
no such control, so accepting the value would promise something it can't do.
Recommendation: keep rejecting them. The alternative is to add separate
connection and read retry limits.

**Decision 2: keep rejecting custom retry policies?** vNext never runs an
app's `connection_retry_policy`, so accepting one would ignore it silently.
Recommendation: keep rejecting it. The alternative is to bring back support
for running the app's policy. Until then, an app that needs its own retry
decisions can't migrate by just removing the policy.

<a id="closed-client"></a>

**After `close()`.** The shop app closes its client at shutdown, but a
background job still holds the `orders` container and calls `read_item`. Every
call that uses the client raises `RuntimeError`: "CosmosClient is closed.
Create a new client to send requests." This holds for sync and async clients,
including `is_feed_range_subset`, which only compares two ranges, and
`feed_range_from_partition_key` when the container's details are already
loaded. A request already in progress when the client closes
still finishes.

| What changed | Why |
|---|---|
| v4 raised `ValueError` ("HTTP transport has already been closed") for calls that send a request. It still answered `is_feed_range_subset`, and `feed_range_from_partition_key` when it had already read the container's details. vNext raises `RuntimeError` for all of them | Using a closed client is a mistake in the app's state, not a bad argument, so every call fails the same way |
| `get_latest_session_token` still answers after `close()`, as in v4 | It only combines the tokens the app passes in and doesn't use the client |

<a id="connection-string-client-creation"></a>
<a id="cosmosclientfrom_connection_string"></a>

### `CosmosClient.from_connection_string`

A connection string is one piece of text that holds both the account address
and the account key. This method creates a client from it.

**What changed**

In v4, both the sync and async methods also accepted a separate `credential`.
The two clients did different things with it: given a connection string with
key A and `credential=key_B`, the sync client signed in with key B and the async
client signed in with key A. The same code could use a different key depending
on which client ran it.

vNext removes the separate `credential` from both methods. The connection string
is now the only source of the key, so both clients always behave the same way.
Passing `credential` raises `TypeError`, even when it is `None`.

To sign in with a different key or with Microsoft Entra ID, use the
constructor instead:

```python
# Key comes from the connection string.
client = CosmosClient.from_connection_string(connection_string)

# Key or Entra credential supplied separately.
client = CosmosClient(endpoint, credential=credential)
```

**Other changes on both clients**

| Customer code | vNext result |
|---|---|
| Passes a setting by position, such as `from_connection_string(conn_str, None, "Session")` | `TypeError`. Only the connection string may be passed by position; name every other setting. |
| Passes `consistency_level` | `TypeError`. See the [consistency setting rename](#read-consistency-strategy). |
| Connection string is missing the endpoint or key, or the key is empty | `ValueError` that names the missing setting. Previously this failed late or with an unclear error, and differently on each client. |
| Connection string is not text, or a part is not `name=value` | `TypeError` or `ValueError` with a plain message, instead of an internal Python error. |

**Signature (same on both clients)**

```python
@classmethod
def from_connection_string(
    cls,
    conn_str: str,
    *,
    read_consistency_strategy: Optional[str] = None,
    **kwargs: Any
) -> "CosmosClient":
    ...
```

<a id="database-client-from-properties"></a>
<a id="cosmosclientget_database_client"></a>

### `CosmosClient.get_database_client`

This method returns a `DatabaseProxy`: a local object that stands for one
database in the account, for example `client.get_database_client("sales")`.
It does not create the database or contact the service; that happens on the
first call that uses the proxy, such as `database.read()`. The app can pass
the database name, the database's properties (a dictionary with an `id`), or
an existing `DatabaseProxy`.

**What changed**

In v4, the sync and async clients gave different results for the same
properties when the `id` was not text:

```python
database = client.get_database_client({"id": 123})
```

| Client | v4 `database.id` | vNext `database.id` |
|---|---|---|
| Sync | `123` (number) | `"123"` (text) |
| Async | `"123"` (text) | `"123"` (text) |

vNext always stores the ID as text, so both clients return the same value. Sync
code that compares `database.id` with a number must compare with text instead.
The database that is selected does not change. Apps that pass `"sales"` or
`{"id": "sales"}` are not affected.

Passing a value that is not a name, properties, or `DatabaseProxy`, such as
`5` or `None`, still raises `TypeError`. The message now lists what is accepted
instead of showing an internal Python error. Properties without an `id` still
raise `KeyError`.

**Signature (same on both clients)**

```python
def get_database_client(
    self,
    database: Union[str, DatabaseProxy, Mapping[str, Any]]
) -> DatabaseProxy:
    ...
```

## Account and database operations

<a id="cosmosclientcreate_database"></a>

### `CosmosClient.create_database`

Creates a database and returns a `DatabaseProxy`, a local object for working
with that database. If the database already exists, the call raises
`CosmosResourceExistsError`, as before.

**Arguments**

| What changed | Why |
|---|---|
| Only `id` can be passed by position | v4 sync and v4 async had different rules; now they match |
| `etag` and `match_condition` raise `TypeError` | v4 sent them as `If-Match` / `If-None-Match` headers, but the service ignores them on a create: a wrong `etag` still created the database, and an existing database still returned 409 Conflict. The condition looked like a check but wasn't one |
| Unknown names, such as `retry_writes`, raise a `TypeError` that names the argument | v4 also failed, but with an HTTP-library error that didn't name the Cosmos method |
| `If-Match`, `If-None-Match` and `Prefer` headers raise `TypeError` | v4 accepted them but never sent them |

See [session-token and query-metrics options](#removed-session-and-metrics).

```python
# v4 sync allowed this.
client.create_database("sales", None, 4000)

# vNext, both clients.
client.create_database("sales", offer_throughput=4000)
```

<a id="throughput-modes"></a>

**Throughput**

| What changed | Why |
|---|---|
| Setting both manual and autoscale raises `ValueError` | A database has one capacity mode; v4 sent both to the service |
| An empty `ThroughputProperties()` raises `ValueError` | v4 quietly created the database without shared throughput |

```python
# Manual: a fixed 4,000 RU/s.
client.create_database("sales", offer_throughput=4000)

# Autoscale: the service adjusts capacity, up to 10,000 RU/s.
client.create_database(
    "sales",
    offer_throughput=ThroughputProperties(auto_scale_max_throughput=10000),
)
```

**Response hook**

| What changed | Why |
|---|---|
| The async hook receives `(headers, properties)` | v4 sync already did; v4 async passed only headers |

See the [response-hook rules](#response-hook-rules).

**Signature**

```python
def create_database(
    self,
    id: str,
    *,
    offer_throughput: Optional[Union[int, ThroughputProperties]] = None,
    initial_headers: Optional[dict[str, str]] = None,
    response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = None,
    throughput_bucket: Optional[int] = None,
    return_properties: bool = False,
    **kwargs: Any,
) -> Union[DatabaseProxy, tuple[DatabaseProxy, CosmosDict]]
```

<a id="cosmosclientcreate_database_if_not_exists"></a>

### `CosmosClient.create_database_if_not_exists`

Returns the database if it exists, and creates it if it doesn't. Either way
the call returns a `DatabaseProxy`. Throughput settings apply only when this
call creates the database; an existing database keeps its throughput, as before.

The [argument, timeout and throughput rules](#cosmosclientcreate_database)
of `create_database` apply here too.

**What changed for callers**

| What changed | Why |
|---|---|
| Invalid arguments raise an error even when the database already exists | v4 checked some arguments only when it had to create the database, so the same bad code passed or failed depending on the account |
| If another caller creates the database first, the call returns that database | v4 raised `CosmosResourceExistsError`, although the database the caller wanted now existed |
| The async hook always receives `(headers, properties)` | In v4 async, it received two arguments if the database existed, but only headers if the call created it |

For example, each of these returned an existing `sales` database in v4,
and raised an error only when `sales` was missing. vNext raises the error
in both cases, before sending a request:

```python
client.create_database_if_not_exists("sales/")                     # ValueError
client.create_database_if_not_exists("sales", offer_throughput="4000")  # TypeError
```

The hook is called once, with the response of the last request: the one
that returned the database.

**Signature**

```python
def create_database_if_not_exists(
    self,
    id: str,
    *,
    offer_throughput: Optional[Union[int, ThroughputProperties]] = None,
    initial_headers: Optional[dict[str, str]] = None,
    response_hook: Optional[Callable[[Mapping[str, Any], Mapping[str, Any]], None]] = None,
    throughput_bucket: Optional[int] = None,
    return_properties: bool = False,
    **kwargs: Any,
) -> Union[DatabaseProxy, tuple[DatabaseProxy, CosmosDict]]
```

<a id="cosmosclientlist_databases"></a>

### `CosmosClient.list_databases`

Returns the databases in the account. Each item is a dictionary for one
database, such as `{"id": "sales", ...}`. The call itself sends no request.
The SDK fetches the databases in pages as the customer app loops over them.

<a id="async-paging"></a>

```python
databases = client.list_databases(max_item_count=2)  # at most 2 per page
async for database in databases:                     # sync client: for
    print(database["id"])
```

On the async client, loop with `async for`; don't `await` the call.

**What changed for callers**

<a id="database-list-response-hooks"></a>

| Response hook: what changed | Why |
|---|---|
| The hook runs once per page fetched, with that page's headers. Empty pages count | v4 called it once, when the iterator was created, before any request. Its headers came from the client's previous call, so an app logging the cost of listing logged the cost of something else, such as creating `sales` |
| If the hook raises `StopIteration`, the customer app gets `RuntimeError` | The hook now runs inside the loop, where `StopIteration` would quietly end the loop and hide the remaining databases |

<a id="database-list-arguments"></a>

| Arguments: what changed | Why |
|---|---|
| `max_item_count` must be `-1` (the service chooses) or 1 to 2,147,483,647. `0` and larger numbers raise `ValueError` when the method is called; `True` raises `TypeError` | v4 treated `0` as "not set" and sent `True` and larger numbers to the service as is. The service rejects page sizes above 2,147,483,647 with a 400, which v4 callers saw only at the first page |
| Unknown keywords raise a `TypeError` naming the argument when the method is called | v4 failed only at the first page, with an HTTP-library error |

<a id="database-list-page-timeout"></a>

**Timeout.** As in v4, `timeout` applies to each page fetch, not to the whole
loop: with `timeout=5`, every page gets five seconds. Time the customer app
spends between pages doesn't count. Invalid values are rejected when the
method is called ([valid values](#create-item-operation-timeout)).

**Signature** (the async client takes the same arguments and returns `AsyncItemPaged`)

```python
def list_databases(
    self,
    *,
    max_item_count: Optional[int] = None,
    initial_headers: Optional[dict[str, str]] = None,
    response_hook: Optional[Callable[[Mapping[str, Any]], None]] = None,
    throughput_bucket: Optional[int] = None,
    read_consistency_strategy: Optional[str] = None,
    **kwargs: Any,
) -> ItemPaged[dict[str, Any]]
```

<a id="cosmosclientquery_databases"></a>

### `CosmosClient.query_databases`

Returns the databases that match a SQL query. Each item is the dictionary for
one database. As with `list_databases`, the call itself sends no request; the
SDK fetches pages as the customer app loops ([example](#async-paging)).

```python
databases = client.query_databases(
    "SELECT * FROM db WHERE db.id = @id",
    parameters=[{"name": "@id", "value": "sales"}],
)
```

`@id` is a query parameter: a value sent separately from the SQL text.

**What changed for callers**

<a id="database-query-text"></a>

| Query text: what changed | Why |
|---|---|
| `query` is required on both clients. `query_databases()` raises `TypeError` | v4 sync treated a missing query as "return every database". v4 async already required it |
| `""` or only spaces raises `ValueError` when the method is called | v4 sync returned every database for `""`, so a bug that lost the SQL text returned unfiltered results. v4 async, and v4 sync with only spaces, failed at the first page with a service syntax error |
| `query=None` returns every database. With `parameters` (even `[]`) it raises `ValueError` | v4 sync ignored the parameters and returned every database: a lost filter gave unfiltered results, the same risk as `""`. v4 async already raised `ValueError`. New code should use `list_databases()` |

<a id="database-query-parameters"></a>

| Query parameters: what changed | Why |
|---|---|
| Parameters are checked when the method is called. A `parameters` value that isn't a list, or an entry that isn't a dictionary, raises `TypeError`. A name without `@`, keys other than `name` and `value`, or parameters given both inside a query dictionary and in `parameters` raise `ValueError` | v4 sent them as given. The service rejected most at the first page, and an extra key was silently ignored |

<a id="database-query-settings"></a>

| Settings: what changed | Why |
|---|---|
| `enable_cross_partition_query` raises `TypeError`, including `None`, and also as `enableCrossPartitionQuery` in `request_options` | It changed nothing for database queries. v4 sync accepted and ignored it; v4 async failed at the first page with an HTTP-library error |
| `content_type` raises `TypeError` | v4 sent it as the request's `Content-Type`, and the service rejected the query (400) at the first page |
| `If-Match` and `If-None-Match` conditions raise `TypeError` | See [conditional requests](#conditional-requests) |

These `list_databases` rows apply unchanged:
[response hook](#database-list-response-hooks),
[`max_item_count`, removed options, unknown keywords and `read_consistency_strategy`](#database-list-arguments),
and [timeout](#database-list-page-timeout).

**Signature** (the async client takes the same arguments and returns `AsyncItemPaged[Any]`)

```python
def query_databases(
    self,
    query: Optional[Union[str, dict[str, Any]]],
    *,
    parameters: Optional[list[dict[str, Any]]] = None,
    max_item_count: Optional[int] = None,
    initial_headers: Optional[dict[str, str]] = None,
    response_hook: Optional[Callable[[Mapping[str, Any]], None]] = None,
    throughput_bucket: Optional[int] = None,
    read_consistency_strategy: Optional[str] = None,
    **kwargs: Any,
) -> ItemPaged[Any]
```

<a id="cosmosclientdelete_database"></a>

### `CosmosClient.delete_database`

Deletes a database and everything in it. `database` can be an ID, a
`DatabaseProxy`, or a dictionary with an `id`. Success returns `None`.

```python
await client.delete_database("sales")
```

| What changed | Why |
|---|---|
| Unknown keywords raise a `TypeError` naming the argument | v4 also failed, but with an HTTP-library error |
| Pass `timeout` directly. A timeout given only in `request_options` raises `TypeError`; v4 silently ignored it. If both are given, the direct value wins | The direct argument is the one place a timeout is read. [Operation timeout](#database-create-operation-timeout) |
| Conditional delete with If-Match (`etag` with `match_condition=MatchConditions.IfNotModified`, or `if_match`) works as in v4, without v4's warning that `etag` and `match_condition` are "always ignored". An `If-Match` header in `initial_headers` is now checked too; v4 didn't send it and deleted the database. If-None-Match (including `MatchConditions.IfModified`) raises `TypeError`; v4 deleted the database | The v4 warning was false: v4 sent the `etag` condition. The service checks If-Match on a delete but ignores If-None-Match. See [conditions](#conditional-requests) |
| `response_hook=False` or an `async def` hook raises `TypeError` before the delete. In v4 the database was deleted and the hook never ran. The hook receives only the response headers, as in v4 | [Response-hook rules](#response-hook-rules) |

```python
async def delete_database(
    self,
    database: Union[str, DatabaseProxy, dict[str, Any]],
    *,
    initial_headers: Optional[dict[str, str]] = None,
    response_hook: Optional[Callable[[Mapping[str, Any]], None]] = None,
    throughput_bucket: Optional[int] = None,
    **kwargs: Any,
) -> None:
```

The sync signature is the same, except that `database` also accepts any
`Mapping[str, Any]`.

<a id="databaseproxyread"></a>

### `DatabaseProxy.read`

Reads the database's own properties, such as `id` and `_etag`, and stores
them on the proxy. It doesn't read the data in the database's containers.

```python
database = client.get_database_client("sales")
properties = await database.read()
```

<a id="database-read-unsupported-settings"></a>

| What changed | Why |
|---|---|
| Unknown keywords raise a `TypeError` that names the argument | v4 also failed, but with an HTTP-library error |
| Pass `timeout` directly. A timeout given only in `request_options` raises `TypeError`; v4 ignored it. If both are given, the direct value wins | [Operation timeout](#database-create-operation-timeout) |
| If-None-Match conditions are accepted; If-Match conditions, including `MatchConditions.IfPresent`, raise `TypeError` | The service checks If-None-Match on a read but ignores If-Match. See [conditions](#conditional-requests) |

<a id="database-read-response-hooks"></a>

| Response hook: what changed | Why |
|---|---|
| `response_hook=False`, an `async def` hook, or a value that can't be called raises `TypeError` before the read. In v4 the read happened and the hook never ran; a value that can't be called failed only after the read | [Response-hook rules](#response-hook-rules) |

```python
async def read(
    self,
    *,
    initial_headers: Optional[dict[str, str]] = None,
    read_consistency_strategy: Optional[str] = None,
    **kwargs: Any,
) -> CosmosDict:
```

The sync signature is the same.

## Container operations

<a id="databaseproxycreate_container"></a>

### `DatabaseProxy.create_container`

Creates a container in the database. `id` and `partition_key` are required.

```python
container = await database.create_container("orders", PartitionKey(path="/tenant"))
```

<a id="container-create-arguments"></a>

| What changed | Why |
|---|---|
| Only `id` and `partition_key` can be passed by position. v4 sync accepted optional settings by position too; v4 async didn't | v4 sync and async had different rules. Name the setting instead: `default_ttl=86400`, not `None, 86400` |
| A missing or duplicated `id` or `partition_key` raises a `TypeError` naming `create_container`. v4 raised `KeyError` for a missing one | The same error Python raises for any function |

<a id="container-create-settings"></a>

| Setting: what changed | Why |
|---|---|
| Unknown keywords raise a `TypeError` naming the argument | v4 also failed, but with an HTTP-library error |
| Pass `timeout` directly. A timeout given only in `request_options` raises `TypeError`; v4 ignored it | [Operation timeout](#database-create-operation-timeout) |
| A hook that can't run (`False`, an `async def` function, or a value that can't be called) raises `TypeError` before the create is sent. In v4 the container was created and the hook silently didn't run, or for a value that can't be called, v4 raised after the container was created | You learn about a broken hook before anything changes. [Response-hook rules](#response-hook-rules) |
| `If-Match` and `If-None-Match` conditions raise `TypeError` before anything is sent, including `match_condition=IfMissing`. Remove the condition: creating a container that already exists still raises `CosmosResourceExistsError` | The service doesn't check conditions on a create: v4 sent them and the container was created anyway. With `IfMissing`, the reply also came back without the container's properties, and v4 raised `KeyError: 'id'` after the container had been created. [Conditional requests](#conditional-requests) |

```python
async def create_container(
    self,
    id: str,
    partition_key: PartitionKey,
    *,
    indexing_policy: Optional[dict[str, Any]] = None,
    default_ttl: Optional[int] = None,
    offer_throughput: Optional[Union[int, ThroughputProperties]] = None,
    unique_key_policy: Optional[dict[str, Any]] = None,
    conflict_resolution_policy: Optional[dict[str, Any]] = None,
    initial_headers: Optional[dict[str, str]] = None,
    computed_properties: Optional[list[dict[str, str]]] = None,
    analytical_storage_ttl: Optional[int] = None,
    vector_embedding_policy: Optional[dict[str, Any]] = None,
    change_feed_policy: Optional[dict[str, Any]] = None,
    full_text_policy: Optional[dict[str, Any]] = None,
    global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = None,
    return_properties: Literal[False] = False,
    **kwargs: Any,
) -> ContainerProxy:
```

With `return_properties=True` it returns `tuple[ContainerProxy, CosmosDict]`.
The sync signature is the same.

<a id="databaseproxycreate_container_if_not_exists"></a>

### `DatabaseProxy.create_container_if_not_exists`

Returns the container, creating it first if it doesn't exist. The call reads
the container and sends a create only if the read says it's missing. An
existing container's settings aren't checked or changed: with
`default_ttl=86400`, an existing `orders` keeps its own default TTL.

```python
container = await database.create_container_if_not_exists("orders", PartitionKey(path="/tenant"))
```

**What changed for callers**

The [argument](#container-create-arguments) and [setting](#container-create-settings)
rules of `create_container` apply here too. They're checked before the first
read, so a bad argument raises even when the container already exists.

<a id="container-get-or-create-changes"></a>

| What changed | Why |
|---|---|
| If another caller creates the container between the read and the create, the call reads it again and returns it. While that read says the container is still being created (404, sub-status 1013), it retries up to nine more times, waiting 0.1 seconds at first and doubling up to 1 second. Any other read error is raised. It never sends a second create | v4 raised `CosmosResourceExistsError`, so two copies of an app starting together could fail setup even though the container existed |
| `If-Match` and `If-None-Match` conditions raise `TypeError` before anything is sent | v4 warned that `etag` and `match_condition` were ignored. [Conditional requests](#conditional-requests) |

**Signature** (the sync client takes the same arguments)

```python
async def create_container_if_not_exists(
    self,
    id: str,
    partition_key: PartitionKey,
    *,
    indexing_policy: Optional[dict[str, Any]] = None,
    default_ttl: Optional[int] = None,
    offer_throughput: Optional[Union[int, ThroughputProperties]] = None,
    unique_key_policy: Optional[dict[str, Any]] = None,
    conflict_resolution_policy: Optional[dict[str, Any]] = None,
    initial_headers: Optional[dict[str, str]] = None,
    computed_properties: Optional[list[dict[str, str]]] = None,
    analytical_storage_ttl: Optional[int] = None,
    vector_embedding_policy: Optional[dict[str, Any]] = None,
    change_feed_policy: Optional[dict[str, Any]] = None,
    full_text_policy: Optional[dict[str, Any]] = None,
    global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = None,
    return_properties: Literal[False] = False,
    **kwargs: Any,
) -> ContainerProxy:
```

With `return_properties=True` it returns `tuple[ContainerProxy, CosmosDict]`,
with the properties of the existing or new container.

<a id="databaseproxydelete_container"></a>

### `DatabaseProxy.delete_container`

Deletes a container and all the items in it. The database and its other
containers stay. `container` can be an ID, a `ContainerProxy`, or a dictionary
with an `id`. Success returns `None`. If the container doesn't exist, the call
raises `CosmosResourceNotFoundError`.

```python
database = client.get_database_client("sales")
await database.delete_container("orders")
```

The changes are the same as for
[`delete_database`](#cosmosclientdelete_database), except that the hook
receives `(headers, None)`, as in v4.

```python
async def delete_container(
    self,
    container: Union[str, ContainerProxy, Mapping[str, Any]],
    *,
    initial_headers: Optional[dict[str, str]] = None,
    **kwargs: Any,
) -> None:
```

The sync signature is the same.

<a id="databaseproxyget_container_client"></a>

### `DatabaseProxy.get_container_client`

This method returns a `ContainerProxy`: a local object that stands for one
container in this database, for example
`database.get_container_client("orders")`. It does not create the container or
contact the service. That happens on the first call that uses the proxy, such
as `container.read()`. The app can pass the container name, the container's
properties (a dictionary with an `id`), or an existing `ContainerProxy`.

The changes are the same as for
[`get_database_client`](#cosmosclientget_database_client): a non-text `id`,
such as `{"id": 123}`, is stored as text (`"123"`) on both clients, where v4
sync kept the number.

**Signature (same on both clients)**

```python
def get_container_client(
    self,
    container: Union[str, ContainerProxy, Mapping[str, Any]]
) -> ContainerProxy:
    ...
```

<a id="databaseproxylist_containers"></a>

### `DatabaseProxy.list_containers`

Returns the containers in this database. Each item is a dictionary for one
container, such as `{"id": "orders", ...}`. Paging works as for
[`list_databases`](#async-paging): the call sends no request, and pages are
fetched as the customer app loops.

```python
containers = database.list_containers(max_item_count=2)  # at most 2 per page
async for container in containers:                       # sync client: for
    print(container["id"])
```

<a id="container-list-arguments"></a>

**What changed for callers**

The [response hook](#database-list-response-hooks),
[argument](#database-list-arguments) and [timeout](#database-list-page-timeout)
changes are the same as for `list_databases`, with these additions:

<a id="container-list-response-hooks"></a>

| What changed | Why |
|---|---|
| The hook receives two arguments: the page's headers and the iterator that `list_containers` returned | Same arguments as v4. Only the timing changed: once per page, as for `list_databases` |
| Looping over the iterator inside the hook raises `RuntimeError`. Read the results in the customer app's own loop | v4 called the hook before returning the iterator. A hook that looped over it used up every container, so the app's own loop got none |

**Signature** (the async client takes the same arguments and returns `AsyncItemPaged`)

```python
def list_containers(
    self,
    *,
    max_item_count: Optional[int] = None,
    initial_headers: Optional[dict[str, str]] = None,
    response_hook: Optional[
        Callable[[Mapping[str, Any], ItemPaged[dict[str, Any]]], None]
    ] = None,
    read_consistency_strategy: Optional[str] = None,
    **kwargs: Any,
) -> ItemPaged[dict[str, Any]]
```

<a id="databaseproxyquery_containers"></a>

### `DatabaseProxy.query_containers`

Returns the containers in this database that match a SQL query. Each item is
whatever the query selects: `SELECT * FROM c` gives one dictionary per
container, and `SELECT VALUE c.id FROM c` gives names such as `"orders"`.
Paging works as for [`list_containers`](#databaseproxylist_containers).

```python
containers = database.query_containers(
    "SELECT * FROM c WHERE c.id = @id",
    parameters=[{"name": "@id", "value": "orders"}],
)
```

**What changed for callers**

The `query_databases` rules for [query text](#database-query-text),
[parameters](#database-query-parameters) and [settings](#database-query-settings)
apply, with one difference:

| What changed | Why |
|---|---|
| `""` or only spaces raises `ValueError` when the method is called | v4 failed at the first page with a service syntax error. Unlike databases, v4 sync didn't return every container |

These `list_containers` rows apply unchanged:
[response hook](#container-list-response-hooks),
[arguments](#database-list-arguments) and [timeout](#database-list-page-timeout).

**Signature** (the async client takes the same arguments and returns `AsyncItemPaged[Any]`)

```python
def query_containers(
    self,
    query: Optional[Union[str, dict[str, Any]]],
    *,
    parameters: Optional[list[dict[str, Any]]] = None,
    max_item_count: Optional[int] = None,
    initial_headers: Optional[dict[str, str]] = None,
    response_hook: Optional[Callable[[Mapping[str, Any], ItemPaged[Any]], None]] = None,
    read_consistency_strategy: Optional[str] = None,
    **kwargs: Any,
) -> ItemPaged[Any]
```

<a id="databaseproxyreplace_container"></a>

### `DatabaseProxy.replace_container`

Replaces the settings of an existing container. Any setting you leave out goes
back to its default: without `default_ttl`, the container's default time to
live is removed. The partition key can't change; a different path raises a 400
error from the service.

```python
container = await database.replace_container("orders", PartitionKey(path="/tenant"), default_ttl=86400)
```

The target can be a name, a `ContainerProxy` or a dict. A dict supplies only
its `id`: in `{"id": "orders", "defaultTtl": 3600}` the `defaultTtl` is
ignored, as in v4.

**What changed for callers**

The `create_container` [argument](#container-create-arguments) and
[setting](#container-create-settings) rules apply, with `container` in place of
`id`, except for conditions.

| What changed | Why |
|---|---|
| An `If-Match` condition is checked: `etag` with `match_condition=IfNotModified`, or an `If-Match` header in `initial_headers`. A stale value raises a 412 error and nothing changes. v4 warned that `etag` was always ignored, though it did send and check it, and it ignored the header | The warning and the header handling were wrong. Two apps changing the same container can now detect each other's change |
| `If-None-Match` (`match_condition=IfModified` or the header) raises `TypeError`. v4 replaced the container anyway | The service doesn't check it on a replace. [Conditional requests](#conditional-requests) |

**Signature** (the sync client takes the same arguments)

```python
async def replace_container(
    self,
    container: Union[str, ContainerProxy, Mapping[str, Any]],
    partition_key: PartitionKey,
    *,
    indexing_policy: Optional[dict[str, Any]] = None,
    default_ttl: Optional[int] = None,
    conflict_resolution_policy: Optional[dict[str, Any]] = None,
    initial_headers: Optional[dict[str, str]] = None,
    analytical_storage_ttl: Optional[int] = None,
    computed_properties: Optional[list[dict[str, str]]] = None,
    full_text_policy: Optional[dict[str, Any]] = None,
    global_secondary_index: Optional[Union[GlobalSecondaryIndexDefinition, dict[str, Any]]] = None,
    return_properties: Literal[False] = False,
    vector_embedding_policy: Optional[dict[str, Any]] = None,
    **kwargs: Any,
) -> ContainerProxy:
```

With `return_properties=True` it returns `tuple[ContainerProxy, CosmosDict]`.

<a id="containerproxyread"></a>

### `ContainerProxy.read`

Reads the container's own properties, such as `id`, `partitionKey` and `_etag`,
and refreshes the client's cached copy of them. It doesn't read the container's items.

```python
container = database.get_container_client("orders")
properties = await container.read()
```

**What changed for callers**

The [`DatabaseProxy.read` rows](#database-read-unsupported-settings) apply here
too. They cover the retired, unknown and timeout options, `no_response` and
`max_item_count`, conditions, `read_consistency_strategy`, and the response
hook. The differences are:

| What changed | Why |
|---|---|
| An `If-None-Match` header in `initial_headers` is now honoured: an unchanged container returns an empty result. v4 returned the full properties anyway | It now gives the same result as `etag` with `match_condition=IfModified`, which worked in both versions |
| A `priority` other than high or low, in any capitalization, raises `ValueError` before sending. v4 sent `"Medium"` and got a 400 error from the service. `"low"` or `"LOW"` is sent as `"Low"`, as v4 accepted them | The mistake is caught without a call to the service |

```python
async def read(
    self,
    *,
    populate_partition_key_range_statistics: Optional[bool] = None,
    populate_quota_info: Optional[bool] = None,
    priority: Optional[Literal["High", "Low"]] = None,
    initial_headers: Optional[dict[str, str]] = None,
    response_hook: Optional[Callable[[Mapping[str, str], Optional[dict[str, Any]]], None]] = None,
    read_consistency_strategy: Optional[str] = None,
    **kwargs: Any,
) -> CosmosDict:
```

The sync signature is the same.

## Item operations and queries

The signatures shown for `create_item`, `read_item`, and `read_items` are async.
Their sync counterparts take the same parameters and return the same result without `await`.

<a id="item-operation-rules"></a>

**Shared item operation rules**

| Setting | Rule | Where calls differ |
|---|---|---|
| `response_hook` | [Use a synchronous callback](#response-hook-rules). | The body depends on the operation. For iterators, see [page-hook timing and errors](#database-list-response-hooks). |
| `timeout` | [Operation timeout](#database-create-operation-timeout) | A point operation includes any required container lookup. For an iterator, see the API's page-fetch timeout. |
| Options and headers | [Headers the SDK also sets](#sdk-set-headers), [conditions](#conditional-requests), and [unsupported settings](#unsupported-settings) | Which options are supported depends on the operation; see [item-write restrictions](#create-item-other-changes) for writes. |

For `create_item`, `read_item`, and `read_items`, pass `timeout` through
`**kwargs`. For `read_items`, `response_hook` also goes through `**kwargs`.
For `create_item` and `read_item`, `excluded_locations` goes through `**kwargs`;
`read_items` declares it by name.

| Option | What the app chooses |
|---|---|
| `throughput_bucket` | The numeric ID of the throughput bucket to use for this request, not the number of request units to provision. |
| `priority` | `High` or `Low`, in any capitalization. On an account with priority enabled, low-priority requests are throttled first when provisioned throughput is exhausted. |
| `excluded_locations` | The names of preferred regions to skip for this request. A per-call list replaces the client's list. |
| `max_integrated_cache_staleness_in_ms` | How old a cached read may be, in milliseconds. This applies when using the integrated cache with Session or Eventual consistency. |
| `read_consistency_strategy` | Which [read strategy](#read-consistency-strategy) to use for this read instead of the client's default. |

<a id="containerproxycreate_item"></a>

### `ContainerProxy.create_item`

The customer app accepts a new order and saves it in the `orders` container,
which is partitioned by `/customerId`:

```python
created = orders.create_item({"id": "order-42", "customerId": "customer-17", "total": 125.50})
```

`create_item` only adds new items. If `order-42` already exists for
`customer-17`, the call raises `CosmosResourceExistsError` (409) and the stored
order doesn't change. To overwrite an order, use `upsert_item` or `replace_item`.

<a id="create-item-other-changes"></a>

| What changed | Why |
|---|---|
| Every condition raises `TypeError`: `etag`, `match_condition`, `if_match`, `access_condition`, and `If-Match` or `If-None-Match` in `initial_headers`. A condition set to `None` counts as not set. v4 raised `ValueError` for `etag` or `match_condition` given alone, and accepted the others with no effect | A create never overwrites, so there is no version to check. See [conditions](#conditional-requests) |
| The hook's second argument is the created item. With `no_response=True` it's an empty `CosmosDict`; v4 passed `None`. | Check `if not result` instead of `if result is None`. See [response hook](#response-hook-rules) |

**Method signature for sync and async clients**

```python
async def create_item(
    self,
    body: Mapping[str, Any],
    *,
    indexing_directive: Optional[int] = None,
    enable_automatic_id_generation: bool = False,
    session_token: Optional[str] = None,
    initial_headers: Optional[dict[str, str]] = None,
    priority: Optional[Literal["High", "Low"]] = None,
    no_response: Optional[bool] = None,
    throughput_bucket: Optional[int] = None,
    response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = None,
    **kwargs: Any
) -> CosmosDict:
    ...
```

<a id="containerproxyread_item"></a>

### `ContainerProxy.read_item`

The customer app shows `order-42` from the `orders` container, which is
partitioned by `/customerId`:

```python
order = orders.read_item("order-42", partition_key="customer-17")
```

The id and the partition key value find exactly one item, so no query runs.
If `order-42` doesn't exist for `customer-17`, the call raises
`CosmosResourceNotFoundError` (404).

If the app already has a copy, it can skip downloading it again when nothing
changed:

```python
latest = orders.read_item("order-42", "customer-17",
                          etag=order["_etag"], match_condition=MatchConditions.IfModified)
if not latest:
    latest = order  # unchanged: the SDK returned an empty result
```

<a id="read-item-other-changes"></a>

| What changed | Why |
|---|---|
| "Only if unchanged" conditions raise `TypeError`: `etag` with `MatchConditions.IfNotModified`, `MatchConditions.IfPresent`, and `If-Match` in `initial_headers`. v4 ignored them and returned the item | Those checks protect writes; a read changes nothing. Use `IfModified` to skip unchanged items. See [conditions](#conditional-requests) |
| `If-None-Match` in `initial_headers` is now sent, so an unchanged item returns an empty result. v4 didn't send it and always returned the item | Prefer `etag` with `match_condition=MatchConditions.IfModified`. See [headers the SDK sets](#sdk-set-headers) |
| The hook's second argument is the item. For an unchanged item (304) it's an empty `CosmosDict`; v4 passed `None`. | Check `if not result` instead of `if result is None`. See [response hook](#response-hook-rules) |
| `availability_strategy` still accepts `True` or `{"threshold_ms": ...}`, but `threshold_steps_ms` raises `TypeError`; v4 accepted it | [One hedging delay](#hedging-uses-one-threshold-not-progressive-threshold-steps) |
| Response headers are a selected set and don't include throttle-retry counts or wait time | [Selected headers](#success-responses-expose-selected-headers) |

**Method signature for sync and async clients**

```python
async def read_item(
    self,
    item: Union[str, Mapping[str, Any]],
    partition_key: PartitionKeyType,
    *,
    etag: Optional[str] = None,
    match_condition: Optional[MatchConditions] = None,
    session_token: Optional[str] = None,
    initial_headers: Optional[dict[str, str]] = None,
    max_integrated_cache_staleness_in_ms: Optional[int] = None,
    priority: Optional[Literal["High", "Low"]] = None,
    throughput_bucket: Optional[int] = None,
    availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
    response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = None,
    read_consistency_strategy: Optional[str] = None,
    **kwargs: Any
) -> CosmosDict:
    ...
```

<a id="containerproxyread_items"></a>

### `ContainerProxy.read_items`

The customer app shows several orders on one screen. Two customers can each
have an `order-42`, so the app asks for each order by its ID and partition key
value:

```python
items = orders.read_items([
    ("order-42", "customer-28"),
    ("order-42", "customer-17"),
    ("missing", "customer-17"),
])
```

The result has customer 28's order, then customer 17's. Missing orders are
left out, so match results by ID and partition key, not by position.

<a id="read-items-other-changes"></a>

| What changed | Why |
|---|---|
| Results come back in the order requested, and a pair requested twice comes back twice. v4 promised no order: orders sharing an ID in the same physical partition could come back reordered, and a repeated pair came back once | Each result matches its request. Remove repeated pairs before the call if the app expects one copy |
| `max_concurrency` (both clients) and `executor` (sync) raise `TypeError`, even as `None`. v4 used them to run the reads in parallel | The SDK chooses how to split and run the reads. Remove these options |
| Every condition raises `TypeError`: `etag`, `match_condition`, and `If-Match` or `If-None-Match` in `initial_headers`. v4 ignored them | One condition can't apply to a list of different items. See [conditions](#conditional-requests) |
| `availability_strategy` still accepts `True` or `{"threshold_ms": ...}`, but `threshold_steps_ms` raises `TypeError`; v4 accepted it | [One hedging delay](#hedging-uses-one-threshold-not-progressive-threshold-steps) |
| `items` must be a list or tuple of (ID, partition key) pairs, with non-empty string IDs. Before any request, a generator raises `TypeError` (v4 worked); an `int` ID raises `TypeError` (v4 silently found nothing); plain strings or 3-item tuples raise `TypeError` (v4 raised `ValueError`); an empty ID raises `ValueError` (v4 raised `CosmosHttpResponseError` 401) | Code that catches the old exception for these inputs must catch the new one |
| On a container with a hierarchical partition key, a single pair whose key is missing a component raises `ValueError`. v4 raised `CosmosHttpResponseError` (400) | Code that catches the old exception for this input must catch the new one |
| New: `max_integrated_cache_staleness_in_ms` sets the oldest cached copy the app accepts, in milliseconds, and is sent with every read the call makes. `0` and `None` send no limit; a negative number raises `ValueError` and a non-integer raises `TypeError`. v4 raised `TypeError` for this option, even as `None` | Matches `read_item`. It only matters for an account that reads through a dedicated gateway with Session or Eventual consistency; a cache miss still reads from the service backend |

**Method signature for sync and async clients**

```python
async def read_items(
    self,
    items: Sequence[Tuple[str, PartitionKeyType]],
    *,
    read_consistency_strategy: Optional[str] = None,
    session_token: Optional[str] = None,
    initial_headers: Optional[dict[str, str]] = None,
    excluded_locations: Optional[list[str]] = None,
    priority: Optional[Literal["High", "Low"]] = None,
    throughput_bucket: Optional[int] = None,
    max_integrated_cache_staleness_in_ms: Optional[int] = None,
    availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
    **kwargs: Any
) -> CosmosList:
    ...
```

<a id="containerproxyread_all_items"></a>

### `ContainerProxy.read_all_items`

The customer app's nightly export needs every order in `sales/orders`. Unlike
[`read_items`](#containerproxyread_items), the app doesn't need to know any
order IDs or partition keys:

```python
pages = orders.read_all_items(max_item_count=2).by_page()
for page in pages:
    for order in page:
        archive(order)
```

`archive` is the app's function. If the container holds five orders, the loop
archives all five in pages of 2, 2 and 1. `max_item_count` is a page size, not
a limit on the export. For the async client, see the [async paging example](#async-paging).

<a id="read-all-items-other-changes"></a>

| What changed | Why |
|---|---|
| Continuation tokens are removed. Reading `pages.continuation_token` or passing any token to `by_page`, even `""`, raises `ValueError`. In v4, the app could save the token after a page and resume later | This call reads every partition in one pass, and vNext has no resumable token for that read. If the app needs a continuation token, use `orders.query_items("SELECT * FROM c").by_page()` and pass the saved token to `by_page(continuation_token=...)`. A token saved by v4's `read_all_items` can't be reused |
| `feed_options={"partitionKey": "customer-17"}` raises `TypeError`. In v4 it returned only that customer's orders. `partition_key`, `partition_key_range_id`, and the partition-key header in `initial_headers` also raise `TypeError`; v4 ignored them and returned every order | This API reads the whole container. For one customer, use `orders.query_items("SELECT * FROM c", partition_key="customer-17")` |
| `max_item_count` is checked before any request. `0` raises `ValueError` (v4 accepted it), `"2"` raises `TypeError` (v4 accepted it), and `True` or a value above 4,294,967,295 now fail in the SDK (v4 got a 400 from the service backend). `max_integrated_cache_staleness_in_ms=True` raises `TypeError` (v4 accepted it) | Use a positive integer, `-1`, or `None` for the page size, and a non-negative integer or `None` for cache staleness |
| Every condition raises `TypeError`: `etag`, `match_condition`, and `If-Match` or `If-None-Match` in `initial_headers`. v4 ignored them | One condition can't apply to a whole container. See [conditions](#conditional-requests) |

**Method signature for sync and async clients** (the async client returns `AsyncItemPaged`)

```python
def read_all_items(
    self,
    *,
    max_item_count: Optional[int] = None,
    session_token: Optional[str] = None,
    initial_headers: Optional[dict[str, str]] = None,
    max_integrated_cache_staleness_in_ms: Optional[int] = None,
    priority: Optional[Literal["High", "Low"]] = None,
    throughput_bucket: Optional[int] = None,
    response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = None,
    read_consistency_strategy: Optional[str] = None,
    **kwargs: Any
) -> ItemPaged[dict[str, Any]]:
    ...
```

<a id="containerproxyquery_items"></a>

### `ContainerProxy.query_items`

The customer app's order page shows one customer's open orders, and its support
dashboard shows every customer's open orders. In `sales/orders`, partitioned by
`/customerId`:

```python
query = "SELECT * FROM c WHERE c.status = 'open'"
mine = orders.query_items(query, partition_key="customer-17")
everyone = orders.query_items(query)
```

`mine` asks only the partition that holds `customer-17`. `everyone` asks every
partition. In vNext, both clients query across partitions by default. Set
`enable_cross_partition_query=False` to reject a query that would need more
than one partition (HTTP 400). To save progress, pass a saved token to
`by_page(continuation_token=...)`. For the async client, see the
[async paging example](#async-paging).

<a id="query-items-other-changes"></a>

| What changed | Why |
|---|---|
| The sync client now queries across partitions by default. In v4 sync, `everyone` failed with HTTP 400 ("Cross partition query is required but disabled") unless the app passed `enable_cross_partition_query=True`. The async client now accepts `enable_cross_partition_query`; v4 async raised `TypeError` for it | Sync and async now behave the same. An app that relied on the v4 sync 400 as a safeguard should pass `enable_cross_partition_query=False` |
| Query parameters are checked at the call. A dict instead of a list raises `TypeError` (v4: 400). A missing `value`, a name without `@`, an extra key, or `NaN` raises `ValueError`. In v4, a missing value silently returned no orders and an extra key was ignored | [Query parameter rules](#database-query-parameters) |
| A missing or `None` query raises `TypeError`; v4 returned every item in the container. An empty query `""` raises `ValueError` (v4: 400) | A missing query is a bug in the customer app. Returning the whole container hid it |
| Options are type-checked at the call:<br>• `max_item_count`: `0` and values above 4,294,967,295 raise `ValueError`; `"2"` and `True` raise `TypeError`.<br>• `continuation_token_limit`: `-1` raises `ValueError`; `True` and `"1"` raise `TypeError`.<br>• `enable_scan_in_query`, `populate_query_metrics`, and `enable_cross_partition_query` as strings such as `"yes"` raise `TypeError`.<br>• `full_text_score_scope=5` raises `TypeError` (v4: `ValueError`).<br>• `max_integrated_cache_staleness_in_ms=True` raises `TypeError`.<br>In v4 some of these worked and the others got a 400 from the service backend | Bad values fail before any request is sent |
| A partition key with more than 3 components raises `ValueError` (v4: 400) | A hierarchical key has at most 3 levels |
| `partition_key_range_id="0"` raises `TypeError`. In v4 it returned only that range's orders | Use `feed_range`; see [feed ranges](#containerproxyread_feed_ranges) |
| Routing and paging headers in `initial_headers` are rejected:<br>• `x-ms-documentdb-partitionkey`, `x-ms-start-epk` and `x-ms-documentdb-responsecontinuationtokenlimitinkb` raise `TypeError`.<br>• `x-ms-max-item-count: "0"` raises `ValueError`.<br>v4 ignored all of them | Use the matching keyword (`partition_key`, `feed_range`, `continuation_token_limit`, `max_item_count`) |
| Every condition raises `TypeError`: `etag`, `match_condition`, and `If-Match` or `If-None-Match` in `initial_headers`. v4 ignored them | [Conditions](#conditional-requests) |
| `availability_strategy` with `threshold_steps_ms`, or a non-bool value such as `"x"`, raises `TypeError`. v4 accepted them | [One hedging delay](#hedging-uses-one-threshold-not-progressive-threshold-steps) |
| `SELECT DISTINCT VALUE c.status FROM c` across partitions without `ORDER BY` raises `ValueError` (400/20125) while iterating. v4 returned every distinct status. `DISTINCT ... ORDER BY` still works | By design: without a sort, the query is so inefficient that vNext stops customers from running it by accident. Add `ORDER BY c.status`. Use `TOP` or `LIMIT` only if a partial answer is acceptable |
| Continuation tokens:<br>• A cross-partition token saved by v4 raises `ValueError` (400/20116). A single-partition v4 token still works.<br>• `""` raises `ValueError`; v4 started over.<br>• A token that isn't a string, such as `123`, raises `TypeError`.<br>• Tokens from other APIs (`q1.`, `cf1.`) raise `ValueError` at the call | vNext uses its own token format for cross-partition queries. To start over, omit the token |
| For a query that can't be resumed, such as `GROUP BY`, reading `continuation_token` raises `ValueError`. Keep reading the same iterator | v4 couldn't run these queries across partitions at all |
| New: across partitions, `GROUP BY` and aggregates without `VALUE` now work. For example, `SELECT COUNT(1) FROM c` returns `{"$1": 8}`. v4 returned 400 ("Query contains features the calling client does not support"). Saved tokens for cross-partition `ORDER BY`, `TOP` and `OFFSET ... LIMIT` now resume; v4 rejected its own tokens with 400 "Invalid Continuation Token" | New capability and a fix |

**Method signature for the sync client**

```python
def query_items(
    self,
    query: str,
    parameters: Optional[list[dict[str, object]]] = None,
    partition_key: Optional[PartitionKeyType] = None,
    enable_cross_partition_query: Optional[bool] = None,
    max_item_count: Optional[int] = None,
    enable_scan_in_query: Optional[bool] = None,
    populate_query_metrics: Optional[bool] = None,
    *,
    continuation_token_limit: Optional[int] = None,
    full_text_score_scope: Optional[Literal["Local", "Global"]] = None,
    initial_headers: Optional[dict[str, str]] = None,
    max_integrated_cache_staleness_in_ms: Optional[int] = None,
    populate_index_metrics: Optional[bool] = None,
    populate_query_advice: Optional[bool] = None,
    priority: Optional[Literal["High", "Low"]] = None,
    response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = None,
    session_token: Optional[str] = None,
    throughput_bucket: Optional[int] = None,
    availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
    read_consistency_strategy: Optional[str] = None,
    **kwargs: Any
) -> CosmosItemPaged:
    ...
```

<a id="containerproxyquery_items_change_feed"></a>

### `ContainerProxy.query_items_change_feed`

The customer app updates its order dashboard when an order changes, without
rereading every order. In `sales/orders`, partitioned by `/customerId`, the app
reads the changes for `customer-17` one page at a time and saves its place:

```python
pages = orders.query_items_change_feed(
    partition_key="customer-17", start_time="Beginning"
).by_page()
for page in pages:
    for order in page:
        update_dashboard(order)
    save_bookmark(pages.continuation_token)
```

Save the bookmark only after the whole page is processed. To continue later,
pass it back unchanged: `query_items_change_feed(continuation=saved_bookmark)`.
The bookmark remembers the mode, scope and position, so the app doesn't repeat
them. For the async client, see the [async paging example](#async-paging).

<a id="query-items-change-feed-other-changes"></a>

| What changed | Why |
|---|---|
| A read whose scope covers more than one physical partition raises `ValueError` ("The SDK does not support multi-partition change-feed scopes yet") at the first page. That includes a read with no scope on a container with more than one physical partition, and a wide `feed_range`. v4 read them all | Not yet supported in this preview. Read each range from `read_feed_ranges()` with its own `feed_range` and its own bookmark |
| `partition_key=None` reads only items whose key is null. `""`, `0` and `False` read only that key. In v4 all four read the whole container | Matches the documented meaning of `partition_key` |
| `by_page()` ends with one empty page that carries the updated bookmark. v4 ended without it. Item-by-item iteration is unchanged | The app can save the latest bookmark even when no new changes arrived. Code that treats every page as new changes, such as calling `next(page)`, should skip an empty page |
| Bookmarks:<br>• A bookmark saved by v4, or an ETag such as `'"12"'`, raises `ValueError`. v4 accepted its own bookmark and an ETag.<br>• `""` raises `ValueError`; v4 returned no pages.<br>• A bookmark that isn't a string, such as `123`, raises `TypeError` (v4: `AttributeError`) | vNext can't convert v4 positions. Pick a fresh start on purpose: `Now` can miss changes since the last v4 read; `Beginning` can repeat changes already processed |
| Positional arguments raise `TypeError`. v4 sync accepted up to four (`partition_key_range_id`, `is_start_from_beginning`, `continuation`, `max_item_count`) | Use keyword arguments |
| `partition_key_range_id=""` raises `ValueError` and an integer raises `TypeError` at the call. An unknown ID such as `"999"` returns a pager, and `ValueError` is raised when the app reads the first page. In v4, `""` and `0` read the whole container and an unknown ID was accepted | Catch `ValueError` around the loop that reads pages, not only the call. The ID is deprecated; prefer `feed_range` |
| `start_time=5` raises `TypeError` (v4: `AttributeError`) | Use a `datetime`, `"Now"` or `"Beginning"` |
| `max_item_count`: `0` raises `ValueError`; `"2"` and `True` raise `TypeError`. In v4, `0` and `"2"` worked and `True` got a 400 | Bad values fail before any request is sent |
| Every condition raises `TypeError`: `etag` with `match_condition`, `access_condition`, and `If-None-Match` in `initial_headers`. v4 sent them to the service backend | [Conditions](#conditional-requests). Use `continuation` to resume |
| `content_type` raises `TypeError`. v4 accepted it | It doesn't apply to reading the change feed |

**Method signature for the sync client**

Every argument is keyword-only. Choose at most one scope: `partition_key`,
`feed_range`, or the deprecated `partition_key_range_id`. The scope must
cover one physical partition. With `continuation`,
the scope, mode and start come from the bookmark.

```python
def query_items_change_feed(
    self,
    *,
    partition_key: PartitionKeyType = ...,         # or feed_range, or neither
    feed_range: dict[str, Any] = ...,
    continuation: str = ...,
    start_time: Optional[Union[datetime, Literal["Now", "Beginning"]]] = None,
    mode: Optional[Literal["LatestVersion", "AllVersionsAndDeletes"]] = None,
    max_item_count: Optional[int] = None,
    priority: Optional[Literal["High", "Low"]] = None,
    response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = None,
    read_consistency_strategy: Optional[str] = None,
    **kwargs: Any
) -> ItemPaged[dict[str, Any]]:
    ...
```

<a id="containerproxyupsert_item"></a>

### `ContainerProxy.upsert_item`

The customer app saves an order whether or not it already exists. In
`sales/orders`, partitioned by `/customerId`:

```python
saved = orders.upsert_item({"id": "order-42", "customerId": "customer-17", "total": 125.50})
```

If `order-42` doesn't exist for `customer-17`, the upsert creates it. If it
exists, the upsert replaces the whole order. To replace only the version the
app last read, pass `etag=saved["_etag"], match_condition=MatchConditions.IfNotModified`;
a changed order raises `CosmosAccessConditionFailedError` (412). The service
backend checks this condition only when the order exists, so a new order is
still created.

<a id="upsert-item-other-changes"></a>

| What changed | Why |
|---|---|
| `If-None-Match` raises `TypeError`, whether given as `match_condition=IfMissing`, as `IfModified` with an ETag, or in `initial_headers`. v4 sent the named conditions, but the service backend ignores `If-None-Match` on an upsert: v4 `IfMissing` on an existing order overwrote it | It looked like a "create only" guarantee but wasn't one. To create only, use `create_item`. To guard replacing an existing order, use `IfNotModified` with an ETag; a missing order is still created. See [conditions](#conditional-requests) |
| `If-Match` in `initial_headers` is now sent, so a stale ETag raises `CosmosAccessConditionFailedError` (412). v4 dropped the header and overwrote the order | The header now does what it says |
| The hook's second argument is the saved order. With `no_response=True` it's an empty `dict`; v4 passed `None` | Check `if not result` instead of `if result is None`. See [response hook](#response-hook-rules) |

**Method signature for sync and async clients**

```python
async def upsert_item(
    self,
    body: Mapping[str, Any],
    *,
    session_token: Optional[str] = None,
    initial_headers: Optional[dict[str, str]] = None,
    etag: Optional[str] = None,
    match_condition: Optional[MatchConditions] = None,
    priority: Optional[Literal["High", "Low"]] = None,
    no_response: Optional[bool] = None,
    throughput_bucket: Optional[int] = None,
    response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = None,
    **kwargs: Any
) -> CosmosDict:
    ...
```

<a id="containerproxyreplace_item"></a>

### `ContainerProxy.replace_item`

The customer app changes an order that already exists. In `sales/orders`,
partitioned by `/customerId`:

```python
order = orders.read_item("order-42", partition_key="customer-17")
order["status"] = "shipped"
saved = orders.replace_item("order-42", order, etag=order["_etag"], match_condition=MatchConditions.IfNotModified)
```

The body replaces the whole order, and its `customerId` chooses the partition.
If `order-42` doesn't exist for `customer-17`, the call raises
`CosmosResourceNotFoundError` (404) and nothing is created. If the order changed
after the app read it, the ETag check raises `CosmosAccessConditionFailedError`
(412). Instead of the id, the app can pass the order it read:
`orders.replace_item(order, order, ...)`. The SDK then uses the order's `_self`
address, so if the order was deleted and created again, the call raises 404
instead of overwriting the new order.

<a id="replace-item-other-changes"></a>

| What changed | Why |
|---|---|
| `If-None-Match` raises `TypeError`, whether given as `match_condition=IfMissing`, as `IfModified` with an ETag, or in `initial_headers`. v4 sent the named conditions, but the service backend ignores `If-None-Match` on a replace: in v4, `IfMissing` and `IfModified` with the current ETag both replaced the order | They looked like guarantees but weren't. A replace already fails when the order is missing. To guard against changes since the read, use `IfNotModified` with the ETag. See [conditions](#conditional-requests) |
| `If-Match` in `initial_headers` is now sent, so a stale ETag raises `CosmosAccessConditionFailedError` (412). v4 dropped the header and replaced the order | The header now does what it says |
| An `item` dict whose `_self` isn't a string raises `TypeError`. v4 raised `AttributeError` | Clear error for the wrong input type |
| The hook's second argument is the saved order. With `no_response=True` it's an empty `dict`; v4 passed `None` | Check `if not result` instead of `if result is None`. See [response hook](#response-hook-rules) |

**Method signature for sync and async clients**

```python
async def replace_item(
    self,
    item: Union[str, Mapping[str, Any]],
    body: Union[Mapping[str, Any], str, bytes, bytearray],
    *,
    session_token: Optional[str] = None,
    initial_headers: Optional[dict[str, str]] = None,
    etag: Optional[str] = None,
    match_condition: Optional[MatchConditions] = None,
    priority: Optional[Literal["High", "Low"]] = None,
    no_response: Optional[bool] = None,
    throughput_bucket: Optional[int] = None,
    response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = None,
    **kwargs: Any
) -> CosmosDict:
    ...
```

<a id="containerproxydelete_item"></a>

### `ContainerProxy.delete_item`

The customer app removes an order. In `sales/orders`, partitioned by
`/customerId`:

```python
order = orders.read_item("order-42", partition_key="customer-17")
orders.delete_item("order-42", partition_key="customer-17", etag=order["_etag"], match_condition=MatchConditions.IfNotModified)
```

The call returns `None`, and the hook receives `(headers, None)` because there
is no order left to return. If `order-42` doesn't exist for `customer-17`, the
call raises `CosmosResourceNotFoundError` (404). If the order changed after the
app read it, the ETag check raises `CosmosAccessConditionFailedError` (412) and
the order stays. Instead of the id, the app can pass the order it read:
`orders.delete_item(order, partition_key="customer-17")`. The SDK then uses the
order's `_self` address, so if the order was deleted and created again, the
call raises 404 instead of deleting the new order.

<a id="delete-item-other-changes"></a>

| What changed | Why |
|---|---|
| `If-None-Match` raises `TypeError`, whether given as `match_condition=IfMissing`, as `IfModified` with an ETag, or in `initial_headers`. v4 sent it, but the service backend ignores `If-None-Match` on a delete: in v4, `IfMissing`, `IfModified` with the current ETag, and an `If-None-Match: *` header all deleted the order | They looked like guarantees but weren't. A delete already fails when the order is missing. To guard against changes since the read, use `IfNotModified` with the ETag. See [conditions](#conditional-requests) |
| `If-Match` in `initial_headers` is now sent, so a stale ETag raises `CosmosAccessConditionFailedError` (412) and the order stays. v4 dropped the header and deleted the order | The header now does what it says |
| An `item` dict whose `_self` isn't a string raises `TypeError`. v4 raised `AttributeError` | Clear error for the wrong input type |
| A `priority` other than high or low, in any capitalization, raises `ValueError` before any request. v4 sent `"Medium"` and the service backend returned 400 (`CosmosHttpResponseError`). `"low"` or `"LOW"` is sent as `"Low"`, as v4 accepted them | The SDK checks the value before sending |
| A hook that can't run, an `async def` function or a value that can't be called, raises `TypeError` before the delete; the order stays. In v4 the order was deleted: an `async def` hook never ran, and a value that can't be called raised `TypeError` after the delete | Check the hook before deleting anything. See [response hook](#response-hook-rules) |

**Method signature for sync and async clients**

```python
async def delete_item(
    self,
    item: Union[Mapping[str, Any], str],
    partition_key: PartitionKeyType,
    *,
    session_token: Optional[str] = None,
    initial_headers: Optional[dict[str, str]] = None,
    etag: Optional[str] = None,
    match_condition: Optional[MatchConditions] = None,
    priority: Optional[Literal["High", "Low"]] = None,
    throughput_bucket: Optional[int] = None,
    response_hook: Optional[Callable[[Mapping[str, str], None], None]] = None,
    **kwargs: Any
) -> None:
    ...
```

<a id="containerproxydelete_all_items_by_partition_key"></a>

### `ContainerProxy.delete_all_items_by_partition_key`

Customer `customer-17` closes their account, and the shop must remove every
order they placed. In `sales/orders`, partitioned by `/customerId`:

```python
orders.delete_all_items_by_partition_key("customer-17")
```

The call asks the service backend to delete those orders in the background.
It returns `None` as soon as the service backend accepts the request, before
the orders are gone, and the hook receives `(headers, None)`. Orders for other
customers are not touched. The account must have partition-key deletion
turned on; otherwise the service backend returns 400. For a hierarchical key,
pass every level; a prefix fails with 400. `partition_key=None` means the
orders whose `customerId` is null, not every order.

| What changed | Why |
|---|---|
| `etag` and `match_condition` raise `TypeError`, alone or together. In v4, either one alone raised `ValueError`; together, v4 warned that they were ignored but still sent `If-Match` | The service backend doesn't promise to check a condition on this call. See [conditions](#conditional-requests) |
| A hook that can't run, an `async def` function or a value that can't be called, raises `TypeError` before the request is sent. v4 sent the request | Check the hook before deleting anything. See [response hook](#response-hook-rules) |

The [item operation rules](#item-operation-rules) and
[unsupported settings](#unsupported-settings) also apply.

<a id="containerproxypatch_item"></a>

### `ContainerProxy.patch_item`

The customer app changes a few fields of an order without sending the whole
order back. In `sales/orders`, partitioned by `/customerId`:

```python
orders.patch_item(
    "order-42",
    partition_key="customer-17",
    patch_operations=[
        {"op": "set", "path": "/status", "value": "shipped"},
        {"op": "incr", "path": "/refund_attempts", "value": 1},
    ],
)
```

Fields not named in `patch_operations` stay as they were. If `order-42` doesn't
exist for `customer-17`, the call raises `CosmosResourceNotFoundError` (404).
To patch only the version the app read, pass `etag=order["_etag"]` with
`match_condition=MatchConditions.IfNotModified`; if the order changed, the call
raises `CosmosAccessConditionFailedError` (412). To patch only when the order
matches a SQL condition, pass
`filter_predicate="from c where c.status = 'paid'"`; if it doesn't match, the
call raises 412.

<a id="patch-item-how-it-runs"></a>

**How the SDK runs a patch**

In v4 the SDK sent every patch to the service backend as one request. In
vNext the SDK chooses:

| The patch contains | What the SDK does |
|---|---|
| A `filter_predicate` | Sends one patch request, as in v4 |
| No `filter_predicate`, at most 10 operations, all `set` or `replace`, no `set` on a path ending in `/-`, and no path inside another (for example `/address` and `/address/city`) | Sends one patch request, as in v4 |
| No `filter_predicate`, and an `incr`, `add`, `remove`, `move`, a `set` on a path ending in `/-`, or one path inside another | Reads the order, applies the changes itself, and writes the whole order back only if nobody changed it in between. If someone did, it starts again, up to 5 tries. It also stores a marker in the order so a retry after a lost reply isn't applied twice |
| More than 10 operations and no `filter_predicate` | Reads, changes and writes back, as above. It adds the marker only if the list has an operation from the row above |

The third row is the common case: the example above has an `incr`.

<a id="patch-item-other-changes"></a>

| What changed | Why |
|---|---|
| Without `filter_predicate`, a patch with `incr`, `add`, `remove`, `move`, a `set` on `/-`, or one path inside another adds `_azsdkPatchTracking` to the stored order: one entry (`trackingId`, `attemptedAt`, `retentionSeconds: 300`) per patch. It appears in the returned order, in `read_item` and in queries. 40 increments within 5 minutes grew the order from 408 to 4,754 bytes; v4 stored nothing extra | So that the SDK can retry a patch whose reply was lost without applying it twice. A later such patch may remove entries older than 5 minutes, and at most 1,024 are kept |
| The same patches cost more: an `incr` was 14.57 RU instead of 10.79, and an append was 13.6–14.8 RU instead of 10.98. `set` and `replace` cost the same as in v4 | The SDK reads the order and then writes it back whole: two requests instead of one |
| Concurrent increments on the same order can fail. 10 threads sending 50 increments: v4 completed all 50; vNext completed 32–34 and raised `CosmosAccessConditionFailedError` (412) for the rest. No increment was lost or applied twice. Concurrent `set` patches on different fields all succeeded | Each failed call gave up after 5 read-and-write-back attempts because another call changed the order each time. Catch 412 and call again, or use a `filter_predicate` so the service backend applies the patch in one request |
| Without `filter_predicate`, a patch can have more than 10 operations. v4 returned 400 | The SDK applies the changes itself. With `filter_predicate`, more than 10 still returns 400 |
| `If-None-Match` raises `TypeError`, whether given as `match_condition=IfMissing`, as `IfModified` with an ETag, or in `initial_headers`. v4 sent it, but the service backend ignored it: `IfMissing` and `IfModified` with the current ETag both patched the order | Same as [replace](#containerproxyreplace_item). A patch already fails when the order is missing. See [conditions](#conditional-requests) |
| `If-Match` in `initial_headers` is now sent, so a stale ETag raises `CosmosAccessConditionFailedError` (412). v4 dropped the header and patched the order | The header now does what it says |
| An empty `patch_operations` raises `ValueError`. v4 sent it and returned success without changing the order | An empty patch is almost always a bug in the customer app |
| `patch_operations` that isn't a `list` (including a `tuple`), or an entry that isn't a `dict`, raises `TypeError`. v4 sent a `tuple` as a list; for a `dict`, a `str` or a non-`dict` entry it returned 400 | Fails before any request, with the wrong type named |
| A `filter_predicate` that isn't a string raises `TypeError`. v4 returned 400 | Fails before any request |
| The hook's second argument is the patched order. With `no_response=True` it's an empty `CosmosDict`; v4 passed `None` | Check `if not result` instead of `if result is None`. See [response hook](#response-hook-rules) |
| On the async client, an `async def` hook raises `TypeError` before the request; the order is unchanged. v4 patched the order and never awaited the hook | [Response hook](#response-hook-rules) |

**Method signature for the sync client**

```python
def patch_item(
    self,
    item: Union[str, dict[str, Any]],
    partition_key: PartitionKeyType,
    patch_operations: list[dict[str, Any]],
    *,
    filter_predicate: Optional[str] = None,
    session_token: Optional[str] = None,
    etag: Optional[str] = None,
    match_condition: Optional[MatchConditions] = None,
    priority: Optional[Literal["High", "Low"]] = None,
    no_response: Optional[bool] = None,
    throughput_bucket: Optional[int] = None,
    response_hook: Optional[Callable[[Mapping[str, str], dict[str, Any]], None]] = None,
    **kwargs: Any
) -> CosmosDict:
    ...
```

<a id="containerproxyexecute_item_batch"></a>

### `ContainerProxy.execute_item_batch`

The customer app saves several changes for one customer together. In
`sales/orders`, partitioned by `/customerId`, it merges a cart into an order:

```python
order = orders.read_item("order-42", partition_key="customer-17")
order["total"] += 40.00
results = orders.execute_item_batch(
    [
        ("replace", ("order-42", order), {"if_match_etag": order["_etag"]}),
        ("create", ({"id": "payment-7", "customerId": "customer-17", "amount": 40.00},)),
        ("delete", ("cart-17",)),
    ],
    partition_key="customer-17",
)
```

Create, upsert, and replace entries accept any top-level mapping for the item
body, just like the corresponding single-item calls. The values must be JSON-serializable.

Every entry uses the same partition key, and the entries succeed or fail
together. On success, the call returns a `CosmosList` with one result per
entry, in the order given. Each result has `statusCode` and `requestCharge`;
every entry except `delete` also has the item's `eTag` and `resourceBody`. If
any entry fails, for example because `order-42` changed after the read
(412), nothing is saved and the call raises `CosmosBatchOperationError`.
Its `error_index` is the entry that failed, and `operation_responses` holds
every entry's result; the entries that didn't fail show 424. The response
hook runs only on success, and receives `(headers, results)`.

<a id="execute-item-batch-other-changes"></a>

| What changed | Why |
|---|---|
| An entry with a missing field, more than three fields, an unknown operation name, or the wrong number of arguments raises `ValueError` naming the entry's index; a name that isn't a string raises `TypeError`. Nothing is sent. v4 ignored a fourth field and raised `IndexError`, `AttributeError` or `UnboundLocalError` for the others. An unknown name after a valid entry repeated that entry: `[("upsert", (order_43,)), ("updsert", (order_44,))]` saved `order-43` twice and never saved `order-44` | A typo must not save the wrong data |
| An option that an entry doesn't support raises `TypeError` naming the option and the index. v4 ignored it: `filter_predicate` on a `delete` entry still deleted the item | Only `patch` takes `filter_predicate`. See [options that don't apply](#options-that-dont-apply) |
| `if_none_match_etag` raises `TypeError` on every entry, and `if_match_etag` raises on `create` and `read` entries. v4 sent them, but the service backend ignores them inside a batch: an `upsert` entry with `if_none_match_etag="*"` overwrote an existing order, and a `read` entry with a stale `if_match_etag` returned the item | They looked like checks but weren't. `if_match_etag` keeps working on `upsert`, `replace`, `patch` and `delete`. See [conditions](#conditional-requests) |
| `if_match_etag` must be a non-empty string. A number raises `TypeError` and `""` raises `ValueError`, before sending. v4 sent them: a number made the service backend reject the whole batch (400), and `""` replaced the order with no check | An entry the app meant to protect must not run unprotected |
| A condition on the whole batch raises `TypeError`: `etag`, `match_condition`, and `If-Match` or `If-None-Match` in `initial_headers`. In v4, `etag` or `match_condition` alone raised `ValueError`; both together gave a warning, and the batch ran with no check. v4 ignored the headers | A batch-wide condition protects nothing. Put `if_match_etag` on the entry |
| An `async def` hook, or a value that can't be called, raises `TypeError` before the batch is sent; nothing is saved. In v4 the batch was saved: an `async def` hook never ran, and a value that can't be called raised `TypeError` after the save | Check the hook before saving anything. See [response hook](#response-hook-rules) |
| A `priority` other than high or low, in any capitalization, raises `ValueError` before sending. v4 sent `"Medium"` and the service backend returned 400. `"low"` or `"LOW"` is sent as `"Low"`, as v4 accepted them | The SDK checks the value before sending |

**Method signature for sync and async clients**

```python
async def execute_item_batch(
    self,
    batch_operations: Sequence[Union[Tuple[str, Tuple[Any, ...]], Tuple[str, Tuple[Any, ...], dict[str, Any]]]],
    partition_key: PartitionKeyType,
    *,
    session_token: Optional[str] = None,
    priority: Optional[Literal["High", "Low"]] = None,
    throughput_bucket: Optional[int] = None,
    response_hook: Optional[Callable[[Mapping[str, str], list[dict[str, Any]]], None]] = None,
    **kwargs: Any
) -> CosmosList:
    ...
```

## Throughput management

Capacity is measured in request units per second (RU/s). A database can have
capacity that all its containers share, and a container can have its own. The
calls below work the same way on `DatabaseProxy` and `ContainerProxy`; on the
async client, `await` them. Each call also reads the database or container
first, unless that's already cached, so one `timeout` covers every request the
call sends.

<a id="databaseproxyget_throughput"></a>
<a id="containerproxyget_throughput"></a>

### `get_throughput` (database and container)

`get_throughput()` reads the capacity setting and returns a
`ThroughputProperties` object. For a fixed amount, `offer_throughput` holds
it: an `orders` container created with 400 RU/s returns
`offer_throughput == 400`. For autoscale, `auto_scale_max_throughput` holds the
maximum.

The call reads the database or container, then looks up its throughput record
(an "offer"). The database call sends up to two requests. The container call
sends up to four: when no record is found, it rereads the container and looks
again. `response_hook(headers, offers)` receives the response
headers and a list holding that record, as in v4.

<a id="missing-throughput"></a>

| What changed | Why |
|---|---|
| A database without shared throughput raises `CosmosResourceNotFoundError` (404, no sub-status). A missing database raises the same 404. To tell the two apart, call `database.read()`: it succeeds when the database exists | v4 crashed with `AttributeError: 'NoneType' object has no attribute 'startswith'`, an internal failure, not a check. vNext reports what is actually wrong |
| A container that shares its database's capacity raises `CosmosResourceNotFoundError` (404, sub-status 10004). A missing container raises 404 with no sub-status, as in v4. To read shared capacity, call `database.get_throughput()` | Same as above |

**Async signature, the same on both proxies and on the sync client**

```python
async def get_throughput(
    self,
    *,
    response_hook: Optional[
        Callable[[Mapping[str, Any], list[dict[str, Any]]], None]
    ] = None,
    **kwargs: Any,
) -> ThroughputProperties:
    ...
```

<a id="databaseproxyreplace_throughput"></a>
<a id="containerproxyreplace_throughput"></a>

### `replace_throughput` (database and container)

`replace_throughput(new)` changes the capacity and returns the saved setting
as a `ThroughputProperties` object. For a fixed amount, pass an integer:
`orders.replace_throughput(1000)` returns `offer_throughput == 1000`. For
autoscale, pass `ThroughputProperties(auto_scale_max_throughput=5000)`; the
result has `auto_scale_max_throughput == 5000`.

The call reads the database or container, looks up its throughput record and
writes the changed record. The database call sends up to three requests. The
container call sends up to five: when no record is found, it rereads the
container and looks again. It changes existing capacity only.
It can't add shared capacity to a database that has none, can't give a
container its own capacity if it shares its database's, and can't switch
between fixed and autoscale. `response_hook(headers, offer)` receives the
response headers and the saved record.

| What changed | Why |
|---|---|
| No capacity to change raises the same 404 as [`get_throughput`](#missing-throughput): no sub-status for a database, sub-status 10004 for a container that shares its database's capacity. To change shared capacity, call `database.replace_throughput()`. v4 crashed with `AttributeError: 'NoneType' object has no attribute 'startswith'` | v4's error was an internal failure, not a check |
| Setting both `offer_throughput` and autoscale values raises `ValueError` before any request. On fixed capacity, v4 raised `KeyError`. On autoscale, v4 saved the autoscale maximum and silently ignored the fixed amount | A database or container has one capacity mode. [Throughput modes](#throughput-modes) |
| Asking for manual throughput on an autoscale resource, or autoscale on a manual resource, raises `ValueError` after the lookup and before the write. v4 raised `KeyError: 'offerAutopilotSettings'` for autoscale on a manual resource; for manual on an autoscale resource it returned success and changed nothing | `replace_throughput` changes the amount, not the mode |
| `ThroughputProperties()` with no value, or with only `auto_scale_increment_percent`, raises `ValueError` before any request. v4 returned success and changed nothing | A request that changes nothing is a mistake in the customer app |
| `True` raises `TypeError`. v4 sent it as 1 RU/s, and the service rejected it with 400 | `True` is not a capacity |
| `etag` and `match_condition` raise `TypeError` | See [conditions](#conditional-requests) |

**Async signature, the same on both proxies and on the sync client**

```python
async def replace_throughput(
    self,
    throughput: Union[int, ThroughputProperties],
    **kwargs: Any,
) -> ThroughputProperties:
    ...
```

## Feed ranges and session consistency

<a id="containerproxyread_feed_ranges"></a>

### `ContainerProxy.read_feed_ranges`

A container's data is stored in several parts, called physical partitions. A
**feed range** is a small dictionary that names one of those parts.
`orders.read_feed_ranges()` returns one feed range per part, so the customer
app can give each worker one range. The worker passes it unchanged to
`query_items(feed_range=...)` or `query_items_change_feed(feed_range=...)`. For
example, an `orders` container with two parts returns two ranges, and together
they cover every item exactly once. On the async client, read the result with
`async for`; don't `await` the call.

```python
worker_ranges = list(orders.read_feed_ranges(force_refresh=True, timeout=10))
```

The result is lazy: nothing is sent until the app starts reading it. The SDK
then gets the ranges once and keeps them on that result.

| What changed | Why |
|---|---|
| A missing container raises `CosmosResourceNotFoundError` (404) when the app starts reading the result, not on the call. v4 raised it on the call on the sync client, and only when reading started on the async client | Both clients now behave the same. Put the `try` around the loop or `list(...)` |
| `force_refresh` must be `True` or `False`. A string such as `"false"` raises `TypeError` on the call. v4 accepted any value and treated everything except `True` as `False` | v4 silently ignored a value it didn't understand |
| Only `force_refresh` and `timeout` are accepted. Any other keyword raises `TypeError` on the call: "read_feed_ranges() supports only force_refresh and timeout for this range lookup." This includes `response_hook`, `headers`, `session_token`, `priority` and `tracing_attributes`. v4 accepted any keyword, even a misspelled one | These settings had no reliable effect on this call. For example, v4 called `response_hook` only when it fetched ranges from the service, never when they came from its cache. [Unsupported settings](#unsupported-settings) |
| Calling `by_page()` again on the same result returns copies of the first ranges without asking the service again. v4 got the ranges again. To get the ranges again, call `read_feed_ranges()` again | One result holds one set of ranges |
| Passing a continuation token, as in `by_page("abc")`, raises `ValueError` when reading starts. v4 ignored the token and returned all ranges | All ranges come back at once, so there is nothing to resume |
| One `timeout` covers the whole lookup and starts when reading begins. Values below 1 second raise `ValueError` on the call; v4 accepted `timeout=0` | [Operation timeout](#database-create-operation-timeout) |
| If the lookup returns no ranges and no error, reading the result raises `ServiceResponseError` ("Reading feed ranges failed: no routing information is available for the container") with no status code | Put the `try` around the loop or `list(...)`, and catch `ServiceResponseError` as well as `CosmosHttpResponseError` |

The signature is unchanged: `read_feed_ranges(*, force_refresh: bool = False, **kwargs)`.
The result type is `CosmosItemPaged` or `CosmosAsyncItemPaged`, which are
subclasses of v4's `ItemPaged` and `AsyncItemPaged`.

<a id="containerproxyget_latest_session_token"></a>

### `ContainerProxy.get_latest_session_token`

Suppose the customer app writes orders in one process and reads them in another.
After each write, the writer saves the feed range it wrote to and the session
token from the response. Before reading, the reader passes those saved pairs
and the feed range it wants to read, the target, to
`orders.get_latest_session_token(pairs, target)`. The call combines the saved
tokens into one string, which the reader passes as `session_token` on its next
read or query. That way the read sees those writes. For example, two saved
tokens `0:1#9` and `0:1#12` for the same range combine to `0:1#12`. On the async
client, `await` the call. This method is in preview. For the feed ranges to
save, see [`read_feed_ranges`](#containerproxyread_feed_ranges).

The call works only from the pairs it's given. It sends no request, so it can't
find newer writes, and it doesn't check that the pairs cover the whole target.
It ignores pairs whose range doesn't overlap the target. If none overlap, it
raises `ValueError`, as in v4.

| What changed | Why |
|---|---|
| A malformed token, such as `0:bad`, raises `ValueError` ("The session token does not contain a supported simple or vector token value.") when its range overlaps the target. v4 returned `0:bad` as the result. A malformed token whose range doesn't overlap the target is still ignored | A bad token is reported when it's combined, not passed on to a later read |
| A target that isn't a feed-range dictionary, such as a string, raises `TypeError`. v4 crashed with `AttributeError: 'str' object has no attribute 'get'` | v4's error was an internal failure, not a check |
| Combining vector tokens of the same version with different region IDs raises `ValueError`. v4 raised `CosmosHttpResponseError` with status 500 | The input tokens are incompatible; no request was sent |

The signature is unchanged.

<a id="containerproxyfeed_range_from_partition_key"></a>

### `ContainerProxy.feed_range_from_partition_key`

For an `orders` container partitioned by `/customerId`,
`orders.feed_range_from_partition_key("customer-17")` returns that customer's
feed range, not their orders. On the async client, await the call. For how to
use the returned range unchanged, see [`read_feed_ranges`](#containerproxyread_feed_ranges).
As before, `None` means the key field is JSON null; an empty mapping such as
`{}` means the field is missing. The method takes only `partition_key`.
It can request container metadata, so it can time out or return a service error
even though it does not read any orders.

**What changed on containers with the older partition-key format (`version=1`)?** Previously,
a query using the range for the integer `-42` or `4294967297` could miss an
order stored under that key. It now finds the order, just as it does for
`-42.0` or `4294967297.0`. For `None`, the returned range also changed, but
a query using it still selects orders with a null key, not a missing key.

**What if the key has more than one field?** For a container partitioned
by customer and region, pass `["customer-17"]` for all of that customer's
regions or `["customer-17", "west"]` for just the west region. Previously,
passing `"customer-17"` alone produced a different range from passing the
one-element list. The two forms now produce the same range, but callers should
use the list when they mean a prefix.

<a id="containerproxyis_feed_range_subset"></a>

### `ContainerProxy.is_feed_range_subset`

Suppose the customer app gives each worker one range from
[`read_feed_ranges`](#containerproxyread_feed_ranges), and a new order arrives
for `customer-17`. To find the worker that owns that customer, the app asks
each worker's range:
`orders.is_feed_range_subset(worker_range, orders.feed_range_from_partition_key("customer-17"))`.
The call returns `True` when the whole second range fits inside the first, so
exactly one worker gets `True`. On the async client, `await` the call. The SDK
compares the two ranges itself; it doesn't send a request for the comparison.

```python
owner = [r for r in worker_ranges
         if orders.is_feed_range_subset(r, orders.feed_range_from_partition_key("customer-17"))]
```

Ranges returned by the SDK, including ranges saved from v4, give the same
answers as in v4.

| What changed | Why |
|---|---|
| A range with an extra field, such as an app label next to `Range` or inside it, raises `ValueError`. So does a range with a missing field. v4 ignored extra fields and answered, and raised `KeyError` for a missing one | The SDK doesn't guess which fields belong to the range. Keep app labels outside the range dictionary |
| A range that isn't a dictionary, an inclusion flag that isn't `True` or `False`, or a bound that isn't a string raises `TypeError`. v4 treated `"true"` and `1` as `True` and answered, and raised `AttributeError` for the others | v4's `AttributeError` was an internal failure, not a check |
| A bound that isn't hexadecimal, such as `"GG"`, a bound with an odd number of digits, such as `"3"`, or a range whose `min` is greater than its `max` raises `ValueError`. v4 answered anyway. For example, it reported the reversed range `7F`..`3F` as inside the full range | These ranges don't name any part of the container, so any answer would be wrong |

The signature is unchanged.

<a id="apis-not-in-this-preview"></a>

## APIs not in this preview

These v4 APIs are removed from vNext, or are not available in this preview yet. Each entry says what the customer app should do instead.

<a id="cosmosclientget_database_account"></a>

### `CosmosClient.get_database_account`

**Removed.** In v4, `client.get_database_account()` returned a
`DatabaseAccount` object describing the account: its read and write regions,
its default consistency, and whether it accepts writes in more than one region.
In vNext, calling `client.get_database_account()` raises `AttributeError` on
both clients, and the message points to Azure's management API. Importing
`DatabaseAccount` from `azure.cosmos` or `azure.cosmos.documents` raises
`ImportError`.

**Why**

These are account settings, not database or item data. SDKs built on the Rust
driver keep account settings off their public API so that the API stays
focused on working with data. The settings are not hidden: they remain
available through Azure's management API. If customers need them from this
client, support can be added to the Rust driver later.

**What customers use instead**

To read those settings, use `azure-mgmt-cosmosdb`. Its `get` method returns
`DatabaseAccountGetResults`, not the v4 `DatabaseAccount` type:

```python
from azure.identity import DefaultAzureCredential
from azure.mgmt.cosmosdb import CosmosDBManagementClient

management_client = CosmosDBManagementClient(
    DefaultAzureCredential(), subscription_id="<subscription-id>"
)
account = management_client.database_accounts.get(
    resource_group_name="orders-resources", account_name="orders-account"
)
```

This package signs in with Microsoft Entra ID; it does not accept the account key.

<a id="databaseproxyread_offer"></a>
<a id="containerproxyread_offer"></a>

### `read_offer` (database and container)

In v4, `read_offer()` was an old name for `get_throughput()`, on both
`DatabaseProxy` and `ContainerProxy`. It issued a `DeprecationWarning`
("read_offer is a deprecated method name, use get_throughput instead"), then
called `get_throughput()` with the same arguments and returned its result.
Only the synchronous client had it.

| What changed | Why |
|---|---|
| **Removed.** Looking up `read_offer` raises `AttributeError` on both proxies and both clients, and the message says to use `get_throughput()` instead. Replace `orders.read_offer()` with `orders.get_throughput()`; it returns the same result | v4 had already marked the name deprecated, and it did nothing beyond calling `get_throughput()` |

<a id="containerproxyscripts"></a>

### `ContainerProxy.scripts`

In v4, `container.scripts` gave the app a `ScriptsProxy`: one object for
managing code that the service stores with a container and runs inside the
database. It covered three kinds:

- **Stored procedures:** JavaScript functions the app calls by name, for example
  to update several orders in one step. `execute_stored_procedure` ran them.
- **Triggers:** JavaScript that runs before or after an item write, when the
  write asks for it. For example, a trigger can stamp a `createdAt` field.
- **User-defined functions (UDFs):** JavaScript functions used inside a query,
  for example `SELECT VALUE udf.band(c.total) FROM c`.

For each kind, the proxy could list, query, read, create, replace, and delete
definitions.

| What changed | Why |
|---|---|
| Removed. `container.scripts` raises `AttributeError` on both clients, and nothing is sent. The message says stored procedures, triggers, and user-defined functions are not supported in vNext. `ScriptsProxy`, `TriggerType`, and `TriggerOperation` are no longer exported. | vNext does not manage stored procedures, triggers, or user-defined functions. [Script APIs removed in vNext](#script-apis-removed-in-vnext) |

<a id="containerproxyis_system_key"></a>

### `ContainerProxy.is_system_key`

In v4, `container.is_system_key` answered one question: does this container's
definition say `"systemKey": true`? It returned `True` or `False`. On first use
it read the container's properties from the service and remembered the answer.
On the async client it had to be awaited: `await container.is_system_key`.

The answer matters for items stored without a partition-key value. For example,
a shop order saved with no `_partitionKey` field. To reach such an item, the app
passes `NonePartitionKeyValue`, and v4 used this flag to decide what to send:
an empty key on a system-key container, and "undefined" on any other container.

| What changed | Why |
|---|---|
| Removed. `container.is_system_key` raises `AttributeError` on both clients, and nothing is sent. The message says these containers are not supported and shows how to read the flag: `container.read()["partitionKey"].get("systemKey", False)`. | vNext does not support system-key containers, so it has no use for this check. Removing the check does not make such a container supported or migrate its data. See [older containers](#older-containers-need-their-existing-partition-key-representation) |

<a id="user-and-permission-apis-omitted-in-vnext"></a>

### User and permission APIs removed in vNext

In v4, the shop could give a store manager read access to the `orders`
container and nothing else. The customer app created a Cosmos user `store-7`
with `create_user`, gave it a read permission on `orders` with
`create_permission`, and handed the manager the permission's resource token.
The manager's app then signed in with that token instead of the account key.

vNext doesn't support this. The Rust driver signs requests only with an account
key or a Microsoft Entra credential, and it has no operations on users or
permissions. To give each person or service limited access, give each one a
Microsoft Entra identity and grant it access in Azure; the SDK doesn't manage
that access. Users and permissions that v4 created stay in the account, but
vNext can't read, change or delete them. For signing in with a resource token,
see [`CosmosClient` construction](#cosmosclient-construction).

| What changed | Why |
|---|---|
| The `DatabaseProxy` user methods in the table below are gone from both clients. Looking one up raises `AttributeError`, for example: "'DatabaseProxy' object has no attribute 'list_users'. Cosmos DB users and permissions are not supported in vNext." | The message says why the method is gone, not only that it's missing |
| `UserProxy`, `Permission` and `PermissionMode` are gone. Importing them from `azure.cosmos`, `UserProxy` from `azure.cosmos.aio`, or `PermissionMode` from `azure.cosmos.documents` raises `ImportError` | With no users or permissions, these types have nothing to describe |
| Passing `resource_token_expiry_seconds` to a call such as `read_item` or `query_items` raises `TypeError`. v4 accepted it and sent it to the service backend | The service backend uses it only when the app reads a permission, to set how long the returned resource token lasts. vNext reads no permissions |

| API group | Methods removed from both clients |
|---|---|
| Cosmos database users (`DatabaseProxy`) | <a id="databaseproxylist_users"></a>`list_users`, <a id="databaseproxyquery_users"></a>`query_users`, <a id="databaseproxyget_user_client"></a>`get_user_client`, <a id="databaseproxycreate_user"></a>`create_user`, <a id="databaseproxyupsert_user"></a>`upsert_user`, <a id="databaseproxyreplace_user"></a>`replace_user`, <a id="databaseproxydelete_user"></a>`delete_user` |
| Cosmos database users (`UserProxy`) | <a id="userproxyread"></a>`read` |
| Cosmos resource permissions (`UserProxy`) | <a id="userproxylist_permissions"></a>`list_permissions`, <a id="userproxyquery_permissions"></a>`query_permissions`, <a id="userproxyget_permission"></a>`get_permission`, <a id="userproxycreate_permission"></a>`create_permission`, <a id="userproxyupsert_permission"></a>`upsert_permission`, <a id="userproxyreplace_permission"></a>`replace_permission`, <a id="userproxydelete_permission"></a>`delete_permission` |

### Conflicts

<a id="containerproxylist_conflicts"></a>
<a id="containerproxyquery_conflicts"></a>
<a id="containerproxyget_conflict"></a>
<a id="containerproxydelete_conflict"></a>

Suppose the shop's account accepts writes in two regions, and a cashier in each
region changes the same order at the same moment. The service backend must keep
one version. By default, the last write wins. If the `orders` container uses
the `Custom` conflict-resolution policy, the service backend runs a merge
procedure the app registered. If there is no procedure, or it fails, the
service backend saves the competing versions as **conflicts**. In v4, the
customer app read them with `orders.list_conflicts()` or `query_conflicts`,
fixed the order, and removed each conflict with `delete_conflict`.

vNext doesn't have these methods yet; they're planned for general
availability. vNext still sets the policy itself:
`create_container(..., conflict_resolution_policy=...)` works as in v4.

| What changed | Why |
|---|---|
| `list_conflicts`, `query_conflicts`, `get_conflict` and `delete_conflict` are gone from `ContainerProxy` on both clients. Looking one up raises `AttributeError`: "'ContainerProxy' object has no attribute 'list_conflicts'. Conflict APIs are not available in this vNext preview. They are planned for general availability." | The Rust driver has no conflict operations yet. The message says the methods are coming, not only that they're missing |

An app that uses the `Custom` policy should keep handling conflicts on v4 until
these methods ship. vNext can't register a merge procedure either; see
[Script APIs](#script-apis-removed-in-vnext).

<a id="script-apis-omitted-in-vnext"></a>

### Script APIs removed in vNext

<a id="stored-procedures"></a>
<a id="triggers"></a>
<a id="user-defined-functions"></a>

[`ContainerProxy.scripts`](#containerproxyscripts) explains the three kinds of
script and why `container.scripts` is gone. This section lists every v4 script
method, and what changes for item calls that ran triggers.

Suppose the shop has a trigger `stampCreatedAt` that adds a `createdAt` field,
and a UDF `tax` that doubles a total. In v4 the customer app wrote
`orders.upsert_item(order, pre_trigger_include="stampCreatedAt")`. In vNext
that call raises before anything is sent, so the app must set `createdAt`
itself. The query `SELECT c.id, udf.tax(c.total) AS t FROM c` still works in
vNext, because the service backend runs the UDF. vNext can't create, change
or delete it; the app manages it with v4.

| What changed | Why |
|---|---|
| The 19 methods below are gone on both clients | The Rust driver has no stored-procedure, trigger or UDF operations for the SDK to call |
| `pre_trigger_include` and `post_trigger_include` raise `TypeError` on every item call, and nothing is sent. The message is "pre_trigger_include is not supported: triggers are excluded from this SDK." This includes `None`, which in v4 meant "no trigger" | The Rust driver has no way to send trigger names. Raising stops a write from going through without a trigger the app relies on |
| `initial_headers` containing any trigger header raises the same `TypeError`: `x-ms-documentdb-pre-trigger-include`, `x-ms-documentdb-post-trigger-include`, `x-ms-documentdb-pre-trigger-exclude` or `x-ms-documentdb-post-trigger-exclude`. v4 accepted them | Same reason. Headers can't be used to get around it |

| API group | Methods unavailable on both clients |
|---|---|
| Stored procedures (`ScriptsProxy`) | <a id="scriptsproxylist_stored_procedures"></a>`list_stored_procedures`, <a id="scriptsproxyquery_stored_procedures"></a>`query_stored_procedures`, <a id="scriptsproxyget_stored_procedure"></a>`get_stored_procedure`, <a id="scriptsproxycreate_stored_procedure"></a>`create_stored_procedure`, <a id="scriptsproxyreplace_stored_procedure"></a>`replace_stored_procedure`, <a id="scriptsproxydelete_stored_procedure"></a>`delete_stored_procedure`, <a id="scriptsproxyexecute_stored_procedure"></a>`execute_stored_procedure` |
| Triggers (`ScriptsProxy`) | <a id="scriptsproxylist_triggers"></a>`list_triggers`, <a id="scriptsproxyquery_triggers"></a>`query_triggers`, <a id="scriptsproxyget_trigger"></a>`get_trigger`, <a id="scriptsproxycreate_trigger"></a>`create_trigger`, <a id="scriptsproxyreplace_trigger"></a>`replace_trigger`, <a id="scriptsproxydelete_trigger"></a>`delete_trigger` |
| User-defined functions (`ScriptsProxy`) | <a id="scriptsproxylist_user_defined_functions"></a>`list_user_defined_functions`, <a id="scriptsproxyquery_user_defined_functions"></a>`query_user_defined_functions`, <a id="scriptsproxyget_user_defined_function"></a>`get_user_defined_function`, <a id="scriptsproxycreate_user_defined_function"></a>`create_user_defined_function`, <a id="scriptsproxyreplace_user_defined_function"></a>`replace_user_defined_function`, <a id="scriptsproxydelete_user_defined_function"></a>`delete_user_defined_function` |
