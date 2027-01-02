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

The **Python wrapper** checks the arguments the app passes to `read_item()`.
The **binding** is the compiled code that translates those arguments into a
request the **Rust driver** understands. The driver chooses where to send the
request and when to retry it. The **gateway** receives the request and
forwards it to the part of Cosmos DB that stores the order.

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

Inside the customer app, the arrows represent function calls and results.
The network request starts when the Rust driver contacts the gateway.
Gateway is the only supported connection mode.

### From the app to the service

1. **Identify the item.** `get_database_client()` and `get_container_client()`
   return Python objects that point to `sales` and `orders`. Neither call
   contacts Cosmos DB. In `azure\cosmos\container.py`, `read_item()`
   calls `ItemOperationClient.read()` in `azure\cosmos\_backend\item_client.py`.
2. **Prepare the read.** The Python wrapper builds a `PreparedRead` with the
   container link, `order-42`, the partition key `customer-17`, settings, and
   headers. See `azure\cosmos\_backend\_item_request.py`. Preparing the read
   doesn't require the container's internal ID.
3. **Check that Python and the binding agree.** Before starting the driver,
   `_acquire()` calls `binding_settings_contract_error()` in
   `azure\cosmos\_backend\request_settings.py`. It compares the field names
   Python expects with those the binding reports. If one side adds a field
   and the other doesn't, the call fails before contacting Cosmos DB.
4. **Get the driver handle.** A handle is a Python object that refers to
   this client's Rust driver. The first operation that needs one starts setup on a background
   thread. Concurrent operations on that client can wait for the same setup.
   Later calls reuse the handle. Time spent waiting for setup counts against
   the read's timeout.
5. **Call the binding.** `_send_raw()` in `item_client.py` uses the prepared
   operation name, `read_item`, to select the function on `azure.cosmos._rust`.
   It passes the handle, the prepared read, and the remaining time.
6. **Send the read.** In `azure_cosmos_rust\src`, `ffi\items.rs` checks the
   operation and extracts the inputs. In `wire\items.rs`, the binding uses
   the driver to look up the container's internal ID and how its items are
   partitioned. It then asks the driver to read `order-42` for `customer-17`.
   The driver may need to fetch account or container details first, so one
   Python call can send several requests to the gateway.

### From the service back to the app

For a successful read, `azure_cosmos_rust\src\wire\response.rs` converts the
driver result into five values: the HTTP status, a more specific Cosmos DB
status code, headers, the response body as bytes, and any diagnostic details.
In `item_client.py`, `_Response` reads these values and `_finish()` returns
the order as a `CosmosDict`, a Python dictionary that also carries response
headers. `order.get_response_headers()` returns a copy of those headers,
even if the app has since made another call.

**What if the timeout expires just as the response arrives?** Python checks
the time again before returning `order-42`. The read can still time out.
For an item write or a batch of operations, once the service confirms success,
Python returns the result rather than reporting a timeout at this last step.

If the read fails, check `_map_errors()` as well as `_finish()`. A service
response that says the order wasn't found is different from a failure to
connect that produced no response. If the container lookup failed, don't
report that the order was missing. If the read received no response, don't
reuse the previous call's request charge.

### What changes for an async read?

With an async client, the app uses `await orders.read_item(...)`. Start in
`azure\cosmos\aio\_container.py`. Both clients use `ItemOperationClient`.
`read_async()` calls `_send_raw_async()`, which selects `read_item_async`
on the binding and awaits the result.

Check where the app stopped waiting. Cancelling one wait for shared driver
setup doesn't cancel setup for other operations. Once the driver sends a
request, cancelling the wait doesn't undo work the service has accepted.

### What do two clients share?

Suppose the app now uses two `CosmosClient` instances, A and B, on the same
`CosmosRuntime`. The runtime lets them reuse the same network connections.
Each client still has its own Rust driver.

If the app doesn't pass a `CosmosRuntime`, the client uses a default one. All
clients that use the default runtime also share its network connections.

When A updates `order-42`, Cosmos DB returns a **session token** that records
the progress of the write in that partition. A's driver remembers the token
so a later read using session consistency can see the update. B's driver
doesn't inherit the token just because the clients share connections. In
contrast, two calls to `get_container_client()` through A use the same driver.

## 2. Find the Python code for a change

Paths in this section are relative to `azure\cosmos`. Start with
`cosmos_client.py`, `database.py`, or `container.py`. The async entry points
are `aio\_cosmos_client.py`, `aio\_database.py`, and `aio\_container.py`.

