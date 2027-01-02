# Feed Ranges in the Python SDK for Azure Cosmos DB

## What Are Feed Ranges?

A feed range is an opaque representation of a scope within a container, defined by a contiguous range of partition key hash values. Feed ranges are a flexible way to represent partitioning at different levels of granularity:

- **Entire container** – A single feed range can span the full hash range, covering all data in the container.
- **Physical partition** – `read_feed_ranges()` returns one range for each physical partition in the client's partition map. Together, those ranges cover the container without overlap. If a physical partition splits, a range you saved before the split can span both new partitions.
- **Specific partition key value** – A feed range can represent the narrow hash range for a single partition key, obtained via `feed_range_from_partition_key()`.

In all cases, a feed range is just another way to express a scope within a container's partition key hash space.

For general information about partitioning, see:
- [Partitioning overview](https://learn.microsoft.com/azure/cosmos-db/partitioning-overview)
- [Partition Keys in the Python SDK](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/cosmos/azure-cosmos/docs/PartitionKeys.md)

> **Important:** Feed ranges are returned as `dict[str, Any]` values and must be treated as opaque.  
> Do **not** manually construct, parse, or depend on the internal structure of a feed range dictionary.  
> Use only the container methods described below to create, compare, and consume feed ranges.

---

## Feed Ranges vs. Partition Keys

Feed ranges and partition keys both define a scope within a container, but they operate at different levels:

| | Partition Key | Feed Range |
|---|---|---|
| **Granularity** | A single logical partition (one partition key value) | Zero, one, or many logical partitions (a hash range) |
| **Source** | Defined by your data model; you supply the value | Returned by `read_feed_ranges()` or derived from a partition key |
| **Relationship** | A partition key maps to exactly one feed range | A feed range can contain multiple partition keys |
| **Use case** | Point reads, single-partition queries | Parallel processing, scoped change feed, workload distribution |

You can convert between them:
```python
# Partition key → Feed range
feed_range = container.feed_range_from_partition_key("my_partition_key")

# Check which container feed range contains a partition key's feed range
for container_fr in container.read_feed_ranges():
    if container.is_feed_range_subset(container_fr, feed_range):
        print("Partition key belongs to this feed range")
        break
```

---

## When to Use Feed Ranges

| Scenario | Description |
|----------|-------------|
| **Parallel query processing** | Read all feed ranges, then query each range independently across multiple workers. Each worker processes a non-overlapping subset of the data. |
| **Scoped change feed** | Consume the change feed for a specific feed range rather than the entire container, enabling fan-out architectures for change processing. |
| **Workload distribution** | Assign feed ranges to different threads, processes, or machines to distribute work evenly across a container's data. |
| **Session token management** | Track session tokens per feed range for fine-grained session consistency when managing your own session tokens across multiple clients. |
| **Partition key to feed range mapping** | Convert partition key values to feed ranges to determine which worker or scope a specific partition key belongs to. |

---

## API Reference

### `read_feed_ranges()`

Use `read_feed_ranges()` to divide a container scan among workers. The method returns ranges, not items. The client looks up the ranges when you start iterating.

```python
# Sync
feed_ranges = list(container.read_feed_ranges())

# Async
feed_ranges = [fr async for fr in container.read_feed_ranges()]
```

**Parameters:**
- `force_refresh` *(bool, optional)* – By default, the client can use its saved partition map. Set `force_refresh=True` to request an updated map from the service. If the refresh fails, the client can still return the saved ranges. Default: `False`.
- `timeout` *(float, optional)* – The time limit in seconds for looking up the ranges. It starts when you begin iterating, not when you call `read_feed_ranges()`. If omitted, the client's time limit applies. Fractions of a second are allowed: 0.25 is 250 ms. Zero means no time is left, so reading the ranges raises `CosmosClientTimeoutError` without sending a request. Negative values raise `ValueError`.

**Returns:** `CosmosItemPaged` on the sync client or `CosmosAsyncItemPaged` on the async client. Each result contains one page of feed-range dictionaries. Calling `by_page()` again on the same result returns copies of the same ranges. To look up the ranges again, call `read_feed_ranges()` again.

---

### `feed_range_from_partition_key()`

Converts a partition key value to its corresponding feed range. Useful for determining which feed range a specific partition key belongs to.

```python
# Sync
feed_range = container.feed_range_from_partition_key("Seattle")

# Async
feed_range = await container.feed_range_from_partition_key("Seattle")
```

**Parameters:**
- `partition_key` *(PartitionKeyType)* – The partition key value. If set to `None`, returns the feed range for partition keys with JSON null. See [Partition Keys](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/cosmos/azure-cosmos/docs/PartitionKeys.md) for supported value types.

**Returns:** `dict[str, Any]`

---

### `is_feed_range_subset()`

Checks whether one feed range is fully contained within another. Common use cases include:

- **Partition key → worker routing**: After converting a partition key to a feed range with `feed_range_from_partition_key()`, determine which container-level feed range (and therefore which worker) owns that partition key.
- **Redistributing work after a split**: To find which new ranges fall inside a worker's previous assignment, pass the saved range as `parent_feed_range` and each new range as `child_feed_range`.
- **Merging or grouping work**: When redistributing workload, check whether a smaller feed range falls within a larger one to decide if they can be handled together.

```python
# Sync
is_subset = container.is_feed_range_subset(
    parent_feed_range=container_feed_range,
    child_feed_range=pk_feed_range
)

# Async
is_subset = await container.is_feed_range_subset(
    parent_feed_range=container_feed_range,
    child_feed_range=pk_feed_range
)
```

**Parameters:**
- `parent_feed_range` *(dict[str, Any])* – The feed range to test as the superset.
- `child_feed_range` *(dict[str, Any])* – The feed range to test as the subset.

**Returns:** `bool` – `True` if the child feed range is fully contained within the parent.

---

### `query_items()` with `feed_range`

Scopes a SQL query to a specific feed range. This is useful for parallel query execution where each worker queries a different feed range.

```python
# Sync
items = list(container.query_items(
    query="SELECT * FROM c WHERE c.status = 'active'",
    feed_range=feed_range
))

# Async
items = [item async for item in container.query_items(
    query="SELECT * FROM c WHERE c.status = 'active'",
    feed_range=feed_range
)]
```

> **Note:** `feed_range` and `partition_key` are **mutually exclusive** parameters.  
> Providing both will raise a `ValueError`.

---

### `query_items_change_feed()` with `feed_range`

Pass a different feed range to each worker so workers process different parts of the container.
In the default `LatestVersion` mode, each change record contains the latest item in `change["current"]`.

```python
# Sync
response = container.query_items_change_feed(
    feed_range=feed_range,
    start_time="Beginning"
)
for change in response:
    print(change["current"]["id"])

# Async
response = container.query_items_change_feed(
    feed_range=feed_range,
    start_time="Beginning"
)
async for change in response:
    print(change["current"]["id"])
```

> **Note:** `partition_key_range_id` is deprecated. Use `feed_range` instead.

---

### `get_latest_session_token()`

Gets the most up-to-date session token for a specific feed range from a list of session token and feed range pairs. This is a **provisional** API intended for advanced session token management scenarios.

```python
# Sync
session_token = container.get_latest_session_token(
    feed_ranges_to_session_tokens=[(feed_range, token), ...],
    target_feed_range=target_feed_range
)

# Async (must be awaited)
session_token = await container.get_latest_session_token(
    feed_ranges_to_session_tokens=[(feed_range, token), ...],
    target_feed_range=target_feed_range
)
```

> **Note:** In the async client, `get_latest_session_token()` is a coroutine and **must be awaited**.

See the [session_token_management.py](https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/cosmos/azure-cosmos/samples/session_token_management.py) (sync) and [session_token_management_async.py](https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/cosmos/azure-cosmos/samples/session_token_management_async.py) (async) samples for complete examples.

---

## Important Considerations

### Feed Ranges Are Opaque
Feed ranges are returned as `dict[str, Any]`. Their internal structure may change between SDK versions. Always use the provided API methods rather than constructing or parsing feed range dictionaries.

### Serialization for Storage
If you need to persist feed ranges (e.g., to assign ranges to workers across restarts), you can safely serialize them with `json.dumps()` and deserialize with `json.loads()`:

```python
import json

# Serialize for storage
serialized = json.dumps(feed_range)

# Deserialize for later use
feed_range = json.loads(serialized)
```

### Partition Splits and Stale Feed Ranges

On Monday, the `orders` container has one physical partition. The customer app saves the one range returned by `read_feed_ranges()` and assigns it to a worker. On Tuesday, the partition splits into two.

**To finish the current export**, the worker can keep using Monday's range with `query_items(feed_range=...)`. The client routes the query to both physical partitions. The worker doesn't need to call `read_feed_ranges()` first.

**To divide the next export between two workers**, call `read_feed_ranges(force_refresh=True)`. If the call returns two ranges, assign one to each worker. If it still returns Monday's range, one worker can cover the whole container. Don't assign both the old range and its two replacements for the same export. That would read the same orders twice.

**Change feed with `feed_range`**: The client detects "feed range gone" conditions and transparently handles the split.

### Mutual Exclusivity
For `query_items()` and `query_items_change_feed()`, pass either `feed_range` or `partition_key`, not both.
Combining a feed range with a partition key value raises `ValueError`.

---

## Samples

For complete, runnable examples, see:
- [feed_range_management.py](https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/cosmos/azure-cosmos/samples/feed_range_management.py) – Sync sample covering all feed range operations
- [feed_range_management_async.py](https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/cosmos/azure-cosmos/samples/feed_range_management_async.py) – Async sample with `asyncio.gather()` for parallel processing
- [session_token_management.py](https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/cosmos/azure-cosmos/samples/session_token_management.py) – Session token management using feed ranges
