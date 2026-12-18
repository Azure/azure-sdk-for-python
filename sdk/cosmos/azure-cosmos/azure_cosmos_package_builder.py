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

import copy
import errno
import hashlib
import io
import json
import os
import re
import shutil
import tarfile
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import Any, Iterator, Mapping, Optional
from zipfile import ZipFile

import maturin

if os.name == "nt":
    import msvcrt
else:
    import fcntl  # pylint: disable=import-error

_SOURCE_DIRECTORY_ENV = "AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR"
# Newline-separated names of the files copied into .libs. build.rs checks
# exactly these, so the rule for which files are native libraries lives only here.
_STAGED_FILES_ENV = "AZURE_COSMOS_QUERYPLANINTEROP_STAGED_FILES"
_PACKAGE_LIBS_DIRECTORY = Path(__file__).parent / "azure" / "cosmos" / ".libs"
_PROJECT_LOCK_KEY = hashlib.sha256(
    str(Path(__file__).resolve().parent).casefold().encode("utf-8")
).hexdigest()[:16]
_STAGING_LOCK_FILE = (
    Path(tempfile.gettempdir()) / f"azure-cosmos-queryplan-{_PROJECT_LOCK_KEY}.lock"
)
_STAGING_LOCK_TIMEOUT_SECONDS = 600
_STAGING_MANIFEST_FILE = (
    Path(tempfile.gettempdir())
    / f"azure-cosmos-queryplan-{_PROJECT_LOCK_KEY}-staging.json"
)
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
    """Hold a lock file in the temp folder for the duration of the block.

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

    It uses the record file that the earlier build left in the temp folder.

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
    """Write the record of copied files to the temp folder.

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
def _staged_query_plan_interop() -> Iterator[None]:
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
            yield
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
            os.environ[_STAGED_FILES_ENV] = "\n".join(
                sorted(path.name for path in native_files)
            )
            for source in native_files:
                destination = _PACKAGE_LIBS_DIRECTORY / source.name
                copied_files.append(destination)
                shutil.copy2(source, destination)
            yield
        finally:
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


def _validate_native_wheel(wheel_path: Path) -> None:
    """Reject platform-independent wheels and require exactly one nonempty Cosmos SDK extension.

    :param pathlib.Path wheel_path: The finished wheel returned by Maturin.
    :raises RuntimeError: If the check fails.
    """
    with ZipFile(wheel_path) as wheel:
        extensions = [
            member
            for member in wheel.infolist()
            if PurePosixPath(member.filename).parent == PurePosixPath("azure/cosmos")
            and PurePosixPath(member.filename).name.startswith("_rust.")
            and PurePosixPath(member.filename).suffix in {".so", ".pyd"}
        ]
    if (
        wheel_path.name.endswith("-any.whl")
        or len(extensions) != 1
        or extensions[0].file_size == 0
    ):
        raise RuntimeError(
            f"{wheel_path.name} must be a platform wheel with exactly one non-empty "
            "compiled module (azure/cosmos/_rust*.so or _rust*.pyd). "
            "A .pyi stub file does not count."
        )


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


def _validate_wheel_license(wheel_path: Path) -> None:
    """Require the license file in the wheel's ``.dist-info/licenses`` folder.

    :param pathlib.Path wheel_path: The finished wheel returned by Maturin.
    :raises RuntimeError: If the check fails.
    """
    with ZipFile(wheel_path) as wheel:
        names = wheel.namelist()
        metadata_files = [name for name in names if PurePosixPath(name).match("*.dist-info/METADATA")]
        metadata = wheel.read(metadata_files[0]).decode("utf-8") if len(metadata_files) == 1 else ""
    dist_info = PurePosixPath(metadata_files[0]).parent if metadata_files else PurePosixPath("")
    _require_license(wheel_path.name, names, f"{dist_info}/licenses/{_LICENSE_FILE}", metadata)


def _validate_sdist_license(sdist_path: Path) -> None:
    """Require the license file at the top of the source archive.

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


def _prepare_sdist(sdist_path: Path) -> None:
    """Record the Python revision and select public Rust in the source archive.

    Save AZURE_COSMOS_BUILD_PYTHON_COMMIT in PYTHON_COMMIT. If it is missing
    or blank, use BUILD_SOURCEVERSION instead. If neither provides a revision
    and the archive already selects public Rust, leave the archive unchanged.

    Official builds copy ``ms-rust-toolchain.toml`` (``ms-prod-<version>``) over
    ``rust-toolchain.toml`` before packaging, and Maturin copies that file into
    the archive. Customers cannot install Microsoft Rust, so the archive gets
    public Rust of the same version instead.

    :param pathlib.Path sdist_path: The finished source archive returned by Maturin.
    :raises RuntimeError: If the revision spans multiple lines, or the archive does not have exactly one
        ``rust-toolchain.toml`` with one ``channel`` line, or selects a
        Microsoft channel other than ``ms-prod-<version>``.
    """
    revision = os.getenv("AZURE_COSMOS_BUILD_PYTHON_COMMIT", "").strip() or os.getenv("BUILD_SOURCEVERSION", "").strip()
    if "\n" in revision or "\r" in revision:
        raise RuntimeError("The Python revision for the source archive must be a single line.")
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

        rewritten_path = sdist_path.with_name(sdist_path.name + ".tmp")
        try:
            with tarfile.open(rewritten_path, "w:gz") as rewritten:
                for member in members:
                    if member is toolchains[0] and public_data is not None:
                        replacement = copy.copy(member)
                        replacement.size = len(public_data)
                        rewritten.addfile(replacement, io.BytesIO(public_data))
                    else:
                        rewritten.addfile(member, archive.extractfile(member) if member.isfile() else None)
                if revision:
                    data = revision.encode("utf-8")
                    root = PurePosixPath(toolchains[0].name).parent
                    marker = tarfile.TarInfo(f"{root}/PYTHON_COMMIT")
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
    with _staged_query_plan_interop():
        wheel_name = maturin.build_wheel(
            wheel_directory,
            config_settings=config_settings,
            metadata_directory=metadata_directory,
        )
        _validate_native_wheel(Path(wheel_directory) / wheel_name)
        _validate_wheel_license(Path(wheel_directory) / wheel_name)
        return wheel_name


def build_sdist(
    sdist_directory: str,
    config_settings: Optional[Mapping[str, Any]] = None,
) -> str:
    """Build the source archive, check its license, save the Python revision in
    PYTHON_COMMIT when available, and select public Rust."""
    sdist_name = maturin.build_sdist(sdist_directory, config_settings=config_settings)
    _validate_sdist_license(Path(sdist_directory) / sdist_name)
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
    """Let Maturin write the wheel metadata."""
    return maturin.prepare_metadata_for_build_wheel(
        metadata_directory,
        config_settings=config_settings,
    )


def prepare_metadata_for_build_editable(
    metadata_directory: str,
    config_settings: Optional[Mapping[str, Any]] = None,
) -> str:
    """Let Maturin write the editable-install metadata."""
    return maturin.prepare_metadata_for_build_editable(
        metadata_directory,
        config_settings=config_settings,
    )
