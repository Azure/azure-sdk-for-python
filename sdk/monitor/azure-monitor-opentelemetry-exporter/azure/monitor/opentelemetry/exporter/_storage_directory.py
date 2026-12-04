# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import os
import stat
import sys
from contextlib import ExitStack, contextmanager
from typing import Iterator, NamedTuple, Optional

from ._storage_macos import check_directory_acl
from ._storage_windows import open_windows_directory


class _Directory(NamedTuple):
    path: str
    fd: Optional[int]
    identity: tuple[int, ...]

    def entry(self, name: str) -> str:
        return os.path.join(self.path, name) if self.fd is None else name

    @property
    def listing(self) -> int | str:
        return self.path if self.fd is None else self.fd


def _directory_chain(path: str) -> list[str]:
    path = os.path.abspath(path)
    if sys.platform == "darwin":
        # Standard macOS temp paths start with a system alias under the filesystem root.
        first = "/" + path.split("/", 2)[1]
        if first in ("/var", "/tmp") and os.path.islink(first) and os.readlink(first) == "private" + first:
            path = "/private" + path
    chain = [path]
    while (parent := os.path.dirname(path)) != path:
        chain.append(parent)
        path = parent
    if len(chain) == 1:
        raise PermissionError("The filesystem root cannot be used for retry storage")
    return chain[::-1]


def _ensure_storage_directory(path: str) -> tuple[str, tuple[int, ...]]:
    with _open_storage_directory(path, create=True) as directory:
        return directory.path, directory.identity


@contextmanager
def _open_storage_directory(
    path: str, *, create: bool = False, parent: Optional[_Directory] = None
) -> Iterator[_Directory]:
    chain = _directory_chain(path) if parent is None else [path]
    with ExitStack() as handles:
        if os.name == "nt":
            identity = open_windows_directory(chain, handles, create=create)
            yield _Directory(path, None, identity)
        else:
            yield _open_posix_directory(chain, handles, create=create, parent=parent)


def _open_posix_directory(
    chain: list[str], handles: ExitStack, *, create: bool, parent: Optional[_Directory]
) -> _Directory:
    uid = os.geteuid()  # type: ignore[attr-defined]  # pylint: disable=no-member
    directory_flags = os.O_DIRECTORY | os.O_NOFOLLOW  # type: ignore[attr-defined]  # pylint: disable=no-member
    search_only = getattr(os, "O_SEARCH", getattr(os, "O_PATH", getattr(os, "O_EVTONLY", os.O_RDONLY)))
    parent_fd = parent.fd if parent else None
    for directory in chain:
        leaf = directory == chain[-1]
        flags = directory_flags | (os.O_RDONLY if leaf else search_only)
        name = directory if parent_fd is None else os.path.basename(directory)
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
