# Timeouts and retries

## Set a time limit for an operation

Use `timeout` to limit the time the SDK can spend on one operation, including
preparing the request and retrying it. Set a default on `CosmosClient`. On
operations that accept `timeout`, a non-`None` value overrides the client
default; `None` inherits it. For paged results, each public page fetch gets its
own budget. The budget does not apply to the entire iteration.

`timeout` is in seconds, and fractions work: `timeout=0.25` is 250 ms.
`timeout=0` means no time is left, so the call raises `CosmosClientTimeoutError`
without sending a request. A client created with `timeout=0` fails every call that
doesn't set its own timeout. A negative value raises `ValueError`.
A retry uses the remaining time, not a new budget.

The first call to a container also looks up the container's details. If the customer
app uses a timeout below one second, make one read with a longer timeout at startup,
such as `timeout=10`. Otherwise, the first calls can keep timing out.

A timeout doesn't undo a write. The service may have saved the item even though the
call timed out.

To limit individual connections and HTTP attempts, pass `ConnectionPoolOptions`
to `CosmosRuntime.create()` (`await CosmosRuntime.create_async()` for an async
runtime). All values below are finite numbers of seconds.

| Setting | What it limits | Accepted range |
|---|---|---|
| `timeout` | One operation or page fetch | 0 or more, and less than `2**64`; 0 means no time is left |
| `connection_timeout` | Establishing a connection | 0.1 to 6; default 5 |
| `data_http_request_timeout` | One data request attempt | At least 0.1; default 6 |
| `metadata_http_request_timeout` | One metadata request attempt | 0.1 to 65; default 65 |

This client allows ten seconds for an operation and three seconds to establish
a connection. The operation deadline still applies if an individual attempt
has a longer limit.

```python
import os

from azure.cosmos import ConnectionPoolOptions, CosmosClient, CosmosRuntime

runtime = CosmosRuntime.create(
    connection_pool=ConnectionPoolOptions(connection_timeout=3)
)
client = CosmosClient(
    os.environ["ACCOUNT_URI"], credential=os.environ["ACCOUNT_KEY"],
    runtime=runtime, timeout=10,
)
```

Do not pass `connection_timeout` or `request_timeout` to `CosmosClient`.
`read_timeout` is not supported, even as `None`. The HTTP request timeouts
limit a whole attempt, not the interval between reads.

## Configure retries for throttled requests

When the service returns HTTP 429, it asks the SDK to wait before trying
again. Use `retry_throttle_total` to set the throttle retry count and
`throttle_retry_wait_threshold_seconds` to set the waiting threshold across
ordinary throttle retries. The threshold is not a fixed pause before each
retry. The SDK can use remaining operation time for a final retry; use
`timeout` to bound the whole operation.

```python
import os

from azure.cosmos import CosmosClient

client = CosmosClient(
    os.environ["ACCOUNT_URI"], credential=os.environ["ACCOUNT_KEY"],
    retry_throttle_total=5, throttle_retry_wait_threshold_seconds=15, timeout=20,
)
```

Use `throttle_retry_wait_threshold_seconds` instead of `retry_throttle_backoff_max`;
the unit is seconds. Omit `retry_fixed_interval`. `RetryOptions` has no fixed retry interval.

## Connection failures and write retries

The SDK decides which connection failures and writes to retry. Omitting retry
settings does not disable retries. Sync and async client constructors, including
their connection-string factories, reject `retry_total`, `retry_connect`,
`retry_read`, `retry_backoff_factor`, `retry_backoff_max`, `retry_status`,
`retry_on_status_codes`, and `retry_write` with `TypeError`, even when set to
`None` or zero.
