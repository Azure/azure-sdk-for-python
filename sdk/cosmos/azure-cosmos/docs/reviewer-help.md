# Reviewing the Azure Cosmos DB Python SDK

Start with the public operation that changed. Follow its arguments down to the
driver, then follow the response back to the customer app. This guide maps the
source under `sdk\cosmos\azure-cosmos`; it is not an inventory of every file.

## 1. Follow one item read

Suppose a customer app already has a `CosmosClient` and wants to read one order:

```python
orders = client.get_database_client("sales").get_container_client("orders")
order = orders.read_item(item="order-42", partition_key="customer-17")
headers = order.get_response_headers()
```

```mermaid
flowchart TD
    App["Customer app"]
    Wrapper["Python wrapper: azure/cosmos"]
    Binding["Compiled binding: azure_cosmos_rust"]
    Driver["Rust driver: azure_data_cosmos_driver"]
    Service["Cosmos DB service backend"]
    App <--> Wrapper <--> Binding <--> Driver <--> Service
```

1. **Python wrapper:** `azure\cosmos\container.py` accepts the public arguments.
   `_helpers\_item_operations.py` and `_helpers\_request_item.py` prepare a
   request containing the container link, item ID, partition key, and settings.
   `_backend\binding_adapter.py` uses the operation map in `_backend\operations.py`
   to select the binding's `read_item` function, then gets the driver handle
   and calls it. Page requests use separate maps in the same file.
2. **Compiled binding:** `azure_cosmos_rust\src\ffi\items.rs` checks the
   prepared input. `wire\items.rs` resolves the container, builds the item
   reference, and submits the read to the driver. The binding is imported as
   `azure.cosmos._rust`; it runs in the app's process.
3. **Rust driver:** `azure_data_cosmos_driver` handles routing, retries, and
   service requests. This is a dependency pinned in `Cargo.toml`, not the
   code under `azure_cosmos_rust\src\wire`.
4. **Return to the app:** `wire\response.rs` converts the driver result.
   `_backend\_binding_conversions.py` and `_helpers\_response_parse.py`
   turn it into the Python result or exception. In the example, `headers`
   belongs to `order`. By contrast, `client.last_response_headers` is shared
   with its database and container proxies and can change after another call.

For `await orders.read_item(...)`, start in `aio\_container.py`,
`aio\_helpers\_item_operations.py`, and `aio\_backend\binding_adapter.py`.
Both paths use the shared item request builder. Review async acquisition,
cancellation, and cleanup in the async adapter rather than inferring them
from the sync implementation.

**Two boundaries matter:** inference uses a separate Azure Core HTTP client,
not the item-operation path above. For `is_feed_range_subset`, the adapter
first obtains a driver handle, creating the driver if needed. The binding then
compares the two ranges locally; the comparison itself sends no service request.

## 2. Find the Python code for a change

Python paths here are relative to `azure\cosmos`; Rust paths are relative to
`azure_cosmos_rust\src`. `cosmos_client.py`, `database.py`,
and `container.py` are the sync public entry points. Their async counterparts
are `aio\_cosmos_client.py`, `aio\_database.py`, and `aio\_container.py`.

