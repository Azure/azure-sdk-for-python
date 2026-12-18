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

import importlib.util
import io
import json
import os
import subprocess
import sys
import tarfile
import threading
from pathlib import Path
from zipfile import ZipFile

import pytest

try:
    import tomllib
except ImportError:
    import tomli as tomllib

# The SDK package builder lives in the checkout, not in the installed SDK wheel.
_BACKEND_PATH = Path(__file__).resolve().parents[1] / "azure_cosmos_package_builder.py"
_BACKEND_SPEC = importlib.util.spec_from_file_location("azure_cosmos_package_builder", _BACKEND_PATH)
if _BACKEND_SPEC is None or _BACKEND_SPEC.loader is None:
    raise ImportError(f"Cannot load build backend from {_BACKEND_PATH}")
build_backend = importlib.util.module_from_spec(_BACKEND_SPEC)
_BACKEND_SPEC.loader.exec_module(build_backend)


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
    the checkout folder on ``sys.path``, and the helper modules must be loaded from
    the checkout.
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
from setuptools.errors import SetupError

original_path = list(sys.path)
assert "azure_cosmos_package_builder" not in sys.modules
for argument in sys.argv[1:]:
    test_path = Path(argument)
    namespace = runpy.run_path(str(test_path))
    assert sys.path == original_path
    builder = namespace["build_backend"]
    assert Path(builder.__file__).resolve() == (
        test_path.parents[1] / "azure_cosmos_package_builder.py"
    ).resolve()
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


def _configure_test_paths(monkeypatch, tmp_path):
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
    monkeypatch.setattr(build_backend, "_STAGING_MANIFEST_FILE", manifest_file)
    monkeypatch.setattr(
        build_backend, "_STAGING_MANIFEST_TEMP_FILE", manifest_temp_file
    )
    monkeypatch.setenv(
        "AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR", str(source_directory)
    )
    return libs_directory, lock_file, manifest_file


def test_query_plan_files_are_staged_and_cleaned(monkeypatch, tmp_path):
    """The build copies only library files and removes them afterwards.

    The source folder can hold other files next to the libraries. Copying those
    would put unrelated files inside every wheel, so only library files (here,
    ``.dll`` files) are copied. The lock file is left behind on purpose; the lock
    itself is released when the build finishes.
    """
    libs_directory, lock_file, manifest_file = _configure_test_paths(
        monkeypatch, tmp_path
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


def test_preexisting_package_files_are_preserved(monkeypatch, tmp_path):
    """If ``.libs`` already contains a file, staging fails without deleting it.

    The build cannot tell whether that file was left by an earlier build or was put
    there by a developer. Packaging it could ship a stray file to customers, and
    deleting it could destroy someone's work, so the build stops with an error.
    """
    libs_directory, lock_file, _ = _configure_test_paths(monkeypatch, tmp_path)
    libs_directory.mkdir()
    unrelated_file = libs_directory / "unrelated.dll"
    unrelated_file.write_bytes(b"keep")

    with pytest.raises(RuntimeError, match="must be an empty directory"):
        with build_backend._staged_query_plan_interop():
            pass

    assert unrelated_file.read_bytes() == b"keep"
    assert lock_file.exists()


def test_stale_lock_file_does_not_block_staging(monkeypatch, tmp_path):
    """A lock file left behind by an earlier build does not block a later build.

    The lock is held by the operating system, not by the file existing, so a build
    that is killed releases the lock automatically. If an existing lock file counted
    as "a build is running", the machine would stay blocked until someone deleted
    the file by hand. The file's contents are not changed.
    """
    libs_directory, lock_file, _ = _configure_test_paths(monkeypatch, tmp_path)
    lock_file.write_text("another process", encoding="ascii")

    with build_backend._staged_query_plan_interop():
        assert (libs_directory / "Cosmos.QueryPlanInterop.dll").is_file()

    assert lock_file.read_text(encoding="ascii") == "another process"


def test_staging_lock_serializes_parallel_builds(monkeypatch, tmp_path):
    """A second build waits until the first build releases the lock.

    Two builds in the same checkout copy into the same folder. Without the lock, one
    build's cleanup could delete the files that another build was about to package,
    producing a wheel without QueryPlanInterop and with no error.
    """
    _, lock_file, _ = _configure_test_paths(monkeypatch, tmp_path)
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


def test_build_without_library_waits_for_a_staging_build(monkeypatch, tmp_path):
    """A wheel build that copies no QueryPlanInterop files still waits for the lock.

    The wheel packages whatever is in ``.libs``. If a build without the library did
    not wait, it could package files that another build had just copied in.
    """
    _configure_test_paths(monkeypatch, tmp_path)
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


def test_build_without_library_cleans_crashed_build_and_refuses_other_files(monkeypatch, tmp_path):
    """A wheel build that copies no QueryPlanInterop files never packages leftovers.

    Files listed by a crashed build's record are removed first. Any other file in
    ``.libs`` stops the build and is kept, as in a build that copies the library.
    """
    libs_directory, _, manifest_file = _configure_test_paths(monkeypatch, tmp_path)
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


def test_failed_copy_removes_partly_copied_files(monkeypatch, tmp_path):
    """A failed copy removes the partly copied file and reports the copy error.

    A partly copied library has the right name but will not load, so a wheel that
    contained it would look complete. The partly copied file, the ``.libs`` folder,
    and the manifest are all removed, and the copy error reaches the caller. The lock
    file is left behind on purpose, as in a successful build.
    """
    libs_directory, lock_file, manifest_file = _configure_test_paths(monkeypatch, tmp_path)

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
    monkeypatch, tmp_path
):
    """After a build crashes, the next build removes only the files that the crashed
    build created.

    A build that is killed cannot clean up after itself. So before copying, each
    build writes the names of the files it will create to a manifest. The next build
    reads that manifest and removes exactly those files, so a file left by the
    crashed build cannot end up in a released wheel.
    """
    libs_directory, _, manifest_file = _configure_test_paths(monkeypatch, tmp_path)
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


