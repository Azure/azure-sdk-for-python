# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Tests for copying the QueryPlanInterop library into the wheel during a build
(no network, no real wheel build).

QueryPlanInterop is a separate compiled library that lets the SDK work out a
cross-partition query's plan on the customer's machine. It is built elsewhere, so a
wheel build copies it into ``azure/cosmos/.libs`` just before packaging and removes
it again afterwards.

That copy step writes into the source folder. A build that crashes partway, or two
builds running at the same time on one machine, could leave files behind that end up
in the next wheel, or delete files that the build did not create. Neither mistake is
visible until a customer installs the wheel.

The package builder guards against this with a lock that only one build can hold at
a time, and a manifest that records exactly which files the build created, so
cleanup never touches anything else. These tests run that code directly with fake
files in a temporary folder.

The last tests check that every finished wheel and source archive contains the
license file.
"""
# pylint: disable=protected-access

import base64
import csv
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import threading
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

# The SDK package builder lives in the checkout, not in the installed SDK wheel.
_BACKEND_PATH = Path(__file__).resolve().parents[2] / "azure_cosmos_package_builder.py"


def _load_build_backend(path):
    spec = importlib.util.spec_from_file_location("azure_cosmos_package_builder", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load build backend from {path}")
    backend = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(backend)
    assert Path(backend.__file__).resolve() == path
    return backend


@pytest.fixture(scope="module", name="build_backend")
def _checkout_backend():
    """Load the backend only for packaging tests, after pytest applies marker filters."""
    return _load_build_backend(_BACKEND_PATH)


@pytest.mark.parametrize(
    "module_names",
    [
        ("test_query_plan_packaging_unit.py",),
        ("test_build_configuration_unit.py",),
        ("test_query_plan_packaging_unit.py", "test_build_configuration_unit.py"),
        ("test_build_configuration_unit.py", "test_query_plan_packaging_unit.py"),
    ],
    ids=["query-plan-only", "configuration-only", "query-plan-first", "configuration-first"],
)
def test_build_helpers_import_without_retaining_checkout_path(tmp_path, module_names):
    """Each build test file can be loaded first, on its own or together with the other,
    without relying on PYTHONPATH.

    The check runs in a fresh Python process, so a helper module already loaded by
    this test run cannot hide an import error. Loading a test file must not leave
    the checkout folder on ``sys.path`` or require the build backend's dependencies.
    """
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            """
import runpy
import sys
from pathlib import Path

original_path = list(sys.path)
sys.modules["maturin"] = None
sys.modules["tomli"] = None
assert "azure_cosmos_package_builder" not in sys.modules
for argument in sys.argv[1:]:
    test_path = Path(argument)
    runpy.run_path(str(test_path))
    assert sys.path == original_path
    assert "azure_cosmos_package_builder" not in sys.modules
""",
            *(str(Path(__file__).resolve().with_name(name)) for name in module_names),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def _configure_test_paths(build_backend, monkeypatch, tmp_path):
    """Create a temporary QueryPlanInterop source folder and package folder, and point
    the package builder at them.
    """
    package_directory = tmp_path / "package"
    package_directory.mkdir()
    libs_directory = package_directory / ".libs"
    lock_file = package_directory / ".queryplaninterop-wheel.lock"
    manifest_file = package_directory / ".queryplaninterop-staging.json"
    manifest_temp_file = package_directory / ".queryplaninterop-staging.json.tmp"
    source_directory = tmp_path / "source"
    source_directory.mkdir()
    (source_directory / "Cosmos.QueryPlanInterop.dll").write_bytes(b"primary")
    (source_directory / "dependency.dll").write_bytes(b"dependency")
    (source_directory / "ignored.txt").write_text("ignored", encoding="utf-8")
    monkeypatch.setattr(
        build_backend, "_PACKAGE_LIBS_DIRECTORY", libs_directory
    )
    monkeypatch.setattr(build_backend, "_STAGING_LOCK_FILE", lock_file)
    monkeypatch.setenv("CARGO_TARGET_DIR", str(tmp_path / "target"))
    monkeypatch.setattr(build_backend, "_STAGING_MANIFEST_FILE", manifest_file)
    monkeypatch.setattr(
        build_backend, "_STAGING_MANIFEST_TEMP_FILE", manifest_temp_file
    )
    monkeypatch.setenv(
        "AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR", str(source_directory)
    )
    return libs_directory, lock_file, manifest_file


def test_rust_build_accepts_empty_query_plan_source(build_backend, monkeypatch, tmp_path):
    """An empty library folder setting means "build without the library".

    The package builder and the Rust build script both read this setting. If only one
    treats empty as not set, the build stops with a misleading error.
    """
    _configure_test_paths(build_backend, monkeypatch, tmp_path)
    crate = _BACKEND_PATH.parent / "azure_cosmos_rust"
    executable = tmp_path / ("build-script.exe" if os.name == "nt" else "build-script")
    subprocess.run(
        [os.environ.get("RUSTC", "rustc"), "--edition=2021", "build.rs", "-o", str(executable)],
        cwd=crate,
        check=True,
        timeout=60,
    )
    monkeypatch.setenv("CARGO_MANIFEST_DIR", str(crate))
    monkeypatch.setenv(build_backend._SOURCE_DIRECTORY_ENV, "")
    monkeypatch.delenv(build_backend._STAGED_FILES_ENV, raising=False)
    with build_backend._staged_query_plan_interop() as libraries:
        assert not libraries
        subprocess.run([str(executable)], env=os.environ.copy(), check=True, timeout=30)


def test_query_plan_files_are_staged_and_cleaned(build_backend, monkeypatch, tmp_path):
    """The build copies only library files and removes them afterwards.

    The source folder can hold other files next to the libraries. Copying those
    would put unrelated files inside every wheel, so only library files (here,
    ``.dll`` files) are copied. The lock file is left behind on purpose; the lock
    itself is released when the build finishes.
    """
    libs_directory, lock_file, manifest_file = _configure_test_paths(
        build_backend, monkeypatch, tmp_path
    )

    with build_backend._staged_query_plan_interop():
        assert (libs_directory / "Cosmos.QueryPlanInterop.dll").is_file()
        assert (libs_directory / "dependency.dll").is_file()
        assert not (libs_directory / "ignored.txt").exists()
        assert manifest_file.is_file()
        assert lock_file.is_file()
        # The extension's build script reads this list, so it must name exactly the copied files.
        assert os.environ["AZURE_COSMOS_QUERYPLANINTEROP_STAGED_FILES"].split("\n") == [
            "Cosmos.QueryPlanInterop.dll",
            "dependency.dll",
        ]

    assert not libs_directory.exists()
    assert not manifest_file.exists()
    assert lock_file.exists()
    assert "AZURE_COSMOS_QUERYPLANINTEROP_STAGED_FILES" not in os.environ


@pytest.mark.parametrize("relative", [True, False])
def test_build_reads_copies_even_if_source_changes(build_backend, monkeypatch, tmp_path, relative):
    libs_directory, _, _ = _configure_test_paths(build_backend, monkeypatch, tmp_path)
    monkeypatch.chdir(tmp_path)
    source = "source" if relative else str(tmp_path / "source")
    monkeypatch.setenv(build_backend._SOURCE_DIRECTORY_ENV, source)
    with build_backend._staged_query_plan_interop():
        (tmp_path / "source" / "dependency.dll").write_bytes(b"replacement")
        monkeypatch.chdir(tmp_path / "package")
        directory = Path(os.environ[build_backend._SOURCE_DIRECTORY_ENV])
        assert directory == libs_directory.resolve()
        assert (directory / "dependency.dll").read_bytes() == b"dependency"
    assert os.environ[build_backend._SOURCE_DIRECTORY_ENV] == source


def test_preexisting_package_files_are_preserved(build_backend, monkeypatch, tmp_path):
    """If ``.libs`` already contains a file, staging fails without deleting it.

    The build cannot tell whether that file was left by an earlier build or was put
    there by a developer. Packaging it could ship a stray file to customers, and
    deleting it could destroy someone's work, so the build stops with an error.
    """
    libs_directory, lock_file, _ = _configure_test_paths(build_backend, monkeypatch, tmp_path)
    libs_directory.mkdir()
    unrelated_file = libs_directory / "unrelated.dll"
    unrelated_file.write_bytes(b"keep")

    with pytest.raises(RuntimeError, match="must be an empty directory"):
        with build_backend._staged_query_plan_interop():
            pass

    assert unrelated_file.read_bytes() == b"keep"
    assert lock_file.exists()


def test_stale_lock_file_does_not_block_staging(build_backend, monkeypatch, tmp_path):
    """A lock file left behind by an earlier build does not block a later build.

    The lock is held by the operating system, not by the file existing, so a build
    that is killed releases the lock automatically. If an existing lock file counted
    as "a build is running", the machine would stay blocked until someone deleted
    the file by hand. The file's contents are not changed.
    """
    libs_directory, lock_file, _ = _configure_test_paths(build_backend, monkeypatch, tmp_path)
    lock_file.write_text("another process", encoding="ascii")

    with build_backend._staged_query_plan_interop():
        assert (libs_directory / "Cosmos.QueryPlanInterop.dll").is_file()

    assert lock_file.read_text(encoding="ascii") == "another process"


def test_staging_lock_serializes_parallel_builds(build_backend, monkeypatch, tmp_path):
    """A second build waits until the first build releases the lock.

    Two builds in the same checkout copy into the same folder. Without the lock, one
    build's cleanup could delete the files that another build was about to package,
    producing a wheel without QueryPlanInterop and with no error.
    """
    _, lock_file, _ = _configure_test_paths(build_backend, monkeypatch, tmp_path)
    first_acquired = threading.Event()
    release_first = threading.Event()
    second_acquired = threading.Event()

    def hold_first_lock():
        with build_backend._staging_lock():
            first_acquired.set()
            assert release_first.wait(timeout=5)

    def wait_for_second_lock():
        assert first_acquired.wait(timeout=5)
        with build_backend._staging_lock():
            second_acquired.set()

    first_thread = threading.Thread(target=hold_first_lock)
    second_thread = threading.Thread(target=wait_for_second_lock)
    first_thread.start()
    assert first_acquired.wait(timeout=5)
    second_thread.start()
    assert not second_acquired.wait(timeout=0.2)

    release_first.set()
    first_thread.join(timeout=5)
    second_thread.join(timeout=5)

    assert not first_thread.is_alive()
    assert not second_thread.is_alive()
    assert second_acquired.is_set()
    assert lock_file.exists()


def test_builds_with_separate_temp_folders_share_lock_and_recovery(tmp_path, monkeypatch):
    shutil.copyfile(_BACKEND_PATH, tmp_path / _BACKEND_PATH.name)
    source = tmp_path / "source"
    source.mkdir()
    library = "Cosmos.QueryPlanInterop.dll"
    (source / library).write_bytes(b"primary")
    staged = tmp_path / "azure" / "cosmos" / ".libs" / library
    monkeypatch.setenv("AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR", str(source))

    def run_build(folder, script):
        temp = tmp_path / folder
        temp.mkdir(exist_ok=True)
        env = dict(os.environ, TMPDIR=str(temp), TMP=str(temp), TEMP=str(temp))
        env.pop("AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR")
        subprocess.run(
            [sys.executable, "-c", "import azure_cosmos_package_builder as backend\n" + script],
            cwd=tmp_path,
            env=env,
            check=True,
            timeout=30,
        )

    backend = _load_build_backend(tmp_path / _BACKEND_PATH.name)
    with backend._staged_query_plan_interop():
        run_build("plain", """