| If the change affects... | Start here | What to check |
|---|---|---|
| Client creation and close | `_connection_string.py`, `_connection_policy.py`, `_client_lifecycle.py`, `_backend\factory.py`, `aio\_backend\factory.py` | Follow the constructor into the sync or async adapter. Creating the adapter does not acquire a driver handle. |
| Client settings versus runtime settings | `_backend\client_config.py`, `_backend\transport_settings.py`, `runtime.py` | `client_config.py` builds the client configuration passed to the binding. `transport_settings.py` checks the client timeout and rejects connection-pool settings passed to the client constructor. Configure the pool on `CosmosRuntime` instead. |
| Shared client state | `_helpers\_client_context.py` | `CosmosClientContext` shares the adapter, operation defaults, default request headers, cached container metadata, latest response headers, telemetry handlers, diagnostic logging settings, and tracing attributes. Use the result's own headers when reviewing one operation. |
| Arguments and settings at the binding boundary | `_backend\capabilities.py`, `_backend\contracts.py`, `_backend\request_settings.py`, `_backend\read_consistency.py`, `_helpers\_request_settings.py` | Follow a keyword into the prepared request. Check which operations accept it, how invalid values fail, and whether it is a typed setting or a request header. |
| Authentication | `_backend\credentials.py`, `_backend\_async_credential_bridge.py`, `_backend\_binding_adapter_shared.py` | Check credential validation and which event loop runs async credential callbacks. The binding also calls `_base.py`'s `create_scope_from_url` by name. |
| Item reads and writes | `_helpers\_item_arguments.py`, `_helpers\_item_prep.py`, `_helpers\_document.py`, `_helpers\_item_operations.py`, `_helpers\_request_item.py` | Check the target, body, key, and deadline. For create, upsert, and replace, distinguish an explicit key from an instruction to the binding to extract it from the body. |
| Partition keys | `_helpers\_partition_key.py`, `_backend\partition_key_input.py`, `_helpers\_pk_extract.py` | The first two normalize Python keys and represent them for the binding: an undefined component is distinct from JSON `null`. `_pk_extract.py` reads keys from returned documents to match read-many results to requested items; it does not extract implicit keys for writes. |
| `create_database_if_not_exists` | `_helpers\_database_operations.py`, `aio\_helpers\_database_operations.py`, `_helpers\_request_database.py` | Read first. If the database is missing, try to create it. If the service reports a create conflict, read once more. |
| `create_container_if_not_exists` | `database.py` and `aio\_database.py` coordinate the calls; `_helpers\_request_container.py` prepares requests and `_helpers\_container_operations.py` decides when to retry a read. | Read first and create if missing. After a service create conflict, read immediately. Only a 404 with substatus 1013 (creation still in progress) allows up to nine additional reads within the original deadline. If the customer's success hook raises `CosmosResourceExistsError`, propagate it without a recovery read. |
| Transactional batch and partition deletion | `_helpers\_batch_operations.py` for batch; `_helpers\_item_operations.py` and `_helpers\_request_item.py` for `delete_all_items_by_partition_key` | The Python entry paths differ even though both reach `wire\batch.rs`. Batch returns per-operation results. A successful partition delete returns `None` when accepted, not when background deletion finishes. |
| Throughput lookup | `_helpers\_database_throughput.py`, `_helpers\_container_throughput.py`, `_helpers\_throughput_setup.py` | For a container, get its properties (cached if available), then look up its offer, the record holding its throughput settings. If the lookup is empty or reports a stale container, refresh the properties once. Retry the lookup only if the container's resource ID changed. |
| Throughput requests and results | `_helpers\_throughput_read.py`, `_helpers\_throughput_replace.py`, `_helpers\_throughput_requests.py`, `_helpers\_request_throughput.py` | Follow the offer query or replacement into its prepared request and back to the returned settings and headers. For a container, metadata lookup, offer lookup, and any replacement share one deadline. |
| Feed ranges and session tokens | `_helpers\_feed_range_operations.py`, `_feed_range_requests.py`, `_change_feed\feed_range_internal.py`, `_routing\routing_range.py`, `_session_token_helpers.py` | Distinguish finding ranges through the driver from comparing ranges locally or merging supplied session-token observations. |
| Results, hooks, and diagnostics | `_cosmos_responses.py`, `_helpers\_response_parse.py`, `_helpers\_exceptions.py`, `_telemetry.py`, `_diagnostic_logging.py`, `_operation_deadline.py` | Check what the operation returns, when its hook runs, which headers it receives, and how failures propagate. A hook failure is not a reason to resend a write. |
| Inference | `_inference_client.py`, `_inference_service.py`, `aio\_inference_service_async.py` | With a Microsoft Entra ID credential, `_inference_client.py` creates the service on first use. The sync service builds a `PipelineClient`; the async service builds an `AsyncPipelineClient`. Their authentication and connection retry policies apply to inference requests, not driver item requests. |

### Paging: first identify who owns the next page

| Operation | Python code | What crosses the binding |
|---|---|---|
| List or query databases and containers | `_helpers\_list_databases.py`, `_helpers\_list_containers.py`, `_helpers\_metadata_feed.py`, `_metadata_feed_requests.py` | The iterator sends a page request with continuation state. `query_databases(None)` uses the list operation; SQL uses the query operation. Neither needs an item-feed cursor. |
| Query items, read all items, or read the change feed | `_helpers\_query_items.py`, `_helpers\_read_all_items.py`, `_helpers\_change_feed.py`, `_helpers\_feed_paging.py` | `wire\item_feed.rs` retains a driver plan in an `_ItemFeedCursor` between fetches. That in-process cursor is not a continuation token the app can save. Check token support for the specific API. |
| Read many items by ID and partition key | `_helpers\_read_many.py`, `_helpers\_read_items.py` | The wrapper looks up metadata and consumes cursor pages internally. The caller receives a list, not a pager. Found items are returned in request order; missing items are omitted. |

