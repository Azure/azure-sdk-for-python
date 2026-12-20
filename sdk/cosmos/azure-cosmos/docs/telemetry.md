# Telemetry in the Azure Cosmos DB Python SDK preview

## Table of contents

1. [What telemetry is](#1-what-telemetry-is)
2. [The two Rust parts inside the SDK](#2-the-two-rust-parts-inside-the-sdk)
3. [What this preview records, at a glance](#3-what-this-preview-records-at-a-glance)
4. [Response details: request charge and activity ID](#4-response-details-request-charge-and-activity-id)
5. [Tracing: one span for each call](#5-tracing-one-span-for-each-call)
6. [Logging: no log line for each response](#6-logging-no-log-line-for-each-response)
7. [Troubleshooting a slow or failed call](#7-troubleshooting-a-slow-or-failed-call)
8. [What is not visible yet](#8-what-is-not-visible-yet)

## 1. What telemetry is

We will use Alpha Bank as the customer throughout this guide. Its **customer
app** is a web service that stores orders in Azure Cosmos DB, and its page
`GET /orders/1` reads the order `order-1` for the customer `cust-9`.

The order itself, `{"id": "order-1", "pk": "cust-9"}`, is **data**: what the
app works on. **Telemetry** is information the app records about how it is
behaving, such as "reading order-1 took 100 ms". Teams use telemetry to find
out why something is slow or failing.

There are three common kinds of telemetry. Here is how each would describe
the same slow read:

| Kind | What it is | Example |
|---|---|---|
| **Logs** | Sentences written at one moment | `read_item order-1 retried in East US after 503` |
| **Traces** | Timed records of work, showing what ran inside what | `GET /orders/1` took 800 ms, and the Cosmos read inside it took 700 ms |
| **Metrics** | Numbers counted over time | Average read time this minute: 45 ms |

**OpenTelemetry** is the common open-source standard that apps use to collect
all three kinds and send them to a monitoring service such as Azure Monitor.

## 2. The two Rust parts inside the SDK

To understand what this preview can and cannot record, it helps to know
where the work happens. The Python SDK now contains two Rust parts:

| Part | What it does |
|---|---|
| **Rust driver** | Does the real work for data operations: sends requests to the service, retries, and switches regions. For each operation it keeps a structured **diagnostics record**: the activity ID, each attempt, the regions tried, status codes, and the request charge. |
| **Binding** | A small layer between Python and the driver. It turns Python calls into driver calls, and driver results back into Python objects. |

The SDK uses the driver's diagnostics record internally, for example to
report the request charge. This preview does not turn that record into
customer-visible logs or traces. Sections 5 and 6 explain what that means.

## 3. What this preview records, at a glance

| Telemetry | In this preview |
|---|---|
| Request charge and activity ID for each call | Yes, through `get_response_headers()` (section 4) |
| One trace span for each SDK call | Yes, when the app turns tracing on (section 5) |
| One trace span for each HTTP request inside a call | No (section 5) |
| A log line for each response | No (section 6) |
| Request logs for semantic reranking | Yes, with `enable_diagnostics_logging=True` (section 6) |
| Metrics | None |

## 4. Response details: request charge and activity ID

Every response from the service carries a few **response headers**:
details about the call rather than the data. Two matter most:

- The **request charge**: how many **request units (RU)** the call cost.
  Alpha Bank watches this to control its bill.
- The **activity ID**: a tracking number for that exact call. Azure Cosmos DB
  support can use it to find the call in the service's own logs.

Each result carries the headers of its own call:

```python
order = container.read_item("order-1", partition_key="cust-9")
headers = order.get_response_headers()
print(headers["x-ms-request-charge"])   # 2
print(headers["x-ms-activity-id"])      # f243827e-4ef0-4c63-ba9c-f24463792389
```

Because the headers belong to the result, two calls running at the same time
cannot mix up their numbers.

| Operation | How to read the headers |
|---|---|
| Item reads and writes, batches, database and container reads | Call `get_response_headers()` on the returned value. |
| Database and container creates, and container replace | Pass `return_properties=True`, then call `get_response_headers()` on the returned properties. |
| Deletes | The call returns an empty result. Call `get_response_headers()` on it. |
| Queries, listings, and change feed | After fetching a page, call `get_response_headers()` on the pager. |

Deletes used to return `None`. They now return an empty result, so
`if not result:` still works, but `result is None` is now false.

For a query page, the request charge is the sum of the charges reported by
the service for that page. The service sometimes returns an empty response
before the one with data. If the empty response cost 2 RU and the next one
cost 2 RU, the page's charge is 4 RU.

A failed call raises an exception that carries the same details:

```python
try:
    container.read_item("missing", partition_key="cust-9")
except exceptions.CosmosHttpResponseError as error:
    print(error.status_code)                        # 404
    print(error.headers["x-ms-request-charge"])     # 2
    print(error.headers["x-ms-activity-id"])        # 836ed2ae-b03c-44d1-87f8-46c02dca83c6
```

The SDK does not add a diagnostics header of its own to results, pages, or
errors. Every header you see came from the service.

The per-call `response_hook` option has been removed. Passing it, even as
`None`, raises a `TypeError` before any request is sent, and the message
tells you which of the methods above to use instead:

```
TypeError: delete_item does not accept response_hook in this version of the SDK. The call returns an empty result; call get_response_headers() on it to read the response headers.
```

## 5. Tracing: one span for each call

A trace is made of **spans**. A span is a named, timed record of one piece of
work: when it started, when it ended, and whether it failed. Spans nest, so a
trace shows what ran inside what.

Tracing is off unless the app turns it on. Alpha Bank turns it on with
OpenTelemetry:

```python
from azure.core.settings import settings
from azure.core.tracing.ext.opentelemetry_span import OpenTelemetrySpan

settings.tracing_implementation = OpenTelemetrySpan
```

The app then sends its traces wherever its OpenTelemetry setup points, such as
Azure Monitor. OpenTelemetry also lets the app keep only some traces, such as
1 in 100, so tracing does not have to record every call.

### What a trace shows

This is a real trace from this preview. The page `GET /orders/1` reads
`order-1`, tries to read an order that does not exist, and runs a query:

```
GET /orders/1                              303 ms
 ├─ ContainerProxy.read_item               100 ms  OK
 ├─ ContainerProxy.read_item               103 ms  ERROR  error.type=CosmosResourceNotFoundError
 ├─ ContainerProxy.query_items             0.5 ms  (creates the pager)
 └─ ContainerProxy.query_items.fetch        99 ms  (fetches the first page)
```

Each SDK call gets one span. The span starts when the Python method starts and
ends when it returns, so it includes all the work the Rust driver did for that
call, including any retries. If the call fails, the span is marked as failed
and records the error type.

For queries and listings, creating the pager is quick because no request is
sent yet. Each page fetch gets its own span.

From this trace, Alpha Bank can tell that the Cosmos reads took most of the
page's time and that one of them failed because the item was not found.

### What a trace does not show

Version 4 of the SDK also recorded one span for each HTTP request inside a
call. The same read in version 4 looks like this:

```
ContainerProxy.read_item                   102 ms  OK
 └─ GET                                    100 ms  status=200  url=https://alpha-bank-westus2.documents.azure.com/.../docs/order-1/
```

In this preview, data requests are sent by the Rust driver, which does not
report spans to Python. So the inner `GET` span is gone. If a read is retried
in another region, the trace still shows one `read_item` span, and does not
show the retry, the region, or the status of each attempt.

Semantic reranking still sends its requests through the standard Azure Python
request pipeline, so its traces still include the inner HTTP span.

## 6. Logging: no log line for each response

### What was removed

This preview does not write a log line for each response, and the options
that turned such lines on are no longer accepted:

- `logging_enable` on the client or on a call
- `logger` on the client or on a call

Passing either one raises a `TypeError` before any request is sent:

```
TypeError: read_item does not accept logging_enable in this version of the SDK, which does not log each response. Call get_response_headers() on the returned value to read the response headers.
```

The SDK raises an error instead of ignoring the option. If it ignored it, an
app that relied on these log lines would simply stop receiving them, with no
sign of why.

### Why

A log line for every response writes too much. An app doing 5,000 reads per
second would write 5,000 lines per second. That costs money to store and hides
the lines that matter.

A useful version needs two controls:

- **Sampling:** write a line for only some calls, for example 1 call in 100,
  but always for failures and slow calls.
- **Rate limiting:** a hard cap, such as at most 10 lines per second, so a
  sudden burst cannot flood the logs.

Those controls belong to a separate design that covers every operation the
same way, so this preview leaves per-response logging out rather than ship a
version without them.

### Logging for semantic reranking

`enable_diagnostics_logging=True` on the client is still accepted. It controls
request logging for semantic reranking only. When you turn it on, the SDK
writes this warning once for each client:

```
enable_diagnostics_logging logs only semantic reranking requests in this version of the SDK. Other operations are not logged.
```

No warning is written when the setting is left off or set to `False`.

The reranking logs show the request URL and the response status. They never
show the authorization token.

## 7. Troubleshooting a slow or failed call

Suppose Alpha Bank's page `GET /orders/1` is slow, or a read fails. In this
preview:

1. **Find the call.** With tracing on, the trace shows which SDK call took the
   time or failed, how long it took, and the error type.
2. **Read the response details.** Call `get_response_headers()` on the result
   or pager, or read `error.headers` on the exception. Note the status code,
   the request charge, and the activity ID.
3. **Contact support with the activity ID.** Azure Cosmos DB support can use it
   to find that exact call in the service's own logs, together with the time
   and the account name.

## 8. What is not visible yet

This preview does not show what happened inside a call: how many attempts
the SDK made, which regions it tried and in what order, and how long each
attempt took. In version 4, the inner HTTP spans in traces showed part of
this.

This matters most for questions such as "why was this read slow?" or "why did
it switch regions?". The service's logs show only the requests that reached the
service, not what happened inside the app.

The Rust driver already keeps this information in its diagnostics record.
Making it available to apps is left for a later design that includes
sampling and rate limiting, so that it is useful without flooding logs or
traces.
