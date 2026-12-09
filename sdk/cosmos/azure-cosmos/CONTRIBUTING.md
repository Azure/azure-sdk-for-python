# Contributing to azure-cosmos

First, read the repository's
[contributing guide](../../../CONTRIBUTING.md). It covers pull requests,
code style, and the license agreement for every package in this repository.

This guide covers what is specific to `azure-cosmos`. It is for anyone who
changes the SDK and wants to build it and run its tests. Customers do not
need it: they install a prebuilt wheel, and the package `README.md` is
written for them.

Part of the SDK is written in Rust and compiled into a Python extension
module, `azure.cosmos._rust`. That module is the **Rust binding**. It
connects the Python API to the Rust driver, which sends requests to the
service backend. Building the SDK therefore compiles Rust code as well as
installing Python code.

Suppose a contributor fixes how the Rust binding returns an order read.
Before opening a pull request, they need to answer three questions:

1. Does the checkout build?
2. Is Python running the new build, or an older one?
3. Do the tests that CI runs still pass?

The sections below answer them in that order. Section 8 covers changes to
the Rust driver, which lives in another repository.

## 1. What the machine needs

| Requirement | Why |
|---|---|
| Python 3.10 or newer | `requires-python` in `pyproject.toml` is `>=3.10` |
| Public Rust 1.97, installed with `rustup` | `rust-toolchain.toml` selects it; rustup downloads it on first use |
| The C compiler and linker tools for your operating system | Rust uses them to produce the extension module |
| Network access to `crates.io` | `Cargo.toml` names the Rust driver's published version, and Cargo downloads it and the other Rust libraries from crates.io on the first build |
| The Azure Cosmos DB Emulator or an Azure Cosmos DB account | Only for tests that call the service backend (section 5) |

