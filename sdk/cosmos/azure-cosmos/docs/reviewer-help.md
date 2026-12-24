# Reviewing the Azure Cosmos DB Python SDK

Start with the public operation that changed. Follow its arguments from the
customer app to the Rust driver, then follow the result back. The example
below shows where to look if a read targets the wrong item, takes too long,
or returns unexpected headers.

Paths are relative to `sdk\cosmos\azure-cosmos` unless a section says otherwise.

## 1. Follow one item read

Suppose a customer app uses one `CosmosClient` named `client`. The `orders`
container in the `sales` database is partitioned by `/customerId`. The app
knows the order ID and the customer ID, so it can read the order without
running a query.

```python
orders = client.get_database_client("sales").get_container_client("orders")
order = orders.read_item(item="order-42", partition_key="customer-17")
headers = order.get_response_headers()
```

```mermaid
flowchart LR
    subgraph Process["Customer app process"]
        App["Customer code"] <--> Python["Python wrapper"]
        Python <--> Binding["Compiled binding: azure.cosmos._rust"]
        Binding <--> Driver["Rust driver: azure_data_cosmos_driver"]
    end
    Driver <--> Gateway["Cosmos DB gateway"]
    Gateway <--> Service["Cosmos DB service backend"]
```

The Python wrapper, compiled binding, and Rust driver run in the same process.
The arrows between them are function calls and results, not network requests.
The Rust driver sends requests through the gateway. Gateway is the only
supported connection mode.

### From the app to the service

1. **Identify the item.** `get_database_client()` and `get_container_client()`
   return proxies that use the original client's connection. They don't read
   the database or container. In `azure\cosmos\container.py`, `read_item()`
   calls `ItemOperationClient.read()` in `azure\cosmos\_backend\item_client.py`.
2. **Prepare the read.** The Python wrapper builds a `PreparedRead` with the
   container link, `order-42`, the partition key `customer-17`, settings, and
   headers. See `azure\cosmos\_backend\_item_request.py`. Preparing the read
   doesn't require the container's resource ID.
3. **Get the driver handle.** A handle lets the binding use this client's
   driver. The first operation that needs one starts setup on a background
   thread. Concurrent operations on that client can wait for the same setup.
   Later calls reuse the handle. Time spent waiting for setup counts against
   the read's timeout.
4. **Call the binding.** `_send_raw()` in `item_client.py` uses the prepared
   operation name, `read_item`, to select the function on `azure.cosmos._rust`.
   It passes the handle, the prepared read, and the remaining time.
5. **Send the read.** In `azure_cosmos_rust\src`, `ffi\items.rs` checks the
   operation and extracts the inputs. `wire\items.rs` uses the driver to
   resolve the container, builds the item reference, and submits the read.
   The driver handles routing and retries. Account and container lookups can
   add requests before the item read. One Python call isn't necessarily one
   gateway request.

### From the service back to the app

For a successful read, `azure_cosmos_rust\src\wire\response.rs` converts the
driver result into a tuple containing the status, substatus, headers, body
bytes, and diagnostics. In `item_client.py`, `_Response` interprets the tuple
and `_finish()` returns a `CosmosDict`. `order.get_response_headers()` reads
the headers for that order, even if the app has since made another call.

If the read fails, check `_map_errors()` as well as `_finish()`. A service
response that says the order wasn't found is different from a failure to
connect that produced no response. Don't attribute a metadata lookup's status
or a previous operation's request charge to the item read.

### What changes for an async read?

With an async client, the app uses `await orders.read_item(...)`. Start in
`azure\cosmos\aio\_container.py`. Both clients use `ItemOperationClient`.
The async path calls `read_async()` and `_send_raw_async()`, which selects
`read_item_async` on the binding and awaits the result.

Check where the app stopped waiting. Cancelling one wait for shared driver
setup doesn't cancel setup for other operations. Cancelling a call after
dispatch doesn't undo a request the service has already accepted.

### What do two clients share?

