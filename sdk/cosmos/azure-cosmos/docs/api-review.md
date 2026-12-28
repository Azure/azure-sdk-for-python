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
| `connection_timeout` and `read_timeout`. On the client, also `request_timeout`, `ConnectionPolicy.DBAConnectionTimeout` and `ConnectionPolicy.RequestTimeout`, even set to its default value | Nothing replaces v4's `read_timeout` for waiting for response data. On the runtime's [`ConnectionPoolOptions`](#cosmos-runtime), use `connection_timeout` to limit how long it takes to open a connection, `data_http_request_timeout` for one data request attempt, or `metadata_http_request_timeout` for one metadata request attempt. Use [`timeout`](#timeout-settings-are-explicit-about-their-scope) for the call or page fetch, including retries and waits. |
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
| `availability_strategy` | Accepting the option does not guarantee a second request. See [which reads qualify](#hedging-uses-one-threshold-not-progressive-threshold-steps) |
| `no_response` | Controls whether an item write or transactional batch requests write bodies. The call setting overrides the client setting. |
| `populate_query_metrics` | Only `query_items` returns [query metrics](#query-metrics). |
| `session_token` | Only item calls use a session token. |
| `session_capturing_disabled` | New in vNext. `True` stops the client from saving session tokens and sending saved ones. The call setting overrides the client setting. |
| `max_item_count` | Sets the requested page size, not the total number of results. [`read_items()`](#containerproxyread_items) fetches all pages and returns one list. |

In v4, create, upsert, and replace returned the saved item by default. In vNext
they return an empty `CosmosDict` unless you request the item. For example,
use `container.create_item(order, no_response=False)` if you need the saved
order. If you only need its ETag, leave the body off and use
`result.get_response_headers()["etag"]`. To keep v4 behavior across calls,
set `no_response_on_write=False` on the client. Patch still returns the
updated item by default; `no_response=True` skips it.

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
it took and how many documents it read. It doesn't break down the cost. For
the cost in request units, read `x-ms-request-charge` from the response headers.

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
| On the client or an individual call, `timeout=0` and positive values below one second give the operation one second. Negative values raise `ValueError`. | The minimum applies when the call starts. If only half a second remains before a retry, the retry does not get a fresh second. |
| `timeout=True` or `timeout=False` raises `TypeError`. v4 accepted `True`, and treated `False` as zero, so the call failed at once with `CosmosClientTimeoutError` | A timeout is a number of seconds |
| When one call sends more than one request, `timeout` covers all of them together. Example: `create_container` with a global secondary index (GSI) whose source container is given by id (source read, create). A timeout doesn't undo a create the service already received: the container may exist. | v4 didn't apply `timeout` to the GSI source read at all. A v4 call could take longer than asked, and could succeed where vNext now times out |
| `database.read(request_options={"timeout": 2})` raises `TypeError` in vNext. In v4 the read ran without applying the two-second limit | To limit the read to two seconds, use `database.read(timeout=2)` |

<a id="response-headers-and-diagnostics"></a>

### Response headers, diagnostics and logging

| To see | Use |
|---|---|
| Response headers from one call | `get_response_headers()` on the result |
| Duration, status code or request charge of one call | `diagnostics` on the result or error (new) |
| The same details for every call | `diagnostics_handler`, a function that you pass to `CosmosClient` (new) |
| Failures, cancellations and recoveries | Python logging |

<a id="success-responses-expose-selected-headers"></a>

**Moving from v4**

| v4 | vNext preview |
|---|---|
| `response_hook` | Read the headers or `diagnostics` from the result. For every call, use `diagnostics_handler`. |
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
| Item calls, and reads of a database, container or throughput | The result. A delete returns an empty result that still has both. |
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
| `request_count` | The number of requests sent, not the number of retries. |
| `request_charge` | The known cost in request units (RU). It can leave out an attempt that reported no charge. |

A value of `None` means unknown, not zero. For a full troubleshooting report, use
`str(diagnostics)`. Its format can change, so don't parse it.

<a id="logging"></a>

**Logging.** The `azure.cosmos.diagnostics` logger reports failures at `WARNING`. It
reports cancellations, and calls that succeeded after a retry or after a failure made the
client switch regions, at `INFO`. The number of messages is limited, so use
`diagnostics_handler` to count calls or failures.

See the [README](../README.md#logging-diagnostics) for setup and examples.

<a id="sdk-set-headers"></a>

### Headers in `initial_headers`

v4 ignored `initial_headers`. In vNext, a header can change what the service
returns, or the client can reject it before sending the request. Here are common
examples for both sync and async clients.

| Header | vNext preview |
|---|---|
| `Accept`, `Authorization`, `Cache-Control`, `User-Agent`, `x-ms-date`, `x-ms-version` | The client uses its own values. To add your app's name to `User-Agent`, set `user_agent_suffix` on the client. |
| `Content-Type` | The client sets it for queries and patch operations. On `create_item`, the service receives your value. For example, `application/query+json` can cause the service to reject the write with HTTP 400. |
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
| Delay for item reads when `availability_strategy` is omitted on `CosmosClient` | 500 ms on accounts with per-partition automatic failover; otherwise hedging is off | One second or half the configured timeout, whichever is shorter |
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
| vNext adds `read_consistency_strategy`, `session_capturing_disabled`, `runtime` and `utf8_decoding_mode`. | Use [`read_consistency_strategy`](#read-consistency-strategy) to choose how recent reads must be, [`session_capturing_disabled`](#session-capturing-disabled) to manage session tokens in the customer app, [`runtime`](#cosmos-runtime) to share connection settings, and `utf8_decoding_mode` to choose whether to reject (`"Strict"`, the default) or replace (`"Lossy"`) invalid UTF-8 in responses. |

<a id="read-consistency-strategy"></a>

**Choosing how reads see recent writes.** With
`read_consistency_strategy="Session"` on the client, the app's reads of
`order-42` use Session unless a read passes another value. `"Default"` on one
read uses the account's default for that read only. Leaving it out, or passing
`None`, on both the client and the read also uses the account default.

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
| `timeout` | Zero or more seconds, below `2**64` when converted to `float`. As with [per-call timeouts](#timeout-settings-are-explicit-about-their-scope), values below one second round up to one second. |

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
| Proxies set in the environment, such as `HTTPS_PROXY`, are ignored by default; v4 used them. To use one for every client in the process, also set `AZURE_COSMOS_CONNECTION_POOL_IS_PROXY_ALLOWED=true`. For selected clients, pass `runtime=CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=True))`. | Apps that require a proxy must explicitly enable it |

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
| `create_database` accepts `Prefer` in `initial_headers` but doesn't send it | Don't rely on `Prefer` to suppress the response body. |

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
| `partition_key=None` or a string such as `"/customerId"` raises `TypeError` before the request. v4 could send the request and receive HTTP 400. | Pass `PartitionKey(path="/customerId")` instead. |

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

**Passing an item dictionary**

In v4, an item dictionary without `_self` raised `KeyError`, even if it
contained `id`. In vNext, `read_item`, `replace_item`, `patch_item`, and
`delete_item` use a nonempty string `id` when `_self` is absent. If both
fields are present, `_self` still wins. A non-string `_self` raises
`TypeError` rather than v4's `AttributeError`. If neither field is present,
both versions raise `KeyError`.

For `read_item`, `replace_item`, `patch_item` and `delete_item`, an empty ID
raises `ValueError` before a request is sent. This applies to both `item=""`
and `item={"id": ""}`. If the dictionary has no `_self` and its `id` isn't a
string, the client raises `TypeError`.

When the client uses `id`, it doesn't take the partition key from the dictionary.
For example, if the dictionary says `customer-17` but you pass
`partition_key="customer-18"`, `delete_item` deletes `customer-18`'s order with
that ID.

In v4, passing `partition_key=` to `create_item`, `upsert_item` or
`replace_item` raised `TypeError`. In vNext, omit it to use the key from
the body, or pass a matching key. If the body says `customer-17` but you pass
`partition_key="customer-18"`, create and upsert fail with HTTP 400 (substatus
`1001`). Replace returns 404 if `customer-18` has no order with that ID. If
`customer-18` has one, replace fails with HTTP 400 (substatus `1001`).

<a id="recreated-order"></a>

**Replacing or deleting a recreated order**

Suppose your app reads `order-42`. Another app then deletes it and creates a
new order with the same ID and partition key. What your app changes next
depends on what it passes:

| What you pass to `replace_item` or `delete_item` | What happens |
|---|---|
| `"order-42"` or `{"id": "order-42"}` | The **new** order is replaced or deleted. |
| The full dictionary from the earlier read, including `_self` | The call raises `CosmosResourceNotFoundError` (404). The new order is unchanged. |
| Any of these, plus `etag=order["_etag"]` and `match_condition=MatchConditions.IfNotModified` | The new order is unchanged. |

Don't rely on `_self`, because your app might not keep it. To change only the
version you read, pass both `etag` and `match_condition`, as in the last row.
Passing `etag` alone raises `ValueError`. The condition also protects an order
that was updated rather than recreated.

<a id="item-write-rules"></a>

**Rules for item writes**

| Rule in vNext | Applies to | What to do |
|---|---|---|
| **The body must be a mapping, such as a `dict`.** Anything else raises `TypeError`. v4 usually raised `AttributeError`. | `create_item`, `upsert_item`, `replace_item` | Pass `order`, not `json.dumps(order)`. |
| **`NaN` and infinity raise `ValueError` before the write.** v4 sent the item and the service returned HTTP 400. | `create_item`, `upsert_item`, `replace_item` | Check numbers before writing. Neither value is valid JSON. |
| **A missing or empty `id` raises `ValueError` before the write.** By default, v4 sent the item and the service returned HTTP 400. | `create_item`, `upsert_item` | Supply a nonempty string `id`. |
| **Options must be passed by name.** In v4 sync, an extra positional argument could set [`populate_query_metrics`](#populate-query-metrics-on-writes). | `create_item`, `upsert_item`, `replace_item`, `delete_item` | Remove the extra argument. |
| **`If-Match` in `initial_headers` is checked.** v4 ignored it and made the change. In vNext, if the item has changed since you read it, the call raises `CosmosAccessConditionFailedError` (412). If the item was deleted, `replace_item`, `patch_item` and `delete_item` raise `CosmosResourceNotFoundError` (404), but `upsert_item` recreates it. | `upsert_item`, `replace_item`, `patch_item`, `delete_item` | To protect the item in both versions, pass `etag=order["_etag"], match_condition=MatchConditions.IfNotModified`. Use `replace_item` instead of `upsert_item` if a deleted item must stay deleted. See [lost write responses](#lost-write-response). |
| **`If-None-Match` raises `TypeError`.** v4 ignored it and made the change. | `upsert_item`, `replace_item`, `patch_item`, `delete_item` | To update or delete only the version you read, use `replace_item`, `patch_item`, or `delete_item` with the item's ETag and `MatchConditions.IfNotModified`. Use `create_item` to create only if the item doesn't exist. With the same ETag, `upsert_item` won't overwrite a changed item, but it recreates a deleted one. |

<a id="containerproxycreate_item"></a>

### `ContainerProxy.create_item`

`create_item` adds a new item. In both versions, if an item with the same ID
and partition key already exists, the call raises `CosmosResourceExistsError`
(409) and leaves the stored item unchanged.

For a container partitioned by `/customerId` and `/region`, an order with no
`region` field and an order with `"region": null` can have the same ID
and customer. When `create_item`, `upsert_item`, or `replace_item` takes the key
from the order, vNext keeps those orders separate. To read the first order,
pass `partition_key=["customer-17", NonePartitionKeyValue]`. To read the second,
pass `partition_key=["customer-17", None]`. Import `NonePartitionKeyValue` from
`azure.cosmos.partition_key`.

See [rules for item writes](#item-write-rules) for the changes shared with other
write methods.

| What changed from v4 | What to do |
|---|---|
| **Only `body` can be passed by position.** v4 sync accepted `create_item(order, None, None, None, directive)`. v4 async already required `indexing_directive` by name. | Use `create_item(order, indexing_directive=directive)` on either vNext client. |
| **`enable_automatic_id_generation` is removed.** Passing it raises `TypeError`. | Remove it, even if set to `False`. If your app generates IDs, generate the ID once and reuse it when retrying the create. |

**Method signature for sync and async clients**

```python
async def create_item(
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

`read_item` reads one item by ID and partition key. Both arguments are required.
If no item matches the pair, `read_item` raises `CosmosResourceNotFoundError` (404).

For a hierarchical partition key, pass one value for each path in the order
defined by the container. For example, if the paths are `/customerId` followed
by `/region`, pass `partition_key=["customer-17", "East"]`. Passing only `["customer-17"]`
isn't enough.

Use `None` or `NullPartitionKeyValue` for a field set to JSON `null`. Use
`NonePartitionKeyValue` for a missing field. For example,
`partition_key=["customer-17", NonePartitionKeyValue]` targets the partition for
`customer-17`'s orders that have no `region` field. It doesn't search all regions.

`read_item` supports two conditions. Omit `match_condition` and `etag` for an
ordinary read.

| `match_condition` | `etag` | Result when the item exists |
|---|---|---|
| `MatchConditions.IfModified` | Required. Pass the saved item's `_etag`. | Returns the current item if the ETag differs. Otherwise, returns an empty `CosmosDict` (304 Not Modified). |
| `MatchConditions.IfMissing` | Omit it. | Returns an empty `CosmosDict` (304 Not Modified), regardless of the item's version. |

An empty `CosmosDict` retains the response headers. If the item doesn't exist,
either condition raises `CosmosResourceNotFoundError` (404).

`MatchConditions.IfNotModified`, `MatchConditions.IfPresent`, and
`MatchConditions.Unconditionally` raise `TypeError`. An `If-Match` header
also raises `TypeError`.

| What changed from v4 | What to do |
|---|---|
| On v4 sync, `read_item(id, pk, False)` set [`populate_query_metrics`](#populate-query-metrics-on-writes) to `False`. | Use `read_item(id, pk)`. |
| In v4, passing `item=""` returned HTTP 401. In vNext, the client raises `ValueError` before sending the request. | Pass a nonempty item ID. If your app handles HTTP 401 for an empty ID, check the ID before calling `read_item()` instead. |
| **`max_integrated_cache_staleness_in_ms` must be a non-negative integer or `None`.** v4 accepted `5.0` and `True`. vNext raises `TypeError` for both before sending the request. | Pass a whole number of milliseconds, such as `5`. `0` or `None` sends no cache-age limit. |
| **Hedging is on by default.** A slow read can also be sent to one more region. | To turn it off, pass `availability_strategy=False`. See [hedging](#hedging-uses-one-threshold-not-progressive-threshold-steps). |

<a id="partitionless-containers"></a>

**Partitionless containers.** `read_item` doesn't support containers created
without a partition key. This is different from an item missing a field that
the container uses as a partition key.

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

For a hierarchical partition key, supply the complete key or a nonempty prefix.
A prefix contains the first one or more values in the order defined by the container.
For example, if the key is `/customerId` followed by `/region`,
`("order-42", ["customer-17"])` returns every order with ID `order-42` for
`customer-17` across regions. `("order-42", ["customer-17", "East"])`
selects only the East order. If several selections match the same item, it appears only once.

Each selection needs an item ID. `read_items` doesn't accept whole partitions,
feed ranges, or filters. Its `timeout` covers the whole call, not each page separately.

`max_item_count` sets the requested page size, not the total number of results.
`read_items()` fetches all pages and returns one list. A smaller page size can
mean more requests and a higher request charge. To reduce how many orders your
app loads at once, pass smaller groups of `(id, partition_key)` pairs in separate calls.

If you omit `max_fan_out` or pass `None` or `0`, one `read_items` call can read from up to
100 physical partitions. This limit counts partitions, not items or concurrent requests.
If the selection exceeds the limit, the call fails with HTTP 400, substatus 20118, before
reading any items. Set `max_fan_out` to a higher value to allow a wider read.

| What changed from v4 | What to do |
|---|---|
| **Concurrency controls are removed.** v4 accepted `max_concurrency` on both clients and `executor` on sync. vNext rejects these options with `TypeError`, even as `None`. | The client manages parallel reads. Omit these options rather than passing the old defaults. |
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

`query_items` returns pages of SQL query results. Pass `partition_key` to
query one customer's items in a container partitioned by customer ID.

**New in vNext:** `query_plan_mode` controls where the client prepares a
cross-partition query. A query plan tells the client how to run the query
across partitions and combine the results. `LocalPreferred` (the default)
tries to build the plan locally. If it can't, it requests the plan from the
Azure Cosmos DB gateway, the service endpoint that receives client requests.
`GatewayOnly` always requests the plan from the gateway.

**Choosing which items to query**

| What changed from v4 | What to do |
|---|---|
| **`partition_key=None` leaves the query unrestricted by partition key.** If the query needed to cross partitions, v4 sync returned HTTP 400 unless you passed `enable_cross_partition_query=True`. v4 async already ran it. Both vNext clients run it. | If your app requires a customer ID, reject `None` before querying. To query only the JSON `null` key, pass `NullPartitionKeyValue`. |
| **`enable_cross_partition_query` was removed.** v4 sync accepted it as the fourth positional argument. A fourth positional argument now raises `TypeError`. | Omit the flag on both clients. If you previously passed `False` to prevent a wider query, pass `partition_key` or `feed_range` to restrict the read. See [which arguments can be passed by position](#keyword-only-options). |
| **An empty partition key list or tuple raises `ValueError`.** | Pass at least one component. To query across partitions, omit `partition_key` instead of passing `[]` or `()`. |
| **Use explicit routing options.** v4 accepted `partition_key_range_id`; vNext rejects it. vNext also rejects routing headers that v4 ignored. | Use `partition_key` for a logical partition or [`feed_range`](#containerproxyread_feed_ranges) for a range. Use `max_item_count` and `continuation_token_limit` for paging rather than setting raw headers. |
| **Pass the range from `feed_range_from_partition_key()` unchanged.** If an app changed it to exclude the upper end, v4 returned HTTP 400. vNext returns that customer's items. | Don't edit the range. Excluding its lower end leaves no keys in it and raises `ValueError`. |

**Passing the query**

| What changed from v4 | What to do |
|---|---|
| **A missing query no longer reads the whole container.** v4 returned every item when the query was omitted or `None`. vNext raises `TypeError` at the call; an empty string raises `ValueError` instead of v4's service-side 400. | To read every item, use `container.query_items("SELECT * FROM c")`. |
| **Invalid parameters and options fail at the call.** v4 could return no matches for a parameter missing its `value` or ignore an extra key. vNext raises `ValueError` for either. It also rejects values such as `max_item_count="2"` or `enable_scan_in_query="yes"` with `TypeError`. | Pass [query parameters](#database-query-parameters) as a list or tuple of dictionaries with `name` and `value` keys. |

**Limits**

| What changed from v4 | What to do |
|---|---|
| **A new query can read up to 100 physical partitions by default.** A query that needs more fails with HTTP 400 before reading items. | To allow a query to read up to 150 partitions, pass `max_fan_out=150`. `None` and `0` both use 100. This does not limit how many requests run at once. |
| **`max_buffered_query_window` defaults to 1,000.** For cross-partition vector and hybrid searches and unordered `DISTINCT`, the limit counts rows skipped plus rows requested. For cross-partition `GROUP BY`, it counts groups, not input rows. v4 allowed 50,000 rows by default for vector search. | `TOP 1001` and `OFFSET 1000 LIMIT 1` both exceed the default row limit and raise `ValueError`. Pass `max_buffered_query_window=1001` to allow either. `max_item_count` changes only the page size. Omit `max_buffered_query_window` or pass `None` for the default; `0` sets the limit to zero. |
| **The two search limit environment variables are no longer supported.** Setting either `AZURE_COSMOS_MAX_ITEM_BUFFER_VECTOR_SEARCH` or `AZURE_COSMOS_HYBRID_SEARCH_MAX_ITEMS` raises `ValueError` even for `SELECT * FROM c`. | Unset both variables. Pass `max_buffered_query_window` only on queries that need a different limit. |

**Results that can differ**

| What changed from v4 | What to do |
|---|---|
| **More cross-partition aggregates run, but an aggregate can return no row.** vNext supports `GROUP BY` and `SELECT COUNT(1) FROM c` without `VALUE`. Across partitions, v4 returned `[None]` for `SELECT VALUE MAX(c.total) FROM c` with no matches and for `AVG` over mixed numbers and strings. For `SUM` over mixed values, v4 could return `[None]` or `[0]`. vNext returns `[]` in these cases. | With `partition_key`, both versions return `[]` for these examples. Check for a row before reading it. A count of zero, a row containing `None`, and no row are different results. |
| **Mixed-type ordering no longer reliably signals bad data.** For a cross-partition `ORDER BY` comparing numbers and strings, v4 raised `ValueError`; vNext returns sorted results without converting the strings to numbers. | If numeric ordering matters, validate the stored values rather than relying on the query to reject them. |
| **Unordered cross-partition `DISTINCT` needs a total-result limit.** v4 returned every distinct status. In vNext, `SELECT DISTINCT VALUE c.status FROM c` raises `ValueError` during iteration. | To get all statuses, add `ORDER BY c.status`. If a partial answer is acceptable, use `TOP` or `OFFSET ... LIMIT` within `max_buffered_query_window`. |

**Vector search exception.** Unlike v4, vNext does not support cross-partition
`DISTINCT` with `ORDER BY VectorDistance(...)`, even with a result limit.
Removing `DISTINCT` can return duplicates; removing `ORDER BY` loses the
similarity ranking.

**Saving and resuming progress**

| What changed from v4 | What to do |
|---|---|
| **Ordered queries can resume across partitions.** In v4, resuming `SELECT * FROM c ORDER BY c.num` could fail with HTTP 400 (`Invalid Continuation Token`) across partitions even though it worked within one partition key. | Start the query again after upgrading. A saved v4 token for this cross-partition query raises `ValueError` in vNext. |
| **`query_items` no longer accepts `response_hook`.** | After each page, read `x-ms-request-charge` from `pager.get_response_headers()`. Add the [reported charges](#request-charge) across pages. If any page omits the header, the query total is unknown. |

Start a new query after migrating. Don't rely
on a saved v4 continuation token. To keep reading results, use the same iterator. You don't
need to request a continuation token between pages.

To resume later, process the whole page, then save `pages.continuation_token`
before requesting the next page. If the next fetch fails or is cancelled,
resume from the last continuation token you saved. You may need to process some
items again if you didn't save a continuation token after every page.

Pass the continuation token unchanged to `by_page(continuation_token=token)` with the same
query, parameters, and partition scope. If you used `feed_range`, use that same
range, not an equivalent `partition_key`. To start over, omit the token or pass
`None` when you create the query. Both `query_items(continuation=...)` and
`by_page(continuation_token=...)` raise `ValueError` for an empty or whitespace-only
string before sending a request, regardless of partition scope.

Cross-partition queries with `ORDER BY`, `TOP`, or `OFFSET ... LIMIT` can support
resuming. You can read a cross-partition `GROUP BY` query to the end using
the same iterator, but you can't resume it from a continuation token. Reading
`pages.continuation_token` while more groups remain raises `ValueError`.

Pass a SQL string and supply `parameters` separately, or pass a dictionary
with a `query` string and optional `parameters`. If you pass a dictionary,
don't also pass `parameters` as an argument, even if the dictionary contains
only `query`.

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

In v4, `LatestVersion` returned the item itself. In vNext,
it returns a change record. Replace `item["id"]` with `change["current"]["id"]`.

A feed range is a portion of the container. Direct iteration skips empty pages
and stops when every feed range in the requested scope has reported no changes
since the last item. `by_page()` returns empty pages and keeps polling. When
you start at a specific `datetime`, direct iteration checks once more if the
first page is empty.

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

**Starting at `"Now"` can miss changes.** This affects `LatestVersion` feeds
that cover more than one physical partition. Suppose your app starts at 10:00
and the first page checks only one partition. At 10:05, an order is saved in
another partition. When the app first checks that partition at 10:10, it starts
from 10:10 and never receives the order.

To avoid this, pass a UTC `datetime` a few seconds before the first change you
need. Some changes can appear twice, so your app must handle duplicates.

| What changed from v4 | What to do |
|---|---|
| **A v4 continuation token cannot resume a vNext change feed.** Passing it or a raw service ETag as `continuation` raises `ValueError`; the client does not silently restart. | Choose a starting point at migration. For `LatestVersion`, `"Beginning"` can replay changes and `"Now"` can skip changes since the last v4 poll. A fresh `AllVersionsAndDeletes` feed must start at `"Now"`. |
| **Explicit partition-key values select that key.** When starting a new feed in v4, passing `None`, `NullPartitionKeyValue`, `""`, `0`, or `False` as `partition_key` returned changes from the whole container. In vNext, each selects only the specified key. | Omit `partition_key` for all keys. Both `None` and `NullPartitionKeyValue` select the JSON `null` key. |
| **Pass the range from `feed_range_from_partition_key()` unchanged.** If an app changed it to exclude the upper end, v4 raised `IndexError`. vNext returns that customer's changes. | Don't edit the range. Excluding its lower end leaves no keys in it and raises `ValueError`. |
| **`by_page()` returns an empty page with a continuation token.** v4 ended the poll without that page. | Save the continuation token even when the page contains no items. Don't stop at the first empty page. |
| **All arguments are keyword-only.** v4 sync accepted `partition_key_range_id`, `is_start_from_beginning`, `continuation`, and `max_item_count` by position. v4 async already required keywords. | Use named arguments on both clients. Prefer `feed_range` to the deprecated range ID. If you still pass an ID, an empty string or integer fails at the call; an unknown string ID raises `ValueError` when the first page is read. |
| **Invalid continuation tokens, start times, and page sizes fail at the call.** `continuation=""` now raises `ValueError`; v4 returned no pages. A numeric continuation token raises `TypeError`; v4 raised `AttributeError` during iteration. A `start_time` that isn't a `datetime` or a string, such as `1.2`, raises `TypeError` at the call; v4 raised `AttributeError`. For `max_item_count`, v4 accepted `0` and `"2"`; vNext raises `ValueError` and `TypeError`, respectively. | To start fresh, omit `continuation` and choose a `start_time`. To resume, pass the saved continuation token. Pass `start_time` as a `datetime`, `"Now"`, or `"Beginning"`. Pass a valid integer for page size. |
| **Omit `availability_strategy` and `content_type`.** v4 accepted these options; both vNext clients reject them with `TypeError`. | Change-feed reads do not support starting an alternate-region read when a poll is slow, and the client sets the content type. |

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

In both v4 and vNext, `upsert_item(order)` creates the order if its ID and
partition key do not already exist together. Otherwise it replaces the **whole
order**: properties omitted from `order` are removed.

See [rules for item writes](#item-write-rules) for the changes shared with other
write methods.

If the order has been deleted, `upsert_item` recreates it in both versions,
even with `If-Match`. Use [`replace_item`](#containerproxyreplace_item) if a
missing order must stay missing.

If the order must not already exist, use `create_item`. If it exists, the
service returns 409.

**Method signature for sync and async clients**

```python
async def upsert_item(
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

In both v4 and vNext, `replace_item(item, body)` replaces the **whole item**.
Omitted properties are removed. If the target does not exist, the call raises
`CosmosResourceNotFoundError` (404); it never creates an item.

The choice of `item` matters if an order is deleted and recreated with the same
ID and partition key. See
[replacing or deleting a recreated order](#recreated-order).

See [rules for item writes](#item-write-rules) for the changes shared with other
write methods.

**Method signature for sync and async clients**

```python
async def replace_item(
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

`delete_item(item, partition_key)` deletes one item and returns an empty
`CosmosDict`. If the item is missing from that partition, the call raises
`CosmosResourceNotFoundError` (404).

The choice of `item` matters if an order is deleted and recreated with the same
ID and partition key. See
[replacing or deleting a recreated order](#recreated-order).
See [lost write responses](#lost-write-response) for why a delete can return 404.

See [rules for item writes](#item-write-rules) for the changes shared with other
write methods.

**Method signature for sync and async clients**

```python
async def delete_item(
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

In both v4 and vNext, `orders.delete_all_items_by_partition_key("customer-17")`
requests deletion of every order with that partition key. Orders under other
keys are unaffected. The account must have partition-key deletion enabled;
otherwise the call fails with HTTP 400.

`partition_key=None` selects the JSON `null` key; it does not mean all
partitions. For a hierarchical key, supply every level. Too few or too many
values fail with HTTP 400.

| What changed from v4 | What to do |
|---|---|
| **An ETag cannot protect a partition-wide delete.** v4 accepted `etag` with `MatchConditions.IfNotModified` and deleted the selected items even when the ETag did not match. vNext raises `TypeError` and leaves the items in place. | Use this call only when the intent is to delete the whole key's contents regardless of item version. To delete only the version of an item you read, use [`delete_item`](#containerproxydelete_item). Pass `etag=order["_etag"]` and `match_condition=MatchConditions.IfNotModified`. |
| **Success returns an empty `CosmosDict` instead of `None`.** | Use `result.get_response_headers()` to read the headers. Success means the service accepted the request, not that background deletion has finished. |
| **Too many key values now raise HTTP 400 without a substatus.** v4 received HTTP 400 (substatus `1001`) from the service. vNext checks the key before sending the delete. | Pass one value per partition-key path. Don't rely on substatus `1001` to detect this error. |
| **Options that don't apply are rejected.** vNext raises `TypeError` for `no_response`, `content_type` and `utf8_decoding_mode`, and for headers that set a partition key or partition key range, such as `x-ms-documentdb-partitionkey`. | Remove these options and headers. The `partition_key` argument alone selects what is deleted. |
| **The trigger keywords were removed.** v4 accepted `pre_trigger_include` and `post_trigger_include` as arguments. vNext rejects either keyword with `TypeError`, even when set to `None`. | Omit the keyword rather than setting it to `None`. See [removed trigger options](#triggers). |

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
`filter_predicate="FROM c WHERE c.status = 'paid'"`. If the order doesn't
match the filter, the service rejects the patch without applying it. vNext
raises `CosmosAccessConditionFailedError` (412).

`patch_strategy` selects where the change is applied. `ServerSide` sends the patch to the service
and supports up to 10 operations. `ClientSide` reads the item and conditionally replaces it.

Passing `filter_predicate=""` has the same effect as omitting it. The empty
string doesn’t force `"ServerSide"` or prevent you from choosing `"ClientSide"`.
If you supply a SQL condition, use `"ServerSide"` or omit `patch_strategy`.
`"ClientSide"` can’t evaluate a SQL condition.

`Auto` uses `ServerSide` when the patch has at most 10 operations and every
operation is safe to repeat. Otherwise, it selects `ClientSide`.

**Decision for review:** Omitting `patch_strategy` selects `Auto` without
a filter and `ServerSide` with a filter. A filtered increment therefore
works when the app omits the strategy. Explicit `Auto` rejects the same
increment with HTTP 400 because it would require `ClientSide`.

vNext treats `add`, `remove`, `move` and `incr` as unsafe to repeat. The same
applies to `set` when its path ends in `/-` (an array append), and to a patch
that changes both a parent path and a child path, such as `/address` and
`/address/city`.

**Save your own ID before an increment you may need to retry.** If the reply is
lost, your app may not receive the ID that the client generated. Without it,
your app can't safely repeat the increment. Create and save a UUID first, then
pass it as `patch_tracking_id`.

Only a client-side patch uses this ID. After a successful call, read it from
`result.patch_tracking_id`. After `CosmosHttpResponseError`,
`CosmosClientTimeoutError` or `ServiceResponseError`, check
`getattr(error, "patch_tracking_id", None)`, which can be `None`.

If you exclude the write region, even the first attempt with your own ID can
fail with `ServiceResponseError`. A read from another region might not show a
recent write, so a missing ID there doesn't prove the change wasn't saved.

Reuse the ID only for the same change and only while the item retains the
tracking entry. Without an ID, don't repeat an increment unless you know it
wasn't applied. If other apps can change the quantity, reading the quantity
alone doesn't tell you which app changed it.

Server-side patches ignore the ID. If a filtered increment changes a quantity
from 1 to 2 but the reply is lost, retrying with the same ID can increase it
to 3 if the filter still matches.

Cancelling an async patch doesn't tell you whether the service saved it.
`asyncio.CancelledError` carries no tracking ID, even if you supplied one.
For a client-side retry, use the ID you saved before the call.

See [rules for item writes](#item-write-rules) for the changes shared with other
write methods.

| What changed from v4 | What to do |
|---|---|
| **A client-side patch can cost more request units and add `_azsdkPatchTracking` to the stored item.** v4 did not add this field. vNext tracks a client-side patch if it is unsafe to repeat or you supply `patch_tracking_id`. More than 10 operations alone don't trigger tracking. | Preserve the field when replacing the item with `replace_item` or `upsert_item`. |
| **Client-side increments reject three cases that worked in v4.** Adding `1` to `5.5`, to a missing field, or to `9223372036854775807` fails with HTTP 400. `Auto` selects `ClientSide` for these unfiltered increments. | Use `patch_strategy="ServerSide"`. The results are `6.5`, a new field set to `1`, and a Python `float` (`9.223372036854776e+18`), respectively. Server-side patches ignore `patch_tracking_id`, so retrying after a lost reply can apply the increment twice. |
| **Concurrent increments to the same item can return HTTP 412 even if you supplied no ETag.** vNext checks for intervening writes rather than overwriting another app's update. | Handle `CosmosAccessConditionFailedError`; do not count a failed increment as successful. |
| **v4 rejected a patch with more than 10 operations (HTTP 400).** In vNext, the default strategy can apply more than 10 client-side when no `filter_predicate` is set. | Keep filtered patches and explicit `ServerSide` patches to 10 operations or fewer. Do not remove a filter just to exceed the limit: that also removes the condition protecting the update. |
| **`patch_operations` must be a non-empty list of dictionaries.** v4 treated an empty list as a successful no-op and accepted a tuple. vNext raises `ValueError` for an empty list and `TypeError` for a non-list input or a non-dictionary entry. | If there are no changes, skip the call. Otherwise pass a list such as `[{"op": "set", "path": "/status", "value": "shipped"}]`. |
| **Invalid values now raise Python exceptions instead of HTTP 400.** `NaN` or infinity in a patch value raises `ValueError`; a non-string `filter_predicate` raises `TypeError`. | Use finite numbers and pass the predicate as a SQL string. |
| **Patch error messages and substatus codes can differ from v4.** An unknown operation, removing a missing path, or incrementing a string still raises `CosmosHttpResponseError` with status 400. The message and substatus depend on whether the client or the service finds the problem. For example, an unknown operation can now report substatus 20021. | Catch `CosmosHttpResponseError` and check `status_code`. For these errors, don't match v4 message text or rely on a particular substatus. |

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

If the service returns a successful response with fewer or more results than
the number of operations submitted, vNext raises `DecodeError` instead of
returning an incomplete or inconsistent result. This does not mean the
transaction failed. Check whether the changes were saved before submitting
the batch again.

If an entry fails, `CosmosBatchOperationError.error_index` identifies it,
counting from zero. For example, if the batch creates an order and then tries
to create a receipt that already exists, `error_index` is `1`,
`operation_responses` contains statuses `[424, 409]`, and that attempt
doesn't create the order. A request rejected as a whole, such as an empty batch, raises
`CosmosHttpResponseError` instead.

**A failed retry doesn't undo an earlier successful batch.** Suppose a batch
creates a receipt and confirms `order-42`. The service saves both changes,
but the response is lost. If the client or your app sends the same batch
again, creating the receipt fails with 409 because it already exists. The
order update reports 424 because the batch failed. Neither change was
committed by the retry. Both changes
from the first attempt are still saved.

If a batch times out, or fails with 409 or 412 on an entry you expected to
succeed, check whether the original changes were saved before submitting
the batch again.

Unlike v4, vNext rejects a `patch` entry with `ValueError` before sending any part of
the batch. No entry runs, including entries before the patch.

`execute_item_batch` returns a status for each operation. In v4, a successful
read returned the item by default. In vNext, even a batch containing only
`("read", ("a1",))` returns status 200 without item `a1` by default.

Pass `no_response=False` to request item bodies for the whole batch,
including writes, or `no_response=True` to skip them. If you omit this
option, the client setting applies. If neither is set, vNext skips item bodies.

| What changed from v4 | What to do |
|---|---|
| **Reusing an options dictionary no longer drops the condition from later entries.** In v4, if two entries shared `{"if_match_etag": etag}`, the first could remove the ETag from the dictionary and the second could run unconditionally. vNext leaves the dictionary unchanged and checks the ETag on both entries. | Supply the ETag of the item each entry is meant to protect. If a later entry uses a stale ETag, the service returns 412 and rolls back that batch attempt. |
| **Unsupported conditions now raise `TypeError` before the batch is sent.** Only `upsert`, `replace` and `delete` accept `if_match_etag`. No entry accepts `if_none_match_etag`. In v4, an `upsert` with `if_none_match_etag="*"` could overwrite an existing item. | Use `create` if the item must not already exist. To protect a write, put `if_match_etag` on that `upsert`, `replace` or `delete` entry. A condition on a read never stopped the other writes in the batch. An `upsert` can still create a missing item, even with `if_match_etag`. |
| **An `if_match_etag` value must be a nonblank string.** `None` or a number now raises `TypeError`; an empty or whitespace-only string raises `ValueError`. In v4, `None` and `""` allowed the write without a check. | Pass the item's ETag. Omit the option only if the write is intentionally unconditional. |
| **Malformed entries now fail before any write.** An unknown operation, a missing or extra field, or the wrong argument count raises `ValueError` with the entry index. A non-string operation name raises `TypeError`. In v4, a typo such as `"updsert"` after a valid `"upsert"` could repeat the first operation instead. | Use `(name, args)` or `(name, args, options)` and correct the entry at the reported index. |
| **Unsupported entry options now raise `TypeError`.** For example, v4 ignored `filter_predicate` on a `delete` entry and deleted the item even when the predicate was false. vNext rejects the batch and keeps the item. | For a version-checked delete, use `if_match_etag`. |
| **Batch item bodies are validated before the write.** `create`, `upsert`, and `replace` require a mapping. A list or JSON string raises `TypeError`; `NaN` or infinity raises `ValueError` instead of v4's HTTP 400. | Pass the item itself, not its serialized JSON. |

**Method signature for sync and async clients**

```python
async def execute_item_batch(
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

v4 exposed `replace_throughput()`. vNext replaces it with
`begin_replace_throughput()`.

The service can accept a change before it finishes applying it. The method
returns a poller, an object that checks the setting until the service confirms
the change:

```python
poller = await orders.begin_replace_throughput(1000)
throughput = await poller.result()
```

- To check progress without waiting, call `poller.done()`.
- To continue after a restart, save `poller.continuation_token()` and pass it to
  `begin_replace_throughput(continuation_token=token)`. This doesn't submit the
  change again.
- After resuming, check that the throughput meets your app's needs, because
  another app may have changed it.

**If your app stops waiting, the change continues.** Status checks can also
continue and use request units.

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

| What changed | Why |
|---|---|
| Accessing `container.is_system_key` raises `AttributeError` on both clients without sending a request. To check whether a container has a system-defined partition key, use `container.read()["partitionKey"].get("systemKey", False)` on the sync client or `(await container.read())["partitionKey"].get("systemKey", False)` on the async client. | Reading the flag does not migrate the container or make it supported in vNext. See [older containers](#partitionless-containers) |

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
| Both clients raise `AttributeError` when the app looks up a [removed user or permission method](#removed-methods). | The error explains that vNext doesn't support Cosmos DB users and permissions. |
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