| If the change affects... | Start here | What to check |
|---|---|---|
| Client setup and close | `_cosmos_client_connection.py`, `aio\_cosmos_client_connection_async.py`, `_backend\item_client.py` | If the app closes the client during setup, `_initialize()` must release the new handle instead of saving it. Calling `close()` again must not release it twice. |
| Client and runtime settings | `_connection_policy.py`, `runtime.py`, `_backend\runtime_settings.py` | The operation timeout covers the whole read. The runtime's HTTP request timeout limits one attempt. A retry doesn't restart the whole read's clock. |
| Authentication | `_backend\credentials.py`, `_backend\_async_credential_bridge.py`, `_base.py` | For a token credential, the binding calls `create_scope_from_url` to identify the service the token is for. An async credential's `get_token()` must run on its original event loop. Closing the client doesn't close the app's credential. |
| Arguments and settings | `_helpers\_arguments.py`, `_backend\_request_validation.py`, `_backend\request_settings.py`, `_helpers\_removed_attributes.py` | Does Python pass the option as a named field to the binding or put it in an HTTP request header? Unsupported options should fail before the driver sends a request. |
| Item reads and writes | `_backend\_item_request.py`, `_backend\_write_request.py`, `_backend\_write_body.py`, `_backend\partition_key_input.py` | When the app omits `partition_key` on create, upsert, or replace, the binding extracts it from the item. An item without `customerId` differs from one with `"customerId": null`. |
| Database and container requests | `_backend\_resource_request.py`, `_helpers\_resource_create.py`, `_helpers\_resource_conditions.py` | `request()` and `request_async()` must target the same resource. If `orders` already exists, creating it again raises `CosmosResourceExistsError` rather than returning the existing container. |
| Transactional batch | `_backend\_batch.py`, `_backend\item_client.py` | A successful batch returns one result per operation. If an operation fails, Python can raise `CosmosBatchOperationError` with the failed operation's index and the individual responses. |
| Partition deletion | `_backend\_write_request.py`, `_backend\item_client.py` | `delete_all_items_by_partition_key()` returns an empty `CosmosDict` with headers when the service accepts the request. This doesn't mean deletion has finished. |
| Feed ranges and session tokens | `_helpers\_feed_ranges.py`, `_session_token_helpers.py`, `_vector_session_token.py` | A feed range is a part of a container's data. Fetching ranges uses the driver. Checking whether one range fits inside another with `is_feed_range_subset()` calls the binding locally without a driver handle. Python can also combine supplied session tokens without contacting Cosmos DB. |
| Results and diagnostics | `_cosmos_responses.py`, `diagnostics.py`, `_diagnostic_logging.py`, `_diagnostic_settings.py` | A read keeps its own headers. A pager reports headers for the latest page it fetched. If the app sets `diagnostics_handler`, it receives a summary for each completed operation or page fetch, even when logging is off. |

### Paging: how does the app get the next page?

When a query returns orders in pages, a **cursor** keeps track of the next
page while the app runs. A **continuation token** is a value the app can save
and use later to resume a supported operation. The app can't save the cursor
itself and use it after a restart.

| Operation | Python code | What to check |
|---|---|---|
| List or query databases and containers | `_helpers\_resource_paging.py`, `_backend\_resource_request.py` | Each iterator sends its own continuation token with the next request. `query_databases(None)` without parameters uses the list operation. |
| Query items or read the change feed | `_helpers\_feed_request.py`, `_helpers\_feed_paging.py`, `_helpers\_change_feed.py` | The iterator keeps an `_ItemFeedCursor` between fetches. A new cursor can start from a supported continuation token. An existing cursor already knows where to continue. |
| Read many items by ID and partition key | `_backend\_read_many.py`, `_backend\item_client.py` | The wrapper passes a separate read-many cursor back to the binding until all pages have been consumed. The app receives one `CosmosList`, not a pager. |

For a paging change, follow two fetches. If the second fails or is cancelled,
check which page the app received, which headers it can read, and where it
can resume. To query every item, use `orders.query_items("SELECT * FROM c")`.

For `read_items()`, match results by ID and partition key, not by position.
Result order isn't guaranteed. Missing items are omitted. If several
selections match the same item, it appears only once.

### Throughput: when has the change finished?

Start in `_helpers\_resource_throughput.py`. `get_throughput()` looks up the
offer, the record that holds throughput settings. Suppose someone deletes
`orders` and creates a new container with the same name. If the lookup finds
no offer or the service reports that the container ID no longer matches,
Python reads the container properties again. It retries the lookup only if
the internal ID changed. If `orders` has no dedicated throughput,
`orders.get_throughput()` returns `None`, not the database's shared settings.