If the app creates a second `CosmosClient` on the same `CosmosRuntime`, the
two clients share the runtime's network connection pool. Each client owns its
own driver and session tokens. A write through the first client doesn't put
its session token in the second client's driver. That's different from two
container proxies obtained from the same client.

## 2. Find the Python code for a change

Paths in this section are relative to `azure\cosmos`. Start with
`cosmos_client.py`, `database.py`, or `container.py`. The async entry points
are `aio\_cosmos_client.py`, `aio\_database.py`, and `aio\_container.py`.

| If the change affects... | Start here | What to check |
|---|---|---|
| Client setup and close | `_cosmos_client_connection.py`, `aio\_cosmos_client_connection_async.py`, `_backend\item_client.py` | Follow `_acquire()`, `_initialize()`, and `close()`. Check concurrent first requests, setup failure, and closing the client while setup is in progress. |
| Client and runtime settings | `_connection_policy.py`, `runtime.py`, `_backend\runtime_settings.py` | Distinguish the operation timeout from connection pool settings. Check how much time is left after setup and metadata lookup. |
| Authentication | `_backend\credentials.py`, `_backend\_async_credential_bridge.py`, `_base.py` | The binding calls `create_scope_from_url` to determine the token scope. For an async credential, check which event loop runs `get_token()` and when the bridge is released. |
| Arguments and settings | `_helpers\_arguments.py`, `_backend\_request_validation.py`, `_backend\request_settings.py`, `_helpers\_removed_attributes.py` | Trace a public keyword to a typed setting or header. Check that unsupported options fail before dispatch. |
| Item reads and writes | `_backend\_item_request.py`, `_backend\_write_request.py`, `_backend\_write_body.py`, `_backend\partition_key_input.py` | For create, upsert, and replace, distinguish an explicit partition key from a request to extract it from the body. A missing key component isn't JSON `null`. |
| Database and container requests | `_backend\_resource_request.py`, `_helpers\_resource_create.py`, `_helpers\_resource_conditions.py` | Follow `request()` or `request_async()` into the shared send path. Check the resource link, conditions, and response. A duplicate create reports a conflict. |
| Transactional batch and partition deletion | `_backend\_batch.py`, `_backend\_write_request.py`, `_backend\item_client.py` | A batch returns per-operation results. `delete_all_items_by_partition_key()` returns an empty `CosmosDict` with headers when the service accepts the request, not when deletion finishes. |
| Feed ranges and session tokens | `_helpers\_feed_ranges.py`, `_session_token_helpers.py`, `_vector_session_token.py` | `is_feed_range_subset()` validates the ranges and calls `_rust.is_feed_range_subset()` locally, without a driver handle. Distinguish that from fetching ranges through the driver and from combining supplied session tokens in Python. |
| Results and diagnostics | `_cosmos_responses.py`, `diagnostics.py`, `_diagnostic_logging.py`, `_diagnostic_settings.py` | Read headers from the result or pager, not shared connection state. Check the result's `diagnostics` and the client's `diagnostics_handler` for the operation or page fetch. |

### Paging: who owns the next page?

| Operation | Python code | What crosses the binding |
|---|---|---|
| List or query databases and containers | `_helpers\_resource_paging.py`, `_backend\_resource_request.py` | Each iterator sends its continuation state with the next request. `query_databases(None)` without parameters uses the list operation. |
| Query items or read the change feed | `_helpers\_feed_request.py`, `_helpers\_feed_paging.py`, `_helpers\_change_feed.py` | The iterator keeps an `_ItemFeedCursor` between fetches. This in-process object isn't a continuation token the app can save. Check token support for the specific operation. |
| Read many items by ID and partition key | `_backend\_read_many.py`, `_backend\item_client.py` | The wrapper passes a separate read-many cursor back to the binding until all pages have been consumed. The app receives one `CosmosList`, not a pager. |

For a paging change, follow two fetches. If the second fails or is cancelled,
check which page the app received, which headers it can read, and where it
can resume. To query every item, use `orders.query_items("SELECT * FROM c")`.

For `read_items()`, match results by ID and partition key, not by position.
Result order isn't guaranteed. Missing items are omitted. If several
selections match the same item, it appears only once.