The async iterators and read-many execution live in `aio\_helpers`.
When reviewing a paging change, follow two successive fetches: check which
iterator owns the state, when progress becomes visible to the app, and what
happens if the second fetch fails or is cancelled.

## 3. Find the Rust binding code for a change

Rust paths here are relative to `azure_cosmos_rust\src`. Start at `lib.rs`: it
registers the functions and classes Python can actually call. Compare these
with the Python type declarations at `azure\cosmos\_rust.pyi` (from the package root).
Not every callable goes through `ffi`: batch, partition deletion, and cursor
fetches are registered directly from `wire`.

| Code | Responsibility and review question |
|---|---|
| `ffi\mod.rs`, `ffi\items.rs`, `ffi\databases.rs`, `ffi\containers.rs`, `ffi\offers.rs`, `ffi\feed_range.rs` | Check the prepared operation and extract its inputs. Does the call reach the right execution function? Container metadata lookup has its own contract rather than a prepared item request. |
| `wire\request.rs`, `wire\settings.rs`, `wire\partition_key_input.rs` | Translate paths, body bytes, settings, and partition keys. Keep a missing key distinct from JSON `null`; check all components of a hierarchical key. |
| `wire\items.rs`, `wire\container_metadata.rs` | Resolve container metadata and construct the item reference. Check targeting by name versus resource ID, and which definition is used when extracting the key. A metadata lookup failure is not an item response. |
| `wire\databases.rs`, `wire\containers.rs`, `wire\offers.rs` | Build and execute database, container, and throughput operations. Check which headers belong to a metadata lookup and which belong to the requested operation. |
| `wire\batch.rs` | Resolve the container and validate the complete key for a transactional batch or partition delete. The former sends the batch body; the latter builds a partition-delete operation. |
| `wire\item_feed.rs` | Own the cursor and fetch pages for item queries, read-all, read-many, and change feed. Check cursor reuse, continuation validation, and cleanup after a failed fetch. |
| `wire\feed_range.rs`, `feed_range_subset.rs` | Resolve ranges and convert partition keys to ranges, or compare the supplied range boundaries locally for a subset check. |
| `wire\driver_runner.rs`, `wire\deadline.rs` | Run work with the supplied driver handle and remaining time. Check that lookup and execution do not each get a fresh timeout. Cancelling a wait does not roll back a request already sent. |
| `wire\response.rs`, `wire\errors.rs`, `wire\diagnostics.rs` | Most operation results carry status, substatus, headers, body bytes, and diagnostics. Feed pages and container metadata have different shapes. Preserve the difference between a service response and an error without a response. |
| `driver_runtime.rs`, `runtime.rs`, `credential.rs` | Manage runtime and driver handles and adapt credentials. Check default versus explicit runtime ownership, driver reuse and release, and propagation of credential errors. |
| `wire\lifecycle.rs`, `ffi\items.rs`, `lib.rs` | With `test-probes` enabled, the binding exports `_AsyncOperationProbe` and debug counters. Pass the probe to the binding's `read_item_async` via `_debug_lifecycle` to observe the Rust future. Normal builds do not accept that keyword. The probe does not show whether the service rolled back a request. |

## 4. Check what ships

Paths here are relative to the package root.

| Question | Source of truth |
|---|---|
| Which extension does Python import? | `pyproject.toml` selects `azure_cosmos_package_builder` as the build backend. Its Maturin settings name the module `azure.cosmos._rust` and specify package inclusion and exclusion rules. |
| Which driver and features are compiled? | The workspace `Cargo.toml` pins the driver revision; `Cargo.lock` records the resolved source. `azure_cosmos_rust\Cargo.toml` selects the crate features. `rust-toolchain.toml` selects the compiler toolchain. |
| What distinguishes a release wheel from an editable install? | `azure_cosmos_package_builder.py` implements the build hooks, stages the query-planning library for wheels, and checks the compiled extension in the wheel. `azure_cosmos_rust\query_plan_binary.rs` checks the library architecture. |
| Where do the extension's commit labels come from? | `azure_cosmos_rust\build_commit.rs` selects the Python SDK and Rust driver commit labels. `azure_cosmos_rust\build.rs` embeds them in the extension as `_rust.__python_commit__` and `_rust.__rust_driver_commit__`. |
| Where are the version and public API recorded? | `azure_cosmos_build_metadata.py` checks version metadata; `api.md` records the public API. `setup.py` is for metadata, not an alternative way to build the extension. |