backend._STAGING_LOCK_TIMEOUT_SECONDS = 0
try:
    with backend._staged_query_plan_interop():
        raise AssertionError("plain build entered while another build held the lock")
except RuntimeError as error:
    assert "timed out waiting" in str(error), error
""")
        assert staged.is_file()

    run_build("optional", """
import os
os.environ[backend._SOURCE_DIRECTORY_ENV] = "source"
with backend._staged_query_plan_interop():
    os._exit(0)  # Simulate a build that stops before cleanup.
""")
    assert staged.is_file()
    run_build("plain", """
with backend._staged_query_plan_interop() as libraries:
    assert not libraries
""")
    assert not staged.exists()


def test_build_without_library_waits_for_a_staging_build(build_backend, monkeypatch, tmp_path):
    """A wheel build that copies no QueryPlanInterop files still waits for the lock.

    The wheel packages whatever is in ``.libs``. If a build without the library did
    not wait, it could package files that another build had just copied in.
    """
    _configure_test_paths(build_backend, monkeypatch, tmp_path)
    monkeypatch.delenv("AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR")
    first_acquired = threading.Event()
    release_first = threading.Event()
    second_entered = threading.Event()

    def hold_lock():
        with build_backend._staging_lock():
            first_acquired.set()
            assert release_first.wait(timeout=5)

    def build_without_library():
        with build_backend._staged_query_plan_interop():
            second_entered.set()

    first_thread = threading.Thread(target=hold_lock)
    second_thread = threading.Thread(target=build_without_library)
    first_thread.start()
    assert first_acquired.wait(timeout=5)
    second_thread.start()
    assert not second_entered.wait(timeout=0.2)

    release_first.set()
    first_thread.join(timeout=5)
    second_thread.join(timeout=5)

    assert not first_thread.is_alive()
    assert not second_thread.is_alive()
    assert second_entered.is_set()


def test_build_without_library_cleans_crashed_build_and_refuses_other_files(build_backend, monkeypatch, tmp_path):
    """A wheel build that copies no QueryPlanInterop files never packages leftovers.

    Files listed by a crashed build's record are removed first. Any other file in
    ``.libs`` stops the build and is kept, as in a build that copies the library.
    """
    libs_directory, _, manifest_file = _configure_test_paths(build_backend, monkeypatch, tmp_path)
    monkeypatch.delenv("AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR")
    libs_directory.mkdir()
    abandoned_file = libs_directory / "Cosmos.QueryPlanInterop.dll"
    abandoned_file.write_bytes(b"abandoned")
    manifest_file.write_text(
        json.dumps({"created_directory": True, "files": [abandoned_file.name]}),
        encoding="utf-8",
    )

    with build_backend._staged_query_plan_interop():
        assert not libs_directory.exists()
    assert not manifest_file.exists()

    libs_directory.mkdir()
    unrelated_file = libs_directory / "unrelated.dll"
    unrelated_file.write_bytes(b"keep")
    with pytest.raises(RuntimeError, match="must be empty when"):
        with build_backend._staged_query_plan_interop():
            pass
    assert unrelated_file.read_bytes() == b"keep"


def test_failed_copy_removes_partly_copied_files(build_backend, monkeypatch, tmp_path):
    """A failed copy removes the partly copied file and reports the copy error.

    A partly copied library has the right name but will not load, so a wheel that
    contained it would look complete. The partly copied file, the ``.libs`` folder,
    and the manifest are all removed, and the copy error reaches the caller. The lock
    file is left behind on purpose, as in a successful build.
    """
    libs_directory, lock_file, manifest_file = _configure_test_paths(build_backend, monkeypatch, tmp_path)

    def fail_after_partial_copy(_source, destination):
        destination.write_bytes(b"partial")
        raise OSError("copy failed")

    monkeypatch.setattr(build_backend.shutil, "copy2", fail_after_partial_copy)

    with pytest.raises(OSError, match="copy failed"):
        with build_backend._staged_query_plan_interop():
            pass

    assert not libs_directory.exists()
    assert not manifest_file.exists()
    assert lock_file.exists()


def test_abandoned_staging_is_recovered_without_deleting_unrelated_files(
    build_backend, monkeypatch, tmp_path
):
    """After a build crashes, the next build removes only the files that the crashed
    build created.

    A build that is killed cannot clean up after itself. So before copying, each
    build writes the names of the files it will create to a manifest. The next build
    reads that manifest and removes exactly those files, so a file left by the
    crashed build cannot end up in a released wheel.
    """
    libs_directory, _, manifest_file = _configure_test_paths(build_backend, monkeypatch, tmp_path)
    libs_directory.mkdir()
    abandoned_file = libs_directory / "old-dependency.dll"
    abandoned_file.write_bytes(b"abandoned")
    manifest_file.write_text(
        json.dumps(
            {
                "created_directory": True,
                "files": [abandoned_file.name],
            }
        ),
        encoding="utf-8",
    )

    with build_backend._staged_query_plan_interop():
        assert not abandoned_file.exists()
        assert (libs_directory / "Cosmos.QueryPlanInterop.dll").is_file()

    assert not libs_directory.exists()


def test_abandoned_staging_preserves_unowned_files(build_backend, monkeypatch, tmp_path):
    """If the folder holds a file that is not in the crashed build's manifest, the next
    build fails instead of deleting it.

    Cleanup may remove only the files that the crashed build listed. Any other file
    belongs to someone else, and a build must not delete files from a developer's
    checkout.
    """
    libs_directory, _, manifest_file = _configure_test_paths(build_backend, monkeypatch, tmp_path)
    libs_directory.mkdir()
    owned_file = libs_directory / "old-dependency.dll"
    owned_file.write_bytes(b"abandoned")
    unowned_file = libs_directory / "unrelated.dll"
    unowned_file.write_bytes(b"keep")
    manifest_file.write_text(
        json.dumps(
            {
                "created_directory": True,
                "files": [owned_file.name],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(RuntimeError, match="files not owned"):
        with build_backend._staged_query_plan_interop():
            pass

    assert unowned_file.read_bytes() == b"keep"


def test_editable_build_skips_query_plan_staging(build_backend, monkeypatch, tmp_path):
    """Editable installs (``pip install -e``) do not copy QueryPlanInterop files.

    There is no wheel to publish, so the builder hides the QueryPlanInterop
    source-folder setting while the editable build runs, and restores it afterwards.
    Otherwise every local install would fail, because the extension's build script
    requires the files to be staged whenever that setting is present.
    """
    source_directory = tmp_path / "source"
    monkeypatch.setenv(
        "AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR", str(source_directory)
    )

    def fake_build_editable(*_args, **_kwargs):
        assert "AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR" not in os.environ
        return "editable.whl"

    monkeypatch.setattr(build_backend.maturin, "build_editable", fake_build_editable)

    assert build_backend.build_editable(str(tmp_path)) == "editable.whl"
    assert os.environ["AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR"] == str(
        source_directory
    )


def _pe(machine):
    return b"MZ" + bytes(58) + (64).to_bytes(4, "little") + b"PE\0\0" + machine.to_bytes(2, "little")


def _elf(machine):
    return b"\x7fELF\x02\x01" + bytes(12) + machine.to_bytes(2, "little")


def _write_wheel_tags(wheel, platform):
    wheel.writestr("azure_cosmos-4.17.2.dist-info/WHEEL", f"Wheel-Version: 1.0\nTag: cp310-abi3-{platform}\n")


@pytest.mark.parametrize(
    "commit, driver, error",
    [
        ("b" * 40, "1.1.1", "expected Python commit"),
        ("a" * 40, "1.1.10", "expected Rust driver"),
        ("a" * 40, "unknown", "expected Rust driver"),
    ],
)
def test_cross_built_wheel_rejects_wrong_revisions(build_backend, monkeypatch, tmp_path, commit, driver, error):
    monkeypatch.setattr(build_backend, "_PYTHON_COMMIT_FILE", tmp_path / "PYTHON_COMMIT")
    monkeypatch.setenv("AZURE_COSMOS_BUILD_PYTHON_COMMIT", "a" * 40)
    binary = _pe(0xAA64) + f"{commit}\0azure_data_cosmos_driver@{driver}".encode()
    with pytest.raises(ValueError, match=error):
        build_backend._check_wheel_revisions(binary, "1 azure_data_cosmos_driver v1.1.1\n")


@pytest.mark.parametrize(
    "platform, host, explicit_target, expected",
    [
        ("linux_x86_64", "x86_64-unknown-linux-musl", None, "x86_64-unknown-linux-musl"),
        ("linux_aarch64", "aarch64-unknown-linux-musl", None, "aarch64-unknown-linux-musl"),
        ("linux_x86_64", "x86_64-unknown-linux-gnu", None, "x86_64-unknown-linux-gnu"),
        ("linux_aarch64", "x86_64-unknown-linux-gnu", "aarch64-unknown-linux-musl", "aarch64-unknown-linux-musl"),
    ],
)
def test_linux_inventory_uses_compiler_target_unless_overridden(
    build_backend, monkeypatch, platform, host, explicit_target, expected
):
    monkeypatch.setenv("RUSTC", "custom-rustc")
    monkeypatch.delenv("CARGO_BUILD_TARGET", raising=False)
    if explicit_target:
        monkeypatch.setenv("CARGO_BUILD_TARGET", explicit_target)

    def check_output(command, **_kwargs):
        if command == ["custom-rustc", "--print", "host-tuple"]:
            assert not explicit_target
            return host + "\n"
        assert command[:2] == ["cargo", "tree"]
        assert command[command.index("--target") + 1] == expected
        return "0 binding v1\n"

    monkeypatch.setattr(build_backend.subprocess, "check_output", check_output)
    target, _ = build_backend._wheel_dependencies(platform, {"maturin.build-args": []})
    assert target == expected


@pytest.mark.parametrize("newline,body_newline", [(b"\n", b"\r\n"), (b"\r\n", b"\n")])
def test_notice_is_a_metadata_header_not_part_of_the_description(build_backend, newline, body_newline):
    headers = newline.join([b"Metadata-Version: 2.4", b"License-File: LICENSE"])
    body = body_newline.join([b"Title", b"", b"Description"])
    result = build_backend._declare_notice(headers + newline * 2 + body)
    assert result == headers + newline + b"License-File: NOTICE" + newline * 2 + body
    assert build_backend._declare_notice(result) == result


@pytest.mark.parametrize(
    "wheel_name, extension_name, target",
    [
        ("azure_cosmos-4.17.2-cp310-abi3-win_amd64.whl", "_rust.pyd", "x86_64-pc-windows-msvc"),
        ("azure_cosmos-4.17.2-cp310-abi3-win_arm64.whl", "_rust.cp310-win_arm64.pyd", "aarch64-pc-windows-msvc"),
        ("azure_cosmos-4.17.2-cp310-abi3-manylinux_2_28_x86_64.whl", "_rust.abi3.so", "x86_64-unknown-linux-gnu"),
        ("azure_cosmos-4.17.2-cp310-abi3-manylinux_2_28_aarch64.whl", "_rust.abi3.so", "aarch64-unknown-linux-gnu"),
        ("azure_cosmos-4.17.2-cp310-abi3-macosx_11_0_arm64.whl", "_rust.abi3.so", "aarch64-apple-darwin"),
    ],
)
def test_final_wheel_contains_compiled_extension(build_backend, monkeypatch, tmp_path, wheel_name, extension_name, target):
    """A wheel build succeeds when the finished wheel contains the compiled extension
    module.

    The extension's file name differs by platform (for example ``_rust.pyd`` on
    Windows and ``_rust.abi3.so`` on Linux and macOS), so the check reads the file
    names inside the wheel instead of using the build machine's naming. The
    QueryPlanInterop files are present while the wheel is built and are removed
    afterwards.
    """
    libs_directory, _, manifest_file = _configure_test_paths(build_backend, monkeypatch, tmp_path)
    config = {"build-args": "--release"}
    monkeypatch.setenv("CIBUILDWHEEL", "1")
    monkeypatch.setenv("AZURE_COSMOS_BUILD_PYTHON_COMMIT", "a" * 40)
    monkeypatch.setattr(build_backend, "_PYTHON_COMMIT_FILE", tmp_path / "PYTHON_COMMIT")
    platform = wheel_name.removesuffix(".whl").rsplit("-", 1)[1]
    if "windows" in target:
        binary = _pe(0xAA64 if target.startswith("aarch64") else 0x8664)
        primary = "Cosmos.QueryPlanInterop.dll"
    elif "linux" in target:
        binary = _elf(183 if target.startswith("aarch64") else 62)
        primary = "libqueryplaninterop.so"
    else:
        binary = b"\xcf\xfa\xed\xfe\x0c\x00\x00\x01"
        primary = "libqueryplaninterop.dylib"
    source = tmp_path / "source"
    (source / "Cosmos.QueryPlanInterop.dll").unlink()
    (source / primary).write_bytes(binary)
    (source / "dependency.dll").write_bytes(binary)
    driver_version = "1.1.2"
    binary += b"a" * 40 + f"\0azure_data_cosmos_driver@{driver_version}".encode()
    metadata = str(tmp_path / "metadata")
    monkeypatch.delenv("CARGO_BUILD_TARGET", raising=False)
    info = "azure_cosmos-4.17.2.dist-info"
    path = f"{info}/sboms/azure_cosmos_rust.cyclonedx.json"
    selected = "windows" if "windows" in target else "unix"
    bom = {
        "metadata": {
            "tools": [],
            "component": {"name": "binding", "version": "1", "bom-ref": "root"},
            "properties": [{"name": "cdx:rustc:sbom:target:all_targets", "value": "true"}],
        },
        "components": [
            {"name": name, "version": "1", "bom-ref": name, "licenses": [{"expression": "MIT"}]}
            for name in ("windows", "unix", "shared", "target-lexicon")
        ],
        "dependencies": [{"ref": "root", "dependsOn": ["windows", "unix", "target-lexicon"]}],
    }
    bom["components"].append({"name": "azure_data_cosmos_driver", "version": driver_version, "bom-ref": "driver"})

    monkeypatch.delenv("RUSTC", raising=False)
    monkeypatch.syspath_prepend(str(_BACKEND_PATH.parent))
    (tmp_path / "libstd-1234567890abcdef.rlib").touch()
    docs = tmp_path / "share" / "doc" / "rust"
    (docs / "licenses").mkdir(parents=True)
    (docs / "COPYRIGHT-library.html").write_text(
        "".join(
            f"<div><b>File/Directory:</b> <code>{path}</code><p><b>Copyright:</b> Example developers</p></div>"
            for path in (
                ".", "library/backtrace", "library/core/src/unicode/unicode_data.rs", "library/std/src/sync/mpmc"
            )
        ),
        encoding="utf-8",
    )
    for license_name in ("Apache-2.0", "Unicode-3.0"):
        (docs / "licenses" / f"{license_name}.txt").write_text(license_name, encoding="utf-8")
    packages = []
    for component in bom["components"]:
        component["licenses"] = [{"expression": "MIT"}]
        folder = tmp_path / component["name"]
        folder.mkdir()
        if component["name"] == "azure_data_cosmos_driver":
            (folder / "src").mkdir()
            (folder / "src" / "lib.rs").write_text(
                "// Copyright (c) Microsoft Corporation. All rights reserved.\n// Licensed under the MIT License.\n",
                encoding="utf-8",
            )
        else:
            (folder / "LICENSE").write_text(f"Copyright 2026 {component['name']}", encoding="utf-8")
        packages.append({"id": component["bom-ref"], "manifest_path": str(folder / "Cargo.toml")})

    def cargo_tree(command, **_kwargs):
        if command[:2] == ["cargo", "metadata"]:
            assert command[command.index("--filter-platform") + 1] == target
            return json.dumps({"packages": packages})
        if command == ["rustc", "-vV"]:
            return "release: 1.97.1\ncommit-hash: example\n"
        assert command[command.index("--target") + 1] == target
        if command[0] == "rustc":
            return f"{tmp_path}\n{tmp_path}\n"
        assert command[command.index("--edges") + 1] == "normal,no-proc-macro"
        assert "native-query-plan" in command
        return (
            f"0 binding v1\n1 {selected} v1\n2 shared v1\n1 shared v1 (*)\n"
            f"1 azure_data_cosmos_driver v{driver_version}\n"
        )

    def fake_build_wheel(wheel_directory, config_settings, metadata_directory):
        args = config_settings["maturin.build-args"]
        assert args[:-1] == [
            "--features", "native-query-plan", "--release", "--out", str(Path(wheel_directory) / "maturin"), "--", "-C"
        ]
        flag = args[-1]
        prefix = {"win32": "link-arg=/MAP:", "darwin": "link-arg=-Wl,-map,"}.get(sys.platform, "link-arg=-Wl,-Map,")
        assert flag.startswith(prefix)
        Path(flag[len(prefix) :]).write_bytes(
            b"Publics by Value\n 0001:00000010 fn 1234 f libstd-1234567890abcdef:std.o"
        )
        assert metadata_directory == metadata
        assert (libs_directory / primary).is_file()
        with ZipFile(Path(wheel_directory) / wheel_name, "w") as wheel:
            _write_wheel_tags(wheel, platform)
            wheel.writestr(f"azure/cosmos/{extension_name}", binary)
            for library in libs_directory.iterdir():
                wheel.write(library, f"azure/cosmos/.libs/{library.name}")
            wheel.writestr("azure/cosmos/_rust.pyi", b"stub")
            _write_license_entries(wheel.writestr, info, "METADATA")
            wheel.writestr(path, json.dumps(bom))
            wheel.writestr(f"{info}/RECORD", f"{path},sha256=old,1\n{info}/METADATA,,\n{info}/RECORD,,\n")
            wheel.writestr(f"{info}/sboms/auditwheel.cdx.json", b"other inventory")
        return wheel_name

    monkeypatch.setattr(build_backend.maturin, "build_wheel", fake_build_wheel)
    monkeypatch.setattr(build_backend.subprocess, "check_output", cargo_tree)
    assert build_backend.build_wheel(str(tmp_path), config, metadata) == wheel_name
    with ZipFile(tmp_path / wheel_name) as wheel:
        data = wheel.read(path)
        result = json.loads(data)
        assert result["components"][:-1] == [
            c for c in bom["components"] if c["name"] in (selected, "shared", "azure_data_cosmos_driver")
        ]
        std = result["components"][-1]
        assert (std["name"], std["version"]) == ("rust-std", "1.97.1")
        assert result["metadata"]["properties"] == [
            {"name": "azure:cosmos:rustc:commit", "value": "example"},
            {"name": "cdx:rustc:sbom:target:triple", "value": target},
        ]
        assert {d["ref"]: set(d["dependsOn"]) for d in result["dependencies"]} == {
            "root": {selected, "shared", "driver", std["bom-ref"]},
            "driver": set(),
            std["bom-ref"]: set(),
            selected: {"shared"},
            "shared": set(),
        }
        assert wheel.read(f"{info}/sboms/auditwheel.cdx.json") == b"other inventory"
        assert wheel.read(f"azure/cosmos/{extension_name}") == binary
        notice = f"{info}/licenses/NOTICE"
        text = wheel.read(notice).decode()
        assert f"Copyright 2026 {selected}" in text
        assert "target-lexicon" not in text
        assert ("unix 1" in text) == (selected == "unix")
        assert ("windows 1" in text) == (selected == "windows")
        assert wheel.read(f"{info}/METADATA").splitlines().count(b"License-File: NOTICE") == 1
        rows = list(csv.reader(io.StringIO(wheel.read(f"{info}/RECORD").decode())))
        for name in (path, notice, f"{info}/METADATA"):
            content = wheel.read(name)
            digest = base64.urlsafe_b64encode(hashlib.sha256(content).digest()).decode().rstrip("=")
            assert [row for row in rows if row[0] == name] == [[name, f"sha256={digest}", str(len(content))]]
    assert not libs_directory.exists()
    assert not manifest_file.exists()


@pytest.mark.parametrize(
    "platform",
    [
        "linux_i686", "linux_armv7l", "manylinux_2_28_ppc64le", "manylinux_2_28_s390x",
        "musllinux_1_2_x86_64", "macosx_11_0_universal2", "macosx_11_0_x86_64", "win32",
    ],
)
def test_source_build_skips_cpu_check_on_unpublished_platforms(build_backend, tmp_path, platform):
    path = tmp_path / f"azure_cosmos-4.17.2-cp310-abi3-{platform}.whl"
    suffix = ".pyd" if platform == "win32" else ".so"
    with ZipFile(path, "w") as wheel:
        _write_wheel_tags(wheel, platform)
        wheel.writestr(f"azure/cosmos/_rust{suffix}", b"unrecognized CPU header")
    build_backend._validate_native_wheel(path)


@pytest.mark.parametrize(
    "platform, tag, extension, binary, message",
    [
        ("win_arm64", "win_amd64", "_rust.pyd", _pe(0x8664), "internal WHEEL tags"),
        ("win_arm64", "win_arm64", "_rust.pyd", _pe(0x8664), "does not match win_arm64"),
        ("win_arm64", "win_arm64", "_rust.so", _pe(0xAA64), "not a Python extension for win_arm64"),
        ("win_arm64", "win_arm64", "_rust.pyd", b"MZ", "does not match win_arm64"),
        ("win_amd64", "win_amd64", "_rust.pyd", _pe(0xAA64), "does not match win_amd64"),
        ("manylinux_2_28_x86_64", "manylinux_2_28_x86_64", "_rust.abi3.so", _elf(183), "does not match manylinux"),
        ("manylinux_2_28_aarch64", "manylinux_2_28_aarch64", "_rust.abi3.so", _elf(62), "does not match manylinux"),
        ("linux_aarch64", "linux_aarch64", "_rust.abi3.so", _elf(62), "does not match linux_aarch64"),
        ("linux_i686", "linux_i686", "_rust.pyd", b"extension", "not a Python extension for linux_i686"),
        ("macosx_11_0_arm64", "macosx_11_0_arm64", "_rust.abi3.so",
         b"\xcf\xfa\xed\xfe\x07\x00\x00\x01", "does not match macosx_11_0_arm64"),
    ],
)
def test_wheel_rejects_mismatched_tags_or_binary(build_backend, tmp_path, platform, tag, extension, binary, message):
    path = tmp_path / f"azure_cosmos-4.17.2-cp310-abi3-{platform}.whl"
    with ZipFile(path, "w") as wheel:
        _write_wheel_tags(wheel, tag)
        wheel.writestr(f"azure/cosmos/{extension}", binary)
    with pytest.raises(RuntimeError, match=message):
        build_backend._validate_native_wheel(path)


@pytest.mark.parametrize(
    "staged, payload, message",
    [
        (True, None, "expected libraries"),
        (False, _pe(0xAA64), "expected libraries"),
        (True, _pe(0x8664), "does not match win_arm64"),
        (True, _pe(0xAA64) + b"changed", "differs from the staged library"),
    ],
)
def test_wheel_checks_packaged_libraries(build_backend, tmp_path, staged, payload, message):
    library = tmp_path / "Cosmos.QueryPlanInterop.dll"
    library.write_bytes(_pe(0xAA64))
    path = tmp_path / "azure_cosmos-4.17.2-cp310-abi3-win_arm64.whl"
    with ZipFile(path, "w") as wheel:
        _write_wheel_tags(wheel, "win_arm64")
        wheel.writestr("azure/cosmos/_rust.pyd", _pe(0xAA64))
        if payload is not None:
            wheel.writestr(f"azure/cosmos/.libs/{library.name}", payload)
    with pytest.raises(RuntimeError, match=message):
        build_backend._validate_native_wheel(path, (library,) if staged else ())


def test_native_sbom_tracks_linked_crates_and_bundled_version(build_backend, monkeypatch, tmp_path):
    """Resolve native versions independently of wrapper versions and the project lockfile."""
    header = tmp_path / "aws-lc" / "include" / "openssl" / "base.h"
    header.parent.mkdir(parents=True)
    header.write_text('#define AWSLC_VERSION_NUMBER_STRING "1.2.3"\n', encoding="utf-8")
    notices = tmp_path / "share" / "doc" / "rust" / "COPYRIGHT-library.html"
    notices.parent.mkdir(parents=True)
    notices.write_text(
        "".join(
            f'<a href="https://crates.io/crates/{name}/1.0.0"></a><b>License:</b> MIT/Apache-2.0</p>'
            for name in ("hashbrown", "unused")
        ),
        encoding="utf-8",
    )
    for name in ("std", "hashbrown", "unused"):
        (tmp_path / f"lib{name}-1234567890abcdef.rlib").touch()
    link_map = tmp_path / "extension.map"
    link_map.write_bytes(
        b"Publics by Value\n 0001:00000010 fn 1234 f libstd-1234567890abcdef:std.o\n"
        b" 0001:00000020 fn 1244 f libhashbrown-1234567890abcdef:hashbrown.o\n"
        b" 0001:00000030 fn 1254 f libunused-0000000000000000:unused.o"
    )

    def output(command, **kwargs):
        if command[0] == "cargo":
            wrapper = {"id": "wrapper", "manifest_path": str(tmp_path / "Cargo.toml"), "license": "ISC AND MIT"}
            return json.dumps({"packages": [wrapper]})
        if "-vV" in command:
            return "release: 1.97.1\ncommit-hash: example\n"
        return f"{tmp_path}\n{tmp_path}\n"

    monkeypatch.setattr(build_backend.subprocess, "check_output", output)
    registry = "registry+https://github.com/rust-lang/crates.io-index#"
    bom = {
        "metadata": {
            "component": {"bom-ref": "root", "name": "binding", "version": "1"},
            "tools": [],
            "properties": [],
        },
        "components": [
            {"name": "aws-lc-sys", "version": "0.1", "bom-ref": "wrapper"},
            {"name": "hashbrown", "version": "2.0.0", "bom-ref": registry + "hashbrown@2.0.0"},
            {
                "name": "shared",
                "version": "1.0.0",
                "bom-ref": registry + "shared@1.0.0",
                "licenses": [{"expression": "MIT"}],
            },
        ],
    }
    tree = "0 binding v1\n1 aws-lc-sys v0.1\n1 hashbrown v2.0.0\n1 shared v1.0.0\n"
    packages = build_backend._cargo_packages("test")
    build_backend._target_sbom(bom, "test", tree, link_map, b"/rust/deps/shared-1.0.0/src", packages)
    result = bom
    edges = {item["ref"]: item["dependsOn"] for item in result["dependencies"]}
    assert edges["wrapper"] == ["pkg:github/aws/aws-lc@v1.2.3"]
    bundled = next(c for c in result["components"] if c["name"] == "AWS-LC")
    assert bundled["licenses"] == [{"expression": "ISC AND MIT"}]
    assert edges["rust-std:test:example"] == [registry + "hashbrown@1.0.0", registry + "shared@1.0.0"]
    assert registry + "hashbrown@2.0.0" in edges["root"]
    assert [c["name"] for c in result["components"]].count("shared") == 1
    assert not any(c["name"] == "unused" for c in result["components"])
    linked = next(c for c in result["components"] if c["bom-ref"] == registry + "hashbrown@1.0.0")
    assert linked["licenses"] == [{"expression": "MIT OR Apache-2.0"}]
    std = next(c for c in result["components"] if c["name"] == "rust-std")
    assert std["licenses"] == [{"expression": "(MIT OR Apache-2.0) AND Unicode-3.0"}]


@pytest.mark.parametrize(
    "notice, expected",
    [
        (None, "The notices file is missing"),
        (b"<html></html>", "report this error to the Azure Cosmos DB Python team"),
        (b"\xff", "Check file permissions"),
        (b'<a href="https://crates.io/crates/hashbrown/1.0.0"></a><b>License:</b> invalid!</p>',
         "Invalid Rust license for hashbrown 1.0.0"),
    ],
)
def test_toolchain_inventory_explains_notice_failures(build_backend, monkeypatch, tmp_path, notice, expected):
    def output(command, **kwargs):
        if "-vV" in command:
            return "release: 1.97.1\ncommit-hash: example\n"
        return f"{tmp_path}\n{tmp_path}\n"

    monkeypatch.setattr(build_backend.subprocess, "check_output", output)
    notices = tmp_path / "share" / "doc" / "rust" / "COPYRIGHT-library.html"
    if notice is not None:
        notices.parent.mkdir(parents=True)
        notices.write_bytes(notice)
    link_map = tmp_path / "extension.map"
    link_map.write_bytes(
        b"Publics by Value\n 0001:00000010 fn 1234 f libstd-1234567890abcdef:std.o\n"
        b" 0001:00000020 fn 1244 f libhashbrown-1234567890abcdef:hashbrown.o\n"
    )
    for name in ("std", "hashbrown"):
        (tmp_path / f"lib{name}-1234567890abcdef.rlib").touch()
    bom = {"metadata": {"component": {"bom-ref": "root"}, "tools": [], "properties": []}, "components": []}
    target = "aarch64-pc-windows-msvc"
    with pytest.raises(ValueError) as caught:
        build_backend._rust_library_inventory(bom, {"root": set()}, target, link_map, b"")
    message = str(caught.value)
    assert expected in message
    assert str(notices) in message and target in message and "1.97.1" in message
    if notice != b"\xff":
        assert "hashbrown" in message
        assert "rustup toolchain install 1.97 --profile minimal" in message


def test_linux_backtrace_crates_missing_from_compiler_notices(build_backend, monkeypatch, tmp_path):
    release = "1.97.1"

    def output(command, **kwargs):
        if "-vV" in command:
            return f"release: {release}\ncommit-hash: example\n"
        return f"{tmp_path}\n{tmp_path}\n"

    monkeypatch.setattr(build_backend.subprocess, "check_output", output)
    link_map = tmp_path / "extension.map"
    crates = ["std", "adler2", "addr2line", "miniz_oxide", "object", "memchr"]
    with link_map.open("w", encoding="utf-8") as stream:
        stream.write("VMA LMA Size Align Out In Symbol\n")
        for name in crates:
            archive = tmp_path / f"lib{name}-1234567890abcdef.rlib"
            archive.touch()
            stream.write(f" 201160 201160 6 16 {archive.name}(a.o):(.text)\n")
    target = "x86_64-unknown-linux-gnu"
    bom = {"metadata": {"component": {"bom-ref": "root"}, "tools": [], "properties": []}, "components": []}
    edges = {"root": set()}
    build_backend._rust_library_inventory(bom, edges, target, link_map, b"/rust/deps/adler2-2.0.1/src")
    linked = [c for c in bom["components"] if c["bom-ref"] in edges[f"rust-std:{target}:example"]]
    assert sorted(c["name"] for c in linked) == sorted(crates[1:])
    assert all(c["licenses"][0]["expression"] for c in linked)
    assert next(c["version"] for c in linked if c["name"] == "memchr") == "2.7.6"

    release = "1.98.0"
    with pytest.raises(ValueError, match="Cannot uniquely resolve linked Rust crate"):
        build_backend._rust_library_inventory(bom, edges, target, link_map, b"")


@pytest.mark.parametrize(
    "content",
    [
        b"Discarded input sections\n .text 0x0 0x12 libdead-1234567890abcdef.rlib(a.o)\n"
        b"Linker script and memory map\nLOAD libdead-1234567890abcdef.rlib\n"
        b" .text 0x1000 0x12 libstd-1234567890abcdef.rlib(a.o)\n"
        b" .debug_info 0x0 0x10 libdead-1234567890abcdef.rlib(a.o)\n",
        b" VMA LMA Size Align Out In Symbol\n 201160 201160 6 16 libstd-1234567890abcdef.rlib(a.o):(.text)\n"
        b" 0 0 38 1 libdead-1234567890abcdef.rlib(a.o):(.debug_info)\n",
        b"# Object files:\n[  1] libstd-1234567890abcdef.rlib(a.o)\n[  2] libdead-1234567890abcdef.rlib(b.o)\n"
        b"# Sections:\n# Symbols:\n0x1000 0x0008 [  1] _std\n# Dead Stripped Symbols:\n<<dead>> 0x0008 [  2] _dead\n",
        b"libdead-1234567890abcdef:dead.o\nPublics by Value\n 0001:00000010 fn 1234 f libstd-1234567890abcdef:std.o\n",
    ],
)
def test_link_map_ignores_discarded_archives(build_backend, tmp_path, content):
    path = tmp_path / "extension.map"
    path.write_bytes(content)
    assert build_backend._linked_archives(path) == {b"libstd-1234567890abcdef"}


def test_link_map_cache_requires_matching_target_extension_and_map(build_backend, monkeypatch, tmp_path):
    monkeypatch.setenv("CARGO_TARGET_DIR", str(tmp_path))
    monkeypatch.setenv("CARGO_BUILD_TARGET", "x86_64-pc-windows-msvc")
    path = build_backend._link_map_path(None)
    path.write_bytes(b"first link")
    cached = build_backend._verified_link_map(path, b"first extension")
    assert build_backend._link_map_path(None) == path
    assert not path.exists()
    assert build_backend._verified_link_map(path, b"first extension") == cached
    monkeypatch.setenv("CARGO_BUILD_TARGET", "aarch64-pc-windows-msvc")
    assert build_backend._link_map_path(None) != path
    monkeypatch.setenv("CARGO_BUILD_TARGET", "x86_64-pc-windows-msvc")
    with pytest.raises(ValueError, match="does not match"):
        build_backend._verified_link_map(path, b"different extension")
    assert build_backend._link_map_path(None) != path
    path.write_bytes(b"second link")
    cached = build_backend._verified_link_map(path, b"second extension")
    cached.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="does not match"):
        build_backend._verified_link_map(path, b"second extension")


@pytest.mark.parametrize(
    "wheel_name, entries",
    [
        ("azure_cosmos-4.17.2-py3-none-any.whl", {"azure/cosmos/_rust.pyi": b"stub"}),
        (
            "azure_cosmos-4.17.2-cp310-abi3-win_amd64.whl",
            {"azure/cosmos/_rust.pyi": b"stub"},
        ),
        ("azure_cosmos-4.17.2-cp310-abi3-win_amd64.whl", {"other/_rust.pyd": b"extension"}),
        ("azure_cosmos-4.17.2-cp310-abi3-win_amd64.whl", {"azure/cosmos/_rust.pyd": b""}),
        (
            "azure_cosmos-4.17.2-cp310-abi3-win_amd64.whl",
            {"azure/cosmos/_rust.pyd": b"extension", "azure/cosmos/_rust.stale.pyd": b"stale"},
        ),
        ("azure_cosmos-4.17.2-py3-none-any.whl", {"azure/cosmos/_rust.pyd": b"extension"}),
    ],
)
def test_final_wheel_rejects_missing_or_invalid_compiled_extension(
    build_backend, monkeypatch, tmp_path, wheel_name, entries
):
    """A wheel build fails unless the finished wheel is platform-specific and contains
    exactly one non-empty compiled extension module in ``azure/cosmos``.

    Rejected cases: a platform-independent wheel (``py3-none-any``) with only the
    type stub, a platform wheel with only the type stub, an extension outside
    ``azure/cosmos``, an empty extension file, two extension files, and a platform-
    independent wheel that contains an extension. The QueryPlanInterop files are
    removed even when the build fails.
    """
    libs_directory, _, manifest_file = _configure_test_paths(build_backend, monkeypatch, tmp_path)

    def fake_build_wheel(wheel_directory, **_kwargs):
        with ZipFile(Path(wheel_directory) / wheel_name, "w") as wheel:
            for name, content in entries.items():
                wheel.writestr(name, content)
        return wheel_name

    monkeypatch.setattr(build_backend.maturin, "build_wheel", fake_build_wheel)
    with pytest.raises(RuntimeError, match="exactly one non-empty compiled module"):
        build_backend.build_wheel(str(tmp_path))
    assert not libs_directory.exists()
    assert not manifest_file.exists()


def _write_license_entries(write, folder, metadata_name, license_file=True, declared=True):
    """Add the metadata file, and optionally the license file, that Maturin writes."""
    write(f"{folder}/{metadata_name}", "Metadata-Version: 2.4\nName: azure-cosmos\n"
          + ("License-File: LICENSE\n" if declared else ""))
    if license_file:
        license_folder = f"{folder}/licenses" if folder.endswith(".dist-info") else folder
        write(f"{license_folder}/LICENSE", "MIT License")


_PUBLIC_TOOLCHAIN = '[toolchain]\nchannel = "1.97"\n'


def _write_sdist(path, toolchain=_PUBLIC_TOOLCHAIN, **license_options):
    def write(name, text):
        data = text.encode("utf-8")
        member = tarfile.TarInfo(name)
        member.size = len(data)
        archive.addfile(member, io.BytesIO(data))

    with tarfile.open(path, "w:gz") as archive:
        write("azure_cosmos-4.17.2/pyproject.toml", "[project]")
        if toolchain is not None:
            write("azure_cosmos-4.17.2/rust-toolchain.toml", toolchain)
        _write_license_entries(write, "azure_cosmos-4.17.2", "PKG-INFO", **license_options)


def _read_sdist(path):
    with tarfile.open(path, "r:gz") as archive:
        return {member.name: archive.extractfile(member).read() for member in archive.getmembers()}


@pytest.mark.parametrize("license_options", [{"license_file": False}, {"declared": False}])
def test_wheel_without_license_file_fails(build_backend, monkeypatch, tmp_path, license_options):
    """A wheel build fails unless the wheel contains LICENSE and its metadata names it.

    A wheel built from a source archive that lacks LICENSE has neither, so the check
    requires the file itself, not only the files the metadata happens to name.
    """
    wheel_name = "azure_cosmos-4.17.2-cp310-abi3-win_amd64.whl"

    def fake_build_wheel(wheel_directory, **_kwargs):
        with ZipFile(Path(wheel_directory) / wheel_name, "w") as wheel:
            _write_wheel_tags(wheel, "win_amd64")
            wheel.writestr("azure/cosmos/_rust.pyd", _pe(0x8664))
            _write_license_entries(wheel.writestr, "azure_cosmos-4.17.2.dist-info", "METADATA", **license_options)
        return wheel_name

    monkeypatch.delenv("AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR", raising=False)
    monkeypatch.setenv("CARGO_TARGET_DIR", str(tmp_path / "target"))
    monkeypatch.setattr(build_backend.maturin, "build_wheel", fake_build_wheel)
    with pytest.raises(RuntimeError, match=f"{wheel_name} must contain LICENSE"):
        build_backend.build_wheel(str(tmp_path))


def test_source_archive_with_license_file_builds(build_backend, monkeypatch, tmp_path):
    """A source archive build succeeds when the archive contains LICENSE and its
    metadata names it."""
    sdist_name = "azure_cosmos-4.17.2.tar.gz"
    monkeypatch.setattr(
        build_backend.maturin, "build_sdist",
        lambda directory, **_kwargs: _write_sdist(Path(directory) / sdist_name) or sdist_name,
    )
    assert build_backend.build_sdist(str(tmp_path)) == sdist_name


@pytest.mark.parametrize("license_options", [{"license_file": False}, {"declared": False}])
def test_source_archive_without_license_file_fails(build_backend, monkeypatch, tmp_path, license_options):
    """A source archive build fails if LICENSE is missing from the archive or from its
    metadata."""
    sdist_name = "azure_cosmos-4.17.2.tar.gz"
    monkeypatch.setattr(
        build_backend.maturin, "build_sdist",
        lambda directory, **_kwargs: _write_sdist(Path(directory) / sdist_name, **license_options) or sdist_name,
    )
    with pytest.raises(RuntimeError, match=f"{sdist_name} must contain LICENSE"):
        build_backend.build_sdist(str(tmp_path))


def test_source_archive_from_official_build_selects_public_toolchain(build_backend, monkeypatch, tmp_path):
    """Official builds copy ms-rust-toolchain.toml over rust-toolchain.toml before
    packaging, so Maturin puts the Microsoft selection in the archive. Customers
    cannot install it (public rustup rejects 'ms-prod-1.97'), so the builder must
    replace it with public Rust of the same version and record the pipeline commit.
    """
    monkeypatch.delenv("AZURE_COSMOS_BUILD_PYTHON_COMMIT", raising=False)
    monkeypatch.setenv("BUILD_SOURCEVERSION", "a" * 40)
    try:
        import tomllib
    except ImportError:
        import tomli as tomllib

    microsoft_text = (_BACKEND_PATH.parent / "ms-rust-toolchain.toml").read_text(encoding="utf-8")
    microsoft = tomllib.loads(microsoft_text)["toolchain"]
    sdist_name = "azure_cosmos-4.17.2.tar.gz"
    monkeypatch.setattr(
        build_backend.maturin, "build_sdist",
        lambda directory, **_kwargs: _write_sdist(Path(directory) / sdist_name, toolchain=microsoft_text) or sdist_name,
    )
    _write_sdist(tmp_path / "expected.tar.gz", toolchain=microsoft_text)
    expected = _read_sdist(tmp_path / "expected.tar.gz")

    assert build_backend.build_sdist(str(tmp_path)) == sdist_name

    actual = _read_sdist(tmp_path / sdist_name)
    assert actual.pop("azure_cosmos-4.17.2/PYTHON_COMMIT") == b"a" * 40
    toolchain_name = "azure_cosmos-4.17.2/rust-toolchain.toml"
    public_text = actual.pop(toolchain_name).decode("utf-8")
    expected.pop(toolchain_name)
    assert tomllib.loads(public_text)["toolchain"] == dict(
        microsoft, channel=microsoft["channel"].removeprefix("ms-prod-")
    )
    assert "Microsoft Rust for official builds" not in public_text
    assert actual == expected
    assert not list(tmp_path.glob("*.tmp"))


@pytest.mark.parametrize("explicit", ["  ", "b" * 40], ids=["blank value uses the pipeline commit", "set value wins"])
def test_source_archive_records_python_commit(build_backend, monkeypatch, tmp_path, explicit):
    """Save the explicit revision when set, otherwise save the pipeline commit."""
    monkeypatch.setenv("AZURE_COSMOS_BUILD_PYTHON_COMMIT", explicit)
    monkeypatch.setenv("BUILD_SOURCEVERSION", "a" * 40)
    sdist_name = "azure_cosmos-4.17.2.tar.gz"
    monkeypatch.setattr(
        build_backend.maturin, "build_sdist",
        lambda directory, **_kwargs: _write_sdist(Path(directory) / sdist_name) or sdist_name,
    )
    build_backend.build_sdist(str(tmp_path))
    actual = _read_sdist(tmp_path / sdist_name)
    assert actual["azure_cosmos-4.17.2/PYTHON_COMMIT"] == (b"b" if explicit.strip() else b"a") * 40
    assert actual["azure_cosmos-4.17.2/rust-toolchain.toml"] == _PUBLIC_TOOLCHAIN.encode()


@pytest.mark.parametrize("pipeline, explicit", [(None, None), ("b" * 40, None), ("b" * 40, "c" * 40)])
def test_repackaging_preserves_original_python_commit(build_backend, monkeypatch, tmp_path, pipeline, explicit):
    marker = tmp_path / "PYTHON_COMMIT"
    marker.write_text("a" * 40 + "\n", encoding="utf-8")
    monkeypatch.setattr(build_backend, "_PYTHON_COMMIT_FILE", marker)
    for name, value in (("BUILD_SOURCEVERSION", pipeline), ("AZURE_COSMOS_BUILD_PYTHON_COMMIT", explicit)):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)

    archive = tmp_path / "azure_cosmos-4.17.2.tar.gz"
    _write_sdist(archive)
    build_backend._prepare_sdist(archive)
    with tarfile.open(archive, "r:gz") as result:
        assert result.getnames().count("azure_cosmos-4.17.2/PYTHON_COMMIT") == 1
        assert result.extractfile("azure_cosmos-4.17.2/PYTHON_COMMIT").read() == b"a" * 40


@pytest.mark.parametrize("revision", ["  \n", "abc\ndef"])
def test_repackaging_rejects_invalid_python_commit(build_backend, monkeypatch, tmp_path, revision):
    marker = tmp_path / "PYTHON_COMMIT"
    marker.write_text(revision, encoding="utf-8")
    monkeypatch.setattr(build_backend, "_PYTHON_COMMIT_FILE", marker)
    monkeypatch.setenv("BUILD_SOURCEVERSION", "b" * 40)
    archive = tmp_path / "azure_cosmos-4.17.2.tar.gz"
    _write_sdist(archive)
    with pytest.raises(RuntimeError, match="must not be blank|must be a single line"):
        build_backend._prepare_sdist(archive)


@pytest.mark.parametrize("revision", ["abc\ndef", "abc\rdef"], ids=["line feed", "carriage return"])
def test_source_archive_rejects_multiline_python_commit(build_backend, monkeypatch, tmp_path, revision):
    """Reject a multiline revision before rewriting the archive."""
    monkeypatch.setenv("AZURE_COSMOS_BUILD_PYTHON_COMMIT", revision)
    archive = tmp_path / "azure_cosmos-4.17.2.tar.gz"
    _write_sdist(archive)
    original = archive.read_bytes()
    with pytest.raises(RuntimeError, match="must be a single line"):
        build_backend._prepare_sdist(archive)
    assert archive.read_bytes() == original


def test_source_archive_with_public_toolchain_is_unchanged(build_backend, monkeypatch, tmp_path):
    """Without a revision or a toolchain change, the archive needs no rewrite."""
    monkeypatch.delenv("AZURE_COSMOS_BUILD_PYTHON_COMMIT", raising=False)
    monkeypatch.delenv("BUILD_SOURCEVERSION", raising=False)
    sdist_name = "azure_cosmos-4.17.2.tar.gz"
    written = {}

    def fake_build_sdist(directory, **_kwargs):
        _write_sdist(Path(directory) / sdist_name)
        written["bytes"] = (Path(directory) / sdist_name).read_bytes()
        return sdist_name

    monkeypatch.setattr(build_backend.maturin, "build_sdist", fake_build_sdist)
    build_backend.build_sdist(str(tmp_path))
    assert (tmp_path / sdist_name).read_bytes() == written["bytes"]


@pytest.mark.parametrize(
    ("toolchain", "message"),
    [
        (None, "must contain exactly one top-level rust-toolchain.toml"),
        ('[toolchain]\nprofile = "minimal"\n', "must have exactly one channel line"),
        ('[toolchain]\nchannel = "ms-dev-1.97"\n', "selects 'ms-dev-1.97'"),
    ],
)
def test_source_archive_without_usable_toolchain_fails(build_backend, monkeypatch, tmp_path, toolchain, message):
    """The build fails rather than publish an archive whose Rust version is missing,
    unclear, or an unknown Microsoft channel the builder cannot map to public Rust."""
    sdist_name = "azure_cosmos-4.17.2.tar.gz"
    monkeypatch.setattr(
        build_backend.maturin, "build_sdist",
        lambda directory, **_kwargs: _write_sdist(Path(directory) / sdist_name, toolchain=toolchain) or sdist_name,
    )
    with pytest.raises(RuntimeError, match=message):
        build_backend.build_sdist(str(tmp_path))


@pytest.mark.parametrize(
    "hook_name",
    ["get_requires_for_build_wheel", "get_requires_for_build_sdist", "get_requires_for_build_editable"],
)
def test_build_without_cargo_requests_compiler_installer(build_backend, monkeypatch, hook_name):
    """On a machine without Cargo, pip must install Maturin's Rust installer before
    building. pip learns this only from these hooks. If the package builder does not
    pass them on, pip installs nothing and the build fails with
    "No module named 'puccinialin'".
    """
    monkeypatch.delenv("MATURIN_NO_INSTALL_RUST", raising=False)
    monkeypatch.setattr(build_backend.maturin.shutil, "which", lambda _name: None)
    # pip runs the hooks from the package folder; Maturin reads pyproject.toml from there.
    monkeypatch.chdir(_BACKEND_PATH.parent)
    assert "puccinialin" in getattr(build_backend, hook_name)()


def test_source_install_shares_temporary_cargo_and_restores_environment(build_backend, monkeypatch, tmp_path):
    """Both build steps need the temporary compiler, even when pip started without Rust."""
    monkeypatch.delenv(build_backend._SOURCE_DIRECTORY_ENV, raising=False)
    monkeypatch.delenv("MATURIN_PEP517_ARGS", raising=False)
    monkeypatch.delenv("MATURIN_NO_INSTALL_RUST", raising=False)
    monkeypatch.delenv("CARGO_HOME", raising=False)
    monkeypatch.setenv("PATH", "original")
    monkeypatch.setattr(build_backend.shutil, "which", lambda name: None)
    installer = SimpleNamespace(setup_rust=lambda: {"PATH": "rust-bin", "CARGO_HOME": "temp-cargo"})
    monkeypatch.setitem(sys.modules, "puccinialin", installer)

    monkeypatch.setenv("CARGO_TARGET_DIR", str(tmp_path / "target"))

    def build(directory, **kwargs):
        assert os.environ["PATH"] == "rust-bin"
        assert "native-query-plan" not in kwargs["config_settings"]["maturin.build-args"]
        with ZipFile(Path(directory) / "test.whl", "w") as wheel:
            wheel.writestr("azure/cosmos/_rust.pyd", b"extension")
        return "test.whl"

    def scope(*args):
        assert os.environ["PATH"] == "rust-bin"
        assert os.environ["CARGO_HOME"] == "temp-cargo"
        raise RuntimeError("SBOM generation failed")

    monkeypatch.setattr(build_backend.maturin, "build_wheel", build)
    monkeypatch.setattr(build_backend, "_validate_native_wheel", lambda path, libraries: None)
    monkeypatch.setattr(build_backend, "_validate_wheel_license", lambda path: None)
    monkeypatch.setattr(build_backend, "_scope_wheel_sbom", scope)
    with pytest.raises(RuntimeError, match="SBOM generation failed"):
        build_backend.build_wheel(str(tmp_path))
    assert not list(tmp_path.rglob("*.whl"))
    assert os.environ["PATH"] == "original"
    assert "CARGO_HOME" not in os.environ
