# Building and releasing the Rust-backed Azure Cosmos DB Python SDK

## Table of contents

1. [Start with the complete build-to-install flow](#1-start-with-the-complete-build-to-install-flow)
2. [Which parts become the installed SDK](#2-which-parts-become-the-installed-sdk)
3. [Which work belongs to the SDK team and which belongs to Central](#3-which-work-belongs-to-the-sdk-team-and-which-belongs-to-central)
4. [Why both setup.py and pyproject.toml exist](#4-why-both-setuppy-and-pyprojecttoml-exist)
5. [Files that control the Rust build](#5-files-that-control-the-rust-build)
6. [How Cargo builds the Rust extension](#6-how-cargo-builds-the-rust-extension)
7. [Building for local development](#7-building-for-local-development)
8. [Building and checking a wheel locally](#8-building-and-checking-a-wheel-locally)
9. [What goes inside the wheel](#9-what-goes-inside-the-wheel)
10. [Why one release needs several wheels](#10-why-one-release-needs-several-wheels)
11. [How QueryPlanInterop reaches the wheel and the running SDK](#11-how-queryplaninterop-reaches-the-wheel-and-the-running-sdk)
12. [How the pipeline builds the complete wheel set](#12-how-the-pipeline-builds-the-complete-wheel-set)
13. [How the pipeline tests and releases the wheels](#13-how-the-pipeline-tests-and-releases-the-wheels)
14. [How the pipeline chooses dependent-service regression tests](#14-how-the-pipeline-chooses-dependent-service-regression-tests)
15. [How Sphinx generates the SDK documentation](#15-how-sphinx-generates-the-sdk-documentation)
16. [What Alpha Bank installs](#16-what-alpha-bank-installs)
17. [What changes because we publish a source distribution](#17-what-changes-because-we-publish-a-source-distribution)
18. [What still needs to be decided or proved before release](#18-what-still-needs-to-be-decided-or-proved-before-release)

## 1. Start with the complete build-to-install flow

The SDK team and the customer have different jobs. We will use Alpha Bank
as the customer throughout this guide. Its **customer app** is the bank's
application code; the **SDK** is the complete Azure Cosmos DB package that
application installs and uses.

**The SDK team prepares and tests the package. Alpha Bank installs that
package and uses it in its customer app.** We want the normal customer
installation to remain straightforward even though the SDK now contains Rust.

The SDK team first **builds a wheel**: it turns source code and packaging
instructions into a `.whl` archive prepared for installation. An **archive**
groups several files into one file for storage or delivery.

The team then installs that wheel into a test **Python environment**: the
Python interpreter and the packages available to it. If the required checks
and approvals pass, the release process **publishes** the wheel, making it
available from a package service for customers to download.

Alpha Bank can then use **pip**, Python's installation tool, to select and
install the package. Pip normally obtains public packages from **PyPI**, the
Python Package Index, unless another source is configured.

### What changes when we add Rust?

The existing pure-Python SDK wheel packages Python files and supporting data.
The Rust-backed wheel also needs a **compiled extension**: a file containing
machine code that Python can load. **Compilation** turns source code into
machine code, the instructions a processor executes. This guide uses
**native code** to mean compiled code built for a particular operating system
and processor.

The Python files remain Python files. We are adding a compiled component, not
converting the whole Python SDK into Rust machine code.

The overall process becomes:

```text
SDK team maintains Python and Rust source
    -> compile the Rust component
    -> package it with the Python SDK files
    -> install and test the resulting wheel
    -> repeat for the required operating systems and processors
    -> complete release checks and publish the approved files

Alpha Bank
    -> installs a compatible wheel
    -> runs its application using the installed SDK
```

A **build target** is an operating-system and processor combination, such as
Windows x64. A **platform wheel** contains compiled code for such a target.
The processor labels x64 and ARM64 identify different machine-code families.
One compiled file cannot serve both simply because the Python source is the
same.

## 2. Which parts become the installed SDK

Before building the wheel, the SDK team needs to identify which parts it must
include. Follow a customer call that creates an order:

```text
customer app
    -> Python wrapper checks the supplied order and prepares the operation
    -> Python/Rust binding converts those inputs and calls the Rust driver
    -> Rust driver sends requests to the service backend
    -> binding and wrapper return the result or raise a Python exception
```

A **binding** makes code written in one language callable from another.
Here, it lets the Python wrapper call the Rust driver.

| Component | Owner | What the wheel includes |
|---|---|---|
| Python wrapper | Cosmos SDK team | Python files that accept customer arguments and return Python results or exceptions |
| Python/Rust binding | Cosmos SDK team | Compiled code that converts inputs, calls the driver, and converts its results |
| Rust driver | Rust driver team | Driver code compiled together with the binding into the Python extension |

The **service backend** is the remote Cosmos DB service. It is not included
in the wheel. The customer app is also separate: it imports and calls the SDK
after installation.

A **Rust crate** is a Rust project containing source and build information.
**Cargo** is Rust's build tool; it understands those projects and builds them.
A **dependency** is another library our code needs. The Rust driver is a
dependency of our binding, even though its source lives in a different
repository.

For the commands later in this guide, the **package source directory** means
the directory containing the package's `pyproject.toml`:

```text
azure-sdk-for-python\sdk\cosmos\azure-cosmos
```

### How the build obtains the Rust driver

The SDK team does not maintain a second copy of the driver in the Python
repository. The workspace `Cargo.toml` uses the driver release published on
**crates.io**, the public registry from which Cargo downloads Rust source
packages:

```toml
azure_data_cosmos_driver = "1.1.0"
```

`Cargo.lock` records version 1.1.0 and a checksum of the downloaded file, so
every machine, including CI, compiles the same driver source. No
`azure-sdk-for-rust` checkout is needed, and no build contacts GitHub.

Until 1.1.0 was published, the workspace pinned one Git commit of
`azure-sdk-for-rust`, `e23a46d` from 2026-11-30, because the driver changes
we needed were not on crates.io yet. That commit is an ancestor of the
`azure_data_cosmos_driver@1.1.0` tag, and the release adds 18 more commits.
Those commits change the query planner, the operation pipeline, session
handling, and diagnostics, so moving to 1.1.0 was a driver upgrade, not only
a change of download site. Every published crate records the commit it was
packaged from in `.cargo_vcs_info.json`. For 1.1.0 that is `0e15f47`, the
commit the tag names.

To move to a newer driver release, first disable any local driver patch in
`.cargo\config.toml`; otherwise Cargo resolves the local checkout instead
of the release. Change `version`, run
`cargo update -p azure_data_cosmos_driver`, and review the `Cargo.lock`
changes. `tests\common\test_build_configuration_unit.py` checks the version
in both files, so update it at the same time.

To try unreleased driver changes from a local checkout, see
[Build against a local driver checkout](#build-against-a-local-driver-checkout).

A stable SDK release must use an approved stable driver, not a preview
dependency.

A customer installing our wheel does not separately install a Rust driver
package. Next, we need to distinguish who prepares that wheel from who runs
the shared build and release process.

## 3. Which work belongs to the SDK team and which belongs to Central

The **Cosmos SDK team** maintains the Python wrapper, binding, package settings,
and tests. **Central** is the shared engineering team that maintains build and
release tools used by multiple SDK packages.

For example, the SDK team can request a Windows ARM64 wheel. Central must
provide a machine that can build it and an environment that can run its tests.
Declaring the target does not create those environments.

| Work | SDK team | Central team |
|---|---|---|
| Package contents | Specify the Python files, extension, data, and dependencies | Run the shared tools that build and collect the package |
| Platform coverage | Request the supported wheel targets and supply tests | Provide build machines and execute the required tests |
| Version changes | Approve the package version and identify every copy that must agree | Make shared version commands update those copies together |
| Publication | Identify the approved files and release requirements | Apply signing and publication rules through shared release tools |

A **pipeline** is an automated sequence of work, such as building a package
and testing it. Some requested shared behavior is still
[pending with Central](#central-changes-still-required). An SDK setting is a
request for that behavior, not proof that the shared tools implement it.

We will return to the full pipeline after following one local build. First,
we need to understand how the package tells its build tools what to do.

## 4. Why both setup.py and pyproject.toml exist

The build needs more than code. It also needs **package metadata**: the package
name, version, Python requirements, and dependencies that pip will read.

**Both files existed before the Rust integration, but they had different jobs.
With Rust, we are expanding what `pyproject.toml` controls, not introducing it
for the first time.**

Existing pure-Python production branches retain their packaging path. In this
Rust-backed source tree, however, every distributable wheel must contain the
Rust extension. Keeping `setup.py` for metadata must not create a second build
route that silently omits it.

### Before Rust: setup.py controlled packaging

The SDK team needed to collect the Python SDK files and prepare the wheel and
source archive that customers could install. These are different outputs:
a wheel supplies installation-ready files; a **source distribution**, or
**sdist**, supplies source files and instructions for building a wheel.
Section 17 covers the extra requirements for building from Rust-backed source.

The legacy Cosmos build used **setuptools**, an open-source Python packaging
tool. Setuptools is not Cosmos-specific. "Legacy"
here describes our existing Cosmos packaging process, not the tool itself.

Our `setup.py` supplied instructions to setuptools, such as:

> "Call this package `azure-cosmos`. Read its version from `_version.py`.
> Include these Python packages and data files. Declare these dependencies
> and Python requirements."

The legacy build commands followed this path:

```text
Build command
    -> setup.py supplies the package instructions
    -> setuptools performs the packaging
    -> a pure-Python wheel or source archive is produced
```

`setup.py` is Python code used during packaging. It is not code that
Alpha Bank calls when its customer app uses the installed SDK.

### Before Rust: pyproject.toml held other tool settings

The pre-Rust `pyproject.toml` was **already used**, but it did not direct the
Cosmos package build. TOML is the format used to write these settings; it is
not a tool that runs the build.

It selected repository checks, such as checks for likely Python mistakes,
and held settings for other packaging tools. Those settings did not tell
setuptools which files to put in the Cosmos wheel.

So the responsibilities were:

```text
setup.py
    -> describes the package to setuptools

pyproject.toml
    -> configures repository checks and other tooling
```

The important distinction is **"not used to direct packaging," rather than
"not used."**

### With Rust: pyproject.toml also controls the new build path

A Rust-backed wheel requires more than collecting Python files. The build must
compile the Rust code and include the resulting Python-loadable extension.

For this path, we use **Maturin**, an open-source tool for building Python
packages containing Rust code. Maturin invokes Cargo and packages the compiled
extension together with the Python files.

A **build backend** is the component a Python build tool calls to create the
package. We call ours the **SDK package builder**:
`azure_cosmos_package_builder.py`. It prepares the inputs and calls Maturin.
Its exact configuration is explained below.

Our `pyproject.toml` retains the existing repository settings and adds these
responsibilities:

| Section | What it tells the build tools |
|---|---|
| `[project]` | "The customer-facing package is `azure-cosmos`. Here are its version, Python requirements, and dependencies." |
| `[build-system]` | "Call this component to carry out the package build." |
| `[tool.maturin]` | "Here is the Rust binding to compile, the Python source to include, and the extension's Python import name." |

The Python package information matters because the internal Rust binding has
its own name and version. Customers are installing `azure-cosmos`, not a
separately named Rust package.

### How package metadata and the running SDK keep the same version

Suppose pip reports that Alpha Bank installed version `5.0.0`, but the SDK
reports `4.17.2` when the app asks for its version. The developer cannot tell
which release is running. These numbers illustrate a mismatch; they are not
approved release versions.

The wheel and installed SDK must report the same version.
**`_version.py` is the version authority.** The other release
files carry copies or descriptions of that version:

| File | What its version means |
|---|---|
| `_version.py` | The Python SDK version |
| `pyproject.toml`, `[project].version` | The package version Maturin puts in distribution metadata |
| `api.metadata.yml`, `packageVersion` | The package version associated with the API metadata |
| The first release heading in `CHANGELOG.md` | The release described by the newest notes |

`setup.py` obtains the version from the SDK-owned version-check helper, which
reads `_version.py` without loading the SDK itself. Maturin still reads the
static copy in `pyproject.toml`. The Rust binding crate's version is separate and
does not determine the Python package release. The built extension does not
expose the crate version. Use `azure.cosmos.__version__` for the package
version.

### Updating a release without leaving stale copies

The SDK records that it needs synchronized version updates:

```toml
[tool.azure-sdk-build]
synchronize-version-metadata = true
```

**Pending Central work:** the shared versioning tools do not
implement this setting. Setting it to `true` does not currently make a
version command update all four files.

Central needs to extend the shared commands so one approved version update
also synchronizes the static package version, API metadata, and newest
changelog heading. The stability **classifier**, a metadata label identifying
a stable or beta release, must also agree in `setup.py` and `pyproject.toml`.

After that support is integrated, the intended workflow is to approve the
exact release version and release date, then run the following command from the
package directory. Replace the placeholders with the approved values, using
`YYYY-MM-DD` for the date:

```powershell
sdk_update_version --package-path . --version "<approved-version>" --release-date "<approved-release-date>"
```

This is the intended synchronized-update workflow, not a claim that the
current command implements it. It does not publish a package.

The same synchronization is needed in `sdk_set_version`,
`sdk_increment_version`, and `sdk_set_dev_version`, including development
changelog updates. Central's implementation must restore the original files
and fail if an update or validation step fails, rather than leave a partially
updated version.

Until that integration is available, the release owner must keep all four
version files aligned. For the planned v5 preview, set all four to `5.0.0b1`
on the preview branch. The build checks that the versions match; it does not
update them or check the classifiers. Set `Development Status :: 4 - Beta`
in both `pyproject.toml` and `setup.py` before building. It is the `b1` in
the version, not the classifier, that tells pip this is a prerelease.

### What happens if someone changes only one file?

Before calling Maturin, our SDK package builder checks all four versions. The
setuptools metadata commands perform the same check. A mismatch
stops the build with the disagreeing filenames and versions; it does not
silently select one copy or repair the checkout during packaging.

The check also runs when preparing source archives, installing a checkout
for development, or answering package-information requests. Source archives
include the helper and its metadata inputs so a later build from the archive
can perform the same check. Packaging tests verify that a mismatch is rejected
before either builder is called.

The build check compares only versions. The rest of the package information
written in both `setup.py` and `pyproject.toml` is compared by a unit test,
`test_pyproject_and_setup_py_metadata_match` in
`tests\common\test_build_configuration_unit.py`, which the pipeline's
offline Python tests run (section 13). This covers the name, required Python version,
dependencies, the `aio` extra, classifiers, description, license, authors,
maintainers, keywords, project links and readme. A difference fails the test,
not the build.

### What the PyPI page shows

The package description on PyPI is the file named by `readme` in
`pyproject.toml`: `README.md`. When the wheel is built, the file's text is
copied into the wheel's `METADATA` file, and PyPI shows it on the package
page.

PyPI is not the only place customers read this file. Central's release
tooling treats each package's `README.md` as its customer documentation and
publishes it to learn.microsoft.com (`eng\common\scripts\Package-Properties.ps1`
and `Update-DocsMsMetadata.ps1`).

So `README.md` contains customer information only. Building and testing the
SDK is described in `CONTRIBUTING.md`. `README.md` does not link to
it yet. The link pointed to the guide on `main`, where it does not exist
until this branch merges, so the pipeline's link check reported it as broken.

We considered two other layouts:

| Layout | Why we did not use it |
|---|---|
| Keep the build and test steps in `README.md` | Customers install a prebuilt wheel. They would still read steps they never need, such as installing Rust |
| Keep `README.md` for developers and point `readme` at a separate customer file | Fixes PyPI only. learn.microsoft.com would still publish the developer steps from `README.md` |

For example, an Alpha Bank developer who looks up `azure-cosmos` on PyPI or
learn.microsoft.com sees how to install and use the SDK, not how to compile
it.

Most packages in this repository also add `CHANGELOG.md` to the description,
using a setuptools-only setting that accepts a list of files. Maturin accepts
one file, so we link to the changelog instead: the `Changelog` entry in
`[project.urls]`, which PyPI shows beside the description. `setup.py` uses
the same README-only description and the same links, so both files describe
the same page.

For the v5 preview, keep the latest changelog from `main` and add one
`5.0.0b1` entry above it. Link that entry directly to the customer migration
guide; a link to the PR is not a substitute for upgrade instructions. In
both metadata files, point `Changelog` at `CHANGELOG.md` in the preview's
release tag (`azure-cosmos_5.0.0b1`), not at `main`, which carries the v4
notes. Verify that both the changelog and guide links resolve before publishing.

<a id="what-the-sdk-owned-build-helper-does"></a>

### What the SDK package builder does

Our `[build-system]` section selects:

```toml
build-backend = "azure_cosmos_package_builder"
```

`build-backend` is the standard Python packaging key; its value names our
Python module without the `.py` extension. This selects the SDK package
builder rather than calling Maturin directly.
The package builder checks the version information and, when supplied, temporarily
places additional compiled libraries among the files Maturin will package.
Section 11 follows the separate query-planning library that needs this step.

For a wheel build, the package builder's added work is:

```text
Check that the SDK version and release metadata agree

If matching additional compiled libraries were supplied:
    temporarily copy them into the Python package directory

Call Maturin to build the wheel

Remove the temporary copies from the source checkout
```

The completed wheel retains the packaged files. The cleanup affects the
temporary source-checkout copies. This temporary copying before packaging is
called **staging**.

**The package builder does not replace Maturin or compile Rust itself.** If no
additional compiled libraries are supplied, it skips that preparation
and still calls Maturin.

For one wheel, the tools now have distinct jobs:

```text
SDK package builder
    -> checks version information and prepares supplied library files

Maturin
    -> invokes Cargo and packages the Python files with the Rust extension

Cargo and the Rust compiler
    -> build the Rust code
```

### Why setup.py must remain

Repository tools still inspect setuptools metadata, such as the package name,
version, and dependencies. **In this Rust-backed tree, `setup.py` is a
metadata-only compatibility entry point, not an alternative package builder.**

Without that boundary, `python setup.py bdist_wheel` can package the Python
files and `_rust.pyi` without compiling Rust. The resulting same-version
`py3-none-any` wheel looks installable but lacks the compiled extension.
`any` identifies a wheel that claims no operating-system or processor
restriction, which is wrong for this compiled SDK. The `.pyi`
file describes the interface for developer tools; Python cannot execute it
as the Rust extension.

| Command | Behavior in this Rust-backed tree |
|---|---|
| `python setup.py --name` or `--version` | Returns package information. |
| `python setup.py egg_info` or `dist_info` | Produces metadata for compatible tooling. |
| `python setup.py bdist_wheel`, `sdist`, or other build/install commands | Fails before executing commands and directs the caller to the supported build path. |
| `python -m build --wheel` or `--sdist` | Uses the SDK package builder, which delegates native packaging to Maturin. |
| `python -m pip install -e .` | Uses the SDK package builder to install the checkout for development, explained in section 7. |

A mixed command such as `python setup.py egg_info bdist_wheel` also fails
before either command runs. Keeping the metadata commands available does
not permit an incomplete setuptools source archive or Rust-less wheel.

This restriction applies to the Rust-backed source tree, not the historical
pure-Python production branch. Package metadata in `setup.py` and
`pyproject.toml` must still agree.

## 5. Files that control the Rust build

Before the SDK team can build a Rust-backed wheel, the build needs answers to
three questions:

1. Which Rust code should we build, and which libraries does it need?
2. Which exact versions of those libraries should we use?
3. Which Rust compiler should build them?

These are separate decisions. Choosing a driver version does not choose a
compiler, and choosing a compiler does not fix the versions of every library.

The files below record those decisions so developers and pipeline builds do
not have to make them from scratch each time.

### Start with the files and their responsibilities

Cargo manages the Rust build and its dependencies. It obtains their source
and invokes **`rustc`**, the
Rust compiler, to compile the code.

The relevant files are inside the package source directory:

| File | Question it answers |
|---|---|
| `Cargo.toml` | "How is the Rust work organized, and which settings and dependency declarations are shared?" |
| `azure_cosmos_rust\Cargo.toml` | "What is our Python-facing Rust binding, and what does it need to build?" |
| `Cargo.lock` | "Which exact dependency versions and sources have been selected?" |
| `rust-toolchain.toml` | "Which Rust build tools should this checkout use by default?" |
| `ms-rust-toolchain.toml` | "Which Rust build tools should the pipeline use for official wheels?" |

There are two files named `Cargo.toml`, but they do not have the same job.

### The package-level Cargo.toml: shared settings

The package-level file defines a **workspace**: a collection of Rust projects
managed together, with shared settings and a shared lock file. It can contain
just one project.

The workspace's member selection is:

```toml
[workspace]
members = ["azure_cosmos_rust"]
```

The `members` line says:

> "The Rust project in the `azure_cosmos_rust` directory belongs to this
> workspace."

That project is our binding. The driver is an external dependency, not a
second member of this Python repository's workspace.

The package-level file provides settings that the binding can reuse:

- The driver's version (currently `1.1.0`, downloaded from crates.io).
- Dependency version requirements.
- The declared minimum Rust compiler version.
- Information such as the license and authors.

For example, it contains:

```toml
[workspace.dependencies]
tokio = "1"
```

**Tokio** is a Rust library used by the binding to run asynchronous work:
work that can wait for a network response without preventing other scheduled
work from progressing.

This declaration permits compatible Tokio versions in the `1.x` series. It
does not mean "download the newest Tokio version on every build." The exact
selection is recorded separately in `Cargo.lock`.

### Release build settings: Cargo's defaults, on purpose

A **release profile** is a set of optional Cargo settings for optimized
builds. Three of them are often suggested to make the compiled file smaller:

- **LTO** (link-time optimization): optimize all the Rust code together
  instead of one library at a time.
- **`codegen-units = 1`**: compile each library as one piece, so the compiler
  sees more code at once.
- **Strip**: remove the names of internal functions from the compiled file.

Cargo reads these settings only from the package-level `Cargo.toml`, the file
at the top of the build. Neither of our `Cargo.toml` files sets them, so every
wheel uses Cargo's defaults.

We measured before deciding. On Windows x64, the release extension was
11.35 MB with the defaults and 11.71 MB with all three settings turned on.
Stripping saves little on Windows because the debug information is already
in a separate `.pdb` file, and LTO made the file larger.

Linux and macOS were not measured. Stripping might shrink those files, but it
also removes the Rust function names that a crash report on a customer's
machine would otherwise show. We keep the defaults until a Linux wheel built
by the pipeline shows a saving worth that cost.

The Rust SDK repository sets no release profile either, but that is not a
precedent. It publishes source code, and Cargo ignores profile settings that
come from dependencies, so the customer's own project chooses them. We ship
an already-compiled file, so our package-level `Cargo.toml` is the one that
decides.

### The binding's Cargo.toml: what this Rust project needs

The file inside the binding directory describes its name, the library it builds, and
the dependencies it uses. Cargo documentation calls a `Cargo.toml` file a
**manifest**: the file describing a Rust project or workspace.

The binding can reuse a declaration from the package-level file:

```toml
tokio = { workspace = true, features = ["rt-multi-thread", "macros"] }
```

Read this as:

> "This binding needs Tokio. Use the dependency declaration from the
> workspace, and enable these additional Tokio capabilities."

A **feature** is a named switch enabling optional functionality in a Rust
library. The `features` list selects capabilities, not a different library
version.

`workspace = true` explicitly requests the shared declaration. Putting a
dependency in the workspace file does not automatically make every member
use it.

In this package, the binding takes every dependency version from the
workspace file. Keep that file limited to dependencies the binding uses.
Cargo does not warn about an entry that no member uses, so remove the entry
when the binding stops using that dependency.

This explains why the two files are not duplicates:

```text
Package-level Cargo.toml
    -> provides shared settings and dependency declarations

Binding's Cargo.toml
    -> declares what the binding uses
    -> reuses selected settings from the package-level file
```

Normal builds and tests must use the same selected driver source. When the
SDK team updates it, they must also check that the new driver still provides
every feature requested by the binding. A renamed or removed feature should
fail configuration checks rather than be silently omitted.

The binding and driver also exchange values defined by the `azure_core` Rust
library. If the binding creates a value using one copy of that library but
the driver expects the type
from a different copy, the compiler can reject the call even when the types
have the same name. Their dependency selections must therefore allow them to
use the same crate's types.

### Cargo.lock: the exact dependency selections

Knowing that we allow Tokio `1.x` is not enough to identify which version a
particular build should use. That is the job of `Cargo.lock`.

For an illustrative selection:

```text
Cargo.toml
    -> allows Tokio "1"

Cargo.lock
    -> records Tokio 1.52.3
```

The important difference is the allowed series, `1.x`, versus one exact
selected version, `1.52.3`. A normal build reuses the selection.

The lock also records dependencies needed by our dependencies. For example,
the binding needs the driver, and the driver needs other libraries. Those
additional libraries are **indirect dependencies**.

**Cargo generates and maintains `Cargo.lock`; we should not manually edit its
dependency entries.** Checking it into Git lets builds reuse the reviewed
selections rather than independently choose versions.

A lock file does not promise byte-for-byte identical builds. Compiler versions,
target platforms, and other inputs still matter. Nor does it freeze driver
files when a developer overrides the pin with a local checkout: those source
files can still change.

### How we prevent a build from silently changing dependencies

Our Maturin configuration in `pyproject.toml` includes:

```toml
[tool.maturin]
locked = true
```

For our wheel build, this means:

> "Use the existing lock file. If the build cannot proceed without changing
> it, stop with an error instead of quietly choosing another dependency set."

A direct Cargo command expresses the same requirement with `--locked`.
The build fails if the lock is missing or dependency resolution requires
changing it.

**Locked does not mean offline.** Cargo can still download the already-selected
dependency sources if the machine does not have them. The lock controls which
dependencies are used, not whether the build needs network access.

This separates two activities:

| Activity | Expected behavior |
|---|---|
| Building a wheel from reviewed source | Reuse the checked-in dependency selections |
| Deliberately updating dependencies | Let Cargo update the lock, review the changes, and commit them |

For example, when changing the driver:

```text
Change the dependency declaration
    -> use Cargo to resolve the updated dependencies
    -> review the resulting Cargo.lock changes
    -> test the SDK
    -> commit the configuration and lock changes together
```

A normal build does not update everything merely because newer versions exist.
Cargo provides `cargo update` for requesting dependency updates.

The team must also confirm automated update coverage. **Dependabot**, GitHub's
dependency-update service, is one possible mechanism for proposing changes
through pull requests. A locked build prevents unreviewed changes during
packaging; it does not replace dependency maintenance.

### rust-toolchain.toml: selecting the build tools

So far, the files have described source code and library versions. We still
need the programs that compile that source.

A **Rust toolchain** includes Cargo, `rustc`, and the Rust **standard library**,
the basic support code supplied with Rust rather than obtained as a separate
project dependency.
Our `rust-toolchain.toml` currently contains:

```toml
[toolchain]
channel = "1.97"
profile = "minimal"
components = ["clippy"]
```

The `channel` selects the default toolchain for this checkout. `1.97` is the
public Rust release. **rustup**, the public toolchain manager, reads this
file and downloads that release automatically, so anyone can build from a
checkout without Microsoft access.

Official wheels are built with Microsoft's own build of the same Rust
release. A second file, `ms-rust-toolchain.toml`, selects it:

```toml
[toolchain]
channel = "ms-prod-1.97"
profile = "minimal"
components = ["clippy"]
```

`ms-prod-1.97` is an internal Microsoft toolchain channel. It requires
**msrustup**, Microsoft's internal toolchain manager; public rustup cannot
resolve it. Rust tools never read `ms-rust-toolchain.toml` on their own.
Before the pipeline installs Rust, it copies this file over
`rust-toolchain.toml`, so every later step in that job uses the Microsoft
compiler. Section 12 shows where that happens.

| File | Who uses it |
|---|---|
| `rust-toolchain.toml` | Anyone building from a checkout |
| `ms-rust-toolchain.toml` | The pipeline, for official wheels |

The two files must stay in step with `rust-version` in `Cargo.toml`. A unit
test checks that `ms-rust-toolchain.toml` names that version, and that
`rust-toolchain.toml` either names the same public version with the same
other settings or, in an official build after the copy, matches
`ms-rust-toolchain.toml` exactly.

Each file records a choice; machines still need the matching installation
setup and access. The channel is not an immutable compiler patch-version
pin, so release builds must also record the actual toolchain used.

`profile = "minimal"` requests basic compilation components rather than
additional tools and documentation. **It does not mean "produce a smaller
wheel" or "compile without optimization."** Installation profiles and
compilation optimization settings are different things.

`components = ["clippy"]` adds clippy, which the minimal profile leaves out.
The section "Clippy: catching risky Rust code before it ships" explains it.

### Why rust-version and rust-toolchain.toml are different

The package-level `Cargo.toml` also contains:

```toml
[workspace.package]
rust-version = "1.97"
```

The binding inherits that value. It answers a different question:

| Setting | Meaning |
|---|---|
| `rust-version = "1.97"` | "This project declares Rust 1.97 as its minimum supported compiler." |
| `channel = "1.97"` | "Use this selected toolchain by default for builds from this checkout." |

**Declaring a minimum does not install or select that compiler.**

A declared minimum is only true if something builds with it. CI builds only
with the selected toolchain, so `rust-version` names that same version. An
older minimum would be an untested promise; driver 1.1.0 already needs
Rust 1.88. A unit test fails if `rust-version` and the two toolchain files
drift apart, so update all three together.

The distinction to retain is:

```text
Cargo.toml
    -> what our Rust code needs

Cargo.lock
    -> the exact dependencies selected

rust-toolchain.toml
    -> the build tools selected for a checkout

ms-rust-toolchain.toml
    -> the build tools the pipeline selects for official wheels

rust-version
    -> the minimum compiler compatibility we declare
```

These are SDK build concerns. Alpha Bank does not need the tools when
installing a compatible prebuilt wheel. Customer source installation, if
supported, needs its own accessible toolchain path; it cannot assume access
to our internal Microsoft toolchain.

### Clippy: catching risky Rust code before it ships

The compiler rejects code that is invalid. It accepts code that is valid but
risky. Tests catch only the risks that a test happens to exercise.

**Clippy** is Rust's standard code checker. It reads our Rust code without
running it and reports patterns that are known to cause bugs, waste memory, or
confuse readers. Each kind of check is called a **lint**.

For example, calling an `async` function in Rust does not run it immediately.
It returns a **future**: a package holding the remaining work plus every local
value that work needs while it waits for the network. A container-delete
future in our binding is about 28 KB. Waiting on it directly with `.await`
places all 28 KB on the thread's **stack**, the small fixed-size memory each
thread receives. Enough of these nested together can overflow the stack and
crash the customer app. Clippy's `large_futures` lint reports this, and
`Box::pin(...)` fixes it by moving the future to general (heap) memory.

**Our lint rules live in the package-level `Cargo.toml`:**

```toml
[workspace.lints.rust]
unsafe_code = "forbid"

[workspace.lints.clippy]
large_futures = "deny"
style = { level = "allow", priority = -1 }
uninlined_format_args = "allow"
```

The binding uses these rules only because its own `Cargo.toml` contains
`[lints] workspace = true`. Without that line, the rules are ignored.

| Rule | Meaning |
|---|---|
| `unsafe_code = "forbid"` | The compiler rejects any `unsafe` block. `unsafe` turns off Rust's memory-safety checks; the binding has none and must not gain any. |
| `large_futures = "deny"` | A large future awaited on the stack is an error. |
| `style` and `uninlined_format_args` allowed | Formatting-preference lints are not reported. |

The clippy rules match the driver repo (`azure-sdk-for-rust\Cargo.toml`), so
both crates follow one policy.

**Errors block CI; warnings do not.** The native CI step runs clippy before
`cargo test`:

```text
cargo clippy
    -> any error (for example, large_futures)  -> the step fails
    -> warnings only                           -> printed; the step continues
cargo test
```

Clippy also reports warnings, such as a conversion that does nothing or a
function with too many arguments. They are shown in `cargo-clippy.log` for
cleanup but do not fail the build.

Run the same check locally from the package folder:

```text
cargo clippy --workspace --all-targets --all-features --locked
```

## 6. How Cargo builds the Rust extension

The configuration now identifies the source, dependencies, and compiler.
The next question is:

> "How do the binding and driver become a file that Python can import?"

An **import** makes a Python **module**, a unit of code, available to the
running Python program. A module can come from a Python source file or a
compiled extension. Here, the module we need to produce is `azure.cosmos._rust`.

Cargo handles the Rust build, but it does not by itself assemble our Python
wheel. This section follows the boundary between compilation and packaging.

### First, create a library Python can load

The binding's `Cargo.toml` contains:

```toml
[lib]
name = "azure_cosmos_rust"
crate-type = ["cdylib"]
```

A **dynamic library** is compiled code another program can load while running.
`cdylib` tells Cargo to create a library suitable for use by software outside
Rust, rather than a standalone command-line application.

That library also needs to understand Python's calling conventions.
**PyO3** is the open-source Rust library that supplies the Python/Rust
interface. It helps expose Rust functions and types to Python, receive Python
arguments, return Python objects, and report Python exceptions.

PyO3 is code compiled into the binding. It is not another command we run to
create the wheel.

### Cargo builds dependencies before the code that needs them

The compiler turns Rust source into machine code. A **linker** combines the
required compiled pieces and library references into the final loadable file.

The build follows the dependency relationships:

```text
Cargo reads the binding configuration and shared workspace settings
    -> uses Cargo.lock to resolve the selected dependency sources
    -> obtains any sources not already available
    -> invokes rustc for the required crates
    -> links the binding and driver code into a dynamic library
    -> writes Rust build outputs under target\
```

A dependency needed by the driver must be available before the driver can
finish building. The binding, in turn, depends on the driver.
Cargo manages this ordering; we do not manually compile the libraries one
by one.

The important result for the Python package is:

```text
compiled binding code + compiled driver code
    -> one Python extension
```

We do not ask Alpha Bank to install a separate compiled driver alongside it.
Additional libraries supplied to the packaging helper remain separate files;
section 9 shows their place in the wheel.

### Maturin gives the result its place in the Python package

Cargo knows how to build Rust projects. Maturin knows how the compiled result
belongs in this Python package.

Our `pyproject.toml` provides:

```toml
[tool.maturin]
manifest-path = "azure_cosmos_rust/Cargo.toml"
python-source = "."
module-name = "azure.cosmos._rust"
features = ["pyo3/extension-module"]
locked = true
```

Read the settings in terms of the work Maturin needs to do:

| Setting | Instruction |
|---|---|
| `manifest-path` | "Build this Rust binding project." |
| `python-source` | "Find the Python source starting in this directory." |
| `module-name` | "Make the compiled result importable as `azure.cosmos._rust`." |
| `features` | "Enable PyO3's Python-extension build behavior." |
| `locked` | "Do not silently change Rust dependency selections." |

The final `_rust` part must match the module name the compiled binding exposes.
Otherwise, Python asks to load one module name while the extension provides
another, and the import can fail.

Maturin places the extension under the Python package using the appropriate
filename:

| Target operating system | Extension location |
|---|---|
| Windows | `azure\cosmos\_rust.pyd` |
| Linux and macOS | `azure\cosmos\_rust.abi3.so` |

In a development checkout, this compiled file is a build output, not source.
The package `.gitignore` lists the extension names (`_rust*.pyd`,
`_rust*.so`, `_rust*.dylib`) so git does not offer to commit them. The
`_rust.pyi` file beside the extension is different: it is hand-written source
and is committed (section 9 explains what it is for).

Python can then import it with:

```python
from azure.cosmos import _rust
```

The `abi3` name relates to Python-version compatibility; section 10 explains
it. For now, the distinction is that Cargo produces the compiled code and
Maturin prepares it for Python.

There are then two useful workflows: install the development checkout for
editing, or create a distributable wheel. They use the same source but answer
different questions.

## 7. Building for local development

Suppose an SDK developer changes the Rust binding and wants to try that change
immediately. Repeatedly building, locating, and installing a release-style
wheel would be inconvenient.

Maturin provides a development workflow:

```powershell
maturin develop --release
```

This makes the SDK available in the developer's active Python environment.
It is not the process for collecting release wheels.

<a id="install-the-microsoft-rust-toolchain-on-a-developer-machine"></a>

### Install Rust on a developer machine

Before `maturin develop` can compile anything, the SDK developer's machine
needs the Rust build tools that `rust-toolchain.toml` selects.
[Section 5](#5-files-that-control-the-rust-build) explains that this file
selects public Rust 1.97.

Install **rustup**, the public toolchain manager, from
[rustup.rs](https://rustup.rs). Then, in `sdk\cosmos\azure-cosmos`, run:

```powershell
cargo -V
```

The first time, rustup reads `rust-toolchain.toml`, downloads Rust 1.97 and
clippy, and then prints the version:

```text
cargo 1.97.1 (c980f4866 2026-06-30)
```

No sign-in or internal feed is involved. The Rust driver and every other
Rust library come from crates.io, the public site for Rust libraries.

If `msrustup` is already installed, as described below, its copy of `cargo`
runs first. It reads the same file and starts the same public Rust 1.97, so
nothing changes for an ordinary build.

### Match the official compiler (Microsoft developers only)

Official wheels are built with `ms-prod-1.97`, Microsoft's own build of
Rust 1.97 ([section 5](#rust-toolchaintoml-selecting-the-build-tools)).
Most changes do not need it. Use it only to reproduce a problem that appears
in an official build but not in a build with public Rust.

The pipeline installs the toolchain with an Azure DevOps step named
`RustInstaller@1`, described in
[section 12](#12-how-the-pipeline-builds-the-complete-wheel-set).
That step runs only inside a pipeline. A developer machine needs a different
route, and the header of `scripts\install-msrustup.sh` names it:

> "This script is expected to be copied into any build system that needs to
> install the internal Rust toolchain, if that system cannot use an ADO
> pipeline and the Rust installer pipeline task."

**Installation therefore has two parts: the script downloads `msrustup`, then
`msrustup` downloads `ms-prod-1.97`.**

### What the script needs

Microsoft publishes `msrustup` and its toolchains in an internal **feed**: a
private download location in Azure DevOps. The feed only answers requests
that prove who is asking. That proof is an **access token**: a temporary
credential issued after the developer signs in.

A token also records which **tenant** issued it. A tenant is the
organization directory that a sign-in belongs to. One person can have
accounts in several tenants. **The feed accepts tokens from the Microsoft
corporate tenant only.** A token from another tenant is still a valid token,
but the feed refuses it with `403 Forbidden`.

The script also needs a few command-line tools:

| Tool | What the script uses it for |
|---|---|
| Git Bash | Runs the script, which is written for a Unix-style shell. |
| `curl` | Downloads from the feed. Windows includes it. |
| `unzip` | Extracts `msrustup` from the download. Git Bash includes it. |
| `jq` | Reads the feed's reply to find the latest `msrustup` version. Install it separately, for example with `winget install --id jqlang.jq -e`. |

**Use Git Bash, at `C:\Program Files\Git\bin\bash.exe`, not the `bash`
command that Windows itself provides.** The Windows `bash` command starts a
Linux environment. The script asks which operating system it is running on,
so from that environment it would download the Linux `msrustup`, which
cannot install a Windows toolchain. Git Bash reports Windows, so the script
downloads the Windows `msrustup`.

### Run the installation

First, obtain a corporate-tenant token and place it where the script looks
for it, the `MSRUSTUP_ACCESS_TOKEN` environment variable. With the Azure CLI,
name the corporate tenant and the Azure DevOps service explicitly:

```powershell
$env:MSRUSTUP_ACCESS_TOKEN = az account get-access-token `
    --tenant 72f988bf-86f1-41af-91ab-2d7cd011db47 `
    --resource 499b84ac-1321-427f-aa17-267ca6975798 `
    --query accessToken -o tsv
```

The `--tenant` value identifies the Microsoft corporate tenant. The
`--resource` value identifies Azure DevOps, the service that hosts the feed.
The script can also use `MSRUSTUP_PAT`, a personal access token created in
Azure DevOps, or the `azureauth` sign-in tool if either is available instead.

Then, from the same PowerShell window and the package directory, download
`msrustup` and install the Microsoft toolchain:

```powershell
$bootstrap = "$env:USERPROFILE\.msrustup\bootstrap"
New-Item -ItemType Directory -Force $bootstrap | Out-Null
Copy-Item scripts\install-msrustup.sh $bootstrap
& "C:\Program Files\Git\bin\bash.exe" -lc `
    'cd "$(cygpath "$USERPROFILE")/.msrustup/bootstrap" && sh ./install-msrustup.sh'
& "$bootstrap\msrustup.exe" toolchain install ms-prod-1.97 -c clippy
```

The first two commands create a working folder. The third copies the script
into it. The fourth runs the script in Git Bash, which places `msrustup.exe`
in that folder. The last command installs `ms-prod-1.97` with clippy. It
names the toolchain because `rust-toolchain.toml` selects public Rust.

If the script reports that it requires `jq` immediately after `jq` was
installed, Git Bash has not found the new program yet. Add the folder that
contains `jq.exe` to the search path inside the Git Bash command.

### What changes on the developer machine

Windows finds a command such as `cargo` by checking the folders listed in
the **`PATH`** setting, in order, and running the first match. Public Rust
already placed its own `cargo` in `%USERPROFILE%\.cargo\bin`.

`msrustup toolchain install` makes three changes:

| Change | What it means for the developer |
|---|---|
| Installs `ms-prod-1.97` | The Microsoft toolchain is now on the machine. |
| Places `%USERPROFILE%\.msrustup\multiplexers\bin` first in the user `PATH` | Typing `cargo` or `rustc` now runs `msrustup`'s copy. That copy reads `rust-toolchain.toml` and starts the selected toolchain, which is still public Rust 1.97. |
| Adds a `global-credential-providers` line to `%USERPROFILE%\.cargo\config.toml` | When a Rust package source requires sign-in, Cargo can ask `msrustup` for the credential. |

**The `PATH` change applies only to terminals opened afterward.** A terminal
that was already open keeps its old `PATH`, so `cargo` still runs public
Rust's copy there. `msrustup` warns about this by saying that `cargo` and
`rustc` are "shadowed".

Installing the toolchain does not select it. To use it, open a new terminal
in the package directory and select it for that terminal only:

```powershell
$env:RUSTUP_TOOLCHAIN = "ms-prod-1.97"
Get-Command cargo
cargo -V
```

`RUSTUP_TOOLCHAIN` overrides `rust-toolchain.toml` until the terminal closes.
Do not edit `rust-toolchain.toml` instead; that change would end up in a pull
request and take the public build away from contributors.

`Get-Command` should show `%USERPROFILE%\.msrustup\multiplexers\bin\cargo.exe`.
`cargo -V` should show version `1.97.1` with an `-ms-` label, which marks a
Microsoft build.

### The first build after switching takes longer

Compiled Rust output from the previous toolchain cannot be reused, so the
first `maturin develop --release` recompiles the binding and every Rust
dependency. On one Windows developer machine, that build took about
12 minutes. Later builds recompile only what changed.

To confirm which compiler produced a build, open `target\.rustc_info.json`.
It records the `rustc` version that Cargo used. A Microsoft build carries an
`-ms-` label.

### Prepare the environment before running the command

A **Python virtual environment** gives the project its own Python package
installation area. Using one keeps the SDK and its Python dependencies
separate from unrelated projects.

For the current configuration, the developer needs:

- A suitable Python environment for the prototype's Python 3.10 minimum.
- The selected Rust toolchain, installed as described in "Install Rust on a
  developer machine".
- The operating system's required compiler/linker tools.
- Network access to crates.io, so Cargo can download the driver and the
  other Rust libraries.

Activate the intended virtual environment, then run these commands from the
package source directory:

```powershell
python -m pip install "maturin==1.15.0"
maturin --version
Get-Command maturin
Get-Command cargo, rustc
cargo -V
rustc -V
$env:AZURE_COSMOS_BUILD_PYTHON_COMMIT = git rev-parse HEAD
maturin develop --release --locked
```

Confirm that `cargo` and `rustc` both report version `1.97.1` before
rebuilding. Without an `-ms-` label, they are public Rust, selected by
`rust-toolchain.toml`. With it, `RUSTUP_TOOLCHAIN` has selected the Microsoft
compiler in this terminal, as described in "Match the official compiler".

The current build configuration selects Maturin `1.15.0`. Confirm that the
command resolves to that version in the intended environment. Installing a
tool into one environment does not ensure a different shell finds it.

### Which commits the built extension records

When a customer reports a problem, support needs to know which driver code
is inside their wheel. The SDK package version alone does not say. So every
build records two labels in the extension, which anyone can read from
`_rust.__python_commit__` and `_rust.__rust_driver_commit__`.

`azure_cosmos_rust\build.rs` chooses them, using `build_commit.rs`:

| Label | First choice | Otherwise |
|---|---|---|
| Driver commit | `AZURE_COSMOS_BUILD_RUST_DRIVER_COMMIT`, if set | Read from the driver's entry in `Cargo.lock`. A crates.io driver gives `azure_data_cosmos_driver@1.1.0`, the name of the driver's release tag in azure-sdk-for-rust. A Git driver gives its pinned commit. `local` if the entry has no source, as for a local path build. `unknown` if none of these is found |
| Python commit | `AZURE_COSMOS_BUILD_PYTHON_COMMIT`, if set | `BUILD_SOURCEVERSION`, which Azure Pipelines sets to the commit being built. `unknown` if neither is set |

A crates.io version can never be republished with different contents, so
the release tag names exactly one commit. The profiling scripts need the
commit itself: `tests\workloads\perf_build_details.py` reads it from the
crate's `.cargo_vcs_info.json`, which Cargo adds when a crate is published
from a Git checkout, as 1.1.0 was. It passes that commit to the build as
`AZURE_COSMOS_BUILD_RUST_DRIVER_COMMIT`, and stops with an error if the file
names no commit.

So the driver label needs no setting in any build, including a source
distribution, which ships `Cargo.lock`. A local `maturin develop` has no
`BUILD_SOURCEVERSION`, so the commands above set the Python label. A label
names a commit; it does not capture uncommitted changes.

On a pull request build, Azure Pipelines builds a temporary commit that
merges the pull request into its target branch. `BUILD_SOURCEVERSION` names
that merge commit, not the pull request's last commit.

For the pipeline-specific limitation on the Python commit label, see
[Which settings reach the Linux build container](#which-settings-reach-the-linux-build-container).

`--release` requests optimized Rust code. It does not mean the SDK is being
published or approved for production.

### Build against a local driver checkout

Sometimes we need driver changes that are not in the published release yet.
For example, a driver fix may still be under review in `azure-sdk-for-rust`.
Cargo's **patch** setting builds from a local checkout instead of the
crates.io release.

This example assumes the Rust checkout sits next to the Python checkout:

```text
repos\
  azure-sdk-for-python\
    sdk\cosmos\azure-cosmos\
  azure-sdk-for-rust\
    sdk\cosmos\azure_data_cosmos_driver\
```

From the package source directory, create `.cargo\config.toml`:

```toml
[patch.crates-io]
azure_data_cosmos_driver = { path = "../../../../azure-sdk-for-rust/sdk/cosmos/azure_data_cosmos_driver" }
```

The relative path starts from the package source directory. Git ignores
`.cargo\` in this package, so the override cannot be committed by mistake.

**The checkout's version must satisfy the version in `Cargo.toml`.** Cargo
only replaces a crates.io package with a local one of a compatible version.
`"1.1.0"` accepts 1.1.0 up to, but not including, 2.0.0, and never a
pre-release such as `1.2.0-beta.1`, which is what `main` of
azure-sdk-for-rust carried on 2026-12-04. With such a checkout, Cargo prints
`patch ... was not used in the crate graph` and keeps building the crates.io
driver. Then also change the workspace `Cargo.toml` line to the checkout's
version for the duration of the experiment, for example
`azure_data_cosmos_driver = "1.2.0-beta.1"`.

Our Maturin settings always build with `--locked`, so update the lock first,
then build:

```powershell
cargo update -p azure_data_cosmos_driver
maturin develop --release --locked
```

`cargo update` switches the driver and `azure_data_cosmos_macros` entries in
`Cargo.lock` from crates.io to the local folders. Each rebuild now compiles
the checkout's current source, including uncommitted changes. The driver
commit label is `local`, because the lock no longer names a source.

Passing the patch to Maturin with `--config` does not work: Maturin first
runs `cargo metadata`, which does not receive `--config` and then fails on
the lock.

When finished, remove the override and restore the committed files:

```powershell
Remove-Item .cargo -Recurse
git checkout -- Cargo.lock Cargo.toml
```

Do not commit a `Cargo.lock` that points at a local folder. CI does not have
the Rust checkout, and `test_build_configuration_unit.py` fails on it.

### What changes after the command succeeds?

The installation is **editable**: the Python source continues to come from
the checkout rather than a separately installed release copy.

| Developer change | What is needed before trying it |
|---|---|
| Change Python source | No Rust rebuild is needed just for that Python edit; run with the updated source |
| Change Rust source or relevant Rust build settings | Rebuild the extension |

This is useful for development, but it introduces an important limitation:

> "A working checkout does not prove that our wheel contains everything
> another machine needs."

The development environment may contain source files, dependencies, or local
libraries that are missing from the wheel.

### The custom wheel helper is not involved

This command calls Maturin directly. It does not run the SDK package builder's version
checks or copy additional compiled libraries into the package.

If a developer needs the separate query-planning library, the running SDK
must be pointed at an appropriate external library directory, as described in
[section 11](#11-how-queryplaninterop-reaches-the-wheel-and-the-running-sdk).
Do not use the setting that selects files for a wheel as a substitute for
the setting that tells the running SDK where to find the library.

For packaging validation, move to the next workflow: build a wheel, then test
what was installed from that wheel.

### Building for tests that inspect the Rust execution path

When a customer app cancels an order read, the SDK team needs evidence that
the native operation future stops, not just that the Python waiter is cancelled.
The cancellation test observes that future through a private, single-use probe.
It does not prove that sockets close or that the service backend undoes work.

The `test-probes` Cargo feature includes this instrumentation only when requested.
It also enables the six `_debug_*` exports: operation, attempt, and retry counters;
fault-rule hit counts and toggling; and cached-account-region inspection.
Their counters are compiled out of customer builds; normal request diagnostics remain.
Normal builds omit `_AsyncOperationProbe`, the `_debug_lifecycle` keyword on
`read_item_async`, and the operation's probe wrapper. Do not enable this feature
for customer wheels.

In the activated development environment, from the package source directory:

```powershell
python -m maturin develop --locked --features test-probes
$env:PYTHONPATH = "$PWD;$PWD\tests"
python -m pytest --import-mode=importlib --confcutdir=tests\fault_injection tests\fault_injection\aio\test_async_cancellation_fault.py -q
```

Set `ACCOUNT_HOST` and `ACCOUNT_KEY` to an isolated test account before running
the test. Its fixtures create and clean up uniquely named resources. It checks
native-future destruction after cancellation, a no-injection control, and
recovery using the same client. A normal build fails with rebuild instructions
instead of silently skipping this evidence. Its `cosmosRustProbes` marker
keeps the regular emulator selection from including it. CI runs it in its own
step using the same isolated probe wheel (section 13).

After testing, restore the normal build and restart Python processes that loaded
the instrumented extension:

```powershell
python -m maturin develop --locked
python -c "from azure.cosmos import _rust; assert not hasattr(_rust, '_AsyncOperationProbe')"
```

### Fault injection requires a test build and a test switch

SDK tests pass `_fault_injection_rules` to `CosmosClient` to make a request
fail on purpose, for example an order read that returns 503. A customer wheel
must not be able to inject that failure.

In `azure_cosmos_rust\Cargo.toml`, `test-probes` enables the driver's
`fault_injection` feature. Normal wheel builds omit it. Native Rust unit tests
enable it through a development dependency, which does not enable it in wheels.
Normal request diagnostics and attempt telemetry remain available in both builds.

To inspect an injected failure, tests can pass `include_fault_diagnostics=True`
to the native `create_item` or `read_item` binding, including their async twins.
Only probe wheels accept this keyword; customer wheels omit both the parameter
and its fault-payload conversion code. `include_attempts` remains available.

Both Python clients reject any non-`None` `_fault_injection_rules` argument in
a customer wheel, even when `COSMOS_ENABLE_FAULT_INJECTION=1`. The binding also
rejects nonempty rules supplied directly in a prepared configuration, before
initializing a runtime or acquiring a driver.

A probe wheel still requires `COSMOS_ENABLE_FAULT_INJECTION` to be exactly `1`
when supplying rules through either Python client. The check is in
`_prepare_fault_injection_rules` (`azure\cosmos\_backend\client_config.py`).
`tests\conftest.py` and
`tests\fault_injection\conftest.py` set the switch; the second is needed
because the native cancellation test step runs with `--confcutdir=tests\fault_injection`,
which skips the first.

In a `test-probes` build, the binding's `_debug_fault_injection_rule_hit_count` and
`_debug_set_fault_injection_rule_enabled` act only on configured rules;
unknown rule IDs fail with `unknown fault injection rule id`.
`_debug_cached_account_regions` only reads the regions the client already
cached.

## 8. Building and checking a wheel locally

Now the SDK developer asks a different question:

> "If I hand this wheel to another machine, does it contain an installable SDK?"

That requires testing the archive, not merely using the development checkout.

### The command that starts the build

The **Python `build` package** is an open-source tool invoked as
`python -m build`. It starts a package build by calling the SDK package builder selected
in `pyproject.toml`.

This initiating role is called a **build frontend**. The frontend starts the
work; our SDK package builder prepares the inputs and delegates to Maturin.

With the Rust and platform prerequisites from section 7 arranged, run from
the package source directory:

```powershell
python -m pip install build
python -m build --wheel
```

The result is a `.whl` file under `dist`. It is a local build output, not a
published release.

**The command builds the wheel; it does not install the SDK into the
developer's environment.**

### Why the build creates another Python environment

The developer's environment might contain a different Maturin version from
the one the package requires. By default, the frontend avoids depending on
that accidental setup.

It creates a temporary Python build environment and installs the dependencies
declared here:

```toml
[build-system]
requires = ["maturin==1.15.0"]
build-backend = "azure_cosmos_package_builder"
backend-path = ["."]
```

| Setting | Meaning |
|---|---|
| `requires` | "Install this Python build dependency for the build." |
| `build-backend` | "Call our SDK package builder." |
| `backend-path` | "Find that module in the package source directory." |

Keeping those build dependencies separate is called **build isolation**.
The temporary environment creates the wheel; it is not Alpha Bank's
application environment.

```text
Developer's environment
    -> runs python -m build

Temporary build environment
    -> contains the declared Maturin version
    -> runs the SDK package builder and packaging work

dist\
    -> receives the completed wheel
```

Build isolation manages Python build dependencies. It is not a promise to
install the Rust toolchain, operating-system build tools, or additional
compiled libraries. The developer must supply those before starting the build.

If `--no-isolation` is used, the caller becomes responsible for installing
and selecting the correct Python build tools too.

### Follow one wheel through the build

For a Windows x64 example:

```text
python -m build --wheel
    -> reads [build-system]
    -> prepares the Python build environment
    -> calls the SDK package builder
    -> the package builder checks versions and temporarily copies supplied libraries
    -> Maturin invokes Cargo for the Windows x64 extension
    -> Maturin packages the extension, Python files, and package information
    -> writes the Windows x64 wheel under dist\
```

Calling `maturin build` directly bypasses our SDK package builder. Use the configured Python
build path when checking the wheel workflow, including its version checks and
optional staging. Direct `maturin develop` remains a local-development shortcut;
it does not run these release-metadata checks.

The package builder also delegates source-archive, editable-build, and package-information
requests to Maturin. Its extra library copying is specific to the
wheel-building path.

### Inspect the archive, then install that exact file

The package builder rejects wheels without exactly one nonempty compiled
`_rust` extension, but file presence does not prove that the extension loads
or that SDK operations work.

Validate wheels locally and in the pipeline:

- Local validation follows
  one exact wheel through archive inspection, clean installation, import
  checks, the customer wheel tests, and optional sync/async emulator operations.
- Pipeline validation
  identifies the final release files, checks each platform/Python combination,
  and separates implemented checks from missing release evidence.

A successful local check does not establish that the other platform wheels work.

## 9. What goes inside the wheel

The wheel must carry the files the installed SDK needs, not just the compiled
Rust result.

A wheel is a ZIP archive. The intended Windows layout below includes the
Python wrapper, extension, and package information.

It also shows a planned addition: **QueryPlanInterop**, a separate compiled
library that creates a query plan, instructions the driver uses to request
and combine query results. It is not yet supplied by the prototype wheel.
Section 11 explains why it needs separate packaging and testing.

```text
azure\
    cosmos\
        __init__.py
        cosmos_client.py
        container.py
        py.typed
        _query_advisor\
            query_advice_rules.json
        _rust.pyi
        _rust.pyd
        .libs\
            Cosmos.QueryPlanInterop.dll
            <required companion libraries>

azure_cosmos-<version>.dist-info\
    METADATA
    WHEEL
    RECORD
```

The `<version>` text is a placeholder for the package version.

### The shared azure folder has no `__init__.py`

The layout above has no `azure\__init__.py`, on purpose. Every `azure-*`
package installs into the same `azure` folder, so no single package should
own a file in it. If our wheel shipped `azure\__init__.py`, pip would record
it as ours. Uninstalling azure-cosmos would then delete it while, for
example, azure-storage-blob still uses the folder.

Without that file, Python treats `azure` as a **namespace package**: one
import name whose contents can come from several folders. `azure.cosmos`
comes from our wheel and `azure.core` from azure-core's.

The source tree keeps the file for development, so `[tool.maturin] exclude`
in `pyproject.toml` leaves it out of the wheel only. `main`'s `setup.py` did
the same by excluding the `azure` package. The source archive still includes
it, as `main`'s did.

### The Python files are still part of the product

Files such as `cosmos_client.py` remain readable Python source. Compiling the
binding does not replace those files.

The wheel also carries **package data**: supporting files used by the SDK or
development tools. For example:

- `query_advice_rules.json` contains data used by the query-advisor feature.
- `py.typed` tells Python type-checking tools that the package provides typing
  information.
- `_rust.pyi` describes the extension's Python-facing types and functions for
  those tools; it is not the compiled extension itself.

Forgetting a data file can break a feature even when importing the SDK works.

### `_rust.pyi` is written by hand

Nothing generates `_rust.pyi` from the Rust code. When a binding function is
renamed or gains a parameter, someone must update the stub too. Type checkers
and editors trust the stub, so a stale one hides the mistake until the call
runs.

The stub declares every export of a normal build: each operation and its
`_async` twin, runtime and driver-handle functions, the feed cursor, the
three error classes, and the test diagnostics. It has no `__getattr__`
catch-all, so a type checker reports any name the stub does not declare.

The unit test `test_type_stub_matches_the_installed_rust_module`
(`tests\common\test_naming_contracts_unit.py`) reads the stub that sits next
to the installed extension and compares it with the real module. It fails if
the extension has an export the stub does not declare, if the stub declares a
name the extension lacks, or if a declaration differs:

| Declared in the stub | Must match in the extension |
|---|---|
| Function | Name, and each parameter's name, kind (positional or keyword-only), and default |
| Class | Name, properties, and constructor parameters |

The six `_debug_*` functions, `_AsyncOperationProbe`, the `include_fault_diagnostics`
keyword on create/read item bindings, and the `_debug_lifecycle` keyword of `read_item_async`
exist only in `test-probes` builds (section 7), so the test accepts them only
in those builds.

**The stub does not check every call the SDK makes.** The SDK finds most
operations by name at run time, for example
`getattr(_rust_module, "read_item")` in `azure\cosmos\_backend\binding_adapter.py`,
so a type checker cannot see which function is called or check its
arguments. Tests that run the operation catch those mistakes instead.

### The extension is one compiled file for this target

On Windows, `_rust.pyd` contains the compiled binding and driver.
Linux and macOS use `_rust.abi3.so`.

Each wheel should contain exactly the extension intended for that wheel.
A stale extension left by an earlier local build must not be copied in as an
extra file or mistaken for the newly built result.

QueryPlanInterop is not folded into `_rust`. When included, it remains under
`.libs` with any required companion libraries.

### The installer also needs information about the package

The `.dist-info` directory carries the package metadata introduced in
section 4. The installer reads it to understand the package it is installing.
It also records file contents using **hashes**, values calculated from those
contents so tooling can detect changes.

| File | What it tells installation tooling |
|---|---|
| `METADATA` | Package name, version, Python requirement, and Python dependencies |
| `WHEEL` | Wheel-format details and compatibility information |
| `RECORD` | Records of packaged files, including hashes and sizes where applicable |

For example, the installer needs to know that it is installing `azure-cosmos`,
which version it is, and whether the current Python version is allowed.

Those values must agree with the SDK configuration. Correct Rust code packaged
under the wrong name or with incorrect requirements is still an incorrect
release file.

Archive checks should therefore inspect both implementation and metadata:
Python source, supporting data, the extension's architecture, planned native
companions, package information, and unwanted duplicate files or caches left
by earlier Python runs.

The next question is why we need several such archives for the same release.

## 10. Why one release needs several wheels

Suppose Alpha Bank develops on Windows x64 but runs its customer app on
Linux ARM64.

The Python source may be the same, but the two environments cannot load the
same compiled Rust file. Each environment needs machine code built for it.

This is why the Rust-backed release needs platform wheels rather than the
single platform-independent wheel used by the pure-Python package.

### The prototype's five targets

The current configuration selects:

| Operating system | Processor |
|---|---|
| Windows | x64 |
| Windows | ARM64 |
| Linux | x64 |
| Linux | ARM64 |
| macOS | ARM64 |

This is the experiment's target list, not an approved permanent support policy.
Final operating-system minimums and test coverage still require approval.

### Reading one filename

Consider this filename shape:

```text
azure_cosmos-<version>-cp310-abi3-win_amd64.whl
```

The last parts are **compatibility tags**: labels the installer compares with
the customer's Python and platform.

**CPython** is the standard Python implementation targeted by these wheels.
Other Python implementations exist, so a Python version number alone does
not describe every compatibility condition.

Compiled code also needs agreed rules for communicating with Python.
An **application binary interface**, or **ABI**, defines those low-level
calling rules. CPython's stable ABI allows a suitably built extension to
work across compatible Python versions rather than requiring a new binary
for each one.

| Part | Meaning |
|---|---|
| `azure_cosmos` | The distribution name corresponding to `azure-cosmos` |
| `<version>` | The release version |
| `cp310` | A CPython 3.10 compatibility baseline for this stable-ABI wheel |
| `abi3` | The extension uses CPython's stable binary interface |
| `win_amd64` | Windows x64 |

The platform tag is the only operating-system information the installer
uses. Package metadata also has optional **operating-system classifiers**,
labels shown on the package index page. The installer ignores them.

We do not declare one. The pure-Python package said
`Operating System :: OS Independent`, which is false for platform wheels.
Listing each operating system would be one more copy of the target list to
keep in step. `azure-storage-extensions`, another compiled package in this
repository, also declares none.

### Why we do not necessarily build a wheel for every Python version

An extension tied to a particular Python version can require separate builds
for different Python versions. CPython also offers the stable interface
called `abi3`.

Our PyO3 dependency enables:

```text
abi3-py310
```

This asks PyO3 to use that stable interface starting at Python 3.10.
For the same operating system and processor, the resulting extension can
serve later compatible CPython versions:

```text
One Windows x64 cp310-abi3 wheel
    -> test with CPython 3.10
    -> test the same wheel with later supported CPython versions
```

It does not turn a Windows wheel into a Linux wheel, nor does it automatically
approve support for every future Python version.

Three decisions remain separate:

| Setting or process | Question it answers |
|---|---|
| PyO3 `abi3-py310` | "Which stable binary interface does the extension use?" |
| `[project] requires-python = ">=3.10"` | "Which Python versions does the package metadata allow?" |
| SDK support policy and tests | "Which Python versions do we actually support?" |

An extension that imports successfully is not enough to establish full SDK
support on that Python version.

One more setting must agree with `abi3-py310`. The Windows ARM64 wheel is
cross-compiled with a generated PyO3 config file, and
`pyo3-abi3-minimum = "3.10"` in `pyproject.toml` keeps that file on the same
stable-ABI baseline. Section 12 explains why.

A **test matrix** lists the combinations that must be checked, such as
Windows x64 with Python 3.10 and Windows x64 with Python 3.13. Reusing one
wheel across those combinations reduces the number of files to build, not
the number of environments whose behavior must be verified.

### The operating-system part has compatibility limits too

The expected filename shapes for the prototype are:

```text
azure_cosmos-<version>-cp310-abi3-win_amd64.whl
azure_cosmos-<version>-cp310-abi3-win_arm64.whl
azure_cosmos-<version>-cp310-abi3-manylinux_2_28_x86_64.whl
azure_cosmos-<version>-cp310-abi3-manylinux_2_28_aarch64.whl
azure_cosmos-<version>-cp310-abi3-macosx_<minimum-version-tag>_arm64.whl
```

These are examples of the required shapes, not evidence that all five files
were produced and tested. The placeholders are not literal valid tags.

On Windows, `win_amd64` and `win_arm64` distinguish processors. They do not
state the minimum Windows release supported by the SDK.

On Linux, **glibc** is a common system library used by compiled programs.
The `manylinux_2_28`
tag identifies a compatibility baseline requiring glibc 2.28 or later on the
matching architecture. It is not a promise to support every Linux environment.

The prototype chooses prepared Linux build environments, called **build
images**, using that baseline. The binaries must satisfy the compatibility
rules; putting the tag in a filename is not proof.

On macOS, a **deployment target** records the minimum intended macOS version.
For example, `macosx_11_0_arm64` represents macOS 11.0 and Apple Silicon.
That is an explanatory example here. Inspect our actual build setting and
wheel before recording a confirmed minimum.

The experiment does not include Intel macOS, Python 3.9, PyPy (another Python
implementation), or musllinux wheels (a different Linux runtime family).

### Where the target list is declared

Building each target by hand would mean repeating the same preparation,
build, installation, and test commands in several environments.
**cibuildwheel** is an open-source tool that runs those wheel-building and
testing workflows for the requested platforms and Python environments.
It invokes the SDK package builder; it does not replace Maturin or Cargo.

The relevant excerpt from `pyproject.toml` is:

```toml
[tool.cibuildwheel]
build = ["cp310-*"]
skip = ["*-musllinux*"]

[tool.cibuildwheel.windows]
archs = ["AMD64", "ARM64"]

[tool.cibuildwheel.linux]
archs = ["x86_64", "aarch64"]
manylinux-x86_64-image = "manylinux_2_28"
manylinux-aarch64-image = "manylinux_2_28"

[tool.cibuildwheel.macos]
archs = ["arm64"]
```

For example, `archs = ["AMD64", "ARM64"]` requests both Windows processor
targets. Writing that list does not start either build. Central must supply
the build environments and invoke cibuildwheel there.

Every separate library added to a wheel must match the same target. That
requirement becomes important for QueryPlanInterop.

## 11. How QueryPlanInterop reaches the wheel and the running SDK

Alpha Bank's customer app stores orders in the `sales/orders` container.
A **container** holds items, and the service backend distributes those items
across **physical partitions**, separate portions of its storage.
The bank wants to know: "How many orders does each customer have?"
Consider this illustrative set:

| Physical partition | Order ID | Customer |
|---|---|---|
| A | `order-42` | `customer-17` |
| A | `order-43` | `customer-17` |
| B | `order-44` | `customer-88` |

The customer app asks:

```sql
SELECT c.customerId, COUNT(1) AS orderCount
FROM c
GROUP BY c.customerId
```

`GROUP BY` gathers orders for the same customer. `COUNT` counts them;
this calculation is called an **aggregate**. The required answer is two
orders for `customer-17` and one for `customer-88`. Reading only partition A
would omit `customer-88`.

These are illustrative expected results, not an executed test or a claim
that the pinned SDK supports this query from start to finish.

### Planning and execution are different jobs

A **query plan** tells the driver how to obtain and combine the results.
For this example, the required work is:

```text
Prepare instructions for obtaining each customer's order count
    -> request the required data from the service backend
    -> combine the replies into the correct counts
    -> return customer-17: 2 and customer-88: 1
```

Those lines explain the work, not the literal format of a driver's plan.

**Planning** prepares the instructions. **Execution** carries them out.
Adding execution support does not automatically teach every planner to
produce the instructions it needs.

Preparing a plan on the customer app's machine does not move the database
there. The service backend still supplies the data.
The driver can obtain a plan from more than one place.
The **gateway** is the service backend's front end; it can return a plan to
the SDK. That describes where the SDK obtains the plan, not which internal
service component generates it.

<a id="there-are-three-query-planning-providers"></a>

### There are three ways to obtain a query plan

The code calls each source of plans a **provider**. This is simply a name
for one of the three implementations below, not another SDK layer.

| Source of the plan | Where it runs | What the installed package needs |
|---|---|---|
| QueryPlanInterop | Separate compiled library loaded on the customer app's machine | A matching library and its dependencies |
| Pure-Rust planner | Code compiled into the Rust driver inside `_rust` | No separate QueryPlanInterop library |
| Gateway plan retrieval | Service backend's gateway | A request to the gateway for a plan |

Here, **local** means on the customer app's machine, not in the remote
service backend. Both QueryPlanInterop and the pure-Rust planner are local.
The **planning mode** selects which sources the driver may try.
The default `LocalPreferred` mode means the driver normally tries an enabled
QueryPlanInterop library, then the pure-Rust planner, then the gateway.
The pure-Rust planner handles eligible query shapes, not every query.

Trying the next source when the previous one cannot supply a plan is
**fallback**. `GatewayOnly` explicitly bypasses both local planners.
These are selection rules, not a requirement that every query
contact every source; the driver can recognize some queries as having
no possible results.

**No QueryPlanInterop library does not mean every query must use gateway
planning.** Eligible queries can still use the Rust planner already compiled
into the extension.

### What the query discussion identifies as missing

Return to Alpha Bank's order-count query. In driver 1.1.0, the production
pure-Rust planning path explicitly declines aggregates and `GROUP BY`. It also
declines vector and hybrid-search functions, which are separate query
families. The checks are in `query/local_plan_adapter.rs`.

The driver includes aggregate execution support, and the Python
binding advertises that support when requesting a query plan. Execution
support does not by itself add pure-Rust local planning for these queries.

For the bank, a declined local plan does not by itself mean the query fails:
another source may supply a usable plan. Execution must also support that
plan. Without QueryPlanInterop, this example cannot rely on the current
pure-Rust planning path; the driver tries the gateway instead.

**Extending the pure-Rust planner and shipping QueryPlanInterop are separate
tasks.** Adding the library does not fill in the pure-Rust planner's missing
code, and extending that planner does not require packaging the library.

### Why QueryPlanInterop is a separate packaging task

The driver contains code that knows how to call QueryPlanInterop. That does
not mean it contains the compiled QueryPlanInterop library itself.

The library must be obtained from its producing team for each target:

| Target operating system | Primary library name |
|---|---|
| Windows | `Cosmos.QueryPlanInterop.dll` |
| Linux | `libqueryplaninterop.so` |
| macOS | `libqueryplaninterop.dylib` |

Some libraries also require **companion libraries**, other compiled files
they load. Those must be packaged or available through the supported operating
system.

Two files can have the same filename but target different processors.
A Windows x64 DLL cannot serve a Windows ARM64 wheel simply because both files
are named `Cosmos.QueryPlanInterop.dll`.

The current plan is to include QueryPlanInterop in later wheels. **Obtaining
and supplying these libraries is deferred and is not an immediate
prototype-wheel blocker.**
The producing team, approved source, matching versions, and distribution
permissions still need confirmation.

If Alpha Bank develops on Windows and deploys to Linux, each installed SDK
needs the matching library if we promise QueryPlanInterop planning there.
The bank should not have to find or compile those files itself.

### Build time: tell the helper which files to include

An **environment variable** is a named setting made available to a running
process. Our helper reads:

```text
AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR
```

This means:

> "These are the already-built QueryPlanInterop files to include in the wheel
> we are creating."

After obtaining the approved files for the selected target, a local Windows
example would be:

```powershell
$env:AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR = "C:\path\to\queryplaninterop"
python -m build --wheel
```

The path is an example, not a known download location.

The SDK package builder checks that the directory contains exactly one
primary library. It temporarily stages that library and the supplied native
companions under `azure\cosmos\.libs`, lets Maturin package them, and cleans up
its staged copies afterward.

An invalid supplied directory or invalid primary-library set is an error.
An absent source setting is different: the SDK package builder skips staging and
can build a wheel without QueryPlanInterop.

The current pipeline does not yet deliver these binaries or forward this
source setting into Linux build containers. A **build container** is an
isolated environment used to run build tools with its own filesystem view.
It is unrelated to the Cosmos DB container holding Alpha Bank's orders.
The future setup must make both the files and the setting available inside it.
A path visible only on the host machine is insufficient.

### Build time: reject the wrong processor's file

When library files have been staged, the binding's build checks inspect them
before accepting them for the selected target.

A compiled file has a **header**, a part of the file that identifies properties
such as its format and processor. The checks compare those properties with
the build target and reject incompatible files.

They also require the target's primary filename and check Linux's 32-bit or
64-bit file class.

The SDK package builder decides which files count as native libraries and
copies only those. It passes their names to the binding's build in
`AZURE_COSMOS_QUERYPLANINTEROP_STAGED_FILES`, and the checks inspect exactly
those files. So every copied file is checked, and the rule for picking files
exists only in the builder.

A macOS **universal** file holds builds for several processors, such as Intel
and Apple Silicon. The check accepts it if one of those builds matches the
target, and ignores builds for processors it doesn't recognize.

This proves more than checking the filename, but less than executing a query.
Correct file headers do not establish that every dependency is present or
that the library can create a valid plan.

### Runtime: find the library beside the installed extension

**Runtime** means when Alpha Bank's customer app is using the installed SDK,
rather than when the SDK team is building it.

The runtime setting is different:

```text
AZURE_COSMOS_QUERYPLANINTEROP_DIR
```

It means:

> "Look in this directory when the driver needs to load QueryPlanInterop."

The Python wrapper looks for `.libs` beside
the imported `_rust` extension. If that directory exists, it supplies the path
to the driver unless the caller already provided an explicit runtime setting.

The desired customer experience is that a wheel containing the library finds
its own packaged copy. The customer should not have to locate it manually.

For editable development, where wheel staging was not performed, a developer
can point the runtime setting at an external matching library directory.
Do not confuse the two variables:

| Variable | Used by | Purpose |
|---|---|---|
| `AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR` | Wheel build | Select files to package |
| `AZURE_COSMOS_QUERYPLANINTEROP_DIR` | Running SDK | Select where to load the library |

When QueryPlanInterop is used, the driver loads the library and supplies the query
and the container's partition-key definition: the fields used to group related
items for storage. The library returns a
plan. The driver then sends the required data requests to the service backend
and combines its replies. QueryPlanInterop creates the plan; it does not read
`order-42`, `order-43`, or `order-44` from the database.

Cargo downloads QueryPlanInterop as a build dependency, but the wheel does
not include it. Driver 1.1.0 depends on `azure_cosmos_queryplan_sys` 0.2.6,
which pulls in one crate per platform, such as
`azure_cosmos_queryplan_win_x64`, holding the prebuilt library. The build
copies that library into Cargo's `target` folder, for example
`target\debug\Cosmos.QueryPlanInterop.dll`. Nothing compiles it, and the
wheel includes the library only when
`AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR` is set.

### Why writing the runtime setting is a temporary approach

In driver 1.1.0, the environment variable is the only way to
give the driver this directory. The driver reads it with `std::env::var_os`
when it loads the library (`query_plan_native/native.rs`). It has no option
for passing the directory instead. So the Python wrapper writes it into the
process environment, once per process, just before the SDK first starts the
driver (`_binding_adapter_shared.py`).

That write affects the whole customer app, not just the SDK:

| Effect | Example |
|---|---|
| Another thread may read the environment at the same moment. On Linux this can crash the process. The SDK's lock stops two SDK calls from writing at once, but it cannot stop other code from reading. | Alpha Bank's app has a thread doing a DNS lookup while the first Cosmos request starts |
| Child processes inherit the setting, and an existing setting wins. | Alpha Bank's app, running in virtual environment A, starts a helper program in virtual environment B, which has a different SDK version. B loads A's library, which may not match B's driver |

The time window for the first effect is small, because there is only one
write per process.

**The preview is not affected.** No pipeline sets
`AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR`, so preview wheels contain no
`.libs` directory. Without it, the wrapper writes nothing. The write starts
only when we ship QueryPlanInterop, so the driver fix below is needed
before then.

The fix belongs to the driver: accept the directory as an option when the
driver starts. The driver team's design record ADR-0009 already lists
`AZURE_COSMOS_QUERYPLANINTEROP_DIR` as a temporary setting to replace with
such an option. Once that option exists, the wrapper passes the path to the
driver and stops writing the environment.

### Prove which planner ran

A successful query is not enough evidence for the QueryPlanInterop feature.
The Rust planner or gateway may have supplied the plan instead.

The driver writes a `provider` label in its diagnostic logs to identify
the source of a plan or the source it attempted to use:

| Log label | Meaning |
|---|---|
| `native_ffi` | QueryPlanInterop |
| `local_rust` | Pure-Rust planner |
| `gateway` | Plan returned by the gateway |

These exact labels are more useful than the word "native" on its own.
`native_ffi` identifies QueryPlanInterop in this code. In a conversation,
"native" might instead mean the Rust driver's execution support. Do not
assume which meaning the speakers intended without the referenced PRs.

Installed-wheel tests must inspect the driver's reported planning result,
not merely check that a library file exists or that the SDK imports. A label
alone is not
proof of success: `native_ffi` also appears in logs reporting an unavailable
library or failed planning attempt. Check the message and outcome, such as
`using native FFI query plan`, rather than treating a fallback message as
successful QueryPlanInterop use.

For missing-library tests, start a fresh process with the runtime setting
pointing to an empty directory before importing the SDK, and ensure no other
copy is discoverable. This does not turn off the pure-Rust planner.
Use `GatewayOnly` for a test that explicitly requests its plan from the gateway.

For Alpha Bank's example, require both the correct counts and evidence of
which source supplied the plan. Then check the missing-library and
unsupported-local-plan paths. A correct answer obtained through the gateway
proves neither QueryPlanInterop use nor newly added pure-Rust planning support.

### Deferred work and completion criteria

| Work | Owner |
|---|---|
| Identify the producing team, approved binary source, and matching driver/library versions | Cosmos SDK team, Rust driver team, and producing team |
| Confirm permission to redistribute the libraries, licensing, signing, and required companions | Producing team and release approver |
| Supply each target's files before its wheel build, including inside Linux containers | Central team, using SDK-owned staging configuration |
| Inspect final wheels and demonstrate QueryPlanInterop planning on supported targets | SDK team supplies tests; Central runs them |
| Accept the library directory as a driver option, so the wrapper stops writing `AZURE_COSMOS_QUERYPLANINTEROP_DIR` into the process environment. Needed before the first wheel that ships QueryPlanInterop | Rust driver team, then Cosmos SDK team |
| Extend production pure-Rust planning for the query families discussed, separately from query execution; verify the changes reach the driver revision Python uses | Rust driver team implements; Cosmos SDK team verifies integration |
| Demonstrate Alpha Bank's expected counts, the successful planning source, and fallback behavior using the installed SDK | Cosmos SDK team |

Keep the completion evidence separate: correct results establish execution
for the tested query; successful planning logs identify the planner; final
package checks establish which libraries actually ship. Packaging work is
complete only when the installed SDK proves QueryPlanInterop works on the
promised targets. Pure-Rust planning work needs its own successful evidence.

<a id="12-how-the-pipeline-builds-and-releases-the-complete-wheel-set"></a>

## 12. How the pipeline builds the complete wheel set

The local workflow answers:

> "Can this machine build and install one wheel?"

The pipeline must answer a larger question:

> "Can we build the whole required set from the intended source and
> publish only the approved results?"

This section covers build preparation and packaging.
[Section 13](#13-how-the-pipeline-tests-and-releases-the-wheels) continues
with SDK tests and release processing.
[Section 14](#14-how-the-pipeline-chooses-dependent-service-regression-tests)
explains dependent-service test selection;
[section 15](#15-how-sphinx-generates-the-sdk-documentation) follows the
separate documentation-generation step.

### The SDK entry point calls shared Central instructions

**Azure DevOps** schedules and runs the automated pipeline. Its **continuous
integration**, or **CI**, runs check proposed code changes by building and
testing the package.

The Cosmos configuration supplies package-specific settings to Central's
**shared templates**, reusable pipeline instructions used by several SDKs.
The configuration is written in **YAML**, a text format for structured settings.

The pipeline groups work at three levels:

| Level | Meaning | Example |
|---|---|---|
| Stage | A named group of jobs | Build the package files |
| Job | Work assigned to one build environment | Build the Windows wheels |
| Step | One operation in that job | Install the compiler, or run a wheel-build command |

Steps in a job run in order. Independent jobs can run in parallel when build
machines are available. A job that installs a wheel must wait for the job
that produces it.

### What Microsoft Rust installation means

The pipeline must install the Microsoft Rust tools that
`ms-rust-toolchain.toml` selects
([section 5](#rust-toolchaintoml-selecting-the-build-tools)) before building
wheels. This prepares the compiler; it does not install or publish the SDK.
Developer machines use public Rust by default, as described in
[section 7](#install-the-microsoft-rust-toolchain-on-a-developer-machine).

### Who creates rust-toolchain.toml, and where is it used?

`rust-toolchain.toml` and `ms-rust-toolchain.toml` are **SDK-owned
configuration files** in `sdk\cosmos\azure-cosmos`, alongside
`pyproject.toml`. The SDK team creates and maintains them with the package
source. Neither is generated by the pipeline or by the tool installer.

**The pipeline does not use the checkout's public selection.** Before it
installs Rust, it copies `ms-rust-toolchain.toml` over `rust-toolchain.toml`
on the build machine. From then on, every Rust tool in that job reads the
Microsoft selection. The copy changes only the build machine's checkout,
never the repository.

The pipeline must prepare the tools wherever compilation actually runs:

| Environment | How the file is used |
|---|---|
| Pipeline build machine | The installation step copies the Microsoft selection into place, then reads it and prepares that toolchain before the wheel build. |
| Linux wheel-build container | The compiler must also be installed inside the container. The container receives the build machine's checkout, including the replaced file. Our `before-all` preparation in `pyproject.toml` obtains `msrustup` with `scripts\install-msrustup.sh`, then runs `msrustup toolchain install` from the mounted source directory. Last, `scripts\configure-cargo-feed.sh` points Cargo at the dependency feed if the pipeline forwarded its address; without an address, Cargo keeps using crates.io. |

### What the pipeline installer is

Here, **installer** means the Azure DevOps step named `RustInstaller@1`.
It installs the selected Microsoft Rust build tools into the build
environment. It is not pip, the tool that installs Python packages.

Central's shared
`eng\pipelines\templates\steps\install-msrust-toolchain.yml` invokes that
installation step. The template first checks that the package directory
contains `ms-rust-toolchain.toml` and that a download source was supplied,
then copies that file over `rust-toolchain.toml`. After installation, it
configures Cargo's package source and authentication. It reads the SDK's
selection; it does not create either selection file.

### How the SDK requests that installation

Follow a request for a Windows ARM64 wheel:

```text
SDK configuration requests the wheel and its Rust build tools
    -> shared templates pass those settings to a Windows build job
    -> the job installs the requested tools
    -> cibuildwheel invokes the package build for the requested target
```

**Having shared instructions for installing Rust is different from asking
the Cosmos pipeline to use them.** The general template supports Microsoft
Rust installation, but leaves it disabled unless a caller requests it.

The shared templates already support forwarding the Rust installation request.
Every template between the SDK configuration and installer must accept and
forward the required settings. An unsupported setting can fail configuration
validation before any job starts; adding a new name to the SDK configuration
does not add the corresponding shared behavior.

These template inputs are named settings passed from one file to the next.
A **feed** is a service from which tools download packages or other build
inputs. Here, one input tells the installer which feed supplies the compiler.

| Input | What it tells the build |
|---|---|
| `InstallMsRustToolchain` | Ask the shared build to run the Microsoft Rust installation steps |
| `MsRustWorkingDirectory` | Find `ms-rust-toolchain.toml` in this package directory, put it in place of `rust-toolchain.toml`, and use its selected compiler version |
| `MsRustToolchainFeed` | Download the toolchain from this package source, explained below |
| `MsRustAdditionalTargets` | Also install support for compiling Windows ARM64 on the Windows x64 build machine |

The first three are required to enable the current installer successfully.
The fourth is needed for our requested Windows ARM64 wheel; it is not a
universal requirement for every Rust package.

The pipeline names the outputs it will save as **artifacts**. Our
`azure-cosmos` artifact entry already sets `signBinaries: true`. That
separate flag opts into the supported **digital-signing** path: attaching
verifiable publisher and integrity information to compiled files.
The shared build also uses the flag to select extension builds.
**It does not request Microsoft Rust installation.**

### How shared tools select the Rust-backed build

The shared build reads the package information in `[project]` and recognizes
the `[tool.cibuildwheel]` settings. That recognition matters: this package
does not declare its extension through setuptools, so checking only the old
setuptools extension setting would miss the Rust-backed build.

The shared build command invokes cibuildwheel, which runs the SDK package
builder for each requested target. The same package builder, Maturin, and Cargo
steps from the local wheel build still perform the work.

### Why package inspection must handle several wheels

Another shared step records the package's Python **namespace**, the import
name such as `azure.cosmos`. It obtains that information by inspecting
Python files inside a wheel.

The pure-Python package supplied one wheel, but this release supplies several
platform wheels. The shared namespace-inspection step can pass several
matching files to a helper that accepts one archive path.
That causes the namespace step to fail before it records the package data.

**Pending Central work:** select one wheel for the exact package version and
pass its full path to the existing inspection helper. This step reads archive
contents; it does not load the Rust extension, so it does not need a wheel
that can execute on the inspection machine. A missing matching wheel must
remain an explicit error.

### How three build-machine types serve five targets

Five wheel targets do not necessarily need five kinds of build machine.
**Cross-compilation** means producing code for a different processor from
the one running the compiler. Windows ARM64 uses this arrangement on an
x64 build machine.

**Emulation** lets a machine run software intended for another processor.
QEMU is the emulation software used by the Linux ARM64 path.

The configured machine roles are:

| Build machine | Wheel work |
|---|---|
| Windows x64 | Build Windows x64; cross-compile Windows ARM64 |
| Linux x64 | Build Linux x64; use QEMU emulation for Linux ARM64 |
| macOS ARM64 | Build macOS ARM64 directly |

The configuration supplies `CARGO_BUILD_TARGET` for the ARM64 Rust target and
`PYO3_CROSS_LIB_DIR` for the pipeline's ARM64 Python-library location.
These are environment variables, not new commands to run. PyO3's
`generate-import-lib` feature helps create the Python-linking files needed
by this Windows build arrangement.

When the pipeline supplies its own ARM64 Python libraries, the shared build
tool (`eng\tools\azure-sdk-tools\ci_tools\windows_wheels.py`) also writes a
**PyO3 config file**: a small text file that tells PyO3 which Python it is
building for, instead of letting PyO3 inspect the x64 Python running the build.
That file must also say the extension uses the stable binary interface, or it
would describe a version-specific build. The SDK supplies this in
`pyproject.toml`:

```toml
[tool.azure-sdk-build]
pyo3-abi3-minimum = "3.10"
```

The value must match PyO3's `abi3-py310` feature and `requires-python`. The
tool rejects it for free-threaded Python builds, which this configuration does
not select.

Linux wheel builds run inside the prepared containers introduced in section
11. The compiler setup, required credentials, and input files must be available
where the build actually runs, not just on the host.

### Which settings reach the Linux build container

The container does not see the build machine's environment variables. It
sees only the variables named in a **pass list**. Two places define that
list, and only one is used for a given build:

| Pass list | Used when | Variables it forwards |
|---|---|---|
| `environment-pass` in our `pyproject.toml` | Someone runs cibuildwheel without the pipeline, for example on a developer machine | `PIP_INDEX_URL`, `MSRUSTUP_ACCESS_TOKEN`, `MSRUSTUP_PAT`, `MSRUSTUP_FEED_URL`, and the three `CARGO_REGISTRIES_AZURE_SDK_FOR_RUST_PUBLIC_*` variables |
| `CIBW_ENVIRONMENT_PASS_LINUX`, set by Central's `build-package-artifacts.yml` | Pipeline builds | `PIP_INDEX_URL`; because `ci.yml` sets `InstallMsRustToolchain: true`, also the same Rust variables except `MSRUSTUP_PAT` |

**In the pipeline, Central's list replaces ours; the two are not combined.**
Today this causes no failure. `install-msrustup.sh` accepts either
`MSRUSTUP_ACCESS_TOKEN` or `MSRUSTUP_PAT`, and the pipeline forwards the
access token.

The risk is a future change. If our Linux `before-all` step starts to need a
new variable, adding it to `pyproject.toml` is not enough for pipeline
builds. Central must add it to their list. `BUILD_SOURCEVERSION` is one
such variable today: without it, Linux wheels record the Python commit as
`unknown` unless an explicit `AZURE_COSMOS_BUILD_PYTHON_COMMIT` override is
supplied. This is the source-confirmed fallback, not a result from an
inspected release wheel. Windows and macOS builds run on the build machine,
so they see `BUILD_SOURCEVERSION`. The driver label is unaffected because
it comes from `Cargo.lock`, which is inside the container.
See [section 7](#which-commits-the-built-extension-records) for the label
selection rules and [Central's follow-up](#central-changes-still-required)
for the required change and final-wheel checks.

### The pipeline's login stays visible for the whole build

`MSRUSTUP_ACCESS_TOKEN` is not a token made only for the Rust installer. In
the pipeline, `build-package-artifacts.yml` sets it to `System.AccessToken`,
which is the pipeline's own login. It can do whatever the pipeline's account
is allowed to do, such as reading internal feeds.

We need it for one thing: `install-msrustup.sh` uses it in `before-all` to
download the Microsoft Rust installer. But the variable is set for the whole
"Generate Packages" step, and on Linux the pass list forwards it into the
container. So every program the build runs can read it, not just our
script. That includes pip's build tools, Cargo, and each third-party
crate's build script (`build.rs`). On Windows and macOS the same step sets
it directly on the build machine.

For example, if a compromised crate's `build.rs` read
`MSRUSTUP_ACCESS_TOKEN`, it would get the pipeline's login, not just
installer access. Our scripts only send the token in a `curl` header and
never print it.

This is the same on `main`, and Central owns the fix (section 18, "Central
changes still required").

### Where does the build download its Rust tools and dependencies?

The build machine needs more than our Python and Rust source. It needs the
compiler that turns Rust into machine code, and the dependency source packages
that Cargo builds with our binding.

Our shared setup uses two different feeds because installing a compiler
and downloading a library's source are different operations. The dependency
feed acts as a **mirror**, serving packages from another registry through
a different address:

| Feed | What the build obtains | How the shared setup selects it |
|---|---|---|
| Microsoft Rust toolchain feed | The Microsoft Rust build tools selected by `ms-rust-toolchain.toml` | Explicit `MsRustToolchainFeed` input, passed to the installer's `ToolchainFeed` parameter |
| Cargo dependency feed | Rust dependency packages, through the configured crates.io mirror | The installer's `CratesIoFeed` parameter, whose current default selects `azure-sdk-for-rust-public` |

For pipeline builds, `ms-rust-toolchain.toml` selects `ms-prod-1.97`. That
answers
**which toolchain version to use**. The toolchain feed answers **where to
download it**. Neither setting replaces the other.

The Cargo feed does not select the compiler version. It does supply the
driver, which is a crates.io package like every other Rust library.

### Choosing a toolchain feed

The prototype uses a test feed. A release needs an approved feed containing
the selected toolchain and additional compilation targets.

The shared installer requires the caller to supply the toolchain feed
explicitly. The SDK entry chooses the address; Central's template receives
and uses it.

The required settings have this shape. Replace the placeholders with the
package directory on the build machine and the chosen feed address:

```yaml
InstallMsRustToolchain: true
MsRustWorkingDirectory: <package-source-directory>
MsRustToolchainFeed: <toolchain-feed-address>
MsRustAdditionalTargets: aarch64-pc-windows-msvc
```

The final value identifies the Windows ARM64 compilation target, not the
processor running the build job. These configured inputs do not establish
that a run has succeeded. The test feed is not yet an approved
production-release feed decision.

### Knowing the feed address does not grant access

The address tells the installer where to ask for the toolchain. The pipeline's
**build identity**, the account used by the automation, must also be allowed
to download it. A developer's ability to open the feed in a browser does not
establish that the pipeline can use it.

Authentication for internal feeds belongs in pipeline infrastructure.
The feed address is configuration; access tokens are credentials and must not
be committed into the SDK's package files.

The pipeline must demonstrate that its identity can obtain the selected
toolchain and required targets from the chosen feed. Knowing the address
does not establish that the files are present or accessible. Successful toolchain
installation also does not prove that Cargo dependency downloads will succeed;
those use their own feed configuration and authentication.

These are build-time downloads. A customer installing a compatible wheel does
not need these internal feeds or Microsoft Rust tools.

### Build time limits are separate from feed access

For example, a job can allow 240 minutes overall while its package-generation
step allows only 210 minutes.

The two limits answer different questions:

```text
Job limit
    -> how long may this complete unit of work run?

Package-generation step limit
    -> how long may this particular operation run?
```

Increasing one does not remove the other. The limits must allow time for setup,
compilation, and the remaining job work.

## 13. How the pipeline tests and releases the wheels

Building the wheels is only the first part of the pipeline. Next, the team
needs to check the SDK's behavior and distinguish saved build outputs from
files approved for publication.

### Three pipelines check a Cosmos pull request

A **pull request** is a proposal to change the source code. When someone
opens one that changes `sdk/cosmos/`, up to three pipelines can report on it.
They start in different ways and check different things:

| Pipeline name | Defined in | When it runs | What it checks for Cosmos |
|---|---|---|---|
| **python - pullrequest** | `eng/pipelines/pullrequest.yml` | Automatically, on pull requests to `main` and other branches listed in the file | Only the spelling check (cspell) reads the changed Cosmos files. Its tests and its Pylint, MyPy and other code checks run on other packages, not on `azure-cosmos`: it lists `sdk/cosmos/` under `ExcludePaths`, because it cannot start the emulator. |
| **python - cosmos - ci** | `sdk/cosmos/ci.yml` | Automatically, when a pull request or a push to `main` (or another branch listed in the file) changes `sdk/cosmos/` or `sdk/core/` | Builds the wheels and the source archive, runs the Analyze checks (including Pylint, MyPy and spelling) on `azure-cosmos`, then runs the emulator, Rust, offline Python, telemetry and Toxiproxy tests described below. |
| **python - cosmos - tests** | `sdk/cosmos/tests.yml` | Only when someone comments `/azp run python - cosmos - tests` on the pull request (`trigger: none`) | Runs the tests against real Cosmos DB accounts in Azure. |

So a green **python - pullrequest** result says nothing about Cosmos
behaviour. The Cosmos results come from the other two pipelines.

The **Build and test with public Rust and public packages** checkbox appears
when queuing **python - cosmos - ci** by hand. It is off by default and is
not needed for a normal pull request. Section 18 explains when to turn it on.

#### What the live-account pipeline runs

Each job in **python - cosmos - tests** runs one group of tests chosen by a
**test marker**, a label in `pytest.ini` such as `cosmosQuery`. The job first
builds a separate SDK package with test-only controls, called test probes
(see [Follow one Standard job](#follow-one-standard-job)). It then installs
that package and runs the marked tests.

There are two kinds of jobs:

- **Fixed-account jobs** (`fixed-account-platform-matrix.json`) use shared
  Cosmos accounts that already exist. Each job picks one with
  `AccountSelector`.
- **Provisioned-account jobs** (`live-platform-matrix.json`) create a new
  account for the run and remove it afterwards. Most of them sign in with
  Microsoft Entra ID instead of an account key
  (`COSMOS_TEST_DATA_AUTH_MODE: aad`).

| Test marker | What the account is set up to test | Kind | OS and Python |
|---|---|---|---|
| `cosmosLong` | General live-account tests | Fixed | Windows 3.10, 3.12 |
| `cosmosMultiRegion` | Several regions, writes in each | Fixed | Windows 3.10, 3.12, 3.14 |
| `cosmosQuery` | Queries | Fixed | Linux 3.10 |
| `cosmosSearchQuery` | Full-text and vector search | Fixed | macOS 3.11 |
| `cosmosSplit` | Partition splits | Fixed | Linux 3.13, 3.14 |
| `cosmosCircuitBreaker` | Circuit breaker, writes in several regions | Fixed | Linux 3.13 |
| `cosmosCircuitBreakerMultiRegion` | Circuit breaker, one write region and several read regions | Fixed | Linux 3.10 |
| `cosmosPerPartitionAutomaticFailover` | Per-partition automatic failover | Fixed | Linux 3.13 |
| `cosmosGatewayV2` | Gateway V2 | Fixed | Linux 3.13 |
| `cosmosAADLong`, `cosmosAADQuery` | The same areas, signed in with Entra ID | Provisioned | Linux 3.12 |
| `cosmosAADSplit`, `cosmosAADCircuitBreaker`, `cosmosAADPerPartitionAutomaticFailover` | The same areas, signed in with Entra ID | Provisioned | Linux 3.13 |
| `cosmosAADCircuitBreakerMultiRegion` | The same area, signed in with Entra ID | Provisioned | Linux 3.10 |
| `cosmosAADMultiRegion` | The same area, signed in with Entra ID | Provisioned | Linux 3.12 |
| `cosmosGSI` | Global secondary indexes | Provisioned | Linux 3.13 |

The `cosmosQuery` and `cosmosSearchQuery` jobs also run the extra Rust,
offline Python and telemetry checks. See
[Where Linux and macOS run extra checks](#where-linux-and-macos-run-extra-checks).

### How the pipeline organizes and runs the SDK tests

Alpha Bank might run its customer app on Python 3.10 today and Python 3.14
after an upgrade. Building a wheel successfully does not show that the SDK
behaves correctly on both versions.

The pipeline therefore has separate Windows test jobs for Python **3.10,
3.11, 3.12, 3.13 and 3.14**. Each job uses its own Python environment and
starts its own **emulator**, a local program that acts as the database for
tests. The jobs do not share one emulator.

The job name also says which installation arrangement it checks. For example:

| Job name | What it checks |
|---|---|
| **Emulator Tests Python 3.13 Standard** | Install the ready-made wheel and test it. Separately install from source and test that installation too. |
| **Emulator Tests Python 3.13 Special** | Check SDK imports. Separately install the wheel and remove `aiohttp`, an optional Python networking library, before running selected tests. |
| **Emulator Tests Python 3.13 Dependency Checks** | Install the latest versions of the libraries the SDK depends on, then run selected tests to check that they still work together. |

These are different ways to check the same SDK, not different SDK packages.
The same three arrangements exist for every Python version above.

For a pull request, the pipeline uses the five Standard jobs. Runs that
are not for a pull request use the
internal configuration: five Standard, five Special and five Dependency
Checks jobs, making **15 test jobs**. These counts describe the Cosmos
emulator tests; the package-build jobs described earlier are separate.

#### Follow one Standard job

Take **Emulator Tests Python 3.13 Standard**. The job first builds a separate
SDK package with test-only controls for creating failures and observing Rust
operations. The pipeline calls these controls **test probes**, and the step
is named **Build and verify an isolated test-probes wheel**. This package
stays separate from the files prepared for customers.

After starting the emulator, the job runs the following steps in order.
The other four Standard jobs use the same steps with their own Python
versions.

A **test group** is the set of tests that one pipeline step runs together and
reports as one result. Each step chooses its own tests. For example, the
functional group runs the emulator tests but leaves out the fault-injection,
Toxiproxy and cancellation tests, because those have their own groups.

| Step name shown in the pipeline | What it does |
|---|---|
| **Run Tests** | Check that the customer package loads, performs basic operations, and does not expose the test-only controls. Central owns this step's name. |
| **Emulator Functional Tests and Dependency Checks** | Check normal SDK operations against the emulator: creating, reading, querying, updating and deleting resources. The copied functional tests selected for emulator testing run here. |
| **SDK Fault-Injection Tests** | Use SDK test controls to deliberately create failures, then check retries, timeouts, errors and recovery. Copied tests that inject failures belong here rather than in the normal functional group. |
| **Prepare Supplemental Test Environment** | Check that the separate test package has the controls needed by the remaining tests. This step does not rebuild the package. |
| **Rust Unit Tests and Clippy - Without Test Probes** | Run Clippy, the Rust code checker, then test individual pieces of Rust code without the test-only controls enabled. |
| **Rust Unit Tests - With Test Probes** | Run the Rust tests with the test-only controls enabled. |
| **Python Unit Tests** | Test individual pieces of Python behaviour without needing a database. |
| **Native Cancellation Tests** | Cancel an operation and check that its Rust work stops and the client remains usable afterward. |
| **Telemetry Unit Tests** | Check records of what operations did, along with counts and timings, without sending them to a live monitoring account. |
| **Network Fault Tests - Toxiproxy** | Use Toxiproxy, a program placed between the SDK and emulator, to disrupt actual network connections and check how the SDK responds. |
| **Build and Test With Public Rust** | Runs only when the pipeline is queued with `RunPublicRustBuild` turned on, and only in the Python 3.13 job. Builds the SDK and the published source archive with public Rust and PyPI, as an external contributor or customer would. See [section 18](#a-supported-build-procedure-for-external-contributors). |

The normal functional group does not also run the SDK fault-injection,
cancellation or Toxiproxy groups. They have their own selections.
The **Python Unit Tests** group excludes telemetry tests; those run in
**Telemetry Unit Tests** instead.

#### What runs twice, and what runs once?

In a Standard job, **Run Tests**, **Emulator Functional Tests and Dependency
Checks**, and **SDK Fault-Injection Tests** each check both installation
methods:

```text
Install the wheel -> run that test group
Install from source -> run that test group again
```

The remaining test groups run **once per Standard job**, not once per
installation method. The Python groups reuse the separate test package;
the Rust steps compile and run their selected Rust tests.

So there are two reasons for repetition: checking five Python versions,
and checking two installation methods. The source installation uses the
same `.tar.gz` that is published to PyPI, but builds it with Microsoft
Rust. Section 17 explains how it is checked with public Rust.

The Special and Dependency Checks jobs keep the customer-package,
functional and SDK fault-injection checks, using their own installation
arrangements. They skip the steps from **Prepare Supplemental Test
Environment** onward in the table. The Special job's import check is not
repeated in the SDK fault-injection step.

Steps named **Publish ... Results** upload results already produced by
the tests. They do not run the tests again. Rust test output is saved in
separate logs.

#### Where Linux and macOS run extra checks

Alpha Bank might run its customer app on Linux or macOS rather than Windows.
The Windows jobs above cannot establish that the SDK works on those systems.

The separate live-test pipeline, `sdk/cosmos/tests.yml`, runs SDK tests
against real Cosmos DB accounts. Two of its existing jobs also run the
extra Rust, offline Python and telemetry checks:

| Operating system | Python version | Job entry in `fixed-account-platform-matrix.json` |
|---|---|---|
| Linux | 3.10 | `ubuntu2404_310_coverage_query` |
| macOS | 3.11 | `macos311_search_query` |

These entries set `CosmosRunSupplementalTests` to `true`. That setting tells
the pipeline to add checks after the job's live-account tests. Each selected
job runs both Rust unit-test groups, the offline Python tests and the telemetry
tests once. The Python groups reuse the separate test package prepared earlier.

The Windows and Linux/macOS jobs call the same files for these checks:
`rust-native-tests.yml`, `rust-offline-tests.yml` and `telemetry-tests.yml`.
That keeps their test instructions together rather than maintaining a
separate copy for each operating system.

These are extra steps in existing jobs, not new jobs. Other live-test jobs
do not run these extra steps, and this is not a five-Python-version test
matrix for Linux and macOS. This addition also does not run the Windows
table's **Native Cancellation Tests** or **Network Fault Tests - Toxiproxy**.
The selected jobs publish the results and logs for the checks they run.

**This describes what the pipeline is configured to run, not proof that
every test has passed.** Existing skips still apply. The expanded Windows
coverage and the selected Linux/macOS checks still need confirmation from
completed pipeline runs.

#### Which file runs each step

Each Cosmos pipeline file hands most of the work to a shared template owned
by Central. The Cosmos files add their own steps at fixed points: before the
tests, after the tests, or per job. This is the order of calls:

```text
sdk/cosmos/ci.yml  (python - cosmos - ci)
    -> eng/pipelines/templates/stages/archetype-sdk-client.yml   build wheels and sdist, then test jobs
         before the tests: prepare-test-probes.yml
                           eng/common/.../cosmos-emulator.yml    start the emulator
         after the tests:  emulator-probe-tests.yml
                           rust-tests.yml -> rust-native-tests.yml, rust-offline-tests.yml
                           telemetry-tests.yml
                           toxiproxy-tests.yml
                           public-rust-build.yml                 only with RunPublicRustBuild

sdk/cosmos/tests.yml  (python - cosmos - tests)
    -> eng/pipelines/templates/stages/archetype-sdk-tests.yml    live-account test jobs
         before the tests: prepare-test-probes.yml
                           pipeline/resolve-test-account-steps.yml   fixed-account jobs only
         after the tests:  rust-native-tests.yml, rust-offline-tests.yml,
                           telemetry-tests.yml                   selected Linux/macOS jobs only
```

**python - pullrequest** (`eng/pipelines/pullrequest.yml`) also uses
`archetype-sdk-client.yml`, but it calls none of the Cosmos files.

| File (from the repository root) | What it does |
|---|---|
| `eng/pipelines/templates/stages/archetype-sdk-client.yml` | Central's shared build-and-test pipeline. Builds the packages, runs the Analyze checks, creates the test jobs from a matrix file, and runs the release stage. |
| `eng/pipelines/templates/stages/archetype-sdk-tests.yml` | Central's shared live-test pipeline. Creates the jobs, and for provisioned-account jobs creates and removes the Azure accounts. |
| `eng/common/pipelines/templates/steps/cosmos-emulator.yml` | Shared step that starts the Cosmos emulator on the Windows test jobs. |
| `sdk/cosmos/ci.yml` | Selects the customer-package checks and adds the Cosmos test steps. |
| `sdk/cosmos/cosmos-emulator-public-matrix.json`, `cosmos-emulator-internal-matrix.json` | List the emulator test jobs: the five Standard jobs for pull requests, or all 15 jobs otherwise. |
| `sdk/cosmos/tests.yml` | Runs the live-account tests. Two jobs also run Rust, offline Python and telemetry checks. |
| `sdk/cosmos/fixed-account-platform-matrix.json`, `live-platform-matrix.json` | List the live-test jobs: fixed-account jobs and provisioned-account jobs. |
| `sdk/cosmos/pipeline/resolve-test-account-steps.yml` | In fixed-account jobs, picks the shared account named by `AccountSelector` and passes its details to the tests. |
| `sdk/cosmos/templates/prepare-test-probes.yml` | Builds and checks the separate test package. When it starts from the customer wheel, it reuses that wheel's QueryPlanInterop files. |
| `sdk/cosmos/templates/emulator-probe-tests.yml` | Saves the customer-package results and runs functional and fault-injection tests separately for each installation method. |
| `sdk/cosmos/templates/rust-tests.yml` | Checks the test package in Windows Standard jobs, then runs the Rust, offline Python and native cancellation tests. |
| `sdk/cosmos/templates/rust-native-tests.yml` | Runs Clippy, then runs the Rust tests twice: once without test probes and once with them. Saves the logs. |
| `sdk/cosmos/templates/rust-offline-tests.yml` | Runs Python tests that do not need a database and publishes the results. |
| `sdk/cosmos/templates/telemetry-tests.yml` | Runs the telemetry tests with the separate test package and publishes the results. |
| `sdk/cosmos/templates/toxiproxy-tests.yml` | Runs the network-fault tests in each Standard job and fails if their results are missing. |
| `sdk/cosmos/templates/public-rust-build.yml` | Builds with public Rust and checks the published source archive, when `RunPublicRustBuild` is turned on. |

The package keeps technical terms in `sdk/cosmos/azure-cosmos/cspell.json`,
without changing the root dictionary. The SDK templates use file-local
spelling annotations where needed, since the package dictionary does not
cover files outside the package.

### A saved pipeline output is not a published release

When a matching trigger or manual request starts a run:

```text
Pipeline checks out the selected source
    -> platform jobs prepare their build environments
    -> cibuildwheel coordinates the requested wheels
    -> the configured checks run where execution is supported
    -> completed outputs are saved for inspection and later processing
```

Saving artifacts lets the team inspect what the automated build produced
and pass those files to later jobs. It does not automatically make them
customer-visible releases.

The pipeline's trigger rules must cover changes to the Rust source and build
configuration. Those rules also select branches: changing a covered file
does not mean every branch push starts a run. Required SDK and shared-tool
changes must be available in the branch that the pipeline actually builds.

### The release route processes and publishes approved outputs

For the first v5 preview, `main` continues to service v4. A push to
`users/dibahl/python-sdk-with-rust-driver` does not start the Cosmos release
pipeline automatically. Queue an approved internal run on the preview commit
with `RunPublicRustBuild` enabled. Verify the wheels and the build from the
source archive, then publish the artifacts from that same run.

**How customers can use v4 and try v5 side by side.** Both versions install
the same `azure-cosmos` package and use the same `azure.cosmos` import. One
Python environment can hold only one version. On Windows, for example, use
two virtual environments and run each app with its own Python interpreter.
The commands below use Python 3.13 and do not require activating either
environment.

```powershell
# Install stable v4. The upper limit keeps this environment on v4 even after v5 becomes stable.
py -3.13 -m venv .venv-v4
.\.venv-v4\Scripts\python.exe -m pip install "azure-cosmos>=4,<5"
.\.venv-v4\Scripts\python.exe -c "import azure.cosmos; print(azure.cosmos.__version__)"

# After the preview is published to PyPI, install that exact version in a separate environment.
py -3.13 -m venv .venv-v5
.\.venv-v5\Scripts\python.exe -m pip install "azure-cosmos==5.0.0b1"
.\.venv-v5\Scripts\python.exe -c "import azure.cosmos; print(azure.cosmos.__version__)"
```

The first version check prints the installed `4.x` version; the second
prints `5.0.0b1`. The exact preview version does not require `--pre`.

Before publication, Central must confirm that the tooling handles every
approved platform wheel, plus the source archive, under one
`azure-cosmos` version.

The release plan also calls for approved signing of Windows and macOS native
files. The `signBinaries` setting requests signing work; the release still
needs the approved policy and evidence that the final files were processed.

If signing changes files inside a wheel, the release process must:

```text
unpack the wheel
    -> sign the files required by the approved policy
    -> repack it with correct packaged-file records
    -> verify the final archive before publication
```

Signing can change file contents, so the hashes and sizes recorded in the
wheel's `RECORD` file must describe the signed files, not the earlier copies.
Signing infrastructure and credentials remain Central-owned.

Only after the required outputs, release checks, and approvals are complete
should publication proceed. These are requirements for the finished release
route, not a claim that the prototype has completed them.

<a id="13-how-the-pipeline-chooses-dependent-service-regression-tests"></a>

## 14. How the pipeline chooses dependent-service regression tests

The Cosmos SDK team's tests check that Cosmos operations still work after a
change. But another package might use Cosmos and rely on behavior that changed.
The pipeline therefore also needs to identify those packages for
**regression testing**: checking that previously working behavior still works.

### Start with one package that uses another

Imagine a package called `azure-order-reporting` that reads orders through
`azure-cosmos` and prepares reports for Alpha Bank. This is an illustrative
package, not a dependent we have found in the repository.

```text
Alpha Bank's customer app
    -> uses azure-order-reporting to prepare an order report
    -> azure-order-reporting uses azure-cosmos to read the orders
```

In this example, `azure-cosmos` is a **dependency** of the reporting package:
the reporting package needs it to work. A Cosmos change could therefore
affect the bank's reports even if the Cosmos tests pass.

Our repository contains many separately installable packages, grouped under
folders such as `sdk\cosmos`, `sdk\storage`, and `sdk\monitor`. Sharing the
repository does not mean they all depend on Cosmos.

### What Ensure service coverage actually does

`Ensure service coverage` is a pipeline step that prepares the list of
dependent services to test. Here, coverage means selecting relevant services,
not measuring the percentage of Cosmos source code exercised by tests.

The shared tool reads **package metadata**: information such as the package
name, version, and declared dependencies. Files such as `pyproject.toml`
and `setup.py` provide that information.

For a Cosmos run, the process is:

```text
Identify the packages targeted under sdk\cosmos
    -> scan package metadata across the repository
    -> find packages that declare those Cosmos packages as dependencies
    -> select their service folders for the regression-test plan
```

The scan must look beyond `sdk\cosmos` because a dependent package can live
in another service folder. In our example, it would find the reporting
package's declared dependency on `azure-cosmos` and select its service.

`scripts\devops_tasks\update_regression_services.py` coordinates this selection.
Its dependency lookup is in `scripts\devops_tasks\test_regression.py`.
This is discovery of declared dependencies inside the repository, not a
search of every external package or customer app that uses Cosmos.

### Why a Storage package can stop a Cosmos pipeline

During the broad scan, the tool can encounter a package whose metadata it
cannot read. If that error stops discovery, the pipeline cannot finish
selecting the Cosmos-related services.

That is where the reported `azure-storage-extensionstransfer` version error
occurred. This is an Azure Storage SDK package under `sdk\storage`, not the
storage used internally by the Cosmos DB service backend.

**Encountering that package does not prove it depends on Cosmos.**
The failure occurs while reading metadata, before the dependency selection
finishes. It is not a failed Cosmos operation or regression test.

Ownership depends on the cause: incomplete package metadata belongs to the
package's team; valid metadata that the shared reader cannot understand
requires Central's tooling work.

### Does moving Cosmos to v5 avoid this scan?

Return to the reporting package. Its dependency declaration decides which
Cosmos versions an installer may select:

| Illustrative declaration | Allows a final Cosmos v5 release? |
|---|---|
| `azure-cosmos==4.17.2` | No; it requests exactly that version |
| `azure-cosmos>=4.0,<5.0` | No; it allows v4 but excludes v5 |
| `azure-cosmos>=4.0` | Yes; it has no upper version limit |

A major-version bump signals the breaking release, but does not automatically
protect every dependent package from selecting it. A package that cannot use
v5 needs a dependency constraint that excludes it.

The regression discovery tool answers a different question: which package
names are declared as dependencies? Its dependency map uses names, not the
allowed version ranges. Even a reporting package restricted to v4 would
still be identified as depending on `azure-cosmos`.

Therefore, bumping Cosmos to v5 does not bypass the repository-wide metadata
scan or resolve the Storage metadata failure.

### Which packages currently depend on Cosmos?

**No dependent package has been confirmed by this investigation.** The
reported discovery run failed before producing the dependent-service list.
The reporting package above remains only an example, and the Storage error
does not establish a dependency.

The current conclusion is "dependents not yet established," not "there are
no dependents." A completed discovery result is needed before naming the
packages and services that require regression testing.

<a id="13-how-sphinx-generates-the-sdk-documentation"></a>
<a id="14-how-sphinx-generates-the-sdk-documentation"></a>

## 15. How Sphinx generates the SDK documentation

### What Sphinx does and why the pipeline runs it

A developer using the SDK needs to know how to call its methods. For example,
before the customer app calls `database.replace_container`, the developer
needs to know which values to pass and what the call returns.

The SDK team maintains that information alongside the Python code:

- A **method signature** describes how a method can be called. It names the
  inputs, called **parameters**, and declares the types they accept.
- A **docstring** is explanatory text inside a Python class or function.
  It describes behavior, parameters, return values, and examples.

**Sphinx** is the tool that turns these descriptions and supporting documents,
such as the README, into documentation pages that a developer can read in a
web browser.

These are customer-facing SDK API reference pages that help Alpha Bank's
developers understand classes, methods, parameters, and return values.

In this pipeline, Sphinx imports the SDK into the documentation process
so it can inspect the classes and methods.
It uses their signatures and docstrings to generate the reference pages.
It also turns references to other documented classes into links.

This gives the pipeline another check before release: can the documentation
be generated without errors or warnings? For example, a class reference that
could point to two different classes needs to be corrected, not silently
linked to whichever one happens to be found first.

**Generating documentation is not the same as publishing it publicly.** The
pull-request check verifies that the pages can be generated; it does not by
itself update the public reference pages. Documentation publication is handled
separately through release processing.

### Which jobs publish the documentation

`Generate Docs` saves the Sphinx pages in a pipeline artifact named
`documentation`. Saving that artifact does not publish the pages for customers.

The release template, `eng\pipelines\templates\stages\release-artifact.yml`,
defines two separate documentation jobs:

| Job | Display name | What it does |
|---|---|---|
| `PublishGitHubIODocs` | Publish Docs to GitHubIO Blob Storage | Downloads the `documentation` artifact and uploads the generated Sphinx pages to documentation hosting |
| `PublishDocs` | Docs.MS Release | Updates documentation metadata in `MicrosoftDocs/azure-docs-sdk-python` for the Microsoft Learn publishing process |

Both jobs depend on `PublishPackage` and run after it succeeds, subject to
the release conditions and documentation-publishing skip settings.

**These are different publishing routes.** `PublishDocs` does not upload the
Sphinx pages to Microsoft Learn; it updates the documentation repository.
The Learn build and publication process is separate from the Sphinx upload.

### Why documentation generation installs the built wheel

Because Sphinx imports the SDK, the documentation environment needs an
installed, usable package. The earlier package build has already compiled
the Rust extension. The documentation step should use that result rather
than compile the extension again.

The documentation check therefore needs two different inputs:

| Input | What the documentation check uses it for |
|---|---|
| Source distribution (`sdist`) | An archive supplying the README and source files used to prepare documentation pages |
| Compatible wheel | The installed SDK, including its compiled extension, that Sphinx imports |

**Pending Central work:** the shared documentation check still installs the
source archive, triggering another Rust build that can fail when the selected
toolchain is unavailable. Central owns updating this check to use a compatible,
already-built SDK wheel instead.

### How documentation resolves types on traced methods

**Status: a possible issue to investigate, not a confirmed SDK documentation
failure or an agreed fix.**

Once Sphinx can import the SDK, it must describe each supported way to call
a method correctly. Returning to `replace_container`, the customer app can
request different results:

| Setting | What the method returns |
|---|---|
| `return_properties=False`, the default | A `ContainerProxy` object representing the container |
| `return_properties=True` | Both the `ContainerProxy` object and the container properties, returned together |

A **tuple** groups values into one result. The SDK declares separate call
signatures for these two cases, called **overloads**, so tools can describe
which result corresponds to each setting.

For the generated documentation to link `ContainerProxy` to the right class,
Sphinx needs more than its short name. The SDK has separate synchronous and
asynchronous classes with that name. A **qualified name** includes the path
to the class, such as `azure.cosmos.ContainerProxy` or
`azure.cosmos.aio.ContainerProxy`, to distinguish them.

There is one more step between Sphinx and the original method. **Tracing**
records information about SDK operations. The SDK adds a **wrapper function**
around a method so it can record that information while calling the original
method.

One possibility to investigate is whether the documentation tools look up
an overload's type names in the tracing wrapper's file instead of the
original method's file. If so, they might not identify the intended
`ContainerProxy` class. The presence of wrappers and overloads alone does
not prove that this happens.

Before proposing a fix, reproduce a type-resolution warning and check
whether using the original method's type definitions removes it. Only then
can we identify the cause and required change. Any change to shared
documentation tooling under `eng/` belongs to Central.

This is separate from documentation setup failing to build a source archive
because the selected Rust toolchain is missing.

The SDK must keep its tracing wrapper and runtime behavior, and documentation
warnings must remain errors.

<a id="13-what-customer-installs"></a>
<a id="13-what-alpha-bank-installs"></a>
<a id="14-what-alpha-bank-installs"></a>
<a id="15-what-alpha-bank-installs"></a>

## 16. What Alpha Bank installs

The purpose of all that SDK-team work is to avoid making every customer repeat
the compilation process.

For a published Rust-backed release, an Alpha Bank developer normally uses:

```powershell
python -m pip install azure-cosmos
```

For the selected version, pip normally prefers a compatible wheel when one is
available from the configured package source.

### The customer's platform determines the wheel

Suppose the developer's application runs on supported Windows x64 using
64-bit x64 CPython at a compatible version.

Pip selects the matching Windows x64 wheel. It does not select the Linux
wheel, and it does not compile the Windows ARM64 wheel into x64 code.

The match is against the Python environment running pip, not just the
machine's physical processor. For example, 32-bit Python on a 64-bit Windows
machine cannot use our `win_amd64` wheel.

If Alpha Bank later deploys the customer app to supported Linux ARM64, that
environment needs the Linux ARM64 wheel for the same SDK version.
These are different files belonging to one release.

### Installing a wheel does not compile our Rust source

The SDK team has already done the compilation:

```text
SDK team
    -> builds the extension
    -> places it in the platform wheel
    -> publishes the approved wheel

Alpha Bank
    -> downloads and installs that wheel
    -> runs the installed SDK
```

For this installation path, the customer does not need Cargo, `rustc`,
Maturin, `rustup`, `msrustup`, `cibuildwheel`, or a separate Rust driver
installation.

The official wheels do not include the QueryPlanInterop library yet; the
pipeline does not supply it
([section 11](#11-how-queryplaninterop-reaches-the-wheel-and-the-running-sdk)).
Queries still work: the driver uses its built-in Rust planner, then asks the
gateway. Customers do not need an extra download.

The customer still needs compatible Python and platform versions, an installer
that understands the tags, and any required operating-system runtime libraries
not packaged in the wheel. Pip normally installs declared Python dependencies.

### What happens if there is no compatible wheel?

**The preview publishes the source archive next to the wheels.** If none of
the version's wheels matches the customer's machine, pip builds a wheel from
that archive on the customer's machine. That build needs Rust; section 17
explains what it needs and how we test it.

### Which customers have no compatible wheel

[Section 10](#the-prototypes-five-targets) lists the five configured targets.
Customers on other platforms have no wheel for this version:

| Platform | Why no wheel matches |
|---|---|
| Intel Mac | We build macOS for ARM64 only |
| Alpine and other musl-based Linux | `skip = ["*-musllinux*"]` |
| Linux with glibc older than 2.28, such as Amazon Linux 2 and RHEL 7 | Our Linux wheels require glibc 2.28 |
| Other processors, such as 32-bit Windows | No wheel targets them |

The pure-Python package (for example 4.16.1) installed on all of them,
because its single `py3-none-any` wheel matches any platform. On these
platforms the Rust version must be compiled during installation instead.

Because the archive is published, pip picks it whether or not the customer
pins a version:

| Customer's request | What pip does |
|---|---|
| `pip install azure-cosmos` | Builds this version from the source archive |
| `pip install azure-cosmos==<this version>` | Builds this version from the source archive |
| `pip install azure-cosmos --only-binary :all:` | Skips the archive and quietly installs the newest earlier version that has a matching wheel, which is the last pure-Python release |

We checked all three with pip 26.2.2, using a local folder with a
`py3-none-any` version 1.0, a Linux-only wheel of version 2.0, and a source
archive of version 2.0, on Windows.

So Alpha Bank's Intel Mac developer gets the same version as its Linux
servers, but the install compiles Rust and takes minutes. A developer who
cannot build Rust can use `--only-binary :all:` and get the older
pure-Python version.

Python 3.9 is different. The package requires Python 3.10, so pip skips both
the wheels and the archive and installs the last version that supports 3.9.
We checked this the same way on Python 3.13, with version 2.0's wheel and
archive both requiring Python 3.14: pip installed version 1.0.

We accept this for the preview. Section 18 records the decision needed
before general availability.

<a id="14-what-changes-if-we-also-publish-a-source-distribution"></a>
<a id="15-what-changes-if-we-also-publish-a-source-distribution"></a>
<a id="16-what-changes-if-we-also-publish-a-source-distribution"></a>
<a id="17-what-changes-if-we-also-publish-a-source-distribution"></a>

## 17. What changes because we publish a source distribution

If no compatible wheel is available, the source archive lets Alpha Bank
build one on its own machine. That moves compilation from the SDK team to
the customer. For this package, the sdist filename has the shape:

```text
azure_cosmos-<version>.tar.gz
```

Unlike a platform wheel, it does not provide the already-built Rust extension
for the customer's machine.

<a id="why-customer-source-installation-is-not-supported-yet"></a>

### Why the preview publishes the source archive

**Policy for the preview: publish the source archive next to the prebuilt
wheels, as `main` does.** The shared publishing steps upload every `.whl`
and `.tar.gz` that the build produced for `azure-cosmos`.

Two groups need it. Customers on a platform with no wheel can still install
this version. Companies that rebuild every package from source, and Linux
distribution packagers, start from the archive.

For the existing pure-Python package, source installation primarily packages
Python files. For the Rust-backed package, it must also compile the extension.
That changes the tools and access the customer's machine needs.

When pip selects the sdist, it does this:

```text
pip downloads the source archive
    -> prepares a Python build environment
    -> installs the declared Python build dependencies
    -> calls our helper and Maturin
    -> Cargo and rustc build the extension for Alpha Bank's machine
    -> a local wheel is created
    -> pip installs that wheel
```

Pip can arrange these steps; the customer does not necessarily invoke each
one manually. Downloading or unpacking the source archive alone is not
installation.

### Which tools would the customer need?

**The customer needs a working native-build environment, not the entire
multi-platform Azure SDK pipeline.**

| Tool or input | Requirement for an ordinary pip source installation |
|---|---|
| Python and pip | Start the installation |
| Maturin | Needed during the build; pip normally installs the declared version into build isolation |
| Cargo and `rustc` | A compatible Rust toolchain must be available |
| Platform compiler/linker and required libraries | Needed as appropriate for the target and native dependencies |
| Rust dependency sources | Must be accessible. Cargo downloads the driver and every other dependency from crates.io; no GitHub access is needed |
| QueryPlanInterop files | Not needed. The release pipeline puts none in the wheel either; see [The archive must stand on its own](#the-archive-must-stand-on-its-own) |
| `cibuildwheel` | Not needed to build just the customer's local wheel |
| Python `build` package | Not required merely to run `pip install`; pip can call the SDK package builder |

If build isolation is disabled, the caller must arrange the Python build
dependencies as well. Installing Maturin is not the same as installing the
complete Rust and operating-system toolchain.

### What happens when Alpha Bank has no Rust

**If Cargo is missing, Maturin installs Rust by itself, unless the customer
turns that off.** Before building, pip asks the package builder which extra
Python packages the build needs. Maturin answers `puccinialin`, its Rust
installer, when `cargo` is not on `PATH` and `MATURIN_NO_INSTALL_RUST` is
not set.

Our package builder, `azure_cosmos_package_builder.py`, used to leave out
those questions (`get_requires_for_build_wheel`, `get_requires_for_build_sdist`,
`get_requires_for_build_editable`). pip then installed nothing extra, and the
build failed with an error Alpha Bank could not act on:

```text
Checking for Rust toolchain....
ModuleNotFoundError: No module named 'puccinialin'
```

The builder now passes all three questions to Maturin, and a test in
`test_query_plan_packaging_unit.py` checks the answer. With that fix, an
archive from this branch was built on a Windows x64 machine with no Rust on
`PATH`:

| Setting | What happened | Time |
|---|---|---|
| Default | puccinialin installed stable Rust under `%LOCALAPPDATA%\puccinialin`. rustup then read the archive's `rust-toolchain.toml` and installed Rust 1.97.1 too. The wheel built and `import azure.cosmos._rust` worked in a fresh environment | 12.8 minutes; 5.2 of them compiling |
| `MATURIN_NO_INSTALL_RUST=1` | Failed at once with "Cargo, the Rust package manager, is not installed or is not on PATH... Install it through the system's package manager or via https://rustup.rs/" | 13 seconds |

The machine already had the Microsoft C++ linker. puccinialin installs Rust
only, so the linker has to come from the customer's machine.

**On Linux the archive builds with public tools, and a missing linker fails
with a clear but late error.** The same archive went through
`pip install azure_cosmos-4.17.2.tar.gz` in three new x64 Docker containers,
with no Rust installed. All three ran at once on one 22-core machine, so the
times are rough.

| Container | What happened | Time |
|---|---|---|
| `python:3.12-slim` (Debian), with `build-essential` added | puccinialin installed Rust 1.97. The wheel built, and `import azure.cosmos._rust` loaded `_rust.abi3.so` from the new environment | 19.6 minutes |
| `python:3.12-alpine` (musl), with `build-base` added | Same result. Alpine users can install this version from the archive | 40.3 minutes |
| `python:3.12-slim`, nothing added, so no `cc` | Failed with `warn: no default linker (cc) was found in your PATH` and `error: linker cc not found`, then one `could not compile` line per crate | 16.9 minutes |

Three things these runs show:

- **Most of the time went to fetching the driver.** These runs used the
  earlier Git-pinned driver. For more than 6 minutes, `cargo metadata`
  fetched it from GitHub, and each container downloaded 700-900 MB, because
  Cargo fetches the whole azure-sdk-for-rust repository to get one crate.
  The build now uses the published driver from crates.io
  ([section 2](#how-the-build-obtains-the-rust-driver)), which removes that
  step; these containers have not been rerun since.
- **The no-linker error names the cause,** so no custom check is needed.
  But the customer waits about 17 minutes to see it, because Cargo fetches
  everything before it compiles anything. The README states the linker
  requirement up front.
- **Python packages came from the internal PyPI mirror.** This machine's
  network blocks `files.pythonhosted.org`, so pip inside the containers used
  `PIP_INDEX_URL=https://packagefeedproxy.microsoft.io/pypi/simple/`. Rust,
  crates.io, and GitHub were public.

An Intel Mac has not been tested.

The default row is also why the toolchain selection below matters. **rustup
installs whatever the archive's `rust-toolchain.toml` names.** It installed
public `1.97`. Asked for `ms-prod-1.97`, the same public rustup stops with
`invalid toolchain name: 'ms-prod-1.97'`.

### The internal compiler choice is a release decision, not a customer prerequisite

A checkout's `rust-toolchain.toml` selects public Rust 1.97, which anyone can
install with rustup. The pipeline replaces that file with the Microsoft
selection before it builds anything
([section 12](#who-creates-rust-toolchaintoml-and-where-is-it-used)), and the
same step that builds the wheels also builds the archive. So Maturin puts
`ms-prod-1.97` in the archive. External customers cannot be assumed to have
access to that internal channel, `msrustup`, or internal feeds.

**The package builder puts public Rust back into the archive.** After Maturin
writes the archive, `build_sdist` in `azure_cosmos_package_builder.py` reads
its `rust-toolchain.toml`:

| The archive's channel | What the builder does |
|---|---|
| `ms-prod-1.97` | Rewrites the file to `channel = "1.97"`, keeping the other settings, and leaves every other file unchanged |
| `1.97`, as in an archive built from a checkout | Leaves the archive untouched |
| Another `ms-` channel, no channel, or no file | Fails the build |

We built an archive this way on a developer machine: copy
`ms-rust-toolchain.toml` over `rust-toolchain.toml`, run
`python -m build --sdist`, then restore the file. The archive's file said
`channel = "1.97"`. Tests in `test_query_plan_packaging_unit.py` cover each
row of the table.

**Official jobs that rebuild the archive must still use Microsoft Rust.**
Test jobs rebuild the release archive to run the source-install checks
([section 13](#how-the-pipeline-tests-and-releases-the-wheels)). With only
the archive's file, `msrustup` would choose public `1.97`. So after
installing Microsoft Rust, `install-msrust-toolchain.yml` sets the pipeline
variable `RUSTUP_TOOLCHAIN` to the channel in `ms-rust-toolchain.toml`.
`RUSTUP_TOOLCHAIN` overrides any `rust-toolchain.toml`. On a developer
machine, `cargo -V` in a folder whose file says `1.97` printed a public
version, and with `RUSTUP_TOOLCHAIN=ms-prod-1.97` it printed a version with
the `-ms-` label. Linux build containers do not receive the variable; they
read the replaced file in the checkout, as before.

This concern does not apply to installing an already-built compatible wheel.
The compiler used to create that wheel is not a program the customer must
install just to use it.

Tool access is only part of the requirement: the source archive must also
supply the package's own build inputs.

### The archive must stand on its own

A source archive is incomplete if it builds only because the developer's
machine supplies missing source files or a local Rust checkout.

It must include all package-owned inputs required to start a clean build:

| Input | Why it is needed |
|---|---|
| Python package files | Wrapper implementation, import structure, typing information, and package data |
| Binding source and build checks | Rust code to compile and checks for supplied native libraries |
| Both `Cargo.toml` files and `Cargo.lock` | Workspace, binding configuration, and selected dependencies |
| `rust-toolchain.toml` | Toolchain selection |
| `pyproject.toml` and `azure_cosmos_package_builder.py` | Package information and the SDK package builder that prepares inputs and calls Maturin |
| Version-check code and its inputs | The check must find `_version.py`, project metadata, API metadata, and the changelog inside the archive |
| README, license, and referenced supporting files | Package description and distribution information |

The driver source need not be copied into the archive if Cargo can obtain the
approved source through the declared dependency. No active dependency may
require an unrelated local directory outside the archive.

**QueryPlanInterop is not a reason to hold back the archive.** A wheel build
copies the library into `azure/cosmos/.libs` only when
`AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR` is set, and no release pipeline
file sets it. So the official wheel and a wheel Alpha Bank builds from the
archive plan queries the same way. The driver looks for the library
(`query_planning.rs`, `native.rs`), and when none is found it uses its
built-in Rust planner, then asks the gateway. A customer who has the library
can still point `AZURE_COSMOS_QUERYPLANINTEROP_DIR` at it when the app runs.
The archive never carries the library, because one platform's binary does not
work on the others.

### The archive carries the files main's archive carried

Before Rust, setuptools built the source archive. It read `MANIFEST.in`,
which on `main` lists the extra files to copy in:

```text
include *.md
include LICENSE
recursive-include samples *.py *.md
recursive-include tests *.py
recursive-include doc *.rst
```

**Maturin builds the archive now, and Maturin does not read `MANIFEST.in`.**
Our `MANIFEST.in` says so in its first line. It stays only because the
repository's sdist check (`verify_sdist.py`) requires its `py.typed` line
when the file exists. `setup.py` also refuses to build archives
([section 4](#why-setuppy-must-remain)).
To change archive contents, edit `include` and `exclude` under
`[tool.maturin]` in `pyproject.toml`. Maturin adds the
binding and the Python package on its own, and `README.md` because
`pyproject.toml` names it as `readme`. Every other file
must be listed under `[tool.maturin] include` in `pyproject.toml` with
`format = "sdist"`. **A file missing from that list silently drops out of
the archive.** The list now names every file `main` carried, and
`test_source_archive_lists_build_files` checks it.

A Maturin source archive built from this branch has
1,080 files:

| Content | In main's archive | In this branch's archive |
|---|---|---|
| `azure\cosmos\` Python package | Yes | Yes (130 files) |
| `azure_cosmos_rust\` binding source | Not applicable | Yes (36 files) |
| `README.md`, `CHANGELOG.md`, `api.md`, `CONTRIBUTING.md` | Yes | Yes |
| `LICENSE` | Yes | Yes |
| `samples\`, including `README.md` and `MultiMasterOperations\` (50 files) | Yes | Yes; `samples/**/*.py` and `samples/**/*.md` |
| `doc\*.rst` | Yes | Yes |
| Python `tests\` | Yes, `.py` files only | Yes, every file, including the test scripts and data files |
| Rust driver source | Not applicable | No; Cargo downloads it from crates.io during the build |
| `scripts\*.sh`, which set up Microsoft Rust | Not applicable | No; our Linux wheel build reads them from the checkout |

Only `LICENSE` is required by the table in the previous subsection. The
package is MIT licensed, and the license text should travel with its source.
Maturin lists `License-File: LICENSE` in the archive's `PKG-INFO` whenever
the file is in the package directory, even if the file is not packed. Before
this branch listed it under `include`, the archive named a license file it
did not contain, and a wheel built from that archive had no license file at
all. Samples, tests, and docs do not affect whether the archive builds, but
`main` shipped them, so leaving any of them out would be a visible change.

**The package builder now checks the license in every build.** After Maturin
finishes, `build_sdist` and `build_wheel` in `azure_cosmos_package_builder.py`
open the result and fail the build unless the metadata says
`License-File: LICENSE` and the file is there: at the top of the archive, or
in the wheel's `.dist-info/licenses` folder. The tests in
`tests\common\test_query_plan_packaging_unit.py` build fake wheels and
archives with and without the file.

### Use and validate the actual source-archive creation path

The SDK package builder delegates internal sdist creation to Maturin.
`pyproject.toml` explicitly includes `azure_cosmos_package_builder.py` and the toolchain file
in that archive.

The shared build tool creates the archive by default: `enable_sdist`
defaults to `True` in `eng\tools\azure-sdk-tools\ci_tools\build.py`.
**Creating an archive proves only that it was created, not that customers
can install from it.**

The pipeline uses the archive in three places: the documentation build
unpacks it to read the README and source files (`azpysdk\sphinx.py`), the
emulator test jobs install from it, and the release publishes it.

**For the preview we also publish it.** The shared publishing steps in
`eng\pipelines\templates\stages\release-artifact.yml` and
`eng\pipelines\templates\steps\publish-alpha-package.yml` upload the archive
with the wheels, unchanged from `main`. Shared publishing has no wheels-only
option, so holding the archive back later would need a change that Central
reviews, because these files fall under the `/eng/` ownership rule in
`.github\CODEOWNERS`.

The release tooling must use and validate this path. Preserving the
production packaging path does not mean we can assume its source archive is
sufficient for the Rust build.

### How to prove source installation works

Creating a `.tar.gz` file successfully proves only that an archive was created.
The meaningful check is:

```text
Create the actual source archive
    -> move it outside both repository checkouts
    -> use a clean environment with documented customer-accessible tools
    -> build and install from the archive
    -> inspect the resulting wheel and its metadata
    -> import the installed extension
    -> run the required SDK operations
```

The test must not borrow missing files from a checkout. Concretely, the
release gate is:

1. Take the exact `.tar.gz` the release pipeline produced, not one rebuilt
   from a checkout.
2. Check that its `rust-toolchain.toml` selects public `1.97`, not
   `ms-prod-1.97`.
3. On a clean agent with public Rust and no internal credentials, build it
   into a wheel.
4. Install that wheel in a folder outside the checkout and run
   `import azure.cosmos._rust`.

**`sdk\cosmos\templates\public-rust-build.yml` runs these four steps.** After
its contributor checks ([section 18](#a-supported-build-procedure-for-external-contributors)),
it copies the release archive from the job's downloaded artifacts into an
empty folder, compares the archive's channel with the checkout's, and runs
`pip wheel` on it with public Rust and packages from PyPI. It then installs
the wheel into a new environment and imports `azure.cosmos._rust` from it.

We ran those steps, taken from the template file, on a Windows x64
developer machine against an archive built with the Microsoft file in place.
The archive's channel matched, the wheel built, and the import worked; the
whole run took 11.3 minutes. Given an archive that still said
`ms-prod-1.97`, the same channel check read `ms-prod-1.97` and would fail the
job. The developer machine had its own Python package settings, so this run
does not prove the build agents can reach PyPI.

Step 2 matters because Maturin copies whatever file the checkout has. The
package builder rewrites it, and this step proves the rewrite ran on the
archive we publish.

**The check is off by default, like the contributor check.** Queue the
release pipeline with `RunPublicRustBuild` turned on, and do not release the
archive unless that job passes. Section 18 explains why it is off.

### Conda is out of scope for the preview

Conda is a second package manager, separate from pip, with its own channels.
The Microsoft conda channel builds `azure-cosmos` from the PyPI source archive
(`conda_functions.py` runs `pip download --no-binary :all:`). It is pinned to
4.16.3 in `eng\pipelines\templates\stages\conda-sdk-client.yml`, so the
preview does not affect it. **It breaks only when someone moves that pin to
a Rust version.** Then it needs per-platform conda packages, because the
current recipe, `conda\conda-recipes\azure-cosmos\meta.yaml`, is
`noarch: python`, which is wrong for a compiled extension.
It does not need a public PyPI archive: a conda build can name a trusted
release artifact through `download_uri`.

<a id="15-what-still-needs-to-be-decided-or-proved-before-release"></a>
<a id="16-what-still-needs-to-be-decided-or-proved-before-release"></a>
<a id="17-what-still-needs-to-be-decided-or-proved-before-release"></a>

## 18. What still needs to be decided or proved before release

<a id="only-microsoft-employees-can-build-the-package-today"></a>

### A supported build procedure for external contributors

Suppose an Alpha Bank developer finds a bug in the SDK and wants to fix it.
To test the fix, they must compile the Rust extension from their own copy of
the code. Installing a published wheel does not help, because the wheel holds
our code, not theirs.

Section 7 uses the public Rust compiler. `rust-toolchain.toml`
selects public Rust 1.97, and only the pipeline switches to Microsoft's
compiler, just before it builds
([section 12](#who-creates-rust-toolchaintoml-and-where-is-it-used)). The Rust
SDK repository works the same way. Everything else the build needs is public:
the Rust driver and every other Rust library come from crates.io, the public
site for Rust libraries.

This has been checked on one Windows machine. With Microsoft's Rust tools and
internal Rust feeds turned off, rustup installed public Rust 1.97 from the
file alone, and the wheels built. The unit tests then passed against the
installed wheels: 31,825 passed, 9 skipped. Python packages still came from
Microsoft's copy of PyPI, because that network blocks downloads from PyPI
itself.

**Decision needed:** Central agrees that the checkout selects public Rust and
that its shared pipeline step puts the Microsoft selection in place. That
step is Central's code.

**Proof needed:** the pipeline's own logs show the Microsoft compiler in
every wheel job: Windows, the Linux container, and macOS. Linux and macOS
builds with public Rust are also unchecked. The contributor steps are in
`CONTRIBUTING.md`, and `sdk\cosmos\templates\public-rust-build.yml` keeps
them working. It runs in the Windows Python 3.13 test job, in a clean copy of
the commit. It installs public Rust with rustup, builds the extension, and
runs the Rust tests and Clippy. It fails if the compiler is Microsoft's, or
if the committed public version differs from `rust-version` in `Cargo.toml`.
Official jobs cannot catch that second mistake, because they see only the
copied Microsoft file.

The check also avoids Microsoft package feeds. Earlier steps in the job
point Cargo and pip at Azure Artifacts and add credentials. The check
removes those settings, gives Cargo an empty settings folder, and installs
Python packages from PyPI. It fails if Cargo would read a `.cargo` settings
file from any folder above the package. So all Rust libraries, including
the driver, come from crates.io, as on a contributor's machine.
Official builds still use the feeds.

No successful pipeline run of this check has been confirmed yet, so it is
off by default. To try it, queue the Cosmos pipeline with **Build and test
with public Rust and public packages** (`RunPublicRustBuild`) turned on. A
failure still fails the job. That first run must also show that the build
agents can reach rustup, crates.io and PyPI directly. A wheel built
on a developer machine does not prove this, because that machine usually has
its own feed settings and downloaded libraries. Once a run passes, turn the
check on by default in `sdk\cosmos\ci.yml`, so every pull request runs it.
The same job also builds the published source archive with public Rust
([section 17](#how-to-prove-source-installation-works)), so until then the
release run must turn it on.

This is about people who change the SDK. Whether customers can install from
a source archive is a separate question, covered in
[section 17](#the-internal-compiler-choice-is-a-release-decision-not-a-customer-prerequisite).

### Platforms without a wheel

[Section 16](#which-customers-have-no-compatible-wheel) lists the customers
who get no wheel from this release, such as an Alpha Bank developer on an
Intel Mac. For the preview, pip builds the source archive on those machines,
which needs Rust and takes minutes. Before the first full (non-preview)
release, the SDK team and Central must choose what to do for each of those
platforms:

| Option | What it means | Cost |
|---|---|---|
| Rely on the source archive | Keep the preview's behaviour: pip compiles the extension on the customer's machine | Every install on that platform needs Rust, a C linker, and access to crates.io, and 20-40 minutes with the earlier Git-pinned driver. The pipeline tests the build on Windows; Debian and Alpine Linux were tested by hand |
| Publish a Python-only wheel as a fallback | Also publish a `py3-none-any` wheel of the same version, without the compiled extension. pip picks a wheel built for the customer's platform when one exists, and the Python-only wheel everywhere else. But a client created with the default settings fails on it, because the compiled extension is missing. To work there, the SDK would have to switch to the old Python request path by itself, and that path only stays until the migration is finished | Our build refuses any wheel without the compiled extension (section 4), so that check would have to change. Central must build and publish the extra wheel |
| Build wheels for more platforms | Add Intel Mac, Alpine and other musl-based Linux, and Linux with an older glibc such as Amazon Linux 2 | Each new build machine needs Microsoft's Rust compiler installed. Central must also provide the build machines and time |
| Do not support a platform | State that this release cannot be installed on that platform | Review which customers are affected and publish the list of supported platforms |

Until this is decided and tested, the five platforms in
[section 10](#the-prototypes-five-targets) are only the ones this preview
builds for. Nobody has yet confirmed that they are the right list for the
release.

<a id="the-pinned-pyo3-version-has-a-security-advisory"></a>

### The PyO3 version we use has known security defects

Alpha Bank's security team checks every library inside our SDK, not just our
own code. One of those libraries is **PyO3**, which our Rust code uses to pass
values to and from Python. It is compiled into the extension. `Cargo.lock`,
the file that records the exact library versions used in a build, selects
PyO3 **0.22.6**.

A **security advisory** is a public report of a known security defect in a
library. Two advisories apply to PyO3 0.22.6:

| Advisory | The defect | Fixed in |
|---|---|---|
| [RUSTSEC-2025-0020](https://rustsec.org/advisories/RUSTSEC-2025-0020.html) | `PyString::from_object` can make Python read past the end of a piece of text and copy unrelated memory into an error message | 0.24.1 |
| [RUSTSEC-2026-0177](https://rustsec.org/advisories/RUSTSEC-2026-0177.html) | `PyCFunction::new_closure` turns Rust code into a Python function without checking that the code is safe to run on several threads at once | 0.29.0 |

**Does this affect customers today?** The SDK uses an affected version of
PyO3. We found no direct calls to either function in the Rust binding code
we checked. That does not rule out indirect calls through dependencies.

**Planned upgrade:** PyO3 **0.30.1** together with
**`pyo3-async-runtimes` 0.30.0**, the library that lets Python wait for work
that runs in Rust. 0.30.1 fixes both advisories, and RustSec lists no
advisories for either version (checked November 29, 2026).
`pyo3-async-runtimes` 0.30.0 works with any PyO3 0.30 release, so the two
version numbers do not need to match.

The upgrade also requires changes to the Rust binding because PyO3 changed
its API between 0.22 and 0.30. Before the first full (non-preview) release:

- `Cargo.toml` and `Cargo.lock` select the new versions, and our Rust code
  is updated to match.
- The Rust and Python tests pass, including sync and async calls, sign-in
  with a token credential, cancelling a request, and Python errors reaching
  the customer app unchanged.
- Wheels build and pass their tests on all five platforms.

Upgrading fixes these two advisories. It does not prove that every other
library is free of defects, so check for new advisories again when doing the
upgrade.

<a id="the-wheel-has-no-third-party-license-notices"></a>

### Confirm that required third-party license notices ship with the wheel

Alpha Bank receives our compiled extension, and it contains code from about
270 other open-source libraries. Each library has its own license. Alpha
Bank's compliance team may ask two questions:

| Question | What answers it |
|---|---|
| Which libraries, and which versions, are inside? | A **software bill of materials**, or **SBOM**: a list of every library and version in the package |
| What do their licenses require us to pass on? | **License notices**: each library's copyright line and license text |

Many licenses say that anyone who passes the library on must include its
copyright line and license text. For example, the MIT license, which most of
these libraries offer, says: "The above copyright notice and this permission
notice shall be included in all copies or substantial portions of the
Software."

**What the wheel contains today.** We opened a Windows wheel built with the
pinned Maturin version, 1.15.0:

| File in the wheel | What it gives Alpha Bank |
|---|---|
| `azure_cosmos-<version>.dist-info/licenses/LICENSE` | Our own MIT license |
| `azure_cosmos-<version>.dist-info/sboms/azure_cosmos_rust.cyclonedx.json` | An SBOM of 271 Rust libraries, each with its license name. Maturin adds it automatically |

So the wheel already tells Alpha Bank which libraries and versions are
inside. It does not include their copyright lines or license texts. Every
library comes with its license file, but only in its source code. For
example, the `tokio` library's source includes a `LICENSE` file with its
copyright line and MIT license text. When Cargo compiles `tokio` into our
extension, only the compiled code goes in, and the `LICENSE` file stays
behind. The SBOM records only the license name, `MIT`.

**What the Rust SDK does.** Its main libraries are published as source code.
When a customer's Cargo downloads them, it also downloads each library they
use, with that library's `LICENSE` file, so no separate notices are needed.
The Rust SDK also runs a tool called `cargo-deny` on every change. It fails
the build if any library uses a license that is not on Microsoft's approved
list. Our build has no such check. A one-time comparison of our SBOM against
the same list found that all 271 libraries offer an approved license.

The Cosmos native driver is published compiled, like our wheel. Its release
contains the libraries, a C header, checksums and an SBOM, but no license
notices. So it has the same open question.

**Follow-up, deferred for now:**

- The SDK team works with Microsoft's legal and compliance team to decide
  which notices the wheel must include. Then we add them to the build and
  check the wheels for all five platforms.
- Add the same `cargo-deny` license check to our build, so a library with an
  unapproved license fails the build.

This item stays open until both are done.

<a id="central-changes-still-required"></a>
### Changes Central must make

The Cosmos pipeline passes package settings to the shared build and release
steps. Those steps still need the following changes:

| Item | Who changes what | Done when |
|---|---|---|
| Keep Microsoft Rust when official jobs rebuild the source archive | This branch adds a step to Central's `install-msrust-toolchain.yml` that sets `RUSTUP_TOOLCHAIN`. See [section 17](#the-internal-compiler-choice-is-a-release-decision-not-a-customer-prerequisite) | Central accepts the step, and the test jobs' logs show the `-ms-` compiler when they rebuild the archive |
| Record the Python commit in Linux wheels | Central adds one setting to the list of settings passed into the Linux container | Each final Linux wheel reports the right commit |
| Limit who can read the Rust installer token | Central changes when the token is set | Only the installer can read the token |

**Record the Python commit in Linux wheels.**
Each wheel records which commit of this repository it was built from. Support
reads it from `_rust.__python_commit__`. The build reads the commit from
`BUILD_SOURCEVERSION`, a setting Azure Pipelines provides.

Linux wheels are built inside a container, which sees only the settings on a
list (see [section 12](#which-settings-reach-the-linux-build-container)).
`BUILD_SOURCEVERSION` is not on that list, so Linux wheels record `unknown`.
Windows and macOS wheels are not affected.

Central must add `BUILD_SOURCEVERSION` to the list in
`eng\pipelines\templates\steps\build-package-artifacts.yml`. Our code
already reads it.

To close this item, our team installs each final Linux wheel and checks that
`_rust.__python_commit__` matches the commit the pipeline built. A missing
value, `unknown`, or a different commit fails the check.

**Limit who can read the Rust installer token.**
The token is the pipeline's own login, and every program in the build can
read it (see [section 12](#the-pipelines-login-stays-visible-for-the-whole-build)).
Only the step that installs the Rust compiler needs it.

Central should make two separate changes:

- Set the token only for the install step, so later programs, such as
  Cargo and each crate's `build.rs`, cannot read it.
- Check whether the token can be limited to reading the Rust feed.

The first change controls which programs can read the token. The second
controls what the token can do if a program reads it. Each protects
against a different risk, so we need both.

To close this item, Central shows that the install still works and that
later programs cannot see `MSRUSTUP_ACCESS_TOKEN`. The check must test only
whether the token is there and must not print its value. Record the
approved permissions separately.

### Prove that the final wheels install and run

Our team owns this item. Passing tests from source and a correct pipeline
setup do not prove that the published wheel files work. Before release, the
release record must list each final wheel file and show that it installs and
passes tests on each supported platform and Python version.
