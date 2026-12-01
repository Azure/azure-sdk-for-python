# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import os
import stat
import sys

from ._storage_macos import check_directory_acl
from ._storage_windows import ensure_windows_directory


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


def _ensure_storage_directory(path: str) -> None:
    chain = _directory_chain(path)
    if os.name == "nt":
        ensure_windows_directory(chain)
        return

    _ensure_posix_directory(chain, create=True)


def _check_storage_subdirectory(path: str) -> None:
    # The caller has already validated the parent. Never create or chmod directories during a scan.
    if os.name == "nt":
        ensure_windows_directory([path], create=False)
    else:
        _ensure_posix_directory([path], create=False)


def _ensure_posix_directory(chain: list[str], *, create: bool) -> None:
    uid = os.geteuid()  # type: ignore[attr-defined]  # pylint: disable=no-member
    directory_flags = os.O_DIRECTORY | os.O_NOFOLLOW  # type: ignore[attr-defined]  # pylint: disable=no-member
    search_only = getattr(os, "O_SEARCH", getattr(os, "O_PATH", getattr(os, "O_EVTONLY", os.O_RDONLY)))
    for directory in chain:
        leaf = directory == chain[-1]
        flags = directory_flags | (os.O_RDONLY if leaf else search_only)
        try:
            fd = os.open(directory, flags)
        except FileNotFoundError:
            if not create:
                raise
            try:
                os.mkdir(directory, 0o700)
            except FileExistsError:
                pass  # Another exporter may have created it. Validate it just like an existing directory.
            fd = os.open(directory, flags)
        try:
            info = os.fstat(fd)
            if info.st_uid not in (0, uid):
                raise PermissionError(f"Directory owned by uid {info.st_uid}, expected {uid} or 0")
            # A sticky temporary directory protects entries owned by this user or root.
            if info.st_mode & 0o022 and (leaf or not info.st_mode & stat.S_ISVTX):
                raise PermissionError("Retry storage path is writable by another user")
            if sys.platform == "darwin":
                check_directory_acl(fd, leaf=leaf)
            if leaf and create:
                os.fchmod(fd, 0o700)  # type: ignore[attr-defined]  # pylint: disable=no-member
        finally:
            os.close(fd)
