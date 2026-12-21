# On-demand sample tests in Azure DevOps

[../../../tests.yml](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/ai/azure-ai-projects/tests.yml) uses the shared Azure SDK Python live-test job to run selected synchronous/asynchronous pytest samples in up to **four fresh public-network Standard Foundry environments**, sharing one permanent set of managed identities. Each test queue creates its own resource group (RG) with the package's Foundry Bicep bundle and deletes only its owned temporary resources.

## Workflow

Every manually queued run generates plans, checks the selected shared identities and aggregate capacity, then provisions/tests/cleans up each nonempty queue in parallel. The shared `live.tests.yml` job runs only the exact pytest sample nodes assigned to each queue. **Queueing this pipeline can incur charges.** There is no preview/run-mode selector, automatic CI/PR trigger or YAML manual-approval stage.

The internal **Plan** stage collects samples without execution and publishes a fresh plan per queue before the live stage may start. It changes no Azure resources and is not ARM `what-if`, a permission/capacity check or a regression-test job. Pester installation and unit-test execution are not part of an on-demand sample run. Maintainer checks are described below.

Defaults: **up to four RG workers**, **gpt-5.2**, version **2025-12-11**, `GlobalStandard`, capacity **10 per active queue**. The **shared identity resource group** has no default and is entered on every run. `testQueueCount` accepts 1–4 as a maximum; fewer samples produce fewer workers, never empty RGs. Model settings remain configurable and `modelVersion=auto` resolves the regional catalog default. No separate region input is required: live admission obtains the identities' actual region from Azure metadata. West US 3 remains the live-validated configuration; other regions must pass all service, quota and model checks and are not guaranteed capacity.

Selected cases are sorted by pytest node ID and divided **round-robin, without repetition**. Five cases across four workers assign cases 1 and 5 to `q1`, case 2 to `q2`, case 3 to `q3` and case 4 to `q4`. Each worker runs its assigned cases sequentially, independently of the other workers.

## One-time setup

