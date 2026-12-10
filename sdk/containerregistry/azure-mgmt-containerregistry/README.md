# Microsoft Azure SDK for Python

This is the Microsoft Azure Container Registry Client Library.
This package has been tested with Python 3.10+.
For a more complete view of Azure libraries, see the [azure sdk python release](https://aka.ms/azsdk/python/all).

## Unreleased preview candidate

This branch contains an unpublished `16.1.0b1` candidate for provisional API version `2027-02-01-preview`.
The version and feature inclusion require owner approval; this is not available on PyPI.
The installation instructions below describe the published package, not this draft.
Do not use the draft for production or run release pipelines.

Generation uses the public [specification draft](https://github.com/Azure/azure-rest-api-specs/pull/48927)
at commit `6962feb4eac7ca5508fb70014961a4719d495153`.
The source Python emitter intentionally pins GA `2026-11-01`.
This candidate overrides only Python generation to `2027-02-01-preview` and package version `16.1.0b1`;
the source configuration and other language pins are unchanged.
The SDK repository's `eng/emitter-package.json` and lock file pin Python emitter `0.63.12`,
HTTP client Python generator `0.40.1`, and TypeSpec compiler `1.18.0`.

From the SDK repository root, use the [management SDK generation tooling](../../../doc/dev/mgmt/generation.md).
With the specification checked out at the exact commit above, synchronize and generate:

```powershell
npm ci --prefix eng\common\tsp-client
$package = "sdk\containerregistry\azure-mgmt-containerregistry"
$spec = "<spec-repository>\specification\containerregistry\resource-manager\Microsoft.ContainerRegistry\Registry"
npm exec --prefix eng\common\tsp-client -- tsp-client sync --output-dir $package --local-spec-repo $spec
npm exec --prefix eng\common\tsp-client -- tsp-client generate --output-dir $package --save-inputs `
  --emitter-options "api-version=2027-02-01-preview;package-version=16.1.0b1"
```

The locked CLI can report mixed-library warnings from its own older dependencies.
To avoid those warnings, invoke the synchronized inputs' locked compiler:

```powershell
Push-Location "$package\TempTypeSpecFiles"
node node_modules\@typespec\compiler\cmd\tsp.js compile Registry\client.tsp `
  --emit @azure-tools/typespec-python --output-dir ..\..\..\.. `
  --option "@azure-tools/typespec-python.api-version=2027-02-01-preview" `
  --option "@azure-tools/typespec-python.package-version=16.1.0b1"
Pop-Location
```

Final generation has two existing cache-example mapping warnings, not SRW model errors.
Run `sdk_update_metadata --package-path <absolute-package-path>` afterward.
The updater recognizes only dated changelog headings, so it selects the previous stable release for `Unreleased`.
Keep `[packaging].is_stable = false` and the `Development Status :: 4 - Beta` classifier afterward.
It also rewrites this README from its template; preserve this draft/provenance section.
Generation does not establish release readiness.

`RegistryProperties.single_region_write` is used for create and response models;
`RegistryPropertiesUpdateParameters.single_region_write` is used for update.
Both accept `RegistrySingleRegionWrite` or strings, matching the adjacent regional-endpoint convention.
Use `"Disabled"`, not the Python boolean `False`; omission is not an implicit disable.
The preview retains connected registry managed identity and other existing preview-only surfaces.

Merge and release remain blocked on API-owner version/cutoff and feature approval, the unmerged source draft,
service and API-manifest deployment, SDK API review, and package-version/release approval.
Preserve-on-omission PUT semantics and GET-to-PUT round trips while mutation admission is disabled require
ARM-owner signoff.
These client tests do not establish service enablement or deployment readiness.

## _Disclaimer_

_Azure SDK Python packages support for Python 2.7 has ended 01 January 2022. For more information and questions, please refer to https://github.com/Azure/azure-sdk-for-python/issues/20691_

## Getting started

### Prerequisites

- Python 3.10+ is required to use this package.
- [Azure subscription](https://azure.microsoft.com/free/)

### Install the package

```bash
pip install azure-mgmt-containerregistry
pip install azure-identity
```

### Authentication

By default, [Microsoft Entra](https://learn.microsoft.com/entra/fundamentals/what-is-entra) token authentication depends on correct configuration of the following environment variables.

- `AZURE_CLIENT_ID` for Azure client ID.
- `AZURE_TENANT_ID` for Azure tenant ID.
- `AZURE_CLIENT_SECRET` for Azure client secret.

In addition, Azure subscription ID can be configured via environment variable `AZURE_SUBSCRIPTION_ID`.

With above configuration, client can be authenticated by following code:

```python
from azure.identity import DefaultAzureCredential
from azure.mgmt.containerregistry import ContainerRegistryManagementClient
import os

sub_id = os.getenv("AZURE_SUBSCRIPTION_ID")
client = ContainerRegistryManagementClient(credential=DefaultAzureCredential(), subscription_id=sub_id)
```

## Examples

Code samples for this package can be found at:
- [Search Container Registry](https://docs.microsoft.com/samples/browse/?languages=python&term=Getting%20started%20-%20Managing&terms=Getting%20started%20-%20Managing) on docs.microsoft.com
- [Azure Python Mgmt SDK Samples Repo](https://aka.ms/azsdk/python/mgmt/samples)


## Troubleshooting

## Next steps

## Provide Feedback

If you encounter any bugs or have suggestions, please file an issue in the
[Issues](https://github.com/Azure/azure-sdk-for-python/issues)
section of the project. 