### Throughput: distinguish submission from completion

Start in `_helpers\_resource_throughput.py`. `get_throughput()` looks up the
offer, the record that holds throughput settings. For a container, an empty
lookup or a stale identity can trigger one refresh of the container
properties. The lookup is retried only if the resource ID changed.

`begin_replace_throughput()` returns a poller that tracks the change. Keep
the client open and call `poller.result()` to get the confirmed settings.
With an async client, await both calls. Check the time limit for submission,
each status read, and the app's wait separately. Resuming with the poller's
continuation token must not submit the change again.

## 3. Find the Rust binding code for a change

Paths in this section are relative to `azure_cosmos_rust\src`. Start with
`lib.rs`, which registers what Python can call. Compare those exports with
`azure\cosmos\_rust.pyi` under the package root. The binding translates between
Python and the Rust driver. The driver itself is a separate dependency.

| Code | What to check |
|---|---|
| `ffi\mod.rs`, `ffi\items.rs`, `ffi\databases.rs`, `ffi\containers.rs`, `ffi\offers.rs`, `ffi\feed_ranges.rs` | Check the operation name, input types, and required fields. Not every export goes through `ffi`; see the direct registrations below. |
| `wire\request.rs`, `wire\settings.rs`, `wire\partition_key_input.rs` | Follow paths, body bytes, typed settings, and every component of a hierarchical partition key. |
| `wire\items.rs`, `wire\container_metadata.rs` | Check how the container is resolved by name or resource ID and which partition key definition is used for a write. |
| `wire\databases.rs`, `wire\containers.rs`, `wire\offers.rs` | Distinguish the requested operation from a preliminary metadata or offer lookup. |
| `wire\batch.rs`, `wire\item_feed.rs`, `wire\read_many.rs` | `lib.rs` registers batch, partition deletion, item-feed fetches, and read-many calls directly from `wire`. Check which cursor a fetch consumes and what happens on failure. |
| `wire\feed_range.rs`, `feed_range_subset.rs` | Distinguish driver-backed range operations from comparing two supplied ranges locally. |
| `wire\driver_runner.rs`, `wire\deadline.rs` | Check how sync and async calls run and how much of the original timeout reaches each step. |
| `wire\response.rs`, `wire\errors.rs`, `wire\diagnostics.rs` | Match the returned shape to the Python consumer. A point read, a feed page, and a transport error don't all return the same tuple. |
| `driver_runtime.rs`, `runtime.rs`, `credential.rs` | Follow connection pool ownership, driver handle acquisition and release, and credential callbacks. |
| `wire\lifecycle.rs`, `ffi\items.rs` | With `test-probes` enabled, pass an `_AsyncOperationProbe` to the binding's `read_item_async` via `_debug_lifecycle` to observe the Rust operation. Normal builds don't accept this keyword. |

## 4. Check what ships

Paths here are relative to the package root.

| Question | Where to look |
|---|---|
| Which extension does Python import? | `pyproject.toml` selects `azure_cosmos_package_builder` as the build backend. The Maturin settings name the module `azure.cosmos._rust`. |
| Which driver and features are compiled? | The workspace `Cargo.toml` pins the published `azure_data_cosmos_driver` crate. `Cargo.lock` records the resolved version and source. `azure_cosmos_rust\Cargo.toml` selects features, and `rust-toolchain.toml` selects the toolchain. |
| How does a wheel differ from an editable install? | `azure_cosmos_package_builder.py` stages the query-planning library for wheel builds and checks the finished wheel. Editable builds don't copy the library. `azure_cosmos_rust\query_plan_binary.rs` checks its architecture. |
| Which sources produced the installed extension? | `azure_cosmos_rust\build_labels.rs` and `azure_cosmos_rust\build.rs` supply `_rust.__python_commit__` and `_rust.__driver_version__`. The driver label identifies a package release, not a Git commit. |
| Where are the package version and public API recorded? | Check the package version in `pyproject.toml`, the public signatures in `api.md`, and the matching API hash in `api.metadata.yml`. |
