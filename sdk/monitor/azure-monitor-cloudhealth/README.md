# Azure Monitor health models data-plane client library for Python

The Azure Monitor health models data-plane client library provides access to
health model data from Python applications.

Use the **data plane** to read data, including entity health, diagnoses, history,
and annotations, and to submit health reports. The [data-plane REST API
reference][data_plane_rest_api] documents API version `2026-10-01-preview`.

Use the **control plane** to create and manage health models, entities,
relationships, signal definitions, and other configuration resources through the
separate [`azure-mgmt-cloudhealth`](https://pypi.org/project/azure-mgmt-cloudhealth/) package.
See the [control-plane REST API reference][control_plane_rest_api] for API version
`2026-12-01`.

## Getting started

### Install the package

```bash
python -m pip install azure-monitor-cloudhealth
```

#### Prequisites

- Python 3.10 or later is required to use this package.
- You need an [Azure subscription][azure_sub] to use this package.
- An existing health model provisioned through the Azure Monitor health models control plane.
- The data-plane URL for your health model and Microsoft Entra authorization to
  access its data plane. Retrieve the URL as described in
  [Get the data-plane endpoint](#get-the-data-plane-endpoint).

### Get the data-plane endpoint

Before using this SDK, call the Azure Monitor health models control-plane
[Health Models - Get][control_plane_get] operation with API version `2026-12-01`
to retrieve your health model resource:

```http
GET https://management.azure.com/subscriptions/{subscriptionId}/resourceGroups/{resourceGroupName}/providers/Microsoft.CloudHealth/healthmodels/{healthModelName}?api-version=2026-12-01
```

Use the data-plane URL returned in the health model response as the `endpoint`
when constructing `DataPlaneClient`. The `management.azure.com` URL above is the
control-plane URL, not the endpoint to pass to this SDK.

The SDK's `client.model.status()` method is a data-plane status query; it does not
discover the data-plane URL.

### Use with AI tools

AI coding tools such as VS Code and GitHub Copilot can help you write and debug code that uses this library. See [Using the Azure SDK for Python with AI tools](https://aka.ms/azsdk/python/ai) for available integrations.

#### Create with an Azure Active Directory Credential
To use an [Azure Active Directory (AAD) token credential][authenticate_with_token],
provide an instance of the desired credential type obtained from the
[azure-identity][azure_identity_credentials] library.

To authenticate with AAD, you must first [pip][pip] install [`azure-identity`][azure_identity_pip]

After setup, you can choose which type of [credential][azure_identity_credentials] from azure.identity to use.
As an example, [DefaultAzureCredential][default_azure_credential] can be used to authenticate the client:

Set the values of the client ID, tenant ID, and client secret of the AAD application as environment variables:
`AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_CLIENT_SECRET`

Use the returned token credential to authenticate the client:

Set `CLOUDHEALTH_ENDPOINT` to the data-plane URL returned by the
[control-plane GET operation](#get-the-data-plane-endpoint), such as
`https://contoso-1f33ba.eastus.data.cloudhealth.azure.com`.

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

## Key concepts

- **Health models** organize the entities and signals used to evaluate the health of monitored resources and application components.
- **Entities** represent the resources or components whose health you want to monitor.
- **Signals** provide the health information used to evaluate an entity.

The `DataPlaneClient` provides data-plane operations for querying entity health, health and transition history, diagnosis, signal history, and data annotations, and for ingesting health reports.
Configure health models and their entities through the separate Azure Monitor health models
control plane before querying them with this client.

## Examples

The following examples cover all nine service operations exposed by `DataPlaneClient`,
in the same order as the [data-plane REST API reference][data_plane_rest_api]:

- [List entity data annotations](#list-entity-data-annotations)
- [Get entity diagnostic snapshot](#get-entity-diagnostic-snapshot)
- [List entity diagnosis](#list-entity-diagnosis)
- [Get entity health analysis](#get-entity-health-analysis)
- [List entity health-state history](#list-entity-health-state-history)
- [List entity health-state transition history](#list-entity-health-state-transition-history)
- [Ingest an entity health report](#ingest-an-entity-health-report)
- [Get health model status](#get-health-model-status)
- [List entity signal history](#list-entity-signal-history)

Additional examples show how to [send a custom request](#send-a-custom-request),
[close the client](#close-the-client), and [use every operation asynchronously](#asynchronous-client).

For the entity and signal examples, set `CLOUDHEALTH_ENTITY_NAME` to an entity in
your health model and `CLOUDHEALTH_SIGNAL_NAME` to a signal on that entity.
Run this shared setup after creating the client:

```python
from datetime import datetime, timedelta, timezone

entity_name = os.environ["CLOUDHEALTH_ENTITY_NAME"]
signal_name = os.environ["CLOUDHEALTH_SIGNAL_NAME"]
end_at = datetime.now(timezone.utc)
start_at = end_at - timedelta(hours=24)
```

### List entity data annotations

Return the data annotations recorded for an entity, newest first.

Use [`data_annotations.list()`][data_annotations_list]:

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

### Get entity diagnostic snapshot

Return the current diagnostic snapshot for an entity.

Use [`entity.get()`][entity_get]. Pass `timestamp` to retrieve the entity as it
existed at a particular UTC time:

```python
snapshot = client.entity.get(entity_name=entity_name)
print(snapshot.entity_name, snapshot.health_state, snapshot.last_health_transition_at)

historical_snapshot = client.entity.get(
    entity_name=entity_name,
    timestamp=start_at,
)
print(historical_snapshot.health_state)
```

### List entity diagnosis

Return one bounded diagnosis for an entity, paged through nextLink.

Use [`entity.list_diagnosis()`][entity_list_diagnosis].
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

### Get entity health analysis

Calculate health-state durations and evaluate the entity's configured Health
Objective over one or more lookback windows.

Use [`entity_health_analysis.get_health_analysis()`][entity_health_analysis_get].
Each lookback must be a unique, positive fixed ISO 8601 duration, and each window
must start within the last 30 days.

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
        window.objective.evaluation_status,
        window.objective.is_met,
    )
```

### List entity health-state history

Return the health-state periods active during the requested window for an entity.

Use [`entity_health_state_history.list()`][entity_health_state_history_list].
Iteration follows pagination automatically.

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

### List entity health-state transition history

Return the health-state transitions recorded for an entity, newest first.

Use [`entity_transition_history.list()`][entity_transition_history_list]:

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

### Ingest an entity health report

Durably accept a health report for asynchronous processing. A successful response
confirms that the report is safely queued, not that downstream health evaluation
has completed. Use the signal history and entity diagnostic operations to observe
the resulting health state. A later report for the same signal replaces its
current observation while previous values and health states remain available in
signal history. Retrying the same logical submission with the same repeatability
headers does not ingest the report twice.

Use [`health_report_ingestion.ingest_health_report()`][health_report_ingestion_ingest]
to submit an observation for an entity's signal. An unknown signal name creates an external signal instance.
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

### Get health model status

Return whether the health model exists and its current health state.

Use [`model.status()`][model_status]:

```python
status = client.model.status()
print(status.health_model_exists, status.health_model_state, status.root_entity_name)
```

### List entity signal history

Return the data points recorded for an entity's signal, newest first.

Use [`signal_history.list()`][signal_history_list]:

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

### Send a custom request

Use `send_request()` to send an `HttpRequest` through the client's authentication
and HTTP pipeline. Unlike service operations, it does not automatically raise
for an unsuccessful HTTP status, so call `raise_for_status()` on the response:

```python
from azure.core.rest import HttpRequest

request = HttpRequest(
    "GET",
    f"{os.environ['CLOUDHEALTH_ENDPOINT'].rstrip('/')}/api",
    params={"api-version": "2026-10-01-preview"},
)
response = client.send_request(request)
response.raise_for_status()
print(response.json())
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
examples and demonstrates every service operation, `send_request()`, and
asynchronous `close()`:

```python
import asyncio
import os
from datetime import datetime, timedelta, timezone

from azure.core.rest import HttpRequest
from azure.identity.aio import DefaultAzureCredential
from azure.monitor.cloudhealth.aio import DataPlaneClient
from azure.monitor.cloudhealth.models import HealthReportPayload, HealthState


async def main():
    endpoint = os.environ["CLOUDHEALTH_ENDPOINT"]
    entity_name = os.environ["CLOUDHEALTH_ENTITY_NAME"]
    signal_name = os.environ["CLOUDHEALTH_SIGNAL_NAME"]
    end_at = datetime.now(timezone.utc)
    start_at = end_at - timedelta(hours=24)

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

            response = await client.send_request(
                HttpRequest(
                    "GET",
                    f"{endpoint.rstrip('/')}/api",
                    params={"api-version": "2026-10-01-preview"},
                )
            )
            response.raise_for_status()
            print(response.json())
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
[authenticate_with_token]: https://docs.microsoft.com/azure/cognitive-services/authentication?tabs=powershell#authenticate-with-an-authentication-token
[azure_identity_credentials]: https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/identity/azure-identity#credentials
[azure_identity_pip]: https://pypi.org/project/azure-identity/
[default_azure_credential]: https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/identity/azure-identity#defaultazurecredential
[pip]: https://pypi.org/project/pip/
[azure_sub]: https://azure.microsoft.com/free/
[data_plane_rest_api]: https://learn.microsoft.com/en-us/rest/api/health-models/data-plane/operation-groups?view=rest-health-models-data-plane-2026-10-01-preview
[control_plane_rest_api]: https://learn.microsoft.com/en-us/rest/api/health-models/operation-groups?view=rest-health-models-2026-12-01
[control_plane_get]: https://learn.microsoft.com/en-us/rest/api/health-models/health-models/get?view=rest-health-models-2026-12-01
[data_annotations_list]: https://learn.microsoft.com/en-us/rest/api/health-models/data-plane/data-annotations/list?view=rest-health-models-data-plane-2026-10-01-preview
[entity_get]: https://learn.microsoft.com/en-us/rest/api/health-models/data-plane/entity/get?view=rest-health-models-data-plane-2026-10-01-preview
[entity_list_diagnosis]: https://learn.microsoft.com/en-us/rest/api/health-models/data-plane/entity/list-diagnosis?view=rest-health-models-data-plane-2026-10-01-preview
[entity_health_analysis_get]: https://learn.microsoft.com/en-us/rest/api/health-models/data-plane/entity-health-analysis/get-health-analysis?view=rest-health-models-data-plane-2026-10-01-preview
[entity_health_state_history_list]: https://learn.microsoft.com/en-us/rest/api/health-models/data-plane/entity-health-state-history/list?view=rest-health-models-data-plane-2026-10-01-preview
[entity_transition_history_list]: https://learn.microsoft.com/en-us/rest/api/health-models/data-plane/entity-transition-history/list?view=rest-health-models-data-plane-2026-10-01-preview
[health_report_ingestion_ingest]: https://learn.microsoft.com/en-us/rest/api/health-models/data-plane/health-report-ingestion/ingest-health-report?view=rest-health-models-data-plane-2026-10-01-preview
[model_status]: https://learn.microsoft.com/en-us/rest/api/health-models/data-plane/model/status?view=rest-health-models-data-plane-2026-10-01-preview
[signal_history_list]: https://learn.microsoft.com/en-us/rest/api/health-models/data-plane/signal-history/list?view=rest-health-models-data-plane-2026-10-01-preview