`begin_replace_throughput()` returns a **poller**, an object that checks
whether the service has finished applying the change. Keep
the client open and call `poller.result()` to get the confirmed settings.
With an async client, await both calls. Check the time limit for submission,
each status read, and the app's wait separately. Resuming with the poller's
continuation token must not submit the change again.

## 3. Find the Rust binding code for a change

Paths in this section are relative to `azure_cosmos_rust\src`. Start with
`lib.rs`, which lists the functions and classes Python can use. Compare their
names and arguments with `azure\cosmos\_rust.pyi` under the package root.
The files under `ffi` check inputs from Python. Those under `wire` build
driver requests and convert results. `lib.rs` also makes some functions
under `wire` available to Python directly.

| Code | What to check |
|---|---|
| `ffi\mod.rs`, `ffi\items.rs`, `ffi\databases.rs`, `ffi\containers.rs`, `ffi\offers.rs`, `ffi\feed_ranges.rs` | Does the function reject a request prepared for a different operation? Do the sync and async functions require the same inputs? |
| `wire\request.rs`, `wire\settings.rs`, `wire\partition_key_input.rs` | Do the request path, body, and settings match what Python sent? If the partition key has several parts, are they still in the order the container defines? |
| `wire\items.rs`, `wire\container_metadata.rs` | If `orders` was recreated, does the write use the new container's partition key definition? |
| `wire\databases.rs`, `wire\containers.rs`, `wire\offers.rs` | Database calls need only the database name. Replacing or deleting a container looks it up first. Does one timeout cover both steps? When reading throughput, does the binding collect every page of results? |
| `wire\batch.rs`, `wire\item_feed.rs`, `wire\read_many.rs` | Python calls these functions directly for batches, partition deletion, item-feed pages, and `read_items()`. After a failed page fetch, could the next call skip results? |
| `wire\feed_range.rs`, `feed_range_subset.rs` | Comparing two supplied ranges shouldn't require a network request. |
| `wire\driver_runner.rs`, `wire\deadline.rs` | After a container lookup, does the read get only the time left from the original timeout? |
| `wire\driver_runner.rs`, `wire\batched_completion.rs` | On Linux and macOS, finished async calls normally wait in a queue until the app's event loop collects them. Windows doesn't use this queue. Was a change to async results tested on both? |
| `wire\response.rs`, `wire\errors.rs`, `wire\diagnostics.rs` | Does Python read the values the binding returns in the right order? Check an item, a page, and a connection failure separately. |
| `driver_runtime.rs`, `runtime.rs`, `credential.rs` | Can two clients reuse network connections without sharing session tokens? Can one client close without interrupting the other? |
| `wire\lifecycle.rs`, `ffi\items.rs` | In a test build with the `test-probes` feature, pass an `_AsyncOperationProbe` to the binding's `read_item_async` via `_debug_lifecycle` to observe the Rust operation. Normal builds don't accept this keyword. |

## 4. Check what ships

Paths here are relative to the package root.

| Question | Where to look |
|---|---|
| Which compiled module does Python import? | `pyproject.toml` selects `azure_cosmos_package_builder` as the build backend. The settings for Maturin, the tool that builds the Rust code into a Python package, name the module `azure.cosmos._rust`. |
| Which driver and features are compiled? | The top-level `Cargo.toml` sets the exact version of the published Rust driver, `azure_data_cosmos_driver`. `Cargo.lock` records the version and where it came from. `azure_cosmos_rust\Cargo.toml` selects features. `rust-toolchain.toml` selects the Rust compiler. Official builds replace that file with `ms-rust-toolchain.toml`. |
| Does the Python package (wheel) include the query-planning library? | `azure_cosmos_package_builder.py` copies the library into the wheel only when `AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR` is set. Without it, the wheel is built without the library. Installs made with `pip install -e` don't copy it. `azure_cosmos_rust\query_plan_binary.rs` checks which processor the library was built for. |
| Which source versions produced the installed module? | `azure_cosmos_rust\build_labels.rs` and `azure_cosmos_rust\build.rs` supply `_rust.__python_commit__` and `_rust.__driver_version__`. The driver label identifies a package release, not a Git commit. The Python label is `unknown` when the build isn't given a commit. The driver label is `unknown` when the driver doesn't come from crates.io, the public Rust package site. The release pipeline rejects that package. |
| Where are the package version and public API recorded? | For a release, the version must match in `pyproject.toml`, `azure\cosmos\_version.py`, and `api.metadata.yml`. The public signatures are in `api.md`, and `api.metadata.yml` holds the matching API hash. |
