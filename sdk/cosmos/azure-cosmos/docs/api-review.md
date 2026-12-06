# Python Cosmos DB SDK - Public API changes for review

This document covers customer-visible API changes. **v4** is the previous
major release of the Azure Cosmos DB Python SDK. **vNext** is the release
under review.

## Contents

- [Summary for reviewers](#summary-for-reviewers)
- [Rules shared across APIs](#rules-shared-across-apis)
  - [Options a call doesn't support](#unsupported-settings)
  - [Timeouts](#timeout-settings-are-explicit-about-their-scope)
  - [Response hook and response headers](#response-hook-rules)
  - [Logging](#logging)
  - [Tracing span names](#request-attempt-spans-retain-customer-tracing-attributes)
  - [Custom headers that the SDK also sets](#sdk-set-headers)
  - [Conditions (`If-Match` and `If-None-Match`)](#conditional-requests)
  - [Priority](#priority)
- [Client setup and navigation](#client-setup-and-navigation)
  - [`CosmosClient(...)`](#cosmosclient-construction) - Creating a Cosmos client
  - [`CosmosRuntime` and `ConnectionPoolOptions`](#cosmos-runtime) - Connection settings that clients can share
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
  - [`ContainerProxy.query_items`](#containerproxyquery_items) - Querying items
  - [`ContainerProxy.query_items_change_feed`](#containerproxyquery_items_change_feed) - Polling item changes
  - [`ContainerProxy.upsert_item`](#containerproxyupsert_item) - Creating or replacing an order
  - [`ContainerProxy.replace_item`](#containerproxyreplace_item) - Replacing an existing order
  - [`ContainerProxy.delete_item`](#containerproxydelete_item) - Deleting one order
  - [`ContainerProxy.delete_all_items_by_partition_key`](#containerproxydelete_all_items_by_partition_key) - Deleting all orders for one partition key
  - [`ContainerProxy.patch_item`](#containerproxypatch_item) - Patching an order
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

The release plan is an opt-in `5.0.0b1` preview of `azure-cosmos`, with v4
remaining the stable release.

The [conflict APIs](#conflicts) (`list_conflicts`, `query_conflicts`,
`get_conflict` and `delete_conflict`) are not in this preview. They are
planned for general availability.

[User and permission APIs](#user-and-permission-apis-removed-in-vnext) and
[stored procedures, triggers and user-defined function management](#script-apis-removed-in-vnext)
are not supported in vNext at this time. 
Queries can still call user-defined functions that already exist on the
container, but the SDK can't create, change or delete them.

### Supported platforms

The release plan provides ready-to-install packages for these machines:

| Operating system | Processor |
|---|---|
| Windows | x64 and ARM64 |
| Linux with glibc 2.28 or later (for example Ubuntu, Debian or RHEL) | x64 and ARM64 |
| macOS | Apple Silicon (ARM64) |

It needs CPython 3.10 or later; v4 also supports Python 3.9. Intel Macs,
Alpine and other musl-based Linux, PyPy and 32-bit systems get no prebuilt
wheel. On those machines pip tries to build the package from the published
source package instead. That build compiles the Rust extension, needs a C
compiler and linker and access to crates.io, and can take 20 minutes or more.
This list applies to the preview and may change before general availability.

### Breaking changes at a glance

The table covers changes across APIs. For client settings, see
[`CosmosClient(...)`](#cosmosclient-construction).

| Change | Who is affected | What to do instead |
|---|---|---|
| An unsupported option raises `TypeError` before the request, even when set to `None` or `False`; v4 accepted many such options | Apps that pass options a call ignored | Remove the option. See the [table of options by API](#options-only-some-calls-accept). |
| A bad argument raises `TypeError` when its type is wrong and `ValueError` when its value is wrong | Apps that catch one specific exception for bad input | For example, `timeout="5"` raises `TypeError` and `timeout=0` raises `ValueError`. Fix the argument, or catch both. |
| `response_hook` must be a regular function, checked before the request. An `async def` hook raises `TypeError`; in v4 the request ran and the hook never ran. A value that can't be called also raises `TypeError`; v4 raised `TypeError` too, but after the request, so a write was already stored | Async apps with an `async def` hook, and apps that retry a write after a hook error | Use a regular function. [Details](#response-hook-rules) |
| Raw request and response hooks are removed, on the client and on each call | Apps that inspect or change raw HTTP traffic | Use `response_hook`, tracing or diagnostics. [Details](#raw-pipeline-hooks-are-removed) |
| Headers in `initial_headers` are now sent with the request; v4 never sent them | Apps that pass `initial_headers` | Check that each header is one you want the service to receive. `User-Agent`, `x-ms-version` and other headers the SDK sets keep the SDK's values; `Content-Type` keeps it only on queries and patch. [Details](#sdk-set-headers) |
| An If-Match or If-None-Match condition raises `TypeError` on calls where the service doesn't check it, and when two conditions conflict | Apps that pass a condition the service ignored, for example If-Match on a read | Remove the condition. Conditions keep working where the service checks them. [Details](#conditional-requests) |
| `read_timeout` is removed, on the client and on each call | Apps that limit how long a read waits for data | Use `timeout` for the whole call. [Details](#timeout-settings-are-explicit-about-their-scope) |
| `threshold_steps_ms` in `availability_strategy` is rejected | Apps that set a different delay for each extra region | Use one `threshold_ms` delay. [Details](#hedging-uses-one-threshold-not-progressive-threshold-steps) |
| Response header names are lowercase, standard HTTP headers such as `Date`, `Server` and `Content-Type` are no longer returned, and a new `x-ms-cosmos-sdk-diagnostics` entry appears | Apps that loop over header names, compare them exactly, or check them against an allowlist | Look headers up by name (lookups ignore case); allow the new entry. [Details](#success-responses-expose-selected-headers) |
| `session_token` on item calls is always sent. v4 sent it only on Session-consistency reads, queries and batches, and on writes for accounts with writes in more than one region. A malformed token v4 dropped, for example on a write, now fails with 400 | Apps that pass `session_token` to writes or to non-Session reads | Pass only tokens taken from a response, and only where the app needs to read its own writes. [Details](#removed-session-and-metrics) |
| After retries, an unavailable session, a write no region accepts, or an unreachable account raises 503 rather than v4's 404 or 403 | Apps that catch `CosmosResourceNotFoundError`, check for 403, or retry on 503 | Check `sub_status` to distinguish the three cases. [Status codes](#removed-session-and-metrics) |
| Partitionless containers (very old containers created without a partition key) are not supported | Apps using such containers | Stay on v4 for that container, or move its items to a container with a partition key. [Details](#older-containers-need-their-existing-partition-key-representation) |

<a id="shared-customer-visible-changes"></a>
<a id="rules-shared-by-many-apis"></a>
<a id="rules-for-every-call"></a>

## Rules shared across APIs

These rules apply across the API, on both the sync and async clients. API
sections don't repeat them. The examples use the shop's `orders` container.

<a id="unsupported-settings"></a>
<a id="options-that-dont-apply"></a>

### Options a call doesn't support

The customer app passes options to tell the SDK how to run a call. If vNext
can't do what an option asks on that call, the call raises `TypeError`.
The message need not name the keyword exactly as the app supplied it. This applies:

- to any value, including `None` and `False`;
- to the option given directly or inside `request_options` or `feed_options`;
- before any request is sent. Listings and queries raise when they are
  called, before the first page.

| What changed | Why |
|---|---|
| Options that v4 accepted and did nothing with now raise `TypeError`, even as `None` | If the app passes `no_response=True` to `delete_item`, it expects that option to do something. If the SDK did nothing with it, the app would believe the option was in effect when it wasn't. Raising at the call shows the mismatch once, when the app is upgraded |
| Removed options raise on every call, even as `None` | vNext has no way to do what they asked |
| An unknown operation keyword, such as `retry_writes`, raises `TypeError` before a request is sent. For listings and queries, the error is raised before the method returns a pager. For async operations that must be awaited, handle it around `await` | v4 could report the keyword from the HTTP library instead, and for listings and queries only when the app read the first page. See the separate rules for [client setup](#cosmosclient-construction) and [feed ranges](#containerproxyread_feed_ranges) |

<a id="options-removed-from-every-call"></a>

**Removed from every call.** These raise `TypeError` on every API, on
`CosmosClient(...)` and on `from_connection_string`, on both clients, even as `None`.

| Option | What to use instead |
|---|---|
| `retry_total`, `retry_connect`, `retry_read`, `retry_status`, `retry_backoff_factor`, `retry_backoff_max`, `retry_on_methods`, `retry_on_status_codes`, `retry_mode`, `retry_fixed_interval` and `connection_retry_policy`, also on the constructor and `from_connection_string`. On the client, so do `ConnectionRetryConfiguration` and a fixed retry interval on a `ConnectionPolicy` | Only throttling retries can be tuned, on the client: `retry_throttle_total` and the [throttle retry threshold](#throttle-threshold). Leaving these out uses the SDK's retries; it doesn't turn retries off. An app that needs its own retry decisions, such as no retry after a failed connection, has no replacement in this preview |
| `retry_write` | No per-call replacement. vNext can retry a write even when the first attempt may have reached the service |
| `connection_timeout` and `read_timeout`. On the client, also `request_timeout` and a `ConnectionPolicy.RequestTimeout` other than the default | Use `timeout` for the whole call. On a runtime, [`ConnectionPoolOptions`](#cosmos-runtime) sets `connection_timeout` for opening a connection and `data_http_request_timeout` for one data request attempt. Nothing replaces v4's `read_timeout` for waiting for data. See [timeouts](#timeout-settings-are-explicit-about-their-scope) |
| `proxies` | A proxy for the whole process or runtime. See [`CosmosClient(...)`](#cosmosclient-construction) |
| `stream` | Nothing. The SDK always returns the parsed result |
| `raw_request_hook`, `raw_response_hook` | `response_hook`, tracing or diagnostics. See [raw hooks](#raw-pipeline-hooks-are-removed) |
| `user_agent`. v4 added it to the User-Agent header | On the client, `user_agent_suffix`. Nothing per call |
| `pre_trigger_include`, `post_trigger_include` | Nothing. See [script APIs](#script-apis-removed-in-vnext) |
| `consistency_level`, `consistencyLevel` in `request_options` or `feed_options`, and an `x-ms-consistency-level` header in `initial_headers`. In v4, only `consistencyLevel` changed a read's consistency for that call; a per-call `consistency_level` raised `TypeError`, and the header was ignored | On a read, `read_consistency_strategy`; an unknown value raises `ValueError`. A consistency level doesn't map one-to-one to a read strategy, so vNext takes the strategy directly. A write, a batch or a throughput call has no read consistency to choose, and rejects `read_consistency_strategy` too. See [read strategy](#read-consistency-strategy) |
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
| `availability_strategy` | Only eligible reads can try a second region. See [which reads qualify](#hedging-uses-one-threshold-not-progressive-threshold-steps) |
| `no_response` | Only an item write returns a body that the app may want to skip |
| `populate_query_metrics` | Only a query has query metrics. See [below](#removed-session-and-metrics) |
| `session_token` | Only item calls use a session token. See [below](#removed-session-and-metrics) |
| `max_item_count` | It sets a page size, and only these calls return pages |

The v4 database and container throughput methods already rejected
`retry_write`, `availability_strategy` and `no_response` with `TypeError`.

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

A session token tracks writes to the items in one container. Like the Rust
SDK, both vNext clients send an explicit `session_token` on item reads,
queries and writes regardless of the consistency level. v4 sent it
only when the request used Session consistency and was a read, a query or a
batch, or a write on an account with writes in more than one region.
Otherwise v4 dropped it without an error. A token taken from a response still
works. A token v4 dropped now reaches the service, so a malformed one fails
with 400 on writes and on Eventual reads. When the replica can't serve a valid
token yet, the call raises `CosmosHttpResponseError` with status 503 and
sub-status 20310 after the SDK's retries; v4 raised
`CosmosResourceNotFoundError` (404, sub-status 1002). The same applies to two
other errors that remain after retries: a write no region accepts raises 503
with sub-status 20311, and an account the SDK can't reach raises 503 with
sub-status 20312. v4 raised 403 with sub-status 3 or 1008. These three final
status and substatus pairs also match the Rust SDK.

Database and container calls reject `session_token` (including `sessionToken`
in `request_options`); v4 accepted it.

`populate_query_metrics` asks the service backend for a query's cost
breakdown. Only `query_items` keeps it; see the
[option table](#options-only-some-calls-accept). v4 handled it differently
on each client:

<a id="populate-query-metrics-on-writes"></a>

| API | v4 sync | v4 async | vNext, both clients |
|---|---|---|---|
| `create_item`, `read_item`, `upsert_item`, `replace_item`, `delete_item` | Accepted the option and could send the query-metrics header, but these calls did not return query metrics. `True` warned on all five; `False` warned on all except `create_item` | `TypeError` | `TypeError` |
| `patch_item`, `execute_item_batch` | `TypeError` | `TypeError` | `TypeError` |
| `query_databases`, `query_containers`, `read_all_items` | Accepted, warned that it doesn't apply, and returned results | Returned a pager; `TypeError` when the app iterated it | `TypeError` when the method is called |
| `query_items_change_feed` | Returned a pager; `TypeError` when the app iterated it | Returned a pager; `TypeError` when the app iterated it | `TypeError` when the method is called |

In v4 sync it was also the first optional positional argument on all five item
calls in the first row, so `orders.upsert_item(order, False)` passed
`populate_query_metrics=False`. That call now raises `TypeError`; remove the
argument.

<a id="timeout-settings-are-explicit-about-their-scope"></a>
<a id="per-call-connection-timeout"></a>
<a id="create-item-operation-timeout"></a>
<a id="database-create-operation-timeout"></a>

### Timeouts

The shop's checkout page waits at most 10 seconds for an order to be saved.
`timeout` sets that limit for the whole call, in seconds, including retries.
Set it on the client as a default, or on one call. `None` uses the client's
default. On an item call, `timeout` also covers any container lookup the SDK
needs before the request.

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
a database, a container or throughput. See [`CosmosRuntime`](#cosmos-runtime)
for all settings.

| What changed | Why |
|---|---|
| `timeout` below 1 second raises `ValueError`. v4 accepted `0.5` | A subsecond limit cannot be expressed in vNext |
| `timeout=True` or `timeout=False` raises `TypeError`. v4 accepted `True`, and treated `False` as zero, so the call failed at once with `CosmosClientTimeoutError` | A timeout is a number of seconds |
| When one call sends more than one request, `timeout` covers all of them together. Examples: `create_container_if_not_exists` (read, create, any reread) and `create_container` with a global secondary index (GSI) whose source container is given by id (source read, create). A timeout doesn't undo a create the service already received: the container may exist. Calling `create_container_if_not_exists` again returns it | v4 gave the get-or-create read and create their own `timeout` each, and didn't apply it to the GSI source read at all. A v4 call could take longer than asked, and could succeed where vNext now times out |
| `database.read(request_options={"timeout": 2})` raises `TypeError` in this preview. In v4 the read ran without applying the two-second limit | To limit the read to two seconds, use `database.read(timeout=2)` |

<a id="create-item-callback-validation"></a>
<a id="response-hook-rules"></a>

### Response hook and response headers

`response_hook` lets the customer app see each response, for example to log
the request charge of every order write. It must be a regular function, on
both the sync and async clients. An `async def` hook, or a value that can't be
called (such as a string or `False`), raises `TypeError` before the SDK sends the request.
In v4, an `async def` hook was called but never awaited, so it never ran. A
value that can't be called raised `TypeError` only after the request, so a
write was already stored.

Pass `response_hook` to the operation, not to
[`CosmosClient(...)`](#cosmosclient-construction).

A regular function such as `lambda h, b: log_charge(h, b)` is different: if it
returns a coroutine, the SDK raises `TypeError` after receiving the response.
A successful write is not rolled back. Don't retry a write solely because its
response hook failed.

Where v4 passed `None` as the result, vNext passes an empty `dict` or
`CosmosDict`: after an item write with `no_response=True`, and after a read
of an unchanged item (304). Check `if not result` instead of
`if result is None`. Where the hook's arguments changed, the API section says
so. For listings and queries, see
[page-hook timing and errors](#database-list-response-hooks).

<a id="success-responses-expose-selected-headers"></a>

**Response headers.**

The customer app reads response headers with `get_response_headers()` or in
`response_hook`, for example to record `x-ms-request-charge` for each order.
Lookups ignore case in both versions, so
`headers.get("x-ms-global-Committed-lsn")` still works.

| What changed | Why |
|---|---|
| Header names are lowercase. For example, `x-ms-global-Committed-lsn` becomes `x-ms-global-committed-lsn` | Lookups ignore case; apps that iterate or compare names see the new spelling |
| `x-ms-gatewayversion` and `x-ms-serviceversion` are still available when returned. Headers such as `Date`, `Server`, `Content-Type`, `Cache-Control`, `Content-Location`, `Pragma`, `Transfer-Encoding` and `Access-Control-*` are no longer exposed | Don't depend on the result containing every HTTP response header |
| A new entry, `x-ms-cosmos-sdk-diagnostics`, holds a short summary of the call: how long it took, how many requests were sent and their cost. The SDK adds it; the service backend did not send it | It lets the app see what one call cost without turning on tracing. Treat it as text to read, not a format to parse. Apps that check headers against an allowlist must allow it |

<a id="logging"></a>

### Logging

| What changed | Why |
|---|---|
| With `enable_diagnostics_logging=True`, the SDK logs one INFO record per call, or per page for listings and queries, including service errors. Its `diagnostics` field holds the same summary as `x-ms-cosmos-sdk-diagnostics`. With `logging_enable=True` alone, the same record is logged at DEBUG. The logger is the client's `logger`, or `azure.cosmos.diagnostics` if none is given | A call summary replaces v4's logs of client settings, HTTP requests and responses |

<a id="request-attempt-spans-retain-customer-tracing-attributes"></a>

### Tracing span names

| What changed | Why |
|---|---|
| `network_span_namer` raises `TypeError` on the constructor, `from_connection_string` and every call, even as `None`. In v4 it worked only when azure-core tracing was turned on; with tracing off (the default), it raised `TypeError` on the constructor and on calls. Spans for each request keep the name `cosmosdb.request` | There is no replacement for renaming spans. To label them, set `tracing_attributes` on the client |

<a id="sdk-set-headers"></a>

### Custom headers that the SDK also sets

`initial_headers` accepts the headers in the table below in any
capitalization. If the same header is given more than once in different
capitalization, the last one is used. Which value is sent depends on the header:

| Header | Value sent |
|---|---|
| `Accept`, `Cache-Control`, `User-Agent`, `x-ms-version` | Always the SDK's value. |
| `Authorization`, `x-ms-date` | Always the SDK's value. The SDK sets them when it signs the request. |
| `Content-Type` | The SDK's value for queries and patch. For other calls, the app's value. |

For example, `initial_headers={"x-ms-version": "2018-12-31"}` still sends the
SDK's version. A `Content-Type` that the app sets on a write is sent as given,
and the service decides how to read the body. For example,
`application/query+json` on `create_item` makes the service reject the write.
To add an application label to `User-Agent`, set `user_agent_suffix` on the
client.

The table applies to item calls, listings, queries and the change feed, on
both clients.

**Named options win over the same header.** When a named option and the
header it controls are both set, the named option's value is used, whichever
comes first. A named option set to `None` counts as not set, so the header is
used. For example, `max_item_count=2` with
`initial_headers={"x-ms-max-item-count": "5"}` returns pages of 2 items.

**Session token.** On item calls, an `x-ms-session-token` header in
`initial_headers` is used like `session_token`; if both are set,
`session_token` wins. On `DatabaseProxy.read` the header had no visible
effect.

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

**Why some conditions raise `TypeError`.** For one of two reasons:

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
same value. The value that is checked is the value the request uses,
whichever form it came from, so other headers or options cannot remove it. A condition keyword (`etag`, `match_condition`, `if_match`,
`if_none_match` or `access_condition`) set to `None` counts as not set, on
every call. Inside `request_options` or `feed_options`, an `accessCondition`
key follows the rule for other keys there: a call that does not support it
raises `TypeError`, even for `None`. An incomplete condition keeps its own error on calls that accept a condition:
for example, `etag` without `match_condition` raises `ValueError` on
`read_item`.

**Batches.** These rules cover the arguments of the `execute_item_batch` call
itself. A condition on one entry of the batch is a separate setting, given as
`if_match_etag` in the entry's options. It is accepted on `upsert`, `replace`,
`patch` and `delete` entries; anywhere else it raises `TypeError`. See
[batches](#containerproxyexecute_item_batch).

**Changes from v4**

| What changed | Why |
|---|---|
| A condition on a call in the `TypeError` cells raises. v4 accepted it, and the service ignored it. For example, `IfMissing` on an existing item still upserted it, and `IfMissing`, or `IfModified` with the current ETag, still replaced, patched or deleted it | A condition that is silently ignored looks like a check but isn't one. To create only, use `create_item`. To guard against changes since the read, use `IfNotModified` with the ETag; on an upsert, a missing item is still created |
| `etag` or `match_condition` given alone raises `TypeError` on calls in the `TypeError` cells. v4 raised `ValueError` ("'etag' specified without 'match_condition'."). Given together, v4 didn't check them: `read_items`, `read_all_items` and `query_items` ran unconditionally. On `execute_item_batch` and `delete_all_items_by_partition_key`, v4 warned that they were ignored, yet still sent `If-Match` for the partition-key delete, and a batch with an outdated ETag still ran | Same reason. For a batch, put the condition on each entry |
| `create_container(match_condition=MatchConditions.IfMissing)` raises `TypeError` before sending. v4 sent it; the container was created, but the call then failed with `KeyError` because the response had no body | The service does not check conditions on a create |
| A condition in `initial_headers` is honored where the call accepts conditions. v4 did not send `initial_headers` | Every form of a condition follows the same rule |
| An empty condition, such as `if_match=""`, raises `ValueError` before sending. v4 sent the call without the condition | A call the app meant to protect must not run unprotected |
| A condition in `feed_options` is used even when `request_options` is also given. v4 ignored `feed_options` then, and a delete with an outdated ETag removed the item | Same reason |
| Different values for the same condition, or If-Match together with If-None-Match, raise `TypeError`. In v4, one value replaced the other without an error | The call cannot tell which condition the app meant |

<a id="priority"></a>

### Priority

| What changed | Why |
|---|---|
| A `priority` other than high or low, in any capitalization, raises `ValueError` before sending, on every call that takes it. A client-level `priority` is checked in `CosmosClient(...)`. v4 sent a value such as `"Medium"`, and the service returned 400 on every request. `"low"` or `"LOW"` is sent as `"Low"`, as in v4 | The mistake is caught without a call to the service |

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
token credential. The async client also accepts a sync token credential. The rules below
apply to [`from_connection_string`](#cosmosclientfrom_connection_string).

**Settings on `CosmosClient`**

| What changed | Why |
|---|---|
| Neither constructor contacts the account. In v4, only the sync constructor did: a wrong key raised 401 there, and a short `timeout` could expire there. To keep a sync startup check, make a request after creating the client and handle the error there | Sync and async construction now behave the same. Entering `async with` is separate: in both versions, a wrong key raises 401 on entry. Without `async with`, it raises 401 on the first async request |
| Credential mistakes are caught before any request. A blank key raises `ValueError`; a number or a non-string `masterKey` raises `TypeError`; an async credential on the sync client raises `TypeError`. v4 got 401 from the service backend for a blank key and raised `AttributeError` for an async credential | The error names the mistake |
| Resource tokens are not supported. A credential with `resourceTokens` or `permissionFeed`, or a list of permissions, raises `ValueError`, even alongside `masterKey` | Use an account key or Microsoft Entra credential. Switching credentials does not preserve a resource token's per-user access rules |
| `retry_throttle_backoff_max` is renamed `throttle_retry_wait_threshold_seconds`. The old name raises `TypeError` naming the new one, even as `None` or alongside the new name | Keep the same value. The new name gives the unit and says it's a [threshold, not a hard limit](#throttle-threshold) |
| General retry settings such as `retry_total` are removed | Only throttling retries can be tuned. See [removed options and replacements](#options-removed-from-every-call) |
| `connection_timeout` and `request_timeout` are rejected on the client | Use `timeout` for the whole call or `ConnectionPoolOptions` for a connection or a single attempt. See [timeouts](#timeout-settings-are-explicit-about-their-scope) |
| `consistency_level` is removed | Use [`read_consistency_strategy`](#read-consistency-strategy) to choose how reads see recent writes |
| `proxies`, `proxy_config`, `connection_verify`, `ssl_config`, `connection_cert` and `transport` raise `TypeError`, even as `None`. So do `ProxyConfiguration`, `SSLConfiguration` and `DisableSSLVerification` on a `ConnectionPolicy`. The `ProxyConfiguration` and `SSLConfiguration` classes are gone | Custom certificates and transports have no replacement in this preview |
| Proxies set in the environment, such as `HTTPS_PROXY`, are ignored by default; v4 used them. To use one for every client in the process, also set `AZURE_COSMOS_CONNECTION_POOL_IS_PROXY_ALLOWED=true`. For selected clients, pass `runtime=CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=True))`. See [`CosmosRuntime`](#cosmos-runtime) | Apps that require a proxy must explicitly enable it |
| Passing either `enable_endpoint_discovery` or `multiple_write_locations` raises `TypeError`, even for `False` or `None`. Explicitly setting `EnableEndpointDiscovery` or `UseMultipleWriteLocations` on a `ConnectionPolicy` also raises `TypeError` | Omit both settings. The SDK discovers the account's regions and uses its write configuration. `preferred_locations` and `excluded_locations` guide routing; they do not change which regions are writable |
| `user_agent_overwrite` and `availability_strategy_executor` raise `TypeError` on both clients, even as `None` | See [unsupported settings](#unsupported-settings) |
| A bad `user_agent_suffix`, longer than 25 characters or containing anything other than ASCII letters, digits, `-`, `_`, `.` or `~`, raises `ValueError` during construction. v4 accepted it | The suffix is added to every request's User-Agent, so it is checked once, up front |
| A constructor `response_hook` raises `TypeError`, even as `None`. v4 sync called the hook once during setup, never for operations. On v4 async, entering `async with` raised `TypeError`; without `async with`, the hook was never called | Pass the [hook](#response-hook-rules) to the operation instead |
| Both clients raise `TypeError` for an unknown keyword before contacting the account. v4 sync raised `TypeError` while contacting the account. v4 async raised it on entering `async with` and otherwise ignored the keyword | Correct misspellings such as `preferred_location` instead of `preferred_locations` |
| New settings: `read_consistency_strategy`, `throttle_retry_wait_threshold_seconds`, `runtime` (connection settings that several clients can share), `utf8_decoding_mode` (`"Strict"` rejects invalid UTF-8 in responses, `"Lossy"` replaces it) and `tracing_attributes` (labels added to each request's tracing span). v4 sync raised `TypeError` for them | |

<a id="read-consistency-strategy"></a>

**Choosing how reads see recent writes.** With
`read_consistency_strategy="Session"` on the client, the shop's reads of
`order-42` use Session unless a read passes another value. `"Default"` on one
read uses the account's default for that read only. Leaving it out, or passing
`None`, on both the client and the read also uses the account default.

The names are `Default`, `Eventual`, `Session`, `LatestCommitted` and
`GlobalStrong`. Another name raises `ValueError`; a value that isn't a string
or `None` raises `TypeError`.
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

<a id="closed-client"></a>

**Closing the client.** Close the client when the app is done using it.
If the app tries to send another request after `close()`, vNext raises
`RuntimeError` instead of v4's `ValueError`. Closing the client does not
cancel a request already in progress.

<a id="raw-pipeline-hooks-are-removed"></a>

**Raw request and response hooks.**

In v4, `raw_request_hook` and `raw_response_hook` let the customer app see or
change each HTTP request and response. Both hooks are
[removed](#options-removed-from-every-call).

To read a response, use the result, its response headers or
[`response_hook`](#response-hook-rules). To investigate requests, use tracing
or diagnostics.

<a id="cosmos-runtime"></a>

### `CosmosRuntime` and `ConnectionPoolOptions` (new)

A runtime holds the network connections and their settings. Several clients,
sync or async, can share one. Both types are new in `azure.cosmos`.

```python
ConnectionPoolOptions(*, connection_timeout=None, data_http_request_timeout=None,
                      metadata_http_request_timeout=None, idle_connection_timeout=None,
                      max_idle_connections_per_endpoint=None, proxy_allowed=None)

CosmosRuntime.create(*, connection_pool=None) -> CosmosRuntime
await CosmosRuntime.create_async(*, connection_pool=None) -> CosmosRuntime
```

| Rule | Detail |
|---|---|
| `create()` blocks until the runtime is ready. In async code, use `await create_async()` | Either kind of runtime works with both sync and async clients |
| `CosmosRuntime()` raises `TypeError` | Use `create()` or `create_async()` |
| A runtime has no `close()`. Closing a client doesn't affect other clients that share its runtime | |
| A client created without `runtime` uses a default runtime with default settings, shared by all such clients | |
| `ConnectionPoolOptions` can't be changed after it is created. A setting left as `None` uses its environment variable, then the default. A wrong type raises `TypeError`; a value out of range raises `ValueError` | `connection_timeout`: 0.1–6 s, default 5. `data_http_request_timeout`: at least 0.1 s, default 6. `metadata_http_request_timeout`: 0.1–65 s, default 65. `idle_connection_timeout`: at least 300 s; unset, idle connections close after 90 s. `max_idle_connections_per_endpoint`: 10–64000, default 1000 (10000 if HTTP/2 is turned off). `proxy_allowed`: default `False` |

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
| Connection string contains an empty account key and no separate credential | `ValueError` instead of a later authentication failure (401). A missing endpoint or missing required key already raised `ValueError` in v4. |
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

An empty ID, as `""` or `{"id": ""}`, raises `ValueError` when the proxy is
created. v4 returned a proxy, and the error came only on the first call that
used it. With an empty database ID, `database.read()` raised `ValueError` and
container calls returned 400 ("Request url is invalid"). With an empty
container ID, the call returned 401, suggesting a credential problem.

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
with that database.

**Arguments**

| What changed | Why |
|---|---|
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
the call returns a `DatabaseProxy`.

The [`create_database` argument and throughput rules](#cosmosclientcreate_database) apply here too.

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
| `query=None` returns every database. With `parameters` (even `[]`) it raises `ValueError` when the method is called | v4 sync ignored the parameters and returned every database. v4 async raised `ValueError` when the first page was read. To list databases, use `list_databases()` |

<a id="database-query-parameters"></a>

| Query parameters: what changed | Why |
|---|---|
| Parameters are checked when the method is called. A `parameters` value that isn't a list, or an entry that isn't a dictionary, raises `TypeError`. A name without `@`, keys other than `name` and `value`, or parameters given both inside a query dictionary and in `parameters` raise `ValueError` | v4 sent them as given. The service rejected most at the first page, and an extra key was silently ignored |

<a id="database-query-settings"></a>

| Settings: what changed | Why |
|---|---|
| `enable_cross_partition_query` raises `TypeError`, including `None`, and also as `enableCrossPartitionQuery` in `request_options` | It changed nothing for database queries. v4 sync accepted and ignored it; v4 async failed at the first page with an HTTP-library error |
| `content_type` raises `TypeError` | v4 sent it as the request's `Content-Type`, and the service rejected the query (400) at the first page |

These `list_databases` rows apply unchanged:
[response hook](#database-list-response-hooks),
[`max_item_count`](#database-list-arguments),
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
| Conditional delete with If-Match (`etag` with `match_condition=MatchConditions.IfNotModified`, or `if_match`) works as in v4, without v4's warning that `etag` and `match_condition` are "always ignored". An `If-Match` header in `initial_headers` is now checked too; v4 didn't send it and deleted the database. If-None-Match (including `MatchConditions.IfModified`) raises `TypeError`; v4 deleted the database | The v4 warning was false: v4 sent the `etag` condition. The service checks If-Match on a delete but ignores If-None-Match. See [conditions](#conditional-requests) |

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

<a id="database-read-response-hooks"></a>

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
| A missing or duplicated `id` or `partition_key` raises a `TypeError` naming `create_container`. v4 raised `KeyError` for a missing one | The same error Python raises for any function |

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

The [`create_container` argument rules](#container-create-arguments)
apply here too. They're checked before the first
read, so a bad argument raises even when the container already exists.

<a id="container-get-or-create-changes"></a>

| What changed | Why |
|---|---|
| If another caller creates the container first, vNext tries to read and return that container rather than create it again. The read can still fail or time out | v4 raised `CosmosResourceExistsError`, so two copies of an app starting together could fail setup even though the container existed |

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
with an `id`.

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
[`get_database_client`](#cosmosclientget_database_client).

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
apply, with two differences:

| What changed | Why |
|---|---|
| `""` or only spaces raises `ValueError` when the method is called | v4 failed at the first page with a service syntax error. Unlike databases, v4 sync didn't return every container |
| `query=None` with `parameters`, even `[]`, raises `ValueError` when the method is called | Both v4 clients raised `ValueError` when the first page was read. Unlike `query_databases`, v4 sync did not ignore the parameters |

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

Replaces the settings of an existing container.

```python
container = await database.replace_container("orders", PartitionKey(path="/tenant"), default_ttl=86400)
```

**What changed for callers**

Omitting `container` raises `TypeError` in vNext. With `partition_key` supplied,
v4 raised `TypeError` on the sync client and `KeyError` on the async client.
With both arguments omitted, both v4 clients raised `KeyError`.

| What changed | Why |
|---|---|
| An `If-Match` condition is checked: `etag` with `match_condition=IfNotModified`, or an `If-Match` header in `initial_headers`. A stale value raises a 412 error and nothing changes. v4 warned that `etag` was always ignored, though it did send and check it, and it ignored the header | The warning and the header handling were wrong. Two apps changing the same container can now detect each other's change |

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

Reads the container's properties, such as `id`, `partitionKey` and `_etag`,
not its items.

```python
container = database.get_container_client("orders")
properties = await container.read()
```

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

For `create_item`, `read_item`, and `read_items`, pass `timeout` through
`**kwargs`. For `read_items`, `response_hook` also goes through `**kwargs`.
For `create_item` and `read_item`, `excluded_locations` goes through `**kwargs`;
`read_items` declares it by name.

| Option | What the app chooses |
|---|---|
| `throughput_bucket` | The numeric ID of the throughput bucket to use for this request, not the number of request units to provision. |
| `priority` | `High` or `Low`. On an account with priority enabled, low-priority requests are throttled first when provisioned throughput is exhausted. |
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
<a id="item-bodies"></a>

**Item bodies.**

| What changed | Why |
|---|---|
| A `NaN` or infinity in a `create_item` body, a `patch_item` value or an `execute_item_batch` entry raises `ValueError` before the write. `upsert_item` and `replace_item` also raise `ValueError` when the SDK reads the partition key from such a body. v4 sent these values and the service returned 400 | JSON has no such numbers. Don't rely on a service error to catch them |
| `create_item` and `upsert_item` raise `ValueError` before the item is sent when the body has no `id` or an empty one. `create_item` with `enable_automatic_id_generation=True` creates an id instead. v4 sent the request, and the service backend returned 400 | Same reason |
| `create_item` and `upsert_item` require a mapping. `replace_item` also accepts a JSON object encoded as `str`, `bytes` or `bytearray`. When the SDK reads the partition key from that text, malformed JSON or a non-object such as `[]` raises `ValueError`. Other unsupported body types raise `TypeError`. A batch `create`, `upsert` or `replace` entry requires a mapping; the error names its index | v4 raised `AttributeError` for list or string bodies on standalone writes, including encoded JSON on replace. For `None`, v4 raised `ValueError` on create and upsert, and `AttributeError` on replace. A batch with a list or string body failed at the service (400) |

If the app supplies the partition key separately on an upsert or replace
(for example, in `request_options`), an invalid JSON body can reach the
service instead. Don't assume these calls always reject bad JSON locally.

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

<a id="hedging-uses-one-threshold-not-progressive-threshold-steps"></a>

**Hedging: one extra region, one delay.**

The shop's account has more than one region. If reading an order from the
nearest region is slow, `availability_strategy={"threshold_ms": 100}` lets the
SDK send the same read to a second region after 100 milliseconds and use
whichever answer arrives first. This is called hedging. It is available
only when at least two regions can serve the read.

`read_item`, `read_items` and `query_items` all accept `availability_strategy`,
but only some reads send the extra request:

| Read | Extra request to a second region? |
|---|---|
| `read_item` | Yes |
| `query_items` with `partition_key="customer-42"` | Yes |
| `read_items`, for a partition range holding one of the requested orders | Yes |
| `query_items` across all customers | No |
| `read_items`, for a partition range holding two or more of the requested orders | No, even when the orders share one partition key value |

| What changed | Why |
|---|---|
| `threshold_steps_ms` raises `TypeError` on the constructor, `from_connection_string` and every call, including inside `request_options`. In v4 it was the extra wait before trying each further region: the third, the fourth, and so on | vNext sends at most one extra request, to one other region, so there is no further region to wait for |

<a id="older-containers-need-their-existing-partition-key-representation"></a>

**Older containers.**

vNext doesn't support partitionless containers: very old containers created
without a partition key, which the service backend marks with
`systemKey: true`. On such a container, `partition_key=NonePartitionKeyValue`
raises `ValueError` naming partitionless containers. Changing SDKs doesn't
migrate data: stay on v4 for that container, or move its items to a new
container with a partition key.

On an ordinary container, `NonePartitionKeyValue` still reads an item that has
no partition-key field, as in v4. For example, an order without
`tenant` in a `/tenant` container.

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
| `items` must be a sequence, such as a list or tuple, of (ID, partition key) pairs with non-empty string IDs. Before any request, a generator raises `TypeError` (v4 worked); an `int` ID raises `TypeError` (v4 silently found nothing); plain strings or 3-item tuples raise `TypeError` (v4 raised `ValueError`); an empty ID raises `ValueError` (v4 raised `CosmosHttpResponseError` 401) | Code that catches the old exception for these inputs must catch the new one |
| On a container with a hierarchical partition key, a single pair whose key is missing a component raises `ValueError`. v4 raised `CosmosHttpResponseError` (400) | Code that catches the old exception for this input must catch the new one |
| New: `max_integrated_cache_staleness_in_ms` sets the oldest cached copy the app accepts, in milliseconds, and is sent with every read the call makes. `0` and `None` send no limit; a negative number raises `ValueError` and a non-integer raises `TypeError`. v4 raised `TypeError` for this option, even as `None` | Matches `read_item` |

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
| Continuation tokens are removed. Reading `pages.continuation_token` or passing any token to `by_page`, even `""`, raises `ValueError`. In v4, the app could save the token after a page and resume later | If the app needs a continuation token, use `orders.query_items("SELECT * FROM c").by_page()` and pass the saved token to `by_page(continuation_token=...)`. A token saved by v4's `read_all_items` can't be reused |
| `feed_options={"partitionKey": "customer-17"}` raises `TypeError`. In v4 it returned only that customer's orders. `partition_key`, `partition_key_range_id`, and the partition-key header in `initial_headers` also raise `TypeError`; v4 ignored them and returned every order | This API reads the whole container. For one customer, use `orders.query_items("SELECT * FROM c", partition_key="customer-17")` |
| `max_item_count` is checked before any request. `0` raises `ValueError` (v4 accepted it), `"2"` raises `TypeError` (v4 accepted it), and `True` or a value above 4,294,967,295 now fail in the SDK (v4 got a 400 from the service backend). `max_integrated_cache_staleness_in_ms=True` raises `TypeError` (v4 accepted it) | Use a positive integer, `-1`, or `None` for the page size, and a non-negative integer or `None` for cache staleness |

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
| Passing a string such as `availability_strategy="x"` raises `TypeError`. v4 accepted it | See [accepted hedging settings](#hedging-uses-one-threshold-not-progressive-threshold-steps) |
| `SELECT DISTINCT VALUE c.status FROM c` across partitions without `ORDER BY` raises `ValueError` (400/20125) while iterating. v4 returned every distinct status. `DISTINCT ... ORDER BY` still works | By design: without a sort, the query is so inefficient that vNext stops customers from running it by accident. Add `ORDER BY c.status`. Use `TOP` or `LIMIT` only if a partial answer is acceptable |
| Continuation tokens:<br>• A cross-partition token saved by v4 raises `ValueError` (400/20116). A single-partition v4 token still works.<br>• `""` raises `ValueError`; v4 started over.<br>• A token that isn't a string, such as `123`, raises `TypeError`.<br>• Tokens from other APIs (`q1.`, `cf1.`) raise `ValueError` at the call | vNext uses its own token format for cross-partition queries. To start over, omit the token |
| For a query that can't be resumed, such as `GROUP BY`, reading `continuation_token` raises `ValueError`. Keep reading the same iterator | v4 couldn't run these queries across partitions at all |
| Across partitions, `GROUP BY` and aggregates without `VALUE` now work. For example, `SELECT COUNT(1) FROM c` returns `{"$1": 8}` for eight items. For that aggregate, v4 reported "Cross partition query only supports 'VALUE &lt;AggregateFunc&gt;' for aggregates". Saved tokens for cross-partition `ORDER BY`, `TOP` and `OFFSET ... LIMIT` now resume; v4 rejected its own tokens with 400 "Invalid Continuation Token" | The app can run these queries and resume supported queries across partitions |

**Method signature for the sync client.** The async client takes the same
options by name only, after `query`, as in v4, and returns
`CosmosAsyncItemPaged`.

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
| `content_type` raises `TypeError`. v4 accepted it | It doesn't apply to reading the change feed |

**Method signature** (the async client takes the same arguments and returns
`AsyncItemPaged[dict[str, Any]]`)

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
a changed order raises `CosmosAccessConditionFailedError` (412).

<a id="upsert-item-other-changes"></a>

| What changed | Why |
|---|---|
| The body is checked before sending, as for `create_item`. See [item bodies](#item-bodies) | Bad bodies fail before any write |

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
| An `item` dict whose `_self` isn't a string raises `TypeError`. v4 raised `AttributeError` | Clear error for the wrong input type |
| The body is checked before sending, as for `create_item`. See [item bodies](#item-bodies) | Bad bodies fail before any write |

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
| An `item` dict whose `_self` isn't a string raises `TypeError`. v4 raised `AttributeError` | Clear error for the wrong input type |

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

**Sync signature** (on the async client, await the call with the same arguments)

```python
def delete_all_items_by_partition_key(
    self,
    partition_key: PartitionKeyType,
    *,
    session_token: Optional[str] = None,
    throughput_bucket: Optional[int] = None,
    response_hook: Optional[Callable[[Mapping[str, str], None], None]] = None,
    **kwargs: Any,
) -> None:
    ...
```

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

<a id="patch-item-other-changes"></a>

| What changed | Why |
|---|---|
| Without `filter_predicate`, patches such as `incr` and array appends can cost more request units and add `_azsdkPatchTracking` to the stored order. v4 did not add this field | Allow for a larger item and an extra field in write results, reads and queries |
| Concurrent increments on the same order can raise `CosmosAccessConditionFailedError` (412) in vNext | Handle a conflict when several callers update the same order |
| Without `filter_predicate`, a patch can have more than 10 operations. v4 returned 400 | With `filter_predicate`, the limit is still 10 |
| An empty `patch_operations` raises `ValueError`. v4 sent it and returned success without changing the order | An empty patch is almost always a bug in the customer app |
| `patch_operations` that isn't a `list` (including a `tuple`), or an entry that isn't a `dict`, raises `TypeError`. v4 sent a `tuple` as a list; for a `dict`, a `str` or a non-`dict` entry it returned 400 | Fails before any request, with the wrong type named |
| A `filter_predicate` that isn't a string raises `TypeError`. v4 returned 400 | Fails before any request |
| A `NaN` or infinity in a patch value raises `ValueError` before the write. See [item bodies](#item-bodies) | Bad values fail before any write |

**Sync signature** (on the async client, await the call with the same arguments)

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

For accepted body types and the difference from a standalone `replace_item`,
see [item bodies](#item-bodies). Values must be JSON-serializable.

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
| Entry bodies are checked before the batch is sent. See [item bodies](#item-bodies) | Bad bodies fail before any write |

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

`response_hook(headers, offers)` receives the response headers and a list
holding the throughput record, as in v4.

<a id="missing-throughput"></a>

| What changed | Why |
|---|---|
| A database without shared throughput raises `CosmosResourceNotFoundError` (404, no sub-status). A missing database raises the same 404. To tell the two apart, call `database.read()`: it succeeds when the database exists | v4 crashed with `AttributeError: 'NoneType' object has no attribute 'startswith'`, an internal failure, not a check. vNext reports what is actually wrong |
| A container that shares its database's capacity raises `CosmosResourceNotFoundError` (404, sub-status 10004). A missing container raises 404 with no sub-status, as in v4. To read shared capacity, call `database.get_throughput()` | Same as above |

**Async signature** (both proxies; the sync methods take the same arguments)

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

The call changes existing capacity only. `response_hook(headers, offer)` receives the
response headers and the saved record.

| What changed | Why |
|---|---|
| No capacity to change raises the same 404 as [`get_throughput`](#missing-throughput): no sub-status for a database, sub-status 10004 for a container that shares its database's capacity. To change shared capacity, call `database.replace_throughput()`. v4 crashed with `AttributeError: 'NoneType' object has no attribute 'startswith'` | v4's error was an internal failure, not a check |
| Setting both `offer_throughput` and autoscale values raises `ValueError` before any request. On fixed capacity, v4 raised `KeyError`. On autoscale, v4 saved the autoscale maximum and silently ignored the fixed amount | A database or container has one capacity mode. [Throughput modes](#throughput-modes) |
| Asking for manual throughput on an autoscale resource, or autoscale on a manual resource, raises `ValueError` after the lookup and before the write. v4 raised `KeyError: 'offerAutopilotSettings'` for autoscale on a manual resource; for manual on an autoscale resource it returned success and changed nothing | `replace_throughput` changes the amount, not the mode |
| `ThroughputProperties()` with no value, or with only `auto_scale_increment_percent`, raises `ValueError` before any request. v4 returned success and changed nothing | A request that changes nothing is a mistake in the customer app |
| `True` raises `TypeError`. v4 sent the JSON value `true`, and the service rejected it with 400 | `True` is not a capacity |

**Async signatures** (the sync methods take the same arguments). Both proxies
accept `response_hook`. As in v4, the container names it explicitly; the
database accepts it through `**kwargs`.

```python
# DatabaseProxy
async def replace_throughput(
    self,
    throughput: Union[int, ThroughputProperties],
    **kwargs: Any,
) -> ThroughputProperties:
    ...

# ContainerProxy
async def replace_throughput(
    self,
    throughput: Union[int, ThroughputProperties],
    *,
    response_hook: Optional[Callable[[Mapping[str, Any], CosmosDict], None]] = None,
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

Nothing is sent until the app starts reading the result.

| What changed | Why |
|---|---|
| A missing container raises `CosmosResourceNotFoundError` (404) when the app starts reading the result, not on the call. v4 raised it on the call on the sync client, and only when reading started on the async client | Both clients now behave the same. Put the `try` around the loop or `list(...)` |
| `force_refresh` must be `True` or `False`. A string such as `"false"` raises `TypeError` on the call. v4 accepted any value and treated everything except `True` as `False` | v4 silently ignored a value it didn't understand |
| Only `force_refresh` and `timeout` are accepted. Other keywords, including `response_hook`, `headers`, `session_token`, `priority` and `tracing_attributes`, raise `TypeError` before iteration. In v4 a misspelled keyword raised `TypeError` during iteration if the ranges had to be fetched, but was ignored when the lookup used cached ranges | v4 called `response_hook` only when it fetched ranges from the service |
| Calling `by_page()` again on the same result returns copies of the first ranges without asking the service again. v4 got the ranges again. To get the ranges again, call `read_feed_ranges()` again | One result holds one set of ranges |
| Passing a continuation token, as in `by_page("abc")`, raises `ValueError` when reading starts. v4 ignored the token and returned all ranges | All ranges come back at once, so there is nothing to resume |
| One `timeout` covers the whole lookup and starts when reading begins | [Operation timeout](#database-create-operation-timeout) |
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
| A range that isn't a dictionary, a non-Boolean inclusion flag, or a non-string bound raises `TypeError`. v4 raised `AttributeError` for inputs such as a list in place of the range or an integer bound, but accepted non-Boolean flags: `"x"` and `1` counted as true and `None` as false | Pass `True` or `False` for each flag |
| With both ranges bounded by `3F` and `7F` and both including `7F`, a child that includes `3F` is not a subset of a parent that excludes `3F`. vNext returns `False`; v4 returned `True` | The child includes a key the parent does not own |
| A bound that isn't hexadecimal, such as `"GG"`, a bound with an odd number of digits, such as `"3"`, or a range whose `min` is greater than its `max` raises `ValueError`. v4 answered anyway. For example, it reported the reversed range `7F`..`3F` as inside the full range | These ranges don't name any part of the container, so any answer would be wrong |

The signature is unchanged.

<a id="apis-not-in-this-preview"></a>

## APIs not in this preview

These v4 APIs are removed from vNext, or are not available in this preview yet. Each entry says what the customer app should do instead.

<a id="cosmosclientget_database_account"></a>

### `CosmosClient.get_database_account`

**Removed from the sync client.** In v4, the sync `client.get_database_account()` returned a
`DatabaseAccount` object describing the account: its read and write regions,
its default consistency, and whether it accepts writes in more than one region.
In vNext, calling `client.get_database_account()` raises `AttributeError` on
both clients. The v4 async client already had no public method by this name.
The vNext message points to Azure's management API. Importing
`DatabaseAccount` from `azure.cosmos` or `azure.cosmos.documents` raises
`ImportError`.

**Why**

These are account settings, not database or item data. They remain available
through Azure's management API.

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
definition say `"systemKey": true`? It returned `True` or `False`.
On the async client it had to be awaited: `await container.is_system_key`.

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

vNext doesn't support this. Sign in with an account key or a Microsoft Entra
credential. To give each person or service limited access, give each one a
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
| `list_conflicts`, `query_conflicts`, `get_conflict` and `delete_conflict` are absent from `ContainerProxy` on both clients. Looking one up raises `AttributeError` | Apps that need conflict APIs must stay on v4 for now. Conflict APIs are planned for general availability |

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
| The 19 methods below are gone on both clients | Apps that manage scripts or execute stored procedures through these methods need to stay on v4 |
| `pre_trigger_include` and `post_trigger_include` raise `TypeError` on every item call, even as `None`, which meant "no trigger" in v4 | The write does not go through without a trigger the app relies on |
| `initial_headers` containing any trigger header raises the same `TypeError`: `x-ms-documentdb-pre-trigger-include`, `x-ms-documentdb-post-trigger-include`, `x-ms-documentdb-pre-trigger-exclude` or `x-ms-documentdb-post-trigger-exclude`. v4 accepted them | Same reason. Headers can't be used to get around it |

| API group | Methods unavailable on both clients |
|---|---|
| Stored procedures (`ScriptsProxy`) | <a id="scriptsproxylist_stored_procedures"></a>`list_stored_procedures`, <a id="scriptsproxyquery_stored_procedures"></a>`query_stored_procedures`, <a id="scriptsproxyget_stored_procedure"></a>`get_stored_procedure`, <a id="scriptsproxycreate_stored_procedure"></a>`create_stored_procedure`, <a id="scriptsproxyreplace_stored_procedure"></a>`replace_stored_procedure`, <a id="scriptsproxydelete_stored_procedure"></a>`delete_stored_procedure`, <a id="scriptsproxyexecute_stored_procedure"></a>`execute_stored_procedure` |
| Triggers (`ScriptsProxy`) | <a id="scriptsproxylist_triggers"></a>`list_triggers`, <a id="scriptsproxyquery_triggers"></a>`query_triggers`, <a id="scriptsproxyget_trigger"></a>`get_trigger`, <a id="scriptsproxycreate_trigger"></a>`create_trigger`, <a id="scriptsproxyreplace_trigger"></a>`replace_trigger`, <a id="scriptsproxydelete_trigger"></a>`delete_trigger` |
| User-defined functions (`ScriptsProxy`) | <a id="scriptsproxylist_user_defined_functions"></a>`list_user_defined_functions`, <a id="scriptsproxyquery_user_defined_functions"></a>`query_user_defined_functions`, <a id="scriptsproxyget_user_defined_function"></a>`get_user_defined_function`, <a id="scriptsproxycreate_user_defined_function"></a>`create_user_defined_function`, <a id="scriptsproxyreplace_user_defined_function"></a>`replace_user_defined_function`, <a id="scriptsproxydelete_user_defined_function"></a>`delete_user_defined_function` |
