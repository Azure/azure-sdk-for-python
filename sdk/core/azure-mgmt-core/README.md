
# Azure Management Core Library

Azure management core library defines extensions to Azure Core that are specific to ARM (Azure Resource Management) needed when you use client libraries.

As an end user, you don't need to manually install azure-mgmt-core because it will be installed automatically when you install other SDKs.

[Source code](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/core/azure-mgmt-core/) | [Package (Pypi)][package] | [API reference documentation](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/core/azure-mgmt-core/)

## Experimental ARM external evaluation

This design-review prototype enables external evaluation **by default** on
SDK-built ARM clients, with a client-level opt-out (`disable_external_evaluation=True`).
Existing generated clients do not need regeneration, and caller-supplied
pipelines remain unchanged unless the caller explicitly installs the policy.
The proposed API is not finalized; see
[Azure/azure-sdk#10081](https://github.com/Azure/azure-sdk/issues/10081).
Use both the `azure-core` and `azure-mgmt-core` sources from this prototype:
the accompanying core fix keeps per-operation logging overrides effective across
retries. A released minimum-core dependency must be selected before shipping.

This prototype uses **top-of-pipeline re-entry**. When an ARM write returns
`403 RequestDisallowedByPolicy` and every blocking `PolicyViolation` has
`missingPolicyTokenDetails.shouldDeny=true`, the policy re-enters the same ARM
pipeline from the start with a fresh call context and bypasses external
evaluation to prevent recursion, then replays the operation once. Customers do
not create a Policy client, and there is no dependency on
`azure-mgmt-resource-policy`.

The shared ARM client enables external evaluation automatically, including when
generated clients supply explicit policy lists. Pass `disable_external_evaluation=True`
to opt out. No generated service source is changed. For manual policy insertion
on a custom pipeline, provide `acquisition_pipeline` (which may be the same
pipeline) or a custom provider. Do not combine `disable_external_evaluation=False` with
an explicit external-evaluation policy.

Install `azure-mgmt-storage` and `azure-identity`. Set `AZURE_SUBSCRIPTION_ID`,
`AZURE_RESOURCE_GROUP`, and `AZURE_STORAGE_ACCOUNT_NAME` to identify an existing
storage account in a disposable test scope.

### Synchronous SDK user

```python
import os

from azure.identity import DefaultAzureCredential
from azure.mgmt.storage import StorageManagementClient

subscription_id = os.environ["AZURE_SUBSCRIPTION_ID"]
resource_group_name = os.environ["AZURE_RESOURCE_GROUP"]
storage_account_name = os.environ["AZURE_STORAGE_ACCOUNT_NAME"]

with DefaultAzureCredential() as credential:
    with StorageManagementClient(
        credential,
        subscription_id,
    ) as storage_client:
        account = storage_client.storage_accounts.get_properties(
            resource_group_name, storage_account_name
        )
        tags = {**(account.tags or {}), "external-evaluation-example": "enabled"}
        updated_account = storage_client.storage_accounts.update(
            resource_group_name, storage_account_name, {"tags": tags}
        )
        print(updated_account.name)
```

### Asynchronous SDK user

```python
import os

from azure.identity.aio import DefaultAzureCredential
from azure.mgmt.storage.aio import StorageManagementClient

async def update_storage_account_tags():
    subscription_id = os.environ["AZURE_SUBSCRIPTION_ID"]
    resource_group_name = os.environ["AZURE_RESOURCE_GROUP"]
    storage_account_name = os.environ["AZURE_STORAGE_ACCOUNT_NAME"]
    async with DefaultAzureCredential() as credential:
        async with StorageManagementClient(
            credential,
            subscription_id,
        ) as storage_client:
            account = await storage_client.storage_accounts.get_properties(
                resource_group_name, storage_account_name
            )
            tags = {**(account.tags or {}), "external-evaluation-example": "enabled"}
            updated_account = await storage_client.storage_accounts.update(
                resource_group_name, storage_account_name, {"tags": tags}
            )
            print(updated_account.name)
```

### Acquisition routing and pipeline behavior

Acquisition defaults to Policy API version `2026-07-01`. Override it with
`external_evaluation_api_version="..."` on the ARM client, or `api_version="..."`
on a manually installed policy. This version is separate from the guarded
service operation's API version.

| Original operation scope | Acquisition path prefix |
| --- | --- |
| Resource group, including resources/actions below it | `/subscriptions/{id}/resourceGroups/{name}` |
| Subscription without a resource-group segment | `/subscriptions/{id}` |
| Management group, including extension resources/actions | `/providers/Microsoft.Management/managementGroups/{name}` |

Append `/providers/Microsoft.Authorization/acquirePolicyToken` to that prefix.
Use the original trusted ARM host, including sovereign-cloud hosts. A subscription
under a management group still uses its own subscription/resource-group scope.

This prototype re-enters the same ARM pipeline from the start via a weak
reference, bypassing `ExternalEvaluationPolicy` on the acquisition call to
prevent recursion. It runs upstream and downstream policies (authentication,
transport/proxy, retries, safe telemetry, and configured custom policies)
without copying policy instances, inspecting private pipeline runners, or
creating a second pipeline. Resource-only custom policies should skip
acquisition requests, and custom loggers must not log token responses.

### Compatibility with the old provider prototype

`ExternalEvaluationPolicy(provider)` and its async equivalent remain supported.
The existing `create_policy_token_provider` factories still adapt a separately
owned Policy client's subscription acquisition method. These adapters do not
gain automatic scope routing; use the built-in mode for the new scope-aware flow.
Custom providers must protect acquisition logs and redirects themselves.

The helper embeds the original serialized JSON directly in `operation.content`;
do not replace it with a parsed model or dictionary. Tokens are opaque and are
passed verbatim. A new policy instance should be used for each client pipeline.

### Prototype boundaries

- Subscription, resource-group, and management-group `PUT`, `PATCH`, `POST`, and `DELETE` operations are
  supported. GETs, unrelated denials, acquisition requests, and requests with a
  caller-supplied token are left unchanged.
- Bodies must be in-memory UTF-8 JSON, with a JSON content type, or absent.
  Streams, multipart/form data, and automatic
  ChangeSafety integration are not supported. An actionable challenge for an
  unsupported body or required change reference raises an explicit error.
- A valid nonempty token is authoritative. A 2xx response without one is failure;
  do not replay. Pass the token verbatim, including any `PoP ` prefix.
  Acquisition errors are chained beneath an `HttpResponseError` retaining the
  original 403. `PolicyTokenAcquisitionError.response` holds the buffered
  acquisition response and `.value` holds parsed details. Do not log those values.
- Standard retry/authentication policies run again on replay, but token
  acquisition itself uses ordinary retry but never restarts orchestration.
  A shared end-to-end deadline across acquisition and
  replay is not implemented in this prototype.
- Standard `ARMHttpLoggingPolicy` (`HttpLoggingPolicy`) logging stays enabled for
  both acquisition and replay (logging URL, method, status, and allowlisted headers
  while redacting the token header and omitting bodies). Token-bearing replay and
  built-in acquisition deliberately disable redirects and raw
  `NetworkTraceLoggingPolicy` debug logging (`logging_enable=False`) so plaintext
  tokens are not dumped to logs. Custom policies, telemetry, and test recordings
  must not expose tokens. Do not add this header to logging allowlists.
- Caller-supplied opaque pipelines cannot be modified by the client flag.
  They remain unchanged when the flag is absent. Manual insertion with an
  explicitly supplied acquisition pipeline remains possible.
- Do not choose the acquisition endpoint from the challenge payload.
- Live service byte-binding, authorization, LRO integration, and cross-language
  API approval remain review/validation work before this can ship.


## Contributing
This project welcomes contributions and suggestions. Most contributions require
you to agree to a Contributor License Agreement (CLA) declaring that you have
the right to, and actually do, grant us the rights to use your contribution.
For details, visit [https://cla.microsoft.com](https://cla.microsoft.com).

When you submit a pull request, a CLA-bot will automatically determine whether
you need to provide a CLA and decorate the PR appropriately (e.g., label,
comment). Simply follow the instructions provided by the bot. You will only
need to do this once across all repos using our CLA.

This project has adopted the
[Microsoft Open Source Code of Conduct](https://opensource.microsoft.com/codeofconduct/).
For more information, see the
[Code of Conduct FAQ](https://opensource.microsoft.com/codeofconduct/faq/)
or contact [opencode@microsoft.com](mailto:opencode@microsoft.com) with any
additional questions or comments.

<!-- LINKS -->
[package]: https://pypi.org/project/azure-mgmt-core/