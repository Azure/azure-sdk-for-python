
# Azure Management Core Library

Azure management core library defines extensions to Azure Core that are specific to ARM (Azure Resource Management) needed when you use client libraries.

As an end user, you don't need to manually install azure-mgmt-core because it will be installed automatically when you install other SDKs.

[Source code](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/core/azure-mgmt-core/) | [Package (Pypi)][package] | [API reference documentation](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/core/azure-mgmt-core/)

## Experimental ARM external evaluation

This design-review prototype adds **opt-in** external-evaluation policies. Nothing
is enabled by default, and existing generated clients do not need regeneration.
The proposed API is not finalized; see
[Azure/azure-sdk#10081](https://github.com/Azure/azure-sdk/issues/10081).
Use both the `azure-core` and `azure-mgmt-core` sources from this prototype:
the accompanying core fix keeps per-operation logging overrides effective across
retries. A released minimum-core dependency must be selected before shipping.

This is the **Go-style dedicated-pipeline prototype**. When an ARM write returns
`403 RequestDisallowedByPolicy` and every blocking `PolicyViolation` has
`missingPolicyTokenDetails.shouldDeny=true`, the policy sends acquisition through
a separate pipeline, then replays the operation once on the management pipeline.
Each acquisition has a fresh call context. Customers do not create a Policy
client, and there is no dependency on `azure-mgmt-resource-policy`.

The shared ARM client accepts `external_evaluation=True`, including when generated
clients supply explicit policy lists. No generated service source is changed.
For manual policy insertion, explicitly provide a separate `acquisition_pipeline`
to the sync/async policy. Do not combine manual insertion with the client flag.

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
        external_evaluation=True,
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
            external_evaluation=True,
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

### Acquisition routing and pipeline comparison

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

This prototype builds one acquisition pipeline per opted-in ARM client by
shallow-copying the resolved management policies. It includes upstream policies
and preserves their configured credential, scopes, retry, tracing, logging, and
transport settings. It excludes external-evaluation and resource-provider
registration policies. Original and replay operations stay on the management
pipeline. Replay uses its downstream chain.

HTTP policy instances must be copied: reusing them would rewire their `next`
links. Only the management pipeline owns and closes the shared transport.

**Prototype limitation:** the factory reads private pipeline runner details and
uses shallow copies. Custom policies must support a distinct shallow copy and
must be safe if their nested mutable state is shared across pipelines.
Non-copyable policies and copies returning the original instance are rejected.
This does not prove that arbitrary custom policies can be reproduced faithfully.
A production policy-factory contract or emitter integration still needs review.

The comparison prototype instead uses the existing downstream chain, avoids
policy copies, and skips upstream acquisition policies. These are design-review
alternatives, not approved APIs.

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
- Token-bearing replay deliberately disables redirects and raw HTTP debug
  logging. Built-in acquisition also disables raw body logging and redirects.
  Custom policies, telemetry,
  and test recordings must not expose
  tokens. Do not add this header to logging allowlists.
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