def test_abandoned_staging_preserves_unowned_files(monkeypatch, tmp_path):
    """If the folder holds a file that is not in the crashed build's manifest, the next
    build fails instead of deleting it.

    Cleanup may remove only the files that the crashed build listed. Any other file
    belongs to someone else, and a build must not delete files from a developer's
    checkout.
    """
    libs_directory, _, manifest_file = _configure_test_paths(monkeypatch, tmp_path)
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


def test_editable_build_skips_query_plan_staging(monkeypatch, tmp_path):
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


@pytest.mark.parametrize(
    "wheel_name, extension_name",
    [
        ("azure_cosmos-4.17.2-cp310-abi3-win_amd64.whl", "_rust.pyd"),
        ("azure_cosmos-4.17.2-cp310-abi3-win_arm64.whl", "_rust.cp310-win_arm64.pyd"),
        ("azure_cosmos-4.17.2-cp310-abi3-manylinux_2_28_x86_64.whl", "_rust.abi3.so"),
        ("azure_cosmos-4.17.2-cp310-abi3-manylinux_2_28_aarch64.whl", "_rust.abi3.so"),
        ("azure_cosmos-4.17.2-cp310-abi3-macosx_11_0_arm64.whl", "_rust.abi3.so"),
    ],
)
def test_final_wheel_contains_compiled_extension(
    monkeypatch, tmp_path, wheel_name, extension_name
):
    """A wheel build succeeds when the finished wheel contains the compiled extension
    module.

    The extension's file name differs by platform (for example ``_rust.pyd`` on
    Windows and ``_rust.abi3.so`` on Linux and macOS), so the check reads the file
    names inside the wheel instead of using the build machine's naming. The
    QueryPlanInterop files are present while the wheel is built and are removed
    afterwards.
    """
    libs_directory, _, manifest_file = _configure_test_paths(monkeypatch, tmp_path)
    config = {"build-args": "--release"}
    metadata = str(tmp_path / "metadata")

    def fake_build_wheel(wheel_directory, config_settings, metadata_directory):
        assert config_settings == config
        assert metadata_directory == metadata
        assert (libs_directory / "Cosmos.QueryPlanInterop.dll").is_file()
        with ZipFile(Path(wheel_directory) / wheel_name, "w") as wheel:
            wheel.writestr(f"azure/cosmos/{extension_name}", b"extension fixture")
            wheel.writestr("azure/cosmos/_rust.pyi", b"stub")
            _write_license_entries(wheel.writestr, "azure_cosmos-4.17.2.dist-info", "METADATA")
        return wheel_name

    monkeypatch.setattr(build_backend.maturin, "build_wheel", fake_build_wheel)
    assert build_backend.build_wheel(str(tmp_path), config, metadata) == wheel_name
    assert not libs_directory.exists()
    assert not manifest_file.exists()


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
    monkeypatch, tmp_path, wheel_name, entries
):
    """A wheel build fails unless the finished wheel is platform-specific and contains
    exactly one non-empty compiled extension module in ``azure/cosmos``.

    Rejected cases: a platform-independent wheel (``py3-none-any``) with only the
    type stub, a platform wheel with only the type stub, an extension outside
    ``azure/cosmos``, an empty extension file, two extension files, and a platform-
    independent wheel that contains an extension. The QueryPlanInterop files are
    removed even when the build fails.
    """
    libs_directory, _, manifest_file = _configure_test_paths(monkeypatch, tmp_path)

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
def test_wheel_without_license_file_fails(monkeypatch, tmp_path, license_options):
    """A wheel build fails unless the wheel contains LICENSE and its metadata names it.

    A wheel built from a source archive that lacks LICENSE has neither, so the check
    requires the file itself, not only the files the metadata happens to name.
    """
    wheel_name = "azure_cosmos-4.17.2-cp310-abi3-win_amd64.whl"

    def fake_build_wheel(wheel_directory, **_kwargs):
        with ZipFile(Path(wheel_directory) / wheel_name, "w") as wheel:
            wheel.writestr("azure/cosmos/_rust.pyd", b"extension")
            _write_license_entries(wheel.writestr, "azure_cosmos-4.17.2.dist-info", "METADATA", **license_options)
        return wheel_name

    monkeypatch.delenv("AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR", raising=False)
    monkeypatch.setattr(build_backend.maturin, "build_wheel", fake_build_wheel)
    with pytest.raises(RuntimeError, match=f"{wheel_name} must contain LICENSE"):
        build_backend.build_wheel(str(tmp_path))