Install **rustup**, the public Rust installer, from
[rustup.rs](https://rustup.rs). No Microsoft sign-in is needed. Then, in
`sdk\cosmos\azure-cosmos`, run:

```powershell
cargo -V
```

The first time, rustup reads `rust-toolchain.toml`, downloads Rust 1.97, and
prints the version:

```text
cargo 1.97.1 (c980f4866 2026-06-30)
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
```

On Linux or macOS, activate it with `source .venv/bin/activate`.

`dev_requirements.txt` installs the tools the build and tests need, including
Maturin, the tool that compiles the Rust binding and installs it into Python.

## 3. Build the checkout

From `sdk\cosmos\azure-cosmos`, in the activated environment:

```powershell
$env:AZURE_COSMOS_BUILD_PYTHON_COMMIT = git rev-parse HEAD
maturin develop --release --locked --features test-probes
```

- `maturin develop` compiles the Rust binding and installs the SDK from this
  checkout into the active environment.
- `--release` builds optimized code, the same kind customers get.
- `--locked` uses the exact Rust library versions in `Cargo.lock`, so your
  build matches CI's.
- `--features test-probes` adds counters and switches that only tests use.
  The CI test suites in section 7 check for them and refuse to run without
  them. Customer wheels never include them.
- `AZURE_COSMOS_BUILD_PYTHON_COMMIT` records which commit the build came
  from. Section 4 uses it.

The first build compiles the binding and every Rust library it uses, so it
takes several minutes. Later builds compile only what changed. Rebuild after
every change to Rust code. Changes to Python files take effect without a
rebuild.

## 4. Check that Python runs the new build

The build places the compiled binding in `azure\cosmos`. On Windows it is
`_rust.pyd`. Python imports it as `azure.cosmos._rust`.

If `azure\cosmos` contains a second, older `_rust` file with a longer name,
such as `_rust.cp313-win_amd64.pyd`, Python may load that one instead.
Python tries file name endings in a fixed order, and on Windows Python 3.13
the longer ending comes first:

```powershell
python -c "import importlib.machinery as m; print(m.EXTENSION_SUFFIXES)"
# ['.cp313-win_amd64.pyd', '.pyd']
```

So after building, ask Python which file it loaded and which commit it was
built from:

```powershell
python -c "from azure.cosmos import _rust; print(_rust.__file__); print(_rust.__python_commit__)"
git rev-parse HEAD
```

The file must be in this checkout's `azure\cosmos` folder, and the two
commits must match. If `AZURE_COSMOS_BUILD_PYTHON_COMMIT` was not set, the
build records `unknown`. If the file or commit is wrong, delete the extra
`_rust` files from `azure\cosmos` and build again.

## 5. Connect the tests to the service backend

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

## 6. Smoke test one operation against the service backend

A **smoke test** is a quick check that the basic path works before running
a full test suite. Each script below sends one or two requests through the
Rust binding and prints the result:

| Operation | Script |
|---|---|
| Create | `tests\create_item\smoke_test_rust_create_item.py` |
| Read | `tests\read_item\smoke_test_rust_read_item.py` |
| Replace | `tests\replace_item\smoke_test_rust_replace_item.py` |
| Upsert | `tests\upsert_item\smoke_test_rust_upsert_item.py` |
| Patch | `tests\patch_item\smoke_test_rust_patch_item.py` |
| Delete | `tests\delete_item\smoke_test_rust_delete_item.py` |

They are not pytest tests, and unlike the tests they have no defaults: set
`ACCOUNT_HOST` and `ACCOUNT_KEY` first, even for the emulator. Then run one
directly:

```powershell
python tests\create_item\smoke_test_rust_create_item.py
```

Each script creates the database `parity_db` and its own container if they
are missing. Set `COSMOS_DB` or `COSMOS_COLL` to use different names.

| Exit code | Meaning |
|---|---|
| `0` | The round trip succeeded |
| `1` | `ACCOUNT_HOST` or `ACCOUNT_KEY` is not set, or the service backend returned an error or no response |
| `2` | `azure.cosmos._rust` cannot be imported; build the checkout first |

**A passing smoke test proves only that one request reaches the service
backend and returns.** It does not check response headers, error types, or
request options. The test suites below do.

## 7. Run the tests CI runs

CI runs the suites in `scripts\run_rust_ci.py`. Each one requires a
`--results` folder, where it writes logs and a JUnit file. The examples use a
folder under `$env:TEMP`, so the results stay out of the checkout. Running the
same command locally gives the same pass or fail decision.

**Offline Python tests** need no service backend. They need the build from
section 3, including `test-probes`. CI clears the following variables, so
clear them too:

```powershell
$env:APPLICATIONINSIGHTS_CONNECTION_STRING = ""
$env:COSMOSDBCONNECTIONSTRING = ""
python scripts\run_rust_ci.py offline --results "$env:TEMP\rust-ci\offline"
```

CI also passes `--require-installed-wheel`, which refuses a `_rust` file
loaded from the checkout. Leave it out locally, because the build in
section 3 puts `_rust` in the checkout.

**Native Rust tests** run `cargo clippy` and `cargo test` on the binding:

```powershell
$env:PYO3_PYTHON = (Get-Command python).Source
python scripts\run_rust_ci.py native --results "$env:TEMP\rust-ci\native"
```

`PYO3_PYTHON` tells PyO3, the library that connects Rust and Python, which
Python to build the tests for; CI sets it the same way.

**Tests against the service backend** live in folders named after an
operation, such as `tests\create_item\sync` and `tests\create_item\aio`.
CI selects them by pytest marker. To run the same group CI runs against the
emulator, with `ACCOUNT_HOST` and `ACCOUNT_KEY` set as in section 5:

```powershell
python -m pytest tests -m "cosmosEmulator and not cosmosSdkFaultInjection and not cosmosToxiproxy and not cosmosRustProbes"
```

The excluded groups need extra setup, such as a network fault proxy, and CI
runs each one in its own step.

## 8. Change the Rust driver

The Rust driver is not in this repository. `Cargo.toml` names its published
version, and Cargo downloads it from crates.io. So a driver fix reaches the
SDK in three steps:

1. Open a pull request in
   [azure-sdk-for-rust](https://github.com/Azure/azure-sdk-for-rust), where
   the driver lives in `sdk\cosmos\azure_data_cosmos_driver`.
2. The Rust team publishes a new driver version to crates.io.
3. Open a pull request here that raises `azure_data_cosmos_driver` in
   `Cargo.toml` and updates `Cargo.lock`.

To test a driver change with the SDK before step 2, build against a local
copy of the driver. `maturin develop` always passes `--locked` to Cargo,
because `pyproject.toml` sets `locked = true` under `[tool.maturin]`. So the
local copy must be recorded in `Cargo.lock` before Maturin runs. From
`sdk\cosmos\azure-cosmos`:

1. Create `.cargo\config.toml`, or add to it if it exists, with the path to
   your copy of the driver. Git ignores the `.cargo` folder, so the setting
   stays on your machine:

   ```toml
   [patch.crates-io]
   azure_data_cosmos_driver = { path = 'C:/src/azure-sdk-for-rust/sdk/cosmos/azure_data_cosmos_driver' }
   ```

2. Record the local copy in `Cargo.lock`, then build:

   ```powershell
   cargo update -p azure_data_cosmos_driver
   maturin develop --release --features test-probes
   ```

3. Check that the build used your copy. This prints `local`:

   ```powershell
   python -c "from azure.cosmos import _rust; print(_rust.__rust_driver_commit__)"
   ```

Cargo uses the local copy only if its version satisfies the version in
`Cargo.toml`. Otherwise it prints "patch ... was not used" and builds with
the crates.io version. For example, the driver's `main` branch may carry a
pre-release version such as `1.2.0-beta.1`, which does not satisfy `1.1.0`.
Start your change from the driver release tag that matches `Cargo.toml`,
such as `azure_data_cosmos_driver@1.1.0`.

Do not commit the changed `Cargo.lock`. When you finish, remove the
`[patch.crates-io]` lines from `.cargo\config.toml` and restore the file:

```powershell
git checkout -- Cargo.lock
```
