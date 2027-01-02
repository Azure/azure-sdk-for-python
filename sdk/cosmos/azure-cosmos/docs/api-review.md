# Python Cosmos DB SDK - Public API changes for review

<!-- cspell:ignore vnext updsert -->

This document describes the customer-facing API for **vNext** of the
Azure Cosmos DB Python SDK. Comparisons with **v4 (legacy Python)** explain
what changes for apps migrating to vNext.

## Contents

- [Summary for reviewers](#summary-for-reviewers)
- [Rules shared across APIs](#rules-shared-across-apis)
  - [Options a call doesn't support](#unsupported-settings)
  - [Error status codes](#error-status-codes)
  - [Query metrics](#query-metrics)
  - [Timeouts](#timeout-settings-are-explicit-about-their-scope)
  - [Response headers, diagnostics and logging](#response-headers-and-diagnostics)
  - [Headers in `initial_headers`](#sdk-set-headers)
  - [Conditions (`If-Match` and `If-None-Match`)](#conditional-requests)
  - [Hedging](#hedging-uses-one-threshold-not-progressive-threshold-steps)
- [Client setup and navigation](#client-setup-and-navigation)
  - [`CosmosClient(...)`](#cosmosclient-construction) - Creating a Cosmos client
  - [`CosmosRuntime` and `ConnectionPoolOptions`](#cosmos-runtime) - Connection settings that clients can share
  - [`CosmosClient.from_connection_string`](#cosmosclientfrom_connection_string) - Connection-string client creation
  - [`CosmosClient.get_database_client`](#cosmosclientget_database_client) - Getting a database client from properties
- [Account and database operations](#account-and-database-operations)
  - [Managing databases and containers with Microsoft Entra ID](#entra-id-management) - What an Entra credential can and can't do
  - [`CosmosClient.create_database`](#cosmosclientcreate_database) - Creating a database
  - [`CosmosClient.list_databases`](#cosmosclientlist_databases) - Listing databases
  - [`CosmosClient.query_databases`](#cosmosclientquery_databases) - Querying databases
  - [`CosmosClient.delete_database`](#cosmosclientdelete_database) - Deleting a database
  - [`DatabaseProxy.read`](#databaseproxyread) - Reading database properties
- [Container operations](#container-operations)
  - [`DatabaseProxy.create_container`](#databaseproxycreate_container) - Creating a container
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
  - [`begin_replace_throughput` (database and container)](#databaseproxybegin_replace_throughput) - Changing throughput or resuming a throughput change
- [Feed ranges and session consistency](#feed-ranges-and-session-consistency)
  - [`ContainerProxy.read_feed_ranges`](#containerproxyread_feed_ranges) - Discovering ranges for parallel order reads
  - [`ContainerProxy.get_latest_session_token`](#containerproxyget_latest_session_token) - Combining saved session tokens
  - [`ContainerProxy.feed_range_from_partition_key`](#containerproxyfeed_range_from_partition_key) - Getting a feed range for one customer's orders
  - [`ContainerProxy.is_feed_range_subset`](#containerproxyis_feed_range_subset) - Checking which worker owns a key
- [APIs not available in vNext](#apis-not-available-in-vnext)
  - [`ContainerProxy.read_all_items`](#containerproxyread_all_items) - Reading every item
  - [`ContainerProxy.semantic_rerank`](#containerproxysemantic_rerank) - Removed semantic reranking
  - [Creating a database or container if it doesn't exist](#create-if-not-exists)
  - [`CosmosClient.get_database_account`](#cosmosclientget_database_account) - Removed; use `azure-mgmt-cosmosdb`
  - [`read_offer` (database and container)](#databaseproxyread_offer) - Removed throughput alias
  - [`ContainerProxy.scripts`](#containerproxyscripts) - Removed script navigation
  - [`ContainerProxy.is_system_key`](#containerproxyis_system_key) - Excluding the public system-key property
  - [User and permission APIs not available in vNext](#user-and-permission-apis-not-available-in-vnext)
  - [Conflicts](#conflicts)
- [Appendix: Removed user, permission and script methods](#removed-methods)

## Summary for reviewers



### What this release is

vNext is planned as an opt-in preview of `azure-cosmos` (`5.0.0b1`).
v4 remains the stable release.

[Conflict APIs](#conflicts), [user and permission APIs](#user-and-permission-apis-not-available-in-vnext),
and [script management APIs](#script-management-apis-not-available-in-vnext)
are not available in vNext.
Queries can still call user-defined functions that already exist on the
container, but the client can't create, change or delete them.

### Supported platforms

The release plan provides ready-to-install packages for these machines:

| Operating system | Processor |
|---|---|
| Windows | x64 and ARM64 |
| Linux with glibc 2.28 or later (for example Ubuntu, Debian or RHEL) | x64 and ARM64 |
| macOS | Apple Silicon (ARM64) |

It needs CPython 3.10 or later; v4 also supports Python 3.9. Intel Macs,
Alpine and other musl-based Linux, PyPy and 32-bit systems get no prebuilt
wheel. Without a compatible wheel, pip tries to build from source, which
requires a Rust toolchain.
This list applies to vNext and may change before general availability.

### Breaking changes at a glance

The table covers changes across APIs. For client settings, see
[`CosmosClient(...)`](#cosmosclient-construction).

| Change | Who is affected | What to do instead |
|---|---|---|
| [`create_database_if_not_exists()` and `create_container_if_not_exists()`](#create-if-not-exists) are removed from both clients. | Apps that create databases or containers only if they don't already exist. | Create the resources before starting your app. Use `get_database_client()` and `get_container_client()` to access them. |
| [`ContainerProxy.semantic_rerank()`](#containerproxysemantic_rerank) and `ConnectionPolicy.InferenceRequestTimeout` are removed. | Apps that use `semantic_rerank()` to rank documents by relevance. | Semantic reranking is planned for a separate Azure Data AI SDK. Keep the Cosmos DB query in your app and configure the reranking timeout in the client that calls the reranking service. |
| vNext rejects many options that v4 ignored. For example, `list_databases(content_type=None)` raises `TypeError`, but `create_item()` treats `etag=None` as omitted. | Apps that pass the same options to several methods. | Pass only the options each method supports. Don’t assume `None` or `False` is the same as omitting an option. See [Options a call doesn't support](#unsupported-settings). |
| The exception for invalid input can differ from v4, and depends on the option and the value. For example, `timeout="5"` raises `TypeError`, while `timeout=-1` raises `ValueError`. `priority="Medium"` raises `ValueError` before a request is sent; in v4, the service returned HTTP 400. | Apps that catch only one exception for invalid input, or that catch `CosmosHttpResponseError` for an invalid `priority`. | Check the input before calling the method. If your app handles invalid values, catch both `TypeError` and `ValueError`. |
| `response_hook`, `raw_request_hook` and `raw_response_hook` are removed | Apps that inspect or modify requests or responses | Read [headers and diagnostics](#response-headers-and-diagnostics) from the result. There is no replacement for modifying raw HTTP traffic. |
| `create_item`, `upsert_item` and `replace_item` return an empty `CosmosDict` by default instead of the saved item | Apps that read fields such as `result["id"]` after a successful write | Pass `no_response=False` to get the saved item. See [write response options](#options-only-some-calls-accept). |
| Deletes return an empty `CosmosDict` instead of `None` | Apps that check `result is None` | A successful call returns without raising an exception. Use `result.get_response_headers()` for the request charge. |
| `logging_enable`, `enable_diagnostics_logging` and per-call `logger` are removed | Apps that configure logging | Set the level on [`azure.cosmos.diagnostics`](#logging) or your custom logger. |
| In this preview, a trace shows each call, and each page fetch for queries and listings. v4 also recorded every HTTP request. More detailed tracing is still being designed. | Apps with tracing enabled whose dashboards or alerts use the HTTP request entries. | For now, use the call and page fetch entries. For retries and regions, use [diagnostics](#response-headers-and-diagnostics). |
| vNext sends supported headers in `initial_headers` that v4 ignored. A call that worked in v4 can now return different results or fail. | Apps that pass `initial_headers` | Remove headers you don't intend to send. Check [how vNext handles common headers](#sdk-set-headers). |
| vNext checks `If-Match` and `If-None-Match` conditions, or raises `TypeError` if the call doesn't support them. v4 ignored some of them. | Apps that pass a condition v4 ignored, such as a stale `If-Match` in `initial_headers` | Use a condition only on the [calls that support it](#conditional-requests), and handle HTTP 412 on writes. |
| `read_timeout` is removed, on the client and on each call | Apps that limit how long a read waits for data | There's no direct replacement. You can limit one HTTP attempt, a page fetch or the whole call. [Details](#timeout-settings-are-explicit-about-their-scope) |
| vNext hedges eligible reads by default, but no longer hedges cross-partition queries or change feed reads. | Apps that use multiple regions or configure `availability_strategy` | Check [which reads qualify](#hedging-uses-one-threshold-not-progressive-threshold-steps). Remove `threshold_steps_ms`. To disable hedging, pass `availability_strategy=False` unless `AZURE_COSMOS_HEDGING_ENABLED=true` overrides it. |
| The per-partition circuit breaker is now on by default. If one partition keeps failing in a region, the client sends later requests for that partition to another region. In v4, it was on only if you enabled it or the account used per-partition automatic failover. vNext ignores `AZURE_COSMOS_ENABLE_CIRCUIT_BREAKER`. | Apps with more than one region available for reads or writes. | To keep it off, set `AZURE_COSMOS_PPCB_ENABLED=false` before starting the app. This setting doesn't turn it off on accounts with per-partition automatic failover. |
| vNext rejects item IDs containing `/`, `\`, `?` or `#` in transactional batches and when reading, patching or deleting by ID. It rejects `.` and `..` as IDs in those calls, and in `create_item` and `upsert_item`. These calls raise `CosmosHttpResponseError` with status 400, except that `read_items` raises `ValueError` for `/`, `\`, `?` and `#`. | Apps that saved these IDs in v4 or still need to access those items. | Use different IDs for new items. For an existing item such as `a/b`, query for the full item, then pass it and its partition key to `read_item`, `patch_item` or `delete_item`. See [batch item IDs](#containerproxyexecute_item_batch). |
| Response header names are lowercase, and standard HTTP headers such as `Date`, `Server` and `Content-Type` are no longer returned | Apps that loop over header names, compare them exactly, or check them against an allowlist | Look headers up by name (lookups ignore case). See [response headers](#success-responses-expose-selected-headers). |
| After retries, three service errors now surface as 503 instead of v4's 404 or 403: the session is unavailable, the write is forbidden, or the service reports that the account was not found | Apps that catch `CosmosResourceNotFoundError`, check for 403, or retry on 503 | Check `sub_status` to distinguish the three cases. [Status codes](#error-status-codes) |
| Partitionless containers (very old containers created without a partition key) are not supported | Apps using such containers | Stay on v4 for that container, or move its items to a container with a partition key. [Details](#partitionless-containers) |

## Rules shared across APIs

These rules apply across the API, on both the sync and async clients. API
sections don't repeat them. The examples use a customer app that stores orders
in the `orders` container.

In the signatures, `= ...` means the argument can be omitted.

<a id="unsupported-settings"></a>

### Options a call doesn't support

Each method lists the options it accepts. Pass them directly, for example
`orders.read_item("order-42", partition_key="customer-17", timeout=2)`.
Neither client accepts `request_options` or `feed_options` as a substitute
for named arguments.

List and query methods raise `TypeError` for unsupported keywords before
returning a pager.

<a id="options-removed-from-every-call"></a>

**Removed from every call.** These raise `TypeError` on every API, on
`CosmosClient(...)` and on `from_connection_string`, on both clients, even as `None`.

| Option | What to use instead |
|---|---|
| `retry_total`, `retry_connect`, `retry_read`, `retry_status`, `retry_backoff_factor`, `retry_backoff_max`, `retry_on_methods`, `retry_on_status_codes`, `retry_mode`, `retry_fixed_interval` and `connection_retry_policy` | Only throttling retries can be tuned, on the client: `retry_throttle_total` and the [throttle retry threshold](#throttle-threshold). Leaving these out uses the client's retries; it doesn't turn retries off. |
| `ConnectionRetryConfiguration` and `MaxBackoff` on `ConnectionPolicy` | Remove these fields and the `ConnectionRetryPolicy` import. The client retries failed connections itself. |
| A fixed retry interval on `RetryOptions` | Remove the interval and pass the wait limit by name, for example `RetryOptions(9, max_wait_time_in_seconds=30)`. |
| `retry_write` or `ConnectionPolicy.RetryNonIdempotentWrites` | Remove them. The client chooses which writes to retry. It can retry a write even when the first attempt may have reached the service. |
| `connection_timeout` and `read_timeout`. On the client, also `request_timeout` and the `ConnectionPolicy` fields `ReadTimeout`, `DBAReadTimeout`, `RecoveryReadTimeout`, `RequestTimeout` and `DBAConnectionTimeout`, even set to their default values | Nothing replaces v4's `read_timeout` for waiting for response data. On the runtime's [`ConnectionPoolOptions`](#cosmos-runtime), use `connection_timeout` to limit how long it takes to open a connection, `data_http_request_timeout` for one data request attempt, or `metadata_http_request_timeout` for one metadata request attempt. Use [`timeout`](#timeout-settings-are-explicit-about-their-scope) for the call or page fetch, including retries and waits. |
| `proxies` | A proxy for the whole process or runtime. See [`CosmosRuntime`](#cosmos-runtime) |
| `stream` | Nothing. The client always returns the parsed result |
| `response_hook`, `raw_request_hook`, `raw_response_hook` | Read [headers and diagnostics](#response-headers-and-diagnostics) from the result. |
| `logging_enable`, `enable_diagnostics_logging` | Set the level on [`azure.cosmos.diagnostics`](#logging) or your custom logger. |
| `network_span_namer` | In this preview, use `tracing_attributes` on the call to label its trace entries. There are no HTTP request entries to name yet. |
| `user_agent`. v4 added it to the User-Agent header | On the client, `user_agent_suffix`. Nothing per call |
| `pre_trigger_include`, `post_trigger_include` | Nothing. See [script APIs](#script-management-apis-not-available-in-vnext) |
| `consistency_level`, `consistencyLevel` in `request_options` or `feed_options`, and an `x-ms-consistency-level` header in `initial_headers`. In v4, only `consistencyLevel` changed a read's consistency for that call; a per-call `consistency_level` raised `TypeError`, and the header was ignored | On a read, `read_consistency_strategy`; an unknown value raises `ValueError`. A consistency level doesn't map one-to-one to a read strategy, so vNext takes the strategy directly. A write, a batch or a throughput call has no read consistency to choose, and rejects `read_consistency_strategy` too. See [read strategy](#read-consistency-strategy) |
| `resource_token_expiry_seconds` | Nothing. See [users and permissions](#user-and-permission-apis-not-available-in-vnext) |

<a id="options-only-some-calls-accept"></a>

**Options only some calls accept.** "Yes" means the call accepts the option.
Every other cell raises `TypeError`, on both clients.

| API | `availability_strategy` | `no_response` | `populate_query_metrics` | `session_token`, `session_capturing_disabled` | `max_item_count` |
|---|---|---|---|---|---|
| `list_databases`, `query_databases`, `list_containers`, `query_containers` | | | | | Yes |
| `ContainerProxy.read` | Yes | | | | |
| `DatabaseProxy.read` | | | | | |
| Other database and container calls, and throughput calls | | | | | |
| `create_item`, `upsert_item`, `replace_item`, `patch_item`, `execute_item_batch` | | Yes | | Yes | |
| `read_item` | Yes | | | Yes | |
| `read_items` | Yes | | | Yes | Yes |
| `query_items` | Yes | | Yes | Yes | Yes |
| `query_items_change_feed` | | | | Yes | Yes |
| `delete_item`, `delete_all_items_by_partition_key` | | | | Yes | |

| Option | Why only these calls accept it |
|---|---|
| `availability_strategy` | Only these calls can send a [hedged](#hedging-uses-one-threshold-not-progressive-threshold-steps) read. Accepting the option does not guarantee a second request. See [which reads qualify](#hedging-uses-one-threshold-not-progressive-threshold-steps) |
| `no_response` | Only these calls can return the items they write. The option controls whether the client asks for them. The call setting overrides the client setting. |
| `populate_query_metrics` | Only `query_items` returns [query metrics](#query-metrics). |
| `session_token` | Only item calls use a session token. |
| `session_capturing_disabled` | Only item calls use session tokens. New in vNext. `True` stops the client from saving session tokens and sending saved ones. The call setting overrides the client setting. |
| `max_item_count` | Only these calls read results in pages. Sets the requested page size, not the total number of results. [`read_items()`](#containerproxyread_items) fetches all pages and returns one list. |

In v4, create, upsert, and replace returned the saved item by default. In vNext
they return an empty `CosmosDict` unless you request the item. For example,
use `container.create_item(order, no_response=False)` if you need the saved
order. If you only need its ETag, leave the body off and use
`result.get_response_headers()["etag"]`. To keep v4 behavior across calls,
set `no_response_on_write=False` on the client. Patch still returns the
updated item by default; `no_response=True` skips it. An
[environment variable](#environment-defaults) can change these defaults.

<a id="keyword-only-options"></a>

**Options are passed by name.** Only the main arguments, such as `body`,
`item` and `partition_key`, can be passed by position. Sync `query_items`
accepts only `query`, `parameters` and `partition_key` by position, in that
order. On the async client, pass everything after `query` by name.

<a id="error-status-codes"></a>

### Error status codes

A session token lets your app read its own recent writes. For example, your app
saves `order-42`, then reads it with the token from that write. If the region
serving the read doesn't have the write yet, the client retries. If the retries
don't succeed, the call fails.

That error and two others have a different status in vNext after retries:

| What happened | v4 | vNext |
|---|---|---|
| The region doesn't have the write yet | 404, sub-status 1002 | 503, sub-status 20310 |
| The region doesn't accept writes | 403, sub-status 3 | 503, sub-status 20311 |
| The service reports that the account wasn't found | 403, sub-status 1008 | 503, sub-status 20312 |

All three raise `CosmosHttpResponseError`. If your app catches
`CosmosResourceNotFoundError` for the first case, check for status 503 and
`sub_status` instead.

<a id="query-metrics"></a>

### Query metrics

`populate_query_metrics` asks the service how it ran a query, such as how long
it took and how many documents it read. It doesn't break down the cost.
After each page fetch, read `pager.diagnostics.request_charge` for the known
cost in request units (RU), including retries. To track the whole query,
use `diagnostics_handler` so you also count fetches that return no page.

Only `query_items` accepts this option. Every other call raises `TypeError`, so
remove it there.

<a id="populate-query-metrics-on-writes"></a>

The v4 sync client also accepted it by position on create, read, upsert,
replace and delete item calls. For example, `orders.upsert_item(order, False)`
set `populate_query_metrics=False`. That call now raises `TypeError`. Use
`orders.upsert_item(order)`.

<a id="timeout-settings-are-explicit-about-their-scope"></a>

### Timeouts

The customer app's checkout page waits at most 10 seconds for an order to be saved.
`timeout` sets that limit for the whole call, in seconds, including retries.
Set it on the client as a default, or on one call. `None` uses the client's
default. On an item call, `timeout` also covers any container lookup the client
needs before the request.

```python
client = CosmosClient(url, credential=key, timeout=10)
orders = client.get_database_client("sales").get_container_client("orders")
orders.create_item(order, timeout=5)  # This call gets 5 seconds.
```

<a id="database-list-page-timeout"></a>

**Paged results.** Each page fetch gets its own `timeout`. If the
client skips empty responses to find the next page of results, those requests
share that page's time limit.

`read_items` returns one list, so its timeout covers the entire call.

| What changed | Why |
|---|---|
| A negative `timeout` on a call raises `ValueError`. v4 raised `CosmosClientTimeoutError`. | A negative time limit is a mistake in the code, not a slow request. `timeout=0` still raises `CosmosClientTimeoutError`, because an app that calculates its remaining time can reach exactly zero. |
| `timeout=True` or `timeout=False` raises `TypeError`. v4 accepted `True`, and treated `False` as zero, so the call failed at once with `CosmosClientTimeoutError` | A timeout is a number of seconds |
| When one call sends more than one request, `timeout` covers all of them together. Example: `create_container` with a global secondary index (GSI) whose source container is given by id (source read, create). A timeout doesn't undo a create the service already received: the container may exist. | v4 didn't apply `timeout` to the GSI source read at all. A v4 call could take longer than asked, and could succeed where vNext now times out |
| `database.read(request_options={"timeout": 2})` raises `TypeError` in vNext. To limit the read to two seconds, use `database.read(timeout=2)`. | In v4 the read ran without applying the two-second limit, and the app got no error. |

<a id="response-headers-and-diagnostics"></a>

### Response headers, diagnostics and logging

| To see | Use |
|---|---|
| Response headers from one call | `get_response_headers()` on the result |
| Duration, status code or request charge of one call | `diagnostics` on the result or error (new) |
| Reports for operations and page fetches | `diagnostics_handler`, a function that you pass to `CosmosClient` (new) |
| Failures, cancellations and recoveries | Python logging |

<a id="success-responses-expose-selected-headers"></a>

**Moving from v4**

| v4 | vNext preview |
|---|---|
| `response_hook` | Read the headers or `diagnostics` from the result. To receive a report for each operation or page fetch, pass `diagnostics_handler` to `CosmosClient`. |
| `client_connection.last_response_headers` | Removed. Another operation on the same client could overwrite these headers. Use `get_response_headers()` on the result or pager. For `create_database()` and `create_container()`, pass `return_properties=True` and read the headers from the returned properties. |
| HTTP request and response logs | Use `diagnostics_handler`. It reports each operation or page fetch, not each HTTP request. |
| Default logger `azure.cosmos._cosmos_http_logging_policy` | Use `azure.cosmos.diagnostics`. |
| `enable_diagnostics_logging`, `logging_enable` | Remove them. Passing either one raises `TypeError`. |
| `logger` on the client or on one call | Pass it only to `CosmosClient`. |
| 404 logged at `INFO` | Logged at `WARNING`. If your app expects 404s, check your alerts. |
| Mixed-case header names, such as `x-ms-global-Committed-lsn` | Names are lowercase. Lookups ignore case, but check code that loops over or compares names. |
| Standard HTTP headers, such as `Date`, `Server` and `Content-Type` | Not included in this preview. Cosmos DB headers, such as the request charge, are available when the service returns them. `read_items` returns only the request charge. |

**Where to read headers and diagnostics**

| Call | Where to read them |
|---|---|
| Item calls and reads of a database or container | The result. A delete returns an empty result that still has both. |
| `get_throughput()` | The result, if it returns settings. If it returns `None`, there's no result to inspect. Use `diagnostics_handler` to get the report. |
| Creating a database or container, or replacing a container | Pass `return_properties=True`, then use the properties returned with the client. |
| Queries, listings and the change feed | The pager. It describes the latest page fetch, not the whole query. |
| A failed call | `diagnostics` on the Cosmos DB error. |

<a id="request-charge"></a>

**What `diagnostics` contains**

| Property | Meaning |
|---|---|
| `operation_name` | The call, such as `read_item`. |
| `duration_ms` | Elapsed time in milliseconds. |
| `status_code`, `sub_status_code` | The HTTP status and the more specific Cosmos DB code. |
| `activity_id` | The service's ID for the request. Include it in support requests. |
| `request_count` | The number of request attempts the client counted for this operation or page fetch. |
| `request_charge` | The known cost in request units (RU). It can leave out an attempt that reported no charge. |

A value of `None` means unknown, not zero. For a full troubleshooting report, use
`str(diagnostics)`. Its format can change, so don't parse it.

**What the counts mean.** On the first `read_item()`, the client may need
to look up the account, the container and the partition ranges. In one example,
the gateway received five HTTP requests: one account lookup, one container
lookup, two partition range requests and the item read. `request_count` was
`1` because only the item read counted toward the operation.

Don't subtract one from `request_count` to calculate retries. For example,
`get_throughput()` can make several different requests without retrying any of them.
To check whether a read was retried, run `print(result.diagnostics)`. Look for
`retried` under `routing` and inspect `attempts` to see what happened. The report
can omit attempts. If `retried` is missing or `null`, the retry status is unknown.

**When the handler runs.** `diagnostics_handler` receives reports for operations
and page fetches, not for every Python method call. Getting a container client
and creating a query pager don't produce reports. Fetching several pages from
that pager can produce several reports. If the client rejects an argument
before the operation starts, the handler doesn't run.

<a id="logging"></a>

**Logging.** The `azure.cosmos.diagnostics` logger reports failures at `WARNING`. It
reports cancellations, and calls that succeeded after a retry or after a failure made the
client switch regions, at `INFO`. The client limits the number of log messages.
That limit doesn't apply to `diagnostics_handler`.

See the [README](../README.md#logging-diagnostics) for setup and examples.

<a id="sdk-set-headers"></a>

### Headers in `initial_headers`

v4 ignored `initial_headers`. In vNext, a header can change what the service
returns, or the client can reject it before sending the request. Here are common
examples for both sync and async clients.

| Header | vNext preview |
|---|---|
| `Accept`, `Authorization`, `Cache-Control`, `User-Agent`, `x-ms-date`, `x-ms-version` | The client uses its own values. To add your app's name to `User-Agent`, set `user_agent_suffix` on the client. |
| `Content-Type` | The client sets it for queries. Passing this header in `initial_headers` raises `TypeError` on `patch_item` and `delete_all_items_by_partition_key`. On `create_item`, the service receives your value. For example, `application/query+json` can cause the service to reject the write with HTTP 400. |
| `x-ms-max-item-count` | A value of `5` requests pages of up to five items. If you also pass `max_item_count=2`, the client requests up to two items per page. |
| `If-Match`, `If-None-Match` | If the header conflicts with a condition passed as a named argument, the client raises `TypeError`. See [Conditions](#conditional-requests). |
| `x-ms-cosmos-intended-collection-rid` | The client raises `TypeError`. |
| `x-ms-start-epk`, `x-ms-end-epk` | `query_items`, `read_items`, `query_items_change_feed` and `delete_all_items_by_partition_key` raise `TypeError`. To read part of a container, use `feed_range` with `query_items` or `query_items_change_feed`. |

<a id="conditional-requests"></a>

### Conditions (`If-Match` and `If-None-Match`)

An ETag identifies a version of a resource. A condition compares it with the
current version. v4 ignored some conditions. For example, a stale `If-Match` in
`initial_headers` didn't stop a write, but a stale `etag` with
`MatchConditions.IfNotModified` did. vNext checks conditions on the calls below
and raises `TypeError` for a condition that a call doesn't support.

| Call | Supported condition | Result |
|---|---|---|
| `DatabaseProxy.read`, `ContainerProxy.read`, `read_item` | `If-None-Match` | Returns an empty result if the ETag still matches. |
| `replace_item`, [`upsert_item`](#containerproxyupsert_item), `patch_item`, `delete_item`, `replace_container`, `delete_container`, `delete_database` | `If-Match` | Raises `CosmosAccessConditionFailedError` (412) if the resource has changed. |
| `upsert`, `replace` and `delete` entries in [`execute_item_batch`](#containerproxyexecute_item_batch) | `if_match_etag` on the entry | Raises `CosmosBatchOperationError` (412) if the item has changed, and rolls back that batch attempt. |

Except in batches, pass a condition as a named argument or in
`initial_headers`. If the two conflict, vNext raises `TypeError`; v4 used the
named argument. In a batch, set the condition on each entry that needs it.

<a id="lost-write-response"></a>

**A retry can overwrite another app's change.** Suppose `replace_item` saves
`order-42` as Paid, but the response is lost. Another app then changes the order to
Shipped. vNext can retry the replace, change the order back to Paid and report
success. `upsert_item` and an unfiltered `patch_item` that sets `/status` to Paid can
overwrite another app's change in the same way. A retried `delete_item` can delete an
order that another app has just recreated. In v4, the async client could also retry,
while the sync client could raise an error instead.

To prevent this, pass the saved ETag with `MatchConditions.IfNotModified`. The retry
then raises 412 if the order has changed.

**A 412 doesn't always mean your change failed.** Suppose `replace_item` saves
`order-42`, but the response is lost. vNext may retry with the old ETag, and the
service then returns 412. In the same way, a retried `delete_item` can return
404. Before you repeat the write, read the item and check whether your change
was already made.

<a id="hedging-uses-one-threshold-not-progressive-threshold-steps"></a>

### Hedging

Hedging sends the same read to a second region when the first is slow to
answer. The second request can use additional request units (RUs).

vNext hedges fewer types of read than v4. For example, `query_items` accepts
`availability_strategy={"threshold_ms": 100}`, but a cross-partition query
doesn't send a second request after 100 ms. `query_items_change_feed` raises
`TypeError` if you pass `availability_strategy`. Setting it on the client
doesn't make either read eligible. For these reads, a slow response alone no
longer sends the same read to another region. Retries and failover are separate
from hedging.

| Call | v4, when hedging is on | vNext preview |
|---|---|---|
| `read_item` | Yes | Yes |
| `query_items` for one complete partition key | Yes | Yes |
| `query_items` across partitions | Yes | No |
| `read_items` | Yes | Only when the client can issue a point read for exactly one requested item in a physical partition range, with its complete partition key. Two requested items in the same range don't qualify. |
| `query_items_change_feed` | Yes | No |
| `ContainerProxy.read` | No | Yes |
| Item writes, such as `create_item` | Only when `retry_write` was positive and another region could accept writes | No. `retry_write` raises `TypeError`. |

The defaults and settings also changed:

| What changed | v4 | vNext preview |
|---|---|---|
| Default | Off, except on accounts with per-partition automatic failover | On for eligible reads when at least two regions can serve them |
| Delay for item reads when `availability_strategy` is omitted on `CosmosClient` | 500 ms on accounts with per-partition automatic failover; otherwise hedging is off | One second or half the configured timeout, whichever is shorter. The wait is never less than 500 ms, so a read with a timeout of 500 ms or less doesn't try a second region. |
| Delay for item reads with `availability_strategy=True` on `CosmosClient` | 500 ms | 500 ms |
| Delay for `ContainerProxy.read` | Not hedged | 1.5 seconds. `threshold_ms` doesn't change it. |
| Additional regions per hedge | Could be more than one, spaced by `threshold_steps_ms` | One. `threshold_steps_ms` raises `TypeError`. |
| `availability_strategy=False` on `CosmosClient` | Didn't turn hedging off on accounts with per-partition automatic failover | Turns hedging off, unless `AZURE_COSMOS_HEDGING_ENABLED=true` |
| `AZURE_COSMOS_HEDGING_ENABLED` environment variable | Not available | `true` or `false` overrides the on/off choice in code |

For settings and examples, see
[Cross Region Hedging](../README.md#cross-region-hedging-availability-strategy).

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

See [`from_connection_string`](#cosmosclientfrom_connection_string) for the
full list of settings. The rules below apply to both.

**Credentials**

| What changed | What to do |
|---|---|
| v4 ignored spaces, line breaks and straight quotes in an otherwise valid account key. In vNext, these cause `ValueError` on the first request. | Pass the key exactly as Azure issued it. If you read it from a file, use `key.strip()` to remove surrounding whitespace. It won't remove quotes or spaces inside the key. |
| v4 accepted `masterKey` as bytes. vNext raises `TypeError` when the app creates the client. | Pass the key as text, for example `{"masterKey": key.decode()}`. |
| Resource tokens are not supported. A credential with `resourceTokens` or `permissionFeed`, or a list of permissions, raises `ValueError`, even alongside `masterKey` | Use an account key or Microsoft Entra credential. Switching credentials does not preserve a resource token's per-user access rules |

**Regions and reads**

| What changed | What to do |
|---|---|
| v4 accepted a set of region names, skipped `None` and blank names, and ignored a single string, so `excluded_locations="East US"` didn't exclude East US. vNext raises `TypeError` for these, or `ValueError` for a blank name. This applies to `preferred_locations` and to `excluded_locations` on the client or a call. | Pass a list or tuple of region names, even for one region: `excluded_locations=["East US"]`. |
| Passing either `enable_endpoint_discovery` or `multiple_write_locations` raises `TypeError`, even for `False` or `None`. Explicitly setting `EnableEndpointDiscovery` or `UseMultipleWriteLocations` on a `ConnectionPolicy` also raises `TypeError` | Omit both settings. The client discovers the account's regions and uses its write configuration. `preferred_locations` and `excluded_locations` guide routing; they do not change which regions are writable |
| `availability_strategy` | On by default. See [hedging](#hedging-uses-one-threshold-not-progressive-threshold-steps) for the values and delays. |
| `consistency_level` is removed. v4 sync also accepted it as the third positional argument, as in `CosmosClient(endpoint, key, "Session")`. vNext raises `TypeError`. | Use [`read_consistency_strategy`](#read-consistency-strategy) to choose how reads see recent writes. Pass it by name. |

**Connections**

| What changed | What to do |
|---|---|
| v4 contacted Cosmos DB when the app created a sync client or entered `async with`, so a wrong key or unreachable account failed there. In vNext, these errors appear on the first operation. | Move error handling for these failures to the first operation. To check access at startup, run an operation your app depends on, such as reading a known item. Reading a container doesn't prove the app can read its items. |
| v4 accepted `connection_mode="Direct"`. vNext raises `ValueError`. | Omit `connection_mode` or use `"Gateway"`. |
| `connection_timeout` and `request_timeout` are rejected on the client | Use `timeout` for the call or page fetch, or `ConnectionPoolOptions` for a connection or a single attempt. See [timeouts](#timeout-settings-are-explicit-about-their-scope) |
| `proxies`, `proxy_config`, `connection_verify`, `ssl_config`, `connection_cert` and `transport` raise `TypeError`, even as `None`. So do `ProxyConfiguration`, `SSLConfiguration` and `DisableSSLVerification` on a `ConnectionPolicy`. The `ProxyConfiguration` and `SSLConfiguration` classes are gone | Custom certificates and transports have no replacement in vNext |

**Retries**

| What changed | What to do |
|---|---|
| `retry_throttle_backoff_max` is renamed `throttle_retry_wait_threshold_seconds`. The threshold applies to the combined wait across HTTP 429 retries, not to each wait. A retry can go past it. The old name raises `TypeError`. | Use the new name with the same number of seconds. If you passed `0`, see the next row. |
| v4 ignored `0` for the HTTP 429 retry count and wait threshold, and used nonzero `retry_total` and `retry_backoff_max` values if set, otherwise the retry policy's values (9 retries and 30 seconds by default). vNext uses `0` as given. | To keep v4's behavior, see the next row. A [wait threshold](#throttle-threshold) of `0` doesn't turn retries off. To disable HTTP 429 retries, set `retry_throttle_total=0`. |
| `retry_total`, `retry_backoff_max` and other general retry settings raise `TypeError`. In v4, these two also applied to HTTP 429 retries if the app didn't set the throttle settings. | Remove them. For HTTP 429 retries, keep any nonzero throttle-specific value. Otherwise, use the corresponding nonzero general setting: `retry_total` becomes `retry_throttle_total`, and `retry_backoff_max` becomes `throttle_retry_wait_threshold_seconds`. If neither was set to a nonzero value, keep the retry policy's defaults. The client manages connection retries. See [removed options](#options-removed-from-every-call). |

**Headers and other settings**

| What changed | What to do |
|---|---|
| v4 accepted `If-Match` and `If-None-Match` in `CosmosClient(headers=...)` and sent them with calls for every item. vNext raises `TypeError`, because an ETag belongs to one item. | Remove them from the client. Set the condition on the call that needs it, for example `replace_item(..., etag=order["_etag"], match_condition=MatchConditions.IfNotModified)`. See [conditions](#conditional-requests). |
| v4 sent a custom `User-Agent` from `CosmosClient(headers=...)`, unless you set `user_agent_overwrite=True`. vNext always builds this header itself, so it ignores the custom value and raises `TypeError` for `user_agent_overwrite`. It also raises `ValueError` for a `user_agent_suffix` that is too long or has unsupported characters, which v4 accepted. | Remove the custom header and `user_agent_overwrite`. To add your app's name, set `user_agent_suffix`, for example `alpha-orders`. Use at most 25 characters: ASCII letters, digits, `-`, `_`, `.` or `~`. |
| In v4, `availability_strategy_executor` (sync) supplied the thread pool for [hedged requests](#hedging-uses-one-threshold-not-progressive-threshold-steps), and `availability_strategy_max_concurrency` (async) limited how many regions one call could try at once. vNext manages these requests itself and tries at most one extra region, so both settings raise `TypeError`. | Remove them. There is no replacement. To change how long an item read waits before trying another region, set `threshold_ms` in `availability_strategy`. |
| With tracing enabled, v4 recorded both operations and individual HTTP requests. `tracing_attributes` on `CosmosClient` labeled the HTTP requests. vNext records operations but not individual HTTP requests, so it rejects `tracing_attributes` on the client with `TypeError`. | Pass it on the operation instead, for example `read_item(..., tracing_attributes={"app.component": "checkout"})`. |
| vNext adds `read_consistency_strategy`, `session_capturing_disabled`, `runtime`, `diagnostics_handler` and `utf8_decoding_mode`. | Use [`read_consistency_strategy`](#read-consistency-strategy) to choose how recent reads must be, [`session_capturing_disabled`](#session-capturing-disabled) to manage session tokens in the customer app, [`runtime`](#cosmos-runtime) to share connection settings, [`diagnostics_handler`](#response-headers-and-diagnostics) to receive operation and page-fetch reports, and `utf8_decoding_mode` to choose whether to reject (`"Strict"`, the default) or replace (`"Lossy"`) invalid UTF-8 in responses. |

`enable_compact_utf8_item_writes` works as it did in v4. It sends non-ASCII
text in item writes as UTF-8, which can reduce the request size. It is off by
default. See [compact UTF-8 item writes](../README.md#compact-utf-8-item-writes).

<a id="read-consistency-strategy"></a>

**Choosing how reads see recent writes.** With
`read_consistency_strategy="Session"` on the client, the app's reads of
`order-42` use Session unless a read passes another value. `"Default"` on one
read uses the account's default for that read only. If you omit
`read_consistency_strategy` or pass `None` on both the client and the read, vNext uses
`AZURE_COSMOS_READ_CONSISTENCY_STRATEGY` if it has a valid value. Otherwise, it
uses the account default. See [environment defaults](#environment-defaults).

If the account uses Session or Strong consistency, keep the default. On other
accounts, if the customer app needs to read its own writes through the same
client, it can request Session for those reads.

The names are `Default`, `Eventual`, `Session`, `LatestCommitted` and
`GlobalStrong`. Another name raises `ValueError`; a value that isn't a string
or `None` raises `TypeError`.

`GlobalStrong` requires an account whose default consistency is Strong.
On any other account, a read that uses `GlobalStrong`, including
`list_databases`, fails with status 400. The client may contact Cosmos DB
to check the account settings, but it doesn't send the read. If the client
uses `GlobalStrong`, passing `read_consistency_strategy="Default"` on
`read_item` uses the account default for that read only.

`BoundedStaleness` isn't an accepted value for `read_consistency_strategy`.
If the account uses bounded staleness, use `"Default"` to keep it.
`LatestCommitted` isn't a substitute: reading the latest data committed in
one region doesn't limit how far that region lags another.

<a id="environment-defaults"></a>

**Defaults set by environment variables.** For these two settings,
vNext uses the first value supplied: the call option, the client option, the
environment variable, then the built-in default. `None` leaves a Python option
unset. The runtime reads these variables when it starts. Later changes don't
affect clients that share that runtime. Unrecognized environment values are ignored.

| Environment variable | Effect when the Python options are unset |
|---|---|
| `AZURE_COSMOS_CONTENT_RESPONSE_ON_WRITE` | `true` returns the saved item for create, upsert, replace and patch. It also returns item bodies for reads and writes in a batch, except deletes. `false` suppresses those bodies, including patch results. If unset, only `patch_item` returns the updated item by default. Use `true` or `false`, not `1` or `0`. |
| `AZURE_COSMOS_READ_CONSISTENCY_STRATEGY` | Sets the strategy for calls that accept `read_consistency_strategy`, including database and container reads, queries and the change feed. It doesn't apply to a read inside a batch. To use the account default explicitly, pass `read_consistency_strategy="Default"`. |

<a id="session-capturing-disabled"></a>

**Turning off automatic session tokens.** By default, the client saves session
tokens from responses and sends them on later reads that use Session. With
`session_capturing_disabled=True`, it does neither.

| Setting | What the app sees |
|---|---|
| Left out, `None` or `False` on the client | Automatic session tokens |
| `True` | A read may not show the app's own earlier write unless the app passes that write's `session_token`. |
| Set on an item call | Overrides the client setting for that call. `None` uses the client setting. |
| Any other value | `TypeError` before a request is sent |

A `session_token` the app passes works the same either way. See
[Manage session tokens in your app](../README.md#manage-session-tokens-in-your-app)
for setup.

<a id="throttle-threshold"></a>

**Throttle retry settings.** For HTTP 429 (too many requests), `retry_throttle_total`
sets the requested retry count, not counting the initial request.
`throttle_retry_wait_threshold_seconds` applies to the combined waits between
retries. If the next wait would exceed the threshold and retries remain, the
client can still retry. Use [`timeout`](#timeout-settings-are-explicit-about-their-scope)
to limit the operation. For listings and queries, each page fetch gets its own timeout.

If a wait crosses the threshold, the client can retry more times than
`retry_throttle_total` specifies. Setting `retry_throttle_total=0` stops at the
first 429.

| Client setting | Accepted values |
|---|---|
| `retry_throttle_total` | An integer from 0 to `2**32 - 1` |
| `throttle_retry_wait_threshold_seconds` | Zero or more seconds, including fractions, below `2**64` when converted to `float` |
| `timeout` | Zero or more seconds, including fractions, below `2**64` when converted to `float`. Zero means no time is left. |

Both clients check these settings at construction. All three accept `None`.
A value of the wrong type, including `True`, raises `TypeError`; a value out
of range or not finite raises `ValueError`.

**Closing the client.** After `close()`, sending a new request through that
client raises `RuntimeError` instead of v4's `ValueError`. Operations still
in progress on that client may not finish. Other clients that share the
runtime can continue working.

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

Create a runtime with `CosmosRuntime.create()`, or
`await CosmosRuntime.create_async()` in async code so other tasks can run while
it starts. Calling `CosmosRuntime()` directly raises `TypeError`.

Clients created without `runtime` share one default runtime. A runtime has no
`close()`, and closing one client doesn't affect others that share it.

`ConnectionPoolOptions` can't be changed after it is created. A wrong type
raises `TypeError`, and a value out of range raises `ValueError`.

| What changed | What to do |
|---|---|
| Proxies set in the environment, such as `HTTPS_PROXY`, are ignored by default. v4 used them. | If the app needs a proxy, keep the proxy variable and allow its use. For every client in the process, set `AZURE_COSMOS_CONNECTION_POOL_IS_PROXY_ALLOWED=true`. For selected clients, pass `runtime=CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=True))`. |

**Connection pool settings**

An explicit Python setting takes precedence. If you leave it as `None`,
vNext uses the corresponding environment variable, then the default.
Python timeouts are in seconds; environment variables ending in `_MS` use
milliseconds. All variable names below start with `AZURE_COSMOS_CONNECTION_POOL_`.

| Python setting | Environment variable suffix | Default | Allowed Python values when set |
|---|---|---|---|
| `connection_timeout` | `MAX_CONNECT_TIMEOUT_MS` | 5 s | 0.1–6 s |
| `data_http_request_timeout` | `MAX_DATAPLANE_REQUEST_TIMEOUT_MS` | 6 s | At least 0.1 s |
| `metadata_http_request_timeout` | `MAX_METADATA_REQUEST_TIMEOUT_MS` | 65 s | 0.1–65 s |
| `idle_connection_timeout` | `IDLE_CONNECTION_TIMEOUT_MS` | 90 s when unset | At least 300 s |
| `max_idle_connections_per_endpoint` | `MAX_IDLE_CONNECTIONS_PER_ENDPOINT` | 1,000 with HTTP/2; 10,000 without | 10–64,000 |
| `proxy_allowed` | `IS_PROXY_ALLOWED` | `False` | `True` or `False` |

A timeout environment value that can't be parsed as a whole number of
milliseconds falls back to the default; a parsed value outside the allowed
range raises `ValueError` when the runtime starts.

To turn off HTTP/2, set `AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED=false`
before creating the runtime.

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
| Connection string has no final semicolon and ends with a line break, for example when read from a file | `ValueError` on the first request. v4 ignored the line break. Use `connection_string.strip()`. |

**Signature (same on both clients)**

```python
@classmethod
def from_connection_string(
    cls,
    conn_str: str,
    *,
    read_consistency_strategy: Optional[str] = None,
    session_capturing_disabled: Optional[bool] = None,
    runtime: Optional[CosmosRuntime] = None,
    availability_strategy: Optional[Union[bool, dict[str, Any]]] = None,
    connection_policy: Optional[ConnectionPolicy] = None,
    connection_mode: Optional[Literal['Gateway', 0]] = None,
    preferred_locations: Optional[Sequence[str]] = ...,
    excluded_locations: Optional[Sequence[str]] = ...,
    headers: Optional[Mapping[str, str]] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    throughput_bucket: Optional[int] = None,
    timeout: Optional[float] = None,
    retry_throttle_total: Optional[int] = None,
    throttle_retry_wait_threshold_seconds: Optional[float] = None,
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
It doesn't contact the service, check that the database exists, or create it.
To check, call `database.read()`, which raises `CosmosResourceNotFoundError`
(404) if the database is missing. To create it, call `create_database()`.

The app can pass the database name, the database's properties (a dictionary
with an `id`), or an existing `DatabaseProxy`.

**What changed**

Both clients now store `database.id` as text. Passing `""` or `{"id": None}`
raises `ValueError` when the app creates the proxy.

**Signature (same on both clients)**

```python
def get_database_client(
    self,
    database: Union[str, DatabaseProxy, Mapping[str, Any]],
) -> DatabaseProxy:
    ...
```

## Account and database operations

<a id="entra-id-management"></a>

### Managing databases and containers with Microsoft Entra ID

With a Microsoft Entra credential, `azure-cosmos` can read and list databases
and containers, and read and write items. It can't create, change or delete
databases and containers, or manage their throughput. This is the same in v4
and vNext.

For those tasks, use an account key, or use `azure-mgmt-cosmosdb` with the
right Azure permissions.

### `CosmosClient.create_database`

Creates a database and returns a `DatabaseProxy`, a local object for working
with that database.

**Arguments**

| What changed | Why |
|---|---|
| `If-Match` and `If-None-Match` headers raise `TypeError` | v4 accepted them but never sent them |

`create_database` accepts `Prefer` in `initial_headers` but doesn't send it, so
you can't use it to suppress the response body.

See [which options each call accepts](#options-only-some-calls-accept).

```python
# v4 sync allowed this.
client.create_database("sales", None, 4000)

# vNext sync
client.create_database("sales", offer_throughput=4000)

# vNext async
await client.create_database("sales", offer_throughput=4000)
```

**Throughput**

| What changed | v4 behavior |
|---|---|
| Setting both manual and autoscale raises `ValueError` | A database has one capacity mode; v4 sent both to the service |
| `offer_throughput=True` raises `TypeError` | v4 sent the Boolean to the service, which returned HTTP 400. Pass an integer for manual throughput. |
| An empty `ThroughputProperties()` raises `ValueError` | v4 quietly created the database without shared throughput |

```python
# Autoscale: the service adjusts capacity, up to 10,000 RU/s.
client.create_database(
    "sales",
    offer_throughput=ThroughputProperties(auto_scale_max_throughput=10000),
)
```

By default, the call returns only a `DatabaseProxy`. With
`return_properties=True`, it returns two values: the `DatabaseProxy` and the
database's properties. The response headers and diagnostics are on the
properties.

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

<a id="cosmosclientlist_databases"></a>

### `CosmosClient.list_databases`

Returns the databases in the account. Each item is a dictionary for one
database, such as `{"id": "sales", ...}`. The call itself sends no request.
The client fetches the databases in pages as the customer app loops over them.

<a id="async-paging"></a>

```python
databases = client.list_databases(max_item_count=2)  # at most 2 per page
async for database in databases:                     # sync client: for
    print(database["id"])
```

On the async client, loop with `async for`; don't `await` the call.

**What changed**

<a id="database-list-arguments"></a>

| Arguments: what changed | Why |
|---|---|
| `list_databases` and `list_containers` no longer accept `content_type`. Passing it, even as `None`, raises `TypeError`. Remove it from the call. | `content_type` describes the format of data the app sends. These calls only ask for a list and send no data, so it had no purpose. |
| `max_item_count` must be `-1` (the service chooses) or 1 to 2,147,483,647. `0`, values below `-1`, and values above 2,147,483,647 raise `ValueError` when the method is called; `True` raises `TypeError` | v4 treated `0` as "not set" and sent `True` and larger numbers to the service as is. The service rejects page sizes above 2,147,483,647 with a 400, which v4 apps saw only at the first page |

**Timeout.** As in v4, `timeout` applies [per page](#database-list-page-timeout).
vNext rejects an invalid `timeout` when you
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
    utf8_decoding_mode: Optional[Literal['Strict', 'Lossy']] = None,
    continuation: Optional[str] = None,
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

Returns the databases in the account that match a SQL query. Use it to find
particular databases, such as the one named `sales`. To get all of them, use
`list_databases`.

The query decides what each result contains. `SELECT * FROM db` returns a
dictionary of properties for each database. `SELECT VALUE db.id FROM db`
returns only the names, such as `"sales"`.

As with `list_databases`, the call itself sends no request. The client fetches
the results in pages as the app loops over them ([example](#async-paging)).

```python
databases = client.query_databases(
    "SELECT * FROM db WHERE db.id = @id",
    parameters=[{"name": "@id", "value": "sales"}],
)
```

`@id` is a query parameter: a value sent separately from the SQL text.

**What changed**

<a id="database-query-text"></a>

| Query text: what changed | v4 behavior |
|---|---|
| `query` is required on both clients. `query_databases()` raises `TypeError` | v4 sync treated a missing query as "return every database". v4 async already required it |
| `""` or only spaces raises `ValueError` when the method is called | v4 sync returned every database for `""`, so a bug that lost the SQL text returned unfiltered results. v4 async, and v4 sync with only spaces, failed at the first page with a service syntax error |
| `query=None` returns every database. With `parameters` (even `[]`) it raises `ValueError` when the method is called | v4 sync ignored the parameters and returned every database. v4 async raised `ValueError` when the first page was read. To list databases, use `list_databases()` |

<a id="database-query-parameters"></a>

| Query parameters: what changed | v4 behavior |
|---|---|
| Parameters are checked when the method is called. Pass a list or tuple of dictionaries. A different collection type or an entry that isn't a dictionary raises `TypeError`. A name without `@`, keys other than `name` and `value`, or parameters given both inside a query dictionary and in `parameters` raise `ValueError` | v4 sent them as given. The service rejected most at the first page, and an extra key was silently ignored |

<a id="database-query-settings"></a>

| Settings: what changed | v4 behavior |
|---|---|
| `enable_cross_partition_query` raises `TypeError`, including `None`, and also as `enableCrossPartitionQuery` in `request_options` | It changed nothing for database queries. v4 sync accepted and ignored it; v4 async failed at the first page with an HTTP-library error |
| `content_type` raises `TypeError`, including `None`. Remove it from the call | The client already sets the correct value, `application/query+json`. In v4, passing an unsuitable value such as `application/json` made the query fail with a 400 at the first page |

See the shared rules for
[`max_item_count`](#database-list-arguments) and [timeouts](#database-list-page-timeout).

**Signature** (the async client takes the same arguments and returns `CosmosAsyncItemPaged`)

```python
def query_databases(
    self,
    query: Optional[Union[str, dict[str, Any]]],
    *,
    parameters: Optional[Union[list[dict[str, Any]], tuple[dict[str, Any], ...]]] = None,
    max_item_count: Optional[int] = None,
    initial_headers: Optional[dict[str, str]] = None,
    throughput_bucket: Optional[int] = None,
    read_consistency_strategy: Optional[str] = None,
    utf8_decoding_mode: Optional[Literal['Strict', 'Lossy']] = None,
    continuation: Optional[str] = None,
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
| `If-None-Match`, including `MatchConditions.IfModified` | v4 deleted the database even when the ETag matched. | `delete_database()` doesn't support `If-None-Match`. vNext raises `TypeError` before sending the delete request. To delete only if the database ETag still matches the one you read, use `MatchConditions.IfNotModified` with that ETag. The ETag doesn't change when containers or orders are added, so this doesn't protect them. |

```python
async def delete_database(
    self,
    database: Union[str, DatabaseProxy, Mapping[str, Any]],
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
on this call. To limit how long the call takes, see
[Timeouts](#timeout-settings-are-explicit-about-their-scope).

| Option | v4 | vNext | What to do |
|---|---|---|---|
| [`session_token`](#options-only-some-calls-accept) | Accepted but never sent. | Raises `TypeError`, even for `None`. | Remove it. Session tokens apply to items, not to the database's properties. |
| [`If-Match`](#conditional-requests), including `MatchConditions.IfNotModified` | Sent, but a stale ETag didn't stop the read. | Raises `TypeError`. | To read only if the properties have changed, pass the saved ETag with `MatchConditions.IfModified`. |

`availability_strategy` now raises `TypeError`. v4 accepted it but never sent a
database read to a second region, so removing it doesn't change how your app
reads the database.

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

To create, change or delete containers, you need an account key or the Azure
management package. See
[Managing databases and containers with Microsoft Entra ID](#entra-id-management).

<a id="databaseproxycreate_container"></a>

### `DatabaseProxy.create_container`

Creates a container in the database. `id` and `partition_key` are required.

```python
container = await database.create_container("orders", PartitionKey(path="/customerId"))
```

<a id="container-create-arguments"></a>

| What changed | Why |
|---|---|
| A missing or duplicated `id` or `partition_key` raises a `TypeError` naming `create_container`. v4 raised `KeyError` for a missing one | The same error Python raises for any function |
| `partition_key=None` or a string such as `"/customerId"` raises `TypeError`. Pass `PartitionKey(path="/customerId")` instead. | v4 could send the request and receive HTTP 400. vNext finds the mistake before sending anything. |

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

If `orders` may have been deleted and recreated with the same name, pass the
original container's `etag` with `match_condition=MatchConditions.IfNotModified`.
The service then rejects the delete with HTTP 412 instead of deleting the new
container.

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
    utf8_decoding_mode: Optional[Literal['Strict', 'Lossy']] = None,
    continuation: Optional[str] = None,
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

**What changed**

`query_containers` checks the query text when the method is called:

| What changed | v4 behavior |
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
    parameters: Optional[Union[list[dict[str, Any]], tuple[dict[str, Any], ...]]] = None,
    max_item_count: Optional[int] = None,
    initial_headers: Optional[dict[str, str]] = None,
    read_consistency_strategy: Optional[str] = None,
    utf8_decoding_mode: Optional[Literal['Strict', 'Lossy']] = None,
    continuation: Optional[str] = None,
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
container = await database.replace_container("orders", PartitionKey(path="/customerId"), default_ttl=86400)
```

**What changed**

If you call `replace_container` without specifying which container to replace,
both vNext clients raise `TypeError` and name the missing `container` argument.
In v4, the error could be `KeyError` or `TypeError`. If your app catches
`KeyError` for this case, update it to catch `TypeError`.

| What changed | What to do |
|---|---|
| vNext checks an `If-Match` header in `initial_headers`; v4 ignored it. Both versions check `etag` with `match_condition=IfNotModified`, despite v4's warning that `etag` was ignored | The service rejects that attempt with HTTP 412 if the ETag is stale. See [lost write responses](#lost-write-response). |
| Omitting `partition_key` now raises `TypeError` instead of `KeyError`. Passing `None` or a string raises `TypeError` instead of a service HTTP 400. | Pass the existing partition key. You can reuse the `partitionKey` dictionary from the container's properties. |

If `orders` may have been deleted and recreated with the same name, pass the
original container's `etag` with `match_condition=MatchConditions.IfNotModified`.
The service then rejects the replace with HTTP 412 instead of changing the new
container.

**Signature** (the sync client takes the same arguments)

```python
async def replace_container(
    self,
    container: Union[str, ContainerProxy, Mapping[str, Any]],
    partition_key: Union[PartitionKey, dict[str, Any]],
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

**What changed**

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

**Input that already failed in v4.** The exception can now be different. For example,
an empty item ID, a body containing `NaN`, or a `create_item` or `upsert_item` body
with no `id` raises `ValueError` before a request is sent. In v4, the service rejected
these calls with an HTTP error, such as 400. If the customer app handles bad input, catch
`ValueError` and `TypeError` too. Don't match v4 error messages or rely on a
particular substatus code.

<a id="containerproxycreate_item"></a>

### `ContainerProxy.create_item`

A customer starts a draft order. The customer app needs to save it for the
first time. If the app receives the same request twice, it must not overwrite
an order the customer may already have edited.

Use `create_item()` to save a **new item only**. Unlike `upsert_item()`, it
never replaces an existing item.

In this example, the `orders` container is partitioned by `/customerId`. The
app assigns the order an `id` and passes the complete order as `body`:

```python
order = {
    "id": "order-42",
    "customerId": "customer-17",
    "status": "draft",
    "quantity": 2,
}

saved = orders.create_item(body=order, no_response=False)
print(saved["id"], saved["_etag"])
```

Cosmos DB uses `customerId` and `id` together to identify the order. Another
customer can have an order named `order-42`. But if `customer-17` already has
an `order-42`, the call raises `CosmosResourceExistsError` (**409 — Conflict**)
and leaves the existing order unchanged.

`no_response=False` asks Cosmos DB to return the saved order, including its
`_etag`. An ETag identifies a particular version of the order. The app can use
it later to avoid replacing or deleting an order that someone else has changed.

**Why choose the order ID before calling `create_item()`?** In legacy Python
v4, if you passed `enable_automatic_id_generation=True` and omitted `id`, v4
generated an ID on a copy of the order. Your app's original dictionary still
had no `id`.

Suppose Cosmos DB saved the order, but the response never reached your app.
If the app called `create_item()` again with the same dictionary, v4 generated
a different ID. Cosmos DB treated it as a new order, so the customer could end
up with two orders.

In vNext, your app supplies the `id`. Choose it once and reuse it whenever you
retry the same order. In this example, if `order-42` already exists for
`customer-17`, the second call raises **409 — Conflict** instead of creating a
second order. Read the existing order to check that it belongs to the same request.

| If your app… | Legacy Python v4 | vNext (v5 preview) | What to do |
|---|---|---|---|
| Reads the saved order from the result | Returned the saved order by default. | Returns an empty `CosmosDict` by default. Response headers are still available. | Pass `no_response=False` as shown above. To return saved items by default for item writes that support it, set `no_response_on_write=False` on `CosmosClient`. |
| Relies on automatic ID generation | Could generate an ID when `enable_automatic_id_generation=True`. | Raises `TypeError` if you pass the option, even as `False`. A missing or empty `id` raises `ValueError`. | Remove the option. Set `body["id"]` to a nonempty string before the first call and reuse it on retries. |
| Passes `partition_key` separately | Raised `TypeError`. The partition key came from `body`. | Accepts `partition_key`. If it doesn't match the value in `body`, the write fails with HTTP 400. | Omit `partition_key` as shown above. Both versions take it from `body["customerId"]` for this container. |
| Sets `If-Match` or `If-None-Match` in `initial_headers` | Accepted these headers on `create_item()`. | Raises `TypeError` before sending the request. | Remove both headers. `create_item()` already prevents an existing order from being overwritten. |
| Passes `indexing_directive` by position | The sync client accepted `create_item(order, None, None, None, directive)`. The async client already required a keyword. | Only `body` can be passed by position on either client. | Use `create_item(order, indexing_directive=directive)`. |

**Sync signature** (on the async client, await the call with the same arguments)

```python
def create_item(
    self,
    body: Mapping[str, Any],
    *,
    indexing_directive: Optional[int] = None,
    session_token: Optional[str] = None,
    session_capturing_disabled: Optional[bool] = None,
    initial_headers: Optional[dict[str, str]] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    no_response: Optional[bool] = None,
    throughput_bucket: Optional[int] = None,
    partition_key: PartitionKeyType = ...,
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

A customer opens draft order `order-42`. The customer app knows which order
to display and which customer it belongs to, so it can read the order directly
without running a query. This is called a **point read**.

The `orders` container is partitioned by `/customerId`. Two customers can each
have an order named `order-42`, so the app needs both the order ID and the
customer ID. Pass the value `"customer-17"` as `partition_key`, not the field
name `"/customerId"`.

```python
order = orders.read_item(item="order-42", partition_key="customer-17")
print(order["status"])
```

If Cosmos DB finds the order, `read_item()` returns the full order. If it
can't find `order-42` for `customer-17`, it raises `CosmosResourceNotFoundError`
(**404 — Not Found**). It doesn't look for the order under another customer.

**Read the order again only if it changed**

Suppose the customer refreshes the page. The app still has the order from the
first read. Each saved version of the order has an identifier called an ETag,
available as `order["_etag"]`. The app can send that ETag to ask Cosmos DB to
return the order only if it has changed.

```python
from azure.core import MatchConditions

result = orders.read_item(
    item="order-42",
    partition_key="customer-17",
    etag=order["_etag"],
    match_condition=MatchConditions.IfModified,
)
if result:
    order = result
```

- **200 — OK:** The order changed. `result` contains the current order, so the
  app replaces its saved copy.
- **304 — Not Modified:** The order hasn't changed. `result` is an empty
  `CosmosDict` with response headers. Keep the saved copy. That's why the
  example checks `if result` before assigning it to `order`.
- **404 — Not Found:** The order no longer exists at that ID and partition key.
  The call raises `CosmosResourceNotFoundError`. Don't keep displaying the
  saved copy as if it were current.

If the app only needs to know whether the order exists, pass
`match_condition=MatchConditions.IfMissing` without an `etag`. Despite the
name, an **existing** order returns an empty `CosmosDict` (304), and a
**missing** order raises 404. To get the order itself, omit both arguments.

**When the partition key has more than one field**

Suppose the `orders` container uses `/customerId` followed by `/region`. This
is a *hierarchical partition key*. The same customer can now have an `order-42`
in more than one region. Pass both values in the order the container defines them.

| What's in the saved order | `partition_key` to pass in vNext |
|---|---|
| `"region": "East"` | `["customer-17", "East"]` |
| `"region": null` | `["customer-17", None]` or `["customer-17", NullPartitionKeyValue]` |
| No `region` field | `["customer-17", NonePartitionKeyValue]` |

Import `NonePartitionKeyValue` and `NullPartitionKeyValue` from
`azure.cosmos.partition_key` and pass them without parentheses.

`NonePartitionKeyValue` means the field is missing. It doesn't mean "any
region." If only the East order exists, asking for the order with no `region`
field raises **404**. Passing just `["customer-17"]` raises **400 — Bad Request**
because the key is incomplete.

| If your app… | Legacy Python v4 | vNext (v5 preview) | What to do |
|---|---|---|---|
| Passes `item={"id": "order-42"}` | Raised `KeyError` because the dictionary lacked `_self`, the item's address in Cosmos DB. | Uses `id` when `_self` is absent. It still takes the partition key from the separate argument, not the dictionary. | For a container partitioned by `/customerId`, pass `item=order["id"]` and `partition_key=order["customerId"]` in both versions. Take both values from the same order. |
| Sets `If-None-Match` in `initial_headers` | Ignored the header and returned the order even when the ETag matched. | Checks the header. A matching ETag returns an empty `CosmosDict` (304). | Keep the saved order when the result is empty. Use `etag` with `MatchConditions.IfModified` as shown above for consistent behavior in both versions. |
| Uses `MatchConditions.IfNotModified`, `MatchConditions.IfPresent` or an `If-Match` header | Could return the order even when the supplied ETag was stale. | Raises `TypeError`. | To read an existing order, omit the condition. To prevent overwriting a newer version, put `IfNotModified` and the saved ETag on the **write**. Another app can change the order between your read and your write. |
| Passes `NonePartitionKeyValue` or `NullPartitionKeyValue` inside a hierarchical key | Raised `TypeError` for either value. | Accepts both, so the app can distinguish a missing field from JSON `null`. | Use the values in the table above. If you already pass `None` for JSON `null`, keep it. It works in both versions. |
| Catches errors for `partition_key=[]` | The service rejected the request with `CosmosHttpResponseError` (400). | Raises `ValueError` before sending the request. | Pass the complete key. If the app handles an empty list, update its error handling to catch `ValueError`. |
| Sets `max_integrated_cache_staleness_in_ms` to limit how old a cached order can be | Accepted values such as `5.0` and `True`. | Requires `None` or a whole number from `0` through `2**63 - 1`. Floats and booleans raise `TypeError`. Larger integers raise `OverflowError`. | Pass `5` for five milliseconds. `0` and `None` send no age limit; `0` doesn't force a fresh read. |

<a id="partitionless-containers"></a>

**Partitionless containers.** `read_item` doesn't support containers created
without a partition key. This is different from an item missing a field that
the container uses as a partition key.

**Sync signature** (on the async client, await the call with the same arguments)

```python
def read_item(
    self,
    item: Union[str, Mapping[str, Any]],
    partition_key: PartitionKeyType,
    *,
    etag: Optional[str] = None,
    match_condition: Optional[MatchConditions] = None,
    session_token: Optional[str] = None,
    session_capturing_disabled: Optional[bool] = None,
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

**New in vNext:** `read_items` accepts a nonempty prefix of a hierarchical
partition key as well as the complete key.
A prefix contains the first one or more values in the order defined by the container.
For example, if the key is `/customerId` followed by `/region`,
`("order-42", ["customer-17"])` returns every order with ID `order-42` for
`customer-17` across regions. `("order-42", ["customer-17", "East"])`
selects only the East order. If several selections match the same item, it appears only once.

Each selection needs an item ID. `read_items` doesn't accept whole partitions,
feed ranges, or filters. Its `timeout` covers the whole call, not each page separately.

`max_item_count` sets the requested page size, not the total number of results.
`read_items()` fetches all pages and returns one list. A smaller page size can
mean more requests and a higher request charge. To reduce how many orders the
customer app loads at once, pass smaller groups of `(id, partition_key)` pairs in separate calls.

vNext returns `x-ms-request-charge` only when every page reports a charge.
If the header is missing, the total is unknown, not zero.

**New in vNext:** if you use the integrated cache, `max_integrated_cache_staleness_in_ms`
sets the maximum age of a cached result. `0` or `None` sends no limit.

One call can read from up to 100 physical partitions by default. See
[query limits](#query-limits) to change this.

| What changed from v4 | What to do |
|---|---|
| **Concurrency controls are removed.** v4 accepted `max_concurrency` on both clients and `executor` on sync. vNext rejects these options with `TypeError`, even as `None`. | The client manages parallel reads. Omit these options rather than passing the old defaults. |
| **Invalid input is rejected before the read.** v4 returned no match for a numeric ID, and ignored an empty ID in a list with other items. A bad ID could therefore look like a missing item. vNext raises `TypeError` for a non-string ID and `ValueError` for an empty one. It also raises `TypeError` for a generator, which v4 accepted. | Pass a list or tuple of pairs with nonempty string IDs. |

For per-call consistency, use [`read_consistency_strategy`](#read-consistency-strategy),
not `consistency_level`.

**Sync signature** (on the async client, await the call with the same arguments)

```python
def read_items(
    self,
    items: Sequence[Tuple[str, PartitionKeyType]],
    *,
    max_fan_out: Optional[int] = None,
    read_consistency_strategy: Optional[str] = None,
    session_token: Optional[str] = None,
    session_capturing_disabled: Optional[bool] = None,
    initial_headers: Optional[dict[str, str]] = None,
    excluded_locations: Optional[Sequence[str]] = None,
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

### `ContainerProxy.query_items`

`query_items` returns an iterable. Loop over it to get results one at a time,
or call `.by_page()` to get them in pages. To query one customer's orders in
a container partitioned by customer ID, pass the full key as `partition_key`.
Filtering on the key only in SQL can still leave the query subject to
cross-partition limits.

**New in vNext:** `query_plan_mode` controls where the client prepares a
cross-partition query. A query plan tells the client how to run the query
across partitions and combine the results. `LocalPreferred` (the default)
tries to build the plan locally. If it can't, it requests the plan from the
Azure Cosmos DB gateway, the service endpoint that receives client requests.
`GatewayOnly` always requests the plan from the gateway.

**Choosing which items to query**

| What changed from v4 | What to do |
|---|---|
| **`enable_cross_partition_query` was removed.** In v4 sync, a query that needed to cross partitions failed with HTTP 400 unless the customer app passed `True`. The flag allowed or refused the query; it didn't choose a customer. Both vNext clients run these queries without it. Passing the flag by name or as the fourth [positional argument](#keyword-only-options) raises `TypeError`. | Remove the flag. If the customer app passed `False`, a previously rejected query can now return orders for multiple customers. To read only `customer-17`'s orders in a container partitioned by `/customerId`, pass `partition_key="customer-17"`. |
| **`partition_key_range_id` and headers that choose a partition are rejected.** v4 accepted the option and ignored headers such as `x-ms-documentdb-partitionkeyrangeid`. vNext raises `TypeError` for both. | To query one customer's orders, pass `partition_key`. To query a range of keys, pass a `feed_range` returned by [`read_feed_ranges()`](#containerproxyread_feed_ranges). Don't save physical partition IDs: an ID can become invalid after the partition splits. |

`partition_key=None` leaves the query unrestricted by partition key. The SQL
filter and any `feed_range` still apply. To query only the JSON `null` key,
pass `NullPartitionKeyValue`. Supplying both a non-`None` partition key and
a `feed_range` raises `ValueError`.

**Passing the query**

Pass a SQL string and supply `parameters` separately, or pass a dictionary
with a `query` string and optional `parameters`. If you pass a dictionary,
put the parameters inside it. Passing a separate `parameters` list as well,
even an empty one, raises `ValueError`.

| What changed from v4 | What to do |
|---|---|
| **A missing query no longer reads the whole container.** v4 returned every item when the query was omitted or `None`, so a mistake could read, and charge for, the whole container. vNext raises `TypeError` at the call. | To read every item, use `container.query_items("SELECT * FROM c")`. |
| **Invalid parameters and options fail at the call.** v4 could return no matches for a parameter missing its `value` or ignore an extra key. vNext raises `ValueError` for either. It also rejects values such as `max_item_count="2"` or `enable_scan_in_query="yes"` with `TypeError`. | Pass [query parameters](#database-query-parameters) as a list or tuple of dictionaries with `name` and `value` keys. |

<a id="query-limits"></a>

**Limits**

| What changed from v4 | What to do |
|---|---|
| **A new query can read up to 100 physical partitions by default.** This stops the customer app from accidentally starting a very wide, expensive read. A wider query fails with HTTP 400 (substatus `20118`) before reading any items. The same limit applies to `read_items` and to a new change feed. | For a query or change feed that needs only one key, pass `partition_key`. If the wide read is intended, raise `max_fan_out`, for example `max_fan_out=150`. It can cost more, and it doesn't change how many requests run at once. `None` and `0` both use 100. |
| **`max_buffered_query_window` defaults to 1,000.** Some cross-partition queries hold results in memory while combining partitions. For vector, hybrid and unordered `DISTINCT` queries, the limit applies to the number of results requested, including skipped ones. For `GROUP BY`, it applies to the number of groups found. Exceeding the limit raises `ValueError`. In v4, vector search allowed 50,000. The hybrid search default hasn't changed. | For cross-partition vector, hybrid and unordered `DISTINCT` queries, use `TOP` or `LIMIT` even if you raise `max_buffered_query_window`. A vector query with `TOP 1001` or `OFFSET 1000 LIMIT 1` needs a window of at least 1,001, even if only three items match. `GROUP BY` doesn't require `TOP` or `LIMIT`. To change the page size, use `max_item_count`. |
| **The two search limit environment variables are no longer supported.** Setting either `AZURE_COSMOS_MAX_ITEM_BUFFER_VECTOR_SEARCH` or `AZURE_COSMOS_HYBRID_SEARCH_MAX_ITEMS` raises `ValueError` even for `SELECT * FROM c`. | Unset both variables. Pass `max_buffered_query_window` only on queries that need a different limit. |

**Results that can differ**

| What changed from v4 | What to do |
|---|---|
| **`COUNTIF` across partitions isn't supported.** In v4, `SELECT VALUE COUNTIF(c.total > 5) FROM c` could count orders in every partition. This preview can't combine the counts from separate partitions, so the query fails with HTTP 400 (substatus `1004`). It still works if you pass one full key as `partition_key`, but not with only the first part of a hierarchical key. | Use `SELECT VALUE COUNT(1) FROM c WHERE c.total > 5`. It returns the same count. |
| **Some `SELECT VALUE` aggregates return no row.** This applies to cross-partition queries without `GROUP BY`. With no matching items, `MAX`, `MIN` and `AVG` returned `[None]` in v4. If a field holds both numbers and strings, `AVG` and `SUM` could return `[None]`, `[0]`, or a number that left out some of the data, with no error. vNext returns `[]` in these cases. | Check for a row before reading it. Don't treat a missing row as zero: `SELECT VALUE COUNT(1)` and `SELECT VALUE SUM(...)` still return `[0]` when nothing matches. |
| **Unordered `DISTINCT` across partitions needs a limit.** The client must remember every distinct value it has seen, so a large result can be slow and use a lot of memory. v4 ran the query anyway. vNext raises `ValueError` so it can't happen by accident. | To get every status, use `SELECT DISTINCT VALUE c.status FROM c ORDER BY c.status`. Ordering by a different field doesn't help. Use `TOP` only if a partial answer is acceptable, because it can leave statuses out without warning. |

**Vector search exception.** Unlike v4, vNext does not support cross-partition
`DISTINCT` with `ORDER BY VectorDistance(...)`, even with a result limit.
Removing `DISTINCT` can return duplicates; removing `ORDER BY` loses the
similarity ranking.

**Saving and resuming progress**

| What changed from v4 | What to do |
|---|---|
| **A v4 continuation token can't resume a cross-partition `ORDER BY` query.** vNext raises `ValueError`. | Start every query again after upgrading. Don't pass a saved v4 token to vNext. |
| **A blank continuation token raises `ValueError`.** In v4, `by_page("")` could restart the query and return items the customer app had already processed. | To start over, omit the token or pass `None` when you create the query. |

See [resume a query](migration-guide.md#resume-a-query) for how to save progress and
which queries can't be resumed.

**Request charge.** A query can consume request units (RUs) even when it
returns no results. Adding the charges from visible pages can miss part of
the cost. To track the reported cost, pass a `diagnostics_handler` to
`CosmosClient` and add `request_charge` from the reports for that query,
including fetches that returned no page. If several queries share the client,
`operation_name` alone can't distinguish them. A missing charge means the
cost is unknown, not zero.

**Sync signature.** On the async client, only `query` can be passed by position.
`parameters` and `partition_key` are keyword-only. The method returns
`CosmosAsyncItemPaged`.

```python
def query_items(
    self,
    query: Union[str, dict[str, Any]],
    parameters: Optional[Union[list[dict[str, object]], tuple[dict[str, object], ...]]] = None,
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
    session_capturing_disabled: Optional[bool] = None,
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

`query_items_change_feed()` reads changes from the container. A new feed
defaults to `mode="LatestVersion"` and `start_time="Now"`.

**To start at a specific time, include the time zone.** Pass a
`datetime` with a time zone, such as `datetime.now(timezone.utc)`.
Without one, the client uses the local time zone of the machine running your
app. This can skip or repeat hours of changes. Don't use `datetime.utcnow()`,
because its result has no time zone.

To resume, pass a saved continuation token to the same container and omit
`start_time`. The token determines where reading resumes and restores the
original mode and partition key or feed range (a portion of the container).
If you also pass a different partition key, feed range or mode, vNext raises
`ValueError`. v4 ignored the conflicting setting. To read another customer's
changes, start a new feed.
See
[save new continuation tokens](migration-guide.md#5-restart-the-change-feed-and-save-new-continuation-tokens).

`is_start_from_beginning` and `partition_key_range_id` are still deprecated.
For `LatestVersion`, replace `is_start_from_beginning=True` with
`start_time="Beginning"`. Replace `partition_key_range_id` with `feed_range`.

A new feed can cover up to 100 physical partitions by default. See
[query limits](#query-limits) to change this. Resuming from a continuation token
skips this check.

| What changed from v4 | What to do |
|---|---|
| **A v4 continuation token cannot resume a vNext change feed.** Passing it or a raw service ETag as `continuation` raises `ValueError`; the client does not silently restart, which could repeat or skip changes. | Choose a starting point at migration. For `LatestVersion`, `"Beginning"` can replay changes and `"Now"` can skip changes since the last v4 poll. A fresh `AllVersionsAndDeletes` feed must start at `"Now"`. |
| **`partition_key=None` no longer reads every key.** On a new feed, v4 returned changes from the whole container. In vNext, `None` and `NullPartitionKeyValue` select only the JSON `null` key, so existing code can miss changes without an error. `""`, `0` and `False` now each select their own key. | To read the whole container, omit `partition_key`, `feed_range` and `partition_key_range_id`. Omit `partition_key` when resuming a whole-container feed too; passing `None` raises `ValueError`. This differs from `query_items`, where `None` means no key was given. |
| **`by_page()` keeps polling.** v4 ended the loop when it found no more changes. New changes can arrive at any time, so the customer app now decides when to stop. | An empty page doesn't mean the feed is caught up. Save the continuation token after processing each page successfully, even an empty one. To stop once all selected ranges have caught up, loop over the feed directly with `for change in feed`, or `async for` on the async client. |
| **`LatestVersion` returns a change record instead of the item.** Both modes now use the same record structure, which keeps the item separate from details about the change. | Read the item from `change["current"]`. If the app used `item["_lsn"]`, use `change.get("metadata", {}).get("lsn")`. In `AllVersionsAndDeletes`, a delete can have a missing or empty `current`. |
| **A blank continuation token is rejected.** v4 treated an empty string (`continuation=""`) as a new feed. A lost token could skip changes with `"Now"` or repeat them with `"Beginning"`. vNext raises `ValueError` for an empty string or a token containing only whitespace. | Find out why the token is blank before restarting. To start a new feed, omit `continuation` and choose a `start_time`. |
| **`max_item_count` no longer accepts `0` or `"2"`.** v4 accepted both. vNext raises `ValueError` for `0` and `TypeError` for `"2"` at the call. | Pass `2` for up to two items per page, or `-1` to let the service choose. |
| **All arguments are keyword-only.** v4 sync accepted `partition_key_range_id`, `is_start_from_beginning`, `continuation` and `max_item_count` by position. v4 async already required keywords. | Use named arguments on both clients. |
| **`availability_strategy` and `content_type` are rejected.** v4 accepted both; vNext raises `TypeError`. | Remove them. Change-feed reads aren't [hedged](#hedging-uses-one-threshold-not-progressive-threshold-steps), and the client sets the content type. |

**Sync signature** (the async client takes the same arguments and returns `CosmosAsyncItemPaged`)

```python
def query_items_change_feed(
    self,
    *,
    read_consistency_strategy: Optional[str] = None,
    max_fan_out: Optional[int] = None,
    partition_key: PartitionKeyType = ...,
    max_item_count: Optional[int] = None,
    start_time: Optional[Union[datetime, Literal['Now', 'Beginning']]] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    mode: Optional[Literal['LatestVersion', 'AllVersionsAndDeletes']] = None,
    feed_range: Optional[dict[str, Any]] = None,
    continuation: Optional[str] = None,
    partition_key_range_id: Optional[str] = None,
    is_start_from_beginning: Optional[bool] = None,
    session_token: Optional[str] = None,
    session_capturing_disabled: Optional[bool] = None,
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

In both v4 and vNext, `upsert_item(order)` creates the order if no item has the
same ID and partition key. Otherwise, it replaces the **whole order**: properties
omitted from `order` are removed.

An ETag condition protects an existing order from being overwritten with a stale
version. It doesn't stop `upsert_item` from recreating a deleted order. If the
order must still exist, use `replace_item` with the saved ETag and
`MatchConditions.IfNotModified`.

vNext can retry this call after a lost response. Without an ETag, the retry can
affect another app's change. See [lost write responses](#lost-write-response).

| What changed from v4 | What to do |
|---|---|
| **An `If-Match` header in `initial_headers` is now checked.** v4 ignored it and saved the order anyway. If the order has changed since it was read, vNext raises `CosmosAccessConditionFailedError` (412). | Pass `etag=order["_etag"]` and `match_condition=MatchConditions.IfNotModified`, which both versions check. |
| **`If-None-Match` conditions raise `TypeError`.** v4 ignored them and saved the order anyway. This applies to an `If-None-Match` header, `MatchConditions.IfModified` and `MatchConditions.IfMissing`. | To create an order only if it doesn't exist, use `create_item`. To update only the version the customer app read, use `replace_item` with the saved ETag and `MatchConditions.IfNotModified`. |
| **`partition_key` is now accepted.** v4 raised `TypeError`. If the supplied partition key doesn't match the item body, the call fails with HTTP 400. | Omit it to use the key from the body, or pass a matching key. |

**Sync signature** (on the async client, await the call with the same arguments)

```python
def upsert_item(
    self,
    body: Mapping[str, Any],
    *,
    session_token: Optional[str] = None,
    session_capturing_disabled: Optional[bool] = None,
    initial_headers: Optional[dict[str, str]] = None,
    etag: Optional[str] = None,
    match_condition: Optional[MatchConditions] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    no_response: Optional[bool] = None,
    throughput_bucket: Optional[int] = None,
    partition_key: PartitionKeyType = ...,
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

A customer submits a draft order. The customer app needs to change the order's
status from `"draft"` to `"submitted"` and keep the delivery address and the
items in the order.

`replace_item()` replaces **the entire item**. `item` identifies the order to
replace. `body` is the complete order to save. If you leave the delivery address
out of `body`, Cosmos DB removes it from the order. To change only selected
properties without sending the whole order, use
[`patch_item()`](#containerproxypatch_item) instead.

In this example, the `orders` container is partitioned by `/customerId`. The app
reads `order-42` for `customer-17`, changes its status and sends the complete
order back:

```python
from azure.core import MatchConditions

order = orders.read_item(item="order-42", partition_key="customer-17")
if order["status"] == "draft":
    order["status"] = "submitted"
    result = orders.replace_item(
        item=order["id"],
        body=order,
        etag=order["_etag"],
        match_condition=MatchConditions.IfNotModified,
        no_response=False,
    )
    print(result["status"])
```

Unlike `read_item()`, `replace_item()` doesn't require a separate `partition_key`
argument. In this example, it gets the value `"customer-17"` from
`body["customerId"]`.

Suppose the customer changes the delivery address after the app reads the draft.
The app's copy still contains the old address. Without a version check,
replacing the order would put the old address back.

The order's `_etag` identifies the version the app read.
`MatchConditions.IfNotModified` tells Cosmos DB to save the replacement only if
that version is still current. `no_response=False` asks Cosmos DB to return the
saved order so the app can read its status.

- **412 — Precondition Failed** (`CosmosAccessConditionFailedError`): The stored
  order's ETag no longer matches. Read the order again. If it's still a draft,
  apply the status change to the latest copy so you keep the new address.
- **404 — Not Found** (`CosmosResourceNotFoundError`): Cosmos DB couldn't find
  the order at the specified ID and partition key. Check both values.
  `replace_item()` never creates a missing order.

| If your app… | Legacy Python v4 | vNext (v5 preview) | What to do |
|---|---|---|---|
| Reads the saved order from the result | Returned the saved order by default. | Returns an empty `CosmosDict` by default. Response headers are still available. | Pass `no_response=False` as shown above. To return saved items by default for item writes that support it, set `no_response_on_write=False` on `CosmosClient`. |
| Passes `partition_key` separately | Raised `TypeError`. The partition key came from `body`. | Accepts `partition_key`. If omitted, vNext still takes it from `body`. | Omit it for code that works in both versions. If you pass it, use the same value as in `body`. It doesn't move the order to another partition. |
| Passes `item={"id": "order-42"}` | Raised `KeyError` because the dictionary lacked `_self`, the item's address in Cosmos DB. | Uses `id` when `_self` is absent. | For code that works in both versions, pass `item=order["id"]`. Keep the customer ID in `body`. |
| Sets `If-Match` in `initial_headers` or uses an `If-None-Match` condition | Neither prevented the replacement. | Checks `If-Match` and raises 412 for a stale ETag. Rejects `If-None-Match`, `MatchConditions.IfModified` and `MatchConditions.IfMissing` with `TypeError`. | To replace only the version you read, use `etag` with `MatchConditions.IfNotModified`, as shown above. |

<a id="recreated-order"></a>

**If an order is deleted and recreated:** Both versions use `_self` when you
pass the full dictionary returned by `read_item()` as `item`. The old `_self`
still points to the deleted order, so the replacement fails with 404. If you
pass the ID instead, it can select the new order under the same partition key.
The original ETag in the example prevents the app from overwriting that new
order: the replacement fails with 412.

**Sync signature** (on the async client, await the call with the same arguments)

```python
def replace_item(
    self,
    item: Union[str, Mapping[str, Any]],
    body: Mapping[str, Any],
    *,
    session_token: Optional[str] = None,
    session_capturing_disabled: Optional[bool] = None,
    initial_headers: Optional[dict[str, str]] = None,
    etag: Optional[str] = None,
    match_condition: Optional[MatchConditions] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    no_response: Optional[bool] = None,
    throughput_bucket: Optional[int] = None,
    partition_key: PartitionKeyType = ...,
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

A customer wants to discard a draft order. The `orders` container is partitioned
by `/customerId`, so two customers can each have an order named `order-42`.
To delete only the order for `customer-17`, pass both the order ID and the
customer ID:

```python
result = orders.delete_item(item="order-42", partition_key="customer-17")
```

This call deletes the order even if it's no longer a draft. If the customer
app should delete **only a draft**, read the order first and check its status.
Then use the order's `_etag`, a value Cosmos DB changes each time it updates
the order, to make sure the order hasn't changed since the read.

```python
from azure.core import MatchConditions

order = orders.read_item(item="order-42", partition_key="customer-17")
if order["status"] == "draft":
    result = orders.delete_item(
        item=order["id"],
        partition_key=order["customerId"],
        etag=order["_etag"],
        match_condition=MatchConditions.IfNotModified,
    )
```

Suppose the customer submits the order after the app reads it but before the
delete reaches Cosmos DB. The app already checked the draft status, but the
submitted order now has a different ETag. Cosmos DB rejects the delete and
keeps the submitted order.

- **412 — Precondition Failed** (`CosmosAccessConditionFailedError`): The ETag
  no longer matches. Read the order again and check whether it's still a draft
  before deciding to delete it.
- **404 — Not Found** (`CosmosResourceNotFoundError`): Cosmos DB couldn't find
  the order under that ID and partition key. Check both values. The order may
  already have been deleted.

Neither version returns the deleted order. If the app needs its contents,
keep the copy returned by `read_item()`.

| If your app… | Legacy Python v4 | vNext (v5 preview) | What to do |
|---|---|---|---|
| Checks the return value | Returned `None` on success. | Returns an empty `CosmosDict` on success. | Don't check `result is None` or `if result` for success. If the call returns without raising an exception, it succeeded. Use `result.get_response_headers()` to read the headers. |
| Passes `item={"id": "order-42"}` | Raised `KeyError` because the dictionary lacked `_self`, the item's address in Cosmos DB. | Uses `id` and the separately supplied `partition_key` when `_self` is absent. | For code that works in both versions, pass `item=order["id"]` and `partition_key=order["customerId"]`. Take both from the same order. |
| Passes `no_response` | Accepted it, but the delete never returned the order. | Raises `TypeError`, even for `False` or `None`. | Remove `no_response` from `delete_item()` calls. |
| Sets `If-Match` in `initial_headers` or uses an `If-None-Match` condition | Neither prevented the delete. | Checks `If-Match` and raises 412 if the ETag is stale. Rejects `If-None-Match`, `MatchConditions.IfModified` and `MatchConditions.IfMissing` with `TypeError`. | To delete only the version you read, use `etag` with `MatchConditions.IfNotModified`, as shown above. |

**Sync signature** (on the async client, await the call with the same arguments)

```python
def delete_item(
    self,
    item: Union[str, Mapping[str, Any]],
    partition_key: PartitionKeyType,
    *,
    session_token: Optional[str] = None,
    session_capturing_disabled: Optional[bool] = None,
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

To delete all orders for one customer from an `orders` container partitioned
by `/customerId`, pass the customer's ID:

```python
result = orders.delete_all_items_by_partition_key("customer-17")
```

Other customers' orders are unchanged. The account must have partition-key
deletion enabled. Otherwise, the service rejects the request with HTTP 400
(Bad Request).

Success means the service accepted the request. Once deletion starts, the affected
items normally stop appearing in reads and queries right away. Cosmos DB removes them
in the background. Until removal finishes, some aggregate queries that use the index,
such as `COUNT`, can still include them. The original request doesn't delete items
created after deletion starts. If the customer app loses the response, the
first request may already have succeeded. Repeating it can delete new orders.

`partition_key=None` selects only items whose partition key is JSON `null`.
It doesn't mean "all customers."

If the container uses `/customerId` and `/region`, pass both values in order.
For example, `["customer-17", "East"]` selects that customer's orders in `East`
only. In both v4 and vNext, `["customer-17"]` fails with HTTP 400 (Bad Request)
because the region is missing. It doesn't delete orders across all regions.

| If your app… | Legacy Python v4 | vNext (v5 preview) | What to do |
|---|---|---|---|
| Uses the return value | Returned `None` on success. | Returns an empty `CosmosDict` on success. | Use `result.get_response_headers()` to read the response headers. |
| Sets an ETag condition | Accepted `etag` with `MatchConditions.IfNotModified` but didn't check the item's version. | Raises `TypeError` before sending the delete. An ETag identifies one version of one item, not a whole partition. | To delete only the version you read, use [`delete_item`](#containerproxydelete_item) with `etag=order["_etag"]` and `match_condition=MatchConditions.IfNotModified`. |
| Passes partition headers or body settings | Used `partition_key` rather than the partition key or range supplied in `initial_headers`. Ignored `no_response`. Sent `content_type` even though the request had no body. | Raises `TypeError` before sending the delete. | Select the orders with `partition_key` alone. Remove partition key and range headers, `content_type` and `no_response`. There's no item body to send or return. |
| Passes `partition_key=[]` | Sent the empty list to the service. The request failed with `CosmosHttpResponseError` (400). | Raises `ValueError` before sending the delete. | Pass the full key. If the app catches `CosmosHttpResponseError` for an empty list, update it to handle `ValueError`. |

**Sync signature** (on the async client, await the call with the same arguments)

```python
def delete_all_items_by_partition_key(
    self,
    partition_key: PartitionKeyType,
    *,
    session_token: Optional[str] = None,
    session_capturing_disabled: Optional[bool] = None,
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
`filter_predicate="FROM c WHERE c.status = 'paid'"`. In both versions, if the
order doesn't match the filter, the call raises
`CosmosAccessConditionFailedError` (412) and changes nothing.

If the response is lost, the patch may already have succeeded. vNext can resend an
unfiltered `set` or `replace`. Without an ETag condition, that retry can change an
order from Shipped back to Paid. When the outcome is unknown, vNext doesn't resend a
server-side patch that has a filter or includes an operation such as `incr`. The call
can raise an error even though the patch succeeded. Repeating an increment can then
add twice. See [lost write responses](#lost-write-response).

| What changed from v4 | What to do |
|---|---|
| **An increment can fail with HTTP 412 even if the customer app didn't supply an ETag.** In v4, Cosmos DB applied the increment directly. By default, for an unfiltered increment, vNext reads the order, changes the quantity and replaces the order only if it hasn't changed since the read. If other writes keep getting in first, vNext stops retrying and raises 412. | After a 412, read the order and retry only if the change is still needed. If many apps update the same order, consider `patch_strategy="ServerSide"`. It doesn't use tracking IDs, so don't repeat the increment if its result is unknown. |
| **A client-side patch can cost more request units and add `_azsdkPatchTracking` to the stored item.** The client reads the item before saving it. If repeating the patch could change the result, or if you supply `patch_tracking_id`, it also stores the ID in this field to recognize a retry. v4 did neither. | Keep this field unchanged when replacing the item with `replace_item` or `upsert_item`. |
| **Some increments that v4 accepted fail with HTTP 400 on the client.** Examples are adding `1` to `5.5`, to a missing field, or to `9223372036854775807`. | Use `patch_strategy="ServerSide"` for v4 behavior. These examples give `6.5`, a new field set to `1`, and `9.223372036854776e+18`. Very large numbers can lose precision. |
| **`patch_item` raises `TypeError` if you pass `content_type` (even `None`) or set `Content-Type` in `initial_headers`.** v4 sent a nonempty `content_type` value but ignored the header in `initial_headers`. | Remove the option or header. Keep `patch_operations` unchanged. The client builds the request body and sets the header. |
| **`patch_operations` must be a nonempty list of dictionaries.** v4 treated an empty list as a successful call that changed nothing, and accepted a tuple. vNext raises `ValueError` for an empty list and `TypeError` for a tuple. | If there are no changes, skip the call. Otherwise pass a list such as `[{"op": "set", "path": "/status", "value": "shipped"}]`. |
| **An `If-Match` header in `initial_headers` is now checked.** v4 ignored it. vNext raises `CosmosAccessConditionFailedError` (412) if the ETag is stale. | Pass `etag=order["_etag"]` and `match_condition=MatchConditions.IfNotModified`, which both versions check. |
| **`If-None-Match` conditions raise `TypeError`.** v4 ignored them and patched the order anyway. This applies to an `If-None-Match` header, `MatchConditions.IfModified` and `MatchConditions.IfMissing`. | To patch only the version that was read, use `MatchConditions.IfNotModified` with the order's ETag. |
| **A dictionary with only an `id` is now accepted as `item`.** v4 raised `KeyError`. If the dictionary has no `_self`, vNext uses its `id` and the separate `partition_key`. A wrong key can change another customer's order with the same ID. | Pass the correct `partition_key`. To patch only the version the customer app read, pass `etag=order["_etag"]` and `match_condition=MatchConditions.IfNotModified`. |

**Choosing where the patch runs**

A server-side patch is applied by Cosmos DB, as in v4. For a client-side patch,
the client reads the item, applies the changes, and replaces the item only if it
hasn't changed.

| `patch_strategy` | Without a filter | With a filter |
|---|---|---|
| Omitted | Same as `"Auto"` | Server-side |
| `"Auto"` | Server-side if there are at most 10 operations and all are safe to repeat. Otherwise, client-side. | Server-side under the same conditions. Otherwise, the call fails with HTTP 400, because a client-side patch can't check a filter. |
| `"ServerSide"` | Server-side, with at most 10 operations | Server-side, with at most 10 operations |
| `"ClientSide"` | Client-side | Raises `ValueError` before a request is sent. |

For example, a filtered increment works if you omit `patch_strategy`, but fails
with explicit `"Auto"`. An empty filter, `filter_predicate=""`, counts as no filter.
Don't remove a filter just to use more than 10 operations: that also removes the
condition protecting the update.

vNext treats `set` and `replace` as safe to repeat, because applying the same value
twice gives the same result if nothing else changes in between. That doesn't protect
another app's update. vNext treats `add`, `remove`, `move` and `incr` as unsafe to
repeat. The same applies to a `set` whose path ends in `/-` (an array append), and to
a patch that changes both a parent and a child path, such as `/address` and
`/address/city`.

<a id="patch-tracking-id"></a>

**Using a tracking ID**

If the customer app may repeat a client-side patch, create and save a UUID before the
first call. Pass it as `patch_tracking_id`, and reuse it only for the same change. It
works only while the item still has the tracking entry. Supplying an ID doesn't force
a client-side patch, and server-side patches ignore it. See
[retry a write without applying the same change twice](migration-guide.md#retry-a-write-without-applying-the-same-change-twice).

`result.patch_tracking_id` holds the ID used for the change, or `None` if there
wasn't one. It's a property of the result, not a field in the item, and is
available even with `no_response=True`.

If you exclude the write region, even the first attempt with your own ID can
fail with `ServiceResponseError`. A read from another region might not show a
recent write, so a missing ID there doesn't prove the change wasn't saved.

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
    session_capturing_disabled: Optional[bool] = None,
    etag: Optional[str] = None,
    match_condition: Optional[MatchConditions] = None,
    priority: Optional[Literal['High', 'Low']] = None,
    no_response: Optional[bool] = None,
    throughput_bucket: Optional[int] = None,
    if_match: Optional[str] = None,
    access_condition: Optional[Mapping[str, str]] = None,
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

When a customer pays, the checkout app needs to mark `order-42`
as `Paid` and create `receipt-42`. If the app makes two separate calls, it
could save the payment status and then fail to create the receipt.

`execute_item_batch()` lets the app make both changes in one **transaction**.
Cosmos DB runs the operations in the order the app lists them. If either
operation fails, Cosmos DB saves neither change. This works the same way in
v4 and vNext.

A batch can contain 1 to 100 operations. All items must be in the same
container and have the same full partition key value. The `orders`
container uses `/customerId` as its partition key. The order and receipt
both belong to `customer-17`, so they can go in the same batch. An order
for `customer-88` can't go in that batch. If the partition key has several
parts, all of them must match.

#### Mark the order as paid and create the receipt

Checkout first reads the order. The returned item has an `_etag`, a value
that identifies the version checkout just read. If another app changes the
order before checkout saves it, checkout shouldn't overwrite the newer version.

```python
customer_id = "customer-17"
order = orders.read_item("order-42", partition_key=customer_id)
paid_order = {**order, "status": "Paid"}
receipt = {
    "id": "receipt-42",
    "customerId": customer_id,
    "orderId": order["id"],
}

results = orders.execute_item_batch(
    batch_operations=[
        ("replace", (order["id"], paid_order), {"if_match_etag": order["_etag"]}),
        ("create", (receipt,)),
    ],
    partition_key=customer_id,
    no_response=False,
)
```

The initial `read_item()` is separate. Only the two entries in
`batch_operations` run together. Each entry contains an operation name,
its arguments and, optionally, settings for that entry.

1. `replace` takes the order ID and the complete updated order. `if_match_etag`
   tells Cosmos DB to replace the order only if its version still matches
   the one checkout read.
2. `create` takes the receipt. The comma in `(receipt,)` makes it a tuple
   with one argument. If `receipt-42` already exists for this customer,
   `create` fails instead of overwriting it.

Only `replace`, `upsert` and `delete` accept `if_match_etag`. No entry
accepts `if_none_match_etag`. Use `create` when the item must not already
exist and `replace` when it must already exist.

`no_response=False` asks Cosmos DB to return the saved items. It doesn't
change what gets saved. On the async client, use `await` for both calls.

#### How do I read the results?

On success, `execute_item_batch()` returns a `CosmosList` with one result
per entry, in the same order as the request.

```python
print(results[0]["statusCode"])              # 200: order replaced
print(results[1]["statusCode"])              # 201: receipt created
print(results[0]["resourceBody"]["status"])  # Paid
```

`resourceBody` contains the item when the service returns one. A `delete`
has no item to return. `requestCharge` is the cost of that entry in request
units (RU). In vNext, `results.diagnostics.request_charge` gives the known
cost of the whole call, including retries. Don't add the individual charges
to that total.

#### What happens if an entry fails?

The call raises `CosmosBatchOperationError`. Its `error_index` identifies
the entry that caused the failure, counting from zero. `operation_responses`
contains a status code for each entry, in request order.

| Status codes for `[order, receipt]` | `error_index` | What happened |
|---|---:|---|
| `[412, 424]` | `0` | **412 - Precondition failed.** The order's ETag no longer matched the version checkout read. Cosmos DB left the newer order alone and didn't create the receipt. |
| `[424, 409]` | `1` | **409 - Conflict.** A receipt with that ID already existed for this customer. Cosmos DB undid the order change and kept the existing receipt. |

**424 - Failed dependency** means that entry didn't take effect because
another entry failed. For example, `[424, 409]` means the receipt caused
the failure, not that something was wrong with the order.

If Cosmos DB rejects the whole request, there's no failed entry to identify.
For example, an empty batch raises `CosmosHttpResponseError` with
**400 - Bad request**.

#### What changes when I move from v4 to vNext?

| If your app... | Legacy Python v4 | vNext (v5 preview) | What to do |
|---|---|---|---|
| Needs the item returned by a batch operation | Returned item bodies by default for reads and writes, except deletes. | One response setting applies to the whole batch. By default, even a batch containing only `read` can return `200` without `resourceBody`. | Pass `no_response=False` for the whole batch, as in the example. To make this the default for batches and item writes, set `no_response_on_write=False` on `CosmosClient`. |
| Changes part of an item with `patch` | Supported `patch` inside a batch. | A `patch` entry raises `ValueError` before any entry runs. | If the changes must stay together, read the item, make the changes in the app and use `replace` with its ETag. Use `patch_item()` separately only if the patch can succeed or fail independently. |
| Uses an ID containing `/`, `\`, `?`, `#`, a tab, a line feed or a carriage return, or an ID equal to `.` or `..` | Could save items with these IDs in a batch. | Rejects the batch with `CosmosHttpResponseError` (`400`). IDs such as `...` and `a.b` still work. | Choose different IDs for new items. For an existing item, query for the full item and pass it with its partition key to `read_item()`, `patch_item()` or `delete_item()`. A dictionary containing only `id` isn't enough. These calls run separately from the batch. |
| Passes unsupported conditions, invalid ETags or malformed entries | Some invalid inputs were silently ignored or produced unexpected results. For example, a write could succeed without the requested version check. | Validates entries before sending the batch. Unsupported options and non-string ETags raise `TypeError`. Blank ETags, unknown operation names and incorrect argument counts raise `ValueError`. | Remove unsupported options and correct invalid entries. Put `if_match_etag` on each `replace`, `upsert` or `delete` that needs a version check, not on the whole batch. |

**Sync signature** (on the async client, await the call with the same arguments)

```python
def execute_item_batch(
    self,
    batch_operations: Sequence[Union[Tuple[str, Tuple[Any, ...]], Tuple[str, Tuple[Any, ...], dict[str, Any]]]],
    partition_key: PartitionKeyType,
    *,
    no_response: Optional[bool] = None,
    session_token: Optional[str] = None,
    session_capturing_disabled: Optional[bool] = None,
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

## Throughput management

Capacity is measured in request units per second (RU/s). A database can have
capacity that all its containers share, and a container can have its own. The
calls below work the same way on `DatabaseProxy` and `ContainerProxy`; on the
async client, `await` them. One `timeout` covers all requests needed to read
the throughput or submit the change.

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

| Scenario | v4 behavior | vNext behavior |
|---|---|---|
| The app reads database or container throughput. | The declared return type was `ThroughputProperties`. | The return type is `Optional[ThroughputProperties]`. Check for `None` before reading capacity or response headers. |
| An existing database has no shared throughput. | Raised `AttributeError` instead of reporting that no throughput was set. | `database.get_throughput()` returns `None`. A missing database still raises `CosmosResourceNotFoundError` (404). |
| An existing container uses shared database throughput. | Raised `AttributeError` instead of reporting that no throughput was set. | `container.get_throughput()` returns `None`. Read shared throughput with `database.get_throughput()`. A missing container still raises `CosmosResourceNotFoundError` (404). |
| The app needs the request charge for the read. | The response hook received the headers. | `response_hook` raises `TypeError`, even when set to `None`. To track the cost even when `get_throughput()` returns `None`, set `diagnostics_handler` on `CosmosClient` and read `details.request_charge`. The charge includes all reads made by that call. |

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

v4 exposed `replace_throughput()`. vNext replaces it with
`begin_replace_throughput()`.

The service can accept a change before it finishes applying it. The method
returns a poller, an object that checks the setting until the service confirms
the change:

```python
poller = await orders.begin_replace_throughput(1000)
throughput = await poller.result()
```

- To check progress without waiting, call `done()` or `status()`. `done()`
  returns `True` when polling ends. `status()` returns `InProgress`, `Succeeded`
  or `Failed`.
- **`Failed` means the client couldn't confirm the change.** The service may
  already have applied it. Check `get_throughput()` before submitting another
  change.
- To run a function when polling ends, including after a failure, call
  `add_done_callback()`.
- To continue after a restart, save `poller.continuation_token()` and pass it to
  `begin_replace_throughput(continuation_token=token)`. This doesn't submit the
  change again.
- If another app changes the throughput before you resume, `poller.result()` can
  raise `AzureError` because the current throughput differs from what you
  requested. Call `get_throughput()`. If it returns settings,
  `is_replace_pending` is `False`, and the throughput meets your app's needs,
  discard the saved token and continue. If a change is still pending or the read
  fails, keep the token and check again later.

**If your app stops waiting, the change continues.** Status checks can also
continue and use request units. `wait(timeout=...)` can return while the change
is still pending. `result(timeout=...)` raises `CosmosClientTimeoutError` if its
own wait expires. Calling `result()` after `wait()` starts a new wait. Neither
cancels the change, and both raise an error if polling fails.

On the async client, await `wait()` and `result()`, but not `status()` or
`done()`.

`database.begin_replace_throughput(...)` changes shared database capacity.
`container.begin_replace_throughput(...)` changes capacity dedicated to that
container. The call changes an **existing setting in its current mode**: pass
an integer such as `1000` for manual RU/s, or
`ThroughputProperties(auto_scale_max_throughput=5000)` for an autoscale
maximum. It does not create capacity or switch modes.

| Scenario | v4 behavior | vNext behavior |
|---|---|---|
| Change throughput | `replace_throughput()` | `begin_replace_throughput()` returns a `ThroughputPoller` on the sync client or an `AsyncThroughputPoller` on the async client. |
| The app changes an autoscale maximum and reads the result. | After setting 5,000 RU/s, `result.auto_scale_max_throughput` was `None`; a separate `get_throughput()` returned a maximum of `5000`. | Once confirmed, the result reports `auto_scale_max_throughput == 5000` and `offer_throughput is None`. |
| The resource uses manual throughput. The app requests autoscale or supplies both settings. | Raised `KeyError: 'offerAutopilotSettings'`. | Raises `ValueError`. Set only `offer_throughput`. |
| The resource uses autoscale. The app requests manual throughput. | Reported success without changing capacity. | Raises `ValueError`. Set `auto_scale_max_throughput` instead. |
| The resource uses autoscale. The app supplies both settings. | Applied the new autoscale maximum and kept the resource in autoscale mode. | Raises `ValueError`. Omit `offer_throughput`. |
| The app passes an empty `ThroughputProperties()` or only `auto_scale_increment_percent`. | Reported success without changing capacity in either mode. | Raises `ValueError`. Supply a manual value or an autoscale maximum. Include `auto_scale_max_throughput` when setting a percentage. |
| The resource has no throughput setting of its own. | Raised `AttributeError`. | Both methods raise `CosmosResourceNotFoundError` (404, sub-status 20301). If the container shares database throughput, use `database.begin_replace_throughput()`. |
| The app needs the response headers. | A response hook could inspect or change the returned record. | `response_hook` raises `TypeError`. The poller adds the charges for the lookups, the replacement and any status checks. If any of those responses lacks a charge, `result.get_response_headers()` omits `x-ms-request-charge` and `result.diagnostics.request_charge` is `None`. |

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
of the container that a worker can read. On the sync client, use
`list(orders.read_feed_ranges())`. On the async client, use `async for`, not
`await orders.read_feed_ranges()`.

| Scenario | v4 behavior | vNext behavior |
|---|---|---|
| The container does not exist. | Sync raised `CosmosResourceNotFoundError` (404) on the call. Async returned an iterator and raised 404 when iteration began. | Both clients defer discovery until iteration. Catch lookup errors around `list(...)` or `async for`; obtaining the iterator does not establish that the container exists. |
| The app passes `force_refresh="true"` or `force_refresh=1`. | Neither value requested a refresh. v4 accepted both, but only the boolean `True` meant "refresh." | Both clients raise `TypeError` on the call. Pass `True` explicitly so a configuration mistake cannot silently turn a requested refresh into a cached lookup. |
| The app misspells a keyword. | With no cached ranges, the mistake raised `TypeError` during iteration. With cached ranges, the same call could succeed and ignore the keyword. | An unknown keyword raises `TypeError` on the call, whether or not the cache is populated. A warm cache no longer hides the mistake. |
| A forced refresh fails transiently, but the client has previously discovered ranges. | v4 surfaced the refresh error. | vNext can return the previously known ranges so workers can continue. `force_refresh=True` requests a refresh; success does not prove that the ranges are fresh. |
| The app calls `by_page()` again on the same result. | v4 looked up the ranges again; that lookup could use the client cache. | One result represents one discovery. Reading it again returns copies of the original ranges. To request an updated set for the next scan, make a new `read_feed_ranges(force_refresh=True)` call. |
| The app passes a continuation token to `by_page(token)`. | v4 ignored the token and returned all ranges from the beginning. | Raises `ValueError` when iteration begins, even for `""`. Range discovery returns one page and issues no continuation token. Rejecting the token prevents your app from mistaking the full list for the remaining ranges. Use `by_page()` without a token. |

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

A token you pass replaces the client's saved token for that read, even if yours
is older. With Session consistency, suppose the client has saved `0:-1#15` and
you pass `0:-1#3` to `read_item`. The read sends `0:-1#3`, so it can succeed
and return an older version of the order. Pass a token only when you need
progress from another client.

With `read_consistency_strategy="Eventual"`, `read_item` sends neither token.

**"Latest" means latest among the observations supplied.** The call sends no
request, does not update the reader's session automatically, and cannot discover
newer writes. Both versions use only observations that overlap the target.

The tokens you supply can cover only part of the target. For example, if you
pass a token for `customer-17` and ask for the whole container, the call
succeeds. The result doesn't guarantee that a later read includes other
customers' recent writes. If none of the tokens overlap the target, the call
raises `ValueError`.

Pass feed ranges and tokens exactly as the client returned them. These results changed:

| What you pass | v4 | vNext |
|---|---|---|
| Simple tokens for the same partition, such as `0:9` and `0:10` | `AttributeError` | Returns the later one, `0:10`. |
| A simple token and a vector token for the same partition | `AttributeError` or `ValueError`, depending on their order | Returns the vector token. |
| Two tokens for the same partition and version that list different regions | `CosmosHttpResponseError` (500) | `ValueError` |

A malformed token also raises `ValueError` if its range overlaps the target.

**Async signature** (the sync method takes the same arguments)

```python
async def get_latest_session_token(
    self,
    feed_ranges_to_session_tokens: list[Tuple[dict[str, Any], str]],
    target_feed_range: dict[str, Any],
) -> str:
    ...
```

<a id="containerproxyfeed_range_from_partition_key"></a>

### `ContainerProxy.feed_range_from_partition_key`

For an `orders` container partitioned by `/customerId`,
`orders.feed_range_from_partition_key("customer-17")` returns a feed range, not
the customer's orders. Pass that dictionary unchanged to `query_items(feed_range=...)`.
Deriving the range can require a lookup of the container's partition-key definition,
but it does not read any items. The result is a `CosmosDict`.

**Sync signature** (on the async client, await the call with the same arguments)

```python
def feed_range_from_partition_key(
    self,
    partition_key: PartitionKeyType,
) -> CosmosDict:
    ...
```

| Scenario | v4 behavior | vNext behavior |
|---|---|---|
| An app derives a range from a numeric key on a container using partition-key `version=1`. | A query could miss an order with `-42` but find it with `-42.0`. | Both values now produce the same range, as they already did on `version=2` containers. |
| A container is partitioned by customer and region, and the app wants all regions for one customer. | `"customer-17"` and `["customer-17"]` produced different range dictionaries, but both selected all regions for that customer. | Both forms now produce the same prefix range. Use `["customer-17"]` to make the intended scope clear, or `["customer-17", "west"]` to select only the west region. |
| The container is partitioned by `/customerId` alone, but the app passes `["customer-17", "west"]`. | Returned a range that could miss the customer's orders. Hierarchical containers already rejected extra values. | Raises `ValueError` when the number of values exceeds the number of partition-key paths. Pass `"customer-17"` instead. |
| The app passes a nonempty dictionary such as `{"customerId": "customer-17"}` instead of the partition-key value. | Version 2 and hierarchical containers accepted the dictionary and returned a range that could miss the customer's orders. Version 1 containers already raised `TypeError`. | Raises `TypeError` on all containers. Pass `"customer-17"` instead. An empty dictionary `{}` still represents a missing partition-key field, but prefer `NonePartitionKeyValue`. |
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

Pass ranges exactly as the client returned them. Store worker names or labels
separately, not inside the range.

v4 could return `True` or `False` for an invalid range, so an app could assign
work incorrectly. vNext raises `ValueError` if a range has extra or missing
fields, or doesn't describe a valid range. It raises `TypeError` if a value has
the wrong type.

**Async signature** (the sync method takes the same arguments)

```python
async def is_feed_range_subset(
    self,
    parent_feed_range: dict[str, Any],
    child_feed_range: dict[str, Any],
) -> bool:
    ...
```

<a id="apis-not-available-in-vnext"></a>

## APIs not available in vNext

These v4 APIs are not available in vNext. Each entry says what the customer app should do instead.

<a id="containerproxyread_all_items"></a>

### `ContainerProxy.read_all_items`

`read_all_items()` was removed from the sync and async clients. To read every
item, use `container.query_items("SELECT * FROM c")`. If you used
`read_all_items(max_item_count=10)`, pass `max_item_count=10` to `query_items`;
it sets the page size, not the total number of items returned.

A saved v4 `read_all_items` continuation token cannot resume this query. Start the query from
the beginning and save its own continuation token after processing each page.

<a id="containerproxysemantic_rerank"></a>

### `ContainerProxy.semantic_rerank()`

In v4, `semantic_rerank()` sent the documents you supplied to a separate
service. It didn't read or rank documents in Cosmos DB.

Neither client provides this method in vNext. Semantic reranking is planned for
a separate Azure Data AI SDK. Until then, keep the Cosmos DB query and send its
results to a reranking service. Set the timeout there instead of
`ConnectionPolicy.InferenceRequestTimeout`.

<a id="create-if-not-exists"></a>
<a id="cosmosclientcreate_database_if_not_exists"></a>
<a id="databaseproxycreate_container_if_not_exists"></a>

### `create_database_if_not_exists()` and `create_container_if_not_exists()`

**Removed from both the sync and async clients.** In v4, these methods let
an app create a database or container if it didn't already exist, or return
the existing one.

Azure Cosmos DB doesn't provide a single REST operation that guarantees
this behavior. The client has to combine separate read and create requests.
This approach isn't reliable across regions.

For example, suppose two instances of an app start at the same time:

1. Both check whether the `orders` container exists. Neither finds it.
2. The first instance creates the container.
3. The second instance tries to create it and receives HTTP 409 (Conflict).
4. The second instance reads the container again. If the creation hasn't yet
   reached the region serving that read, the service can return HTTP 404
   (Not Found).

The container exists, but the second instance can't reliably retrieve it.
vNext removes these methods until the service provides a reliable way to
support them.

**What to use instead**

Create databases and containers as part of your deployment. Once they exist,
your app can access them without sending a create request:

```python
database = client.get_database_client("sales")
orders = database.get_container_client("orders")
```

Neither call contacts the service. Call `read()` if you need to check
whether the resource exists or inspect its settings.

If your app needs to create a resource at runtime, use `create_database()`
or `create_container()`. An existing resource causes `CosmosResourceExistsError`
(HTTP 409). In a multi-region account, a subsequent read might not immediately
see the resource. See [Create a database or container](migration-guide.md#create-a-database-or-container).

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

<a id="script-management-apis-not-available-in-vnext"></a>

### `ContainerProxy.scripts`

Both clients raise `AttributeError` when the app accesses `container.scripts`.
Apps that manage scripts or run stored procedures need to stay on v4.
Queries can still call existing user-defined functions. See the
[removed script methods](#removed-script-methods).

<a id="triggers"></a>

Item operations raise `TypeError` if the app passes `pre_trigger_include` or
`post_trigger_include`, even as `None`, or supplies trigger headers through
`initial_headers`. If a trigger added `createdAt` to each order, the app must
now set that field itself.

<a id="containerproxyis_system_key"></a>

### `ContainerProxy.is_system_key`

In v4, `container.is_system_key` answered one question: does this container's
definition say `"systemKey": true`? It returned `True` or `False`.
On the async client it had to be awaited: `await container.is_system_key`.

| What changed | What to do |
|---|---|
| Accessing `container.is_system_key` raises `AttributeError` on both clients without sending a request. | To check whether a container has a system-defined partition key, use `container.read()["partitionKey"].get("systemKey", False)` on the sync client or `(await container.read())["partitionKey"].get("systemKey", False)` on the async client. Reading the flag does not migrate the container or make it supported in vNext. See [older containers](#partitionless-containers) |

### User and permission APIs not available in vNext

In v4, the customer app could give a store manager read access to the `orders`
container and nothing else. The customer app created a Cosmos user `store-7`
with `create_user`, gave it a read permission on `orders` with
`create_permission`, and handed the manager the permission's resource token.
The manager's app then signed in with that token instead of the account key.

vNext doesn't support this. Sign in with an account key or a Microsoft Entra
credential. To give each person or service limited access, give each one a
Microsoft Entra identity and grant it access in Azure; the client doesn't manage
that access. Users and permissions that v4 created stay in the account, but
vNext can't read, change or delete them. For signing in with a resource token,
see [`CosmosClient` construction](#cosmosclient-construction).

| What changed | Why |
|---|---|
| Both clients raise `AttributeError` when the app looks up a [removed user or permission method](#removed-methods). The error explains why. | vNext doesn't support Cosmos DB users and permissions. |
| `UserProxy`, `Permission` and `PermissionMode` are gone. Importing them from `azure.cosmos`, `UserProxy` from `azure.cosmos.aio`, or `PermissionMode` from `azure.cosmos.documents` raises `ImportError` | With no users or permissions, these types have nothing to describe |
| `read_item` and `query_items` reject `resource_token_expiry_seconds` with `TypeError`. v4 accepted the option and sent it to the service | In v4, creating or reading a permission could set how long the returned resource token lasted. vNext has no permission APIs |

### Conflicts

<a id="containerproxylist_conflicts"></a>
<a id="containerproxyquery_conflicts"></a>
<a id="containerproxyget_conflict"></a>
<a id="containerproxydelete_conflict"></a>

The conflict APIs aren't available in vNext. You can still set the conflict
policy with `create_container(..., conflict_resolution_policy=...)`.

<a id="removed-methods"></a>

## Appendix: Removed user, permission and script methods

### Users and permissions

| API group | Methods removed from both clients |
|---|---|
| Cosmos database users (`DatabaseProxy`) | <a id="databaseproxylist_users"></a>`list_users`, <a id="databaseproxyquery_users"></a>`query_users`, <a id="databaseproxyget_user_client"></a>`get_user_client`, <a id="databaseproxycreate_user"></a>`create_user`, <a id="databaseproxyupsert_user"></a>`upsert_user`, <a id="databaseproxyreplace_user"></a>`replace_user`, <a id="databaseproxydelete_user"></a>`delete_user` |
| Cosmos database users (`UserProxy`) | <a id="userproxyread"></a>`read` |
| Cosmos resource permissions (`UserProxy`) | <a id="userproxylist_permissions"></a>`list_permissions`, <a id="userproxyquery_permissions"></a>`query_permissions`, <a id="userproxyget_permission"></a>`get_permission`, <a id="userproxycreate_permission"></a>`create_permission`, <a id="userproxyupsert_permission"></a>`upsert_permission`, <a id="userproxyreplace_permission"></a>`replace_permission`, <a id="userproxydelete_permission"></a>`delete_permission` |

### Removed script methods

`ScriptsProxy`, `TriggerType` and `TriggerOperation` are no longer exported.

| API group | Methods removed from both clients |
|---|---|
| Stored procedures (`ScriptsProxy`) | <a id="scriptsproxylist_stored_procedures"></a>`list_stored_procedures`, <a id="scriptsproxyquery_stored_procedures"></a>`query_stored_procedures`, <a id="scriptsproxyget_stored_procedure"></a>`get_stored_procedure`, <a id="scriptsproxycreate_stored_procedure"></a>`create_stored_procedure`, <a id="scriptsproxyreplace_stored_procedure"></a>`replace_stored_procedure`, <a id="scriptsproxydelete_stored_procedure"></a>`delete_stored_procedure`, <a id="scriptsproxyexecute_stored_procedure"></a>`execute_stored_procedure` |
| Triggers (`ScriptsProxy`) | <a id="scriptsproxylist_triggers"></a>`list_triggers`, <a id="scriptsproxyquery_triggers"></a>`query_triggers`, <a id="scriptsproxyget_trigger"></a>`get_trigger`, <a id="scriptsproxycreate_trigger"></a>`create_trigger`, <a id="scriptsproxyreplace_trigger"></a>`replace_trigger`, <a id="scriptsproxydelete_trigger"></a>`delete_trigger` |
| User-defined functions (`ScriptsProxy`) | <a id="scriptsproxylist_user_defined_functions"></a>`list_user_defined_functions`, <a id="scriptsproxyquery_user_defined_functions"></a>`query_user_defined_functions`, <a id="scriptsproxyget_user_defined_function"></a>`get_user_defined_function`, <a id="scriptsproxycreate_user_defined_function"></a>`create_user_defined_function`, <a id="scriptsproxyreplace_user_defined_function"></a>`replace_user_defined_function`, <a id="scriptsproxydelete_user_defined_function"></a>`delete_user_defined_function` |
