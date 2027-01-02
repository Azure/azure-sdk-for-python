"""Build backend for the azure-cosmos package.

The build hooks check that each finished wheel and source archive contains the
license file.
A source archive always selects public Rust, even when an official build used
Microsoft Rust to make it.
A wheel can also include QueryPlanInterop for local query planning.

To include the library, set AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR to a
folder that holds it for the target platform. The builder copies the library
files into ``azure/cosmos/.libs``, builds the wheel, then deletes the copies.
The builder does not stage these files for source archives or editable installs.
"""

from __future__ import annotations

import argparse
import base64
import copy
import csv
import errno
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from contextlib import contextmanager
from email.parser import BytesParser
from pathlib import Path, PurePosixPath
from typing import Any, Iterator, Mapping, Optional
from zipfile import ZipFile

import maturin
from packaging.licenses import InvalidLicenseExpression, canonicalize_license_expression
from packaging.tags import parse_tag
from packaging.utils import parse_sdist_filename, parse_wheel_filename

if os.name == "nt":
    import msvcrt
else:
    import fcntl  # pylint: disable=import-error

_SOURCE_DIRECTORY_ENV = "AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR"
# Newline-separated names of the files copied into .libs. build.rs checks
# exactly these, so the rule for which files are native libraries lives only here.
_STAGED_FILES_ENV = "AZURE_COSMOS_QUERYPLANINTEROP_STAGED_FILES"
_PYTHON_COMMIT_FILE = Path(__file__).with_name("PYTHON_COMMIT")
_PACKAGE_LIBS_DIRECTORY = Path(__file__).parent / "azure" / "cosmos" / ".libs"
_PROJECT_LOCK_KEY = hashlib.sha256(
    str(Path(__file__).resolve().parent).casefold().encode("utf-8")
).hexdigest()[:16]
# Builds sharing .libs may have different temporary folders and Cargo targets.
_STAGING_LOCK_FILE = Path(__file__).with_name(".queryplaninterop-wheel.lock")
_STAGING_LOCK_TIMEOUT_SECONDS = 600
_STAGING_MANIFEST_FILE = Path(__file__).with_name(".queryplaninterop-staging.json")
_STAGING_MANIFEST_TEMP_FILE = _STAGING_MANIFEST_FILE.with_suffix(".json.tmp")
_PRIMARY_LIBRARY_NAMES = {
    "Cosmos.QueryPlanInterop.dll",
    "libqueryplaninterop.so",
    "libqueryplaninterop.dylib",
}
_LICENSE_FILE = "LICENSE"
_TOOLCHAIN_FILE = "rust-toolchain.toml"
_MICROSOFT_CHANNEL_PREFIX = "ms-prod-"
_TOOLCHAIN_CHANNEL = re.compile(r'^channel[ \t]*=[ \t]*"([^"]+)"[ \t]*\r?$', re.MULTILINE)
_PUBLIC_TOOLCHAIN_HEADER = (
    "# Public Rust, so anyone can build this source archive with rustup.\n"
    "# The official build used Microsoft Rust of the same version.\n"
)


def _is_native_library(path: Path, primary_library: str) -> bool:
    """Return True if the file is the same kind of library file as the main library.

    The kinds are .dll, .so (including versioned names such as ``.so.1``) and .dylib.

    :param pathlib.Path path: The file to check.
    :param str primary_library: The file name of the main QueryPlanInterop library.
    :returns: True if the file is a library file of the same kind.
    :rtype: bool
    """
    name = path.name
    if primary_library.endswith(".dll"):
        return name.lower().endswith(".dll")
    if primary_library.endswith(".so"):
        return name.endswith(".so") or ".so." in name
    return name.endswith(".dylib")


@contextmanager
def _staging_lock() -> Iterator[None]:
    """Hold the checkout's wheel lock for the duration of the block.

    Only one wheel build at a time can copy files into ``azure/cosmos/.libs``.

    :raises RuntimeError: If another build holds the lock for more than 600 seconds.
    """
    lock_file = _STAGING_LOCK_FILE.open("a+b")
    locked = False
    try:
        if os.name == "nt":
            if os.fstat(lock_file.fileno()).st_size == 0:
                lock_file.seek(0)
                lock_file.write(b"\0")
                lock_file.flush()
        deadline = time.monotonic() + _STAGING_LOCK_TIMEOUT_SECONDS
        while True:
            lock_file.seek(0)
            try:
                if os.name == "nt":
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = True
                break
            except OSError as error:
                if error.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise
                if time.monotonic() >= deadline:
                    raise RuntimeError(
                        "timed out waiting for another QueryPlanInterop wheel build "
                        f"to release {_STAGING_LOCK_FILE}"
                    ) from error
                time.sleep(0.1)
        yield
    finally:
        if locked:
            if os.name == "nt":
                lock_file.seek(0)
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
        lock_file.close()


def _prepare_package_directory() -> bool:
    """Make sure ``azure/cosmos/.libs`` exists and is empty.

    :returns: True if this call created the folder.
    :rtype: bool
    :raises RuntimeError: If the path exists but is not an empty folder.
    """
    if _PACKAGE_LIBS_DIRECTORY.exists():
        if not _PACKAGE_LIBS_DIRECTORY.is_dir() or any(
            _PACKAGE_LIBS_DIRECTORY.iterdir()
        ):
            raise RuntimeError(
                f"{_PACKAGE_LIBS_DIRECTORY} must be an empty directory "
                "before wheel staging"
            )
        return False
    _PACKAGE_LIBS_DIRECTORY.mkdir(parents=True)
    return True


