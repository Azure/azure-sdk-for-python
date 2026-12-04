# Python Cosmos DB SDK - Public API changes for review

This document covers customer-visible API decisions. **v4** is the previous
major release of the Azure Cosmos DB Python SDK. **vNext** is the release
under review.

## Summary for reviewers

### What this release is

vNext is a **preview** of the next major version of the Azure Cosmos DB
Python SDK, version `5.0.0b1`. It uses the
same `azure-cosmos` package. Customers get the preview only if they ask for
it; an ordinary `pip install -U azure-cosmos` keeps them on v4, which stays
the supported stable release. The API in this preview may still change
before general availability.

The [conflict APIs](#conflicts) (`list_conflicts`, `query_conflicts`,
`get_conflict` and `delete_conflict`) are not in this preview. They are
planned for general availability.

[User and permission APIs](#user-and-permission-apis-omitted-in-vnext) and
[stored procedures, triggers and user-defined function management](#script-apis-omitted-in-vnext)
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
| Proxy, certificate and transport options are removed (`proxies`, `connection_verify`, `transport`, and others), and proxies set in the environment are ignored by default | Apps behind a corporate proxy or using a private certificate authority | For a proxy, set `HTTPS_PROXY` and also set `AZURE_COSMOS_CONNECTION_POOL_IS_PROXY_ALLOWED=true` for the whole process, or pass `runtime=CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=True))` to selected clients. Custom certificate and transport settings have no replacement in this preview. [Details](#cosmosclient-construction) |
| General retry options are rejected (`retry_total`, `retry_backoff_max`, `retry_connect`, `retry_read`, `retry_fixed_interval`, `connection_retry_policy`) | Apps that tune or replace retry behavior | Use `retry_throttle_total` and the [throttle retry threshold](#throttle-threshold) for throttling retries only. |
| `retry_throttle_backoff_max` is renamed | Apps that set it | Use `throttle_retry_wait_threshold_seconds` with the same value. [Details](#throttle-threshold) |
| `enable_endpoint_discovery` and `multiple_write_locations` are rejected | Apps that turn off region discovery or multi-region writes | Remove them; the SDK picks regions from the account settings. Preferred and excluded regions still work. [Details](#cosmosclient-construction) |
| Resource-token authentication is removed | Apps that give their users limited access with resource tokens | Use account keys or Microsoft Entra credentials. [Details](#cosmosclient-construction) |
| `consistency_level` is removed, on the client and on each call | Apps that choose a consistency level | Use `read_consistency_strategy` with `Default`, `Eventual`, `Session`, `LatestCommitted` or `GlobalStrong`. `BoundedStaleness` has no equivalent; `LatestCommitted` is not a substitute. [Details](#read-consistency-strategy) |

**Changes that affect every API**

| Change | Who is affected | What to do instead |
|---|---|---|
| Unsupported options on an operation raise `TypeError` naming the option, before any request is sent | Apps passing options an operation no longer supports | Remove the option. The `CosmosClient` constructor rejects the removed settings listed above but still ignores other unknown names. [Details](#unsupported-settings) |
| A bad argument raises `TypeError` when its type is wrong and `ValueError` when its value is wrong | Apps that catch one specific exception for bad input | For example, `timeout="5"` raises `TypeError` and `timeout=0` raises `ValueError`. Fix the argument, or catch both. |
| `retry_write` and `availability_strategy` take effect only on some item calls | Apps that pass them on every call | Elsewhere, omit them or pass `None` (or `False` for `availability_strategy`). [Details](#item-only-options) |
| Headers in `initial_headers` are now passed on with the request; v4 did not pass them on | Apps that pass `initial_headers` | Check that each header is one you want the service to receive. Headers the SDK also sets, such as `User-Agent`, keep the SDK's values; `Content-Type` does only on queries and patch. [Details](#sdk-set-headers) |
| An If-Match or If-None-Match condition raises `TypeError` on calls where the service does not check it, and when two conditions conflict | Apps that pass a condition the service ignored, for example If-Match on a read | Remove the condition. Conditions keep working where the service checks them. [Details](#conditional-requests) |
| Raw request and response hooks are removed, on the client and on each call | Apps that inspect or change raw HTTP traffic | Use `response_hook`, tracing or diagnostics. [Details](#raw-pipeline-hooks-are-removed) |
| `read_timeout` is removed, on the client and on each call | Apps that limit how long a read waits for data | Use the overall `timeout`. [Details](#timeout-settings-are-explicit-about-their-scope) |
| `threshold_steps_ms` in `availability_strategy` is rejected | Apps that set a different delay for each extra region | Use one `threshold_ms` delay. [Details](#hedging-uses-one-threshold-not-progressive-threshold-steps) |
| `network_span_namer` is rejected | Apps that rename tracing spans | Remove it; spans keep the name `cosmosdb.request`. [Details](#request-attempt-spans-retain-customer-tracing-attributes) |
| The async `response_hook` takes two arguments | Async apps with a one-argument hook | Add the second argument. [Details](#response-hook-rules) |
| Response headers may not keep their original names, and `x-ms-cosmos-sdk-diagnostics` can appear | Apps that read raw response headers or check them against an allowlist | Don't rely on header spelling; allow the new entry. [Details](#success-responses-expose-selected-headers) |
| Partitionless containers and system-defined partition keys are not supported | Apps using very old containers | Stay on v4 or migrate the data. [Details](#older-containers-need-their-existing-partition-key-representation) |

### Decisions requested

1. **Keep rejecting `retry_connect` and `retry_read`?** Recommendation: yes. [Details](#cosmosclient-construction)
2. **Keep rejecting custom retry policies?** Recommendation: yes. [Details](#cosmosclient-construction)
3. **Keep accepting If-Match on `upsert_item`?** The service checks it only when the item already exists; for a new item, the upsert creates it even with a stale ETag. Recommendation: keep it, as in v4, and document the limit. [Details](#conditional-requests)

Decisions about a single API are marked in that API's section.

## Contents

- [Summary for reviewers](#summary-for-reviewers)
- [Client setup and navigation](#client-setup-and-navigation)
  - [`CosmosClient(...)`](#cosmosclient-construction) - Creating a Cosmos client
  - [`CosmosClient.from_connection_string`](#cosmosclientfrom_connection_string) - Connection-string client creation
  - [`CosmosClient.get_database_client`](#cosmosclientget_database_client) - Getting a database client from properties
- [Account and database operations](#account-and-database-operations)
  - [`CosmosClient.get_database_account`](#cosmosclientget_database_account) - Removed; use `azure-mgmt-cosmosdb`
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
  - [`ContainerProxy.scripts`](#containerproxyscripts) - Removed script navigation
  - [`ContainerProxy.is_system_key`](#containerproxyis_system_key) - Excluding the public system-key property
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
  - [`DatabaseProxy.get_throughput`](#databaseproxyget_throughput) - Reading shared database throughput
  - [`DatabaseProxy.read_offer`](#databaseproxyread_offer) - Removed throughput alias
  - [`ContainerProxy.get_throughput`](#containerproxyget_throughput) - Reading dedicated container throughput
  - [`ContainerProxy.read_offer`](#containerproxyread_offer) - Removed throughput alias
  - [`DatabaseProxy.replace_throughput`](#databaseproxyreplace_throughput) - Changing shared database capacity
  - [`ContainerProxy.replace_throughput`](#containerproxyreplace_throughput) - Changing dedicated container capacity
- [Feed ranges and session consistency](#feed-ranges-and-session-consistency)
  - [`ContainerProxy.read_feed_ranges`](#containerproxyread_feed_ranges) - Discovering ranges for parallel order reads
  - [`ContainerProxy.get_latest_session_token`](#containerproxyget_latest_session_token) - Combining saved session tokens
  - [`ContainerProxy.feed_range_from_partition_key`](#containerproxyfeed_range_from_partition_key) - Getting a feed range for one customer's orders
  - [`ContainerProxy.is_feed_range_subset`](#containerproxyis_feed_range_subset) - Rejecting unsupported subset inputs
- [User and permission APIs removed in vNext](#user-and-permission-apis-removed-in-vnext)
- [Conflicts](#conflicts)
  - [`ContainerProxy.list_conflicts`](#containerproxylist_conflicts) - Listing unresolved conflicts
  - [`ContainerProxy.query_conflicts`](#containerproxyquery_conflicts) - Querying unresolved conflicts
  - [`ContainerProxy.get_conflict`](#containerproxyget_conflict) - Reading an unresolved conflict
  - [`ContainerProxy.delete_conflict`](#containerproxydelete_conflict) - Deleting a handled conflict
- [Script APIs removed in vNext](#script-apis-removed-in-vnext)
- [Shared customer-visible changes](#shared-customer-visible-changes)

## Client setup and navigation

<a id="cosmosclient-construction"></a>

### `CosmosClient(...)`

Creates a client for a Cosmos DB account and supplies default settings for later
operations. Both synchronous and asynchronous clients support account keys and
Microsoft Entra credentials. Constructing a client does not create an account,
database, or container, or establish permission to access every resource.

```python
client = CosmosClient(
    endpoint,
    credential=key,
    read_consistency_strategy="Session",
    preferred_locations=["East US"],
)
```

**Constructor signatures** (parameter names and defaults):

```python
# azure.cosmos
CosmosClient(url, credential, *, read_consistency_strategy=None, runtime=None, **kwargs)
# azure.cosmos.aio
CosmosClient(url, credential, *, read_consistency_strategy=None, availability_strategy=False, runtime=None, **kwargs)
```

Settings such as `preferred_locations`, `timeout`, and `retry_throttle_total`
are passed through `**kwargs`. Reuse the client for later operations. Entering
`with client:` on the sync client does not contact the account; setup waits
until an operation needs it. Entering `async with client:` waits for account
setup before running the block and can contact the account at that point.

**Supported credentials:** An account-key string, `{"masterKey": key}`, or a
Microsoft Entra token credential. A blank key raises `ValueError` during
construction. A credential of the wrong type, such as a number or a
non-string `masterKey`, raises `TypeError`. Passing an async token credential
to the sync client also raises `TypeError`; use the async client instead.

<a id="read-consistency-strategy"></a>

**Choosing how to read an item.** If the customer app creates `CosmosClient`
with `read_consistency_strategy="Session"`, its reads use `Session` unless a
read specifies another strategy. Passing `"Default"` on one read uses the
account's default for that read only. Omitting the option (or passing `None`)
on both the client and the read also uses the account default.

The accepted names are `Default`, `Eventual`, `Session`, `LatestCommitted`,
and `GlobalStrong`. An unknown name raises `ValueError`; a value other than a
string or `None` raises `TypeError`. `GlobalStrong` requires a Strong account with only one
write region. Writes do not accept a read strategy. The SDK rejects the old
`consistency_level` keyword and `consistencyLevel` request option, even when
set to `None`. Do not replace `BoundedStaleness` with `LatestCommitted`:
reading the latest data committed in one region does not bound how far it
can lag another region.

<a id="the-throttle-retry-threshold-is-not-a-hard-limit"></a>
<a id="throttle-threshold"></a>

**Throttle retry waiting threshold in seconds**

The customer app reads `order-42`. If the service returns HTTP 429 asking the
SDK to slow down, the customer wants to configure the waiting threshold used
for throttle retry decisions:

```python
client = CosmosClient(
    endpoint,
    credential=key,
    retry_throttle_total=3,
    throttle_retry_wait_threshold_seconds=1,
)
```

`retry_throttle_total=3` allows up to three throttle retries.
`throttle_retry_wait_threshold_seconds=1` supplies a one-second threshold
for ordinary throttle retry waiting. It does not request a one-second delay
before every retry or a one-second limit on the entire operation.

| Constructor keyword | Accepted values when set |
|---|---|
| `retry_throttle_total` | An integer from `0` through `2**32 - 1`. |
| `throttle_retry_wait_threshold_seconds` | Finite seconds from `0` up to, but not including, `2**64`. |
| `timeout` | Finite seconds from `1` up to, but not including, `2**64`. This is the default budget for an operation, not a retry delay. |

All three accept `None`. A value of the wrong type, including a boolean, raises
`TypeError`; an out-of-range value raises `ValueError`. The seconds limits apply
after conversion to `float`.

Replace `retry_throttle_backoff_max` with
`throttle_retry_wait_threshold_seconds`, keeping the same numeric value in
seconds. The new name identifies the purpose and unit; it does not change retry
timing. vNext still permits a final retry using remaining
overall operation time, so this threshold is not a strict cap on all waiting.

Both synchronous and asynchronous clients, including their
`from_connection_string` factories, reject the old name with `TypeError` and
point to the replacement, even when the old value is `None` or the new name
is also supplied. There is no deprecated alias.

**`retry_total` and `retry_backoff_max` are rejected in vNext.** In v4, both affected
connection retries as well as throttling; they are not
equivalent aliases for the throttle-specific settings. vNext sync/async
clients, including connection-string factories, raise `TypeError` on explicit
use, even for `None`, zero, or when a throttle-specific setting is also supplied.
Use `retry_throttle_total` and the [throttle retry threshold](#throttle-threshold) to
configure only throttling (`429`) retries. Zero remains an explicit value;
omission or `None` allows settings in `connection_policy.RetryOptions` or defaults to apply.
This does not restore the unsupported connection-retry controls.

**Fixed throttle retry delays are excluded in vNext.** The customer app supplies
`retry_fixed_interval=500` to request a 500-millisecond wait before each
permitted throttle retry. vNext raises `TypeError` during construction. Omit
this keyword, even when its value would be `None` or zero. The SDK sets the retry delay.

This applies to both synchronous and asynchronous clients, including clients
created with `from_connection_string`. A non-`None`
`connection_policy.RetryOptions.FixedRetryIntervalInMilliseconds` is
rejected too, so setting the delay through `connection_policy` does not bypass this rule. An unchanged policy with the default `None` remains usable.
Rejection happens before a connection is opened and does not change the supplied policy.

Neither the retry count nor the [throttle retry threshold](#throttle-threshold) sets a fixed delay.

**Connection/read retry counts are rejected in vNext.** The customer app supplies `retry_connect=0` and `retry_read=0` because it does not want
the connection-retry policy to repeat those failures. The SDK has no
equivalent pair of controls, so accepting the values would imply a guarantee
the SDK cannot provide.

vNext synchronous and asynchronous constructors, including their
`from_connection_string` factories, now raise `TypeError` when either keyword
is present. This includes `None`, zero and positive counts. The error
identifies the keyword and tells the customer to omit it.

**Recommendation:** Keep rejecting both keywords. Omitting them uses the SDK's
retries; it does not disable retries. The alternative is to support separate
limits so an app can stop retrying connection failures but still retry read
failures, or vice versa. An app that requires those limits cannot rely on vNext
to enforce them.

**Customer retry policies do not run on database requests.** If the customer app
passes `connection_retry_policy=app_policy`, both clients raise `TypeError`
during construction. Even `connection_retry_policy=None` is rejected. Both
clients also reject a non-`None` `connection_policy.ConnectionRetryConfiguration`.
The same rules apply to `from_connection_string`. Omitting the keyword and
leaving the policy field at `None` uses the SDK's retries, not the app's retry policy.

**Recommendation:** Keep rejecting custom retry policies rather than accepting
a policy that never runs. The alternative is to restore v4 support for running
the app's policy. Until then, apps that require their own retry decisions
cannot migrate by simply removing the policy.

**Resource-token authentication is not supported.** The SDK supports account
keys and Entra, not Cosmos resource tokens. vNext rejects resource-token
maps, permission feeds, and `resourceTokens` or `permissionFeed` fields with
`ValueError` during construction, including when supplied alongside `masterKey`.
A service-side HTTP 401 during listing still propagates as a service error.

Account keys and Entra credentials remain supported. Cosmos resource permissions
are not Entra role assignments; changing the credential does not automatically
preserve a resource-token application's access rules. Cosmos user and permission
APIs are listed individually in their own groups below.

**Client-level networking options are removed.** Suppose the customer app passes
`connection_verify="custom-ca.pem"` to trust a private certificate
authority. The SDK raises `TypeError` during construction; it does not accept
the file and then send the request without using it.

The same rule applies to `proxy_config`, `proxies`, `ssl_config`,
`connection_cert`, and `transport`, including values such as `None`, `True`,
or `{}`. The sync/async constructors and connection-string factories reject
these options. `ProxyConfiguration` and `SSLConfiguration`
are no longer public classes. Adding either field, or
`DisableSSLVerification`, to a `ConnectionPolicy` is rejected too.
Proxies set in the environment, such as `HTTPS_PROXY`, are now ignored by
default; v4 used them. To use one for every client in the process, also set
the environment variable `AZURE_COSMOS_CONNECTION_POOL_IS_PROXY_ALLOWED=true`.
To use it for selected clients only, pass
`runtime=CosmosRuntime.create(connection_pool=ConnectionPoolOptions(proxy_allowed=True))`
to those clients.

**Regional routing switches are excluded in vNext.** The customer app
configures the account's regions and multi-write capability. The SDK discovers
the endpoints and selects eligible destinations for requests; the client does
not offer separate switches to disable that discovery or multi-write routing.

The synchronous and asynchronous constructors raise `TypeError` for explicit
`enable_endpoint_discovery` or `multiple_write_locations`, including `True`,
`False`, and `None`, before opening a connection. The same
rule applies through `from_connection_string` and when explicitly assigning
`ConnectionPolicy.EnableEndpointDiscovery` or
`ConnectionPolicy.UseMultipleWriteLocations`, even to a v4 default value.

Omit these switches and leave those policy fields unset. An untouched policy
can still group supported settings. Preferred and excluded regions remain
supported, but are not replacements for the excluded switches.

<a id="first-use-initialization-deadlines"></a>

**Timeout on first use:** On both clients, the operation timeout includes time spent
waiting for client setup. For example, a read with `timeout=1` can time out
without sending a request while another read with `timeout=5` can still
proceed. Timing out does not cancel a synchronous credential callback.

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
| Passes a setting by position, such as `from_connection_string(conn_str, "Session")` | `TypeError`. Only the connection string may be passed by position; name every other setting. |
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
`5`, still raises `TypeError`. The message now lists what is accepted instead
of showing an internal Python error.

**Signature (same on both clients)**

```python
def get_database_client(
    self,
    database: Union[str, DatabaseProxy, Mapping[str, Any]]
) -> DatabaseProxy:
    ...
```

## Account and database operations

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

<a id="cosmosclientcreate_database"></a>

### `CosmosClient.create_database`

Creates a database and returns a `DatabaseProxy`, a local object for working
with that database. If the database already exists, the call raises
`CosmosResourceExistsError`, as before.

**Arguments**

| What changed | Why |
|---|---|
| Only `id` can be passed by position | v4 sync and v4 async had different rules; now they match |
| `session_token`, `populate_query_metrics`, `no_response` and `max_item_count` raise `TypeError`, even as `None` or `False` | v4 accepted them and they had no effect, so mistakes went unnoticed. v4 async already failed on `populate_query_metrics` |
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

**Timeouts**

| What changed | Why |
|---|---|
| `timeout` below 1 second raises `ValueError` | The Rust driver's shortest timeout is 1 second; vNext does not silently round up |
| Per-call `connection_timeout` raises `TypeError` | The Rust driver sets it once for all the client's connections |

Set `connection_timeout` in `ConnectionPoolOptions`. See the
[operation timeout](#database-create-operation-timeout) and
[per-call connection timeout](#per-call-connection-timeout).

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
| All settings must be named: `list_databases(max_item_count=2)`, not `list_databases(2)` | Only the v4 sync client accepted a positional value; the async client already required names. Both now match |
| `max_item_count` must be `-1` (the service chooses) or 1 to 2,147,483,647. `0` and larger numbers raise `ValueError` when the method is called; `True` raises `TypeError` | v4 treated `0` as "not set" and sent `True` and larger numbers to the service as is. The service rejects page sizes above 2,147,483,647 with a 400, which v4 callers saw only at the first page |
| `session_token`, `populate_query_metrics` and `no_response` raise `TypeError` when the method is called | v4 sync accepted them (warning for the first two). v4 async failed on `populate_query_metrics` at the first page. See [session-token and query-metrics options](#removed-session-and-metrics) |
| Unknown keywords raise a `TypeError` naming the argument when the method is called | v4 failed only at the first page, with an HTTP-library error |
| New: `read_consistency_strategy` | See [read consistency strategy](#read-consistency-strategy) |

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
| `parameters` must be named: `query_databases(sql, parameters=p)` | Only v4 sync accepted it positionally |
| Parameters are checked when the method is called. A `parameters` value that isn't a list, or an entry that isn't a dictionary, raises `TypeError`. A name without `@`, keys other than `name` and `value`, or parameters given both inside a query dictionary and in `parameters` raise `ValueError` | v4 sent them as given. The service rejected most at the first page, and an extra key was silently ignored |

<a id="database-query-settings"></a>

| Settings: what changed | Why |
|---|---|
| `enable_cross_partition_query` raises `TypeError`, including `None`, and also as `enableCrossPartitionQuery` in `request_options` | It changed nothing for database queries. v4 sync accepted and ignored it; v4 async failed at the first page with an HTTP-library error |
| `content_type` raises `TypeError` | v4 sent it as the request's `Content-Type`, and the service rejected the query (400) at the first page |
| `If-Match` and `If-None-Match` conditions raise `TypeError` | See [conditional requests](#conditional-requests) |
| `retry_write` and `availability_strategy` raise `TypeError` unless `None` | See [item-only options](#item-only-options) |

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
| Only `database` can be passed by position. v4 sync also accepted `populate_query_metrics` by position | That option is removed (next row) |
| `session_token` and `populate_query_metrics` raise `TypeError`. v4 warned and ignored them | [Session-token and query-metrics options](#removed-session-and-metrics) |
| Unknown keywords raise a `TypeError` naming the argument | v4 also failed, but with an HTTP-library error |
| Per-call `connection_timeout` raises `TypeError`. v4 used it | [Connection timeout](#per-call-connection-timeout) |
| `read_timeout` raises `TypeError`. v4 used it | [Use the overall `timeout`](#timeout-settings-are-explicit-about-their-scope) |
| Pass `timeout` directly. A timeout given only in `request_options` raises `TypeError`; v4 silently ignored it. If both are given, the direct value wins | The direct argument is the one place a timeout is read. [Operation timeout](#database-create-operation-timeout) |
| Conditional delete with If-Match (`etag` with `match_condition=MatchConditions.IfNotModified`, or `if_match`) works as in v4, without v4's warning that `etag` and `match_condition` are "always ignored". If-None-Match raises `TypeError` | The v4 warning was false: v4 sent the condition. The service checks If-Match on a delete but ignores If-None-Match. See [conditions](#conditional-requests) |
| `response_hook=False` or an `async def` hook raises `TypeError` before the delete. In v4 the database was deleted and the hook never ran | [Response-hook rules](#response-hook-rules) |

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
| No positional arguments. v4 sync accepted `populate_query_metrics` by position | That option is removed (next row) |
| `session_token` and `populate_query_metrics` raise `TypeError`, even as `None` or `False`. v4 sync warned and ignored both; v4 async already failed on `populate_query_metrics` | [Session-token and query-metrics options](#removed-session-and-metrics) |
| Unknown keywords raise a `TypeError` that names the argument | v4 also failed, but with an HTTP-library error |
| Passing `no_response` or `max_item_count` now raises `TypeError` before the request | Omit both: this call reads one resource's properties, not a page or a write response |
| Per-call `connection_timeout` and `read_timeout` raise `TypeError`. v4 used them | [Connection timeout](#per-call-connection-timeout); [use the overall `timeout`](#timeout-settings-are-explicit-about-their-scope) |
| Pass `timeout` directly. A timeout given only in `request_options` raises `TypeError`; v4 ignored it. If both are given, the direct value wins | [Operation timeout](#database-create-operation-timeout) |
| If-None-Match conditions are accepted; If-Match conditions, including `MatchConditions.IfPresent`, raise `TypeError` | The service checks If-None-Match on a read but ignores If-Match. See [conditions](#conditional-requests) |
| New: `read_consistency_strategy` | See [read consistency strategy](#read-consistency-strategy) |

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
| `session_token` and `populate_query_metrics` raise `TypeError`, even as `None`. v4 sync warned and ignored them; v4 async failed on `populate_query_metrics` | [Session-token and query-metrics options](#removed-session-and-metrics) |
| Unknown keywords raise a `TypeError` naming the argument | v4 also failed, but with an HTTP-library error |
| `retry_write`, per-call `connection_timeout` and `read_timeout` raise `TypeError`. v4 accepted them | The SDK chooses which write failures to retry. [Connection timeout](#per-call-connection-timeout); [use the overall `timeout`](#timeout-settings-are-explicit-about-their-scope) |
| Pass `timeout` directly. A timeout given only in `request_options` raises `TypeError`; v4 ignored it | [Operation timeout](#database-create-operation-timeout) |
| `no_response` raises `TypeError`, for any value. v4 accepted it and still returned the container's properties | The service always returns a container's properties. Skipping the reply body works only for item writes, as in .NET and the Rust driver. The client-wide `no_response_on_write` still applies to items only |
| `max_item_count` raises `TypeError`, for any value, including inside `request_options` or `feed_options`. v4 sent it as a page-size header and the write went ahead unchanged | It sets how many results come back per page for queries and lists. A container write returns one result, not pages, so the option did nothing |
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
raises `CosmosResourceNotFoundError`. The hook receives `(headers, None)`, as
in v4.

```python
database = client.get_database_client("sales")
await database.delete_container("orders")
```

| What changed | Why |
|---|---|
| Only `container` can be passed by position. v4 sync also accepted `populate_query_metrics` by position | That option is removed (next row) |
| `session_token` and `populate_query_metrics` raise `TypeError`. v4 warned and ignored them | [Session-token and query-metrics options](#removed-session-and-metrics) |
| Unknown keywords raise a `TypeError` naming the argument | v4 also failed, but with an HTTP-library error |
| Per-call `connection_timeout` raises `TypeError`. v4 used it | [Connection timeout](#per-call-connection-timeout) |
| `read_timeout` raises `TypeError`. v4 used it | [Use the overall `timeout`](#timeout-settings-are-explicit-about-their-scope) |
| `retry_write` other than `None` raises `TypeError`. v4 accepted it | [Per-call `retry_write`](#item-only-options) |
| `no_response` and `max_item_count` raise `TypeError`, for any value. v4 accepted both and deleted the container as usual | A delete returns no body to skip and no pages. [Container write settings](#container-create-settings) |
| Pass `timeout` directly. A timeout given only in `request_options` raises `TypeError`; v4 silently ignored it. If both are given, the direct value wins | The direct argument is the one place a timeout is read. [Operation timeout](#database-create-operation-timeout) |
| Conditional delete with If-Match (`etag` with `match_condition=MatchConditions.IfNotModified`, or `if_match`) works as in v4, without v4's warning that `etag` and `match_condition` are "always ignored". An `If-Match` header in `initial_headers` is now checked too; v4 didn't send it and deleted the container. If-None-Match (including `MatchConditions.IfModified`) raises `TypeError`; v4 deleted the container | The v4 warning was false: v4 sent the `etag` condition. The service checks If-Match on a delete but ignores If-None-Match. See [conditions](#conditional-requests) |
| `response_hook=False` or an `async def` hook raises `TypeError` before the delete. In v4 the container was deleted and the hook never ran | [Response-hook rules](#response-hook-rules) |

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

**What changed**

In v4, the sync and async clients gave different results for the same
properties when the `id` was not text:

```python
container = database.get_container_client({"id": 123})
```

| Client | v4 `container.id` | vNext `container.id` |
|---|---|---|
| Sync | `123` (number) | `"123"` (text) |
| Async | `"123"` (text) | `"123"` (text) |

vNext always stores the ID as text, so both clients return the same value. Sync
code that compares `container.id` with a number must compare with text instead.
The container that is selected does not change. Apps that pass `"orders"` or
`{"id": "orders"}` are not affected.

Passing a value that is not a name, properties, or `ContainerProxy`, such as
`5` or `None`, still raises `TypeError`. The message now lists what is accepted
instead of showing an internal Python error. Properties without an `id` still
raise `KeyError`.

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
| `availability_strategy` raises `TypeError`. v4 accepted it | [Item-only options](#item-only-options) |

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
and stores them on the proxy. It doesn't read the container's items.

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
| No positional arguments. v4 sync accepted `populate_query_metrics`, `populate_partition_key_range_statistics` and `populate_quota_info` by position; v4 async didn't | v4 sync and async had different rules. Name the flag instead: `populate_quota_info=True` |
| An `If-None-Match` header in `initial_headers` is now honoured: an unchanged container returns an empty result. v4 returned the full properties anyway | It now gives the same result as `etag` with `match_condition=IfModified`, which worked in both versions |
| `retry_write` and `availability_strategy` raise `TypeError`. v4 accepted them | [Item-only options](#item-only-options) |
| A `priority` other than `"High"` or `"Low"` raises `ValueError` before sending. v4 sent it and got a 400 error from the service | The mistake is caught without a call to the service |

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
| Removed. `container.is_system_key` raises `AttributeError` on both clients, and nothing is sent. The message says these containers are not supported and shows how to read the flag: `container.read()["partitionKey"].get("systemKey", False)`. | vNext does not support system-key containers, so it has no use for this check. Removing the check does not make such a container supported or migrate its data. [Older containers](#older-containers-need-their-existing-partition-key-representation); [Rust driver decision](V5/api-review/RUST_PARITY_PUSHBACKS.md#gap-1) |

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

| What changed | Why |
|---|---|
| Only `body` may be positional. In v4 sync, the second positional argument was `populate_query_metrics`, so `orders.create_item(order, 1)` asked for query metrics, not `indexing_directive=1`. v4 async already required names | Positional options were easy to misread |
| `populate_query_metrics` raises `TypeError`, even as `None`. v4 sync warned and ignored it | A create runs no query, so there are no query metrics |
| `max_item_count` raises `TypeError`, even as `None`. v4 accepted it with no effect | It sets a query page size; a create returns one item |
| Every condition raises `TypeError`: `etag`, `match_condition`, `if_match`, `access_condition`, and `If-Match` or `If-None-Match` in `initial_headers`. A condition set to `None` counts as not set. v4 raised `ValueError` for `etag` or `match_condition` given alone, and accepted the others with no effect | A create never overwrites, so there is no version to check. See [conditions](#conditional-requests) |
| A body that isn't a dict raises `TypeError` ("create_item body must be a mapping."). v4 failed with `AttributeError` | Clear error for the wrong input type |
| A missing or empty `id` raises `ValueError` before any request, unless `enable_automatic_id_generation=True`. v4 sent the request and the service backend returned 400 | Code that catches `CosmosHttpResponseError` for this case must catch `ValueError` |
| A `NaN` or infinity value in the body raises `ValueError` before any request. v4 sent it and the service backend returned 400 | JSON has no such numbers |
| The hook's second argument is the created item. With `no_response=True` it's an empty `CosmosDict`; v4 passed `None`. | Check `if not result` instead of `if result is None`. See [response hook](#response-hook-rules) |
| `retry_write` accepts only `None`, and `availability_strategy` accepts only `None` or `False`. v4 accepted `True` | [Per-call `retry_write` and `availability_strategy`](#item-only-options) |
| Per-call `retry_total`, `retry_connect`, `retry_read`, `retry_status`, `retry_backoff_factor`, `retry_backoff_max`, `retry_on_methods`, `stream`, `proxies`, `read_timeout`, and `connection_timeout` other than `None` raise `TypeError`. v4 used them | [Unsupported settings](#unsupported-settings), [connection timeout](#per-call-connection-timeout), [timeout scope](#timeout-settings-are-explicit-about-their-scope) |
| `pre_trigger_include`, `post_trigger_include`, `raw_request_hook` and `raw_response_hook` raise `TypeError` | [Triggers](#triggers); [raw pipeline hooks](#raw-pipeline-hooks-are-removed) |
| A `timeout` below 1 second raises `ValueError`. v4 timed out | [Operation timeout](#database-create-operation-timeout) |

**Method signature for sync and async clients**

```python
async def create_item(
    self,
    body: dict[str, Any],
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
| Only `item` and `partition_key` may be positional. In v4 sync, the third positional argument was `populate_query_metrics` and the fourth was `post_trigger_include`. v4 async already required names | Positional options were easy to misread |
| `populate_query_metrics` raises `TypeError`, even as `None`. v4 sync warned and ignored it | A read runs no query, so there are no query metrics |
| `max_item_count` and `no_response` raise `TypeError`. v4 accepted them with no effect | A read returns one item, and returning it is the point of the call |
| "Only if unchanged" conditions raise `TypeError`: `etag` with `MatchConditions.IfNotModified`, `MatchConditions.IfPresent`, and `If-Match` in `initial_headers`. v4 ignored them and returned the item | Those checks protect writes; a read changes nothing. Use `IfModified` to skip unchanged items. See [conditions](#conditional-requests) |
| `If-None-Match` in `initial_headers` is now sent, so an unchanged item returns an empty result. v4 didn't send it and always returned the item | Prefer `etag` with `match_condition=MatchConditions.IfModified`. See [headers the SDK sets](#sdk-set-headers) |
| The hook's second argument is the item. For an unchanged item (304) it's an empty `CosmosDict`; v4 passed `None`. | Check `if not result` instead of `if result is None`. See [response hook](#response-hook-rules) |
| `retry_write` accepts only `None`. `availability_strategy` still accepts `True` or `{"threshold_ms": ...}`, but `threshold_steps_ms` raises `TypeError`; v4 accepted it | [Per-call `retry_write` and `availability_strategy`](#item-only-options) |
| Per-call `retry_total`, `retry_connect`, `retry_read`, `retry_status`, `retry_backoff_factor`, `retry_backoff_max`, `retry_on_methods`, `stream`, `proxies`, `read_timeout`, and `connection_timeout` other than `None` raise `TypeError`. v4 used them | [Unsupported settings](#unsupported-settings), [connection timeout](#per-call-connection-timeout), [timeout scope](#timeout-settings-are-explicit-about-their-scope) |
| `pre_trigger_include`, `post_trigger_include`, `raw_request_hook` and `raw_response_hook` raise `TypeError`. In v4, triggers on a read got a 400 from the service backend | [Triggers](#triggers); [raw pipeline hooks](#raw-pipeline-hooks-are-removed) |
| A `timeout` below 1 second raises `ValueError`. v4 raised `CosmosClientTimeoutError` | [Operation timeout](#database-create-operation-timeout) |
| New `read_consistency_strategy` (`Default`, `Eventual`, `Session`, `LatestCommitted`, `GlobalStrong`); any other value raises `ValueError`. v4 raised `TypeError` | Override the client's consistency for one read. [Read strategy](#read-consistency-strategy) |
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
| `no_response` raises `TypeError`. v4 accepted it with no effect | A read exists to return items |
| `retry_write` accepts only `None`. `availability_strategy` still accepts `True` or `{"threshold_ms": ...}`, but `threshold_steps_ms` raises `TypeError`; v4 accepted it | [Per-call `retry_write` and `availability_strategy`](#item-only-options) |
| Per-call `retry_total` and the other retry options, `stream`, `read_timeout`, and `connection_timeout` raise `TypeError`. v4 used them (v4 async failed with `ValueError` on `stream`) | [Unsupported settings](#unsupported-settings), [connection timeout](#per-call-connection-timeout), [timeout scope](#timeout-settings-are-explicit-about-their-scope) |
| `pre_trigger_include`, `post_trigger_include`, `raw_request_hook` and `raw_response_hook` raise `TypeError`. In v4, triggers got a 400 from the service backend | [Triggers](#triggers); [raw pipeline hooks](#raw-pipeline-hooks-are-removed) |
| A `timeout` below 1 second raises `ValueError`. v4 raised `CosmosClientTimeoutError` | [Operation timeout](#database-create-operation-timeout) |
| New `read_consistency_strategy`; an unknown value raises `ValueError`. `consistency_level` is removed; it was in v4's signature, but every v4 call with it failed with `TypeError` | [Read strategy](#read-consistency-strategy) |
| `items` must be a list or tuple of (ID, partition key) pairs, with non-empty string IDs. Before any request, a generator raises `TypeError` (v4 worked); an `int` ID raises `TypeError` (v4 silently found nothing); plain strings or 3-item tuples raise `TypeError` (v4 raised `ValueError`); an empty ID raises `ValueError` (v4 raised `CosmosHttpResponseError` 401) | Code that catches the old exception for these inputs must catch the new one |
| On a container with a hierarchical partition key, a single pair whose key is missing a component raises `ValueError`. v4 raised `CosmosHttpResponseError` (400) | Code that catches the old exception for this input must catch the new one |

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
| Continuation tokens are removed. Reading `pages.continuation_token` or passing any token to `by_page`, even `""`, raises `ValueError`. In v4, the app could save the token after a page and resume later | Supporting a continuation token when the read uses point reads would be overly complicated. If the app needs a continuation token, use `orders.query_items("SELECT * FROM c").by_page()` and pass the saved token to `by_page(continuation_token=...)`. A token saved by v4's `read_all_items` can't be reused |
| `feed_options={"partitionKey": "customer-17"}` raises `TypeError`. In v4 it returned only that customer's orders. `partition_key`, `partition_key_range_id`, and the partition-key header in `initial_headers` also raise `TypeError`; v4 ignored them and returned every order | This API reads the whole container. For one customer, use `orders.query_items("SELECT * FROM c", partition_key="customer-17")` |
| Positional arguments and `populate_query_metrics` raise `TypeError`, even `populate_query_metrics=None`. v4 sync accepted both | [Container-list arguments](#container-list-arguments): name `max_item_count` and remove the metrics option |
| `max_item_count` is checked before any request. `0` raises `ValueError` (v4 accepted it), `"2"` raises `TypeError` (v4 accepted it), and `True` or a value above 4,294,967,295 now fail in the SDK (v4 got a 400 from the service backend). `max_integrated_cache_staleness_in_ms=True` raises `TypeError` (v4 accepted it) | Use a positive integer, `-1`, or `None` for the page size, and a non-negative integer or `None` for cache staleness |
| `availability_strategy=True` or a settings dict raises `TypeError`. v4 accepted them | This read is not hedged. See [`retry_write` and `availability_strategy`](#item-only-options) |
| Every condition raises `TypeError`: `etag`, `match_condition`, and `If-Match` or `If-None-Match` in `initial_headers`. v4 ignored them | One condition can't apply to a whole container. See [conditions](#conditional-requests) |
| `no_response` and `retry_write` raise `TypeError`. v4 accepted them | A read exists to return items. See [item-only options](#item-only-options) |
| Per-call `retry_total` and the other retry options, `stream`, `read_timeout`, and `connection_timeout` raise `TypeError`. v4 used them (v4 async failed with `ValueError` on `stream`) | [Unsupported settings](#unsupported-settings), [connection timeout](#per-call-connection-timeout), [timeout scope](#timeout-settings-are-explicit-about-their-scope) |
| `pre_trigger_include`, `post_trigger_include`, `raw_request_hook` and `raw_response_hook` raise `TypeError`. In v4, triggers got a 400 from the service backend | [Triggers](#triggers); [raw pipeline hooks](#raw-pipeline-hooks-are-removed) |
| A timeout below 1 second, such as `timeout=0`, raises `ValueError`. v4 raised `CosmosClientTimeoutError` | [Timeout scope](#timeout-settings-are-explicit-about-their-scope) |
| `feed_options={"consistencyLevel": ...}` raises `TypeError`; in v4 it set the rule for this read. An `x-ms-consistency-level` header in `initial_headers` also raises `TypeError` (v4 accepted it). Use `read_consistency_strategy`; an unknown value raises `ValueError` | A consistency level doesn't map one-to-one to a read strategy, so vNext takes the strategy directly. See [read strategy](#read-consistency-strategy) |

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
| `no_response` and `retry_write` raise `TypeError`. v4 accepted them | [Item-only options](#item-only-options) |
| Per-call `retry_total` and the other retry options, `stream`, `read_timeout`, and `connection_timeout` raise `TypeError`. v4 used them (v4 async raised `ValueError` on `stream`) | [Unsupported settings](#unsupported-settings), [connection timeout](#per-call-connection-timeout), [timeout scope](#timeout-settings-are-explicit-about-their-scope) |
| `pre_trigger_include`, `post_trigger_include`, `raw_request_hook` and `raw_response_hook` raise `TypeError`. In v4, triggers got a 400 | [Triggers](#triggers); [raw pipeline hooks](#raw-pipeline-hooks-are-removed) |
| A timeout below 1 second raises `ValueError`. In v4, `timeout=0.5` worked and `timeout=0` raised `CosmosClientTimeoutError` | [Timeout scope](#timeout-settings-are-explicit-about-their-scope) |
| `availability_strategy` with `threshold_steps_ms`, or a non-bool value such as `"x"`, raises `TypeError`. v4 accepted them | [`retry_write` and `availability_strategy`](#item-only-options) |
| `SELECT DISTINCT VALUE c.status FROM c` across partitions without `ORDER BY` raises `ValueError` (400/20125) while iterating. v4 returned every distinct status. `DISTINCT ... ORDER BY` still works | By design: without a sort, the query is so inefficient that vNext stops customers from running it by accident. Add `ORDER BY c.status`. Use `TOP` or `LIMIT` only if a partial answer is acceptable |
| Continuation tokens:<br>• A cross-partition token saved by v4 raises `ValueError` (400/20116). A single-partition v4 token still works.<br>• `""` raises `ValueError`; v4 started over.<br>• A token that isn't a string, such as `123`, raises `TypeError`.<br>• Tokens from other APIs (`q1.`, `cf1.`) raise `ValueError` at the call | vNext uses its own token format for cross-partition queries. To start over, omit the token |
| For a query that can't be resumed, such as `GROUP BY`, reading `continuation_token` raises `ValueError`. Keep reading the same iterator | v4 couldn't run these queries across partitions at all |
| New: across partitions, `GROUP BY` and aggregates without `VALUE` now work. For example, `SELECT COUNT(1) FROM c` returns `{"$1": 8}`. v4 returned 400 ("Query contains features the calling client does not support"). Saved tokens for cross-partition `ORDER BY`, `TOP` and `OFFSET ... LIMIT` now resume; v4 rejected its own tokens with 400 "Invalid Continuation Token" | New capability and a fix |
| `feed_options={"consistencyLevel": ...}` raises `TypeError`; in v4 it set the rule for this query. An `x-ms-consistency-level` header in `initial_headers` also raises `TypeError` (v4 accepted it). Use `read_consistency_strategy`; an unknown value raises `ValueError` | A consistency level doesn't map one-to-one to a read strategy, so vNext takes the strategy directly. See [read strategy](#read-consistency-strategy) |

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

The customer app wants to update its order dashboard when an order changes, without
rereading every order. In `sales/orders`, partitioned by `/customerId`, the app
can read changes for `customer-17` one page at a time:

```python
orders = client.get_database_client("sales").get_container_client("orders")
pages = orders.query_items_change_feed(
    partition_key="customer-17", start_time="Beginning"
).by_page()
for page in pages:
    for order in page:
        update_dashboard(order)
    save_bookmark(pages.continuation_token)
```

`update_dashboard` and `save_bookmark` are app functions. If a page contains
`order-42` with status `approved`, the app updates the dashboard **before**
saving its position. When there are no more changes now, the app receives one
empty page with an updated bookmark, saves it, and exits the loop. Item-only
iteration yields no item for that page. For both loops on the async client, see the [async paging example](#async-paging).

**Resuming after a poll or restart.** Pass the saved bookmark unchanged to
`orders.query_items_change_feed(continuation=saved_bookmark)`. It restores the
mode, scope, and reading position; the app need not repeat them. Alternatively,
pass it to `.by_page(continuation_token=saved_bookmark)` on a valid new feed.
If the app stops halfway through a page, resuming from the last saved bookmark
can deliver that page again.

**Migrating a v4 reader.** vNext cannot resume from a v4 bookmark, a raw ETag,
or an item-query token: it raises `ValueError` rather than silently restarting.
Do not save `headers["etag"]` as the bookmark. When present, it is the service's
change-feed ETag; `pages.continuation_token` is the SDK bookmark, also exposed
as `x-ms-continuation` in page headers. For an ongoing reader, plan the switch:
starting from `Now` can miss changes since the last v4 poll; starting from
`Beginning`, where supported, can replay changes already processed.

**Selecting what to read**

| What the app selects | Public contract |
|---|---|
| Feed mode and start | `LatestVersion` (default) gives the latest changed items, not deletes or every intermediate version. Start at `Now` (default), `Beginning`, or a datetime. Do not rely on identical v4/vNext inclusion of writes at the exact timestamp boundary. `AllVersionsAndDeletes` returns change records, including deletes, on an eligible account; a fresh feed in that mode must start at `Now`. |
| Partition key | Prefer `partition_key="customer-17"`. A single `partitionKey` in `request_options` or `feed_options` selects the same scope, even when the other dictionary is empty. Supplying the key twice raises `TypeError`. Unlike v4, which could return other keys' items for `None`, `False`, `0`, or `""`, vNext reads only the supplied key. Omit the key to request the whole container. |
| Feed range or physical partition ID | Select at most one of `partition_key`, `feed_range`, or `partition_key_range_id`. The ID is deprecated and works only with `LatestVersion`; prefer `feed_range`. An unknown or retired ID raises `ValueError`. If the selected scope spans multiple physical partitions, including after a split, fetching a page raises `ValueError` in either mode.  |

**Calling and handling the feed**

- Use keyword arguments. Replace deprecated `is_start_from_beginning=True`
  with `start_time="Beginning"`. Invalid local arguments, such as an unknown
  mode, fail at the call; reading begins during iteration. `max_item_count`
  is a page-size hint: use a positive integer, `-1`, or `None`, not a boolean.
- The [per-page timeout and iterator failure rules for `read_all_items`](#containerproxyread_all_items)
  apply. After a terminal failure, start a new poll from the **last saved**
  bookmark, not from `Now`.
- The [item operation rules](#item-operation-rules) apply. The feed calls `response_hook(headers, body)` once per returned page, including the final empty page. Unlike v4, it does not clear a reusable hook at startup.
- Omit per-call `proxy`, `stream`, and retry overrides as in the
  [item request-option rules](#create-item-other-changes). Change feed also
  rejects `max_integrated_cache_staleness_in_ms`, `connection_timeout`,
  `content_type`, and `access_condition` with `TypeError`, even for `None` or
  `False`. The one exception is the `access_condition` keyword set to `None`,
  which counts as not set. Both option dictionaries are checked. See also the
  [per-call `retry_write` and `availability_strategy` rule](#item-only-options). Use
  `timeout` for a page deadline and `continuation` to resume, not a conditional
  request header.
- `initial_headers={"X-Alpha-Run": "nightly"}` can tag a poll. Unlike item reads,
  change feed does not reject a header just because the SDK sets it. Use named SDK
  arguments for scope and progress: a raw header cannot override the SDK's
  own value, and `x-ms-continuation` in a request header is not a bookmark input.

<a id="containerproxyupsert_item"></a>

### `ContainerProxy.upsert_item`

An upsert still creates the order if its ID is new in that partition, or
replaces the whole order if it already exists. Unlike `create_item`, an upsert
does not generate an ID. It still accepts an If-Match condition, which the
service checks only when the order already exists; If-None-Match raises
`TypeError`. See [conditions](#conditional-requests).

**What changes for callers**

- **Dictionary-like bodies work on both clients.** The `body` parameter now
  accepts `Mapping[str, Any]`. For example, `orders.upsert_item(order)` accepts
  a `collections.UserDict` without requiring `dict(order)`. This preserves
  existing sync behavior and also works with `await orders.upsert_item(order)`.
- **A missing or empty ID raises `ValueError` before the write.** Both
  `{"pk": "north"}` and `{"pk": "north", "id": ""}` previously raised
  `CosmosHttpResponseError` (HTTP 400). If the app catches that exception to
  handle a missing ID, it must now handle `ValueError` for this case.
- **The trigger parameters are removed.** This includes the positional
  `pre_trigger_include` and `post_trigger_include` arguments on the sync client.
  For upsert and replacement, both clients accept `populate_query_metrics` by
  keyword. `None` produces no warning; `False` and `True` produce a
  `DeprecationWarning` and do not return query metrics. Only the sync client
  declares it as a positional parameter. On async upsert, `response_hook` is
  now an explicit keyword parameter.

The [item operation rules](#item-operation-rules) apply to upsert.

<a id="containerproxyreplace_item"></a>

### `ContainerProxy.replace_item`

**What stays the same**

Replacing an order saves its complete new contents. Omitted properties are removed;
a missing order is not created. Pass an ID to select the order by name, or pass the
address (`_self`) returned by a previous read to select that specific order:

```python
order = orders.read_item("order-42", partition_key="northwind")
order["status"] = "shipped"
saved = orders.replace_item(item={"_self": order["_self"]}, body=order)
```

Only the target's `_self` is needed in this form; the replacement body still needs
the order's `id`. If someone deletes the order and creates another with the same
ID, the old address raises `CosmosResourceNotFoundError` rather than overwriting
the new order. To guard against edits to the *same* order, pass its `_etag` with
`match_condition=MatchConditions.IfNotModified`. A stale version raises
`CosmosAccessConditionFailedError`.

**What changes for callers**

- The [upsert rules for triggers, hooks, and `populate_query_metrics`](#containerproxyupsert_item) also apply. On sync replacement, the deprecated metrics option is the third argument.
- On either client, the hook receives the response headers and the replacement result as a plain
  dictionary. With `no_response=True`, the hook receives an empty dictionary;
  the method itself returns an empty `CosmosDict` with response headers.
- The [item operation rules](#item-operation-rules) apply. For replacement, `patch_operations` and a separate `partition_key` keyword raise `TypeError`; neither changes which order is replaced.

The [write retry rule](#item-only-options) has one consequence for a
conditional replacement: if the write succeeded but its response was lost,
retrying with the old ETag can report a stale version. Read the order before
deciding whether to write again.

<a id="containerproxydelete_item"></a>

### `ContainerProxy.delete_item`

`orders.delete_item("order-42", partition_key="customer-17")` still returns
`None` on success and raises `CosmosResourceNotFoundError` if the order is
missing. To delete only the version the app read, use the same
[ETag condition as for replacement](#containerproxyreplace_item).

**What changes for callers**

- See the [trigger and async hook changes for upsert](#containerproxyupsert_item). The sync client still accepts `populate_query_metrics` as its third argument and warns if it is not `None`; the async client rejects it with `TypeError`.
- Both clients apply the [response-hook rules](#response-hook-rules)
  before deleting the item. On success the hook receives `(headers, None)`:
  there is no deleted item in the response.
- The [item operation rules](#item-operation-rules) apply before deletion.

<a id="containerproxydelete_all_items_by_partition_key"></a>

### `ContainerProxy.delete_all_items_by_partition_key`

On an account with partition-key deletion enabled,
`orders.delete_all_items_by_partition_key("customer-17")` still starts background
deletion of that customer's orders when the container is partitioned by `/customerId`.
Both clients return `None` when the service accepts the request, not when deletion
finishes. For a hierarchical key, supply every component; a prefix is not enough.
`partition_key=None` targets the null key, not every partition.

**What changes for callers**

- See the [trigger and async hook changes for upsert](#containerproxyupsert_item) and the [delete hook arguments](#containerproxydelete_item).
  The [item operation rules](#item-operation-rules) also apply.
- As with [other item writes](#create-item-other-changes), raw hooks, per-call
  retry controls and write hedging are not supported. For this method, omit
  `retry_write`, `availability_strategy` and `connection_timeout`: supplying
  any of those keywords raises `TypeError`, even with `None` or `False`.

Unlike a single-item delete, this method accepts no condition: the service
does not check one here. Passing `None` sets no condition. Any other value
raises `TypeError`; v4 warned and ignored it. See [conditions](#conditional-requests).

<a id="containerproxypatch_item"></a>

### `ContainerProxy.patch_item`

**What changes for callers**

- `patch_operations` must be a non-empty list of dictionaries. An empty list
  raises `ValueError`; a different collection type or a non-dictionary entry
  raises `TypeError`. Unknown keyword arguments also raise `TypeError`.
- To patch only the version you read, use the [ETag condition for
  replacement](#containerproxyreplace_item). If-None-Match raises `TypeError`,
  as do conflicting conditions. See [conditions](#conditional-requests).
- Without `filter_predicate`, a patch can now contain more than ten operations.
  With `filter_predicate`, the limit is still ten: an eleventh operation causes
  the whole patch to fail with HTTP 400, leaving the item unchanged.
- See the [trigger and async hook changes for upsert](#containerproxyupsert_item).
  The [item operation rules](#item-operation-rules) also apply.

**Changes to stored orders on both clients**

- Incrementing an order's `refund_attempts` from `5` to `6` now adds
  `_azsdkPatchTracking` to the returned order and to later reads. Previously,
  only the counter changed among the order's application fields. The integer
  increment can fail if the stored value has a fraction: for example,
  adding `1` to `5.5` can return HTTP 400 instead of storing `6.5`.
- The same `_azsdkPatchTracking` field is added by `add`, `remove` and `move`
  operations, and by a `set` that appends to an array (path ending in `/-`).
  `set` and `replace` on other paths do not add it.

<a id="containerproxyexecute_item_batch"></a>

### `ContainerProxy.execute_item_batch`

On both clients, operations with the same partition key still succeed or fail
together. Success returns a `CosmosList` in the order submitted. If an operation
fails, none of the writes commit. `CosmosBatchOperationError.error_index` gives
the zero-based position of the failing operation, and `operation_responses`
contains the individual results.

**What changes for callers**

- An entry must be `(operation, args)` or `(operation, args, options)`.
  A fourth field, previously ignored, now raises `ValueError`. An unknown
  operation name or the wrong number of arguments raises `AttributeError`
  identifying the entry. The SDK rejects the whole batch before sending it.
- An unsupported per-operation option now raises `TypeError` instead of being
  ignored. For example, `filter_predicate` is valid for `patch`, not `delete`.
- **A batch-level condition does not protect any write.** Any If-Match or
  If-None-Match condition on `execute_item_batch` itself raises `TypeError`
  before the batch is sent; v4 warned and ignored it. Put the condition on each entry
  that needs it, in the third field:
  `("delete", ("order-42",), {"if_match_etag": etag})`. The SDK no longer
  removes the condition from the caller's dictionary, so reusing it for a
  second entry keeps the condition on both. An entry that sets both
  `if_match_etag` and `if_none_match_etag` raises `TypeError`; v4 kept
  `if_match_etag` and dropped the other without an error.

Both clients apply the [synchronous response-hook rule](#response-hook-rules)
before sending the batch. On success the hook receives the headers and the ordered results.

For batch-wide restrictions, see the [item operation rules](#item-operation-rules).

## Throughput management

<a id="databaseproxyget_throughput"></a>

### `DatabaseProxy.get_throughput`

A database can have capacity that all its containers share, measured in
request units per second (RU/s). `database.get_throughput()` reads that
setting and returns a `ThroughputProperties` object. For a fixed amount,
`offer_throughput` holds it: a `sales` database created with 400 RU/s returns
`offer_throughput == 400`. For autoscale, `auto_scale_max_throughput` holds
the maximum. On the async client, `await` it.

The call sends up to two requests. It reads the database, unless that's
already cached, and then finds the database's throughput record (an "offer").
`response_hook(headers, offers)` receives the response headers and a list
holding that record, as in v4.

<a id="missing-throughput"></a>

| What changed | Why |
|---|---|
| A database without shared throughput raises `CosmosResourceNotFoundError` (404, no sub-status). v4 crashed with `AttributeError: 'NoneType' object has no attribute 'startswith'`. A missing database raises the same 404. To tell the two apart, call `database.read()`: it succeeds when the database exists | v4's error was an internal failure, not a check. vNext reports what is actually wrong |
| One `timeout` covers both requests. Values below 1 second raise `ValueError`; v4 accepted `timeout=0` and then timed out | [Operation timeout](#database-create-operation-timeout) |

Settings vNext doesn't support, such as `raw_request_hook`, `consistency_level` and
`availability_strategy`, raise `TypeError` before any request; see
[unsupported settings](#unsupported-settings).

**Async signature**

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

The synchronous client accepts the same arguments.

<a id="databaseproxyread_offer"></a>

### `DatabaseProxy.read_offer`

In v4, `database.read_offer()` was an old name for `database.get_throughput()`. It
issued a `DeprecationWarning` ("read_offer is a deprecated method name, use
get_throughput instead"), then called `get_throughput()` with the same
arguments and returned its result. Only the synchronous client had it.

| What changed | Why |
|---|---|
| **Removed.** Looking up `database.read_offer` raises `AttributeError` on both clients, and the message says to use `get_throughput()` instead. Replace `database.read_offer()` with `database.get_throughput()`; it returns the same result | v4 had already marked the name deprecated, and it did nothing beyond calling `get_throughput()` |

<a id="containerproxyget_throughput"></a>

### `ContainerProxy.get_throughput`

A container can have its own capacity, measured in request units per second
(RU/s). `container.get_throughput()` reads that setting and returns a
`ThroughputProperties` object. For a fixed amount, `offer_throughput` holds it:
an `orders` container created with 400 RU/s returns `offer_throughput == 400`.
For autoscale, `auto_scale_max_throughput` holds the maximum. On the async
client, `await` it.

Like the database call, it sends up to two requests. It reads the container,
unless that's already cached, and then finds the container's throughput record
(an "offer"). `response_hook(headers, offers)` receives the response headers
and a list holding that record, as in v4.

| What changed | Why |
|---|---|
| A container that shares its database's capacity raises `CosmosResourceNotFoundError` (404, sub-status 10004). v4 crashed with `AttributeError: 'NoneType' object has no attribute 'startswith'`. A missing container raises 404 with no sub-status, as in v4. To read shared capacity, call `database.get_throughput()` | v4's error was an internal failure, not a check. vNext reports what is actually wrong |
| One `timeout` covers both requests. Values below 1 second raise `ValueError`; v4 accepted `timeout=0` and then timed out | [Operation timeout](#database-create-operation-timeout) |

Settings vNext doesn't support, such as `raw_request_hook`, `consistency_level` and
`availability_strategy`, raise `TypeError` before any request; see
[unsupported settings](#unsupported-settings).

The signature is the same as [`DatabaseProxy.get_throughput`](#databaseproxyget_throughput).

<a id="containerproxyread_offer"></a>

### `ContainerProxy.read_offer`

In v4, `container.read_offer()` was an old name for `container.get_throughput()`. It
issued a `DeprecationWarning` ("read_offer is a deprecated method name, use
get_throughput instead"), then called `get_throughput()` with the same
arguments and returned its result. Only the synchronous client had it.

| What changed | Why |
|---|---|
| **Removed.** Looking up `container.read_offer` raises `AttributeError` on both clients, and the message says to use `get_throughput()` instead. Replace `container.read_offer()` with `container.get_throughput()`; it returns the same result | v4 had already marked the name deprecated, and it did nothing beyond calling `get_throughput()` |

<a id="databaseproxyreplace_throughput"></a>

### `DatabaseProxy.replace_throughput`

A database can have capacity that all its containers share, measured in
request units per second (RU/s). `database.replace_throughput(new)` changes
that capacity and returns the saved setting as a `ThroughputProperties`
object. For a fixed amount, pass an integer: `sales.replace_throughput(2000)`
returns `offer_throughput == 2000`. For an autoscale database, pass
`ThroughputProperties(auto_scale_max_throughput=5000)`; the result has
`auto_scale_max_throughput == 5000`. On the async client, `await` it.

The call sends up to three requests. It reads the database, unless that's
already cached, then finds the database's throughput record (an "offer") and
writes the changed record back. It changes existing capacity only. It can't
add shared capacity to a database that has none, and it can't switch between
fixed and autoscale. `response_hook(headers, offer)` receives the response
headers and the saved record.

| What changed | Why |
|---|---|
| A database without shared throughput raises `CosmosResourceNotFoundError` (404, no sub-status), the same error as [`get_throughput`](#missing-throughput). v4 crashed with `AttributeError: 'NoneType' object has no attribute 'startswith'` | v4's error was an internal failure, not a check |
| Setting both `offer_throughput` and autoscale values raises `ValueError` before any request. On a fixed-capacity database, v4 raised `KeyError`. On an autoscale database, v4 saved the autoscale maximum and silently ignored the fixed amount | A database has one capacity mode. [Throughput modes](#throughput-modes) |
| `True` raises `TypeError`. v4 sent it as 1 RU/s, and the service rejected it with 400 | `True` is not a capacity |
| One `timeout` covers all three requests. Values below 1 second raise `ValueError`; v4 accepted `timeout=0` and then timed out | [Operation timeout](#database-create-operation-timeout) |

Settings vNext doesn't support raise `TypeError` before any request. Examples
are `raw_request_hook`, `consistency_level`, `availability_strategy`,
`read_consistency_strategy` and `etag`; see
[unsupported settings](#unsupported-settings).

**Async signature**

```python
async def replace_throughput(
    self,
    throughput: Union[int, ThroughputProperties],
    **kwargs: Any,
) -> ThroughputProperties:
    ...
```

The synchronous client accepts the same arguments.

<a id="containerproxyreplace_throughput"></a>

### `ContainerProxy.replace_throughput`

A container can have its own capacity, measured in request units per second
(RU/s). `container.replace_throughput(new)` changes that capacity and returns
the saved setting as a `ThroughputProperties` object. For a fixed amount, pass
an integer: `orders.replace_throughput(1000)` returns `offer_throughput == 1000`.
For an autoscale container, pass
`ThroughputProperties(auto_scale_max_throughput=5000)`; the result has
`auto_scale_max_throughput == 5000`. On the async client, `await` it.

Like the database call, it sends up to three requests. It reads the container,
unless that's already cached, then finds the container's throughput record (an
"offer") and writes the changed record back. It changes existing capacity only.
It can't give a container its own capacity if it shares its database's
capacity, and it can't switch between fixed and autoscale.
`response_hook(headers, offer)` receives the response headers and the saved
record.

| What changed | Why |
|---|---|
| A container that shares its database's capacity raises `CosmosResourceNotFoundError` (404, sub-status 10004), the same error as [`get_throughput`](#containerproxyget_throughput). v4 crashed with `AttributeError: 'NoneType' object has no attribute 'startswith'`. To change shared capacity, call `database.replace_throughput()` | v4's error was an internal failure, not a check |
| Setting both `offer_throughput` and autoscale values raises `ValueError` before any request. On a fixed-capacity container, v4 raised `KeyError`. On an autoscale container, v4 saved the autoscale maximum and silently ignored the fixed amount | A container has one capacity mode. [Throughput modes](#throughput-modes) |
| `True` raises `TypeError`. v4 sent it as 1 RU/s, and the service rejected it with 400 | `True` is not a capacity |
| One `timeout` covers all three requests. Values below 1 second raise `ValueError`; v4 accepted `timeout=0` and then timed out | [Operation timeout](#database-create-operation-timeout) |

Settings vNext doesn't support raise `TypeError` before any request. Examples
are `raw_request_hook`, `consistency_level`, `availability_strategy`,
`read_consistency_strategy` and `etag`; see
[unsupported settings](#unsupported-settings).

The signature is the same as [`DatabaseProxy.replace_throughput`](#databaseproxyreplace_throughput).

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
| If `force_refresh=True` fails, the call returns the ranges it already had, with no error. If the SDK has no ranges at all, the call raises `ServiceResponseError` ("Reading feed ranges failed: no routing information is available for the container") without the service's status code. v4 raised the service's error in both cases | The Rust driver keeps the last good list of partitions so other operations can keep working |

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

`is_feed_range_subset(parent_feed_range, child_feed_range)` checks whether
the **entire** child range fits inside the parent. Both clients return a
Boolean; await the call on the async client. The comparison itself is local:
it does not fetch ranges from the service. For how to obtain and pass
feed ranges, see [`read_feed_ranges`](#containerproxyread_feed_ranges).

**Invalid ranges raise `ValueError`.** Previously, adding
a label to a range dictionary could still produce a Boolean answer. Now an
extra field, a missing range field, a non-Boolean inclusion flag, or an
invalid bound (reversed, non-hexadecimal, or odd-length) raises `ValueError`
on either argument. Keep application labels separate from the range.

**Boundary results:** If a worker's parent range excludes `3F` but the
child includes it, the answer is now `False`, not `True`: the worker's
range does not contain that point. An inclusive upper bound such as `FF`
also no longer prevents a range strictly inside it from matching. An empty
child is considered contained even when its endpoints lie outside the parent.

**Range endpoints:** The current comparison treats `20` and `2000` as
the same endpoint. A parent ending before `20` can therefore contain a child
ending before `2000` where previously it did not. Do not rely on this equivalence.

<a id="user-and-permission-apis-omitted-in-vnext"></a>

## User and permission APIs removed in vNext

<a id="cosmos-database-users"></a>

The `UserProxy` type is also removed. Cosmos database users are not Microsoft Entra identities.

<a id="cosmos-resource-permissions"></a>

The `Permission` and `PermissionMode` types are also removed. Both client
constructors and their connection-string factories reject `resource_token_expiry_seconds`
with `TypeError`, even when set to `None`. Cosmos permissions are not Entra role assignments.

Looking up any of the `DatabaseProxy` user methods below raises `AttributeError`,
and the message says users and permissions are not supported in vNext.

| API group | Methods unavailable on both clients |
|---|---|
| Cosmos database users (`DatabaseProxy`) | <a id="databaseproxylist_users"></a>`list_users`, <a id="databaseproxyquery_users"></a>`query_users`, <a id="databaseproxyget_user_client"></a>`get_user_client`, <a id="databaseproxycreate_user"></a>`create_user`, <a id="databaseproxyupsert_user"></a>`upsert_user`, <a id="databaseproxyreplace_user"></a>`replace_user`, <a id="databaseproxydelete_user"></a>`delete_user` |
| Cosmos database users (`UserProxy`) | <a id="userproxyread"></a>`read` |
| Cosmos resource permissions (`UserProxy`) | <a id="userproxylist_permissions"></a>`list_permissions`, <a id="userproxyquery_permissions"></a>`query_permissions`, <a id="userproxyget_permission"></a>`get_permission`, <a id="userproxycreate_permission"></a>`create_permission`, <a id="userproxyupsert_permission"></a>`upsert_permission`, <a id="userproxyreplace_permission"></a>`replace_permission`, <a id="userproxydelete_permission"></a>`delete_permission` |

## Conflicts

<a id="containerproxylist_conflicts"></a>
<a id="containerproxyquery_conflicts"></a>
<a id="containerproxyget_conflict"></a>
<a id="containerproxydelete_conflict"></a>

**Not available in this preview; planned for general availability.** The synchronous and asynchronous `ContainerProxy` do not expose `list_conflicts`, `query_conflicts`, `get_conflict`, or `delete_conflict`. For example, looking up `orders.list_conflicts` raises `AttributeError` before a request is made, and the message says these APIs are planned for general availability.

If your app handles unresolved conflict records, keep that workflow on v4 until these methods are available. Setting the container’s conflict-resolution policy controls how the service resolves competing writes; neither that setting nor the APIs for managing the Azure account lets the app read or delete a conflict record.


<a id="script-apis-omitted-in-vnext"></a>

## Script APIs removed in vNext

<a id="stored-procedures"></a>

vNext excludes stored-procedure management and execution on both clients.

<a id="triggers"></a>

vNext excludes trigger management on both clients. `TriggerType` and
`TriggerOperation` are no longer exported.

Trigger invocation is excluded on item operations as well: `pre_trigger_include`, `post_trigger_include`, their request-option aliases, and trigger header overrides are unsupported.

<a id="user-defined-functions"></a>

vNext excludes user-defined function (UDF) management on both clients.

Calling deployed UDFs in `query_items` SQL remains supported; only definition management is excluded.

| API group | Methods unavailable on both clients |
|---|---|
| Stored procedures (`ScriptsProxy`) | <a id="scriptsproxylist_stored_procedures"></a>`list_stored_procedures`, <a id="scriptsproxyquery_stored_procedures"></a>`query_stored_procedures`, <a id="scriptsproxyget_stored_procedure"></a>`get_stored_procedure`, <a id="scriptsproxycreate_stored_procedure"></a>`create_stored_procedure`, <a id="scriptsproxyreplace_stored_procedure"></a>`replace_stored_procedure`, <a id="scriptsproxydelete_stored_procedure"></a>`delete_stored_procedure`, <a id="scriptsproxyexecute_stored_procedure"></a>`execute_stored_procedure` |
| Triggers (`ScriptsProxy`) | <a id="scriptsproxylist_triggers"></a>`list_triggers`, <a id="scriptsproxyquery_triggers"></a>`query_triggers`, <a id="scriptsproxyget_trigger"></a>`get_trigger`, <a id="scriptsproxycreate_trigger"></a>`create_trigger`, <a id="scriptsproxyreplace_trigger"></a>`replace_trigger`, <a id="scriptsproxydelete_trigger"></a>`delete_trigger` |
| User-defined functions (`ScriptsProxy`) | <a id="scriptsproxylist_user_defined_functions"></a>`list_user_defined_functions`, <a id="scriptsproxyquery_user_defined_functions"></a>`query_user_defined_functions`, <a id="scriptsproxyget_user_defined_function"></a>`get_user_defined_function`, <a id="scriptsproxycreate_user_defined_function"></a>`create_user_defined_function`, <a id="scriptsproxyreplace_user_defined_function"></a>`replace_user_defined_function`, <a id="scriptsproxydelete_user_defined_function"></a>`delete_user_defined_function` |

## Shared customer-visible changes

### Older containers need their existing partition-key representation

vNext does not support partitionless containers or containers with system-defined
partition keys. Changing SDKs does not migrate existing data or
rewrite partition keys. Customers using either kind of container need a
supported client for that workload or a separate data-migration plan.

A missing value in an ordinary partitioned container is a different case.
For example, an order without `tenant` in a `/tenant` container is not an
order in a partitionless container. Do not substitute a null or undefined
partition key as a substitute for either container type.

### Hedging uses one threshold, not progressive threshold steps

For eligible reads, `availability_strategy={"threshold_ms": 100}` allows
an alternate regional attempt when the first remains pending for 100
milliseconds. It does not promise a third concurrent attempt if both are slow.

`threshold_steps_ms` is excluded from client and operation settings, including
request-option dictionaries. Supplying it raises `TypeError`. Use `threshold_ms`
for a single delay; it cannot set a different delay for each additional region.
`threshold_ms`, `True`, `False`, and inheritance keep their eligibility rules.

`from_connection_string` applies the same constructor rules. Constructing a
client configures future requests; it does not send a hedged request.

<a id="removed-session-and-metrics"></a>

### Session-token and query-metrics options

Item operations still accept `session_token`. A session token tracks writes
to items in one container, so it has no meaning on calls that don't touch a
container's items.

On the APIs that link here, `session_token` and `populate_query_metrics`
raise `TypeError`, even as `None` or `False`. The same applies to
`sessionToken` and `populateQueryMetrics` inside `request_options` or
`feed_options`. Remove them.

<a id="per-call-connection-timeout"></a>

### Connection timeout is set once per runtime

Per-call `connection_timeout` raises `TypeError`, even as `None`, including
inside `request_options` or `feed_options`. The Rust driver sets the
connection timeout once, for all connections a runtime opens. Set it there:

```python
runtime = CosmosRuntime.create(
    connection_pool=ConnectionPoolOptions(connection_timeout=3),
)
client = CosmosClient(url, credential=key, runtime=runtime)
```

<a id="create-item-operation-timeout"></a>
<a id="database-create-operation-timeout"></a>

### Operation timeout

`timeout` limits the whole call in seconds, including retries. It can be set
on the client as a default, or on one call.

| What changed | Why |
|---|---|
| Values below 1 second raise `ValueError` | The Rust driver's shortest timeout is 1 second; vNext does not silently round up |
| `True`, `False` and strings raise `TypeError` | A timeout must be a number of seconds |
| When one call sends more than one request, `timeout` covers all of them together. Examples: `create_container_if_not_exists` (read, create, any reread) and `create_container` with a global secondary index (GSI) whose source container is given by id (source read, create). A timeout doesn't undo a create the service already received: the container may exist. Calling `create_container_if_not_exists` again returns it | v4 gave the get-or-create read and create their own `timeout` each, and didn't apply it to the GSI source read at all. A v4 call could take longer than asked, and could succeed where vNext now times out |

`None` uses the client's default.

<a id="create-item-callback-validation"></a>
<a id="response-hook-rules"></a>

### Response hook

On both clients, `response_hook` must be a regular function. An
`async def` hook, or a value that cannot be called (such as a string),
raises `TypeError` before the request is sent. Each API section says what
the hook receives.

<a id="item-only-options"></a>

### Per-call `retry_write` and `availability_strategy`

These two options are still accepted so that v4 code that passes them keeps
running, but most calls cannot use them.

| Option | Calls where a value takes effect | Value every other call accepts |
|---|---|---|
| `retry_write` | None. The SDK chooses which write failures to retry. | `None` |
| `availability_strategy` | `read_item`, `read_items` and `query_items`. For `query_items`, only queries that target one partition are hedged. | `None` or `False` |

Any other value raises `TypeError` before a request is sent. The same rule
applies when the option is inside `request_options` or `feed_options`, and on
both clients. `read_feed_ranges` and `delete_all_items_by_partition_key` accept
only their own short list of keywords, so they reject both options for any value.

In v4, item writes documented both options, and `read_all_items` and the change
feed documented `availability_strategy`.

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
itself. A condition on one entry of the batch, given as `if_match_etag` or
`if_none_match_etag` in the entry's options, is a separate setting and still
works as in v4. See [batches](#containerproxyexecute_item_batch).

**Changes from v4**

| What changed | Why |
|---|---|
| A condition on a call in the `TypeError` cells raises. v4 accepted it, and the service ignored it | A condition that is silently ignored looks like a check but isn't one |
| `etag` or `match_condition` on `execute_item_batch` or `delete_all_items_by_partition_key` raises `TypeError`. v4 warned and ignored it | Same reason. For a batch, put the condition on each entry |
| `create_container(match_condition=MatchConditions.IfMissing)` raises `TypeError` before sending. v4 sent it; the container was created, but the call then failed with `KeyError` because the response had no body | The service does not check conditions on a create |
| A condition in `initial_headers` is honored where the call accepts conditions. v4 did not send `initial_headers` | Every form of a condition follows the same rule |
| An empty condition, such as `if_match=""`, raises `ValueError` before sending. v4 sent the call without the condition | A call the app meant to protect must not run unprotected |
| A condition in `feed_options` is used even when `request_options` is also given. v4 ignored `feed_options` then, and a delete with an outdated ETag removed the item | Same reason |
| Conflicting conditions raise `TypeError`. Before, one value replaced the other without an error, and `patch_item` raised `ValueError` | The call cannot tell which condition the app meant |

### Raw pipeline hooks are removed

vNext rejects `raw_request_hook` and `raw_response_hook` on both clients,
including constructor arguments, per-operation options, nested option dictionaries,
and explicit `None`. Supplying either raises `TypeError`.

Use the returned result, its response headers, or the supported `response_hook`
to inspect a response. Use tracing and diagnostics to investigate requests.
These options do not expose raw response bytes or let the app modify a prepared request.

<a id="unsupported-settings"></a>

### How the SDK reports unsupported settings

Each API defines which settings it rejects. For example, `list_databases`
rejects `raw_request_hook=my_hook` with `TypeError`.

The error is raised by the call itself, before any page is fetched. Remove an unsupported
option only if the application does not need its behavior; otherwise that
application cannot migrate until the capability or its replacement is resolved.
`response_hook` is different: it observes a returned response.

### Timeout settings are explicit about their scope

vNext cannot stop a read after a period with no incoming data. To limit how
long a connection takes to open or how long one request attempt can take,
set `ConnectionPoolOptions` on `CosmosRuntime`, not on the operation. Item
requests and metadata requests (such as reading a database) have separate limits.

Client-default and per-call overall budgets are separate from runtime HTTP limits:

```python
client = CosmosClient(endpoint, credential=key, timeout=10)
database = client.get_database_client("sales")
properties = database.read(timeout=5)
```

`timeout=5` overrides the client default of ten seconds for this read. See the [operation timeout](#database-create-operation-timeout) for valid values.

`read_timeout` is removed in vNext, including constructors,
operations, and nested options. Even explicit `None` raises `TypeError`.
For the supported overall `timeout`, omission or `None` inherits the client default.

For paged listings, see [what each fetch includes](#database-list-page-timeout).

### Success responses expose selected headers

vNext returns the response metadata available for the operation. It does not
promise every original HTTP header or preserve its original spelling. Do not
rely on these headers to count throttling retries or total their wait time.

### Response metadata can include a diagnostics header

When diagnostics are available, the SDK can add `x-ms-cosmos-sdk-diagnostics`
to response metadata. This is SDK-provided text, not a service response header
or an outgoing request header.

```python
properties = database.read()
summary = properties.get_response_headers().get("x-ms-cosmos-sdk-diagnostics")
if summary is not None:
    print(summary)
```

Strict header allowlists may need to allow this optional entry. Treat its value
as human-readable text, not a stable format to parse. It may be absent when no
request or diagnostics exist, and it does not recover missing original service
headers such as `date`.

### Logging can record the diagnostics summary

The customer app need not read and log the diagnostics header after every call.
With `CosmosClient(..., logger=orders_logger, enable_diagnostics_logging=True)`,
the SDK logs each available response summary at INFO,
including summaries accompanying error responses, before response parsing and
any success hook. The record's `diagnostics` field contains the same text
exposed in `x-ms-cosmos-sdk-diagnostics`; `status_code`, `sub_status_code`, and
`operation_type` describe the response being logged, not the eventual public-call
outcome. Here operation names are Python names such as `read_item`.

Alternatively, `logging_enable=True` emits the same summary at DEBUG.
Per-operation `logger` and `logging_enable` override their client defaults.
If both switches are enabled, one INFO record is emitted, not two copies.
The diagnostics switch is a client setting; a per-operation
`logging_enable=False` disables DEBUG logging, not separately enabled INFO logging.
Supplying only `logger` enables neither switch. Without a supplied logger, the
destination logger is `azure.cosmos.diagnostics`. The customer app still
configures its handlers, levels, and filters; the SDK installs no console handler.

For database operations, this logs response summaries. Semantic reranking is
different: `enable_diagnostics_logging=True` also enables HTTP logging for
reranking requests. A database summary does not include request/response
bodies, reconstruct original headers, or emit one record per network attempt.
A page fetch can produce a summary when consumed; creating an iterator does not.
No returned summary means no summary record, including response-less failures
or cancellation before a result is returned. Logging-handler failures are
reported without changing the database result.

### Request-attempt spans retain customer tracing attributes

As in v4, `tracing_attributes` on the client sets defaults for the span that
records each request attempt, not the span for the whole operation. On a call,
`tracing_attributes` replaces those defaults; `{}` clears them. If
`tracing_options["attributes"]` supplies the same key, its value wins.
Attributes set on the call also apply to the operation span.

Tracing attributes do not become request headers.
Recorded request status and execution context take precedence over same-named
customer fields on attempt spans.

Item iterators and database and container listings accept per-call tracing
attributes and `tracing_options["enabled"]` when fetching pages.
[`read_feed_ranges`](#containerproxyread_feed_ranges) does not. Item iterator options are
snapshotted at construction. Existing per-call tracing enablement is unchanged;
adding attributes alone does not enable tracing or override sampling.

The v4 `network_span_namer` callback remains unsupported in vNext. Constructors,
connection-string factories, and per-operation inputs now reject this keyword with
`TypeError` before database work, including `None` and disabled tracing. Recognized
nested request/feed options are checked. Omission retains the existing
`cosmosdb.request` attempt-span name.

The v4 callback received the full HTTP request. vNext diagnostics identify
where the request was sent but do not expose the full request.

Page fetches use the tracing settings chosen at iterator creation and the parent
span active when the page is fetched.

### How to tell whether request counts are complete

When diagnostics are available, the operation's tracing span reports
`azure.cosmosdb.operation.diagnostics_complete`. If it is false,
`azure.cosmosdb.operation.diagnostics_incomplete_reasons` explains what is
missing. The SDK does not report a partial count as the total. Missing
diagnostics do not mean zero requests or change the database result.
