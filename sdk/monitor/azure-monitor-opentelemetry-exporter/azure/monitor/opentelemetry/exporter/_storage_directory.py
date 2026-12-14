# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import os
import stat
import sys
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Iterator, NamedTuple, Optional

from ._storage_macos import check_directory_acl
from ._storage_windows import open_windows_directory


class _Directory(NamedTuple):
    path: Path
    fd: Optional[int]
    identity: tuple[int, ...]

    def entry(self, name: str) -> str:
        if name in ("", ".", ".."):
            raise IsADirectoryError("Expected a retry storage entry name")
        return str(self.path / name) if self.fd is None else name

    @property
    def listing(self) -> int | Path:
        return self.path if self.fd is None else self.fd


def _directory_chain(path: str | Path) -> list[Path]:
    # Normalize ".." without resolving symlinks before the component-by-component checks.
    directory = Path(os.path.abspath(path))
    if not directory.parents:
        raise PermissionError("The filesystem root cannot be used for retry storage")
    if sys.platform == "darwin":
        # Standard macOS temp paths start with a system alias under the filesystem root.
        alias = Path(*directory.parts[:2])
        if (
            alias in (Path("/var"), Path("/tmp"))
            and alias.is_symlink()
            and os.readlink(alias) == f"private/{alias.name}"
        ):
            directory = Path("/private") / directory.relative_to("/")
    return [*reversed(directory.parents), directory]


def _ensure_storage_directory(path: str | Path) -> tuple[Path, tuple[int, ...]]:
    with _open_storage_directory(path, create=True) as directory:
        return directory.path, directory.identity


@contextmanager
def _open_storage_directory(
    path: str | Path, *, create: bool = False, parent: Optional[_Directory] = None
) -> Iterator[_Directory]:
    chain = _directory_chain(path) if parent is None else [Path(path)]
    with ExitStack() as handles:
        if sys.platform == "win32":
            identity = open_windows_directory(chain, handles, create=create)
            yield _Directory(chain[-1], None, identity)
        else:
            yield _open_posix_directory(chain, handles, create=create, parent=parent)


def _open_posix_directory(
    chain: list[Path], handles: ExitStack, *, create: bool, parent: Optional[_Directory]
) -> _Directory:
    uid = os.geteuid()  # type: ignore[attr-defined]  # pylint: disable=no-member
    directory_flags = os.O_DIRECTORY | os.O_NOFOLLOW  # type: ignore[attr-defined]  # pylint: disable=no-member
    search_only = getattr(os, "O_SEARCH", getattr(os, "O_PATH", getattr(os, "O_EVTONLY", os.O_RDONLY)))
    parent_fd = parent.fd if parent else None
    for directory in chain:
        leaf = directory == chain[-1]
        flags = directory_flags | (os.O_RDONLY if leaf else search_only)
        name = directory if parent_fd is None else directory.name
        try:
            fd = os.open(name, flags, dir_fd=parent_fd)
        except FileNotFoundError:
            if not create:
                raise
            try:
                os.mkdir(name, 0o700, dir_fd=parent_fd)
            except FileExistsError:
                pass  # Another exporter may have created it. Validate it just like an existing directory.
            fd = os.open(name, flags, dir_fd=parent_fd)
        handles.callback(os.close, fd)
        info = os.fstat(fd)
        if info.st_uid not in (0, uid):
            raise PermissionError(f"Directory owned by uid {info.st_uid}, expected {uid} or 0")
        # A sticky temporary directory protects entries owned by this user or root.
        if info.st_mode & 0o022 and (leaf or not info.st_mode & stat.S_ISVTX):
            raise PermissionError("Retry storage path is writable by another user")
        if sys.platform == "darwin":
            check_directory_acl(fd, owner_uid=info.st_uid, leaf=leaf)
        if leaf:
            if create:
                os.fchmod(fd, 0o700)  # type: ignore[attr-defined]  # pylint: disable=no-member
            return _Directory(directory, fd, (info.st_dev, info.st_ino))
        parent_fd = fd
    raise PermissionError("Empty retry storage path")