def _recover_stale_staging() -> None:
    """Clean up after an earlier wheel build that stopped before deleting its copies.

    It uses the record that the earlier build left in the package root.

    :raises RuntimeError: If the record is not valid, or ``.libs`` holds other files.
    """
    _STAGING_MANIFEST_TEMP_FILE.unlink(missing_ok=True)
    if not _STAGING_MANIFEST_FILE.is_file():
        return
    try:
        manifest = json.loads(_STAGING_MANIFEST_FILE.read_text(encoding="utf-8"))
        file_names = manifest["files"]
        created_directory = manifest["created_directory"]
        if (
            not isinstance(file_names, list)
            or not isinstance(created_directory, bool)
            or any(
                not isinstance(name, str) or Path(name).name != name
                for name in file_names
            )
        ):
            raise ValueError("invalid staging manifest fields")
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
        raise RuntimeError(
            "cannot safely recover invalid QueryPlanInterop staging manifest "
            f"{_STAGING_MANIFEST_FILE}"
        ) from error

    if _PACKAGE_LIBS_DIRECTORY.is_dir():
        for file_name in file_names:
            (_PACKAGE_LIBS_DIRECTORY / file_name).unlink(missing_ok=True)
        if any(_PACKAGE_LIBS_DIRECTORY.iterdir()):
            raise RuntimeError(
                f"{_PACKAGE_LIBS_DIRECTORY} contains files not owned by the abandoned "
                "QueryPlanInterop build"
            )
        if created_directory:
            _PACKAGE_LIBS_DIRECTORY.rmdir()
    _STAGING_MANIFEST_FILE.unlink()


