## Cosmos DB Python SDK – Detailing Exceptions and Retries

The Cosmos DB Python SDK has several default policies that will deal with retrying certain errors and exceptions. More information on these can be found below.

| Status code | Cause of exception and retry behavior                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
|:------------|:-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| 400         | For all operations: </br><ul><li> This exception is encountered when the request is invalid, which could be for any of the following reasons: </br><ul><li>Syntax error in query text</li><li>Malformed JSON document for a write request</li><li>Incorrectly formatted REST API request body etc.</li></ul></li><li>The client does NOT retry the request when a Bad Request (400) exception is thrown by the server.</li></ul>                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| 401         | For all operations: </br><ul><li> This is an unauthorized exception due to invalid auth tokens being used for the request. The client does NOT retry requests when this exception is encountered.</li></ul>                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| 403         | The client can refresh endpoints and retry when the service reports write forbidden (403/3) or account not found (403/1008). If retries are exhausted, the app receives 503/20311 or 503/20312, respectively. These mappings don't apply to ordinary permission errors. |
| 404/1002    | The replica can't serve the requested session yet. If retries are exhausted, the app receives 503/20310. This doesn't mean the item is missing. |
| 408         | **Writes:** A timeout can occur before the request is sent or while waiting for a reply. The service may already have saved the write. The client can retry eligible writes in the next preferred region, if available. See [Patch retries](#patch-retries).<br>**Queries and point reads:** The client retries in the next preferred region, if available. |
| 409         | <ul><li>For Write Operations: </br><ul><li>This exception occurs when an attempt is made by the application to Create/Insert an Item that already exists.</li><li>This exception can occur regardless of the Consistency level set for the account. </li><li>This exception can occur for write operations when an attempt is made to create an existing item or when a unique key constraint violation occurs. </li><li>The client does NOT retry on Conflict exceptions </li></ul></li><li>For Query and Point Read Operations: </br><ul><li>N/A as this exception is only encountered for Create/Insert operations. </li></ul></li>                                                                                                                                                                                                                                                                                                                                                                                         |
| 410         | The partition layout changed, for example after a split (410/1002, 410/1007 or 410/1008). The client refreshes its partition map. A request for one partition key is retried once. A query or change feed over a range continues on the new partitions. Other 410 errors are retried in another preferred region, as for 503. |
| 412         | <ul><li>For Write Operations: </br><ul><li>This exception is encountered when the etag that is sent to the server for validation prior to updating an Item, does not match the etag of the Item on the server. </li><li>The client does NOT retry this operation locally or against any of the remote regions for the account as retries would not help alleviate the etag mismatch. </li><li>The application would need to trigger a retry by first reading the Item, fetching the latest etag and issuing the Upsert/Replace operation. </br><ul><li>This operation can continue to fail with the same exception when multiple updates are executed concurrently for the same Item. </li><li>An upper bound on the number of retries before handing off the Item to a dead letter queue should be implemented by the application. </li></ul></li></ul></li><li>For Query and point read Operations: </br><ul><li>N/A as this exception is only encountered for Create/Insert/Replace/Upsert operations. </li></ul></li></ul> |
| 429         | The service throttled the request. `retry_throttle_total` limits the number of retries (default 9). `throttle_retry_wait_threshold_seconds` sets a threshold for the combined waits (default 30 seconds), not a deadline. The client can use remaining operation time for a final retry. Use [`timeout`](TimeoutAndRetriesConfig.md) to limit the whole operation. |
| 449         | Concurrent writes can cause the service to ask the client to retry. The client can retry in the same region. If it exhausts its retry budget, the app can still receive 449. |
| 500         | **Writes:** The service may already have saved the write. The client can retry eligible writes in the next preferred region, if available. See [Patch retries](#patch-retries).<br>**Reads:** The client retries in the next preferred regions. |
| 503         | The client retries reads and writes in the next preferred region. A write moves only to a region that accepts writes. 503, 408, other 5xx errors and connection failures share a limit of 3 retries for each operation. If the retries run out, the app receives the error from the last attempt. |

For a `CosmosHttpResponseError`, check both `error.status_code` and `error.sub_status`.
For example, `503/20310` means `error.status_code == 503` and `error.sub_status == 20310`.

### Patch retries

The client can retry a client-side patch that uses `add`, `remove`, `incr`, or `move`.
It stores a tracking ID in `_azsdkPatchTracking` on the item to detect a change it already applied.
If the outcome is unknown, the client won't resend a server-side patch that uses one of these
operations or a filter predicate. See [Write retries](../README.md#write-retries).

### Connection Issues Retry Flow And Marking Unavailable

```mermaid
flowchart TD
    A[Request] --> B(Connection fails)
    B --> C{Was the request sent?}
    C --> |No| D(Mark the region unavailable)
    D --> E{Retries left? Up to 3 for each operation}
    E --> |Yes| F(Retry in the next available region. A write goes only to a region that accepts writes.)
    F --> A
    E --> |No| G(Return the error to the app)
    C --> |Yes or unknown| H{Is the operation safe to repeat, and are retries left?}
    H --> |Yes| F
    H --> |No| G
```

### Transient Issues Retry Flow And Marking Unavailable

```mermaid
flowchart TD
    A[Request] --> B(Fails with 408 or a 5xx error other than 503)
    B --> G{"Could it already have run, and is it unsafe to repeat? For example, deleting all items in a partition key, or a server-side patch with add, remove, incr, move, or a filter predicate"}
    G --> |Yes| H(Return the error to the app)
    G --> |No| C{Retries left? Up to 3 for each operation}
    C --> |No| H
    C --> |Yes| F(Retry in the next preferred region)
    F --> A
```

### Account Refresh
Every 5 minutes the SDK refreshes the account's list of regions in the background.
