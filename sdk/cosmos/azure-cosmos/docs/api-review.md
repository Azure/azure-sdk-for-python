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

The customer stores orders in an `orders` container partitioned by `/customerId`.
The customer app lists one customer's orders, saves changes at checkout and
reads the change feed to update its shipping system.

Three changes matter most for this app:

- **Order history:** With a missing customer ID, a query the v4 sync client
  rejected can now return every customer's orders.
- **Shipping:** `LatestVersion` now puts the order in `change["current"]`,
  and passing `partition_key=None` on a new feed selects only the JSON `null` key.
- **Checkout:** Cosmos DB can save the order even if the write returns no
  item or the customer app gets a timeout.

### What this release is

vNext is an opt-in preview of `azure-cosmos` (`5.0.0b1`).
v4 remains the stable release.

### Decisions for reviewers

Two choices can change what the customer app receives without raising an
exception:

- Should `partition_key=None` mean no partition restriction in `query_items()`
  but select only the JSON `null` key in `query_items_change_feed()`?
- Should a successful read in `execute_item_batch()` omit the item by default
  when the app hasn't requested response bodies?

| New public API | Question for reviewers |
|---|---|
| [`CosmosRuntime` and `ConnectionPoolOptions`](#cosmos-runtime) | Is it clear which connection settings affect every client that shares a runtime? |
| [`diagnostics_handler`](#response-headers-and-diagnostics) | Should both clients call a synchronous function for each operation or page fetch, given that it blocks the async event loop while it runs? |
| [`read_consistency_strategy`](#read-consistency-strategy) | Is it clear how the client default and per-read override differ from v4's `consistency_level`? |
| [`begin_replace_throughput()`](#databaseproxybegin_replace_throughput) | Can the app tell when the change has started, when it has finished and how to resume waiting? |

### Can the customer app use this preview?

Check these dependencies before changing the app:

| If the customer app depends on... | What to do |
|---|---|
| [Containers created without a partition key](#partitionless-containers) | Stay on v4 for those containers or move the items to a container with a partition key. |
| Resource tokens, [user and permission management](#user-and-permission-apis-not-available-in-vnext) or [conflict APIs](#conflicts) | Stay on v4 if the app still needs these features. |
| [Stored procedures, triggers or user-defined functions](#script-management-apis-not-available-in-vnext) | vNext can't execute stored procedures, invoke triggers or manage scripts. Queries can still call user-defined functions already installed on the container. |
| A patch that must commit or roll back with other [batch operations](#containerproxyexecute_item_batch) | Stay on v4 for that transaction. Calling `patch_item()` separately doesn't preserve the transaction. |
| A custom HTTP transport, proxy, client certificate or hook that changes HTTP traffic | Review [client settings](#cosmosclient-construction) before upgrading. Diagnostics can describe a call but can't change it. |

### Supported platforms

vNext requires CPython 3.10 or later. v4 also supports Python 3.9. The release
plan includes prebuilt Python packages, called wheels, for these platforms:

| Operating system | Processor |
|---|---|
| Windows | x64 and ARM64 |
| Linux with glibc 2.28 or later | x64 and ARM64 |
| macOS | Apple Silicon (ARM64) |

No prebuilt wheel is planned for Intel Macs, Alpine and other musl-based
Linux systems, PyPy or 32-bit systems. If pip can't find a compatible wheel,
it may try to build from source. That requires a Rust toolchain, a C compiler
and linker, and access to the Rust dependencies. A source build isn't
guaranteed to work on an unlisted platform.

### Breaking changes at a glance

**Check for missed orders and repeated writes first.**

| What changed from v4 | What the customer app should do |
|---|---|
| **[Query scope](#containerproxyquery_items).** In v4, the sync client rejected `SELECT * FROM c` across partitions unless `enable_cross_partition_query=True`. The async client already ran it. Both vNext clients run it without the flag. `partition_key=None` doesn't restrict the query. | Remove `enable_cross_partition_query`. If the app must show only one customer's orders, reject a missing customer ID before querying and pass the full key, for example `partition_key="customer-17"`. |
| **[Change feed](#containerproxyquery_items_change_feed).** In v4, `partition_key=None` read the whole container. In vNext it selects only the JSON `null` key. `LatestVersion` returns a change record, and `by_page()` keeps polling after the feed catches up. | For the whole container, omit the partition key and range options. Read the order ID from `change["current"]["id"]`. To finish when all selected ranges catch up, iterate over the feed directly with `for` or `async for`. With `by_page()`, define when to stop. One empty page doesn't mean all ranges have caught up. |
| **[Timeouts](#timeout-settings-are-explicit-about-their-scope).** Both vNext clients can raise `CosmosClientTimeoutError` for a write that succeeded in v4. | Check existing `timeout` values on `CosmosClient` and individual calls. Before repeating checkout, check whether Cosmos DB already saved the change. |
| **[Write results](#options-only-some-calls-accept).** By default, `create_item()`, `upsert_item()` and `replace_item()` return an empty `CosmosDict` instead of the saved item. `patch_item()` still returns the updated item by default. | Pass `no_response=False` when the app needs the saved item. If it only needs the ETag, use `result.get_response_headers()["etag"]`. |
| **[Transactional batches](#containerproxyexecute_item_batch).** A read can succeed without a `resourceBody`. The response setting applies to the whole batch. | Pass `no_response=False` to `execute_item_batch()` when the app needs a read result. This also returns the write bodies. |
| **[Write retries and conditions](#lost-write-response).** If the first attempt saves an order but its response is lost, the client can resend the write. A single conditional call can then raise 412, or a delete can raise 404. | Remove `retry_write`. Check the saved state before repeating a change that must happen only once. A 412 doesn't always mean another app changed the order. |
| **[Headers](#sdk-set-headers) and [conditions](#conditional-requests).** vNext sends many `initial_headers` values that v4 ignored. They can change page size, provisioned throughput or whether a write succeeds. Other headers now raise `TypeError`. | Check shared header dictionaries. Pass operation-specific settings by name and keep them on the call that needs them. |
| **[Query progress](#containerproxyquery_items) and [change-feed progress](#containerproxyquery_items_change_feed).** Don't reuse v4 continuation tokens in vNext. | Restart saved queries. For the change feed, choose a starting point that covers the changes the app needs, handle duplicates and save new tokens after processing each page. |

**Then update calls, error handling and monitoring.**

| What changed from v4 | What the customer app should do |
|---|---|
| **[Removed methods](#apis-not-available-in-vnext).** These include `read_all_items()`, both `create_*_if_not_exists()` methods and `semantic_rerank()`. | Use `query_items("SELECT * FROM c")` to read every item. Provision databases and containers separately. Use a separate reranking service if needed. |
| **[Throughput changes](#databaseproxybegin_replace_throughput).** `replace_throughput()` is replaced by `begin_replace_throughput()`. | Use the returned poller to wait for completion. Starting the change doesn't mean the new throughput is ready. |
| **[Options](#unsupported-settings).** vNext rejects some options that v4 accepted, even when set to `None` or `False`. | Remove unsupported options. Pass supported options by name. |
| **[Item IDs](#containerproxyexecute_item_batch).** An ID such as `a?b` worked in v4. In vNext, a batch read or `read_item()` by ID raises `CosmosHttpResponseError` with status 400. [`read_items()`](#containerproxyread_items) raises `ValueError`. | Check existing IDs before upgrading and choose different IDs for new items. To access an existing item, query for it with `SELECT *` and pass the full item, including `_self`, **and its partition key** to `read_item()`, `patch_item()` or `delete_item()`. |
| **[Deletes and response headers](#success-responses-expose-selected-headers).** Item, container and database deletes return an empty `CosmosDict` instead of `None`. Header names are lowercase when iterated, and only selected headers are available. | Don't use `result is None` to check success. Look up headers by name on the result. Lookups still ignore case. |
| **[Client settings](#cosmosclient-construction).** `read_timeout` has no direct replacement. Consistency and retry settings have also changed. | Choose whether to limit one HTTP attempt, a page fetch or the whole operation. Review the client settings rather than copying the v4 configuration. |
| **[Multi-region reads](#hedging-uses-one-threshold-not-progressive-threshold-steps).** By default, an eligible slow read can send a second request to another region. Cross-partition queries and change-feed reads can't use hedging in vNext, even if the app enabled it in v4. The per-partition circuit breaker is also on by default. | Remove `threshold_steps_ms`. Use `excluded_locations` to keep a read out of a region. Review `AZURE_COSMOS_PPCB_ENABLED` if the app used `AZURE_COSMOS_ENABLE_CIRCUIT_BREAKER` in v4. |
| **[Service errors](#error-status-codes).** After recovery fails, three cases that surfaced as 404 or 403 in v4 now surface as 503. A missing order still returns 404. | Check `error.sub_status` before deciding whether to retry or report an order as missing. |
| **[Diagnostics, logging and tracing](#logging).** Response hooks and per-request HTTP traces are no longer available. A v4 log filter can drop every vNext summary, while expected 404s can trigger new warnings. | Review filters and alerts. Use `duration_ms` instead of `duration` on log records. Use `diagnostics_handler` for failure counts and slow successful calls. |

For the steps to update an existing customer app, see the
[migration guide](migration-guide.md).

## Rules shared across APIs

These rules apply across the API, on both the sync and async clients. API
sections don't repeat them. The examples use a customer app that stores orders
in the `orders` container.

In the signatures, `= ...` means the argument can be omitted.

<a id="unsupported-settings"></a>

### Options a call doesn't support

If the customer app shares a dictionary of options across calls, check which options
each call accepts. In vNext, turning an unsupported option off isn't the same
as removing it.

For example, the v4 sync client accepted this read. The v4 async client
already raised `TypeError`:

```python
order = orders.read_item(
    item="order-42",
    partition_key="customer-17",
    populate_query_metrics=False,
)
```

Both vNext clients raise `TypeError` even if the value is `False` or `None`.
Remove `populate_query_metrics` from the read:

```python
order = orders.read_item(
    item="order-42",
    partition_key="customer-17",
)
```

Pass options directly by name. Don't put them in `request_options` or
`feed_options`. List and query methods reject unsupported keywords before
returning a pager, so the error can occur before the app starts iterating.

<a id="options-removed-from-every-call"></a>

**Removed options and settings.** Remove unsupported keywords rather than
setting them to `None`. Check both `CosmosClient(...)` and
`CosmosClient.from_connection_string(...)` for client settings.

| Where to check | What to remove | What to use instead |
|---|---|---|
| Client or call | `retry_total`, `retry_connect`, `retry_read`, `retry_status`, `retry_backoff_factor`, `retry_backoff_max`, `retry_on_methods` | Only throttling retries can be tuned, on the client: `retry_throttle_total` and the [throttle retry threshold](#throttle-threshold). Leaving these out uses the client's retries; it doesn't turn retries off. |
| Client | `retry_on_status_codes`, `retry_mode`, `retry_fixed_interval`, `connection_retry_policy` | Remove these settings. vNext chooses which failures to retry and how long to wait. |
| `ConnectionPolicy` | `ConnectionRetryConfiguration` and `MaxBackoff` | Remove these fields and the `ConnectionRetryPolicy` import. The client retries failed connections itself. |
| `RetryOptions` | A fixed retry interval | Pass the wait limit by name, for example `RetryOptions(9, max_wait_time_in_seconds=30)`. |
| Client, call or `ConnectionPolicy` | `retry_write` or `ConnectionPolicy.RetryNonIdempotentWrites` | The client chooses which writes to retry. It can retry a write even when the first attempt may have reached the service. |
| Client or call | `connection_timeout` and `read_timeout`. On the client, also `request_timeout`. | See [Timeouts](#timeout-settings-are-explicit-about-their-scope). There's no direct replacement for `read_timeout`. |
| `ConnectionPolicy` | `ReadTimeout`, `DBAReadTimeout`, `RecoveryReadTimeout`, `RequestTimeout` and `DBAConnectionTimeout`, even set to their default values | Choose a [timeout](#timeout-settings-are-explicit-about-their-scope) for the connection, HTTP attempt or operation. |
| Client or call | `proxies` | A proxy for the whole process or runtime. See [`CosmosRuntime`](#cosmos-runtime). |
| Call | `stream` | Nothing. The client always returns the parsed result. |
| Client or call | `response_hook`, `raw_request_hook`, `raw_response_hook` | Read [headers and diagnostics](#response-headers-and-diagnostics) from the result. |
| Client or call | `logging_enable` | Set the level on [`azure.cosmos.diagnostics`](#logging) or the app's custom logger. |
| Client | `enable_diagnostics_logging` | Use [logging or `diagnostics_handler`](#logging). |
| Client | `network_span_namer` | Use `tracing_attributes` on the call to label its trace entries. There are no HTTP request entries to name in this preview. |
| Client or call | `user_agent`. v4 added it to the User-Agent header. | On the client, use `user_agent_suffix`. There's no per-call replacement. |
| Call | `pre_trigger_include`, `post_trigger_include` | Nothing. See [script APIs](#script-management-apis-not-available-in-vnext). |
| Client or call | `consistency_level`, `consistencyLevel` in `request_options` or `feed_options`, and an `x-ms-consistency-level` header in `initial_headers`. In v4, only `consistencyLevel` changed a read's consistency for that call; a per-call `consistency_level` raised `TypeError`, and the header was ignored. | On a read, use `read_consistency_strategy`; an unknown value raises `ValueError`. A consistency level doesn't map one-to-one to a read strategy, so vNext takes the strategy directly. Writes, batches and throughput calls reject `read_consistency_strategy`. See [read strategy](#read-consistency-strategy). |
| Call | `resource_token_expiry_seconds` | Nothing. See [users and permissions](#user-and-permission-apis-not-available-in-vnext). |

<a id="options-only-some-calls-accept"></a>

**Options only some calls accept.** "Yes" means the call accepts the option.
"No" means passing it raises `TypeError` on both clients.

| API | `availability_strategy` | `no_response` | `populate_query_metrics` | `session_token`, `session_capturing_disabled` | `max_item_count` |
|---|---|---|---|---|---|
| `list_databases`, `query_databases`, `list_containers`, `query_containers` | No | No | No | No | Yes |
| `ContainerProxy.read` | Yes | No | No | No | No |
| `DatabaseProxy.read` | No | No | No | No | No |
| Other database and container calls, and throughput calls | No | No | No | No | No |
| `create_item`, `upsert_item`, `replace_item`, `patch_item`, `execute_item_batch` | No | Yes | No | Yes | No |
| `read_item` | Yes | No | No | Yes | No |
| `read_items` | Yes | No | No | Yes | Yes |
| `query_items` | Yes | No | Yes | Yes | Yes |
| `query_items_change_feed` | No | No | No | Yes | Yes |
| `delete_item`, `delete_all_items_by_partition_key` | No | No | No | Yes | No |

| Option | Why only these calls accept it |
|---|---|
| `availability_strategy` | Only these calls can send a [hedged](#hedging-uses-one-threshold-not-progressive-threshold-steps) read. Accepting the option does not guarantee a second request. See [which reads qualify](#hedging-uses-one-threshold-not-progressive-threshold-steps) |
| `no_response` | The call setting overrides the client setting. In a [transactional batch](#containerproxyexecute_item_batch), it also affects reads. |
| `session_token`, `session_capturing_disabled` | Only item calls use session tokens. In vNext, `session_capturing_disabled=True` stops the client from saving tokens and sending saved ones. The call setting overrides the client setting. |
| `max_item_count` | Only these calls read results in pages. Sets the requested page size, not the total number of results. [`read_items()`](#containerproxyread_items) fetches all pages and returns one list. |

To get the saved item from [create, upsert or replace](#breaking-changes-at-a-glance),
pass `no_response=False` on the call or `no_response_on_write=False` on the client.

<a id="keyword-only-options"></a>

**Options are passed by name.** Only the main arguments, such as `body`,
`item` and `partition_key`, can be passed by position. Sync `query_items`
accepts only `query`, `parameters` and `partition_key` by position, in that
order. On the async client, pass everything after `query` by name.

<a id="error-status-codes"></a>

### Error status codes

The customer app saves `order-42` and immediately reads it back. Cosmos DB
returns a **session token** with the write. The token tells the service how
recent the next read must be so the app can see its own change.

If the region serving the read hasn't caught up, it can return `404` with
sub-status `1002`. A **sub-status** is a Cosmos DB code that explains the HTTP
status more precisely. In this case, `404` doesn't mean the order was deleted.

If the client can't recover, vNext reports **503 - Service Unavailable** for
the three cases below. An ordinary read of a missing order still raises
`CosmosResourceNotFoundError` with `404`.

| What the client couldn't do | v4: status / sub-status | vNext: status / sub-status |
|---|---|---|
| Read a version recent enough to satisfy the session token | `404 / 1002` | `503 / 20310` |
| Find an eligible region that would accept the write | `403 / 3` | `503 / 20311` |
| Recover after the service reported that the account wasn't found | `403 / 1008` | `503 / 20312` |

In v4, `except CosmosResourceNotFoundError` caught both a missing order and
`404 / 1002`. In vNext, that block still catches a missing order but doesn't
catch `503 / 20310`. Catch `CosmosHttpResponseError` next and check both `error.status_code`
and `error.sub_status`. Don't treat every `503` as a session problem or every
`403` as a region that can't accept writes.

```python
from azure.cosmos.exceptions import (
    CosmosHttpResponseError,
    CosmosResourceNotFoundError,
)

try:
    order = orders.read_item("order-42", partition_key="customer-17")
except CosmosResourceNotFoundError:
    order = None
except CosmosHttpResponseError as error:
    if (error.status_code, error.sub_status) == (503, 20310):
        print("Couldn't read the required version of order-42.")
    raise
```

The operation report can show `503` while an individual attempt shows the
original `404` or `403`. The attempt describes what the service returned.
The operation report describes the error the app received after recovery failed.

<a id="query-metrics"></a>

### Query metrics

The customer app lists seven orders for `customer-17`. The page is slow.
Did Cosmos DB spend most of that time running the query, or did the app
wait for several requests?

Set `populate_query_metrics=True` on `query_items()`. After each page fetch,
read `x-ms-documentdb-query-metrics` from the pager's response headers.
The service can report how many documents it examined, how many it returned
and how long it spent running the query.

```python
results = orders.query_items(
    query="SELECT * FROM c",
    partition_key="customer-17",
    max_item_count=5,
    populate_query_metrics=True,
)

for page in results.by_page():
    rows = list(page)
    headers = results.get_response_headers()
    print("Orders returned:", len(rows))
    print("Query metrics:", headers.get("x-ms-documentdb-query-metrics"))
    report = results.diagnostics
    if report is not None:
        print("Elapsed time (ms):", report.duration_ms)
        print("Known charge (RU):", report.request_charge)
```

| Question | Where to look |
|---|---|
| How much work did the service report? | `x-ms-documentdb-query-metrics`, when present. It can cover only part of a page that combines results from several partitions. |
| How long did the client take to fetch this page, including retries? | `results.diagnostics.duration_ms` |
| How much did this fetch cost? | `results.diagnostics.request_charge`. Query metrics don't break down the charge in request units (RU). See [how to measure the whole query](#request-charge). |

For a page fetched in one request from one partition, compare
`totalExecutionTimeInMs` in the header with `report.duration_ms`. If the
service reports 5 ms and the fetch took 200 ms, query execution alone
doesn't explain the delay. Check the [operation report](#response-headers-and-diagnostics)
for retries. The difference isn't a measurement of network time.

For a sorted query across partitions, a page can contain 40 orders while
`outputDocumentCount` in the header says 16. Count the rows in the page
for the number returned to the app. Use `report.request_charge` for the
known cost of the fetch.

<a id="populate-query-metrics-on-writes"></a>

Only `query_items()` accepts `populate_query_metrics` in vNext. Remove it
from other calls. The v4 sync client also accepted it by position on many
database, container and item calls. For example,
`orders.upsert_item(order, False)` set `populate_query_metrics=False`.
In vNext, use `orders.upsert_item(order)`.

<a id="timeout-settings-are-explicit-about-their-scope"></a>

### Timeouts

**Check existing `timeout` values before upgrading.** A write that succeeded
in v4 can now raise `CosmosClientTimeoutError` without any change to the
customer app. The timeout doesn't undo the write.

Suppose checkout sets `timeout=2` and Cosmos DB saves `order-42`, but the
response takes three seconds to arrive. With one attempt and no retries,
the same call can give these results:

| Where the app sets `timeout=2` | v4 | vNext |
|---|---|---|
| On `CosmosClient`, sync or async | The client setting didn't limit this write. The call succeeded after three seconds. | The call raises `CosmosClientTimeoutError` after about two seconds. |
| On `create_item()`, sync | The call raised `CosmosClientTimeoutError` only after the response arrived at three seconds. | The call raises `CosmosClientTimeoutError` after about two seconds. |
| On `create_item()`, async | The call succeeded after three seconds. | The call raises `CosmosClientTimeoutError` after about two seconds. |

Before repeating checkout, read the order and check whether the intended
change was already applied.

**Choose a time limit for the operation or page fetch**

The customer app normally allows ten seconds for an operation. At checkout,
it can wait only five seconds to save `order-42`.

```python
from azure.cosmos import CosmosClient

client = CosmosClient(endpoint, credential=credential, timeout=10)
orders = client.get_database_client("sales").get_container_client("orders")
order = {"id": "order-42", "customerId": "customer-17", "status": "draft"}
orders.create_item(order, timeout=5)
```

`timeout` is measured in seconds. The five seconds cover the whole create
operation, including any container lookup, retry waits and repeat attempts.
If the first attempt and the wait use four seconds, the next attempt has about
one second left, not another five. Omitting `timeout` or passing `None` uses
the client's default.

<a id="database-list-page-timeout"></a>

| What the app calls | What `timeout=5` covers |
|---|---|
| `create_item()` or `read_item()` | Five seconds for the operation, not five seconds per attempt. |
| `query_items()` or a listing | Five seconds for each page fetch. Two page fetches can take more than five seconds together. If the client skips empty responses to find the next page, those requests share the same five seconds. |
| `read_items()` | Five seconds for the entire call. The client may fetch several pages internally, but the app gets one list. |

To limit one part of the operation, use `ConnectionPoolOptions` on
[`CosmosRuntime`](#cosmos-runtime). Set `connection_timeout` to limit how
long it takes to open a connection, `data_http_request_timeout` for one data
request attempt or `metadata_http_request_timeout` for one metadata request
attempt. None replaces the timeout for the whole operation.

| Value on a call | v4 | vNext |
|---|---|---|
| `timeout=0` | `CosmosClientTimeoutError` | Same. No time remains. |
| `timeout=-1` | `CosmosClientTimeoutError` | `ValueError`. A negative duration isn't valid. |
| `timeout=True` or `timeout=False` | Accepted `True`; treated `False` as zero. | `TypeError`. Pass a number of seconds instead. |
| `database.read(request_options={"timeout": 2})` | The nested value didn't limit the read. | `TypeError`. Use `database.read(timeout=2)`. |

When `create_container()` creates a global secondary index (GSI) and the app
identifies the source container by ID, vNext uses one time limit for reading
the source and creating the index. v4 didn't apply `timeout`
to the source read, so a call that succeeded in v4 can now time out.

<a id="response-headers-and-diagnostics"></a>

### Response headers, diagnostics and logging

A customer app shows seven orders for `customer-17`. The page loads slowly.
How long did the app wait for the orders? How much did the query cost?
Did the client have to try again?

The app uses one `CosmosClient` to read and update orders in the `orders`
container, partitioned by `/customerId`. Start with one order, then look at
what changes when the app reads several pages.

**Inspect one order read**

```python
order = orders.read_item(item="order-42", partition_key="customer-17")
headers = order.get_response_headers()
print("ETag:", headers.get("etag"))
print("Response charge (RU):", headers.get("x-ms-request-charge"))

report = order.diagnostics
if report is not None:
    print("Elapsed time (ms):", report.duration_ms)
    print("Operation charge (RU):", report.request_charge)
    print("Request attempts:", report.request_count)
```

**Response headers** are values returned with the response, such as the
order's ETag and the request charge. A **request unit (RU)** measures the
work Cosmos DB did. `get_response_headers()` was available in v4
and is still available in vNext.

**Diagnostics** are a new report from vNext about the operation. The report
can include several requests, even though the app called `read_item()` only
once. The customer app gets the report even when logging is off.

Read these values from `order`, not from a shared client. If the app reads
`order-43` before it finishes processing `order-42`, the second read could
overwrite v4's `client_connection.last_response_headers`.
The headers on `order` still describe `order-42`.

<a id="request-charge"></a>

**Measure the whole query, not just the last page**

`query_items()` returns a **pager**, an object that fetches results in groups
called pages. Creating the pager doesn't fetch a page. Before the first fetch,
`get_response_headers()` is empty and `diagnostics` is `None`.

Read the report inside the loop, before the next fetch replaces it:

```python
results = orders.query_items(
    query="SELECT * FROM c",
    partition_key="customer-17",
    max_item_count=5,
)

for page in results.by_page():
    orders_on_page = list(page)
    report = results.diagnostics
    if report is not None:
        print(len(orders_on_page), "orders; charge (RU):", report.request_charge)
```

Here's one possible result:

| Page | Orders returned | Charge for this fetch |
|---|---:|---:|
| First | 5 | 2.84 RU |
| Second | 2 | 2.72 RU |

In this example, the two fetches cost **5.56 RU** together. Count each fetch
once, not once per order. A final fetch can cost RUs without returning another
page, so a loop over returned pages can miss that charge. To include those
fetches, use `diagnostics_handler` to [group reports by query](#query-reports).
Don't also add the charges from the loop. A missing charge means unknown,
not zero.

**Why can the header and diagnostics show different charges?**

Suppose the service asks the client to slow down (**429 - Too Many Requests**).
That attempt reports 0.75 RU. The client tries again and gets the page for
1.50 RU.

| Where the app looks | Charge | What it describes |
|---|---:|---|
| `results.get_response_headers()["x-ms-request-charge"]` | 1.50 RU | The charge returned with the page. |
| `results.diagnostics.request_charge` | 2.25 RU | The known charges for both attempts to fetch that page. |

Don't add the two values together. The report already includes the successful
attempt. If an attempt didn't report a charge, the known cost can be incomplete.

**Find out what happened when a call failed**

If another app deleted `order-42`, there's no order result to inspect.
Read the report from the exception instead:

```python
from azure.core.exceptions import ServiceRequestError, ServiceResponseError
from azure.cosmos.exceptions import CosmosClientTimeoutError, CosmosHttpResponseError

try:
    order = orders.read_item(item="order-42", partition_key="customer-17")
except (CosmosHttpResponseError, CosmosClientTimeoutError, ServiceRequestError, ServiceResponseError) as error:
    if isinstance(error, CosmosHttpResponseError):
        print("Activity ID:", error.headers.get("x-ms-activity-id"))
    report = getattr(error, "diagnostics", None)
    if report is not None:
        print(report)
    raise
```

For a service error or a failed batch (`CosmosBatchOperationError`), read
`error.headers`, not `error.get_response_headers()`. A timeout or connection
failure can leave the customer app with a report but no HTTP response.

Use the report's properties in application code:

| Property | What it tells the customer app |
|---|---|
| `operation_name` | Which operation ran, such as `read_item`. |
| `duration_ms` | How long the operation or page fetch took, in milliseconds. This isn't just the time the service spent processing a request. |
| `status_code`, `sub_status_code` | The HTTP result and a more specific Cosmos DB code, when available. |
| `activity_id` | The request identifier to include in a support request, when available. |
| `request_count` | How many request attempts the client attributed to this operation or page fetch. Can be `None`, for example after a timeout. |
| `request_charge` | The known cost of the operation or page fetch in RUs. `None` means the charge is unknown. A charge of `0` is a known value. |

**Don't subtract one from `request_count` to calculate retries.** The first
order read can require account, container and partition lookups, yet report
one attempt for the item read. Conversely, `get_throughput()` can make several
different requests without retrying any of them.

For troubleshooting, print the report. Look for `retried` under `routing` and
inspect `attempts`. The report can omit attempts. If `retried` is missing or
`null`, the retry status is unknown. Don't parse the printed text in application
code. Its format can change.

**Collect reports across the customer app**

Instead of adding a print statement to every read, pass a function to the
shared client:

```python
from azure.cosmos import CosmosClient
from azure.cosmos.diagnostics import CosmosDiagnostics

def observe(report: CosmosDiagnostics) -> None:
    print(report.operation_name, report.duration_ms, report.request_charge)

client = CosmosClient(endpoint, credential=credential, diagnostics_handler=observe)
```

Use a regular `def` function for both sync and async clients, not `async def`.
The handler runs before the customer app gets the result or exception. Keep
it short. Its time isn't included in `duration_ms`, and on an async client
it blocks the event loop.

The handler receives a report for an operation or page fetch, not for every
HTTP request or every Python method call. Getting a container client and
creating a pager produce no reports. Fetching two pages can produce two reports.
If vNext rejects an argument before the operation starts, the handler doesn't run.

<a id="query-reports"></a>

**Keep two queries on the same client separate**

Suppose the customer app loads orders for two customers at the same time.
Both queries report `operation_name="query_items"`. A `ContextVar` lets each
async task give its own fetches a label. Set the label while reading the
results, not just while creating the pager.

```python
import asyncio
from contextvars import ContextVar

from azure.cosmos.aio import CosmosClient

query_label = ContextVar("query_label", default=None)

def observe_fetch(report):
    label = query_label.get()
    if label is not None and report.operation_name == "query_items":
        print(label, "fetch charge (RU):", report.request_charge)

async def load_orders(orders, customer_id, label):
    results = orders.query_items(
        query="SELECT * FROM c", partition_key=customer_id, max_item_count=5
    )
    token = query_label.set(label)
    try:
        return [order async for order in results]
    finally:
        query_label.reset(token)

async def load_both(endpoint, credential, database_id):
    async with CosmosClient(endpoint, credential=credential, diagnostics_handler=observe_fetch) as client:
        orders = client.get_database_client(database_id).get_container_client("orders")
        return await asyncio.gather(
            load_orders(orders, "customer-17", "first"),
            load_orders(orders, "customer-18", "second"),
        )
```

Add the charges for each label separately. If any fetch reports `None`,
the sum of the other charges is only a partial cost.

**Where else can the app find the report?**

| Call | Where to look |
|---|---|
| Item operations and reads of database or container properties | On the result. A successful delete returns an empty result that still has headers and diagnostics. |
| `create_database()`, `create_container()`, `replace_container()` | Pass `return_properties=True`. Read the headers and diagnostics from the properties returned alongside the client. |
| `get_throughput()` | On the returned settings. If the call returns `None`, use `diagnostics_handler` instead. |
| `begin_replace_throughput()` | On the final result from the poller. Its total already includes submission and status checks. Don't add the handler's charges again. A resumed poller starts a new total. |
| Queries, listings, the change feed and `read_feed_ranges()` | On the pager after each fetch. |
| Service or batch failure | On `CosmosHttpResponseError` or `CosmosBatchOperationError`. |
| Timeout or connection failure | Check `diagnostics` on `CosmosClientTimeoutError`, `ServiceRequestError` or `ServiceResponseError` when available. |

<a id="logging"></a>

**Check existing alerts before upgrading**

Suppose the customer sets alerts for failed reads that take more than a second. A
read takes 1,200 ms and fails with **503 - Service Unavailable**. A v4 filter
that checks `hasattr(record, "duration")` drops the vNext summary without
an error. The alert never fires. Reading `record.duration` directly can
raise `AttributeError` instead.

These are fields on Python **log records**, not on the diagnostics report:

| v4 log field | vNext log field |
|---|---|
| `duration` | `duration_ms`, still in milliseconds. |
| `sub_status_code` | `sub_status` on failure summaries only. The report still uses `sub_status_code`. |
| `status_code`, `activity_id` | Same names. Either can be `None` if no response arrived. |
| `operation_type` | Same name, but the value is the method name, such as `read_item` instead of `Read`. The report uses `operation_name`. |
| `url`, `verb`, `database_name`, `collection_name`, `resource_type`, `is_request` | Not present. vNext summarizes an operation or page fetch rather than logging each HTTP request and response. |

Check that `status_code` isn't `None` before comparing it with a number.
Neither the summary nor the report identifies the database or container.
If the customer app reads from both `orders` and `returns`, add a label in
the app to tell those reads apart.

**Check for new warnings even if the customer app never enabled Cosmos DB logging.**
If the app already collects Python log records at `WARNING`, a
missing order can now appear in its logs. To ignore only expected missing
orders, filter those reads rather than suppressing every failure.

**Choose between logging and the handler**

Use Python logging to spot failures and recoveries. Use `diagnostics_handler`
if the app also needs reports for ordinary successful reads.

| Outcome | Default `azure.cosmos.diagnostics` logger |
|---|---|
| Failed operation, including an order that wasn't found (404) | `WARNING` |
| Cancellation, or success after a retry, throttling or a switch to another region after failure | `INFO` |
| Ordinary success, even if the read was slow | No summary |

Set the logger to `INFO` to see recoveries, not a message for each retry.
Setting `azure.cosmos.diagnostics` to `ERROR` silences all these summaries,
including unexpected failures. If the customer app passes `logger` to
`CosmosClient`, set the level on that logger instead. Without a logging
handler on the logger or an ancestor that receives its records, nothing prints.

The client writes at most one summary per operation or page fetch and limits
how many summaries it logs. For failure counts or alerts on slow successful
reads, use `diagnostics_handler`. The logging limit doesn't apply to it.

<a id="success-responses-expose-selected-headers"></a>

**What changes when you migrate?**

| v4 | vNext |
|---|---|
| `response_hook` | Remove it. Read headers from the result or pager. For operation reports, use `diagnostics_handler`. The handler receives a report, not the response body and headers. |
| `client_connection.last_response_headers` | Removed. Use `get_response_headers()` on the result or pager for the operation you're measuring. |
| HTTP request and response logs, `raw_request_hook`, `raw_response_hook` | There's no direct replacement for inspecting or changing each HTTP request or response. Operation reports aren't HTTP logs. |
| `enable_diagnostics_logging`, `logging_enable` | Remove both. Passing either raises `TypeError`. |
| `logger` on an individual call | Pass `logger` only to `CosmosClient`. The same applies to `diagnostics_handler`. |
| Default logger `azure.cosmos._cosmos_http_logging_policy` | Configure `azure.cosmos.diagnostics`. |
| Mixed-case header names | Lookups still ignore case. Names are lowercase when you iterate over them. |
| Standard HTTP response headers such as `Date`, `Server` and `Content-Type` | Don't depend on them in successful responses. This preview exposes selected headers. `read_items()` exposes only the request charge when available. |

See the [README](../README.md#logging-diagnostics) for setup and examples.

<a id="sdk-set-headers"></a>

### Headers in `initial_headers`

A customer app lists orders for `customer-17`. Seven orders match the query,
but after the upgrade the app shows only five. The query hasn't changed.
Why are two orders missing?

The app passes `initial_headers` to `query_items()`. A header is a name and
value sent with an HTTP request. Here, `x-ms-max-item-count` asks Cosmos DB
to return at most five orders at a time. Each group of results is called a
**page**.

```python
results = orders.query_items(
    query="SELECT * FROM c",
    partition_key="customer-17",
    initial_headers={"x-ms-max-item-count": "5"},
)
first_page = list(next(results.by_page()))
```

v4 ignored the header, so all seven orders could fit on the
first page. vNext honors it. The first page can now contain at most five
orders, and the app stops before reading the rest.

**If the app needs all matching orders**, iterate over the results rather
than reading only the first page. Use the named argument `max_item_count`
to request a page size:

```python
results = orders.query_items(
    query="SELECT * FROM c",
    partition_key="customer-17",
    max_item_count=5,
)
for order in results:
    print(order["id"])
```

The client requests more pages as the app iterates. `max_item_count` limits
the size of each page, not the total number of orders. The service can return
fewer orders than requested on any page.

**How do client headers and call headers combine?**

In vNext, `headers` on `CosmosClient` supplies defaults across calls.
`initial_headers` applies only to the operation you pass it to. For example,
if the client sets `X-App-Mode: normal` and one `read_item()` call sets
`x-app-mode: comparison`, vNext sends `comparison` for that read and `normal`
for the next. v4 ignored the call's value and sent `normal` for both reads.
Header names aren't case-sensitive.

**Which headers should you check before upgrading?**

v4 accepted `initial_headers` on many calls but didn't send those values.
Some calls, such as `get_throughput()`, rejected the argument with `TypeError`.
vNext generally forwards custom headers, but it can replace or reject them
depending on the operation. The same rules apply to sync and async clients.

| Header | What happens in vNext | What to do |
|---|---|---|
| `x-ms-documentdb-is-upsert`, `x-ms-documentdb-isquery` | vNext rejects both with `TypeError` in client `headers` and per-call `initial_headers`. | Choose the operation by calling `create_item()`, `upsert_item()` or `query_items()`, not by setting a header. |
| `x-ms-offer-throughput` | On `create_container()`, this can change the provisioned throughput and cost. For example, a container that used 400 RU/s in v4 can get 1,000 RU/s in vNext if the header is `"1000"`. | Remove it from shared headers. Pass `offer_throughput=1000` only if the customer app needs that capacity. |
| `x-ms-max-item-count` | Sets the requested page size for `query_items()`, `query_items_change_feed()`, `list_databases()`, `query_databases()`, `list_containers()` and `query_containers()`. `execute_item_batch()` and `delete_all_items_by_partition_key()` reject it with `TypeError`. | Prefer `max_item_count`. On `query_items()`, `max_item_count=2` overrides a header of `"5"`. Without the argument, `"two"` or `"0"` raises `ValueError`. |
| `Content-Type` | The client sets it for queries. Item writes reject query media types such as `application/query+json` with `TypeError`, whether supplied as a header or as `content_type`. [`patch_item()`](#containerproxypatch_item) and `delete_all_items_by_partition_key()` reject any `Content-Type` header. | Let the client set the content type for each operation. |
| `If-Match`, `If-None-Match` | A condition can change a read result or stop a write. | Use `etag` and `match_condition` as shown in [Conditions](#conditional-requests). |
| `x-ms-consistency-level`, `x-ms-cosmos-read-consistency-strategy`, `x-ms-cosmos-intended-collection-rid` | vNext rejects these headers with `TypeError`. | Remove them. To choose read consistency, use `read_consistency_strategy` on calls that support it. |
| `x-ms-start-epk`, `x-ms-end-epk` | `query_items()`, `read_items()`, `query_items_change_feed()` and `delete_all_items_by_partition_key()` reject these headers with `TypeError`. | To read part of a container, pass `feed_range` to `query_items()` or `query_items_change_feed()`. |
| `Accept`, `Authorization`, `Cache-Control`, `User-Agent`, `x-ms-date`, `x-ms-version` | The client ignores the supplied values without raising an error and uses its own values. | Omit these headers. To add the app's name to `User-Agent`, set `user_agent_suffix` on `CosmosClient`. |

**Recommendation:** Review any shared header dictionary first. A header
that's useful for one operation can change another operation's result or
cause it to fail. Keep operation-specific settings on the call that needs them.

<a id="conditional-requests"></a>

### Conditions (`If-Match` and `If-None-Match`)

A customer opens draft order `order-42` on a laptop, then changes the delivery
address on a phone. The laptop still has the old address. If it saves its copy
of the entire order, it could undo the change made on the phone.

How can the customer app tell whether its copy is still current? Each time
Cosmos DB saves an order, it gives that version an identifier called an **ETag**.
When the app reads the order, it gets the ETag in `order["_etag"]`.

The app can use that ETag to ask Cosmos DB two different questions:

| What the app needs | HTTP condition | Python argument |
|---|---|---|
| Read the order only if it has **changed** since the last read. | `If-None-Match` | `match_condition=MatchConditions.IfModified` |
| Save the order only if it has **not changed** since the last read. | `If-Match` | `match_condition=MatchConditions.IfNotModified` |

In both cases, pass the ETag from the earlier read as `etag`. The named
arguments in these examples work in both v4 and vNext. The `orders` container
is partitioned by `/customerId`.

<a id="conditional-order-read"></a>

**Refresh the order without downloading the same version again**

The customer app on the laptop reads the order when the customer opens it:

```python
from azure.core import MatchConditions

order = orders.read_item(item="order-42", partition_key="customer-17")
```

When the customer refreshes the page, the app sends the ETag from that first read:

```python
result = orders.read_item(
    item=order["id"],
    partition_key=order["customerId"],
    etag=order["_etag"],
    match_condition=MatchConditions.IfModified,
)
if result:
    order = result
```

If the customer changed the address on the phone, the ETags differ. Cosmos DB
returns the updated order and its new ETag (**200 - OK**). If nothing changed,
Cosmos DB returns **304 - Not Modified**. The app gets an empty `CosmosDict` with response
headers, so it keeps the copy it already has. A missing order raises
`CosmosResourceNotFoundError` (**404 - Not Found**) instead. Don't display
the saved copy as if it were current after a 404.

<a id="conditional-order-replace"></a>

**Save the order without overwriting a newer version**

Even after a refresh, the customer could change the address again before the
laptop submits the order. That's why the app must put the version check on
the **write itself**.

```python
if order["status"] == "draft":
    submitted = {**order, "status": "submitted"}
    result = orders.replace_item(
        item=order["id"],
        body=submitted,
        etag=order["_etag"],
        match_condition=MatchConditions.IfNotModified,
        no_response=False,
    )
    print(result["status"])
```

Cosmos DB checks the ETag as part of the replacement. If it still matches,
Cosmos DB saves the submitted order. If the phone saved a newer address, the
replacement raises `CosmosAccessConditionFailedError` (**412 - Precondition
Failed**). That attempt didn't overwrite the newer order.

Read the order again and check whether it's still a draft. If it is, apply
the status change to the latest copy. Don't just put the new ETag on the old
copy: that would let the old address overwrite the new one.

**Which calls support each condition in vNext?**

| Call | Condition | What happens |
|---|---|---|
| `DatabaseProxy.read()`, `ContainerProxy.read()`, `read_item()` | `If-None-Match` | If the ETag matches, the result is empty (304). Otherwise, the call returns the current properties or item if it exists. |
| `replace_item()`, `patch_item()`, `delete_item()` | `If-Match` | A stale ETag raises 412. A missing item raises 404. |
| [`upsert_item()`](#containerproxyupsert_item) | `If-Match` | A stale ETag raises 412 **if the item exists**. If it was deleted, the upsert can create it again. Use `replace_item()` if a deleted order must stay deleted. |
| `replace_container()`, `delete_container()`, `delete_database()` | `If-Match` | A stale ETag raises 412. Use the container's or database's own ETag. It doesn't tell you whether the orders inside changed. |
| [`execute_item_batch()`](#containerproxyexecute_item_batch) | `if_match_etag` on individual entries, not the whole batch | A stale ETag on an existing item raises `CosmosBatchOperationError` (412) and rolls back that batch attempt. |

**What if the customer app doesn't have an ETag?**

- On `read_item()`, pass `match_condition=MatchConditions.IfMissing` without
  `etag` to check whether the order exists. An existing order returns an empty
  `CosmosDict` (304). A missing order raises 404. To get the order itself,
  omit both arguments.
- On `upsert_item()`, `MatchConditions.IfPresent` doesn't mean "update only."
  The upsert can still create a missing order. Use `replace_item()` instead
  if the order must already exist.

`MatchConditions.IfPresent` uses `If-Match: *` and `MatchConditions.IfMissing`
uses `If-None-Match: *`. vNext rejects `IfPresent` on `read_item()` and
`IfMissing` on item updates and deletes with `TypeError`.

To create an order only if it doesn't already exist, use `create_item()` or a
batch `create` entry. Neither accepts an ETag condition. If the same ID already
exists in that partition, the create fails with **409 - Conflict**.

**What changes when you migrate?**

| If the customer app... | v4 | vNext | What to do |
|---|---|---|---|
| Sets `If-None-Match` in `initial_headers` on `read_item()`, `ContainerProxy.read()` or `DatabaseProxy.read()` | Ignored the header and returned the item or properties even when the ETag matched. | Returns an empty result (304) when the ETag matches. | Keep the saved copy on 304. |
| Sets `If-Match` in `initial_headers` on `replace_item()`, `upsert_item()`, `patch_item()`, `delete_item()`, `replace_container()`, `delete_container()` or `delete_database()` | A stale ETag didn't stop the write. | A stale ETag on an existing resource raises 412. An upsert can still create a missing item. | Read the current resource and decide whether the change still applies. |
| Supplies a condition the call doesn't support | Could complete the operation without enforcing the check. For example, `delete_container()` and `delete_database()` could delete the resource even when `MatchConditions.IfModified` was supplied and the ETag matched. | Raises `TypeError` before sending the request. This includes conditions on creates, queries, `read_items()` and change feed calls. | Use only the combinations in the support table. To delete an unchanged resource, pass its ETag with `MatchConditions.IfNotModified`. |
| Supplies different ETags or incompatible conditions through named arguments and `initial_headers` on a call that accepts a condition | Ignored the header and used the named arguments. | Raises `TypeError` before sending the request. | Supply the condition once, preferably through `etag` and `match_condition`. |

<a id="lost-write-response"></a>

**What if Cosmos DB saved the change but the response was lost?**

The customer app calls `replace_item()` **once** to submit `order-42`.
Cosmos DB saves the order, but the response is lost. vNext can automatically
resend the write with the original ETag. The first attempt already changed
the ETag, so the second attempt fails with 412. Nobody else has to edit the
order for this to happen.

Without `If-Match`, if another app marks the order `shipped` before the retry,
the retry can overwrite that change with the earlier `submitted` copy.

With the original ETag, `upsert_item()` and `patch_item()` can also raise 412
after a successful first attempt. A retried `delete_item()` can return 404
because the first attempt already deleted the order. Before repeating the
business operation, check what was saved.

For this kind of lost response, the v4 sync client could raise
`ServiceResponseError` without resending the write by default. The v4 async
client could resend it.

<a id="hedging-uses-one-threshold-not-progressive-threshold-steps"></a>

### Hedging

A customer opens `order-42`. The customer app normally reads orders from East US,
but today East US is slow. West US can also serve the read. Should the app wait
for East US to fail before trying West US?

**Hedging** lets the client send the same read to a second region while the first
request is still in progress. The app makes one call and gets one result. This
can reduce how long the customer waits, but the extra request can consume
additional request units (RUs).

Suppose the account has two readable regions, East US and West US, and the app
prefers them in that order. The app uses one client and sets a 100-millisecond
delay for this order read:

```python
order = orders.read_item(
    item="order-42",
    partition_key="customer-17",
    availability_strategy={"threshold_ms": 100},
    timeout=2,
)
```

Here's one possible sequence:

| Time since the read started | What happens |
|---|---|
| 0 ms | The client sends the read to East US. |
| 100 ms | East US hasn't answered. The client sends the same read to West US without waiting for East US to fail. |
| 140 ms | West US returns the order. The app can display it without waiting for East US. |

If East US had returned the order after 80 ms, the client wouldn't have needed
the second request. If West US instead returned a temporary error such as
**503 — Service Unavailable**, the original request could still succeed.

`threshold_ms` sets **when to try a second region**. `timeout=2` gives the
**whole read two seconds to finish**. The second request doesn't get a fresh
two seconds. If only one region can serve the read, for example because the app
excluded West US, there's nowhere to send a second copy.

To keep a read out of a region, use `excluded_locations`. Leaving the region out
of `preferred_locations` isn't enough. If the app lists only East US, a slow read
can still be sent to West US.

Hedging is different from retrying a failed request. Turning hedging off doesn't
turn off retries or prevent the client from switching regions after a failure.

**Which operations can send a second request?**

| Operation | v4, with hedging enabled | vNext |
|---|---|---|
| `read_item()` | Yes. | Yes. |
| `query_items()` with one complete partition key | Yes. | Yes. Each page request can send one extra request, so a query with several pages can send several. |
| `query_items()` across partitions | Yes. | No. A cross-partition query can already send several requests. Hedging each one could multiply that work. Passing `availability_strategy` doesn't change this. |
| `read_items()` | Yes. | Only when the client can issue a point read for one requested item in a physical partition using its complete partition key. If two requested items share that physical partition, the client reads them together and doesn't hedge that grouped request. |
| `query_items_change_feed()` | Yes. | No. Passing `availability_strategy` on the call raises `TypeError`. Enabling it on the client doesn't hedge the change feed. |
| `ContainerProxy.read()` to read container properties | No. | Yes. The delay is fixed at 1.5 seconds. `threshold_ms` doesn't change it, but `True` and `False` still turn hedging on and off. |
| Item writes such as `create_item()` | Could hedge when `retry_write` was positive and another region could accept the write. | No. Remove `retry_write`; passing it raises `TypeError`. A failed write can still be retried. |

**What changes when you migrate?**

| If the customer app… | v4 | vNext | What to do |
|---|---|---|---|
| Omits `availability_strategy` on `CosmosClient` | Hedging was off unless the account had per-partition automatic failover. On those accounts, the default delay was 500 ms. | Hedging is on by default for eligible reads when at least two regions can serve them. | To avoid an extra request just because a read is slow, set `availability_strategy=False`. Check the environment setting below too. |
| Sets `availability_strategy=True` on `CosmosClient` | Used a 500 ms delay. | Also uses 500 ms. This can be shorter than the delay when the setting is omitted. | Use `True` for 500 ms or set `availability_strategy={"threshold_ms": 100}` for 100 ms. |
| Uses `threshold_steps_ms` to try more regions | Could send a third or later request after additional delays. | Sends at most one extra request for a hedged read. `threshold_steps_ms` raises `TypeError`. | Remove `threshold_steps_ms`. Keep `threshold_ms` to control when the second request starts. |
| Passes a decimal `threshold_ms`, such as `100.5`, or other keys in the dictionary | Accepted the decimal and ignored unknown keys. | Raises `TypeError` for both. | Use a positive whole number for `threshold_ms`, such as `100`. Remove any other keys. |
| Sets `availability_strategy=False` on `CosmosClient` or on a call | Didn't turn hedging off on accounts with per-partition automatic failover. | Turns hedging off unless `AZURE_COSMOS_HEDGING_ENABLED=true` overrides it. | Check the environment variable if the behavior differs from the code. `true` or `false` overrides the on/off setting, not which operations qualify. |

Cosmos DB can also turn hedging off for an account. When it does, neither the
code nor the environment variable can turn it back on.

**How long does vNext wait if the app doesn't set a delay?**

For an eligible item read with `availability_strategy` omitted on both the
client and the call, vNext waits half the configured timeout, with a minimum
of 500 ms and a maximum of one second. Without a configured timeout, it waits
one second.

| Read timeout | Default delay before trying the second region |
|---|---|
| `timeout=3` | 1 second |
| `timeout=1.4` | 700 ms |
| `timeout=0.8` | 500 ms |
| `timeout=0.4` | The read times out before the default 500 ms delay elapses. |

The 500 ms minimum applies only to the **calculated default**, not to an
explicit `threshold_ms`. That's why the first example can try West US after
100 ms.

On a new client, the first call may also need to look up the container. That
lookup waits 1.5 seconds before trying a second region, whatever `threshold_ms`
says. If the lookup is slow, the first order read can take longer than later ones.

On an individual read, omitting `availability_strategy` or passing `None`
inherits the client setting. Passing `True` uses the client's configured delay,
or 500 ms if the client has none. For example, if the client uses 150 ms,
`True` on the read keeps 150 ms. An empty dictionary `{}` instead selects 500 ms.

For more examples, see
[Cross Region Hedging](../README.md#cross-region-hedging-availability-strategy).

## Client setup and navigation

<a id="cosmosclient-construction"></a>

### `CosmosClient(...)`

A customer app displays and updates orders throughout the day. Each request
uses the same Cosmos DB account but may access a different order. The app
creates one `CosmosClient` at startup and reuses it until shutdown so requests
can share connections.

The client needs the account address (`endpoint` in this example) and a
`credential`, such as a Microsoft Entra credential or an account key. The
client also holds settings that apply across requests, such as which regions
to prefer and how long to wait for a response.

In this example, one application server uses one client to access the `orders`
container in the `sales` database. The container is partitioned by `/customerId`.

```python
from azure.cosmos import CosmosClient

with CosmosClient(endpoint, credential=credential) as client:
    database = client.get_database_client("sales")
    orders = database.get_container_client("orders")

    order = orders.read_item(item="order-42", partition_key="customer-17")
    print(order["status"])
```

`get_database_client()` and `get_container_client()` give the app objects it
can use to work with the named database and container. They don't check that
either exists. In vNext, `read_item()` is the first line in this example that
contacts Cosmos DB.

The `with` block closes the client when the example finishes. In a long-running
app, keep the client open across customer requests and finish outstanding
operations before closing it at shutdown. Other clients that share the
[runtime](#cosmos-runtime) can continue working. For async code, import
`CosmosClient` from `azure.cosmos.aio`, use `async with` and call
`await orders.read_item(...)`.

**If your app checks access at startup**

Legacy Python v4 contacted Cosmos DB while creating the sync client or entering
`async with`. vNext checks the arguments locally and waits until the first
operation to contact Cosmos DB. Creating the client can catch an unsupported
setting, but it doesn't prove that the account is reachable or that the
credential works.

If the app must be able to read orders before it starts accepting traffic,
read a known order at startup and handle failures there. Reading the container's
properties alone doesn't prove the app can read its orders.

See [`from_connection_string`](#cosmosclientfrom_connection_string) for the
full list of shared settings.

**Credentials and connections**

| If your app… | Legacy Python v4 | vNext (v5 preview) | What to do |
|---|---|---|---|
| Reads an account key from a file | Tolerated spaces, line breaks and straight quotes in an otherwise valid key. | These extra characters can cause `ValueError` on the first request. | Pass the key exactly as Azure issued it. `key.strip()` removes surrounding whitespace, not quotes or spaces inside the key. |
| Passes `{"masterKey": key_bytes}` | Accepted a key as bytes in the dictionary. | Raises `TypeError` when the app creates the client. | Pass the key as text, for example `credential=key_bytes.decode()`. |
| Uses resource tokens or permission lists to limit each user's access | Accepted `resourceTokens`, `permissionFeed` and lists of permissions. | Rejects them with `ValueError`, even if the dictionary also contains `masterKey`. | Use a supported Microsoft Entra credential or account key. Review how the app enforces each user's permissions before switching. An account key doesn't preserve those restrictions. |
| Passes `connection_mode="Direct"` | Accepted the setting but still used the gateway. | Raises `ValueError`. Only Gateway mode is supported. | Omit `connection_mode` or pass `"Gateway"`. |
| Configures a proxy, certificate or custom transport on the client | Accepted `proxies`, `proxy_config`, `connection_verify`, `ssl_config`, `connection_cert` and `transport`. | Raises `TypeError`, even for `None`. Moving these settings to `ConnectionPolicy` doesn't restore support. | Remove the arguments. If your deployment depends on them, resolve that requirement before migrating. There's no equivalent client setting in vNext. |
| Sends a request after closing the client | Raised `ValueError`. | Raises `RuntimeError`. | Don't reuse a database or container object after its client closes. |

**Reads, writes and regions**

Suppose the app saves `order-42` and immediately displays it. Two separate
settings matter: whether the **write returns the saved order** and, if the app
makes a **separate read**, how recent that read must be.

| If your app… | Legacy Python v4 | vNext (v5 preview) | What to do |
|---|---|---|---|
| Reads the result of `create_item()`, `replace_item()` or `upsert_item()` | Returned the saved item by default. | Returns an empty `CosmosDict` by default. The write can succeed without returning the order. | Set `no_response_on_write=False` on the client to restore the previous default, or pass `no_response=False` on just the calls that need the saved item. |
| Sets `consistency_level` | Accepted it by name. The sync client also accepted `CosmosClient(endpoint, key, "Session")`. | Raises `TypeError`. Only the account URL and credential can be passed by position. | Use `read_consistency_strategy` by name. The values don't map one-to-one. See [choosing how reads see recent writes](#read-consistency-strategy). |
| Passes a single region name, a set or a list containing blank names | Could ignore an invalid value. For example, `excluded_locations="East US"` didn't exclude East US. | Raises `TypeError` for a single string, a set or a non-string entry, and `ValueError` for a blank name. | Pass a list or tuple of nonempty names, even for one region: `excluded_locations=["East US"]`. The same rule applies to `preferred_locations`. |
| Sets `enable_endpoint_discovery` or `multiple_write_locations` | Accepted both options. | Rejects both with `TypeError`, even for `False` or `None`. | Remove them, including explicit `EnableEndpointDiscovery` or `UseMultipleWriteLocations` settings on `ConnectionPolicy`. The client discovers the account's regions and uses its write configuration. Preferring a region doesn't make it writable. |
| Relies on the default behavior when an item read is slow | Sending a second copy of the read to another region was off by default. | For eligible reads, this is on by default when another region can serve the read. A second request can cost additional request units. | Set `availability_strategy=False` to turn it off. To change the delay, use `availability_strategy={"threshold_ms": 100}`. See [hedging](#hedging-uses-one-threshold-not-progressive-threshold-steps). |
| Controls how many extra regional requests run at once | Accepted `availability_strategy_executor` on sync and `availability_strategy_max_concurrency` on async. | Manages these requests itself and tries at most one additional region for a hedged read. | Remove both arguments and `threshold_steps_ms`. There's no sequence of additional regions to schedule. |

**Timeouts and retries**

If Cosmos DB returns **429 — Too Many Requests**, it's asking the app to wait
before trying again. The number of retries, the time spent waiting between
retries and the total time available to finish the operation are different
settings.

| If your app… | Legacy Python v4 | vNext (v5 preview) | What to do |
|---|---|---|---|
| Sets `connection_timeout`, `request_timeout` or `read_timeout` | Accepted these client options. | Rejects them. A limit for one connection or request attempt is different from a deadline for the whole operation. | Use `timeout` in seconds for the operation or page fetch, including retries and waits. For a connection or one HTTP attempt, see [timeout settings](#timeout-settings-are-explicit-about-their-scope). |
| Sets `retry_throttle_backoff_max` | Used this value for the combined wait between 429 retries. | Renamed it to `throttle_retry_wait_threshold_seconds`. The old name raises `TypeError`. | For a nonzero value, keep the same number of seconds. The [wait threshold](#throttle-threshold) isn't a deadline for the whole operation. |
| Sets a throttle retry count or wait threshold to `0` | Treated zero as unset and fell back to another setting or the retry policy's defaults (9 retries and 30 seconds). | Uses zero as supplied. | To stop at the first 429, set `retry_throttle_total=0`. A wait threshold of zero doesn't turn retries off. |
| Sets `retry_total` or `retry_backoff_max` | Also used these for 429 retries when the corresponding throttle-specific setting was absent or zero. | Rejects both. The client manages connection retries. | Keep any nonzero throttle-specific setting. Otherwise, move a nonzero `retry_total` to `retry_throttle_total` and a nonzero `retry_backoff_max` to `throttle_retry_wait_threshold_seconds`. These settings apply to 429 responses only. See [removed options](#options-removed-from-every-call). |

**Headers and diagnostics**

| If your app… | Legacy Python v4 | vNext (v5 preview) | What to do |
|---|---|---|---|
| Sets `If-Match` or `If-None-Match` in client-wide `headers` | Sent the condition with requests for different items. | Raises `TypeError`. An ETag identifies one version of one item, not every order the client accesses. | Put the condition on the operation that needs it. See [conditional requests](#conditional-requests). |
| Sets a custom `User-Agent` | Could replace the header. | Builds the header itself and rejects `user_agent_overwrite`. | Use `user_agent_suffix="customer-orders"`. Use at most 25 characters: ASCII letters, digits, `-`, `_`, `.` or `~`. |
| Sets `tracing_attributes` on the client | Applied those labels to individual HTTP requests. | Records operations rather than individual HTTP requests and rejects this client option. | Pass `tracing_attributes` on the operation. For an operation or page-fetch report, use [`diagnostics_handler`](#response-headers-and-diagnostics) on the client. |

To manage session tokens in the customer app, see
[`session_capturing_disabled`](#session-capturing-disabled). To control how
vNext handles invalid UTF-8 in responses, set `utf8_decoding_mode` to `"Strict"`
(reject invalid text, the default) or `"Lossy"` (replace invalid text).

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

| Client setting | Accepted values |
|---|---|
| `retry_throttle_total` | An integer from 0 to `2**32 - 1` |
| `throttle_retry_wait_threshold_seconds` | Zero or more seconds, including fractions, below `2**64` when converted to `float` |
| `timeout` | Zero or more seconds, including fractions, below `2**64` when converted to `float`. Zero means no time is left. |

Both clients check these settings at construction. All three accept `None`.
A value of the wrong type, including `True`, raises `TypeError`; a value out
of range or not finite raises `ValueError`.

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
In vNext, a stale `If-Match` prevents deletion and `If-None-Match` raises
`TypeError`.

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
| vNext checks `If-Match` in `initial_headers`; v4 ignored it. Both versions check `etag` with `MatchConditions.IfNotModified`. | A stale ETag raises 412. |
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

To [refresh the order only if it changed](#conditional-order-read), pass
`order["_etag"]` with `MatchConditions.IfModified`. Keep the saved copy on
304, not on 404.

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
| Sets a conditional header in `initial_headers` | Ignored the header. | Checks `If-None-Match` and rejects `If-Match` with `TypeError`. | Use [Conditions](#conditional-requests) to refresh a saved order or protect a write. |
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

The customer app needs to show `customer-17` their open orders. The `orders`
container groups orders by `/customerId`. What happens if the app loses
the customer ID and passes `partition_key=None`?

**The query can return every customer's open orders.** Passing `None` is
like omitting the key. The SQL below filters by status, not customer.
In contrast, a [new change feed](#containerproxyquery_items_change_feed)
uses `partition_key=None` to select only the JSON `null` key.

```python
if customer_id is None:
    raise ValueError("customer_id is required")

results = orders.query_items(
    "SELECT * FROM c WHERE c.status = @status",
    parameters=[{"name": "@status", "value": "open"}],
    partition_key=customer_id,
)

for order in results:
    print(order["id"])
```

`query_items()` checks the arguments and returns an object you can loop
over. The client starts fetching results when you start the loop. On the
async client, call `query_items()` without `await` and use `async for` to
read the results.

**Which customers can the query include?**

Suppose the app runs the same SQL without supplying a customer ID and
the query needs to read across partitions.

| Client | What happens without `enable_cross_partition_query`? |
|---|---|
| v4 sync | Reading the results fails with HTTP 400. The app had to pass `enable_cross_partition_query=True` to allow the query. |
| v4 async | The query already returns matching orders across customers. |
| vNext sync and async | Both return matching orders across customers. Passing `enable_cross_partition_query`, even as `False`, raises `TypeError`. |

Check sync queries **even if the app never passed the flag**. If the app
used `False` to prevent a query from crossing partitions, don't just remove
it. Check that the customer ID is present and pass the full partition key.

| What the app needs | What to pass |
|---|---|
| Only `customer-17`'s orders | `partition_key="customer-17"` |
| Only orders whose `customerId` is JSON `null` | `partition_key=NullPartitionKeyValue` from `azure.cosmos.partition_key` |
| All of `customer-17`'s regions if the container uses a hierarchical key of `/customerId` followed by `/region` | Pass `partition_key=["customer-17"]`. For just the west region, pass the complete key `partition_key=["customer-17", "west"]`. |
| One section of the container for a report | Pass a `feed_range` from [`read_feed_ranges()`](#containerproxyread_feed_ranges). Combining it with a non-`None` partition key raises `ValueError`. |

Don't save a physical partition ID. It can become invalid when Cosmos DB
splits the partition. vNext rejects `partition_key_range_id` and headers
such as `x-ms-documentdb-partitionkeyrangeid` with `TypeError`.

**What fails when the app calls `query_items()`?**

| Input | vNext behavior |
|---|---|
| Omitted query or `query=None` | Raises `TypeError`. In v4, either could read the whole container. To do that deliberately, use `query_items("SELECT * FROM c")`. An empty or whitespace-only SQL string raises `ValueError`. |
| A parameter missing `value` or containing an extra field | Raises `ValueError`. Pass [query parameters](#database-query-parameters) as a list or tuple of dictionaries, each with exactly `name` and `value`. |
| `max_item_count=0` | v4 accepted zero. vNext raises `ValueError`. Omit the option or request a positive page size. |
| `max_item_count="2"` or `enable_scan_in_query="yes"` | Raises `TypeError`. Use `2` or `True`. |

<a id="query-limits"></a>

**Which limit should the app change?**

Suppose the customer app now needs a report across all customers. Cosmos DB can
divide the container into sections called **physical partitions**. The number
of partitions the query reads, the number of results the client keeps in
memory, and the number of results the app gets per page are different limits.

| Setting | What it controls |
|---|---|
| `max_fan_out` | How many physical partitions a new query can read. The default is 100. `None` and `0` also mean 100. If the query needs 150, reading the results fails with `CosmosHttpResponseError` (HTTP 400, substatus `20118`) before the first item. Pass `max_fan_out=150` if that cost is intentional. This doesn't set how many requests run at once. |
| `max_buffered_query_window` | How many results certain cross-partition queries can hold while combining results. The default is 1,000. `None` uses the default; `0` sets the limit to zero. Exceeding it raises `ValueError` during iteration. |
| `max_item_count` | How many results to request per page. A page can contain fewer. Setting it to `10` doesn't stop the query after ten orders. |

`max_fan_out` counts the partitions the query needs, not every partition
in the container. For example, `WHERE c.customerId = 'customer-17'` can
narrow the query enough for `max_fan_out=1` to succeed. That doesn't remove
the `DISTINCT` limit below.

For cross-partition vector search, hybrid search and unordered `DISTINCT`,
use `TOP` or `OFFSET ... LIMIT`. Count both skipped and requested rows.
`OFFSET 1000 LIMIT 1` needs a window of at least 1,001 even if only three
orders match. Raising the window doesn't remove the need for a limit.
For `GROUP BY`, the window counts groups, not orders, and `TOP` isn't required.

In v4, the default vector search limit was 50,000. The hybrid search limit
still defaults to 1,000, but v4 counted only the rows requested. vNext
also counts the rows skipped by `OFFSET`.

Unset `AZURE_COSMOS_MAX_ITEM_BUFFER_VECTOR_SEARCH` and
`AZURE_COSMOS_HYBRID_SEARCH_MAX_ITEMS`. Either variable makes `query_items()`
raise `ValueError` even for `SELECT * FROM c`. Set `max_buffered_query_window`
on the individual query instead.

**What if the report needs every order status?**

In v4, `SELECT DISTINCT VALUE c.status FROM c` could return every status
across partitions. In vNext, reading that query raises `ValueError` unless
you supply a complete `partition_key` or change the SQL. A SQL filter or
just the first part of a hierarchical key isn't enough.

To get **all** statuses, choose the query that returns the shape the app needs:

| Example result | Query |
|---|---|
| `"open"` | `SELECT DISTINCT VALUE c.status FROM c ORDER BY c.status` |
| `{"status": "open"}` | `SELECT c.status FROM c GROUP BY c.status` |
| `{"status": "open", "customerId": "customer-17"}` | `SELECT c.status, c.customerId FROM c GROUP BY c.status, c.customerId` |

The `ORDER BY` approach works with `SELECT DISTINCT VALUE` on one field
sorted by that same field. Without `VALUE`, sorting by `c.status` alone
doesn't remove the limit. Adding `TOP` can leave statuses out.

`GROUP BY` doesn't guarantee sorted results. More than 1,000 groups raises
`ValueError` by default, rather than returning just the first 1,000. Raise
`max_buffered_query_window` if you expect more groups.

**Where does the client prepare the query?**

A query plan tells the client how to combine results from different
partitions. Keep `query_plan_mode="LocalPreferred"` (the default) unless
you need the Cosmos DB gateway to prepare the plan. Then use `"GatewayOnly"`.

**Can the app stop after one page and resume later?**

Use `pages = results.by_page()`. After processing a whole page, save
`pages.continuation_token` **before requesting the next page**. This token
marks where to resume. Pass it unchanged to `by_page(continuation_token=token)`
with the same SQL, parameters and partition key or feed range.

- **After upgrading:** Start cross-partition queries again, with or without
  `ORDER BY`. Don't reuse a v4 continuation token in vNext.
- **To start over:** Create a new query without `continuation`. A blank
  token raises `ValueError`. Calling `by_page(None)` on a query created
  with a saved token resumes from that token.
- **For queries that can't resume:** Some cross-partition queries, such
  as `GROUP BY`, can return rows but raise `ValueError` when the app asks
  for a token while more rows remain. Keep reading from the same iterator.
  See [Resume a query](migration-guide.md#resume-a-query).
- **If the app limits token size:** `continuation_token_limit=1` asks the
  service for a 1,024-byte limit. It doesn't cap the size of a token the
  client creates to track progress across partitions.

To include charges for requests that returned no orders, see
[Measure the whole query, not just the last page](#request-charge).

**Sync and async signatures.** The sync client returns `CosmosItemPaged`;
the async client returns `CosmosAsyncItemPaged`. See
[Options are passed by name](#keyword-only-options).

```python
def query_items(
    self,
    query: Union[str, dict[str, Any]],
    parameters: Optional[Union[list[dict[str, object]], tuple[dict[str, object], ...]]] = None,
    partition_key: PartitionKeyType = None,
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

The customer's checkout app saves orders in the `orders` container. The
fulfillment app needs to know when an order is created or updated. Instead of
searching through every order repeatedly, fulfillment can read the **change
feed**, which tells it what has changed since its previous read.

#### What changed from v4?

| What the app did in v4 | What to do in vNext |
|---|---|
| Passed `partition_key=None` to read all customers. | Omit the partition key. `None` now selects only JSON `null`, unlike `query_items()`. `NullPartitionKeyValue`, `""`, `0` and `False` could also read the whole container in v4. Each now selects its own key. |
| Read `order["id"]` in `LatestVersion` mode. | Read `change["current"]["id"]`. For `order["_lsn"]`, use `change.get("metadata", {}).get("lsn")` when available. `AllVersionsAndDeletes` already returned change records in v4. |
| Looped over `by_page()` until there were no more changes, then slept. | Loop over the feed directly to catch up, then sleep. `by_page()` keeps polling, so the app might never reach the sleep and can keep spending request units on an idle container. |
| Saved `orders.client_connection.last_response_headers["etag"]` to resume later. | `last_response_headers` is gone. After a direct loop finishes, save `feed.get_response_headers()["x-ms-continuation"]`. After processing a whole page, save `pages.continuation_token`. Don't use the vNext `etag` header as a continuation token. |

#### How does fulfillment check for new orders?

A **continuation token** records where to resume. If fulfillment normally
catches up between reads, process the available changes, save the token and
wait ten seconds before checking again:

```python
import time

token = load_token()  # None on the first run
while True:
    options = {"start_time": "Beginning"} if token is None else {"continuation": token}
    feed = orders.query_items_change_feed(**options)
    for change in feed:
        process_order(change["current"])
    token = feed.get_response_headers()["x-ms-continuation"]
    save_token(token)
    time.sleep(10)
```

The app supplies `process_order`, `load_token` and `save_token`. Store the
token somewhere that survives a restart. On the async client, use `async for`
and `await asyncio.sleep(10)`.

Direct iteration skips empty pages and stops once all selected ranges report
no more changes. **Don't save the header token after an early `break`.** It
can point past orders the app hasn't processed yet.

If fulfillment fails before saving, it repeats everything since the last
save. If orders arrive faster than it can process them, it might never reach
`save_token()` or `sleep()`. For a large backlog or a busy feed, save after
each page instead.

#### How does fulfillment save progress one page at a time?

```python
feed = orders.query_items_change_feed(
    start_time="Beginning",
    partition_key="customer-17",
    max_item_count=100,
)
pages = feed.by_page()
page = next(pages)

for change in page:
    process_order(change["current"])

save_token(pages.continuation_token)
```

Save the token **after the entire page succeeds**, even for an empty page.
One partition can be empty while another has ten orders waiting. The app
decides when to request the next page and how long to wait between idle reads.
Make sure processing the same order twice doesn't ship it twice.

Resume on the same container with `orders.query_items_change_feed(continuation=load_token())`.
The token restores the mode and partition key or feed range. Omit `start_time`.
Supplying a different mode, key or range raises `ValueError`; v4 could ignore
the conflicting setting.

`max_item_count` and `timeout` apply to each page, not the entire feed. After
a timeout, restart from the last token the app saved. For the latest page's
cost, check `feed.get_response_headers().get("x-ms-request-charge")`.

If the same range returns three empty HTTP 200 pages without advancing,
direct iteration raises `DecodeError`. Start a new feed with
`continuation=error.continuation_token`. Normal idle responses don't count.

#### Which changes does fulfillment need?

Suppose checkout creates `order-42` for `customer-17` with status `Created`,
then changes its status to `Paid` before fulfillment reads the feed.

| Mode | What fulfillment receives |
|---|---|
| `LatestVersion` (default) | One order with status `Paid`. Intermediate updates aren't guaranteed, and deletes aren't reported. |
| `AllVersionsAndDeletes` | The creation, the update and, if checkout later deletes the order, the deletion. This mode requires continuous backup and only covers the backup retention period. |

For a delete (`change["metadata"]["operationType"] == "delete"`), `current`
can be empty or missing. Look for the order ID in `change["metadata"]["id"]`
or, if absent, `change["previous"]["id"]`.

Creating the feed doesn't send a request. A new feed defaults to
`start_time="Now"`, which skips existing history. `AllVersionsAndDeletes`
must start at `"Now"`. For `LatestVersion`, use `"Beginning"` to include
existing orders or pass a [datetime with a time zone](migration-guide.md#5-restart-the-change-feed-and-save-new-continuation-tokens)
to start at a specific time.

#### Which customers should fulfillment read?

Changes are ordered within a partition key, not across customers. For a new
feed on a container partitioned by `/customerId`, choose one of these options:

| Argument | Orders included |
|---|---|
| Omit `partition_key`, `feed_range` and `partition_key_range_id` | All customers. |
| `partition_key="customer-17"` | Only orders for `customer-17`. |
| `partition_key=None` or `partition_key=NullPartitionKeyValue` | Orders where `customerId` is JSON `null`. |
| `partition_key=NonePartitionKeyValue` | Orders where `customerId` is missing. |
| `feed_range=...` | Orders in the specified portion of the container. |
| `partition_key=["customer-17"]` on a container partitioned by `/customerId` then `/region` | Orders for `customer-17` across all regions. |

If a new feed covers more than 100 physical partitions, the first read fails
by default with HTTP 400 (substatus `20118`). Set [`max_fan_out=150`](#query-limits)
to allow up to 150 partitions. This limits the partitions covered, not
simultaneous requests. `None` and `0` use the default. Resuming from a token
skips this check. v4 didn't expose this setting.

#### What else changes when migrating from v4?

| v4 | vNext |
|---|---|
| The app saved a v4 continuation token. | A v4 token or raw service ETag raises `ValueError`. [Restart the feed and save new tokens](migration-guide.md#5-restart-the-change-feed-and-save-new-continuation-tokens). |
| Resuming after the container was deleted and recreated raised `ValueError`. | Handle `CosmosHttpResponseError`. HTTP 400 with a container mismatch means the old token can't resume the new container. Don't discard a token just because a read returned HTTP 503. |
| `continuation=""` could start a new feed. | Empty or whitespace-only tokens raise `ValueError`. Omit `continuation` to start a new feed deliberately. |
| `max_item_count=0` or `max_item_count="2"` was accepted. | `0` raises `ValueError`; `"2"` raises `TypeError`. Pass a positive integer or `-1` to let the service choose. |
| The sync client accepted positional arguments. | Both clients require named arguments. |
| `availability_strategy` and `content_type` were accepted. | Both raise `TypeError`. Remove them. |

`is_start_from_beginning` and `partition_key_range_id` remain deprecated. Use
`start_time="Beginning"` and `feed_range` respectively.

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
| vNext checks `If-Match` in `initial_headers` and rejects `If-None-Match` with `TypeError`. | Use `create_item()` to create only or `replace_item()` to update only. See [Conditions](#conditional-requests). |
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

In the [conditional replacement example](#conditional-order-replace), the
customer app submits `order-42` without overwriting a newer delivery address.
The `orders` container is partitioned by `/customerId`, so `replace_item()`
gets `"customer-17"` from `body["customerId"]`. Unlike `read_item()`, it
doesn't require a separate `partition_key` argument.

If no order exists at that ID and partition key, `replace_item()` raises
`CosmosResourceNotFoundError` (404). It never creates a missing order.

| If your app… | Legacy Python v4 | vNext (v5 preview) | What to do |
|---|---|---|---|
| Reads the saved order from the result | Returned the saved order by default. | Returns an empty `CosmosDict` by default. Response headers are still available. | Pass `no_response=False` to get the saved order. To return saved items by default for item writes that support it, set `no_response_on_write=False` on `CosmosClient`. |
| Passes `partition_key` separately | Raised `TypeError`. The partition key came from `body`. | Accepts `partition_key`. If omitted, vNext still takes it from `body`. | Omit it for code that works in both versions. If you pass it, use the same value as in `body`. It doesn't move the order to another partition. |
| Passes `item={"id": "order-42"}` | Raised `KeyError` because the dictionary lacked `_self`, the item's address in Cosmos DB. | Uses `id` when `_self` is absent. | For code that works in both versions, pass `item=order["id"]`. Keep the customer ID in `body`. |
| Sets `If-Match` in `initial_headers` or uses `If-None-Match` | Neither prevented the replacement. | Checks `If-Match` and rejects `If-None-Match` with `TypeError`. | See [how to protect a replacement](#conditional-order-replace). |

<a id="recreated-order"></a>

**If an order is deleted and recreated:** Both versions use `_self` when you
pass the full dictionary returned by `read_item()` as `item`. The old `_self`
still points to the deleted order, so the replacement fails with 404. If you
pass the ID instead, it can select the new order under the same partition key.
The original ETag prevents the app from overwriting that new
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
| Sets `If-Match` in `initial_headers` or uses `If-None-Match` | Neither prevented the delete. | Checks `If-Match` and rejects `If-None-Match` with `TypeError`. | Use the saved ETag with [`MatchConditions.IfNotModified`](#conditional-requests). |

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

The customer's `order-42` contains two units of a product. `customer-17` adds
one more. The app wants to change the quantity from **2 to 3** without
having to supply the whole order.

```python
result = orders.patch_item(
    item="order-42",
    partition_key="customer-17",
    patch_operations=[{"op": "incr", "path": "/quantity", "value": 1}],
)
print(result["quantity"])  # 3
```

`incr` adds to the stored value. If Cosmos DB saves the change but the reply
is lost, calling the same code again can take the quantity from **3 to 4**.
The client can't tell whether a new call means "retry the first change" or
"add another unit" unless the app identifies the change.

**What changed from v4?**

In v4, Cosmos DB applied the increment directly. In vNext, an unfiltered
`incr`, `add`, `remove` or `move` runs **client-side** by default. The
client reads and replaces the whole order, even if only one field changes.

**To have Cosmos DB apply the patch directly, as in v4, pass
`patch_strategy="ServerSide"`.** Prefer it when many workers update the
same counter or when apps in different write regions update different
fields of the same order. The service accepts at most 10 operations and
doesn't use tracking IDs. If the reply is lost, don't repeat an increment
unless you know it wasn't applied.

For example, East US adds a unit while West US marks `order-42` as shipped.
Cosmos DB can [merge server-side patches to different fields](https://learn.microsoft.com/azure/cosmos-db/partial-document-update#document-level-vs-path-level-conflict-resolution).
A whole-order replacement doesn't offer that guarantee. East US might not
yet see the West US change when it checks the order's version. With the
default conflict policy, one change can be lost. Two patches to the
**same** field can still conflict.

**Why can a busy counter return HTTP 412?**

Here's what happens when the client applies the increment:

| Step | What happens to `order-42` |
|---|---|
| 1. Read | The client reads quantity `2` and the order's ETag, a value that identifies the version it read. |
| 2. Change | The client changes the quantity to `3` and adds a tracking ID to the order's `_azsdkPatchTracking` field. |
| 3. Save | The client replaces the order only if its ETag still matches. If another write got there first, the client reads the order again and tries the change against the newer version. |

Larger orders and repeated reads and replacements can cost more request
units. If other workers keep changing the order, the client can exhaust
its retries and raise `CosmosAccessConditionFailedError` (HTTP 412)
**even if the app didn't supply an ETag**.

For this unfiltered increment without an app-supplied ETag, wait briefly
before retrying with the same saved tracking ID while the entry is retained.
If the app supplied a filter or an ETag, check why the condition failed
before deciding whether to try again.

<a id="patch-tracking-id"></a>

**How does the app retry without adding another unit?**

If the app may need to retry, create and save a UUID before the first call.
A UUID is a unique ID for **one change**, not for the order. Instead of
the first example, suppose the app saved this ID with the customer's request:

```python
tracking_id = "c8f7b650-e885-4ca8-9154-c8c8f751adab"

result = orders.patch_item(
    item="order-42",
    partition_key="customer-17",
    patch_operations=[{"op": "incr", "path": "/quantity", "value": 1}],
    patch_tracking_id=tracking_id,
)
```

| What happens next | What the app should do |
|---|---|
| The reply is lost and the app retries the same increment. | Pass the same ID. While the order still contains that ID, the client skips the increment. If nothing else changed, the quantity stays at `3`. |
| The customer asks for another unit. | Create and save a new ID. Reusing the first one can silently skip the new change, even if the patch operations differ. |
| Another app changes the order before the retry. | Expect the order as the client just read it, not a copy of the first response. The client checks the tracking ID before the ETag, so a stale ETag doesn't turn an already applied change into a 412. |

The client generates an ID for a client-side increment if the app doesn't
supply one. A separate call without that ID is a new increment. For timeouts
and async cancellation, see
[Retry a write without applying the same change twice](migration-guide.md#retry-a-write-without-applying-the-same-change-twice).

`_azsdkPatchTracking` is stored **on the item**. It can appear in reads,
queries that return the whole order and change feed records. Apps that
reject unknown fields may need to allow it. Preserve it when replacing or
upserting the order. For how long the client keeps each ID, see
[Write retries](../README.md#write-retries).

If the app excludes the write region, even the first call with an app-supplied
ID can raise `ServiceResponseError` because another region's copy may be behind.

**Where does the patch run?**

Passing a tracking ID doesn't force client-side execution.

| `patch_strategy` | Without a SQL filter | With a SQL filter |
|---|---|---|
| Omitted | Same as `"Auto"`. | Server-side. |
| `"Auto"` | Server-side for up to 10 `set` or `replace` operations, unless a `set` appends to an array with `/-` or the patch changes both a parent and a child path, such as `/address` and `/address/city`. Otherwise, client-side. | Uses the same rule. If it would choose client-side, the call fails with HTTP 400. |
| `"ServerSide"` | Cosmos DB applies up to 10 operations. | Same limit. Cosmos DB checks the filter. |
| `"ClientSide"` | The client reads, changes and replaces the item. | Raises `ValueError` before sending a request. |

**Omitting the strategy isn't the same as passing `"Auto"` when there's
a filter.** To add one unit only while the order is open, add
`filter_predicate="FROM c WHERE c.status = 'open'"` and omit `patch_strategy`
or choose `"ServerSide"`. Explicit `"Auto"` fails for this increment.
If the order is no longer open, Cosmos DB rejects the filtered patch with
`CosmosAccessConditionFailedError` (HTTP 412) and changes nothing.

Don't remove a condition just to fit more than 10 changes into one call.
In v4, more than 10 operations failed. In vNext, an unfiltered patch with
more than 10 operations runs client-side by default.

**What if the reply is lost?**

The client can resend an unfiltered `set` or `replace` that's safe to
repeat. Setting `/status` to `"paid"` twice gives the same result only
if nothing else changes in between. If another app changes `"paid"` to
`"shipped"`, retrying an unconditional `set` can change
it back to `"paid"`. To update only the version the app read, pass
`etag=order["_etag"]` and `match_condition=MatchConditions.IfNotModified`.

When the outcome is unknown, the client won't automatically resend a
server-side patch that has a filter or contains an operation that's unsafe
to repeat. See [Lost write responses](#lost-write-response).

**What else changes for existing apps?**

| Input | vNext behavior |
|---|---|
| `patch_operations=[]` or a tuple | v4 accepted both. vNext raises `ValueError` for an empty list and `TypeError` for a tuple. Skip the call if there's nothing to change. Otherwise, pass a nonempty list of dictionaries. |
| `item={"id": "order-42"}` | v4 raised `KeyError`. vNext uses `id` if the dictionary has no `_self` link. Pass the correct partition key: another customer can have an order with the same ID. |
| `content_type`, even `None`, or `Content-Type` in `initial_headers` | Raises `TypeError`. Remove the option or header. The client sets the content type. |
| `filter_predicate=" "` | v4 accepted whitespace. vNext returns HTTP 400. Omit the filter or pass `""` for no condition. |
| `If-Match` or `If-None-Match` in `initial_headers` | vNext enforces `If-Match` and rejects `If-None-Match` with `TypeError`. It also rejects `MatchConditions.IfModified` with an ETag (`TypeError`), which v4 ignored. Without an ETag, both versions raise `ValueError`. See [Conditional requests](#conditional-requests). |

**Return value.** Unlike `create_item()`, `upsert_item()` and `replace_item()`,
`patch_item()` still returns the updated item by default. A missing order
raises `CosmosResourceNotFoundError` (HTTP 404). With `no_response=True`,
the result is an empty `CosmosDict`. `result.patch_tracking_id` is available
either way and returns the ID as a string, or `None` if the patch didn't use one.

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