def _write_staging_manifest(created_directory: bool, file_names: list[str]) -> Path:
    """Record the copied files in the package root.

    A later build uses it to clean up if this build stops early. The record is
    written under a temporary name and then renamed, so it is never half-written.

    :param bool created_directory: True if this build created ``.libs``.
    :param list[str] file_names: The names of the copied files.
    :returns: The path of the record file.
    :rtype: pathlib.Path
    """
    _STAGING_MANIFEST_TEMP_FILE.write_text(
        json.dumps(
            {
                "created_directory": created_directory,
                "files": file_names,
            },
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    os.replace(_STAGING_MANIFEST_TEMP_FILE, _STAGING_MANIFEST_FILE)
    return _STAGING_MANIFEST_FILE


@contextmanager
def _staged_query_plan_interop() -> Iterator[tuple[Path, ...]]:
    """Copy the QueryPlanInterop files into ``.libs`` for the block, then delete them.

    Every wheel build holds the staging lock and cleans up after a crashed build,
    because the wheel packages whatever is in ``.libs``. When
    AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR is not set, nothing is copied and
    ``.libs`` must be empty, so the wheel cannot pick up another build's files.
    While the block runs, AZURE_COSMOS_QUERYPLANINTEROP_STAGED_FILES lists the
    copied file names, and the compile step checks exactly those files.

    :raises RuntimeError: If the folder does not exist, or does not hold exactly
        one main QueryPlanInterop library, or if no folder is set and ``.libs``
        is not empty.
    """
    source_value = os.environ.get(_SOURCE_DIRECTORY_ENV)
    if not source_value:
        with _staging_lock():
            _recover_stale_staging()
            if _PACKAGE_LIBS_DIRECTORY.exists() and (
                not _PACKAGE_LIBS_DIRECTORY.is_dir() or any(_PACKAGE_LIBS_DIRECTORY.iterdir())
            ):
                raise RuntimeError(
                    f"{_PACKAGE_LIBS_DIRECTORY} must be empty when "
                    f"{_SOURCE_DIRECTORY_ENV} is not set"
                )
            yield ()
        return

    source_directory = Path(source_value).resolve()
    if not source_directory.is_dir():
        raise RuntimeError(
            f"{_SOURCE_DIRECTORY_ENV} is not a directory: {source_directory}"
        )
    primary_libraries = [
        name for name in _PRIMARY_LIBRARY_NAMES if (source_directory / name).is_file()
    ]
    if len(primary_libraries) != 1:
        raise RuntimeError(
            f"{_SOURCE_DIRECTORY_ENV} must contain exactly one target-platform "
            f"QueryPlanInterop primary library; found {primary_libraries}"
        )

    primary_library = primary_libraries[0]
    native_files = [
        path
        for path in source_directory.iterdir()
        if path.is_file() and _is_native_library(path, primary_library)
    ]
    with _staging_lock():
        previous_staging_value = os.environ.get(_STAGED_FILES_ENV)
        copied_files = []
        created_directory = False
        manifest_path = None
        try:
            _recover_stale_staging()
            created_directory = _prepare_package_directory()
            manifest_path = _write_staging_manifest(
                created_directory,
                [path.name for path in native_files],
            )
            for source in native_files:
                destination = _PACKAGE_LIBS_DIRECTORY / source.name
                copied_files.append(destination)
                shutil.copy2(source, destination)
            # Cargo runs in the Rust crate, not the folder where Python resolved the source.
            os.environ[_SOURCE_DIRECTORY_ENV] = str(_PACKAGE_LIBS_DIRECTORY.resolve())
            os.environ[_STAGED_FILES_ENV] = "\n".join(sorted(path.name for path in copied_files))
            yield tuple(copied_files)
        finally:
            os.environ[_SOURCE_DIRECTORY_ENV] = source_value
            if previous_staging_value is None:
                os.environ.pop(_STAGED_FILES_ENV, None)
            else:
                os.environ[_STAGED_FILES_ENV] = previous_staging_value
            for copied_file in copied_files:
                copied_file.unlink(missing_ok=True)
            _STAGING_MANIFEST_TEMP_FILE.unlink(missing_ok=True)
            if manifest_path is not None:
                manifest_path.unlink(missing_ok=True)
            if created_directory:
                _PACKAGE_LIBS_DIRECTORY.rmdir()


@contextmanager
def _without_packaging_source() -> Iterator[None]:
    """Unset AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR for the block, then restore it."""
    source_value = os.environ.pop(_SOURCE_DIRECTORY_ENV, None)
    try:
        yield
    finally:
        if source_value is not None:
            os.environ[_SOURCE_DIRECTORY_ENV] = source_value


def _matches_platform(data: bytes, platform: str) -> bool:
    """Check CPU headers only for platforms where we publish wheels."""
    windows_machines = {"win_amd64": 0x8664, "win_arm64": 0xAA64}
    if platform in windows_machines:
        machine = windows_machines[platform]
        offset = int.from_bytes(data[60:64], "little")
        return (
            data.startswith(b"MZ")
            and offset >= 64
            and data[offset : offset + 6] == b"PE\0\0" + machine.to_bytes(2, "little")
        )
    # Maturin can emit a plain Linux tag before the wheel is repaired for manylinux.
    if platform.startswith(("linux_", "manylinux")) and platform.endswith(("_x86_64", "_aarch64")):
        machine = 183 if platform.endswith("_aarch64") else 62
        return data.startswith(b"\x7fELF\x02\x01") and data[18:20] == machine.to_bytes(2, "little")
    if platform.startswith("macosx_") and platform.endswith("_arm64"):
        arm64 = 0x0100000C
        if data.startswith(b"\xcf\xfa\xed\xfe"):
            return int.from_bytes(data[4:8], "little") == arm64
        # A universal Mach-O lists one CPU per 20-byte (fat) or 32-byte (fat64) entry.
        if data.startswith((b"\xca\xfe\xba\xbe", b"\xca\xfe\xba\xbf")):
            size = 20 if data[3] == 0xBE else 32
            count = int.from_bytes(data[4:8], "big")
            end = 8 + count * size
            return end <= len(data) and any(
                int.from_bytes(data[i : i + 4], "big") == arm64 for i in range(8, end, size)
            )
        return False
    return True


def _validate_native_wheel(wheel_path: Path, staged: tuple[Path, ...] = ()) -> None:
    """Check the wheel tags, compiled extension and staged QueryPlanInterop files."""
    with ZipFile(wheel_path) as wheel:
        extensions = [
            member
            for member in wheel.infolist()
            if PurePosixPath(member.filename).parent == PurePosixPath("azure/cosmos")
            and PurePosixPath(member.filename).name.startswith("_rust.")
            and PurePosixPath(member.filename).suffix in {".so", ".pyd"}
        ]
        if wheel_path.name.endswith("-any.whl") or len(extensions) != 1 or not extensions[0].file_size:
            raise RuntimeError(
                f"{wheel_path.name} must be a platform wheel with exactly one non-empty "
                "compiled module (azure/cosmos/_rust*.so or _rust*.pyd). "
                "A .pyi stub file does not count."
            )
        tags = parse_wheel_filename(wheel_path.name)[3]
        metadata = [name for name in wheel.namelist() if name.endswith(".dist-info/WHEEL")]
        if len(metadata) != 1:
            raise RuntimeError(f"{wheel_path.name} must contain exactly one .dist-info/WHEEL file")
        headers = BytesParser().parsebytes(wheel.read(metadata[0]))
        if tags != {tag for value in headers.get_all("Tag", []) for tag in parse_tag(value)}:
            raise RuntimeError(f"{wheel_path.name} does not match its internal WHEEL tags")

        expected = {f"azure/cosmos/.libs/{path.name}": path for path in staged}
        libraries = [n for n in wheel.namelist() if n.startswith("azure/cosmos/.libs/") and not n.endswith("/")]
        if sorted(libraries) != sorted(expected):
            raise RuntimeError(f"{wheel_path.name} expected libraries {sorted(expected)}, found {sorted(libraries)}")
        platforms = {tag.platform for tag in tags}
        for name in [extensions[0].filename, *libraries]:
            data = wheel.read(name)
            for platform in platforms:
                suffix = ".pyd" if platform.startswith("win") else ".so"
                if name == extensions[0].filename and not name.endswith(suffix):
                    raise RuntimeError(f"{name} is not a Python extension for {platform}")
                if not _matches_platform(data, platform):
                    raise RuntimeError(f"{name} in {wheel_path.name} does not match {platform}")
            if name in expected and data != expected[name].read_bytes():
                raise RuntimeError(f"{name} in {wheel_path.name} differs from the staged library")


def _require_license(artifact_name: str, names: list[str], license_path: str, metadata: str) -> None:
    """Require the license file and its ``License-File`` metadata line.

    :param str artifact_name: File name of the wheel or source archive, for the error message.
    :param list[str] names: Paths of the files inside the artifact.
    :param str license_path: Where the license file must be inside the artifact.
    :param str metadata: Text of the artifact's METADATA or PKG-INFO file.
    :raises RuntimeError: If the file or the metadata line is missing.
    """
    if license_path not in names or f"License-File: {_LICENSE_FILE}" not in metadata.splitlines():
        raise RuntimeError(
            f"{artifact_name} must contain {_LICENSE_FILE} and list it as License-File in its metadata. "
            f"Check the [tool.maturin] include list in pyproject.toml."
        )


@contextmanager
def _wheel_toolchain() -> Iterator[None]:
    """Share Maturin's temporary Rust installation with the subsequent Cargo tree command."""
    if os.environ.get("MATURIN_NO_INSTALL_RUST") or shutil.which("cargo"):
        yield
        return

    # Maturin's get_requires_for_build_wheel requests this installer when Cargo is absent.
    from puccinialin import setup_rust

    tools = setup_rust()
    previous = {key: os.environ.get(key) for key in tools}
    try:
        os.environ.update(tools)
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _wheel_dependencies(platform: str, config_settings: Optional[Mapping[str, Any]]) -> tuple[str, str]:
    """Ask stable Cargo for the normal dependency edges of the wheel, not the build host."""
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument("--target")
    parser.add_argument("-F", "--features", action="append", default=[])
    parser.add_argument("--all-features", action="store_true")
    parser.add_argument("--no-default-features", action="store_true")
    options, _ = parser.parse_known_args(maturin.get_maturin_pep517_args(config_settings))
    target = options.target or os.environ.get("CARGO_BUILD_TARGET")
    if not target:
        if platform in ("win_amd64", "win_arm64"):
            target = "aarch64-pc-windows-msvc" if platform == "win_arm64" else "x86_64-pc-windows-msvc"
        elif platform.startswith("macosx_") and platform.endswith("_arm64"):
            target = "aarch64-apple-darwin"
        elif platform.startswith("manylinux") and platform.endswith(("_aarch64", "_x86_64")):
            target = "aarch64-unknown-linux-gnu" if platform.endswith("_aarch64") else "x86_64-unknown-linux-gnu"
        else:
            # A plain Linux tag identifies the CPU but not whether the build uses glibc or musl.
            rustc = os.environ.get("RUSTC", "rustc")
            target = subprocess.check_output([rustc, "--print", "host-tuple"], text=True).strip()

    command = [
        "cargo",
        "tree",
        "--locked",
        "--offline",
        "--target",
        target,
        "--edges",
        "normal,no-proc-macro",
        "--prefix",
        "depth",
        "--format",
        " {p}",
        "--color",
        "never",
    ]
    for feature in ["pyo3/extension-module", *options.features]:
        command.extend(["--features", feature])
    if options.all_features:
        command.append("--all-features")
    if options.no_default_features:
        command.append("--no-default-features")
    return target, subprocess.check_output(command, text=True, encoding="utf-8")


def _link_map_settings(settings: Optional[Mapping[str, Any]], path: Path, output: Path) -> dict[str, Any]:
    """Request a map from the final linker, not from dependency or build-script links."""
    args = list(maturin.get_maturin_pep517_args(settings))
    if "--" not in args:
        args.append("--")
    separator = args.index("--")
    args[separator:separator] = ["--out", str(output)]
    if sys.platform == "win32":
        flag = f"/MAP:{path}"
    elif sys.platform == "darwin":
        flag = f"-Wl,-map,{path}"
    else:
        flag = f"-Wl,-Map,{path}"
    args.extend(["-C", f"link-arg={flag}"])
    return {**(settings or {}), "maturin.build-args": args}


def _link_map_path(settings: Optional[Mapping[str, Any]]) -> Path:
    """Keep the linker flag stable across builds under the project staging lock."""
    args = maturin.get_maturin_pep517_args(settings)
    key = hashlib.sha256(json.dumps([os.getenv("CARGO_BUILD_TARGET"), args]).encode()).hexdigest()[:16]
    cache = Path(os.getenv("CARGO_TARGET_DIR", "target")).resolve() / "wheel-maps" / _PROJECT_LOCK_KEY / key
    cache.mkdir(parents=True, exist_ok=True)
    cached = next(cache.glob("*.cached"), None)
    if cached:
        path = cached.with_suffix("").with_suffix(".map")
        # Never treat an interrupted link as output from this invocation.
        path.unlink(missing_ok=True)
        return path
    # Losing the map must force a relink even when Cargo has a fresh DLL.
    with tempfile.NamedTemporaryFile(dir=cache, suffix=".map") as file:
        return Path(file.name)


def _verified_link_map(path: Path, binary: bytes) -> Path:
    """On a Cargo cache hit require the exact same binary and map as the last link."""
    cached = next(path.parent.glob(f"{path.stem}.*.cached"), None)
    fresh = path.is_file()
    source_path = path if fresh else cached
    if source_path is None:
        raise ValueError("The linker did not produce a wheel link map")
    digest = hashlib.sha256(binary)
    with source_path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    verified = path.with_suffix(f".{digest.hexdigest()}.cached")
    if cached and cached != verified:
        cached.unlink()
        if not fresh:
            raise ValueError("Cached linker map does not match the wheel extension")
    if fresh:
        path.replace(verified)
    return verified


def _cargo_packages(target: str) -> dict[str, dict[str, Any]]:
    packages = json.loads(
        subprocess.check_output(
            ["cargo", "metadata", "--offline", "--locked", "--format-version", "1", "--filter-platform", target]
        )
    )["packages"]
    return {p["id"]: p for p in packages}


def _bundled_aws_lc(bom: dict[str, Any], edges: dict[str, set[str]], sources: dict[str, dict[str, Any]]) -> None:
    """Identify the C library from the selected crate's own vendored header."""
    wrappers = [c for c in bom["components"] if c["name"] == "aws-lc-sys"]
    for wrapper in wrappers:
        parent = wrapper["bom-ref"]
        package = sources[parent]
        header = Path(package["manifest_path"]).parent / "aws-lc" / "include" / "openssl" / "base.h"
        match = re.search(
            r'^#define\s+AWSLC_VERSION_NUMBER_STRING\s+"([^"]+)"', header.read_text(encoding="utf-8"), re.M
        )
        if not match:
            raise ValueError(f"Cannot determine the bundled AWS-LC version from {header}")
        version = match[1]
        ref = f"pkg:github/aws/aws-lc@v{version}"
        edges[parent].add(ref)
        if ref not in edges:
            edges[ref] = set()
            if not package.get("license"):
                raise ValueError(f"Missing bundled AWS-LC license in {package['manifest_path']}")
            bom["components"].append(
                {
                    "type": "library",
                    "name": "AWS-LC",
                    "version": version,
                    "bom-ref": ref,
                    "purl": ref,
                    "licenses": [{"expression": canonicalize_license_expression(package["license"])}],
                }
            )


def _linked_archives(link_map: Path) -> set[bytes]:
    """Read live MSVC symbols, Apple symbol owners, or allocated ELF input sections."""
    archives = set()
    objects = {}
    section = b""
    archive = re.compile(rb"lib\w+-[0-9a-f]{16}(?=[:.])")
    with link_map.open("rb") as source:
        for line in source:
            if b"Publics by Value" in line or b"Static symbols" in line:
                section = b"msvc"
            elif line.startswith(b"# Object files:"):
                section = b"objects"
            elif line.startswith(b"# Sections:"):
                section = b""
            elif line.startswith(b"# Symbols:"):
                section = b"symbols"
            elif line.startswith(b"# Dead Stripped Symbols:") or line.startswith(b"Cross Reference Table"):
                break
            elif line.startswith(b"Linker script and memory map"):
                section = b"gnu"
            elif line.lstrip().startswith(b"VMA ") and b"LMA" in line:
                section = b"lld"
            elif section == b"symbols":
                owner = re.match(rb"\s*0x\w+\s+0x\w+\s+\[\s*(\d+)\]", line)
                if owner and owner[1] in objects:
                    archives.add(objects[owner[1]])
            elif b"lib" in line:
                match = archive.search(line)
                if not match:
                    continue
                if section == b"objects":
                    index = re.match(rb"\[\s*(\d+)\]", line)
                    if index:
                        objects[index[1]] = match[0]
                elif section == b"msvc" and re.match(rb"\s*[0-9a-fA-F]+:[0-9a-fA-F]+\s", line):
                    archives.add(match[0])
                elif section in (b"gnu", b"lld") and b".rlib(" in line:
                    pattern = (
                        rb"\s+(?:\.\S+\s+)?0x([0-9a-fA-F]+)\s+0x([0-9a-fA-F]+)\s+"
                        if section == b"gnu"
                        else rb"\s*([0-9a-fA-F]+)\s+\w+\s+([0-9a-fA-F]+)\s+\d+\s+"
                    )
                    entry = re.match(pattern, line)
                    if entry and int(entry[1], 16) and int(entry[2], 16):
                        archives.add(match[0])
    return archives


# Rust 1.97's notices omit these backtrace dependencies. Versions come from
# rust-lang/rust library/Cargo.lock and licenses from the corresponding crate manifests.
_RUST_197_BACKTRACE_LICENSES = {
    ("addr2line", "0.25.1"): "Apache-2.0 OR MIT",
    ("adler2", "2.0.1"): "0BSD OR MIT OR Apache-2.0",
    ("memchr", "2.7.6"): "Unlicense OR MIT",
    ("miniz_oxide", "0.8.9"): "MIT OR Zlib OR Apache-2.0",
    ("object", "0.37.3"): "Apache-2.0 OR MIT",
}


def _rust_notice_error(reason: str, release: str, target: str, notices: Path) -> ValueError:
    context = f"{reason}. Rust {release}, target {target}. Compiler license notices: {notices}."
    if not notices.is_file():
        return ValueError(
            f"{context} The notices file is missing. Install the public Rust compiler with "
            "`rustup toolchain install 1.97 --profile minimal`. If already installed, repair or reinstall "
            "that toolchain. Check the installation directory with `rustup run 1.97 rustc --print sysroot`."
        )
    return ValueError(
        f"{context} The file exists but does not identify a unique version and license for this dependency. "
        "Use the source archive's toolchain (`rustup toolchain install 1.97 --profile minimal`). "
        "If it still fails with Rust 1.97, "
        "report this error to the Azure Cosmos DB Python team."
    )


def _rust_library_inventory(
    bom: dict[str, Any], edges: dict[str, set[str]], target: str, link_map: Path, extension: bytes
) -> Path:
    """Match linked archives to the target sysroot, never to the full list of installed crates."""
    rustc = os.environ.get("RUSTC", "rustc")
    details = subprocess.check_output([rustc, "-vV"], text=True)
    compiler = dict(line.split(": ", 1) for line in details.splitlines() if ": " in line)
    release, commit = compiler["release"], compiler["commit-hash"]
    sysroot, libdir = subprocess.check_output(
        [rustc, "--print", "sysroot", "--print", "target-libdir", "--target", target], text=True, encoding="utf-8"
    ).splitlines()
    metadata = bom["metadata"]
    metadata["tools"].append({"name": "rustc", "version": release})
    metadata["properties"].append({"name": "azure:cosmos:rustc:commit", "value": commit})

    # A project crate and a compiler-supplied crate can share a name but have different archive hashes.
    archives = _linked_archives(link_map)
    linked = {p.stem[3:].rsplit("-", 1)[0] for p in Path(libdir).glob("lib*.rlib") if p.stem.encode() in archives}
    if "std" not in linked:
        raise ValueError(
            f"Cannot identify the linked Rust standard library for {target} with Rust {release} in {libdir}. "
            "Check that the target matches the compiled extension. If the target is correct and its standard "
            f"library is missing, install it with `rustup target add {target} --toolchain 1.97`."
        )

    # The compiler's notices span multiple platforms. Only use them to resolve linked libraries.
    notices = Path(sysroot) / "share" / "doc" / "rust" / "COPYRIGHT-library.html"
    licenses = {}
    try:
        text = notices.read_text(encoding="utf-8")
    except FileNotFoundError:
        # Some builds can resolve every linked dependency without the notices.
        text = ""
    except (OSError, UnicodeError) as exc:
        raise ValueError(
            f"Cannot read Rust {release} compiler license notices for {target} at {notices}: {exc}. "
            "Check file permissions and restore the notices from the matching Rust compiler installation."
        ) from exc
    if text:
        for name, version, license_text in re.findall(
            r'href="https://crates.io/crates/([\w-]+)/([^"]+)"(?:(?!href=).)*?<b>License:</b>\s*([^<]+)', text, re.S
        ):
            licenses[name, version] = license_text.strip()
    if release.split("-", 1)[0] in ("1.97.0", "1.97.1"):
        documented = {name for name, _ in licenses}
        for key, expression in _RUST_197_BACKTRACE_LICENSES.items():
            if key[0] not in documented:
                licenses[key] = expression

    # Inlined code can retain a compiler dependency path without a separate linker entry.
    packages = {
        (crate.decode(), number.decode())
        for crate, number in re.findall(rb"[/\\]rust[/\\]deps[/\\]([\w-]+)-(\d+\.\d+\.\d+[\w.+-]*)[/\\]", extension)
    }
    # These archives are built from the Rust source tree and versioned with rust-std.
    # library/windows_link is Rust's own replacement for the crates.io package.
    intrinsic = {
        "alloc",
        "compiler_builtins",
        "core",
        "panic_abort",
        "panic_unwind",
        "std",
        "std_detect",
        "unwind",
        "windows_link",
    }
    for crate_name in linked - intrinsic:
        matches = [key for key in licenses if key[0].replace("-", "_") == crate_name]
        if len(matches) != 1:
            raise _rust_notice_error(
                f"Cannot uniquely resolve linked Rust crate {crate_name}", release, target, notices
            )
        packages.add(matches[0])

    std = f"rust-std:{target}:{commit}"
    edges[metadata["component"]["bom-ref"]].add(std)
    edges[std] = set()
    bom["components"].append(
        {
            "type": "library",
            "name": "rust-std",
            "version": release,
            "bom-ref": std,
            # The compiler's notices file gives one Unicode data file in core its own license.
            "licenses": [{"expression": "(MIT OR Apache-2.0) AND Unicode-3.0"}],
            "properties": [{"name": "azure:cosmos:rust-std:archive", "value": name} for name in sorted(linked)],
        }
    )
    components = {component["bom-ref"]: component for component in bom["components"]}
    for name, version in sorted(packages):
        ref = f"registry+https://github.com/rust-lang/crates.io-index#{name}@{version}"
        edges[std].add(ref)
        if ref not in components:
            edges[ref] = set()
            components[ref] = {
                "type": "library",
                "name": name,
                "version": version,
                "bom-ref": ref,
                "purl": f"pkg:cargo/{name}@{version}",
            }
            bom["components"].append(components[ref])
        if not components[ref].get("licenses"):
            if (name, version) not in licenses:
                raise _rust_notice_error(f"Missing Rust license for {name} {version}", release, target, notices)
            try:
                expression = canonicalize_license_expression(licenses[name, version].replace("/", " OR "))
            except InvalidLicenseExpression as exc:
                raise _rust_notice_error(
                    f"Invalid Rust license for {name} {version}: {exc}", release, target, notices
                ) from exc
            components[ref]["licenses"] = [{"expression": expression}]
    return notices.parent


def _target_sbom(
    bom: dict[str, Any], target: str, tree: str, link_map: Path, extension: bytes, packages: dict[str, dict[str, Any]]
) -> Path:
    """Keep Maturin's component metadata but replace its all-target dependency graph."""
    metadata = bom["metadata"]
    root = metadata["component"]
    refs = {}
    for component in [root, *bom["components"]]:
        key = (component["name"], "v" + component["version"])
        if key in refs:
            raise ValueError(f"Ambiguous Cargo component: {key}")
        refs[key] = component["bom-ref"]

    # Cargo prints each edge, but expands repeated subtrees only once.
    edges: dict[str, set[str]] = {}
    parents: list[str] = []
    for line in tree.splitlines():
        level, name, version, *_ = line.split()
        depth = int(level)
        ref = refs[name, version]
        if depth > len(parents) or (depth == 0 and ref != root["bom-ref"]):
            raise ValueError(f"Unexpected Cargo tree entry: {line}")
        del parents[depth:]
        if depth:
            edges[parents[-1]].add(ref)
        edges.setdefault(ref, set())
        parents.append(ref)
    if len(edges) < 2:
        raise ValueError(f"Missing Rust dependencies for {target}")
    bom["components"] = [c for c in bom["components"] if c["bom-ref"] in edges]
    _bundled_aws_lc(bom, edges, packages)
    docs = _rust_library_inventory(bom, edges, target, link_map, extension)
    bom["dependencies"] = [{"ref": ref, "dependsOn": sorted(deps)} for ref, deps in edges.items()]
    metadata["properties"] = [p for p in metadata["properties"] if p["name"] != "cdx:rustc:sbom:target:all_targets"]
    metadata["properties"].append({"name": "cdx:rustc:sbom:target:triple", "value": target})
    return docs


def _check_wheel_revisions(binary: bytes, tree: str) -> None:
    """Check embedded labels even when the build host cannot import the target wheel."""
    revision = _python_revision()
    if not revision or revision == "unknown":
        raise ValueError("Set AZURE_COSMOS_BUILD_PYTHON_COMMIT or BUILD_SOURCEVERSION for the wheel build.")
    if revision.encode() not in binary:
        raise ValueError(f"The compiled extension does not contain the expected Python commit {revision}")

    # The locked Cargo tree resolves the exact driver pin for this wheel's target.
    versions = set(re.findall(r"^\d+ azure_data_cosmos_driver v(\S+)", tree, re.MULTILINE))
    if len(versions) != 1:
        raise ValueError(f"Expected one Rust driver version in the Cargo tree, found {sorted(versions)}")
    driver = f"azure_data_cosmos_driver@{versions.pop()}"
    if not re.search(re.escape(driver.encode()) + rb"(?![0-9.+-])", binary):
        raise ValueError(f"The compiled extension does not contain the expected Rust driver {driver}")


def _declare_notice(metadata: bytes) -> bytes:
    # The embedded README can use different line endings from the headers.
    newline = b"\r\n" if metadata.partition(b"\n")[0].endswith(b"\r") else b"\n"
    headers, separator, body = metadata.partition(newline * 2)
    if b"License-File: NOTICE" in headers.splitlines():
        return metadata
    if b"License-File: LICENSE" not in headers.splitlines():
        raise ValueError("Missing License-File: LICENSE in wheel metadata")
    return headers.rstrip(b"\r\n") + newline + b"License-File: NOTICE" + separator + body


def _scope_wheel_sbom(wheel_path: Path, config_settings: Optional[Mapping[str, Any]], link_map: Path) -> None:
    """Write the platform inventory, notices and RECORD checksums before signing."""
    from azure_cosmos_wheel_notices import wheel_notice

    platform = wheel_path.stem.rsplit("-", 1)[1].split(".")[0]
    target, tree = _wheel_dependencies(platform, config_settings)
    with tempfile.TemporaryDirectory(dir=wheel_path.parent) as directory:
        output = Path(directory) / wheel_path.name
        with ZipFile(wheel_path) as wheel:
            (path,) = [n for n in wheel.namelist() if n.endswith(".dist-info/sboms/azure_cosmos_rust.cyclonedx.json")]
            (extension,) = [
                n for n in wheel.namelist() if n.startswith("azure/cosmos/_rust.") and n.endswith((".so", ".pyd"))
            ]
            binary = wheel.read(extension)
            if os.environ.get("CIBUILDWHEEL") == "1":
                _check_wheel_revisions(binary, tree)
            verified_map = _verified_link_map(link_map, binary)
            packages = _cargo_packages(target)
            bom = json.loads(wheel.read(path))
            docs = _target_sbom(bom, target, tree, verified_map, binary, packages)
            sources = {key: Path(package["manifest_path"]).parent for key, package in packages.items()}
            info = path.split("/", 1)[0]
            notice = f"{info}/licenses/NOTICE"
            metadata = f"{info}/METADATA"
            record = f"{info}/RECORD"
            if notice in wheel.namelist():
                raise ValueError(f"Unexpected existing NOTICE in {wheel_path.name}")
            replacements = {
                path: json.dumps(bom, separators=(",", ":")).encode("utf-8"),
                metadata: _declare_notice(wheel.read(metadata)),
                notice: wheel_notice(bom, sources, docs),
            }
            rows = list(csv.reader(io.StringIO(wheel.read(record).decode("utf-8"))))
            rows.insert(-1, [notice])
            for name, data in replacements.items():
                (entry,) = [row for row in rows if row[0] == name]
                digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=")
                entry[1:] = ["sha256=" + digest.decode("ascii"), str(len(data))]
            updated = io.StringIO(newline="")
            csv.writer(updated, lineterminator="\n").writerows(rows)
            replacements[record] = updated.getvalue().encode("utf-8")
            replacements[extension] = binary
            with ZipFile(output, "w") as result:
                for member in wheel.infolist():
                    content = replacements.get(member.filename)
                    result.writestr(copy.copy(member), wheel.read(member) if content is None else content)
                member = copy.copy(wheel.getinfo(path))
                member.filename = notice
                result.writestr(member, replacements[notice])
        output.replace(wheel_path)


def _require_matching_version(artifact: Path, metadata: str, version_file: bytes) -> None:
    if artifact.suffix == ".whl":
        version = str(parse_wheel_filename(artifact.name)[1])
    else:
        version = str(parse_sdist_filename(artifact.name)[1])
    declared = BytesParser().parsebytes(metadata.encode("utf-8"), headersonly=True).get_all("Version")
    runtime = re.findall(r'^VERSION = "([^"]+)"\r?$', version_file.decode("utf-8"), re.MULTILINE)
    if declared != [version] or runtime != [version]:
        raise RuntimeError(
            f"{artifact.name}: metadata version {declared} and _version.py {runtime} must match {version}"
        )
    if os.getenv("SETDEVVERSION", "").lower() == "true" and not re.fullmatch(r"\d+\.\d+\.\d+a\d{11}", version):
        raise RuntimeError(f"{artifact.name}: expected a nightly version because SetDevVersion is true")


def _validate_wheel_metadata(wheel_path: Path) -> None:
    """Check the wheel's license and version.

    :param pathlib.Path wheel_path: The finished wheel returned by Maturin.
    :raises RuntimeError: If the check fails.
    """
    with ZipFile(wheel_path) as wheel:
        names = wheel.namelist()
        metadata_files = [name for name in names if PurePosixPath(name).match("*.dist-info/METADATA")]
        metadata = wheel.read(metadata_files[0]).decode("utf-8") if len(metadata_files) == 1 else ""
        dist_info = PurePosixPath(metadata_files[0]).parent if metadata_files else PurePosixPath("")
        _require_license(wheel_path.name, names, f"{dist_info}/licenses/{_LICENSE_FILE}", metadata)
        _require_matching_version(wheel_path, metadata, wheel.read("azure/cosmos/_version.py"))


def _validate_sdist_metadata(sdist_path: Path) -> None:
    """Check the source archive's license and version.

    A wheel built from the archive can only include the license if the archive has it.

    :param pathlib.Path sdist_path: The finished source archive returned by Maturin.
    :raises RuntimeError: If the check fails.
    """
    with tarfile.open(sdist_path, "r:gz") as archive:
        names = archive.getnames()
        metadata_files = [name for name in names if PurePosixPath(name).parts[1:] == ("PKG-INFO",)]
        metadata_file = archive.extractfile(metadata_files[0]) if len(metadata_files) == 1 else None
        metadata = metadata_file.read().decode("utf-8") if metadata_file else ""
        root = PurePosixPath(metadata_files[0]).parent if metadata_files else PurePosixPath("")
        _require_license(sdist_path.name, names, f"{root}/{_LICENSE_FILE}", metadata)
        version_file = archive.extractfile(f"{root}/azure/cosmos/_version.py")
        _require_matching_version(sdist_path, metadata, version_file.read() if version_file else b"")


def _python_revision() -> str:
    """Use the source archive's revision before the build environment's revision."""
    try:
        revision = _PYTHON_COMMIT_FILE.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        revision = (
            os.getenv("AZURE_COSMOS_BUILD_PYTHON_COMMIT", "").strip() or os.getenv("BUILD_SOURCEVERSION", "").strip()
        )
    else:
        if not revision:
            raise RuntimeError("PYTHON_COMMIT must not be blank.")
    if "\n" in revision or "\r" in revision:
        raise RuntimeError("The Python revision for the source archive must be a single line.")
    return revision


def _prepare_sdist(sdist_path: Path) -> None:
    """Record the Python revision and select public Rust in the source archive.

    Keep the original PYTHON_COMMIT when repackaging an extracted archive.
    Without that file, use AZURE_COSMOS_BUILD_PYTHON_COMMIT or BUILD_SOURCEVERSION.

    Official builds copy ``ms-rust-toolchain.toml`` (``ms-prod-<version>``) over
    ``rust-toolchain.toml`` before packaging, and Maturin copies that file into
    the archive. Customers cannot install Microsoft Rust, so the archive gets
    public Rust of the same version instead.

    :param pathlib.Path sdist_path: The finished source archive returned by Maturin.
    :raises RuntimeError: If PYTHON_COMMIT is blank, the revision spans multiple lines,
        the archive does not have exactly one ``rust-toolchain.toml`` with
        one ``channel`` line, or the toolchain selects a
        Microsoft channel other than ``ms-prod-<version>``.
    """
    revision = _python_revision()
    with tarfile.open(sdist_path, "r:gz") as archive:
        members = archive.getmembers()
        toolchains = [member for member in members if PurePosixPath(member.name).parts[1:] == (_TOOLCHAIN_FILE,)]
        if len(toolchains) != 1:
            raise RuntimeError(f"{sdist_path.name} must contain exactly one top-level {_TOOLCHAIN_FILE}")
        toolchain_file = archive.extractfile(toolchains[0])
        text = toolchain_file.read().decode("utf-8") if toolchain_file else ""
        channels = list(_TOOLCHAIN_CHANNEL.finditer(text))
        if len(channels) != 1:
            raise RuntimeError(f"{_TOOLCHAIN_FILE} in {sdist_path.name} must have exactly one channel line")
        channel = channels[0]
        public_data = None
        if not channel.group(1).startswith("ms-"):
            if not revision:
                return
        elif not channel.group(1).startswith(_MICROSOFT_CHANNEL_PREFIX):
            raise RuntimeError(
                f"{_TOOLCHAIN_FILE} in {sdist_path.name} selects '{channel.group(1)}'; "
                f"expected '{_MICROSOFT_CHANNEL_PREFIX}<version>' or a public Rust version"
            )
        else:
            public_text = (
                text[: channel.start(1)]
                + channel.group(1)[len(_MICROSOFT_CHANNEL_PREFIX):]
                + text[channel.end(1):]
            )
            # The Microsoft file's leading comments describe the official build, not the archive.
            lines = public_text.splitlines(keepends=True)
            while lines and lines[0].lstrip().startswith("#"):
                lines.pop(0)
            public_data = (_PUBLIC_TOOLCHAIN_HEADER + "".join(lines)).encode("utf-8")

        marker_path = PurePosixPath(toolchains[0].name).parent / "PYTHON_COMMIT"
        rewritten_path = sdist_path.with_name(sdist_path.name + ".tmp")
        try:
            with tarfile.open(rewritten_path, "w:gz") as rewritten:
                for member in members:
                    if revision and PurePosixPath(member.name) == marker_path:
                        continue
                    if member is toolchains[0] and public_data is not None:
                        replacement = copy.copy(member)
                        replacement.size = len(public_data)
                        rewritten.addfile(replacement, io.BytesIO(public_data))
                    else:
                        rewritten.addfile(member, archive.extractfile(member) if member.isfile() else None)
                if revision:
                    data = revision.encode("utf-8")
                    marker = tarfile.TarInfo(str(marker_path))
                    marker.size = len(data)
                    rewritten.addfile(marker, io.BytesIO(data))
        except BaseException:
            rewritten_path.unlink(missing_ok=True)
            raise
    os.replace(rewritten_path, sdist_path)


# pip asks these hooks which extra packages the build needs. When Cargo is not
# installed, Maturin asks for its Rust installer here; without these hooks pip
# installs nothing and Maturin fails with "No module named 'puccinialin'".
get_requires_for_build_wheel = maturin.get_requires_for_build_wheel
get_requires_for_build_sdist = maturin.get_requires_for_build_sdist
get_requires_for_build_editable = maturin.get_requires_for_build_editable


def build_wheel(
    wheel_directory: str,
    config_settings: Optional[Mapping[str, Any]] = None,
    metadata_directory: Optional[str] = None,
) -> str:
    """Build a wheel.

    If AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR is set, the QueryPlanInterop
    files are copied in first. The finished wheel is then checked.
    """
    destination = Path(wheel_directory).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    with (
        _staged_query_plan_interop() as libraries,
        _wheel_toolchain(),
        tempfile.TemporaryDirectory(dir=destination) as directory,
    ):
        staging = Path(directory)
        if libraries:
            args = maturin.get_maturin_pep517_args(config_settings)
            config_settings = {
                **(config_settings or {}),
                "maturin.build-args": ["--features", "native-query-plan", *args],
            }
        link_map = _link_map_path(config_settings)
        wheel_name = maturin.build_wheel(
            directory,
            config_settings=_link_map_settings(config_settings, link_map, staging / "maturin"),
            metadata_directory=metadata_directory,
        )
        wheel = staging / wheel_name
        _validate_native_wheel(wheel, libraries)
        _validate_wheel_metadata(wheel)
        _scope_wheel_sbom(wheel, config_settings, link_map)
        wheel.replace(destination / wheel_name)
        return wheel_name


def build_sdist(
    sdist_directory: str,
    config_settings: Optional[Mapping[str, Any]] = None,
) -> str:
    """Build the source archive, check its license and version, save the Python
    revision in PYTHON_COMMIT when available, and select public Rust."""
    sdist_name = maturin.build_sdist(sdist_directory, config_settings=config_settings)
    _validate_sdist_metadata(Path(sdist_directory) / sdist_name)
    _prepare_sdist(Path(sdist_directory) / sdist_name)
    return sdist_name


def build_editable(
    wheel_directory: str,
    config_settings: Optional[Mapping[str, Any]] = None,
    metadata_directory: Optional[str] = None,
) -> str:
    """Build an editable install. QueryPlanInterop files are never copied for it."""
    with _without_packaging_source():
        return maturin.build_editable(
            wheel_directory,
            config_settings=config_settings,
            metadata_directory=metadata_directory,
        )


def prepare_metadata_for_build_wheel(
    metadata_directory: str,
    config_settings: Optional[Mapping[str, Any]] = None,
) -> str:
    """Declare the same license files in prepared and final wheel metadata."""
    info = maturin.prepare_metadata_for_build_wheel(
        metadata_directory,
        config_settings=config_settings,
    )
    metadata = Path(metadata_directory) / info / "METADATA"
    metadata.write_bytes(_declare_notice(metadata.read_bytes()))
    return info


def prepare_metadata_for_build_editable(
    metadata_directory: str,
    config_settings: Optional[Mapping[str, Any]] = None,
) -> str:
    """Let Maturin write the editable-install metadata."""
    return maturin.prepare_metadata_for_build_editable(
        metadata_directory,
        config_settings=config_settings,
    )