Use the existing [Azure DevOps pipeline definition 8392](https://dev.azure.com/azure-sdk/internal/_build?definitionId=8392), which points to [../../../tests.yml](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/ai/azure-ai-projects/tests.yml); no new pipeline registration is needed. Authorize the Azure SDK package feed and `azsdk-pool`, and save these variables in the [Foundry SDK Env Vars and Secrets Library group (163)](https://dev.azure.com/azure-sdk/internal/_library?view=VariableGroupView&variableGroupId=163):

| Variable | Setting |
| --- | --- |
| `AZURE_SUBSCRIPTION_ID` | Not used by the Python pipeline; the target comes from `identityResourceGroupId`. Keep it for other languages (for example .NET) that share this group. |
| `AZURE_TENANT_ID` | Not used by the Python pipeline; the tenant is read from the identity resource group's subscription. Keep it for other languages that share this group. |
| `LLM_VALIDATION_PROJECT_ENDPOINT` | Existing Foundry project endpoint. A normal variable is supported; secret storage is optional. |
| `MCP_GITHUB_PAT` | **Secret** containing the complete GitHub PAT, including `github_pat_` or `ghp_`. Required on every run: the MCP connection is always provisioned. |
| `PROJ_CONN_OPEN_API_KEY` | **Secret** containing the TripAdvisor service key for the OpenAPI sample. Required on every run: the OpenAPI connection is always provisioned. |

The YAML imports this Library group at pipeline scope so its variables are available to **both** Plan and RunSamples. Authorize the group for the Python pipeline; there is no Library-group runtime parameter. Keep pipeline governance/metadata variables on the pipeline definition. When migrating, enter existing secret values directly in the Library as secrets: Azure DevOps does not return their stored values. Remove duplicate pipeline-level environment variables and secrets only after the group is populated and the importing YAML is published. Do not put secrets in YAML, chat, runtime parameters, command-line arguments, plans or artifacts.

The YAML variable `azureServiceConnection` is configured as **azure-sdk-tests**, an authorized Azure Resource Manager connection. It is not a Run pipeline field. Changing the connection requires updating that configuration and authorizing the pipeline; a subscription/MI name does not select or grant access to a service connection. Prefer workload identity federation. Its service principal must already have:

- Access to the explicit subscription and tenant; resource-group/deployment permissions, attachment of the existing UAMIs, and native Cosmos SQL role-assignment permissions. **Contributor** covers these management operations; workers do not need Azure IAM-administrator roles.
- The preconfigured subscription-scoped **Foundry User** grant. Workers assume Azure IAM grants exist; they never check, create or repair them.
- Access to the existing validation project and its **gpt-5.2** deployment, including the harness's file-upload and Code Interpreter operations. No validator resources or roles are provisioned by this pipeline.
- Registered providers: `Microsoft.CognitiveServices`, `Microsoft.Storage`, `Microsoft.DocumentDB`, `Microsoft.Search`, `Microsoft.ManagedIdentity`, `Microsoft.Web`, `Microsoft.LoadTestService`, and `Microsoft.Bing`.

The scripts require **PowerShell 7.2+**. Azure subscription roles do not grant Azure DevOps pipeline-edit or service-connection authorization rights. Existing organization/service-connection approvals are not bypassed.

Enter the PAT directly in the Library group's secret field. Use minimum GitHub permissions and an appropriate expiration/SSO authorization; see [GitHub MCP authentication](https://github.com/github/github-mcp-server/blob/main/docs/remote-server.md).

### Select the shared identity resource group

The run form asks for **`identityResourceGroupId`**: the full resource ID of the existing resource group that holds the shared identities, for example `/subscriptions/<subscription-guid>/resourceGroups/rg-azsdk-identities-westus3-102826_164519`. The group name must be a valid Azure resource group name (1–90 characters; letters, digits, `_`, `-`, `.`, parentheses; no trailing period). It is not a region or MI name.

The identities are created by [Deploy-Identities.ps1](https://dev.azure.com/msdata/Vienna/_git/foundry-sdk-test-resources?path=/shared-identities/infra/Deploy-Identities.ps1), which names them `mi-azsdk-sample-{project,account,search,function}-{region}-{timestamp}`. The pipeline needs only the `-project-`, `-account-`, `-search-` and `-function-` name segments; any prefix or suffix is accepted.

The subscription comes only from that resource group ID, and the tenant is the one that owns that subscription; the Library `AZURE_SUBSCRIPTION_ID`/`AZURE_TENANT_ID` values, the active-account default and other subscriptions are never used. **Plan** makes only read-only lookups (the signed-in service connection, the subscription and the resource group) and fails closed unless the service connection's tenant matches the subscription's tenant and the group exists. It then publishes only the RG name with resolution `Pending`—it invents no identity IDs or region. Read-only admission lists the managed identities in that RG and requires exactly one whose name contains each `-{purpose}-` segment (unrelated identities in the group are ignored). It then requires the `purpose`, `sample-ci-owner`, `sample-ci-retention=permanent` and `sample-ci-identity` tags set by the deployment script, one owner and one region, and binds their actual resource IDs, region, owner and principal IDs. Duplicates, missing identities, unowned/mixed sets or incomplete metadata fail closed. It verifies capacity, then publishes **resolved-sample-plan** for the workers; workers never use unresolved plans. Provider registrations and preconfigured grants are assumed to exist and are not checked. Each worker GET-rechecks identity metadata before writes and passes the four resolved resource IDs and the project principal ID to Bicep. No identity is created, replaced or granted roles by test jobs.

### Permanent identities and service grants

[Deploy-Identities.ps1](https://dev.azure.com/msdata/Vienna/_git/foundry-sdk-test-resources?path=/shared-identities/infra/Deploy-Identities.ps1) is maintained only in the common `foundry-sdk-test-resources` repository; neither Python nor .NET carries a bootstrap copy. An authorized administrator runs it from that checkout, never a worker job. Without `-Apply` it only previews (`what-if`). With `-Apply` it prompts for a subscription and region (or takes `-SubscriptionId`/`-Location`) and, after confirmation, creates:

- A permanent RG `rg-azsdk-identities-{region}-{MMddyy_HHmmss}` and four UAMIs `mi-azsdk-sample-{project,account,search,function}-{region}-{MMddyy_HHmmss}`, tagged `purpose=azsdk-sample-identities`, `sample-ci-retention=permanent`, a shared `sample-ci-owner` token and `sample-ci-identity={purpose}`. Pass the RG's resource ID to the pipeline's `identityResourceGroupId`.
- The eight **subscription-scoped** roles in [IdentityConfiguration.json](https://dev.azure.com/msdata/Vienna/_git/foundry-sdk-test-resources?path=/shared-identities/infra/IdentityConfiguration.json) for the project UAMI: Foundry User, Storage Blob Data Contributor, Storage Blob Data Owner (conditioned), Cosmos DB Operator, Search Service Contributor, Search Index Data Contributor, Storage Queue Data Contributor and Playwright Workspace Contributor.
- Subscription-scoped **Storage Blob Data Owner** and **Storage Queue Data Contributor** for the Function UAMI.
- Subscription-scoped **Search Service Contributor**, **Search Index Data Contributor**,
  **Storage Blob Data Contributor**, and **Cognitive Services OpenAI User** for the Search
  UAMI. The deployment script uses it to upload source documents and configure indexes;
  Search uses that same identity to read blobs and generate embeddings.

The script does **not** grant the pipeline service principal Foundry User; that subscription-scoped grant must exist already and is not checked by admission. Every run creates a new RG and identity set; nothing is reused or deleted.

**A newly created set does not automatically run this pipeline.** Pass its RG resource ID as `identityResourceGroupId` after reviewing the target, broad role scope and regional eligibility. The [metadata resolver](https://github.com/Azure/azure-sdk-tools/blob/main/tools/azure-ai-projects-test-resources/ci/shared/SampleCiHelpers.ps1) requires a single existing, owned identity set in that RG and never adopts unowned identities. Grants are assumed to be configured already. Do not infer workload compatibility from MI creation.

The account identity has **no grants**. The identity bootstrap creates no test workloads.
The CI cleanup never deletes these identities or grants. The new Search grants use the
existing subscription-scoped bootstrap pattern because temporary worker resources do not
exist yet; review that broad scope before approving them.

For an **existing permanent identity set**, an administrator can preview
[update-search-roles.bicep](https://dev.azure.com/msdata/Vienna/_git/foundry-sdk-test-resources?path=/shared-identities/infra/update-search-roles.bicep)
without creating replacement identities:

```powershell
az deployment sub what-if --subscription '<subscription-id>' --location '<identity-region>' `
    --template-file C:\repo\foundry-sdk-test-resources\shared-identities\infra\update-search-roles.bicep `
    --parameters identityResourceGroupName='<existing-identity-rg>' searchIdentityName='<existing-search-uami>'
```

Verify the exact existing Search identity name, owner and region first. After approval,
use `az deployment sub create` with the same explicit arguments to apply the four grants.
Do not run this administrator template from a worker or rely on workers to repair RBAC.

**Scope warning:** the service grants reach matching existing and future resources throughout the subscription, not just temporary RGs. Shared identities reduce cross-run isolation. The approved Blob Owner condition restricts only blob tag read/write and filtering to container names ending `-azureml-agent`; it omits the original generated workspace-prefix restriction, and other Blob Owner permissions remain allowed. Do not silently broaden this pattern or use it without scope review.

### Single-operator execution; no Environment setup

No dedicated ADO Environment, Exclusive lock, ADO access-token mapping or Environment-administration permission is needed by this workflow. All jobs are ordinary pipeline jobs. Existing checks on service connections, pools and other protected resources remain in force.

**The sole operator must verify that the previous run and every RG cleanup have completed before starting another live run.** The four-worker limit applies per run, not across runs; an accidental overlapping run is not automatically serialized and can exceed four RGs overall.

Read-only admission still rejects leftover temporary sample RGs, repeated/empty queue selections and insufficient aggregate account/Search/model quota. This is a point-in-time check, not a race-free mutex or hardware reservation. The default two cases need two free account and Search slots and 20 model units; four active workers need four slots and 40 units. This workflow limit is not an Azure security boundary.

## Run a sample

1. Select the reviewed branch in **Run pipeline**.
2. Set `selectionKind`, `selection`, maximum worker count, **identityResourceGroupId** and model options. No preview, connection, Library-group or region fields are shown.
3. Before queueing, verify the saved variables, configured connection, selected identity set and previous run's cleanup. **Run** authorizes provisioning billable resources after internal planning and live admission succeed.
4. Inspect offline selections/intents in **sample-plan** and actual admitted identity IDs/region in **resolved-sample-plan**, under each active queue. Each node appears exactly once; the shared live-test job starts each queue after admission.
5. Verify every queue's ADO **Tests** results and the deployment state in **sample-results-q1-<attempt>** through **sample-results-q4-<attempt>**, as applicable. Cleanup attempts run even if a test fails.

To verify repeatability, wait for all queues to pass and finish verified cleanup before queueing a second fresh batch. Each queue gets a new plan, owner token and RG; shared identities alone persist. Never reuse the first batch's workloads or overlap retries.

### Selection examples

| `selectionKind` | `selection` |
| --- | --- |
| `sample-path` | `samples/agents/tools/sample_agent_mcp_with_project_connection.py` |
| `sample-path` | `samples/agents/tools/sample_agent_mcp*project_connection*.py` (sync and async) |
| `test-id` | `sample_agent_mcp_with_project_connection` |
| `test-id` | `*test_samples_async.py::*[sample_agent_mcp_with_project_connection_async]` |
| `test-id` | `sample_agent_basic;sample_agent_mcp_with_project_connection` (OR) |

`*` and `?` are wildcards; brackets in pytest IDs are literal. Matching is case-insensitive, slash-normalized and deduplicated. Semicolons/newlines separate OR patterns. Zero matches fail; selection never falls back to all tests. Harness exclusions remain excluded. A selected sample that needs an environment variable nothing supplies is rejected during planning, before any resource is created: it is logged as an error and skipped, the other samples still run, and the run fails at the end in `ReportRejectedSamples`. Supported sample inputs come from the root `environment` output in [infra/main.bicep](https://github.com/Azure/azure-sdk-tools/blob/main/tools/azure-ai-projects-test-resources/ci/shared/infra/main.bicep), `AZURE_SUBSCRIPTION_ID`, `AZURE_TENANT_ID`, `AZURE_RESOURCE_GROUP`, and the pipeline-supplied `LLM_VALIDATION_PROJECT_ENDPOINT`. Each active queue's state carries its provisioned bindings and exact assigned pytest IDs; `live_test_job.py` validates the state and the conftest restricts the shared runner to those IDs. A queue whose samples were all rejected gets no worker.

## Shared provisioning and language adapters

The infrastructure entry points have no dependency on Python, pytest, sample paths, or
sample queries. They can prepare the same environment for .NET, Java, JavaScript/TypeScript,
Go, or Python tests. The Azure resources always deploy as one complete bundle.

The shared provisioning PowerShell, ten full-bundle Bicep modules, embedded
Search assets, Function handler and shared validation scripts are synchronized
with the .NET package. Keep these copies identical when changing resources.
Language-specific discovery, test execution and environment aliases remain
separate. The shared planner's optional `EnvironmentTemplatePath` discovers
bindings from an explicit alternate template; the default remains the full bundle.

| Layer | Entry points |
| --- | --- |
| Shared offline planning | [New-ResourceDeploymentPlan.ps1](https://github.com/Azure/azure-sdk-tools/blob/main/tools/azure-ai-projects-test-resources/ci/shared/New-ResourceDeploymentPlan.ps1) |
| Shared admission and deployment | [Invoke-ResourceProvisioning.ps1](https://github.com/Azure/azure-sdk-tools/blob/main/tools/azure-ai-projects-test-resources/ci/shared/Invoke-ResourceProvisioning.ps1), [SampleCiHelpers.ps1](https://github.com/Azure/azure-sdk-tools/blob/main/tools/azure-ai-projects-test-resources/ci/shared/SampleCiHelpers.ps1) |
| Shared cleanup | [Remove-SampleResources.ps1](https://github.com/Azure/azure-sdk-tools/blob/main/tools/azure-ai-projects-test-resources/ci/shared/Remove-SampleResources.ps1) |
| Python-only selection and admission adapter | [New-SampleDeploymentPlan.ps1](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/ai/azure-ai-projects/tests/samples/ci/New-SampleDeploymentPlan.ps1), [Invoke-SampleProvisioning.ps1](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/ai/azure-ai-projects/tests/samples/ci/Invoke-SampleProvisioning.ps1), [PythonSampleCiHelpers.ps1](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/ai/azure-ai-projects/tests/samples/ci/PythonSampleCiHelpers.ps1) |
| Python-only execution | [select_samples.py](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/ai/azure-ai-projects/tests/samples/ci/select_samples.py), [run_samples.py](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/ai/azure-ai-projects/tests/samples/ci/run_samples.py), [sample_ci_attachments.py](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/ai/azure-ai-projects/tests/samples/ci/sample_ci_attachments.py) |

### Adding resources without editing PowerShell

1. Add a Bicep resource or module to [infra/main.bicep](https://github.com/Azure/azure-sdk-tools/blob/main/tools/azure-ai-projects-test-resources/ci/shared/infra/main.bicep).
   Declare module dependencies using Bicep inputs/outputs, not script-side deployment steps.
   Do not add a sample-selection condition.
2. Expose its non-secret test inputs as explicit uppercase keys in the root
   `output environment object = { ... }` block. Offline planning discovers these keys
   without an Azure login or Bicep compiler. Keep one key per line, using the existing
   format; computed keys and an output built with `union(...)` are not supported.
   The compiled-template check verifies that discovered keys match actual ARM outputs.
3. If a new provider or extra subscription-scoped grant is required, have an
   administrator register the provider or approve and configure the bootstrap grant.
   Workers assume provider registrations and grants for the existing
   project/account/search/function identities already exist; they never check or create them.
   The existing baseline project grants and conditioned Blob Owner grant remain mandatory.
4. Run the offline regression suites and Bicep checker below, then validate live.

No PowerShell changes are needed for ordinary ARM resources and their environment
outputs. The Python runner also registers new output names as pytest options automatically:
it passes only the validated binding **names** through
`AZURE_AI_PROJECTS_TEST_ENVIRONMENT_NAMES`; values still use the existing CLI options.
There is no resource-specific option list or sanitized default for these bindings.
Outside that runner, manual pytest invocations using extra environment CLI options must
set the same metadata first, for example
`$env:AZURE_AI_PROJECTS_TEST_ENVIRONMENT_NAMES = '["NEW_RESOURCE_ENDPOINT"]'`
before passing `--new-resource-endpoint=...`. Only names belong in that JSON array,
not values. Existing preparer-derived options, live/recording flags and playback
defaults are unchanged; directly running a sample script still uses its usual environment.

This is not a generic imperative-task framework. Code publication, data-plane initialization,
specialized quota/readiness checks, new identity types, or secret delivery may still need
reviewed scripts. The shared Function publisher is such an explicit post-deployment step;
its Python handler is a test dependency, not a dependency on the Python SDK test harness.

### Calling from another SDK language

The language-neutral scripts and Bicep live in
[azure-sdk-tools/tools/azure-ai-projects-test-resources/ci/shared](https://github.com/Azure/azure-sdk-tools/tree/main/tools/azure-ai-projects-test-resources/ci/shared),
not in this repository. Copy that whole folder, including
[infra](https://github.com/Azure/azure-sdk-tools/tree/main/tools/azure-ai-projects-test-resources/ci/shared/infra),
[function_app](https://github.com/Azure/azure-sdk-tools/tree/main/tools/azure-ai-projects-test-resources/ci/shared/function_app) and
[search_documents](https://github.com/Azure/azure-sdk-tools/tree/main/tools/azure-ai-projects-test-resources/ci/shared/search_documents),
from one revision; keep their relative layout.

### Pulling the shared resources

[Get-SharedTestResources.ps1](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/ai/azure-ai-projects/tests/samples/ci/Get-SharedTestResources.ps1)
sparse-clones `<TEST_RESOURCE_REPO_FOLDER>/ci/shared` from `TEST_RESOURCE_REPO` at the requested
branch into the git-ignored `tests/samples/ci/shared` folder, replacing any previous copy and
logging the resolved commit. Both variables come from the Library group (163); the branch comes
from the **`testResourceBranch`** run parameter (default `main`). Every Plan, admission and worker
job runs it before any step that uses `shared`. Run it locally before using the adapters or the
`validation` Pester tests:

```powershell
$env:TEST_RESOURCE_REPO = 'https://github.com/Azure/azure-sdk-tools'
$env:TEST_RESOURCE_REPO_FOLDER = 'tools/azure-ai-projects-test-resources'
.\Get-SharedTestResources.ps1 -Branch main
```
The shared entry points require PowerShell 7.2+, Azure CLI with Bicep, and the existing
authorized service-principal context. They do not authenticate on behalf of the caller.
Function remote build uses the packaged handler requirements.

For example, signed in to Azure CLI as the authorized service principal:

```powershell
# Read-only scope lookups only; no manifest or Python package is required.
.\shared\New-ResourceDeploymentPlan.ps1 -OutputDirectory .\plans\q1 -QueueName q1 `
    -IdentityResourceGroupId '/subscriptions/<subscription-guid>/resourceGroups/<existing-identity-rg>' `
    -DefinitionId 8392 -BuildId 12345 -JobAttempt 1

# Read-only admission; workers must use the resolved plan it writes.
.\shared\Invoke-ResourceProvisioning.ps1 -BatchPlanDirectory .\plans -ResolvedPlanDirectory .\resolved

# Billable deployment; MCP_GITHUB_PAT must be supplied securely in this process's environment.
.\shared\Invoke-ResourceProvisioning.ps1 -PlanPath .\resolved\q1\deployment-plan.json `
    -StatePath .\results\q1\deployment-state.json -QueueName q1 -ConfirmProvisioning
```

The schema-version-1 JSON plan contains numeric run identifiers, queue `q1` through `q4`,
fresh ownership metadata, model configuration, identity resolution, and `environmentBindings`.
The shared planner creates it; callers should not invent resource names or identity bindings.
If running under Azure DevOps, use the actual definition/build/attempt IDs; runtime ownership
checks reject identifiers from another run. Other CI systems must supply equivalent numeric IDs.

After deployment, require state `status=Ready`, then load the state's `environment`
object into the language-specific test process. All bindings are nonempty strings;
only declared non-secret names are accepted. Supply any external validation configuration
separately. Shared admission does not inspect language-specific test metadata; each adapter
must validate its own test partition before calling admission.

In the caller's `finally`/always-run cleanup step, invoke:

```powershell
.\shared\Remove-SampleResources.ps1 -StatePath .\results\q1\deployment-state.json -QueueName q1 -ConfirmCleanup
```

A non-Python adapter and pipeline are not shipped here. The shared interface is prepared
for reuse; cross-language test execution still needs its own adapter and live validation.

## Bing Search, Bing Custom Search and OpenAPI integration

The native modules
[bing-search.bicep](https://github.com/Azure/azure-sdk-tools/blob/main/tools/azure-ai-projects-test-resources/ci/shared/infra/bing-search.bicep),
[bing-custom-search.bicep](https://github.com/Azure/azure-sdk-tools/blob/main/tools/azure-ai-projects-test-resources/ci/shared/infra/bing-custom-search.bicep)
and [openapi.bicep](https://github.com/Azure/azure-sdk-tools/blob/main/tools/azure-ai-projects-test-resources/ci/shared/infra/openapi.bicep)
port the corresponding `foundry-project-pool` provisioning scripts. All three are
unconditional, use fresh run-owned resources and depend only on Standard setup, not on
models or Search indexing. No deployment scripts, worker IAM grants or new identities
are added. The existing RG cleanup owns these accounts, configurations and connections.

Bing Search creates `Microsoft.Bing/accounts@2020-06-10` with kind `Bing.Grounding`,
SKU `G1`, location `global` and statistics disabled. Its project connection is `bing`,
category `GroundingWithBingSearch`. Bing Custom Search creates a separate global account
with kind `Bing.GroundingCustomSearch`, SKU `G2`, statistics disabled and connection
`bing-custom`, category `GroundingWithCustomSearch`. Both connections use API
`2025-10-01-preview`, `ApiKey` authentication, `isSharedToAll: false`, the actual
account endpoint and the pool's Azure resource metadata. ARM obtains `key1` directly
through `listKeys`; no Bing keys are pipeline inputs or environment outputs.
The bundled Bicep catalog lacks these Bing resource types, so their declarations have
narrow `BCP081` suppressions. The compiled contract checker verifies their ARM shapes.

The `agentdoc` child configuration uses API `2025-05-01-preview` and exactly these
hardcoded allowed pages (all with `includeSubPages: false` and `boostLevel: Default`):

- `https://learn.microsoft.com/en-us/azure/ai-foundry/agents/overview`
- `https://learn.microsoft.com/en-us/azure/ai-foundry/agents/how-to/tools/overview`
- `https://learn.microsoft.com/en-us/azure/ai-foundry/agents/how-to/tools/bing-grounding`
- `https://learn.microsoft.com/en-us/azure/ai-foundry/agents/how-to/tools/bing-custom-search`

Blocked and pinned domain lists are empty. This configuration is not read from `.env`
and does not broaden to the full documentation site. Outputs include the Bing connection
IDs/names, `BING_CUSTOM_SEARCH_INSTANCE_NAME` and a noninteractive `BING_CUSTOM_USER_INPUT`
about Agent Service and search tools. Bing grounding has additional costs and
[terms](https://www.microsoft.com/bing/apis/grounding-legal-enterprise); sample data
flows outside the Azure compliance boundary. An administrator must register
`Microsoft.Bing` and ensure subscription eligibility for both SKUs before a live run;
the pipeline does not register providers or repair prerequisites.

OpenAPI creates connection `openapi` with category/authentication `CustomKeys`,
target `_`, `isSharedToAll: false`, metadata type `openapi`, and
`credentials.keys.key`, matching the pool script. It is not an OpenAI account.
The external TripAdvisor service key must be saved as the ADO secret
`PROJ_CONN_OPEN_API_KEY`; the provisioning task alone maps it into a required
`@secure()` Bicep parameter. Missing, whitespace-only or unresolved pipeline values
fail before Azure calls or resource creation. No `.env` file is imported and no key
is passed on the command line. ARM stores it in the connection, not in outputs,
plans, deployment state or pytest arguments; the runner also strips inherited copies
from the sample subprocess environment. Outputs expose `OPENAPI_PROJECT_CONNECTION_ID`,
`OPENAPI_PROJECT_CONNECTION_NAME` and the pool's `TRIPADVISOR_PROJECT_CONNECTION_ID`
alias. Bicep cannot validate the external key's service access or quota; an actual
OpenAPI sample run is required to verify it.

## Browser automation integration

[browser-automation.bicep](https://github.com/Azure/azure-sdk-tools/blob/main/tools/azure-ai-projects-test-resources/ci/shared/infra/browser-automation.bicep)
ports the restored `foundry-project-pool` workspace and connection provisioning scripts.
Every active queue gets a fresh `Microsoft.LoadTestService/playwrightWorkspaces` resource
using API `2025-09-01`, in the admitted identity region. The workspace name retains the
full run hash, local authentication is disabled, and regional affinity is enabled.
Workspace creation and the connection are native ARM resources; no deployment script,
API key, browser installation or new pipeline secret is required.

The project connection is named `browserAutomation`, has category `PlaywrightWorkspace`,
uses `ProjectManagedIdentity` authentication and audience
`https://mcp.playwright.microsoft.com`, and is shared within the project. Its MCP target is
derived from the workspace's actual `dataplaneUri`, replacing the API hostname with the MCP
hostname and appending `/mcp`, exactly as in the restored pool script. Browser provisioning
depends only on Standard setup, not on model deployments or Search indexing.
The `2025-04-01-preview` Bicep type enum omits `ProjectManagedIdentity`, so only that
property's `BCP036` warning is suppressed; the compiled contract checker pins its value.

Unlike the pool script's system-assigned project identity, this bundle uses its existing,
bootstrap-owned **project UAMI**. The project identity must already have **Playwright
Workspace Contributor** (`78cf819f-0969-4ebe-8759-015c6efcd5bf`). New identity sets receive
that role from the bootstrap configuration. It is subscription-scoped, matching the
existing bootstrap pattern for disposable RGs; review that broad scope before approval.
Workers create neither identities nor IAM role assignments.

An administrator must also register
`Microsoft.LoadTestService` and verify workspace availability in the chosen region; workers
never register providers or repair prerequisites. West US 3 is listed as supported by
the provider, but registration and RBAC are independent of regional support.
Preflight does not check Playwright workspace quota. If Azure rejects workspace creation
because quota is exhausted, ARM fails provisioning and the dependent connection is not created.

Root outputs expose `BROWSER_AUTOMATION_PROJECT_CONNECTION_ID`,
`BROWSER_AUTOMATION_PROJECT_CONNECTION_NAME`, and `PLAYWRIGHT_SERVICE_RESOURCE_ID`.
Existing offline planning and dynamic pytest options consume these names automatically;
no resource-specific PowerShell plumbing, option mappings or sanitized defaults are added.
The existing Browser Automation sample uses the provisioned connection. Browser sessions
are created by the sample at runtime, not by Bicep; live-view URLs and session identifiers
must be treated as sensitive. The queue's existing RG cleanup removes the workspace and
connection, not the permanent shared identity or its role assignment.

## AI Search integration

[ai-search.bicep](https://github.com/Azure/azure-sdk-tools/blob/main/tools/azure-ai-projects-test-resources/ci/shared/infra/ai-search.bicep)
ports the Search content provisioning from `foundry-project-pool` into the unconditional
resource bundle. It reuses the Standard setup's Standard S1 Search service, storage account,
AAD-authenticated project connection and pre-existing Search UAMI. Semantic search uses
the free tier. It adds a private `documents` container and a `text-embedding-3-small`
version `1` deployment with GlobalStandard capacity `10` and `1536` dimensions. The region must
support that embedding deployment and have its own remaining model quota; the chat-model
preflight does not check embedding quota. ARM validates this additional deployment.
The Search module waits for the chat-model/MCP module before deploying its embedding
model: concurrent model deployment operations on the same Foundry account are rejected
with `RequestConflict`.

Search indexes, data sources, skillsets and indexer execution are
[data-plane APIs](https://learn.microsoft.com/azure/search/search-how-to-create-indexers),
not native ARM resources. A Bicep-managed `Microsoft.Resources/deploymentScripts` resource
runs the packaged
[search-indexing.py](https://github.com/Azure/azure-sdk-tools/blob/main/tools/azure-ai-projects-test-resources/ci/shared/infra/search-indexing.py)
under the shared Search UAMI. Following the
[AI agents reference sample](https://github.com/Azure-Samples/get-started-with-ai-agents/blob/abf8f3dabb2c30c004e9851dde0dc10f98aee6b3/src/api/search_index_manager.py),
the script uses Azure SDK clients for the Search data plane. It also uses the Blob SDK
for source uploads. The deployment container installs these dependencies separately from
the SDK under test. It uses only binary wheels from PyPI, ignores ambient pip configuration,
and verifies SHA-256 hashes for every direct and transitive dependency before installation.
It needs outbound access to `pypi.org` and `files.pythonhosted.org`. When updating
[the lock file](https://github.com/Azure/azure-sdk-tools/blob/main/tools/azure-ai-projects-test-resources/ci/shared/infra/requirements-search-indexing.txt) or the CLI image, verify the
wheel hashes and test installation against the deployment image's Python version and platform.
Azure Identity uses
ARM's existing CLI sign-in for the assigned identity; the clients manage token lifetime.
No API key, storage key or IAM grant is required.

The script uploads the CI-local
[search_documents/product_info.md](https://github.com/Azure/azure-sdk-tools/blob/main/tools/azure-ai-projects-test-resources/ci/shared/search_documents/product_info.md)
in Markdown and plain-text formats, creates the chunk/vector/semantic index, a keyless blob data source, a split and
embedding skillset, and separate Markdown and document indexers. Data sources, embedding
skills and query-time vector generation explicitly select the Search UAMI for outbound authentication;
[managed-identity connections](https://learn.microsoft.com/azure/search/search-how-to-managed-identities)
use Search API `2026-04-01`.

The index name defaults to `index-sample` and is preserved as supplied.
Data-source, skillset and indexer names replace index-name underscores with
hyphens, so an index such as `sample_index` does not produce invalid related
resource names. Azure Search allows underscores in index names, but not in
those related names.

Workers create fresh indexers and wait for their automatic initial execution;
they do not reset or manually rerun an indexer, which would race that execution.
The script requires successful executions with nonzero processed documents, rejects indexing
errors and warnings, and verifies searchable content before deployment can finish.
Only HTTP 429 responses are retried. Search handles throttling in its SDK retry policy,
and Blob uploads retry throttling separately with the Storage SDK's default retries
disabled. Other HTTP failures, including authorization failures, fail immediately.
Readiness polling continues while an indexer is still running.
The deployment script
has a 30-minute timeout and always removes its supporting resources after execution.
All indexing resources are created even when no selected sample uses Search.

Root outputs provide `AI_SEARCH_PROJECT_CONNECTION_ID`, `AI_SEARCH_INDEX_NAME`,
`AZURE_AI_SEARCH_ENDPOINT`, `AZURE_AI_EMBED_DEPLOYMENT_NAME`,
`AZURE_AI_EMBED_DIMENSIONS`, `AZURE_BLOB_CONTAINER_NAME`, and `AI_SEARCH_USER_INPUT`.
The last value supplies a question about the indexed sample product so the Search sample
does not wait for interactive input. Output names are discovered by the existing planner
and registered by the Python runner; no new option mapping or sanitized defaults are added.
This product-content index is for sample execution, not the separate Agent Lightning
question-answering service tests, which require their own document corpus.

## Function App integration

[infra/function-app.bicep](https://github.com/Azure/azure-sdk-tools/blob/main/tools/azure-ai-projects-test-resources/ci/shared/infra/function-app.bicep) translates the Function App infrastructure from the `foundry-project-pool` provisioning script. The pipeline always deploys it and publishes [function_app](https://github.com/Azure/azure-sdk-tools/tree/main/tools/azure-ai-projects-test-resources/ci/shared/function_app) for every active queue, even when no selected sample uses Function or queue bindings. There is no Function enable/disable parameter.

The sample query selects tests, not infrastructure. Every active queue receives the same resource bundle, environment bindings and prerequisite grant checks. Planning still validates each selected sample's required environment-variable names and rejects unsupported samples; that validation never adds or removes resources.

Provisioning values are internal inputs, not environment-variable configuration:

| Input | Source |
| --- | --- |
| Account and project names | Standard module outputs wired directly to dependent modules by the root Bicep template. |
| Agent name | Generated run plan. |
| Model settings | Run plan and validated regional model catalog. |
| `storageAccountName` | Standard setup's storage output. |
| `sharedFunctionIdentityResourceId` | Function UAMI in the admitted shared identity set. |

These values are passed directly to Bicep. [infra/sample-resources.bicepparam](https://github.com/Azure/azure-sdk-tools/blob/main/tools/azure-ai-projects-test-resources/ci/shared/infra/sample-resources.bicepparam) supplies only the `MCP_GITHUB_PAT` and `PROJ_CONN_OPEN_API_KEY` secrets to secure Bicep parameters; no names, identity IDs, model settings, or Function toggle are read from environment variables there.

The Function template creates a Linux **EP1** plan, a Python **3.11** Function App with Functions host **v4**, and the `weather-input-queue` and `weather-output-queue` queues. Host storage and the queue binding use the existing Function UAMI without storage keys or connection strings. Each run creates a fresh app and declares its complete settings directly; reading and merging that same appsettings resource during deployment would introduce an ARM circular dependency. Premium capacity is billable for every active queue, regardless of sample selection, and must be available in the selected region.

Before any queue can provision resources, admission and worker preflight require preconfigured subscription-scoped Storage Blob Data Owner and Storage Queue Data Contributor grants for the Function identity, and Storage Queue Data Contributor for the project identity. Worker jobs never create these grants. The shared-identity bootstrap includes them for new sets; existing sets require a separately approved grant update.

The pipeline publishes only the three handler package files and checks for `queue_trigger` indexing up to 30 times, ten seconds apart, before starting the sample. This allows for host startup after publication; missing indexing or an Azure query error still fails provisioning. The five non-secret Function outputs become sample inputs: `FUNCTION_APP_NAME`, `FUNCTION_APP_URL`, `STORAGE_INPUT_QUEUE_NAME`, `STORAGE_OUTPUT_QUEUE_NAME`, and `STORAGE_QUEUE_SERVICE_ENDPOINT`. These are sample environment variables, not provisioning configuration. No `FUNCTION_APP_KEY` is retrieved or output.

The package's [pytest environment hook](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/ai/azure-ai-projects/tests/conftest.py) registers these Function inputs
from the runner's binding-name metadata, just like any other provisioned resource.
Both hyphenated and underscored CLI spellings are accepted. No Function-specific option
mapping or sanitized playback default is needed. Explicit CLI values are copied to the
sample environment; an omitted value leaves the existing environment unchanged.

## Safety and results

- **Explicit targets and identity:** task, plan and state subscription/tenant IDs must match the same authorized service-principal identity. No fallback to an active account, another tenant, or a developer's login.
- **Live preflight:** check Search Standard offerings/service quota, Cosmos subscription-region access, the pinned template's Storage SKU restrictions, model availability, and separate account/model quotas. Missing or invalid evidence fails closed. Provider registrations and IAM grants are assumed to exist; missing prerequisites surface as Azure deployment or runtime errors. These checks do not reserve capacity or change region, SKU, registration or policy.
- **Reviewed local Bicep:** [infra/standard-shared-identities.bicep](https://github.com/Azure/azure-sdk-tools/blob/main/tools/azure-ai-projects-test-resources/ci/shared/infra/standard-shared-identities.bicep) is a local UAMI composition based on the unchanged official reference pinned by [infra/standard-setup.lock.json](https://github.com/Azure/azure-sdk-tools/blob/main/tools/azure-ai-projects-test-resources/ci/shared/infra/standard-setup.lock.json), not an unchanged upstream deployment. The official 14 sources remain checksum-verified maintainer references; workers do not download them. State is saved before the first resource mutation.
- **Run-unique names:** the local template retains the full 13-character `uniqueString` hash of the resource group ID and saved deployment timestamp for account, project, Storage, Cosmos DB and Search names. It does not truncate the hash to four characters, which caused global storage-name collisions. The hash stays stable within a plan and changes for each fresh run.
- **Fresh workloads only:** every queue creates a Foundry account/project, Storage, Cosmos DB, Search, three AAD connections, two capability hosts, a native Cosmos data grant, chat and embedding model deployments, an MCP connection, an indexed document container, a keyless Playwright workspace and project connection, Bing Search and Bing Custom Search accounts/connections with a custom configuration, an OpenAPI connection, and its own Function App, hosting plan and queues with published handler code. Only the four selected UAMIs are reused. No worker Azure IAM assignments, Application Insights or ACR are created. `GlobalStandard` inference may run globally despite resource colocation; Bing resources use `global`.
- **Secrets:** only provisioning receives the PAT, through an environment-backed Bicep `@secure()` parameter. The connection stores the full Bearer token; the sample receives only its connection ID. No job explicitly maps an ADO access token; the sample subprocess strips any inherited token and the PAT. The external validator endpoint is passed only through the preflight/test environment and excluded from plans, state, Bicep outputs and pytest arguments.
- **Additional connection secrets:** the OpenAPI key is also provisioning-only and supplied through a secure Bicep parameter; the runner strips inherited copies before launching samples. Bing keys are retrieved only by ARM expressions within the connection resources. None are environment outputs, plan/state values or pytest arguments.
- **Readiness:** bounded read-only retries precede sample execution. An already-started sample is never retried automatically.
- **Logs:** results attach the shared executor's sanitized API/print log and print-only output log through native JUnit markers. Captured console/JUnit reports are redacted; raw sample prints/live logging cannot bypass capture. Only verified run-owned attachment paths are published. Validator input remains the original in-memory output. Logs can still contain test data; use suitable access and retention settings.
- **Cleanup:** each queue's `always()` step requests asynchronous deletion after failure/cancellation, verifying its independently supplied queue, exact state/plan binding, full group ID and all four CI purpose/run/owner/queue tags. State is marked `CleanupRequested` after Azure accepts a delete request, not after deletion completes; a group already absent is marked `CleanedUp`. `-WhatIf` never marks completion. Sibling queues, shared identities/validation resources, permanent grants and separately retained projects are untouched.

Provisioning can incur standing charges. Agent loss, hard termination or Azure errors can prevent cleanup; expiry tags are metadata, **not automatic deletion**. Review state and inventory before manual cleanup. Soft-deleted Foundry records are not purged automatically. Use task errors, per-queue state/inventory and pytest output for troubleshooting; raw secure deployment bodies are suppressed. Compilation and bootstrap verification do not prove live UAMI Standard deployment or sample success.

## Files

| Runtime file | Responsibility |
| --- | --- |
| [New-SampleDeploymentPlan.ps1](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/ai/azure-ai-projects/tests/samples/ci/New-SampleDeploymentPlan.ps1) | Python compatibility checks and test metadata added to a shared infrastructure plan. |
| [Invoke-SampleProvisioning.ps1](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/ai/azure-ai-projects/tests/samples/ci/Invoke-SampleProvisioning.ps1) | Python partition validation and delegation to the shared provisioner; preserves existing pipeline calls. |
| [Remove-SampleResources.ps1](https://github.com/Azure/azure-sdk-tools/blob/main/tools/azure-ai-projects-test-resources/ci/shared/Remove-SampleResources.ps1) | Exact queue/ownership-checked cleanup. |
| [SampleCiHelpers.ps1](https://github.com/Azure/azure-sdk-tools/blob/main/tools/azure-ai-projects-test-resources/ci/shared/SampleCiHelpers.ps1) | Language-neutral identity metadata, ownership, output, quota and error-handling guards. |
| [test_search_indexing.py](https://github.com/Azure/azure-sdk-tools/blob/main/tools/azure-ai-projects-test-resources/validation/test_search_indexing.py) | Shared offline tests for the Search data-plane executor. |
| [select_samples.py](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/ai/azure-ai-projects/tests/samples/ci/select_samples.py), [live_test_job.py](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/ai/azure-ai-projects/tests/samples/ci/live_test_job.py) | Real sample collection/selection, per-queue state validation and readiness for the shared live-test job. |
| [sample_ci_attachments.py](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/ai/azure-ai-projects/tests/samples/ci/sample_ci_attachments.py) | Sanitized shared-log attachments and captured report publication. |

## Maintainer validation (separate from sample runs)

Retained Python unit tests live in this directory and mocked PowerShell tests of the Python adapters live under [validation](https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/ai/azure-ai-projects/tests/samples/ci/validation). Tests of the shared scripts, [the Bicep checker](https://github.com/Azure/azure-sdk-tools/blob/main/tools/azure-ai-projects-test-resources/validation/Test-BicepTemplates.ps1) and the identity bootstrap live in [azure-sdk-tools validation](https://github.com/Azure/azure-sdk-tools/tree/main/tools/azure-ai-projects-test-resources/validation); see that folder's README. No new PR pipeline is introduced here.

- With dotenv/live execution disabled, run the Python tests using `--confcutdir=tests/samples/ci` to avoid parent service fixtures.
- Pull `shared` first (see [Pulling the shared resources](#pulling-the-shared-resources)), then run all PowerShell `*.Tests.ps1` files under `validation` using **Pester 4.10.1**. The suites isolate Azure calls and cover identity resource-group resolution and metadata checks. On-demand pipeline agents do not need Pester.
- The Bicep checker compiles the root bundle, all workload modules, the resource-group template, the administrator-only Search role update, and the secret-only parameter file with empty PAT and OpenAPI values. It checks unconditional modules, environment-contract parity, Function hosting defaults, identity-based settings, keyless Playwright configuration, Bing account/connection shapes, the four pinned Custom Search pages, secure OpenAPI credentials and non-secret outputs, and rejects Azure IAM writes in worker templates including nested deployments. Its optional `StandardTemplatePath` input also verifies and compiles the 14 unchanged cached official sources.
- Use the repository Black configuration, PowerShell syntax checks and `git diff --check`. Real harness collection must use `PYTHON_DOTENV_DISABLED=true` and fictional target IDs and must not execute samples.
