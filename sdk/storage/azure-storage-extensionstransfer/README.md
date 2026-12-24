# Extension package for Azure Storage Python libraries — Transfer Acceleration

**This package is experimental, is not intended for production use or direct use, and may introduce breaking changes in minor releases.**

This package contains a Rust-based native extension module that could increase performance for synchronous blob upload and download operations by delegating to the `azure_storage_blob` Rust crate. It is designed exclusively for use with `azure-storage-blob` and must be explicitly installed to enable native transfers.

## Important Notes

⚠️ **Experimental, not for production or standalone use**: This package is designed exclusively as an optional dependency for Azure Storage Python SDK libraries. The API surface is subject to change without following semantic versioning conventions—breaking changes may occur between minor versions. Return types, request counts, and error handling may differ from transfers without the extension.

## Installation

Install this package via extras when installing Azure Storage Blob:

```bash
pip install "azure-storage-blob[ext-transfer]"
```

This ensures you get compatible versions of both the SDK and the extensions package.

> ⚠️ Installing `azure-storage-extensionstransfer` directly is not recommended. Use the extras syntax above to ensure compatibility.

### Prerequisites
* Python 3.11 or later is required.
* A Rust toolchain is required to build from source. Pre-built `cp311-abi3` wheels
  are provided for common platforms and tested on CPython 3.11-3.14.
  Free-threaded CPython 3.14 uses separate `cp314-cp314t` wheels.

## What it accelerates

When installed, this package transparently accelerates:
- **Block blob uploads** — Large data uploads use the Rust SDK's managed parallel chunking
- **Block blob downloads** — Downloads keep up to `max_concurrency` ranged requests in flight
  and prefetch completed chunks in the background while Python consumes earlier ones.
  Streaming consumers (`readinto()`) keep memory bounded to roughly two windows of
  `max_concurrency * max_chunk_size` bytes, regardless of blob size. `readall()` copies the
  downloaded chunks directly into a single preallocated `bytes` object as they arrive. All
  requests after the first are locked to the ETag of the first response, so a blob modified
  mid-download fails with a 412 error instead of returning mixed content.

## Supported Authentication
- **TokenCredential** (Azure Identity / Entra ID) — OAuth access tokens
- **SAS URLs** — Pre-signed URLs with embedded SAS tokens

## Disabling native transfers

To use the built-in Python implementation without uninstalling the extension, set the
environment variable `AZURE_STORAGE_DISABLE_NATIVE_TRANSFER=1` before starting a transfer.

## Error handling

### Native error interface

The extension defines `NativeTransferError` in its native module and re-exports it
from `azure.storage.extensions.transfer` when the native binary is available.
Direct extension calls expose this SDK-independent exception for Rust SDK failures.
It has the following attributes:

| Attribute | Type | Description |
| --- | --- | --- |
| `message` | `str` | Normalized service message, or native error context when unavailable. |
| `kind` | `str` | `http`, `connection`, `io`, `incomplete_read`, `data_conversion`, `credential`, or `other`. |
| `status_code` | `int` or `None` | HTTP status, when available. |
| `error_code` | `str` or `None` | Normalized service code, falling back to the original Rust SDK code candidate. Unknown codes are preserved. |
| `request_id` | `str` or `None` | Service request ID, when available. |
| `additional_info` | `dict[str, str]` | Normalized service details, including additional error fields. |
| `normalization_error` | `str` or `None` | Diagnostic describing a failed attempt to normalize an HTTP error. |
| `headers` | `dict[str, str]` | Response headers, including request ID when returned by the service. |
| `body` | `bytes` or `None` | Original response bytes; `None` means the raw response was unavailable. |

### Download behavior

Download errors can occur when starting a download, while consuming later chunks, or from
`readall()`. Incomplete reads raise an error rather than ending iteration successfully. After a
stream fails, subsequent reads re-raise the failure without issuing more requests.
Bytes already yielded or written to a destination are not rolled back. Nonempty
ranged responses must include a valid `Content-Range` total; the response
`Content-Length` alone does not identify the total blob size.

## Extension development

Public CI and local source builds use standard rustup with the compiler pinned
in `rust-toolchain.toml`. Public CI also rebuilds the sdist with that compiler,
outside the checkout. Internal CI uses the channel in `ms-rust-toolchain.toml`; only
internal wheels can be signed and released. Internal contributors can select
that channel locally with msrustup by setting `MSRUSTUP_TOOLCHAIN=ms-prod-1.97`.
See [Microsoft Rust selection](https://github.com/Azure/azure-sdk-for-python/blob/main/doc/dev/packaging.md#microsoft-rust-selection).
Published artifacts remain wheels only; this package does not publish an sdist.

### Package version

`azure/storage/extensions/transfer/_version.py` defines the version used by
`__version__` and the SDK repository tooling. Keep it synchronized with
`[package].version` in `Cargo.toml`, which Maturin uses for distribution metadata.
The installed-wheel smoke test checks that these versions agree.

### Rust source layout

- `src/lib.rs`: Python module registration, PID-owned runtime/transport/cache state, client construction, and transfer defaults.
- `src/credentials.rs`: Python token callback credential and per-process credential cache.
- `src/upload.rs`: Upload bindings, zero-copy Python buffer ownership, and upload response conversion.
- `src/download.rs`: Download bindings, the prefetching download stream, and the `readall` fast path.
- `src/errors.rs`: SDK-independent native error carrier and Rust error conversion.

### Running Rust tests

The automated Rust tests run offline without an Azure account, Azurite, or an
installed extension. They embed Python through PyO3 and use a fake HTTP transport
to exercise transfer requests and responses. A Python 3.11+ installation and the
Rust toolchain are required.

From this package directory, run:

```powershell
cargo test --lib
cargo test --lib credentials
cargo test --lib upload
cargo test --lib download
cargo fmt --all -- --check
```

On Windows, the directory containing the Python DLL must be on `PATH`. If needed,
select the interpreter and expose its DLL directory before running Cargo:

```powershell
$env:PYO3_PYTHON = python -c "import sys; print(sys.executable)"
$pythonHome = python -c "import sys; print(sys.base_prefix)"
$env:PATH = "$pythonHome;$env:PATH"
cargo test --lib
```

### Verifying extension packaging

To also verify extension packaging (requires maturin), run:

```powershell
python -m maturin build --interpreter python
```

Maturin enables the PyO3 extension-module feature through `pyproject.toml`;
ordinary Cargo tests leave it disabled so the embedded interpreter can link.
PyO3's `abi3-py311` feature in `Cargo.toml` limits regular CPython builds to the
stable API available since Python 3.11. cibuildwheel builds one `cp311-abi3` wheel per
platform and architecture, then reuses that wheel for the installed-wheel smoke
tests on CPython 3.12-3.14 rather than rebuilding it.
For free-threaded CPython 3.14, PyO3 and Maturin automatically use the
version-specific ABI instead, and cibuildwheel builds and tests a separate
`cp314-cp314t` wheel.