def test_source_archive_with_license_file_builds(monkeypatch, tmp_path):
    """A source archive build succeeds when the archive contains LICENSE and its
    metadata names it."""
    sdist_name = "azure_cosmos-4.17.2.tar.gz"
    monkeypatch.setattr(
        build_backend.maturin, "build_sdist",
        lambda directory, **_kwargs: _write_sdist(Path(directory) / sdist_name) or sdist_name,
    )
    assert build_backend.build_sdist(str(tmp_path)) == sdist_name


@pytest.mark.parametrize("license_options", [{"license_file": False}, {"declared": False}])
def test_source_archive_without_license_file_fails(monkeypatch, tmp_path, license_options):
    """A source archive build fails if LICENSE is missing from the archive or from its
    metadata."""
    sdist_name = "azure_cosmos-4.17.2.tar.gz"
    monkeypatch.setattr(
        build_backend.maturin, "build_sdist",
        lambda directory, **_kwargs: _write_sdist(Path(directory) / sdist_name, **license_options) or sdist_name,
    )
    with pytest.raises(RuntimeError, match=f"{sdist_name} must contain LICENSE"):
        build_backend.build_sdist(str(tmp_path))


def test_source_archive_from_official_build_selects_public_toolchain(monkeypatch, tmp_path):
    """Official builds copy ms-rust-toolchain.toml over rust-toolchain.toml before
    packaging, so Maturin puts the Microsoft selection in the archive. Customers
    cannot install it (public rustup rejects 'ms-prod-1.97'), so the builder must
    replace it with public Rust of the same version and record the pipeline commit.
    """
    monkeypatch.delenv("AZURE_COSMOS_BUILD_PYTHON_COMMIT", raising=False)
    monkeypatch.setenv("BUILD_SOURCEVERSION", "a" * 40)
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
def test_source_archive_records_python_commit(monkeypatch, tmp_path, explicit):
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


@pytest.mark.parametrize("revision", ["abc\ndef", "abc\rdef"], ids=["line feed", "carriage return"])
def test_source_archive_rejects_multiline_python_commit(monkeypatch, tmp_path, revision):
    """Reject a multiline revision before rewriting the archive."""
    monkeypatch.setenv("AZURE_COSMOS_BUILD_PYTHON_COMMIT", revision)
    archive = tmp_path / "azure_cosmos-4.17.2.tar.gz"
    _write_sdist(archive)
    original = archive.read_bytes()
    with pytest.raises(RuntimeError, match="must be a single line"):
        build_backend._prepare_sdist(archive)
    assert archive.read_bytes() == original


def test_source_archive_with_public_toolchain_is_unchanged(monkeypatch, tmp_path):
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
def test_source_archive_without_usable_toolchain_fails(monkeypatch, tmp_path, toolchain, message):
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
def test_build_without_cargo_requests_compiler_installer(monkeypatch, hook_name):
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
