# Azure Monitor health models data-plane client library for Python

The Azure Monitor health models data-plane client library lets Python applications query health model status, inspect entity health and diagnoses, retrieve historical health data, and submit external health reports.

## Documentation

| Resource | Description |
| --- | --- |
| [Control-plane REST API][control_plane_rest_api] | Create and manage health models, entities, relationships, signal definitions, and discovery rules. |
| [Control-plane Python SDK](https://pypi.org/project/azure-mgmt-cloudhealth/) | Manage health model resources with the separate `azure-mgmt-cloudhealth` package. |
| [Data-plane REST API][data_plane_rest_api] | Query health data and submit health reports. |
| [Health models product documentation](https://learn.microsoft.com/azure/azure-monitor/health-models/overview) | Learn about health models, concepts, and configuration. |

## Available functions

| Function | Description |
| --- | --- |
| [List data annotations](#list-data-annotations) | Retrieve annotations recorded for an entity. |
| [Get an entity's diagnostic snapshot](#get-an-entitys-diagnostic-snapshot) | Inspect an entity's health state, impact, and contributing inputs. |
| [Diagnose an entity and its dependencies](#diagnose-an-entity-and-its-dependencies) | Inspect the evidence explaining an entity's health. |
| [Analyze health over lookback windows](#analyze-health-over-lookback-windows) | Calculate health-state durations and evaluate health objectives. |
| [List health state periods](#list-health-state-periods) | Retrieve health-state periods active during a time window. |
| [List health state transitions](#list-health-state-transitions) | Retrieve recorded changes in an entity's health state. |
| [Submit a health report](#submit-a-health-report) | Submit a health observation for an existing entity's signal. |
| [Check health model status](#check-health-model-status) | Check whether a health model exists and retrieve its health state. |
| [List signal history](#list-signal-history) | Retrieve recorded signal values and health states. |

## Getting started

### Install the package

Install the client library for Python with [pip][pip]:

```bash
python -m pip install azure-monitor-cloudhealth azure-identity
```

### Prerequisites

- Python 3.10 or later is required to use this package.
- An [Azure subscription][azure_sub] and an Azure Monitor health models resource provisioned in the Azure portal.
- A token credential implementation, such as [DefaultAzureCredential][default_azure_credential] from the [azure-identity][azure_identity_pip] package.
- The data-plane URL for your health model and Microsoft Entra authorization to
  access its data plane. Retrieve the URL as described in
  [Get the data-plane endpoint](#get-the-data-plane-endpoint).

### Get the data-plane endpoint

Before using this SDK, call the Azure Monitor health models control-plane
[Health Models - Get][control_plane_get] operation to retrieve your health model resource.

Use the data-plane URL returned in the health model response as the `endpoint`
when constructing `DataPlaneClient`. The `management.azure.com` control-plane URL
is not the endpoint to pass to this SDK.

The SDK's `client.model.status()` method is a data-plane status query; it does not
discover the data-plane URL.

### Authenticate the client

Create a `DataPlaneClient` with the data-plane URL returned by the control-plane
GET operation and a [token credential][azure_identity_credentials]. The following
example uses `DefaultAzureCredential`. Set `CLOUDHEALTH_ENDPOINT` to the data-plane
URL returned in [Get the data-plane endpoint](#get-the-data-plane-endpoint).

```python
import os

from azure.identity import DefaultAzureCredential
from azure.monitor.cloudhealth import DataPlaneClient

credential = DefaultAzureCredential()
client = DataPlaneClient(
    endpoint=os.environ["CLOUDHEALTH_ENDPOINT"],
    credential=credential,
)
```

The synchronous examples below reuse this client. Close the client and credential
when finished, as shown in [Close the client](#close-the-client).

### Use with AI tools

AI coding tools such as VS Code and GitHub Copilot can help you write and debug code that uses this library. See [Using the Azure SDK for Python with AI tools](https://aka.ms/azsdk/python/ai) for available integrations.

## Key concepts

The Azure Monitor health models data plane provides health-model status, entity health and diagnosis queries, historical health data, and health-report ingestion. A health model and its entities are configured through the control plane before they can be queried; submitting a health report does not create an entity.

## Examples

The examples below follow the operation-group and operation order in the
[data-plane REST API reference][data_plane_rest_api]. They cover every data-plane
operation and use the `client` created in [Authenticate the client](#authenticate-the-client).
They use synchronous methods; see [Asynchronous client](#asynchronous-client) for
asynchronous usage. Additional examples show how to [close the client](#close-the-client).

For the entity and signal examples, set `CLOUDHEALTH_ENTITY_NAME` to an entity in
your health model and `CLOUDHEALTH_SIGNAL_NAME` to a signal on that entity.
Run this shared setup after creating the client. The history examples query the last hour:

```python
from datetime import datetime, timedelta, timezone

entity_name = os.environ["CLOUDHEALTH_ENTITY_NAME"]
signal_name = os.environ["CLOUDHEALTH_SIGNAL_NAME"]
end_at = datetime.now(timezone.utc)
start_at = end_at - timedelta(hours=1)
```

Collection queries return paged results. Iterating automatically retrieves
subsequent pages. The optional `max_page_size` parameter is a page-size hint,
not a limit on the total number of results.

### List data annotations

Return the data annotations recorded for an entity, newest first. Use
`data_annotations.list()` for the [Data Annotations - List][data_annotations_list] operation.

```python
annotations = client.data_annotations.list(
    entity_name=entity_name,
    start_at=start_at,
    end_at=end_at,
    max_page_size=100,
)
for annotation in annotations:
    print(annotation.annotation_id, annotation.created_at, annotation.description)
```

### Get an entity's diagnostic snapshot

Return the current diagnostic snapshot for an entity. Use `entity.get()` for the
[Entity - Get][entity_get] operation to retrieve the entity's health state, impact,
and contributing inputs. Omit `timestamp` for the latest snapshot, or supply it
to retrieve the entity at a point in time:

```python
snapshot = client.entity.get(entity_name=entity_name)
print(snapshot.entity_name, snapshot.health_state, snapshot.last_health_transition_at)

historical_snapshot = client.entity.get(
    entity_name=entity_name,
    timestamp=start_at,
)
print(historical_snapshot.health_state)
```

### Diagnose an entity and its dependencies

Return one bounded diagnosis for an entity, paged through `nextLink`. Use
`entity.list_diagnosis()` for the [Entity - List Diagnosis][entity_list_diagnosis]
operation to inspect the evidence explaining an entity's health.
`max_depth` bounds the diagnosis across all pages: the root is depth 0, and valid
values range from 0 through 10. Iterating over the result automatically fetches
additional pages without extending the requested dependency depth.

```python
diagnosis = client.entity.list_diagnosis(
    entity_name=entity_name,
    max_depth=3,
    timestamp=end_at,
)
for fragment in diagnosis:
    print(
        fragment.entity_name,
        fragment.parent_entity_name,
        fragment.evidence.health_state,
    )
```

To process one page at a time and resume later, save the page iterator's
`continuation_token`. Treat it as opaque, and reuse the same entity, depth, and
timestamp when resuming:

```python
pages = client.entity.list_diagnosis(
    entity_name=entity_name,
    max_depth=3,
    timestamp=end_at,
).by_page()

for fragment in next(pages):
    print(fragment.entity_name, fragment.evidence.health_state)

continuation_token = pages.continuation_token
if continuation_token:
    remaining_pages = client.entity.list_diagnosis(
        entity_name=entity_name,
        max_depth=3,
        timestamp=end_at,
    ).by_page(continuation_token=continuation_token)
    for page in remaining_pages:
        for fragment in page:
            print(fragment.entity_name, fragment.evidence.health_state)
```

### Analyze health over lookback windows

Calculate health-state durations and evaluate the entity's configured Health
Objective over one or more lookback windows. Use
`entity_health_analysis.get_health_analysis()` for the
[Entity Health Analysis - Get Health Analysis][entity_health_analysis_get] operation.
Lookbacks must be unique, positive fixed ISO 8601 durations whose windows start
within the last 30 days. This example requests one-hour and one-day windows ending
at `end_at`.

```python
analysis = client.entity_health_analysis.get_health_analysis(
    entity_name=entity_name,
    lookbacks=["PT1H", "P1D"],
    end_at=end_at,
)
for window in analysis.value:
    print(
        window.lookback,
        window.state_durations.healthy,
        window.state_durations.degraded,
        window.state_durations.unhealthy,
        window.state_durations.unknown,
        window.objective.evaluation_status,
    )
    if window.objective.is_met is not None:
        print("Objective met:", window.objective.is_met)
```

`is_met` is absent when the objective evaluation is not conclusive. Check
`evaluation_status` rather than treating an absent result as success or failure.

### List health state periods

Return the health-state periods active during the requested window for an entity.
Use `entity_health_state_history.list()` for the
[Entity Health State History - List][entity_health_state_history_list] operation.

```python
periods = client.entity_health_state_history.list(
    entity_name=entity_name,
    start_at=start_at,
    end_at=end_at,
    max_page_size=100,
)
for period in periods:
    print(period.start_at, period.end_at, period.health_state)
```

### List health state transitions

Return the health-state transitions recorded for an entity, newest first. Use
`entity_transition_history.list()` for the
[Entity Transition History - List][entity_transition_history_list] operation to query a time range.

```python
transitions = client.entity_transition_history.list(
    entity_name=entity_name,
    start_at=start_at,
    end_at=end_at,
    max_page_size=100,
)
for transition in transitions:
    print(
        transition.occurred_at,
        transition.previous_state,
        transition.new_state,
        transition.reason,
    )
```

### Submit a health report

Durably accept a health report for asynchronous processing. A successful response
confirms that the report is safely queued, not that downstream health evaluation
has completed. Use the signal history and entity diagnostic operations to observe
the resulting health state. A later report for the same signal replaces its
current observation while previous values and health states remain available in
signal history. Retrying the same logical submission with the same repeatability
headers does not ingest the report twice.

Use `health_report_ingestion.ingest_health_report()` for the
[Health Report Ingestion - Ingest Health Report][health_report_ingestion_ingest]
operation to submit an observation for an existing entity's signal.
An unknown signal name creates an external signal instance, not an entity.
The submitter supplies the authoritative `health_state`; the service does not
recalculate it from `value` or `evaluation_rules`.

```python
from azure.monitor.cloudhealth.models import (
    HealthReportEvaluationRule,
    HealthReportPayload,
    HealthState,
    SignalOperator,
    ThresholdRule,
)

report = HealthReportPayload(
    signal_name=signal_name,
    display_name="Request latency (95th percentile)",
    health_state=HealthState.DEGRADED,
    value=240,
    evaluation_rules=HealthReportEvaluationRule(
        degraded_rule=ThresholdRule(
            operator=SignalOperator.GREATER_THAN,
            threshold=200,
        ),
        unhealthy_rule=ThresholdRule(
            operator=SignalOperator.GREATER_THAN_OR_EQUAL,
            threshold=500,
        ),
    ),
    expires_in_minutes=60,
    additional_context="p95 latency exceeded the degraded threshold.",
)
result = client.health_report_ingestion.ingest_health_report(
    entity_name=entity_name,
    body=report,
)
print(result.accepted)
```

The body must not exceed 32 KiB. Evaluation rules in the report record how the
submitter determined the state; they do not change configured signal rules.

The same method also accepts a JSON-compatible dictionary using REST field names:

```python
result = client.health_report_ingestion.ingest_health_report(
    entity_name=entity_name,
    body={
        "signalName": signal_name,
        "healthState": "Healthy",
        "value": 120,
        "expiresInMinutes": 60,
    },
)
print(result.accepted)
```

To submit an existing JSON file instead, pass an open binary stream:

```python
with open("health-report.json", "rb") as report_file:
    result = client.health_report_ingestion.ingest_health_report(
        entity_name=entity_name,
        body=report_file,
        content_type="application/json",
    )
print(result.accepted)
```

The file must contain a health report object with REST field names, such as the
dictionary in the preceding example.

### Check health model status

Return whether the health model exists and its current health state. Use
`model.status()` for the [Model - Status][model_status] operation to check status
and identify the root entity.

```python
status = client.model.status()
print(status.health_model_exists, status.health_model_state, status.root_entity_name)
```

### List signal history

Return the data points recorded for an entity's signal, newest first. Use
`signal_history.list()` for the [Signal History - List][signal_history_list]
operation to retrieve the recorded values and health states.

```python
data_points = client.signal_history.list(
    entity_name=entity_name,
    signal_name=signal_name,
    start_at=start_at,
    end_at=end_at,
    max_page_size=100,
)
for point in data_points:
    print(point.occurred_at, point.value, point.health_state)
```

### Close the client

Call `close()` on the synchronous client and credential when finished with the
shared examples:

```python
client.close()
credential.close()
```

In an application, use context managers to close both resources even if an
operation fails:

```python
with DefaultAzureCredential() as credential:
    with DataPlaneClient(
        endpoint=os.environ["CLOUDHEALTH_ENDPOINT"],
        credential=credential,
    ) as client:
        print(client.model.status().health_model_state)
```

### Asynchronous client

The `azure.monitor.cloudhealth.aio` client exposes the same nine service
operations. Use credentials from `azure.identity.aio`. Await single-response
operations, and use `async for` for paged results; do not await the methods that
return an async pager.

Install an asynchronous transport before running the example:

```bash
python -m pip install aiohttp
```

This complete example uses the same environment variables as the synchronous
examples and demonstrates every service operation and
asynchronous `close()`:

```python
import asyncio
import os
from datetime import datetime, timedelta, timezone

from azure.identity.aio import DefaultAzureCredential
from azure.monitor.cloudhealth.aio import DataPlaneClient
from azure.monitor.cloudhealth.models import HealthReportPayload, HealthState


async def main():
    endpoint = os.environ["CLOUDHEALTH_ENDPOINT"]
    entity_name = os.environ["CLOUDHEALTH_ENTITY_NAME"]
    signal_name = os.environ["CLOUDHEALTH_SIGNAL_NAME"]
    end_at = datetime.now(timezone.utc)
    start_at = end_at - timedelta(hours=1)

    async with DefaultAzureCredential() as credential:
        client = DataPlaneClient(endpoint=endpoint, credential=credential)
        try:
            async for annotation in client.data_annotations.list(
                entity_name=entity_name,
                start_at=start_at,
                end_at=end_at,
                max_page_size=100,
            ):
                print(annotation.annotation_id, annotation.description)

            snapshot = await client.entity.get(entity_name=entity_name)
            print(snapshot.entity_name, snapshot.health_state)

            async for fragment in client.entity.list_diagnosis(
                entity_name=entity_name,
                max_depth=3,
                timestamp=end_at,
            ):
                print(fragment.entity_name, fragment.evidence.health_state)

            analysis = await client.entity_health_analysis.get_health_analysis(
                entity_name=entity_name,
                lookbacks=["PT1H", "P1D"],
                end_at=end_at,
            )
            for window in analysis.value:
                print(window.lookback, window.objective.is_met)

            async for period in client.entity_health_state_history.list(
                entity_name=entity_name,
                start_at=start_at,
                end_at=end_at,
                max_page_size=100,
            ):
                print(period.start_at, period.end_at, period.health_state)

            async for transition in client.entity_transition_history.list(
                entity_name=entity_name,
                start_at=start_at,
                end_at=end_at,
                max_page_size=100,
            ):
                print(transition.occurred_at, transition.new_state)

            result = await client.health_report_ingestion.ingest_health_report(
                entity_name=entity_name,
                body=HealthReportPayload(
                    signal_name=signal_name,
                    health_state=HealthState.HEALTHY,
                    expires_in_minutes=60,
                ),
            )
            print(result.accepted)

            status = await client.model.status()
            print(status.health_model_exists, status.health_model_state)

            async for point in client.signal_history.list(
                entity_name=entity_name,
                signal_name=signal_name,
                start_at=start_at,
                end_at=end_at,
                max_page_size=100,
            ):
                print(point.occurred_at, point.value, point.health_state)

        finally:
            await client.close()


asyncio.run(main())
```

The asynchronous client also supports `async with DataPlaneClient(...)` for
automatic cleanup. If the asynchronous credential is not managed by `async with`,
close it with `await credential.close()` as well.

## Troubleshooting

The client raises exceptions defined in `azure.core.exceptions` when a request fails. Catch `HttpResponseError` to inspect service errors, including the HTTP status code and error details.

For authentication failures, verify your `azure-identity` credential configuration and that the identity has access to the health model.

## Next steps

- Explore the [generated samples](https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/monitor/azure-monitor-cloudhealth/generated_samples) for examples of querying health data and ingesting health reports.
- See the [API inventory](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/monitor/azure-monitor-cloudhealth/api.md) for the available clients, operations, and models.

## Contributing

This project welcomes contributions and suggestions. Most contributions require
you to agree to a Contributor License Agreement (CLA) declaring that you have
the right to, and actually do, grant us the rights to use your contribution.
For details, visit https://cla.microsoft.com.

When you submit a pull request, a CLA-bot will automatically determine whether
you need to provide a CLA and decorate the PR appropriately (e.g., label,
comment). Simply follow the instructions provided by the bot. You will only
need to do this once across all repos using our CLA.

This project has adopted the
[Microsoft Open Source Code of Conduct][code_of_conduct]. For more information,
see the Code of Conduct FAQ or contact opencode@microsoft.com with any
additional questions or comments.

<!-- LINKS -->
[code_of_conduct]: https://opensource.microsoft.com/codeofconduct/
[azure_identity_credentials]: https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/identity/azure-identity#credentials
[azure_identity_pip]: https://pypi.org/project/azure-identity/
[default_azure_credential]: https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/identity/azure-identity#defaultazurecredential
[pip]: https://pypi.org/project/pip/
[azure_sub]: https://azure.microsoft.com/free/
[data_plane_rest_api]: https://learn.microsoft.com/rest/api/health-models/data-plane/operation-groups
[control_plane_rest_api]: https://learn.microsoft.com/rest/api/health-models/operation-groups
[control_plane_get]: https://learn.microsoft.com/rest/api/health-models/health-models/get
[data_annotations_list]: https://learn.microsoft.com/rest/api/health-models/data-plane/data-annotations/list
[entity_get]: https://learn.microsoft.com/rest/api/health-models/data-plane/entity/get
[entity_list_diagnosis]: https://learn.microsoft.com/rest/api/health-models/data-plane/entity/list-diagnosis
[entity_health_analysis_get]: https://learn.microsoft.com/rest/api/health-models/data-plane/entity-health-analysis/get-health-analysis
[entity_health_state_history_list]: https://learn.microsoft.com/rest/api/health-models/data-plane/entity-health-state-history/list
[entity_transition_history_list]: https://learn.microsoft.com/rest/api/health-models/data-plane/entity-transition-history/list
[health_report_ingestion_ingest]: https://learn.microsoft.com/rest/api/health-models/data-plane/health-report-ingestion/ingest-health-report
[model_status]: https://learn.microsoft.com/rest/api/health-models/data-plane/model/status
[signal_history_list]: https://learn.microsoft.com/rest/api/health-models/data-plane/signal-history/list
