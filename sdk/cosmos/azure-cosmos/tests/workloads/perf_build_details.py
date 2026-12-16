# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Identify the selected Rust driver, source files and loaded compiled extension."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

from harness_sdk_compat import PACKAGE_ROOT, PURE_PYTHON_SDK
from perf_backend_counters import rust_build_kind


DRIVER_PACKAGE = "azure_data_cosmos_driver"


def _locked_driver():
    metadata = json.loads(subprocess.check_output(
        ["cargo", "metadata", "--locked", "--offline", "--format-version", "1"],
        cwd=PACKAGE_ROOT, text=True,
    ))
    drivers = [p for p in metadata["packages"] if p["name"] == DRIVER_PACKAGE]
    if len(drivers) != 1:
        raise ValueError("Expected exactly one resolved Cosmos driver dependency")
    return drivers[0]


def driver_commit():
    if PURE_PYTHON_SDK:
        return "none"
    return _driver_commit_of(_locked_driver())


def extension_driver_commit(rust_module):
    """Return the Rust driver commit the loaded extension was built from.

    Older bindings embed the commit as ``__rust_driver_commit__``. v5 Python bindings
    embed only the crates.io release as ``__driver_version__``
    (``azure_data_cosmos_driver@<version>``), so the commit comes from the locked
    crate when that release matches Cargo.lock. Any other label is returned as is,
    so comparisons with ``driver_commit()`` fail and show the label.
    """
    commit = getattr(rust_module, "__rust_driver_commit__", None)
    if commit:
        return commit
    label = getattr(rust_module, "__driver_version__", None) or "unknown"
    if label == "unknown":
        return label
    driver = _locked_driver()
    if label != f"{DRIVER_PACKAGE}@{driver.get('version')}":
        return label
    return _driver_commit_of(driver)


def _driver_commit_of(driver):
    source = driver.get("source") or ""
    match = re.search(r"#([0-9a-f]{40})$", source)
    if source.startswith("git+") and match:
        return match.group(1)
    if source.startswith(("registry+", "sparse+")):
        # A published crate records the commit it was packaged from.
        vcs_info = Path(driver["manifest_path"]).parent / ".cargo_vcs_info.json"
        commit = json.loads(vcs_info.read_text(encoding="utf-8")).get("git", {}).get("sha1", "")
        if re.fullmatch(r"[0-9a-f]{40}", commit):
            return commit
        raise ValueError("The registry driver does not record its source commit in .cargo_vcs_info.json")
    raise ValueError("Profiling build details require the locked Git or registry driver; local path overrides need their own build record")


def source_digest():
    """Fingerprint SDK/binding/harness sources, including uncommitted changes."""
    files = set()
    for directory, pattern in (
        ("azure/cosmos", "*.py"), ("azure_cosmos_rust/src", "*.rs"),
        ("tests/workloads", "*.py"), ("tests/workloads", "*.sh"),
    ):
        # The unit tests in tests/workloads check these tools but do not affect a measurement.
        files.update(
            path for path in (PACKAGE_ROOT / directory).rglob(pattern)
            if not (directory == "tests/workloads" and path.name.startswith("test_"))
        )
    for name in ("Cargo.toml", "Cargo.lock", "pyproject.toml", "azure_cosmos_rust/Cargo.toml",
                 "azure_cosmos_rust/build.rs", "tests/workloads/profiling_config.env.template"):
        path = PACKAGE_ROOT / name
        if path.is_file():
            files.add(path)
    if not files:
        raise ValueError("No profiling source files found")
    digest = hashlib.sha256()
    for path in sorted(files):
        digest.update(path.relative_to(PACKAGE_ROOT).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def extension_details():
    import azure.cosmos as sdk

    sdk_path = Path(sdk.__file__).resolve()
    if sdk_path != (PACKAGE_ROOT / "azure" / "cosmos" / "__init__.py").resolve():
        raise ValueError(f"Python imports azure.cosmos outside the selected checkout: {sdk_path}")
    if PURE_PYTHON_SDK:
        return {
            "python_sdk_path": str(sdk_path),
            **{name: "none" for name in (
                "rust_extension_path", "rust_extension_sha256", "rust_extension_python_commit",
                "rust_extension_driver_commit", "rust_extension_allocator")},
            "rust_extension_has_operation_counter": "False",
            "rust_extension_build_kind": "none",
        }
    from azure.cosmos import _rust

    path = Path(_rust.__file__).resolve()
    return {
        "python_sdk_path": str(sdk_path),
        "rust_extension_path": str(path),
        "rust_extension_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "rust_extension_python_commit": getattr(_rust, "__python_commit__", "unknown"),
        "rust_extension_driver_commit": extension_driver_commit(_rust),
        "rust_extension_has_operation_counter": str(callable(getattr(_rust, "_debug_operation_count", None))),
        "rust_extension_build_kind": rust_build_kind(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["driver-commit", "extension"])
    args = parser.parse_args()
    print(driver_commit() if args.action == "driver-commit" else json.dumps(extension_details()))
