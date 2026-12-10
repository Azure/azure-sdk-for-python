# Contributing to azure-cosmos

First, read the repository's
[contributing guide](../../../CONTRIBUTING.md). It covers pull requests,
code style, and the license agreement for every package in this repository.

This guide covers what is specific to `azure-cosmos`. It is for anyone who
changes the SDK and wants to build it and run its tests. Customers do not
need it: they install a prebuilt package, and the package `README.md` is
written for them.

Part of the SDK is written in Rust and compiled into a Python extension
module, `azure.cosmos._rust`. That module is the **Rust binding**. It
connects the Python API to the Rust driver, which sends requests to the
service backend. Building the SDK therefore compiles Rust code as well as
installing Python code. The package's `Cargo.toml` pins the driver to a
commit in [azure-sdk-for-rust](https://github.com/Azure/azure-sdk-for-rust).

For changes to the customer-facing API, see the [public API review](docs/api-review.md).

Before opening a pull request, a contributor needs to answer three questions:

1. Does the checkout build?
2. Is Python running the new build, or an older one?
3. Do the tests still pass?

The sections below answer them in that order.

## 1. What the machine needs

| Requirement | Why |
|---|---|
| Python 3.10 or newer | `requires-python` in `pyproject.toml` is `>=3.10` |
| The toolchain named in `rust-toolchain.toml` | It compiles the `_rust` module |
| The C compiler and linker tools for your operating system | The toolchain uses them to produce the module |
| The Azure Cosmos DB Emulator or an Azure Cosmos DB account | Only for tests that call the service (section 4) |

Check the toolchain from `sdk\cosmos\azure-cosmos`:

```powershell
cargo -V
```

## 2. Get the code and install the Python packages

Fork the [repository](https://github.com/Azure/azure-sdk-for-python) and
clone your fork. Then create a **virtual environment**, a private package
folder for this project, so the SDK's packages stay separate from other
projects:

```powershell
cd sdk\cosmos\azure-cosmos
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r dev_requirements.txt
python -m pip install maturin==1.15.0
```

On Linux or macOS, activate it with `source .venv/bin/activate`.

Maturin is the tool that compiles the `_rust` module and installs the SDK
into Python.

## 3. Build the checkout

From `sdk\cosmos\azure-cosmos`, in the activated environment:

```powershell
maturin develop --release --locked
```

- `maturin develop` compiles the module and installs the SDK from this
  checkout into the active environment.
- `--release` builds optimized code, the same kind customers get.
- `--locked` uses the exact library versions in `Cargo.lock`, so your build
  matches CI's.

The first build takes about ten minutes. Later builds compile only what
changed. Rebuild after every change to the compiled code. Changes to Python
files take effect without a rebuild.

To check that Python loads the new build, print where the module came from:

```powershell
python -c "from azure.cosmos import _rust; print(_rust.__file__)"
```

The file must be in this checkout's `azure\cosmos` folder. If `azure\cosmos`
also has an older `_rust` file with a longer name, such as
`_rust.cp313-win_amd64.pyd`, Python may load that one instead. Delete the
extra `_rust` files and build again.

## 4. Connect the tests to the service

Tests that send requests read the account from two environment variables:

| Variable | Meaning | When it is not set |
|---|---|---|
| `ACCOUNT_HOST` | The account's URI | `https://localhost:8081/`, the emulator |
| `ACCOUNT_KEY` | The account's primary key | The emulator's well-known key |

**On Windows**, install and start the
[Azure Cosmos DB Emulator](https://learn.microsoft.com/azure/cosmos-db/emulator).
The defaults point to it, so nothing else is needed.

**Otherwise**, use an Azure Cosmos DB for NoSQL account. Take the URI from
the account's overview page and the primary key from **Settings** >
**Keys**:

```powershell
$env:ACCOUNT_HOST = "<account URI>"
$env:ACCOUNT_KEY  = "<primary key>"
```

Use an account set aside for testing. The tests create and delete their own
databases and containers.

### Run the tests with Microsoft Entra ID

By default the tests sign in with the key. To have them sign in with
Microsoft Entra ID instead, also set:

```powershell
$env:COSMOS_TEST_DATA_AUTH_MODE = "aad"
$env:AZURE_TEST_USE_CLI_AUTH = "true"
```

The tests then use your Azure CLI sign-in (`az login`). Without
`AZURE_TEST_USE_CLI_AUTH`, they first use a service principal if
`AZURE_TENANT_ID`, `AZURE_CLIENT_ID` and `AZURE_CLIENT_SECRET` are set. That
identity may not be the one you give access to below. They still use the
key to create and delete databases and containers, so keep `ACCOUNT_KEY`
set. The emulator always uses the key.

Your identity needs permission to read and write data in the account. Save
this role definition as `expanded-actions.json`:

```json
{
    "RoleName": "ExpandedRBACActions",
    "Type": "CustomRole",
    "AssignableScopes": ["/"],
    "Permissions": [{
        "DataActions": [
            "Microsoft.DocumentDB/databaseAccounts/readMetadata",
            "Microsoft.DocumentDB/databaseAccounts/sqlDatabases/containers/*",
            "Microsoft.DocumentDB/databaseAccounts/sqlDatabases/containers/items/*"
        ]
    }]
}
```

Then create the role and assign it to yourself:

```powershell
$subscriptionId = "<subscription that holds the account>"
$resourceGroup  = "<resource group of the account>"
$accountName    = "<account name>"

az account set --subscription $subscriptionId
az cosmosdb sql role definition create --account-name $accountName --resource-group $resourceGroup --body "@expanded-actions.json"
$principalId = az ad signed-in-user show --query id -o tsv
az cosmosdb sql role assignment create --account-name $accountName --resource-group $resourceGroup --role-definition-name "ExpandedRBACActions" --scope "/" --principal-id $principalId
```

`az ad signed-in-user show` returns your object ID, the value the Azure
portal shows as **Object ID** on your Microsoft Entra user page.

## 5. Run the tests

The unit tests, in files whose names end in `_unit.py` or `_unit_async.py`,
need no account. `--noconftest` skips the shared test setup, which creates a
database in the account before any test runs. The `-o` option runs only the
unit test files:

```powershell
python -m pytest tests --noconftest -o "python_files=test_*_unit.py test_*_unit_async.py"
```

The tests marked for the emulator, with `ACCOUNT_HOST` and `ACCOUNT_KEY` set
as in section 4:

```powershell
python -m pytest tests -m cosmosEmulator
```

The other markers in `pytest.ini` select tests that need an Azure Cosmos DB
account set up for that scenario, such as more than one region.

To check the headers, request bodies, and retry counts for item writes,
run the local HTTP tests. They start their own server and need no account:

```powershell
python -m pytest --noconftest tests/create_item/test_header_wire_unit.py tests/common/test_item_writes_wire.py
```

To list the multi-region and partition-split cases without creating any
resources, run:

```powershell
python -m pytest --collect-only tests -m "cosmosMultiRegion or cosmosSplit"
```

Only run the split tests against an account set aside for that purpose.
They increase container throughput to trigger a real partition split.
