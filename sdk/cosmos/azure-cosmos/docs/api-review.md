# Python Cosmos DB SDK - Public API changes for review

<!-- cspell:ignore vnext updsert -->

This document describes the customer-facing API for **vNext** of the
Azure Cosmos DB Python SDK. Comparisons with **v4 (legacy Python)** explain
what changes for apps migrating to vNext.

## Contents

- [Summary for reviewers](#summary-for-reviewers)
- [Rules shared across APIs](#rules-shared-across-apis)
  - [Options a call doesn't support](#unsupported-settings)
  - [Timeouts](#timeout-settings-are-explicit-about-their-scope)
  - [Response headers and diagnostics](#response-headers-and-diagnostics)
  - [Logging](#logging)
  - [Tracing SDK operations](#request-attempt-spans-retain-customer-tracing-attributes)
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
  - [`ContainerProxy.read_all_items` (removed)](#containerproxyread_all_items) - Reading every item
  - [`ContainerProxy.query_items`](#containerproxyquery_items) - Querying items
  - [`ContainerProxy.query_items_change_feed`](#containerproxyquery_items_change_feed) - Polling item changes
  - [`ContainerProxy.upsert_item`](#containerproxyupsert_item) - Creating or replacing an order
  - [`ContainerProxy.replace_item`](#containerproxyreplace_item) - Replacing an existing order
  - [`ContainerProxy.delete_item`](#containerproxydelete_item) - Deleting one order
  - [`ContainerProxy.delete_all_items_by_partition_key`](#containerproxydelete_all_items_by_partition_key) - Deleting all orders for one partition key
  - [`ContainerProxy.patch_item`](#containerproxypatch_item) - Patching an order
  - [`ContainerProxy.execute_item_batch`](#containerproxyexecute_item_batch) - Submitting a transactional batch
  - [`ContainerProxy.semantic_rerank`](#containerproxysemantic_rerank) - Ranking documents by relevance
- [Throughput management](#throughput-management)
  - [`get_throughput` (database and container)](#databaseproxyget_throughput) - Reading database or container capacity
  - [`begin_replace_throughput` (database and container)](#databaseproxybegin_replace_throughput) - Changing throughput or resuming a throughput change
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

[Conflict APIs](#conflicts) are not available in the preview.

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
compiler and linker and access to crates.io.
This list applies to the preview and may change before general availability.

### Breaking changes at a glance

The table covers changes across APIs. For client settings, see
[`CosmosClient(...)`](#cosmosclient-construction).

| Change | Who is affected | What to do instead |
|---|---|---|
| An unsupported option raises `TypeError` before the request, even when set to `None` or `False`; v4 accepted many such options | Apps that pass options a call ignored | Remove the option. See the [table of options by API](#options-only-some-calls-accept). |
| A bad argument raises `TypeError` when its type is wrong and `ValueError` when its value is wrong | Apps that catch one specific exception for bad input | For example, `timeout="5"` raises `TypeError` and `timeout=-1` raises `ValueError`. Fix the argument, or catch both. |
| `response_hook`, `raw_request_hook` and `raw_response_hook` are removed | Apps that inspect or modify requests or responses | Read [headers and diagnostics](#response-headers-and-diagnostics) from the result. There is no replacement for modifying raw HTTP traffic. |
| `create_item`, `upsert_item` and `replace_item` return an empty `CosmosDict` by default instead of the saved item | Apps that read fields such as `result["id"]` after a successful write | Pass `no_response=False` to get the saved item. See [write response options](#options-only-some-calls-accept). |
| Deletes return an empty `CosmosDict` instead of `None` | Apps that check `result is None` | A successful call returns without raising an exception. Use `result.get_response_headers()` for the request charge. |
| `logging_enable`, `enable_diagnostics_logging` and per-call `logger` are removed | Apps that configure logging | Set the level on [`azure.cosmos.diagnostics`](#logging) or your custom logger. |
| Headers in `initial_headers` are now sent with the request; v4 never sent them | Apps that pass `initial_headers` | Check that each header is one you want the service to receive. `User-Agent`, `x-ms-version` and other headers the SDK sets keep the SDK's values; `Content-Type` keeps it only on queries and patch. [Details](#sdk-set-headers) |
| An If-Match or If-None-Match condition raises `TypeError` on calls where the service doesn't check it, and when two conditions conflict | Apps that pass a condition the service ignored, for example If-Match on a read | Remove the condition. Conditions keep working where the service checks them. [Details](#conditional-requests) |
| `read_timeout` is removed, on the client and on each call | Apps that limit how long a read waits for data | There's no direct replacement. You can limit one HTTP attempt, a page fetch or the whole call. [Details](#timeout-settings-are-explicit-about-their-scope) |
| `threshold_steps_ms` in `availability_strategy` is rejected | Apps that set a different delay for each extra region | Use one `threshold_ms` delay. [Details](#hedging-uses-one-threshold-not-progressive-threshold-steps) |
| vNext enables hedging by default for eligible reads when at least two regions can serve them. v4 (legacy Python) normally left it off, except on accounts with per-partition automatic failover. | Apps using more than one region. A slow read can send a second request and consume additional request units (RUs). | No change is required. To disable hedging, pass `availability_strategy=False`. See [which reads qualify](#hedging-uses-one-threshold-not-progressive-threshold-steps). |
| Response header names are lowercase, and standard HTTP headers such as `Date`, `Server` and `Content-Type` are no longer returned | Apps that loop over header names, compare them exactly, or check them against an allowlist | Look headers up by name (lookups ignore case). See [response headers](#success-responses-expose-selected-headers). |
| After retries, three service errors now surface as 503 instead of v4's 404 or 403: the session is unavailable, the write is forbidden, or the service reports that the account was not found | Apps that catch `CosmosResourceNotFoundError`, check for 403, or retry on 503 | Check `sub_status` to distinguish the three cases. [Status codes](#removed-session-and-metrics) |
| Partitionless containers (very old containers created without a partition key) are not supported | Apps using such containers | Stay on v4 for that container, or move its items to a container with a partition key. [Details](#older-containers-need-their-existing-partition-key-representation) |

<a id="shared-customer-visible-changes"></a>
<a id="rules-shared-by-many-apis"></a>
<a id="rules-for-every-call"></a>

## Rules shared across APIs

These rules apply across the API, on both the sync and async clients. API
sections don't repeat them. The examples use a customer app that stores orders
in the `orders` container.

In the signatures, `UNSET` means the app omitted the argument. Omitting a
value can differ from passing `None`. For example, `partition_key=None` on
the change feed selects items with a null partition key.

<a id="unsupported-settings"></a>
<a id="options-that-dont-apply"></a>

### Options a call doesn't support

Each method lists the options it accepts. Pass them directly, for example
`orders.read_item("order-42", partition_key="customer-17", timeout=2)`.
Neither client accepts `request_options` or `feed_options` as a substitute
for named arguments.

An unsupported keyword raises `TypeError` before the request, even when its
value is `None` or `False`. For example, `delete_item` rejects `no_response`
because a delete has no response body to suppress. Listings and queries
reject unsupported keywords before returning a pager.

<a id="options-removed-from-every-call"></a>

**Removed from every call.** These raise `TypeError` on every API, on
`CosmosClient(...)` and on `from_connection_string`, on both clients, even as `None`.

| Option | What to use instead |
|---|---|
| `retry_total`, `retry_connect`, `retry_read`, `retry_status`, `retry_backoff_factor`, `retry_backoff_max`, `retry_on_methods`, `retry_on_status_codes`, `retry_mode`, `retry_fixed_interval` and `connection_retry_policy`, also on the constructor and `from_connection_string` | Only throttling retries can be tuned, on the client: `retry_throttle_total` and the [throttle retry threshold](#throttle-threshold). Leaving these out uses the SDK's retries; it doesn't turn retries off. |
| `ConnectionRetryConfiguration` and `MaxBackoff` on `ConnectionPolicy` | Remove these fields and the `ConnectionRetryPolicy` import. The client retries failed connections itself. |
| A fixed retry interval on `RetryOptions` | Remove the interval and pass the wait limit by name, for example `RetryOptions(9, max_wait_time_in_seconds=30)`. |
| `retry_write` or `ConnectionPolicy.RetryNonIdempotentWrites` | Remove them. The client chooses which writes to retry. It can retry a write even when the first attempt may have reached the service. |
| `connection_timeout` and `read_timeout`. On the client, also `request_timeout`, `ConnectionPolicy.DBAConnectionTimeout` and `ConnectionPolicy.RequestTimeout`, even set to its default value | Nothing replaces v4's `read_timeout` for waiting for response data. On the runtime's [`ConnectionPoolOptions`](#cosmos-runtime), use `connection_timeout` to limit how long it takes to open a connection, `data_http_request_timeout` for one data request attempt, or `metadata_http_request_timeout` for one metadata request attempt. Use [`timeout`](#timeout-settings-are-explicit-about-their-scope) for the call or page fetch, including retries and waits. |
| `proxies` | A proxy for the whole process or runtime. See [`CosmosClient(...)`](#cosmosclient-construction) |
| `stream` | Nothing. The SDK always returns the parsed result |
| <a id="raw-pipeline-hooks-are-removed"></a>`response_hook`, `raw_request_hook`, `raw_response_hook` | Read [headers and diagnostics](#response-headers-and-diagnostics) from the result. |
| `logging_enable`, `enable_diagnostics_logging` | Set the level on [`azure.cosmos.diagnostics`](#logging) or your custom logger. |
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
| `DatabaseProxy.read`, `ContainerProxy.read` | Yes | | | | |
| Other database and container calls, and throughput calls | | | | | |
| `create_item`, `upsert_item`, `replace_item`, `patch_item`, `execute_item_batch` | | Yes | | Yes | |
| `read_item` | Yes | | | Yes | |
| `read_items` | Yes | | | Yes | Yes |
| `query_items` | Yes | | Yes | Yes | Yes |
| `query_items_change_feed` | | | | Yes | Yes |
| `delete_item`, `delete_all_items_by_partition_key` | | | | Yes | |

| Option | Why only these calls accept it |
|---|---|
| `availability_strategy` | Accepting the option does not guarantee a second request. See [which reads qualify](#hedging-uses-one-threshold-not-progressive-threshold-steps) |
| `no_response` | Controls whether an item write or transactional batch requests write bodies. The call setting overrides the client setting. |
| `populate_query_metrics` | Only a query has query metrics. See [below](#removed-session-and-metrics) |
| `session_token` | Only item calls use a session token. See [below](#removed-session-and-metrics) |
| `max_item_count` | Sets the requested page size, not the total number of results. [`read_items()`](#containerproxyread_items) fetches all pages and returns one list. |

In v4, create, upsert, and replace returned the saved item by default. In vNext
they return an empty `CosmosDict` unless you request the item. For example,
use `container.create_item(order, no_response=False)` if you need the saved
order. If you only need its ETag, leave the body off and use
`result.get_response_headers()["etag"]`. To keep v4 behavior across calls,
set `no_response_on_write=False` on the client. Patch still returns the
updated item by default; `no_response=True` skips it.

The v4 database and container throughput methods already rejected
`retry_write`, `availability_strategy` and `no_response` with `TypeError`.

<a id="keyword-only-options"></a>

**Options are passed by name.** Only the main arguments, such as `body`,
`item` and `partition_key`, can be passed by position. Sync `query_items`
accepts only `query`, `parameters` and `partition_key` by position, in that
order. On the async client, pass everything after `query` by name.

<a id="removed-session-and-metrics"></a>

#### `session_token` and `populate_query_metrics`

A session token records how far a client has seen changes in a partition.
For a point read with `read_item` and Session consistency, vNext uses the
saved session token for the partition when one is available. If you pass a
token that applies to that partition, the read uses it instead. With
`read_consistency_strategy="Eventual"`, the point read sends neither the
saved token nor one you pass explicitly.

When the replica can't serve a valid token yet, the call raises
`CosmosHttpResponseError` with status 503 and
sub-status 20310 after the SDK's retries; v4 raised
`CosmosResourceNotFoundError` (404, sub-status 1002). Two other service errors
also surface as 503 after retries: write forbidden (v4: 403/3; vNext: 503/20311)
and account not found (v4: 403/1008; vNext: 503/20312). The latter requires
an account-not-found response from the service, not just a failed connection.

Database and container management calls reject `session_token`.

`populate_query_metrics` asks the service backend for a query's cost
breakdown. Only `query_items` keeps it; see the
[option table](#options-only-some-calls-accept). v4 handled it differently
on each client:

<a id="populate-query-metrics-on-writes"></a>

| API | v4 sync | v4 async | vNext, both clients |
|---|---|---|---|
| `create_item`, `read_item`, `upsert_item`, `replace_item`, `delete_item` | Accepted the option and could send the query-metrics header, but these calls did not return query metrics. `True` warned on all five; `False` warned on all except `create_item` | `TypeError` | `TypeError` |
| `patch_item`, `execute_item_batch` | `TypeError` | `TypeError` | `TypeError` |
| `query_databases`, `query_containers` | Accepted, warned that it doesn't apply, and returned results | Returned a pager; `TypeError` when the app iterated it | `TypeError` when the method is called |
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

The customer app's checkout page waits at most 10 seconds for an order to be saved.
`timeout` sets that limit for the whole call, in seconds, including retries.
Set it on the client as a default, or on one call. `None` uses the client's
default. On an item call, `timeout` also covers any container lookup the SDK
needs before the request.

```python
client = CosmosClient(url, credential=key, timeout=10)
orders = client.get_database_client("sales").get_container_client("orders")
orders.create_item(order, timeout=5)  # This call gets 5 seconds.
```

<a id="database-list-page-timeout"></a>

**Paged results.** By default, each page fetch gets its own `timeout`. If the
client skips empty responses to find the next page of results, those requests
share that page's time limit.

For `list_databases`, `query_databases`, `list_containers` and `query_containers`,
pass `timeout_scope="operation"` to use one time limit for all pages. The clock
starts when you call the method. Time spent before the first fetch and between
pages counts too.

`query_items` and `query_items_change_feed` always use a separate timeout for
each page fetch. They don't accept `timeout_scope`. `read_items` returns one
list, so its timeout covers the entire call.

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
| On a call, `timeout=0` and positive values below one second give the call one second. On the client constructor, a value below one second still raises `ValueError`. Negative values raise `ValueError` in both places. | The minimum applies when the call starts. If only half a second remains before a retry, the retry does not get a fresh second. |
| `timeout=True` or `timeout=False` raises `TypeError`. v4 accepted `True`, and treated `False` as zero, so the call failed at once with `CosmosClientTimeoutError` | A timeout is a number of seconds |
| When one call sends more than one request, `timeout` covers all of them together. Examples: `create_container_if_not_exists` (read, create, any reread) and `create_container` with a global secondary index (GSI) whose source container is given by id (source read, create). A timeout doesn't undo a create the service already received: the container may exist. Calling `create_container_if_not_exists` again returns it | v4 gave the get-or-create read and create their own `timeout` each, and didn't apply it to the GSI source read at all. A v4 call could take longer than asked, and could succeed where vNext now times out |
| `database.read(request_options={"timeout": 2})` raises `TypeError` in this preview. In v4 the read ran without applying the two-second limit | To limit the read to two seconds, use `database.read(timeout=2)` |

<a id="create-item-callback-validation"></a>
<a id="response-headers-and-diagnostics"></a>

### Response headers and diagnostics

To see what an order read cost and how long it took, use the result directly.
Neither client accepts `response_hook`.

```python
order = orders.read_item("order-42", partition_key="customer-17")
charge = order.get_response_headers().get("x-ms-request-charge")
if order.diagnostics is not None:
    elapsed_ms = order.diagnostics.duration_ms
```

| Result | Where to read the headers and diagnostics |
|---|---|
| `CosmosDict`, `CosmosList` or `ThroughputProperties` | `result.get_response_headers()` and `result.diagnostics`. A delete returns an empty `CosmosDict` because there is no response body. |
| A database or container client returned by a create or replace operation | Pass `return_properties=True` and use the properties in the returned `(client, properties)` pair. |
| `CosmosItemPaged` or `CosmosAsyncItemPaged` | `pager.get_response_headers()` and `pager.diagnostics` describe the most recent fetch, including a final fetch that returned no items. Advancing an exhausted iterator without sending a request leaves both unchanged. The request charge includes any empty responses skipped during that fetch. |

<a id="success-responses-expose-selected-headers"></a>

**Response headers.** Lookups ignore case, so
`headers.get("x-ms-global-Committed-lsn")` still works.

| What changed | Why |
|---|---|
| Header names are lowercase. For example, `x-ms-global-Committed-lsn` becomes `x-ms-global-committed-lsn` | Lookups ignore case; apps that iterate or compare names see the new spelling |
| `x-ms-gatewayversion` and `x-ms-serviceversion` are still available when returned. Headers such as `Date`, `Server`, `Content-Type`, `Cache-Control`, `Content-Location`, `Pragma`, `Transfer-Encoding` and `Access-Control-*` are no longer exposed | Don't depend on the result containing every HTTP response header |

**Diagnostics.** `diagnostics` is a `CosmosDiagnostics` summary or `None`
when no summary is available. It is separate from the service headers and
does not require logging. On a failed service request, read `diagnostics`
from the `CosmosHttpResponseError` exception.

| Property | Type | Meaning |
|---|---|---|
| `operation_name` | `str` | The operation name, for example `read_item`. |
| `duration_ms` | `float` | Elapsed time in milliseconds for the operation or page. |
| `status_code`, `sub_status_code` | `Optional[int]` | HTTP status and Cosmos DB substatus, when available. |
| `activity_id` | `Optional[str]` | The activity ID returned by the service, when available. |
| `request_count` | `Optional[int]` | Number of requests reported for the operation or page, not the number of retries. |
| `request_charge` | `Optional[float]` | Total request charge in RU for the operation or page fetch, or `None` when the total is unavailable. |

Use `str(diagnostics)` to build a report for troubleshooting. It includes up to 16 request attempts
and 16 regions and indicates when details are missing or truncated. The report format can change.
Use the properties above for application logic.

<a id="logging"></a>

### Logging

Legacy Python v4 could log each HTTP request and response at `INFO`. In v5 Python,
an ordinary successful read produces no log record, even at `INFO`. Remove
`enable_diagnostics_logging` and `logging_enable`. Passing either option raises `TypeError`.

**Choose which summaries to log.** Configure `azure.cosmos.diagnostics` or pass a custom
`logger` to `CosmosClient` or `from_connection_string`. The logger and its handlers decide
which records your application receives. The client doesn't install a handler.

The client writes at most one summary per operation or page fetch. Failures, including
404 errors raised to the application, log at `WARNING`. Cancellations and successful
operations that retried, encountered throttling, or switched regions log at `INFO`.
Duration alone never triggers a summary. The summary doesn't include the full report.

Each client logs up to 100 summaries per 60-second window and reserves up to 10 additional
summaries for different failures. The next summary reports how many records were suppressed.
These limits don't affect `diagnostics_handler`.

**Inspect every operation.** Pass `diagnostics_handler` to `CosmosClient` or
`from_connection_string`. Both sync and async clients accept a synchronous function
that takes one `CosmosDiagnostics` object and returns `None`. Neither `logger` nor
`diagnostics_handler` is a per-operation option.

The handler receives ordinary successes, failures, cancellations, and timeouts that
expire before the first request. Invalid arguments don't trigger it. Creating a pager
doesn't trigger it either. Fetching a page does, even if the service returns no items.

The client measures `duration_ms` before invoking the handler. The handler runs before
the application receives the result or exception. A shared sync client can invoke it
on several threads at once. On the async client, it blocks the event loop.

If the handler raises an ordinary exception, the client issues a Python warning and
preserves the operation's result or exception. It doesn't suppress `asyncio.CancelledError`,
`KeyboardInterrupt`, or `SystemExit`.

If the handler starts another Cosmos DB operation, that operation still gets diagnostics
but doesn't invoke the same handler again. This also applies to async tasks created inside
the handler that inherit its context. The same rule applies independently to the summary logger.

If your handler saves a diagnostics object, it also keeps a snapshot of up to 16 request attempts.
To limit memory use, save only the properties you need.

<a id="request-attempt-spans-retain-customer-tracing-attributes"></a>
<a id="tracing-span-names"></a>

### Tracing SDK operations

With tracing enabled, vNext records the SDK operation as one entry in the trace
(a *span*). For example, a `read_item` call that retries in another region still
produces one operation span. Python does not create a separate span for each
HTTP attempt.

To find checkout reads in a trace, pass `tracing_attributes={"app.feature": "checkout"}`
on the `read_item` call and filter by `app.feature = checkout`. This labels the
operation span; it does not rename it.

If your v4 app used `network_span_namer` to name HTTP request spans, remove it
from client creation (including `from_connection_string`) and individual calls.
In vNext, passing it raises `TypeError`, even if its value is `None`.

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
`initial_headers={"x-ms-max-item-count": "5"}` requests pages of 2 items.

<a id="conditional-requests"></a>

### Conditions (`If-Match` and `If-None-Match`)

An ETag identifies a version of a resource. Both vNext clients raise
`TypeError` before sending a request if the call does not support the
condition. In v4, the call could succeed without checking the condition:
for example, `read_item` with a stale `If-Match` still returned the item.

| Call | Accepted condition | What the app sees |
|---|---|---|
| `DatabaseProxy.read`, `ContainerProxy.read`, `read_item` | `If-None-Match` | If the ETag still matches, the read returns an empty result (304 Not Modified). If the resource has changed, the read returns its current contents. |
| `replace_item`, `upsert_item`, `patch_item`, `delete_item`, `replace_container`, `delete_container`, `delete_database` | `If-Match` | If the resource exists but its ETag no longer matches, the service rejects that attempt without changing the resource. vNext raises `CosmosAccessConditionFailedError` (412). |
| Other operations in this review, including creates, queries and listings | Neither | Remove the caller-supplied condition. For [batches](#containerproxyexecute_item_batch), set `if_match_etag` on individual `upsert`, `replace` or `delete` entries, not on `execute_item_batch` itself. |

<a id="lost-write-response"></a>

**A 412 doesn't always mean your change failed.** Suppose your app reads
`order-42` with ETag A and calls `replace_item` to confirm the order. The
service saves the change and assigns ETag B, but the response is lost. vNext
retries with ETag A. The service rejects the retry with 412 because the order
now has ETag B. Your app receives an exception even though the order was confirmed.

A lost response can also make a successful `delete_item` look like a failure.
If the first attempt deleted the order and it's still missing when vNext
retries, the retry returns 404 (`CosmosResourceNotFoundError`).

If the item does not exist, `upsert_item` creates it even with `If-Match`.
Use `replace_item` if a missing item must not be created.

The same rules apply whether the caller supplies the condition as a keyword,
a header or in an options dictionary. Conflicting conditions raise `TypeError`.
An empty ETag on a supported condition raises `ValueError`.

<a id="priority"></a>

### Priority

| What changed | Why |
|---|---|
| `CosmosClient(priority="Medium")` succeeds. The first operation that uses `"Medium"` raises `ValueError` before sending a request. The same check applies when you set `priority` on an individual call. Both clients accept `"High"` and `"Low"` in any capitalization. For example, `"low"` and `"LOW"` are sent as `"Low"`. | In v4, the client sent `"Medium"` and the service returned HTTP 400. |

<a id="hedging-uses-one-threshold-not-progressive-threshold-steps"></a>

### Hedging: one extra region, one delay

Hedging means sending the same read to a second region if the first region hasn't
answered in time. In vNext, hedging is on by default for the eligible reads
in the table below when at least two regions can serve them. A read that
finishes before the delay does not send a second request.

By default, the client waits one second or half the operation timeout,
whichever is shorter. If no timeout is configured, it waits one second.

On an eligible read, set `availability_strategy` as follows:

- `True` uses the delay configured on the client, or 500 ms if the client has no delay configured.
- `{}` sets a 500 ms delay, even if the client has a different delay configured.
- `{"threshold_ms": 100}` sets a 100 ms delay for this read.
- `False` turns hedging off for this read.

To turn hedging off for the client, pass `availability_strategy=False` to
`CosmosClient`. If `AZURE_COSMOS_HEDGING_ENABLED` is set, it overrides the
on/off choice in code.

| Read | Extra request to a second region? |
|---|---|
| `read_item` | Yes |
| `query_items` scoped to one complete partition key | Yes |
| `read_items`, for a partition range holding one of the requested items | Yes |
| `query_items` across partitions | No |
| `read_items`, for a partition range holding two or more requested items | No, even when the items share a partition key value |

v4 used `threshold_steps_ms` to delay attempts in third and later regions.
vNext tries at most one additional region. Setting `threshold_steps_ms` raises
`TypeError` on the constructor, `from_connection_string` and operation calls.

## Client setup and navigation

<a id="cosmosclient-construction"></a>

### `CosmosClient(...)`

The customer app creates one client when it starts and uses it for every order
request:

```python
client = CosmosClient(
    endpoint,
    credential=key,
    preferred_locations=["East US"],
    read_consistency_strategy="Session",
)
orders = client.get_database_client("sales").get_container_client("orders")
```

Import `CosmosClient` from `azure.cosmos` for sync code or `azure.cosmos.aio`
for async code. In either case, create the client with the account URL and credential:

```python
client = CosmosClient(url, credential)
```

The credential is an account key, `{"masterKey": key}`, or a Microsoft Entra
token credential. The async client also accepts a sync token credential. The rules below
apply to [`from_connection_string`](#cosmosclientfrom_connection_string).

**Settings on `CosmosClient`**

| What changed | Why |
|---|---|
| In v4, the sync client contacted Cosmos DB during construction, and the async client did so when entering `async with`. In vNext, neither step contacts Cosmos DB. | If your app needs to check access at startup, read a database or container it uses before accepting traffic. |
| Both clients reject a blank account key at construction with `ValueError` and a non-string `masterKey` with `TypeError`. Passing an async credential to the sync client raises `TypeError`. | In v4, a blank key resulted in HTTP 401 and an async credential on the sync client raised `AttributeError`. |
| If the key is not valid Base64, the first operation that needs it raises `ValueError` before sending the request. | If the key is correctly encoded but wrong for the account, Cosmos DB returns HTTP 401. |
| Resource tokens are not supported. A credential with `resourceTokens` or `permissionFeed`, or a list of permissions, raises `ValueError`, even alongside `masterKey` | Use an account key or Microsoft Entra credential. Switching credentials does not preserve a resource token's per-user access rules |
| `retry_throttle_backoff_max` is renamed `throttle_retry_wait_threshold_seconds`. The old name raises `TypeError` naming the new one, even as `None` or alongside the new name | Use the [wait threshold](#throttle-threshold) v4 actually used, in seconds. For `0`, v4 used a nonzero `retry_backoff_max` if set, otherwise the retry policy's threshold (30 seconds by default). In vNext, `0` sets the threshold to zero. |
| General retry settings such as `retry_total` are removed | Only throttling retries can be tuned. See [removed options and replacements](#options-removed-from-every-call) |
| `connection_timeout` and `request_timeout` are rejected on the client | Use `timeout` for the call or page fetch, or `ConnectionPoolOptions` for a connection or a single attempt. See [timeouts](#timeout-settings-are-explicit-about-their-scope) |
| `consistency_level` is removed | Use [`read_consistency_strategy`](#read-consistency-strategy) to choose how reads see recent writes |
| `availability_strategy` | Omit it or pass `None` to keep hedging on for eligible reads. When at least two regions can serve the read, the client waits up to one second or half the operation timeout, whichever is shorter, before trying a second region. Without a timeout, it waits one second. Pass `False` to disable hedging or `{"threshold_ms": 100}` to set a 100 ms delay. See [hedging](#hedging-uses-one-threshold-not-progressive-threshold-steps). |
| `proxies`, `proxy_config`, `connection_verify`, `ssl_config`, `connection_cert` and `transport` raise `TypeError`, even as `None`. So do `ProxyConfiguration`, `SSLConfiguration` and `DisableSSLVerification` on a `ConnectionPolicy`. The `ProxyConfiguration` and `SSLConfiguration` classes are gone | Custom certificates and transports have no replacement in this preview |
| Proxies set in the environment, such as `HTTPS_PROXY`, are ignored by default; v4 used them. To use one for every client in the process, also set `AZURE_COSMOS_CONNECTION_POOL_IS_PROXY_ALLOWED=true`. For selected clients, pass `runtime=CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=True))`. See [`CosmosRuntime`](#cosmos-runtime) | Apps that require a proxy must explicitly enable it |
| Passing either `enable_endpoint_discovery` or `multiple_write_locations` raises `TypeError`, even for `False` or `None`. Explicitly setting `EnableEndpointDiscovery` or `UseMultipleWriteLocations` on a `ConnectionPolicy` also raises `TypeError` | Omit both settings. The SDK discovers the account's regions and uses its write configuration. `preferred_locations` and `excluded_locations` guide routing; they do not change which regions are writable |
| `user_agent_overwrite` raises `TypeError` on both clients, even as `None`. The hedging pool settings raise `TypeError` too, even as `None`: `availability_strategy_executor` on the sync client and `availability_strategy_max_concurrency` on the async client. The SDK sends requests to other regions itself. | See [unsupported settings](#unsupported-settings) |
| A bad `user_agent_suffix`, longer than 25 characters or containing anything other than ASCII letters, digits, `-`, `_`, `.` or `~`, raises `ValueError` during construction. v4 accepted it | The suffix is added to every request's User-Agent, so it is checked once, up front |
| `logger` selects the destination for [summaries](#logging) | Set it on the client, not on individual operations. |
| `diagnostics_handler` receives diagnostics for each completed operation or page fetch | The handler runs independently of [logging](#logging). |
| Both clients raise `TypeError` for an unknown keyword before contacting the account. v4 sync raised `TypeError` while contacting the account. v4 async raised it on entering `async with` and otherwise ignored the keyword | Correct misspellings such as `preferred_location` instead of `preferred_locations` |
| New settings: `read_consistency_strategy`, `throttle_retry_wait_threshold_seconds`, `runtime` (connection settings that several clients can share) and `utf8_decoding_mode` (`"Strict"` rejects invalid UTF-8 in responses, `"Lossy"` replaces it). v4 sync raised `TypeError` for them | |

<a id="read-consistency-strategy"></a>

**Choosing how reads see recent writes.** With
`read_consistency_strategy="Session"` on the client, the app's reads of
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

**Throttle retry settings.** For a 429 (too many requests), `retry_throttle_total`
limits the number of retries, not counting the initial request.
`throttle_retry_wait_threshold_seconds` applies to the combined waits between
retries. If the next wait would exceed the threshold and retries remain, the SDK
can still make one final retry. Use [`timeout`](#timeout-settings-are-explicit-about-their-scope)
to limit the operation (one page fetch by default for a listing or query).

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

<a id="cosmos-runtime"></a>

### `CosmosRuntime` and `ConnectionPoolOptions` (new)

A runtime holds the network connections and their settings. Several clients,
sync or async, can share one. Both types are new in `azure.cosmos`.

```text
ConnectionPoolOptions(*, connection_timeout=None, data_http_request_timeout=None,
                      metadata_http_request_timeout=None, idle_connection_timeout=None,
                      max_idle_connections_per_endpoint=None, proxy_allowed=None)

CosmosRuntime.create(*, connection_pool=None) -> CosmosRuntime
await CosmosRuntime.create_async(*, connection_pool=None) -> CosmosRuntime
```

In async code, use `await CosmosRuntime.create_async()` so other tasks can run
while the runtime starts.

| Rule | Detail |
|---|---|
| To create a runtime, call `CosmosRuntime.create()` or await `CosmosRuntime.create_async()` | Calling `CosmosRuntime()` directly raises `TypeError` |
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
    runtime: Optional[CosmosRuntime] = None,
    availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
    connection_policy: Optional[ConnectionPolicy] = None,
    connection_mode: Optional[Literal['Gateway', 0]] = None,
    preferred_locations: Union[Sequence[str], None, Unset] = UNSET,
    excluded_locations: Union[Sequence[str], None, Unset] = UNSET,
    headers: Optional[Mapping[str, str]] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    throughput_bucket: Optional[int] = None,
    timeout: Optional[float] = None,
    retry_throttle_total: Optional[int] = None,
    throttle_retry_wait_threshold_seconds: Optional[int] = None,
    no_response_on_write: Optional[bool] = None,
    enable_compact_utf8_item_writes: bool = False,
    logger: Optional[logging.Logger] = None,
    diagnostics_handler: Optional[Callable[[CosmosDiagnostics], None]] = None,
    user_agent_suffix: Optional[str] = None,
    utf8_decoding_mode: Optional[Literal['Strict', 'Lossy']] = None,
) -> 'CosmosClient':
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
    database: Union[str, DatabaseProxy, Mapping[str, Any]],
) -> DatabaseProxy:
    ...
```

## Account and database operations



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
# Autoscale: the service adjusts capacity, up to 10,000 RU/s.
client.create_database(
    "sales",
    offer_throughput=ThroughputProperties(auto_scale_max_throughput=10000),
)
```

Use `database, properties = client.create_database("sales", return_properties=True)`
to read the response headers and diagnostics from `properties`.

**Signature**

```python
def create_database(
    self,
    id: str,
    *,
    offer_throughput: Optional[Union[int, 'ThroughputProperties']] = None,
    initial_headers: Optional[dict[str, str]] = None,
    throughput_bucket: Optional[int] = None,
    return_properties: bool = False,
    content_type: Optional[str] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    offer_enable_ru_per_minute_throughput: Optional[bool] = None,
    disable_ru_per_minute_usage: Optional[bool] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> Union[DatabaseProxy, tuple[DatabaseProxy, CosmosDict]]:
    ...
```

### Why keep the create-if-not-exists methods?

Go v2 and Rust expose separate operations to read and create resources.
Python v5 retains `create_database_if_not_exists()` and
`create_container_if_not_exists()` from Python v4.

Consider two instances of an application starting at the same time. Both
need the same `orders` container.

| Step | Instance A | Instance B |
|---|---|---|
| 1 | Reads `orders`. The service returns 404. | Reads `orders`. The service returns 404. |
| 2 | Creates `orders`. | Attempts to create `orders`. The service returns 409 because creation has already started. |
| 3 | Receives the new container. | Reads `orders` again. The service reports that creation is still in progress. |
| 4 | | Retries the read and receives the existing container. |

Without these methods, each application that needs this behavior would have
to handle the conflict, distinguish a container that is still being created
from a missing container, and decide how long to retry.

Python v5 handles these steps within one operation timeout. It retries the
read, not the create request.

These methods do not ensure that an existing resource has the requested
settings. Applications that need to verify those settings must read and
compare them separately.

<a id="cosmosclientcreate_database_if_not_exists"></a>

### `CosmosClient.create_database_if_not_exists`

Returns the database if it exists, and creates it if it doesn't. Either way
the call returns a `DatabaseProxy`.

The [`create_database` argument and throughput rules](#cosmosclientcreate_database) apply here too.

**What changed for callers**

| What changed | Why |
|---|---|
| Invalid arguments raise an error even when the database already exists | v4 checked some arguments only when it had to create the database, so the same bad code passed or failed depending on the account |
| If another instance of the application creates the database first, Python v5 tries to read and return that database. The read can still fail or time out | Python v4 raised `CosmosResourceExistsError`, although the database already existed |

For example, each of these returned an existing `sales` database in v4,
and raised an error only when `sales` was missing. vNext raises the error
in both cases, before sending a request:

```python
client.create_database_if_not_exists("sales/")                     # ValueError
client.create_database_if_not_exists("sales", offer_throughput="4000")  # TypeError
```

**Signature**

```python
def create_database_if_not_exists(
    self,
    id: str,
    *,
    offer_throughput: Optional[Union[int, 'ThroughputProperties']] = None,
    initial_headers: Optional[dict[str, str]] = None,
    throughput_bucket: Optional[int] = None,
    return_properties: bool = False,
    content_type: Optional[str] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    offer_enable_ru_per_minute_throughput: Optional[bool] = None,
    disable_ru_per_minute_usage: Optional[bool] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> Union[DatabaseProxy, tuple[DatabaseProxy, CosmosDict]]:
    ...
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

<a id="database-list-arguments"></a>

| Arguments: what changed | Why |
|---|---|
| `max_item_count` must be `-1` (the service chooses) or 1 to 2,147,483,647. `0` and larger numbers raise `ValueError` when the method is called; `True` raises `TypeError` | v4 treated `0` as "not set" and sent `True` and larger numbers to the service as is. The service rejects page sizes above 2,147,483,647 with a 400, which v4 callers saw only at the first page |

**Timeout.** As in v4, `timeout` applies separately to each page by default.
To [use one time limit for the whole listing](#database-list-page-timeout),
pass `timeout_scope="operation"`. vNext rejects an invalid `timeout` when you
call `list_databases`, before you start reading pages.

**Signature** (the async client takes the same arguments and returns `CosmosAsyncItemPaged`)

```python
def list_databases(
    self,
    *,
    max_item_count: Optional[int] = None,
    initial_headers: Optional[dict[str, str]] = None,
    throughput_bucket: Optional[int] = None,
    read_consistency_strategy: Optional[str] = None,
    content_type: Optional[str] = None,
    continuation: Optional[str] = None,
    timeout_scope: Literal['page', 'operation'] = 'page',
    priority: Optional[Literal['High', 'Low']] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> CosmosItemPaged:
    ...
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

See the shared rules for
[`max_item_count`](#database-list-arguments) and [timeouts](#database-list-page-timeout).

**Signature** (the async client takes the same arguments and returns `CosmosAsyncItemPaged`)

```python
def query_databases(
    self,
    query: Optional[Union[str, dict[str, Any]]],
    *,
    parameters: Optional[list[dict[str, Any]]] = None,
    max_item_count: Optional[int] = None,
    initial_headers: Optional[dict[str, str]] = None,
    throughput_bucket: Optional[int] = None,
    read_consistency_strategy: Optional[str] = None,
    continuation: Optional[str] = None,
    timeout_scope: Literal['page', 'operation'] = 'page',
    priority: Optional[Literal['High', 'Low']] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> CosmosItemPaged:
    ...
```



### `CosmosClient.delete_database`

Deletes a database and everything in it. `database` can be an ID, a
`DatabaseProxy`, or a dictionary with an `id`. Success returns an empty `CosmosDict`.

```python
await client.delete_database("sales")
```

| [Condition](#conditional-requests) passed to `delete_database` | v4 | vNext |
|---|---|---|
| `If-Match` via `if_match` or `etag` with `match_condition=MatchConditions.IfNotModified` | A stale ETag stopped the delete (412), even though v4 warned that `etag` and `match_condition` were ignored. | Same protection, without the misleading warning. |
| `If-Match` in `initial_headers` | v4 did not send the header. A stale ETag did **not** stop the delete. | The service rejects the delete attempt if the ETag is stale. vNext raises `CosmosAccessConditionFailedError` (412). See [lost write responses](#lost-write-response). |
| `If-None-Match`, including `MatchConditions.IfModified` | v4 deleted the database even when the ETag matched. | The call raises `TypeError` before sending a request. The database is kept. |

```python
async def delete_database(
    self,
    database: Union[str, DatabaseProxy, dict[str, Any]],
    *,
    initial_headers: Optional[dict[str, str]] = None,
    throughput_bucket: Optional[int] = None,
    etag: Optional[str] = None,
    match_condition: Optional[MatchConditions] = None,
    if_match: Optional[str] = None,
    access_condition: Optional[Mapping[str, str]] = None,
    content_type: Optional[str] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> CosmosDict:
    ...
```

Both clients accept dictionary-like database properties containing `id`.
The async type hint lists only `dict` for this form.

<a id="databaseproxyread"></a>

### `DatabaseProxy.read`

Reads the database's own properties, such as `id` and `_etag`, and stores
them on the proxy. It doesn't read the data in the database's containers.

```python
database = client.get_database_client("sales")
properties = await database.read()
```

**What changed.** In v4, the sync client accepted `database.read(True)` and
`database.read(populate_query_metrics=True)`; the async client already rejected
both. In vNext, both clients raise `TypeError`. Remove the argument and call
`database.read()` instead.

Both clients now accept [`read_consistency_strategy`](#read-consistency-strategy)
on this call. They reject the [`session_token` keyword](#removed-session-and-metrics)
and [`If-Match`](#conditional-requests), which v4 allowed. To set a
[timeout](#timeout-settings-are-explicit-about-their-scope), pass `timeout=2`
directly; `request_options={"timeout": 2}` now raises `TypeError`.

```python
async def read(
    self,
    *,
    initial_headers: Optional[dict[str, str]] = None,
    read_consistency_strategy: Optional[str] = None,
    etag: Optional[str] = None,
    match_condition: Optional[MatchConditions] = None,
    if_none_match: Optional[str] = None,
    access_condition: Optional[Mapping[str, str]] = None,
    availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
    content_type: Optional[str] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    throughput_bucket: Optional[int] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> CosmosDict:
    ...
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
    return_properties: bool = False,
    content_type: Optional[str] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    throughput_bucket: Optional[int] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    offer_enable_ru_per_minute_throughput: Optional[bool] = None,
    disable_ru_per_minute_usage: Optional[bool] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> Union[ContainerProxy, tuple[ContainerProxy, CosmosDict]]:
    ...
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
    return_properties: bool = False,
    content_type: Optional[str] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    throughput_bucket: Optional[int] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    offer_enable_ru_per_minute_throughput: Optional[bool] = None,
    disable_ru_per_minute_usage: Optional[bool] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> Union[ContainerProxy, tuple[ContainerProxy, CosmosDict]]:
    ...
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

`delete_container` follows the same [conditional delete rules as `delete_database`](#cosmosclientdelete_database).
In vNext, a stale `If-Match` prevents deletion even when passed in `initial_headers`.
Passing `If-None-Match` raises `TypeError` without deleting the container.

Success returns an empty `CosmosDict` with the response headers and diagnostics.

```python
async def delete_container(
    self,
    container: Union[str, ContainerProxy, Mapping[str, Any]],
    *,
    initial_headers: Optional[dict[str, str]] = None,
    etag: Optional[str] = None,
    match_condition: Optional[MatchConditions] = None,
    if_match: Optional[str] = None,
    access_condition: Optional[Mapping[str, str]] = None,
    content_type: Optional[str] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    throughput_bucket: Optional[int] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> CosmosDict:
    ...
```

The sync signature is the same.

<a id="databaseproxyget_container_client"></a>

### `DatabaseProxy.get_container_client`

`database.get_container_client("orders")` returns a `ContainerProxy` for the
`orders` container. The proxy behavior and ID changes are the same as for
[`get_database_client`](#cosmosclientget_database_client).

**Signature (same on both clients)**

```python
def get_container_client(
    self,
    container: Union[str, ContainerProxy, Mapping[str, Any]],
) -> ContainerProxy:
    ...
```

<a id="databaseproxylist_containers"></a>

### `DatabaseProxy.list_containers`

Returns one dictionary per container in this database, such as
`{"id": "orders", ...}`. See the [paging example](#async-paging).

<a id="container-list-arguments"></a>

**What changed for callers**

See the shared rules for
[arguments](#database-list-arguments) and [timeouts](#database-list-page-timeout).

**Signature** (the async client takes the same arguments and returns `CosmosAsyncItemPaged`)

```python
def list_containers(
    self,
    *,
    max_item_count: Optional[int] = None,
    initial_headers: Optional[dict[str, str]] = None,
    read_consistency_strategy: Optional[str] = None,
    content_type: Optional[str] = None,
    continuation: Optional[str] = None,
    timeout_scope: Literal['page', 'operation'] = 'page',
    priority: Optional[Literal['High', 'Low']] = None,
    throughput_bucket: Optional[int] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> CosmosItemPaged:
    ...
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

`query_containers` checks the query text when the method is called:

| What changed | Why |
|---|---|
| An empty or whitespace-only query raises `ValueError` | v4 failed with a service syntax error when the first page was read |
| `query=None` with `parameters`, even `[]`, raises `ValueError` | Both v4 clients raised `ValueError` when the first page was read |

See the shared rules for [query text](#database-query-text),
[parameters](#database-query-parameters), [settings](#database-query-settings),
[`max_item_count`](#database-list-arguments) and [timeouts](#database-list-page-timeout).

**Signature** (the async client takes the same arguments and returns `CosmosAsyncItemPaged`)

```python
def query_containers(
    self,
    query: Optional[Union[str, dict[str, Any]]],
    *,
    parameters: Optional[list[dict[str, Any]]] = None,
    max_item_count: Optional[int] = None,
    initial_headers: Optional[dict[str, str]] = None,
    read_consistency_strategy: Optional[str] = None,
    continuation: Optional[str] = None,
    timeout_scope: Literal['page', 'operation'] = 'page',
    priority: Optional[Literal['High', 'Low']] = None,
    throughput_bucket: Optional[int] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> CosmosItemPaged:
    ...
```

<a id="databaseproxyreplace_container"></a>

### `DatabaseProxy.replace_container`

Replaces the settings of an existing container.

```python
container = await database.replace_container("orders", PartitionKey(path="/tenant"), default_ttl=86400)
```

**What changed for callers**

If you call `replace_container` without specifying which container to replace,
both vNext clients raise `TypeError` and name the missing `container` argument.
In v4, the error could be `KeyError` or `TypeError`. If your app catches
`KeyError` for this case, update it to catch `TypeError`.

| What changed | Why |
|---|---|
| vNext checks an `If-Match` header in `initial_headers`; v4 ignored it. Both versions check `etag` with `match_condition=IfNotModified`, despite v4's warning that `etag` was ignored | The service rejects that attempt with HTTP 412 if the ETag is stale. See [lost write responses](#lost-write-response). |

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
    return_properties: bool = False,
    vector_embedding_policy: Optional[dict[str, Any]] = None,
    etag: Optional[str] = None,
    match_condition: Optional[MatchConditions] = None,
    if_match: Optional[str] = None,
    access_condition: Optional[Mapping[str, str]] = None,
    content_type: Optional[str] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    throughput_bucket: Optional[int] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> Union[ContainerProxy, tuple[ContainerProxy, CosmosDict]]:
    ...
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

**What changed for callers**

| If your v4 code used... | What to do in vNext |
|---|---|
| Positional arguments on the sync client, such as `container.read(False, False, True)` to request quota information | Use `container.read(populate_quota_info=True)`. Both clients now require keyword arguments; v4 async already did. |
| `populate_query_metrics=True` | Remove it. This call reads container properties, not query results. v4 sync accepted the option; v4 async and both vNext clients raise `TypeError`. |
| `session_token` or `If-Match` | Both v4 clients accepted these options; even a stale `If-Match` did not stop the read. Both vNext clients raise `TypeError`. To read only if the container has changed, use [`If-None-Match`](#conditional-requests). |

**New option:** Both clients now accept [`read_consistency_strategy`](#read-consistency-strategy)
on `container.read()` to override the client's read strategy for this call.

```python
async def read(
    self,
    *,
    populate_partition_key_range_statistics: Optional[bool] = None,
    populate_quota_info: Optional[bool] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    initial_headers: Optional[dict[str, str]] = None,
    read_consistency_strategy: Optional[str] = None,
    etag: Optional[str] = None,
    match_condition: Optional[MatchConditions] = None,
    if_none_match: Optional[str] = None,
    access_condition: Optional[Mapping[str, str]] = None,
    availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
    content_type: Optional[str] = None,
    throughput_bucket: Optional[int] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> CosmosDict:
    ...
```

The sync signature is the same.

## Item operations and queries

<a id="containerproxycreate_item"></a>

### `ContainerProxy.create_item`

`create_item` adds a new item. In both versions, if an item with the same ID
and partition key already exists, the call raises `CosmosResourceExistsError`
(409) and leaves the stored item unchanged.

<a id="create-item-other-changes"></a>

<a id="item-bodies"></a>

| What changed from v4 | Why it matters for callers |
|---|---|
| **Only `body` can be passed by position.** v4 sync accepted `create_item(order, None, None, None, directive)`. v4 async already required `indexing_directive` by name. | Use `create_item(order, indexing_directive=directive)` on either vNext client. |
| **Drop `populate_query_metrics`; don't move it to a keyword.** `create_item(order, True)` on v4 sync requested query metrics, not indexing. The write succeeded with a deprecation warning. v4 async did not accept that positional argument. | A create is not a query. Both vNext clients reject the option with `TypeError`. Use `create_item(order)`. |
| **The body must be a mapping, such as a `dict`.** v4 raised `AttributeError` for a list or JSON string and `ValueError` for `None`. vNext raises `TypeError` for all three. | Pass the item itself, not its serialized JSON. For example, use `create_item(order)`, not `create_item(json.dumps(order))`. |
| **A missing or empty `id` now raises `ValueError` before the write.** By default, v4 sent the item and the service returned HTTP 400. | Supply a non-empty string `id`. Remove `enable_automatic_id_generation`, even if set to `False`. If your application generates IDs, generate the ID once and reuse it when retrying the create. |
| **`NaN` and infinity now raise `ValueError` before the write.** v4 sent the item and the service returned HTTP 400. | Neither value is a JSON number. Handle invalid numeric input before calling rather than catching a service error. |

**Method signature for sync and async clients**

```python
async def create_item(
    self,
    body: Mapping[str, Any],
    *,
    indexing_directive: Optional[int] = None,
    session_token: Optional[str] = None,
    initial_headers: Optional[dict[str, str]] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    no_response: Optional[bool] = None,
    throughput_bucket: Optional[int] = None,
    partition_key: Union[PartitionKeyType, Unset] = UNSET,
    content_type: Optional[str] = None,
    utf8_decoding_mode: Optional[Literal['Strict', 'Lossy']] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> CosmosDict:
    ...
```

<a id="containerproxyread_item"></a>

### `ContainerProxy.read_item`

`read_item` reads one item by ID and partition key. If that pair does not
exist, both versions raise `CosmosResourceNotFoundError` (404).

<a id="read-item-other-changes"></a>

| What changed from v4 | Why it matters for callers |
|---|---|
| **Drop `populate_query_metrics`.** v4 sync accepted `read_item(id, pk, False)` but warned that query metrics did not apply. v4 async already rejected a third positional argument. Neither vNext client accepts the option, even by name. | Use `read_item(id, pk)`. Reading one known item does not run a query. |
| **`If-None-Match` is now honored in `initial_headers`.** When the supplied ETag matched, v4 ignored the header and returned the item; vNext returns an empty result (304 Not Modified). Passing `etag` with `MatchConditions.IfModified` already worked in v4. | Keep the cached item when the result is empty. Do not use `If-Match` on a read: v4 returned the item even for a stale value; vNext raises `TypeError`. See [conditional requests](#conditional-requests). |
| **Invalid item addresses produce different errors.** An empty string ID produced HTTP 401 in v4; vNext returns HTTP 400. If the item is a dictionary and its `_self` value is not a string, vNext raises `TypeError` instead of v4's `AttributeError`. | Pass a non-empty ID or an item dictionary with a valid `_self` link. An empty ID is not a credential error. |
| **Hedging is on by default for eligible point reads.** vNext can try one additional region. It rejects `threshold_steps_ms`, which v4 (legacy Python) accepted. | Use `threshold_ms` to change the delay, not to enable hedging. Use `False` to turn it off. See [hedging](#hedging-uses-one-threshold-not-progressive-threshold-steps). |

<a id="older-containers-need-their-existing-partition-key-representation"></a>

**Older containers.** On a partitionless container, `read_item(..., partition_key=NonePartitionKeyValue)`
raises `ValueError` in vNext. On a container with a partition key, the same call
still reads an item whose partition-key field is missing, as it did in v4.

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
    priority: Optional[Literal['High', 'Low']] = None,
    throughput_bucket: Optional[int] = None,
    availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
    read_consistency_strategy: Optional[str] = None,
    if_none_match: Optional[str] = None,
    access_condition: Optional[Mapping[str, str]] = None,
    content_type: Optional[str] = None,
    utf8_decoding_mode: Optional[Literal['Strict', 'Lossy']] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> CosmosDict:
    ...
```

<a id="containerproxyread_items"></a>

### `ContainerProxy.read_items`

`read_items` reads a sequence of `(id, partition_key)` pairs. Both versions omit
missing items. Result order is not guaranteed.
Match results to requests by ID and partition key, not by list position.

For a hierarchical partition key, supply the complete key or a nonempty prefix.
A prefix contains the first one or more values in the order defined by the container.
For example, if the key is `/customerId` followed by `/region`, `("42", ["A"])`
returns every order with ID `42` for customer A across regions. `("42", ["A", "East"])`
selects only the East order. If several selections match the same item, it appears only once.

Python requires an item ID for each selection. It doesn't accept whole partitions,
feed ranges, or filters. Its `timeout` covers the whole call, not each page separately.

`max_item_count` sets the requested page size, not the total number of results.
`read_items()` fetches all pages and returns one list. A smaller page size can
mean more requests and a higher request charge. To reduce how many orders your
app loads at once, pass smaller groups of `(id, partition_key)` pairs in separate calls.

If you omit `max_fan_out` or pass `None` or `0`, one `read_items` call can read from up to
100 physical partitions. This limit counts partitions, not items or concurrent requests.
If the selection exceeds the limit, the call fails with HTTP 400, substatus 20118, before
reading any items. Set `max_fan_out` to a higher value to allow a wider read.

<a id="read-items-other-changes"></a>

| What changed from v4 | Why it matters for callers |
|---|---|
| **Concurrency controls are removed.** v4 accepted `max_concurrency` on both clients and `executor` on sync. vNext rejects these options with `TypeError`, even as `None`. | The SDK manages parallel reads. Omit these options rather than passing the old defaults. |
| **Invalid input is rejected before the read.** v4 accepted a generator, returned no match for a numeric ID, and returned HTTP 401 for an empty ID. vNext requires a sequence of pairs: a generator, malformed pair, or non-string ID raises `TypeError`; an empty ID raises `ValueError`. | Pass a list or tuple of pairs with non-empty string IDs. An invalid ID is no longer mistaken for a missing item or an authorization failure. |
| **Hierarchical partition key prefixes are now supported.** In v4, a single-item request with a missing key component failed at the service with HTTP 400. | A prefix can now match multiple items with the same ID. Supply the complete key to select just one. |
| **Cache staleness can be set per call.** v4 rejected `max_integrated_cache_staleness_in_ms`, even as `None`. | When using the integrated cache, set the maximum age of a cached result in milliseconds. `0` or `None` sends no limit. |
| **The reported request charge includes every page.** On a multi-page read, v4 could omit earlier pages from `x-ms-request-charge`. vNext reports the total for the call. | A higher reported charge does not by itself show that the read became more expensive. Compare complete reads of the same items. |

For per-call consistency, use [`read_consistency_strategy`](#read-consistency-strategy),
not `consistency_level`.

**Method signature for sync and async clients**

```python
async def read_items(
    self,
    items: Sequence[Tuple[str, PartitionKeyType]],
    *,
    max_fan_out: Optional[int] = None,
    read_consistency_strategy: Optional[str] = None,
    session_token: Optional[str] = None,
    initial_headers: Optional[dict[str, str]] = None,
    excluded_locations: Optional[list[str]] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    throughput_bucket: Optional[int] = None,
    max_integrated_cache_staleness_in_ms: Optional[int] = None,
    availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
    max_item_count: Optional[int] = None,
    utf8_decoding_mode: Optional[Literal['Strict', 'Lossy']] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> CosmosList:
    ...
```

<a id="containerproxyread_all_items"></a>

### `ContainerProxy.read_all_items` (removed)

`read_all_items()` was removed from the sync and async clients. To read every
item, use `container.query_items("SELECT * FROM c")`. If you used
`read_all_items(max_item_count=10)`, pass `max_item_count=10` to `query_items`;
it sets the page size, not the total number of items returned.

A saved v4 `read_all_items` continuation token cannot resume this query. Start the query from
the beginning and save its own continuation token after processing each page.

### `ContainerProxy.query_items`

`query_items` returns pages of SQL query results. Pass `partition_key` to
query one customer's items in a container partitioned by customer ID.

<a id="query-items-other-changes"></a>

| What changed from v4 | Why it matters for callers |
|---|---|
| **`enable_cross_partition_query` was removed.** v4 sync required `True` for a cross-partition query. | Omit the flag on both clients. If you previously passed `False` to prevent a wider query, pass `partition_key` or `feed_range` to restrict the read. |
| **Sync `query_items` rejects a fourth positional argument.** Passing four or more raises `TypeError`. | Only `query`, `parameters` and `partition_key` can be positional. Remove the old fourth argument, `enable_cross_partition_query`, and pass options such as `max_item_count` by name. |
| **An empty partition key list or tuple raises `ValueError`.** | Pass at least one component. To query across partitions, omit `partition_key` instead of passing `[]` or `()`. |
| **A new query can read up to 100 physical partitions by default.** A query that needs more fails with HTTP 400 before reading items. | To allow a query to read up to 150 partitions, pass `max_fan_out=150`. `None` and `0` both use 100. This does not limit how many requests run at once. |
| **The default limit for buffered vector and hybrid searches is 1,000 rows.** v4 allowed 50,000 by default for vector search. A cross-partition vector search with `TOP 1001` now raises `ValueError` by default. | Pass `max_buffered_query_window=1001` for that query. Count rows skipped by `OFFSET` as well as rows requested. Changing `max_item_count` only changes the page size. `max_buffered_query_window=0` sets the limit to zero. To use the default of 1,000, omit the option or pass `None`. |
| **The two search limit environment variables are no longer supported.** Setting either `AZURE_COSMOS_MAX_ITEM_BUFFER_VECTOR_SEARCH` or `AZURE_COSMOS_HYBRID_SEARCH_MAX_ITEMS` raises `ValueError` even for `SELECT * FROM c`. | Unset both variables. Pass `max_buffered_query_window` only on queries that need a different limit. |
| **`query_plan_mode` controls how the client prepares a cross-partition query.** | The default, `"LocalPreferred"`, tries to prepare the query locally and asks the gateway if needed. Use `"GatewayOnly"` to always request the query plan from the gateway. |
| **A missing query no longer reads the whole container.** v4 returned every item when the query was omitted or `None`. vNext raises `TypeError` at the call; an empty string raises `ValueError` instead of v4's service-side 400. | To read every item, use `container.query_items("SELECT * FROM c")`. |
| **Invalid parameters and options fail at the call.** v4 could return no matches for a parameter missing its `value` or ignore an extra key. vNext raises `ValueError` for either. It also rejects values such as `max_item_count="2"` or `enable_scan_in_query="yes"` with `TypeError`. | A malformed parameter is no longer mistaken for a valid query with no results. Pass [query parameters](#database-query-parameters) as a list of dictionaries with `name` and `value` keys, and use the declared option types. |
| **Use explicit routing options.** v4 accepted `partition_key_range_id`; vNext rejects it. vNext also rejects routing headers that v4 ignored. | Use `partition_key` for a logical partition or [`feed_range`](#containerproxyread_feed_ranges) for a range. Use `max_item_count` and `continuation_token_limit` for paging rather than setting raw headers. |
| **A feed range whose two ends are equal selects one partition key.** `feed_range_from_partition_key` returns this kind of range. In v4, the same range with its upper end excluded failed with a 400 error. vNext returns that key's items whether or not the upper end is included. | Pass the range unchanged. A range with equal ends that excludes its lower end contains no keys and raises `ValueError`. |
| **More cross-partition aggregates run, but an aggregate can return no row.** vNext supports `GROUP BY` and `SELECT COUNT(1) FROM c` without `VALUE`. For `SELECT VALUE MAX(c.total)` with no matches, v4 returned `[None]`; vNext returns `[]`. The same difference applies to `AVG` over mixed numeric and string values. | Don't assume an aggregate always returns a first row. A count of zero, a row containing `None`, and no row are different results. |
| **Unordered cross-partition `DISTINCT` needs a total-result limit.** v4 returned every distinct status. In vNext, `SELECT DISTINCT VALUE c.status FROM c` raises `ValueError` (400/20125) during iteration. | To get all statuses, add `ORDER BY c.status`. Use `TOP` or `LIMIT` only if a partial answer is acceptable. A smaller `max_item_count` changes page size, not the total. |
| **Mixed-type ordering no longer reliably signals bad data.** For a cross-partition `ORDER BY` comparing numbers and strings, v4 raised `ValueError`; vNext returns sorted results without converting the strings to numbers. | If numeric ordering matters, validate the stored values rather than relying on the query to reject them. |
| **Read page headers from the pager.** | To measure the cost of a query, read `x-ms-request-charge` from `pager.get_response_headers()` after each page and add the charges. |
| **A vector or hybrid search across partitions without `TOP` or `LIMIT` has a new error message.** It still raises `ValueError`, but the message now names `ClientBufferedQueryRequiresFiniteWindow` and the 1000-row limit. v4's message warned about RU cost. | Apps that match on the old message text must update it. |

**Saving and resuming progress.** Start a new query after migrating. Don't rely
on a saved v4 continuation token. To keep reading results, use the same iterator. You don't
need to request a continuation token between pages.

To resume later, process the whole page, then save `pages.continuation_token`
before requesting the next page. If the next fetch fails or is cancelled,
resume from the last continuation token you saved. You may need to process some
items again if you didn't save a continuation token after every page.

Pass the continuation token unchanged to `by_page(continuation_token=token)` with the same
query, parameters, and partition scope. If you used `feed_range`, use that same
range, not an equivalent `partition_key`. Omit the continuation token to start over. An empty
string raises `ValueError`.

Cross-partition queries with `ORDER BY`, `TOP`, or `OFFSET ... LIMIT` can support
resuming. Some queries, such as `GROUP BY`, can return more results even when
reading `pages.continuation_token` raises `ValueError`. Continue reading from
the same iterator.

**Vector search exception.** Unlike v4, vNext does not support cross-partition
`DISTINCT` with `ORDER BY VectorDistance(...)`, even with a result limit.
Removing `DISTINCT` can return duplicates; removing `ORDER BY` loses the
similarity ranking.

**Sync signature.** The async client takes the same
options by name only after `query` and returns
`CosmosAsyncItemPaged`.

```python
def query_items(
    self,
    query: str,
    parameters: Optional[list[dict[str, object]]] = None,
    partition_key: Optional[PartitionKeyType] = None,
    *,
    max_item_count: Optional[int] = None,
    enable_scan_in_query: Optional[bool] = None,
    populate_query_metrics: Optional[bool] = None,
    continuation_token_limit: Optional[int] = None,
    max_fan_out: Optional[int] = None,
    max_buffered_query_window: Optional[int] = None,
    query_plan_mode: Optional[Literal["LocalPreferred", "GatewayOnly"]] = None,
    full_text_score_scope: Optional[Literal["Local", "Global"]] = None,
    initial_headers: Optional[dict[str, str]] = None,
    max_integrated_cache_staleness_in_ms: Optional[int] = None,
    populate_index_metrics: Optional[bool] = None,
    populate_query_advice: Optional[bool] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    session_token: Optional[str] = None,
    throughput_bucket: Optional[int] = None,
    availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
    feed_range: Optional[dict[str, Any]] = None,
    read_consistency_strategy: Optional[str] = None,
    continuation: Optional[str] = None,
    utf8_decoding_mode: Optional[Literal['Strict', 'Lossy']] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> CosmosItemPaged:
    ...
```

<a id="containerproxyquery_items_change_feed"></a>

### `ContainerProxy.query_items_change_feed`

In legacy Python v4, `LatestVersion` returned the item itself. In vNext,
it returns a change record. Replace `item["id"]` with `change["current"]["id"]`.

Direct iteration skips empty pages and stops once all ranges in the requested
scope have reported no changes since the last item. `by_page()` returns empty
pages and continues polling. When you start at a specific `datetime`, direct
iteration checks once more if the first page is empty.

After processing a whole page, save `pages.continuation_token`. To resume,
pass the saved continuation token unchanged to the same container:

```python
feed = orders.query_items_change_feed(continuation=token)
```

The continuation token restores the original mode and partition key or feed range. For
example, if you saved a continuation token while reading orders for customer `"a"`, you
don't need to pass `partition_key="a"` again. Passing `partition_key="b"`
raises `ValueError` rather than starting partway through customer `"b"`'s changes.

A new feed can cover up to 100 physical partitions by default. If your container
has 150 physical partitions and you want to read all of them, pass `max_fan_out=150`.
This limits how many partitions the feed covers, not how many requests run at
once. `None` and `0` use the default. Resuming from a continuation token skips this check.

<a id="query-items-change-feed-other-changes"></a>

| What changed from v4 | Why it matters for callers |
|---|---|
| **A v4 continuation token cannot resume a vNext change feed.** Passing it or a raw service ETag as `continuation` raises `ValueError`; the SDK does not silently restart. | Choose a starting point at migration. For `LatestVersion`, `"Beginning"` can replay changes and `"Now"` can skip changes since the last v4 poll. A fresh `AllVersionsAndDeletes` feed must start at `"Now"`. |
| **Explicit partition-key values select that key.** In v4, `partition_key=None`, `""`, `0`, and `False` each returned changes from the whole container. In vNext, each returned changes only for the specified key. | Omit `partition_key` if you mean no key filter. Passing `None` selects the JSON `null` key. |
| **A feed range whose two ends are equal selects one partition key.** In v4, that range with its upper end excluded raised `IndexError`. vNext returns the changes for that key whether or not the upper end is included. | Pass the range unchanged. A range with equal ends that excludes its lower end contains no keys and raises `ValueError`. |
| **`by_page()` returns an empty page with a continuation token.** v4 ended the poll without that page. | Save the continuation token even when the page contains no items. Don't stop at the first empty page. |
| **All arguments are keyword-only.** v4 sync accepted `partition_key_range_id`, `is_start_from_beginning`, `continuation`, and `max_item_count` by position. v4 async already required keywords. | Use named arguments on both clients. Prefer `feed_range` to the deprecated range ID. If you still pass an ID, an empty string or integer fails at the call; an unknown string ID raises `ValueError` when the first page is read. |
| **Invalid continuation tokens, start times, and page sizes fail at the call.** `continuation=""` now raises `ValueError`; v4 returned no pages. A numeric continuation token raises `TypeError`; v4 raised `AttributeError` during iteration. A `start_time` that isn't a `datetime` or a string, such as `1.2`, raises `TypeError` at the call; v4 raised `AttributeError`. For `max_item_count`, v4 accepted `0` and `"2"`; vNext raises `ValueError` and `TypeError`, respectively. | To start fresh, omit `continuation` and choose a `start_time`. To resume, pass the saved continuation token. Pass `start_time` as a `datetime`, `"Now"`, or `"Beginning"`. Pass a valid integer for page size. |
| **Omit `availability_strategy` and `content_type`.** v4 accepted these options; both vNext clients reject them with `TypeError`. | Change-feed reads do not support starting an alternate-region read when a poll is slow, and the SDK sets the content type. |

**Sync signature** (the async client takes the same arguments and returns `CosmosAsyncItemPaged`)

```python
def query_items_change_feed(
    self,
    *,
    read_consistency_strategy: Optional[str] = None,
    max_fan_out: Optional[int] = None,
    partition_key: Union[PartitionKeyType, Unset] = UNSET,
    max_item_count: Optional[int] = None,
    start_time: Optional[Union[datetime, Literal['Now', 'Beginning']]] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    mode: Optional[Literal['LatestVersion', 'AllVersionsAndDeletes']] = None,
    feed_range: Optional[dict[str, Any]] = None,
    continuation: Optional[str] = None,
    partition_key_range_id: Optional[str] = None,
    is_start_from_beginning: Optional[bool] = None,
    session_token: Optional[str] = None,
    utf8_decoding_mode: Optional[Literal['Strict', 'Lossy']] = None,
    throughput_bucket: Optional[int] = None,
    initial_headers: Optional[dict[str, str]] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> CosmosItemPaged:
    ...
```

<a id="containerproxyupsert_item"></a>

### `ContainerProxy.upsert_item`

In both v4 and vNext, `upsert_item(order)` creates the order if its ID and
partition key do not already exist together. Otherwise it replaces the **whole
order**: properties omitted from `order` are removed.

<a id="upsert-item-other-changes"></a>

| What changed from v4 | What callers should do |
|---|---|
| **vNext checks `If-Match` in `initial_headers`.** For an existing order, v4 ignored `initial_headers={"If-Match": old_etag}` and overwrote the order. If the ETag is stale, the service rejects that attempt and vNext raises `CosmosAccessConditionFailedError` (HTTP 412). See [lost write responses](#lost-write-response). | Use `etag=old_etag, match_condition=MatchConditions.IfNotModified` to protect an existing order in **both** versions. If the order has been deleted, both versions can recreate it even with that condition. Use [`replace_item`](#containerproxyreplace_item) if a missing order must stay missing. |
| **Only `body` can be positional.** On v4 sync, `upsert_item(order, True)` set the deprecated `populate_query_metrics` option. v4 async already rejected a second positional argument. | Use `upsert_item(order)` on either vNext client. Drop the metrics option rather than passing it by name; it does not apply to a write. |
| **Invalid bodies now raise `TypeError` consistently.** v4 raised `AttributeError` for a list or JSON string. For `None`, v4 sync raised `ValueError` and v4 async raised `TypeError`. | Pass a mapping such as `order`, not `json.dumps(order)`. |
| **A missing or empty `id` now raises `ValueError`.** v4 sent the write and the service returned HTTP 400. | Supply a non-empty `id`; upsert does not generate one. |
| **`NaN` or infinity now raises `ValueError` when the SDK takes the partition key from the body.** v4 returned HTTP 400. With an explicitly supplied partition key, vNext can still return HTTP 400. | Use finite numbers in the order. Do not rely on every invalid number producing a service error. |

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
    priority: Optional[Literal['High', 'Low']] = None,
    no_response: Optional[bool] = None,
    throughput_bucket: Optional[int] = None,
    partition_key: Union[PartitionKeyType, Unset] = UNSET,
    if_match: Optional[str] = None,
    access_condition: Optional[Mapping[str, str]] = None,
    content_type: Optional[str] = None,
    utf8_decoding_mode: Optional[Literal['Strict', 'Lossy']] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> CosmosDict:
    ...
```

<a id="containerproxyreplace_item"></a>

### `ContainerProxy.replace_item`

In both v4 and vNext, `replace_item(item, body)` replaces the **whole item**.
Omitted properties are removed. If the target does not exist, the call raises
`CosmosResourceNotFoundError` (404); it never creates an item.

The choice of `item` matters if an order is deleted and recreated with the same
ID and partition key. `replace_item("order-42", body)` targets the order that
exists now. `replace_item(previously_read_order, body)` targets the original
order and returns 404 rather than overwriting its successor.

<a id="replace-item-other-changes"></a>

| What changed from v4 | What callers should do |
|---|---|
| **vNext checks `If-Match` in `initial_headers`.** v4 ignored the header and overwrote the item. If the ETag is stale, the service rejects that attempt and vNext raises `CosmosAccessConditionFailedError` (412). See [lost write responses](#lost-write-response). | Use `etag=order["_etag"], match_condition=MatchConditions.IfNotModified` to reject a stale replacement in both versions. |
| **A standalone replace now accepts an encoded JSON object** as `str`, `bytes`, or `bytearray`. v4 raised `AttributeError` for all three. | Pass the encoded object directly if you already have it. For a batch replace, pass a mapping instead. |
| **Invalid bodies fail differently.** A Python list or `None` now raises `TypeError` instead of `AttributeError`. When the SDK reads the partition key from the body, malformed JSON, an encoded array such as `"[]"`, and `NaN` or infinity raise `ValueError`. v4 returned HTTP 400 for `NaN` or infinity in a mapping. | Supply a JSON object with finite numbers. If you supply the partition key separately, invalid JSON can still produce HTTP 400. |
| **Only `item` and `body` can be positional.** On v4 sync, the third argument in `replace_item(id, body, False)` was `populate_query_metrics`. v4 async already rejected it. | Use `replace_item(id, body)`. Drop the metrics option rather than passing it by name. |
| **A non-string `_self` in the target mapping now raises `TypeError`** instead of v4's `AttributeError`. A missing `_self` still raises `KeyError`. | If you have only an ID, pass the ID string, not `{"id": id}`. |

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
    priority: Optional[Literal['High', 'Low']] = None,
    no_response: Optional[bool] = None,
    throughput_bucket: Optional[int] = None,
    partition_key: Union[PartitionKeyType, Unset] = UNSET,
    if_match: Optional[str] = None,
    access_condition: Optional[Mapping[str, str]] = None,
    content_type: Optional[str] = None,
    utf8_decoding_mode: Optional[Literal['Strict', 'Lossy']] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> CosmosDict:
    ...
```

<a id="containerproxydelete_item"></a>

### `ContainerProxy.delete_item`

`delete_item(item, partition_key)` deletes one item and returns an empty
`CosmosDict`. If the item is missing from that partition, the call raises
`CosmosResourceNotFoundError` (404).

The choice of `item` matters if an order is deleted and recreated with the same
ID and partition key. `delete_item("order-42", pk)` deletes the order that
exists now. `delete_item(previously_read_order, pk)` targets the original order,
so it raises 404 and leaves the new order in place. To protect against an
**update** to an existing order, pass `etag=order["_etag"], match_condition=MatchConditions.IfNotModified`.
Both versions reject a stale ETag with `CosmosAccessConditionFailedError` (412).
See [lost write responses](#lost-write-response) for why a delete can return 404.

<a id="delete-item-other-changes"></a>

| What changed from v4 | What callers should do |
|---|---|
| **vNext checks `If-Match` in `initial_headers`.** v4 ignored the header and deleted the order. If the order exists but the ETag is stale, the service rejects that delete attempt with 412. | Use `etag` with `MatchConditions.IfNotModified` if the same code must protect the order on both versions. |
| **`If-None-Match` in `initial_headers` is rejected.** v4 deleted the order even when the header matched its current ETag. vNext raises `TypeError` and keeps the order. | Remove the header for an unconditional delete. To delete only the version you read, use `If-Match`, not `If-None-Match`. |
| **Only `item` and `partition_key` can be positional.** On v4 sync, the third argument in `delete_item(id, pk, False)` was `populate_query_metrics`. v4 async already rejected it. | Use `delete_item(id, pk)`. Drop the metrics option rather than passing it by name. |
| **A non-string `_self` in the target mapping now raises `TypeError`** instead of v4's `AttributeError`. A missing `_self` still raises `KeyError`. | Pass the previously read order, or pass its ID string. A mapping containing only `id` is not a substitute for the ID string. |

**Method signature for sync and async clients**

```python
async def delete_item(
    self,
    item: Union[str, Mapping[str, Any]],
    partition_key: PartitionKeyType,
    *,
    session_token: Optional[str] = None,
    initial_headers: Optional[dict[str, str]] = None,
    etag: Optional[str] = None,
    match_condition: Optional[MatchConditions] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    throughput_bucket: Optional[int] = None,
    if_match: Optional[str] = None,
    access_condition: Optional[Mapping[str, str]] = None,
    content_type: Optional[str] = None,
    utf8_decoding_mode: Optional[Literal['Strict', 'Lossy']] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> CosmosDict:
    ...
```

<a id="containerproxydelete_all_items_by_partition_key"></a>

### `ContainerProxy.delete_all_items_by_partition_key`

In both v4 and vNext, `orders.delete_all_items_by_partition_key("customer-17")`
requests deletion of every order with that partition key. Orders under other
keys are unaffected. The account must have partition-key deletion enabled;
otherwise the call fails with HTTP 400.

An empty `CosmosDict` confirms the service **accepted the request**, not that
background deletion has finished. `partition_key=None`
selects the JSON `null` key; it does not mean all partitions. For a hierarchical
key, supply every level. Too few or too many values fail with HTTP 400.

| What changed from v4 | What callers should do |
|---|---|
| **An ETag cannot protect a partition-wide delete.** v4 accepted `etag` with `MatchConditions.IfNotModified` and deleted the selected items even when the ETag did not match. vNext raises `TypeError` and leaves the items in place. | Use this call only when the intent is to delete the whole key's contents regardless of item version. To delete only the version of an item you read, use [`delete_item`](#containerproxydelete_item) with its ETag. |
| **Options that don't apply are rejected.** vNext raises `TypeError` for `no_response`, `content_type` and `utf8_decoding_mode`, and for headers that set a partition key or partition key range, such as `x-ms-documentdb-partitionkey`. | Remove these options and headers. The `partition_key` argument alone selects what is deleted. |
| **The trigger keywords were removed.** v4 accepted `pre_trigger_include` and `post_trigger_include` as arguments. vNext rejects either keyword with `TypeError`, even when set to `None`. | Omit the keyword rather than setting it to `None`. See [removed trigger options](#script-apis-removed-in-vnext). |

**Sync signature** (on the async client, await the call with the same arguments)

```python
def delete_all_items_by_partition_key(
    self,
    partition_key: PartitionKeyType,
    *,
    session_token: Optional[str] = None,
    throughput_bucket: Optional[int] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    initial_headers: Optional[dict[str, str]] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> CosmosDict:
    ...
```

<a id="containerproxypatch_item"></a>

### `ContainerProxy.patch_item`

In both v4 and vNext, `patch_item` applies the listed changes to an existing
item and returns the updated item by default. A missing item raises
`CosmosResourceNotFoundError` (404). To patch only a paid order, pass
`filter_predicate="FROM c WHERE c.status = 'paid'"`. If the order doesn't
match the filter, the service rejects the patch without applying it. vNext
raises `CosmosAccessConditionFailedError` (412).

<a id="patch-item-how-it-runs"></a>

`patch_strategy` selects where the change is applied. `ServerSide` sends the patch to the service
and supports up to 10 operations. `ClientSide` reads the item and conditionally replaces it; it
cannot be combined with `filter_predicate`. If you omit the strategy, the SDK uses `ServerSide`
when a filter is present and `Auto` otherwise.

For a client-side patch, read the tracking ID from `result.patch_tracking_id`.
If the call raises `CosmosHttpResponseError` or `CosmosClientTimeoutError`,
check `error.patch_tracking_id` on the exception. It is `None` if no ID is
available. Reuse the ID only when retrying the same change. For example, if
an increment times out, pass the same `patch_tracking_id` when retrying that
increment, not when starting a new one.

<a id="patch-item-other-changes"></a>

| What changed from v4 | What callers should do |
|---|---|
| **vNext checks `If-Match` in `initial_headers`.** v4 ignored that header and changed the item. If the ETag is stale, the service rejects that patch attempt with 412. See [lost write responses](#lost-write-response). With `If-None-Match`, v4 applied the patch even when the ETag matched; vNext rejects the condition with `TypeError`. | To patch only the version you read, use `etag=order["_etag"], match_condition=MatchConditions.IfNotModified`. This works in both versions. |
| **An increment or array append without `filter_predicate` can cost more request units and add `_azsdkPatchTracking` to the stored item.** v4 did not add this field. vNext uses it to avoid applying the same change twice during an SDK retry. | The SDK manages the field during `patch_item`. If you later replace the whole item with `replace_item` or `upsert_item`, include the field unchanged when present. Editing the dictionary returned by a read and sending it back retains the field; rebuilding the item from selected fields can drop it. |
| **Concurrent increments to the same item can return HTTP 412 even if you supplied no ETag.** vNext checks for intervening writes rather than overwriting another caller's update. | Handle `CosmosAccessConditionFailedError`; do not count a failed increment as successful. |
| **v4 rejected a patch with more than 10 operations (HTTP 400).** In this preview, the default strategy can apply more than 10 client-side when no `filter_predicate` is set. | Keep filtered patches and explicit `ServerSide` patches to 10 operations or fewer. Do not remove a filter just to exceed the limit: that also removes the condition protecting the update. |
| **`patch_operations` must be a non-empty list of dictionaries.** v4 treated an empty list as a successful no-op and accepted a tuple. vNext raises `ValueError` for an empty list and `TypeError` for a non-list input or a non-dictionary entry. | If there are no changes, skip the call. Otherwise pass a list such as `[{"op": "set", "path": "/status", "value": "shipped"}]`. |
| **Invalid values now raise Python exceptions instead of HTTP 400.** `NaN` or infinity in a patch value raises `ValueError`; a non-string `filter_predicate` raises `TypeError`. | Use finite numbers and pass the predicate as a SQL string. |
| **A non-string `_self` in the target dictionary now raises `TypeError`** instead of v4's `AttributeError`. | Pass the item returned by a read, or pass its ID string. |

**Sync signature** (on the async client, await the call with the same arguments)

```python
def patch_item(
    self,
    item: Union[str, dict[str, Any]],
    partition_key: PartitionKeyType,
    patch_operations: list[dict[str, Any]],
    *,
    filter_predicate: Optional[str] = None,
    patch_strategy: Optional[Literal["Auto", "ServerSide", "ClientSide"]] = None,
    patch_tracking_id: Optional[Union[str, UUID]] = None,
    session_token: Optional[str] = None,
    etag: Optional[str] = None,
    match_condition: Optional[MatchConditions] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    no_response: Optional[bool] = None,
    throughput_bucket: Optional[int] = None,
    if_match: Optional[str] = None,
    access_condition: Optional[Mapping[str, str]] = None,
    content_type: Optional[str] = None,
    utf8_decoding_mode: Optional[Literal['Strict', 'Lossy']] = None,
    initial_headers: Optional[dict[str, str]] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> CosmosDict:
    ...
```

<a id="containerproxyexecute_item_batch"></a>

### `ContainerProxy.execute_item_batch`

In both v4 and vNext, `execute_item_batch` runs 1–100 operations in order
against one full partition key. In each attempt, all writes commit together or none do. Success
returns a `CosmosList` with one result per entry, in the same order. Each result
includes `statusCode` and `requestCharge`; a delete has no item body.

If an entry fails, `CosmosBatchOperationError.error_index` identifies it,
counting from zero. For example, if the batch creates an order and then tries
to create a receipt that already exists, `error_index` is `1`,
`operation_responses` contains statuses `[424, 409]`, and that attempt
doesn't create the order. A request rejected as a whole, such as an empty batch, raises
`CosmosHttpResponseError` instead.

**A failed retry doesn't undo an earlier successful batch.** Suppose a batch
creates a receipt and confirms `order-42`. The service saves both changes,
but the response is lost. When vNext retries, creating the receipt fails
with 409 because it already exists. The order update reports 424 because
the batch failed. Neither change was committed by the retry. Both changes
from the first attempt are still saved.

If a batch times out, or fails with 409 or 412 on an entry you expected to
succeed, check whether the original changes were saved before submitting
the batch again.

Once the service confirms the batch outcome, vNext returns the results or reports
the batch failure even if the timeout expires while Python processes the response.

<a id="execute-item-batch-other-changes"></a>

Unlike v4, this preview rejects a `patch` entry with `ValueError` before sending any part of
the batch. No entry runs, including entries before the patch.

`execute_item_batch` returns a result for each operation even when write bodies are
suppressed. Pass `no_response=False` to request bodies or `True` to suppress write
bodies for this batch. If omitted, the client setting applies; with neither set,
write bodies are skipped. A read in a mixed batch can then return
status 200 without a `resourceBody`. Python passes through any read body the
service returns. Pass `no_response=False` if the application needs that body.

| What changed from v4 | What callers should do |
|---|---|
| **Reusing an options dictionary no longer drops the condition from later entries.** In v4, if two entries shared `{"if_match_etag": etag}`, the first could remove the ETag from the dictionary and the second could run unconditionally. vNext leaves the dictionary unchanged and checks the ETag on both entries. | Supply the ETag of the item each entry is meant to protect. If a later entry uses a stale ETag, the service returns 412 and rolls back that batch attempt. |
| **Unsupported conditions now raise `TypeError` before the batch is sent.** Only `upsert`, `replace` and `delete` accept `if_match_etag`. No entry accepts `if_none_match_etag`. In v4, an `upsert` with `if_none_match_etag="*"` could overwrite an existing item. | Use `create` if the item must not already exist. To update an existing version, put `if_match_etag` on the individual `replace` entry. An `upsert` can create a missing item even with `if_match_etag`. |
| **An `if_match_etag` value must be a nonblank string.** `None` or a number now raises `TypeError`; an empty or whitespace-only string raises `ValueError`. In v4, `None` and `""` allowed the write without a check. | Pass the item's ETag. Omit the option only if the write is intentionally unconditional. |
| **Malformed entries now fail before any write.** An unknown operation, a missing or extra field, or the wrong argument count raises `ValueError` with the entry index. A non-string operation name raises `TypeError`. In v4, a typo such as `"updsert"` after a valid `"upsert"` could repeat the first operation instead. | Use `(name, args)` or `(name, args, options)` and correct the entry at the reported index. |
| **Unsupported entry options now raise `TypeError`.** For example, v4 ignored `filter_predicate` on a `delete` entry and deleted the item even when the predicate was false. vNext rejects the batch and keeps the item. | For a version-checked delete, use `if_match_etag`. |
| **Batch item bodies are validated before the write.** `create`, `upsert`, and `replace` require a mapping. A list or JSON string raises `TypeError`; `NaN` or infinity raises `ValueError` instead of v4's HTTP 400. | Pass the item itself, not its serialized JSON. Unlike standalone `replace_item`, a batch `replace` does not accept an encoded JSON object. |

**Method signature for sync and async clients**

```python
async def execute_item_batch(
    self,
    batch_operations: Sequence[Union[Tuple[str, Tuple[Any, ...]], Tuple[str, Tuple[Any, ...], dict[str, Any]]]],
    partition_key: PartitionKeyType,
    *,
    no_response: Optional[bool] = None,
    session_token: Optional[str] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    throughput_bucket: Optional[int] = None,
    content_type: Optional[str] = None,
    utf8_decoding_mode: Optional[Literal['Strict', 'Lossy']] = None,
    initial_headers: Optional[dict[str, str]] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> CosmosList:
    ...
```

<a id="containerproxysemantic_rerank"></a>

### `ContainerProxy.semantic_rerank`

This provisional API ranks a list of documents by relevance to `context`.
For example, an app can rank product descriptions against a customer's
search text. The result is a `CosmosDict` with the ranked results.

Use `options` for ranking settings such as `top_k` and `return_documents`.

`semantic_rerank()` sends `context` and `documents` to the ranking service
specified by `AZURE_COSMOS_SEMANTIC_RERANKER_INFERENCE_ENDPOINT`. It uses a
Microsoft Entra ID credential and doesn't read documents from the container.
If the endpoint is missing, the call raises `ValueError` before sending a request.

`ConnectionPolicy.InferenceRequestTimeout` limits how long each attempt waits
for a connection and for response data (5 seconds each by default). The client
can retry a connection failure up to three times, so the whole call can take
longer. It doesn't retry HTTP 429 or 500 responses. The client's `timeout` and
`CosmosRuntime` settings don't apply.

Closing `CosmosClient` also closes the separate HTTP client used for reranking.

**Sync signature** (on the async client, await the call with the same arguments)

```python
def semantic_rerank(
    self,
    *,
    context: str,
    documents: list[str],
    options: Optional[dict[str, Any]] = None,
) -> CosmosDict:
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

`database.get_throughput()` reads the database's shared capacity.
`container.get_throughput()` reads capacity dedicated to that container; it
does not fall back to the database setting. Both return `None` if the resource
exists but has no throughput setting of its own. This does not mean zero capacity.

When a setting exists, `ThroughputProperties` reports **configured capacity**,
not current consumption. For manual throughput, read `offer_throughput` in RU/s.
For autoscale, read
`auto_scale_max_throughput`; `offer_throughput` is `None`, not zero.

<a id="missing-throughput"></a>

| Scenario | v4 behavior | What vNext changes and why |
|---|---|---|
| The app reads database or container throughput. | The declared return type was `ThroughputProperties`. | The return type is `Optional[ThroughputProperties]`. Check for `None` before reading capacity or response headers. |
| An existing database has no shared throughput. | Raised `AttributeError` in emulator checks. | `database.get_throughput()` returns `None`. A missing database still raises `CosmosResourceNotFoundError` (404). |
| An existing container uses shared database throughput. | Raised `AttributeError` in emulator checks. | `container.get_throughput()` returns `None`. Read shared throughput with `database.get_throughput()`. A missing container still raises `CosmosResourceNotFoundError` (404). |
| The app needs the request charge for the read. | The response hook received the headers. | `response_hook` raises `TypeError`, even when set to `None`. To track the cost of every call, including calls that return `None`, set `diagnostics_handler` on `CosmosClient` and read `details.request_charge`. The charge includes all reads made by that call. |

**Async signature** (both proxies; the sync methods take the same arguments)

```python
async def get_throughput(
    self,
    *,
    initial_headers: Optional[dict[str, str]] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    content_type: Optional[str] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> Optional[ThroughputProperties]:
    ...
```

<a id="databaseproxybegin_replace_throughput"></a>
<a id="containerproxybegin_replace_throughput"></a>

### `begin_replace_throughput` (database and container)

Python v4 exposed `replace_throughput()`. Python v5 replaces it with
`begin_replace_throughput()`.

The service can accept a throughput change before it finishes applying it.
Returning throughput properties at that point would leave the application
unable to distinguish an accepted change from a completed change.

Python v5 uses one method for both cases. If the change has already completed,
the poller returns the confirmed throughput immediately. Otherwise, it checks
the existing offer until the service confirms the change or a status check fails.

`database.begin_replace_throughput(...)` changes shared database capacity.
`container.begin_replace_throughput(...)` changes capacity dedicated to that
container. The call changes an **existing setting in its current mode**: pass
an integer such as `1000` for manual RU/s, or
`ThroughputProperties(auto_scale_max_throughput=5000)` for an autoscale
maximum. It does not create capacity or switch modes.

| Scenario | v4 behavior | What v5 changes and why |
|---|---|---|
| Change throughput | `replace_throughput()` | `begin_replace_throughput()` returns a `ThroughputPoller` on the sync client or an `AsyncThroughputPoller` on the async client. |
| Get the confirmed throughput | Read the throughput again if necessary. | Call `poller.result()`. |
| Resume tracking an earlier change | No poller. | Pass the saved continuation token to `begin_replace_throughput()`. |
| The app changes an autoscale maximum and reads the result. | After setting 5,000 RU/s, `result.auto_scale_max_throughput` was `None`; a separate `get_throughput()` returned a maximum of `5000`. | Once confirmed, the result reports `auto_scale_max_throughput == 5000` and `offer_throughput is None`. |
| The requested mode differs from the resource's mode. | Asking for autoscale on a manual resource raised `KeyError`. Asking for manual RU/s on an autoscale resource returned success but left its capacity unchanged. | Raises `ValueError` without changing capacity. A replacement changes the amount, not the mode; success should not imply that a mode switch took place. |
| One `ThroughputProperties` specifies both manual capacity and an autoscale maximum. | On a manual resource, v4 raised `KeyError`. On an autoscale resource, it saved the maximum and silently ignored the manual amount. | Raises `ValueError` before sending the request. The caller must choose one mode rather than have only part of the request applied. |
| The app supplies `auto_scale_increment_percent`. | With no maximum, v4 returned success and changed nothing. With a maximum, adding a percentage where none existed could raise `KeyError`; an explicit `0` was ignored. | Supply the percentage **with** `auto_scale_max_throughput`. The confirmed result includes the percentage, even when it is `0`. A percentage alone raises `ValueError`: it does not specify the capacity to set. |
| The app supplies an empty setting, zero manual capacity, or a boolean. | `ThroughputProperties()` and `ThroughputProperties(offer_throughput=0)` could both report success without a change. For `replace_throughput(True)`, v4 sent JSON `true`: manual capacity returned HTTP 400, but autoscale could report success without changing the maximum. | An empty setting raises `ValueError`; a boolean raises `TypeError`. An explicit manual `0` is **not** treated as omitted: on a manual resource the service rejects it with HTTP 400. None of these inputs successfully sets capacity. |
| Replace throughput when the resource has no throughput setting of its own | For a database, raised `CosmosResourceNotFoundError` with status 404 and no sub-status. For a container, raised `IndexError`. | Raises `CosmosResourceNotFoundError` with status 404 and sub-status 20301, for both databases and containers. If the container shares database throughput, change it with `database.begin_replace_throughput()`. See [missing throughput](#missing-throughput). |
| The app needs the response headers. | A response hook could inspect or change the returned record. | `response_hook` raises `TypeError`. Use `result.get_response_headers()` to read the headers. The request charge includes the lookups and the replacement. |

**Checking and resuming a throughput change**

Use `poller.done()` to check whether polling has finished without waiting.
Call `poller.result()` to get the throughput settings or raise the error.

The diagnostics handler receives a separate report for the submission and each
background status check. A later status check does not change a report the
application has already received.

For example, suppose the submission costs 2 RU and a subsequent status check
costs 3 RU. The handler receives separate reports for 2 RU and 3 RU. The
poller's final result reports a cumulative charge of 5 RU.

If a status check fails, the exception includes the cumulative diagnostics
and the accumulated request charge when available.

While the change is pending, background checks can consume request units even
after your app stops waiting.

```python
poller = container.begin_replace_throughput(50000)
poller.wait(timeout=30)
if poller.done():
    result = poller.result()
else:
    token = poller.continuation_token()
```

`status()` reports `InProgress`, `Succeeded` or `Failed`. `done()` means polling
has ended, not necessarily that the change succeeded. `result()` returns the
confirmed settings or raises the error. Use `add_done_callback()` to register
a function to run when polling ends.

Each `wait(timeout=...)` or `result(timeout=...)` starts its own timer in seconds.
When the time runs out, `wait()` returns and `result()` raises `CosmosClientTimeoutError`
if the change is still pending. Neither cancels the change. The poller's
`get_response_headers()` includes the request charge accumulated so far.

To resume after restarting the application, pass the saved continuation token
instead of a throughput value.

The token identifies the account, resource, throughput offer and requested
settings. Both clients reject a token from another account or resource before
sending a request.

When resuming, the client reads the resource and looks up its current throughput
offer. If the offer no longer matches the saved token, the client raises
`ValueError` without submitting another change.

When polling finishes, the client checks the confirmed settings against the
requested settings. If they differ, the poller reports `Failed` and `result()`
raises `AzureError`.

The token tracks the requested settings. It cannot distinguish two separate
changes that request identical settings.

On the async client, await
`begin_replace_throughput()`, `wait()` and `result()`.

```python
poller = container.begin_replace_throughput(continuation_token=token)
result = poller.result(timeout=60)
```

See [Check throughput before starting an import (sync and async)](../samples/throughput_before_import.py).

**Async signature** (both proxies; the sync methods take the same arguments)

```python
async def begin_replace_throughput(
    self,
    throughput: Optional[Union[int, ThroughputProperties]] = None,
    *,
    continuation_token: Optional[str] = None,
    initial_headers: Optional[dict[str, str]] = None,
    excluded_locations: Optional[Sequence[str]] = None,
    content_type: Optional[str] = None,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> AsyncThroughputPoller:
    ...
```

## Feed ranges and session consistency

<a id="containerproxyread_feed_ranges"></a>

### `ContainerProxy.read_feed_ranges`

`read_feed_ranges()` returns ranges, not items. Each range describes a portion
of the container that a worker can read. Pass the returned dictionary unchanged
to `query_items(feed_range=...)` or `query_items_change_feed(feed_range=...)`;
do not depend on its fields. On the sync client, use
`list(orders.read_feed_ranges())`. On the async client, use `async for`, not
`await orders.read_feed_ranges()`.

| Scenario | v4 behavior | What vNext changes and why |
|---|---|---|
| The container does not exist. | Sync raised `CosmosResourceNotFoundError` (404) on the call. Async returned an iterator and raised 404 when iteration began. | Both clients defer discovery until iteration. Catch lookup errors around `list(...)` or `async for`; obtaining the iterator does not establish that the container exists. The lookup's [timeout](#database-create-operation-timeout) also starts when iteration begins. |
| The app passes `force_refresh="true"` or `force_refresh=1`. | Neither value requested a refresh. v4 accepted both, but only the boolean `True` meant "refresh." | Both clients raise `TypeError` on the call. Pass `True` explicitly so a configuration mistake cannot silently turn a requested refresh into a cached lookup. |
| The app misspells a keyword. | With no cached ranges, the mistake raised `TypeError` during iteration. With cached ranges, the same call could succeed and ignore the keyword. | An unknown keyword raises `TypeError` on the call, whether or not the cache is populated. A warm cache no longer hides the mistake. |
| A forced refresh fails transiently, but the client has previously discovered ranges. | v4 surfaced the refresh error. | vNext can return the previously known ranges so workers can continue. `force_refresh=True` requests a refresh; success does not prove that the ranges are fresh. |
| The app calls `by_page()` again on the same result. | v4 looked up the ranges again; that lookup could use the client cache. | One result represents one discovery. Reading it again returns copies of the original ranges. To request an updated set for the next scan, make a new `read_feed_ranges(force_refresh=True)` call. |
| The app passes a continuation token to `by_page(token)`. | v4 ignored the token and returned all ranges from the beginning. | Raises `ValueError` when iteration begins, even for `""`. Range discovery returns one page and issues no continuation token. Rejecting the token prevents the caller from mistaking the full list for the remaining ranges. Use `by_page()` without a token. |

**Sync signature** (the async client returns `CosmosAsyncItemPaged`)

```python
def read_feed_ranges(
    self,
    *,
    force_refresh: bool = False,
    timeout: Optional[float] = None,
    tracing_options: Optional[Mapping[str, Any]] = None,
    tracing_attributes: Optional[Mapping[str, Any]] = None,
) -> CosmosItemPaged:
    ...
```

<a id="containerproxyget_latest_session_token"></a>

### `ContainerProxy.get_latest_session_token`

A session token records how far a client has observed changes in a partition.
A single client normally tracks its own tokens. When separate clients or
processes need to share that progress, pass `(feed_range, session_token)` pairs
from the **same container** to `get_latest_session_token(pairs, target_feed_range)`.
Pass the returned string as `session_token` on the later read or query. On the
async client, `await` the call. This API is in preview; its signature is unchanged.

**"Latest" means latest among the observations supplied.** The call sends no
request, does not update the reader's session automatically, and cannot discover
newer writes. Both versions use only observations that overlap the target.
Partial coverage is accepted; no overlap raises `ValueError`.

| Scenario | v4 behavior | What vNext changes and why |
|---|---|---|
| Two clients supply valid tokens for the same partition. | Combining two simple tokens such as `0:9` and `0:10` raised `AttributeError`. Combining a simple token with a vector token, which can also record regional progress, could fail the same way. | Two simple tokens now combine to the greater progress value: `0:10` in this example. When the formats are mixed, the vector token takes precedence. Callers can pass the tokens they received without converting them. |
| The app has an older token for a whole range and newer tokens for smaller ranges inside it. | The order of the input pairs could change the result. Even when the smaller ranges left a gap, v4 could drop the whole-range token, losing the only saved progress for that gap. | vNext keeps the whole-range token when the newer ranges leave a gap. When they cover the whole range, their newer tokens can replace it. The caller does not need to sort the pairs to preserve coverage. |
| The app supplies one malformed token, such as `0:bad`, for an overlapping range. | v4 returned `0:bad` as though it were a usable result. | Raises `ValueError` when combining the tokens, so the app can identify the bad input before passing it to a read. Tokens outside the target range are still ignored. |
| Two vector tokens for the same partition have the same version but list different region IDs. | Raised `CosmosHttpResponseError` with status 500, even though no service request was made. | Raises `ValueError`: the **supplied tokens** are incompatible. Retrying the same inputs as though the service were unavailable will not fix them. |
| The app passes a string instead of a target feed-range dictionary, or an entry has an extra field. | A string target raised `AttributeError`; a third field in a pair could be silently ignored. | A non-dictionary target raises `TypeError`; a pair with more or fewer than two values raises `ValueError`. Pass the SDK-returned range unchanged and pair it with exactly one token. |

<a id="containerproxyfeed_range_from_partition_key"></a>

### `ContainerProxy.feed_range_from_partition_key`

For an `orders` container partitioned by `/customerId`,
`orders.feed_range_from_partition_key("customer-17")` returns a feed range, not
the customer's orders. Pass that dictionary unchanged to `query_items(feed_range=...)`.
Deriving the range can require a lookup of the container's partition-key definition,
but it does not read any items. The result is a `CosmosDict`.

If the container is partitioned by `/customerId` alone, pass `"customer-17"`.
Passing `["customer-17", "order-42"]` raises `ValueError` because the container
has only one partition-key path.

**Sync signature** (on the async client, await the call with the same arguments)

```python
def feed_range_from_partition_key(
    self,
    partition_key: PartitionKeyType,
) -> CosmosDict:
    ...
```

| Scenario | v4 behavior | What vNext changes and why |
|---|---|---|
| An app derives a range from a numeric key on a container using partition-key `version=1`. | **A query could miss an existing item.** For example, the range for `-42` returned no order, but the range for `-42.0` found it. The same happened with `4294967297` and `4294967297.0`. | Each of these integers now produces the same range as its equivalent float, so the query finds the order with either representation. These examples already worked on `version=2` containers. |
| A container is partitioned by customer and region, and the app wants all regions for one customer. | `"customer-17"` and `["customer-17"]` produced different range dictionaries. In the comparison, both queries returned the customer's east and west orders; neither returned another customer's order. | Both forms now produce the same prefix range. Use `["customer-17"]` to make the intended scope clear, or `["customer-17", "west"]` to select only the west region. |
| The app passes an empty list, `[]`, as the partition key. | On a container partitioned by customer and region, returned a range with empty bounds that contains no partition keys. On a container partitioned by customer alone, raised `AttributeError`. | Raises `ValueError` on every container. An empty list names no customer, so there is no range to return. To work across all customers, use the ranges from `read_feed_ranges()`. |

**Null and missing keys remain distinct.** Pass `None` when the partition-key
field contains JSON `null`. If the field is absent, pass `NonePartitionKeyValue`
from `azure.cosmos.partition_key`. For example, `["customer-17", NonePartitionKeyValue]`
selects orders for `customer-17` that have no `region` field.

On `version=1` containers, the range returned for `None` changed, but the items
selected did not. Use the returned range without inspecting its bounds.

<a id="containerproxyis_feed_range_subset"></a>

### `ContainerProxy.is_feed_range_subset`

`orders.is_feed_range_subset(worker_range, customer_range)` returns `True` only if the
worker's range contains the **entire** customer range. Partial overlap is not enough.
Pass the parent first and the child second, using ranges from the same container.
The comparison sends no service request. The signature is unchanged; on the async
client, `await` the call.

| Scenario | v4 behavior | What vNext changes and why |
|---|---|---|
| The child includes a boundary key that the parent excludes. | Could return `True`. For example, when both ranges ran from `3F` to `7F`, v4 said the child fit even though only the child included `3F`. | Returns `False`: the worker does not own key `3F`, so it cannot cover the whole child range. |
| The parent includes the highest boundary, `FF`. | Could return `False` for a child entirely inside the parent. For example, a parent from `80` through `FF` was reported not to contain a child from `80` up to `90`. | Returns `True`. Including the upper boundary must not exclude keys below it. |
| The app adds a label to a saved range or removes a required field. | Ignored extra fields. A missing inner field such as `max` raised `KeyError`; a missing top-level `Range` already raised `ValueError`. | Raises `ValueError` for extra or missing fields. Pass the SDK-returned dictionary unchanged and store worker IDs or labels alongside it, not inside it. |
| A range, bound, or inclusion flag has the wrong type. | A non-dictionary range or numeric bound raised `AttributeError`. v4 did not require a Boolean flag: it accepted `"x"`, `1`, and `None` and returned a containment answer. | Raises `TypeError`. A boundary flag must be `True` or `False`; accepting another value can give the caller a plausible but unintended answer. |
| A bound is not valid hexadecimal, has an odd number of digits, or the minimum exceeds the maximum. | Could return a Boolean for an invalid range. For example, it reported the reversed range `7F` to `3F` as inside the full range. | Raises `ValueError` rather than assigning work based on a range that does not describe a valid interval. |
| A range's two ends are equal and its lower end is excluded, so it contains no keys. | Returned `True` or `False` depending on where the range sat. For example, such a range at `80` was reported inside the full range but not inside the range from `90` to `A0`. | Raises `ValueError`. A range with no keys can't be assigned to a worker. Pass ranges returned by the SDK unchanged. |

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

In v4, only the sync client had `read_offer()` on `DatabaseProxy` and
`ContainerProxy`. It issued a `DeprecationWarning` and called `get_throughput()`
with the same arguments and result. In vNext, looking up `read_offer` raises
`AttributeError` on both clients. The message names the replacement:
use `orders.get_throughput()` instead of `orders.read_offer()`.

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
| Accessing `container.scripts` raises `AttributeError` on both clients without sending a request. The message explains that this version does not support stored procedures, triggers, or user-defined functions. `ScriptsProxy`, `TriggerType`, and `TriggerOperation` are no longer exported. | vNext does not manage stored procedures, triggers, or user-defined functions. [Script APIs removed in vNext](#script-apis-removed-in-vnext) |

<a id="containerproxyis_system_key"></a>

### `ContainerProxy.is_system_key`

In v4, `container.is_system_key` answered one question: does this container's
definition say `"systemKey": true`? It returned `True` or `False`.
On the async client it had to be awaited: `await container.is_system_key`.

| What changed | Why |
|---|---|
| Accessing `container.is_system_key` raises `AttributeError` on both clients without sending a request. To check whether a container has a system-defined partition key, use `container.read()["partitionKey"].get("systemKey", False)` on the sync client or `(await container.read())["partitionKey"].get("systemKey", False)` on the async client. | Reading the flag does not migrate the container or make it supported in v5. See [older containers](#older-containers-need-their-existing-partition-key-representation) |

<a id="user-and-permission-apis-omitted-in-vnext"></a>

### User and permission APIs removed in vNext

In v4, the customer app could give a store manager read access to the `orders`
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
| The `DatabaseProxy` user methods listed below are no longer available on either client. Looking up `database.list_users`, for example, raises `AttributeError` with this message: `'DatabaseProxy' object has no attribute 'list_users'. Cosmos DB users and permissions are not supported in this version of the SDK.` | The message says why the method is gone, not only that it's missing |
| `UserProxy`, `Permission` and `PermissionMode` are gone. Importing them from `azure.cosmos`, `UserProxy` from `azure.cosmos.aio`, or `PermissionMode` from `azure.cosmos.documents` raises `ImportError` | With no users or permissions, these types have nothing to describe |
| `read_item` and `query_items` reject `resource_token_expiry_seconds` with `TypeError`. v4 accepted the option and sent it to the service | In v4, creating or reading a permission could set how long the returned resource token lasted. vNext has no permission APIs |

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

Suppose the customer's Cosmos DB account accepts writes in two regions, and a cashier in each
region changes the same order at the same moment. The service backend must keep
one version. By default, the last write wins. If the `orders` container uses
the `Custom` conflict-resolution policy, the service backend runs a merge
procedure the app registered. If there is no procedure, or it fails, the
service backend saves the competing versions as **conflicts**. In v4, the
customer app read them with `orders.list_conflicts()` or `query_conflicts`,
fixed the order, and removed each conflict with `delete_conflict`.

Apps can still set the conflict policy with
`create_container(..., conflict_resolution_policy=...)`, as in v4.

| What changed | Why |
|---|---|
| `list_conflicts`, `query_conflicts`, `get_conflict` and `delete_conflict` are absent from `ContainerProxy` on both clients. Looking one up raises `AttributeError` | Conflict APIs are not available in the preview. |

vNext also can't register a merge procedure for the `Custom` policy; see
[Script APIs](#script-apis-removed-in-vnext).

<a id="script-apis-omitted-in-vnext"></a>

### Script APIs removed in vNext

<a id="stored-procedures"></a>
<a id="triggers"></a>
<a id="user-defined-functions"></a>

[`ContainerProxy.scripts`](#containerproxyscripts) explains the three kinds of
script and why `container.scripts` is gone. This section lists every v4 script
method, and what changes for item calls that ran triggers.

Suppose the `orders` container has a trigger `stampCreatedAt` that adds a `createdAt` field,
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
