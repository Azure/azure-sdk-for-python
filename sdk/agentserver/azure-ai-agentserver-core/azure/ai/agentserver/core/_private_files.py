# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.
"""Private local persistence without following links or changing shared parents."""

from __future__ import annotations

import errno
import os
import stat
import uuid
from pathlib import Path
from types import TracebackType
from typing import BinaryIO


class _UnsafeStorageError(PermissionError):
    """A rejected storage target, distinct from a transient filesystem error."""


class PrivateDirectory:
    """Pin a storage directory and perform file operations relative to it.

    Existing explicit storage roots are operator-owned, not SDK-owned. Only
    SDK-managed descendants and directories we create are tightened. On Windows,
    modes do not replace the operator's responsibility to configure private ACLs.
    """

    def __init__(self, path: Path, *, managed_root: Path | None = None) -> None:
        self.path = self._absolute(path)
        self._fd: int | None = None
        self._closed = False
        configured = os.environ.get("AGENTSERVER_STATE_ROOT")
        state_root = self._absolute(Path(configured) if configured else Path.home() / ".agentserver")
        if self.path.is_relative_to(state_root):
            relative = self.path.relative_to(state_root)
            if not configured:
                managed_root = state_root
            elif relative.parts and relative.parts[0] in ("state_stores", "tasks", "streams"):
                managed_root = state_root / relative.parts[0]
        managed_root = self._absolute(managed_root) if managed_root is not None else None
        current = Path(self.path.anchor)
        try:
            if os.name == "posix":
                self._fd = os.open(current, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                self._secure_directory(
                    self._fd, managed=False, root=current == self.path or bool(configured and current == state_root)
                )
            else:
                self._check_windows_path(current)
            for component in self.path.parts[1:]:
                current = current / component
                managed = managed_root is not None and current.is_relative_to(managed_root)
                created = False
                try:
                    if self._fd is not None:
                        os.mkdir(component, 0o700, dir_fd=self._fd)
                    else:
                        current.mkdir(mode=0o700)
                    created = True
                except FileExistsError:
                    pass
                if self._fd is not None:
                    child = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=self._fd)
                    os.close(self._fd)
                    self._fd = child
                    self._secure_directory(
                        child,
                        managed=managed or created,
                        root=current == self.path or bool(configured and current == state_root),
                    )
                else:
                    self._check_windows_path(current)
        except OSError as exc:
            self.close()
            if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                raise _UnsafeStorageError("Links and non-directories are not allowed in storage ancestors") from exc
            raise
        except BaseException:
            self.close()
            raise

    @classmethod
    def _secure_directory(cls, fd: int, *, managed: bool, root: bool) -> None:
        info = os.fstat(fd)
        if managed:
            cls._check_owner(info)
            os.fchmod(fd, 0o700)
        elif info.st_mode & 0o022:
            # A sticky system directory (e.g. /tmp) protects the owned child
            # entry. Other writable ancestors do not.
            if not info.st_mode & stat.S_ISVTX or info.st_uid not in (0, os.geteuid()):
                raise _UnsafeStorageError("Unsafe writable storage ancestor")
        if root:
            cls._check_owner(info)
            if not managed and info.st_mode & 0o022:
                raise _UnsafeStorageError("Storage root must not be group/world writable")

    @staticmethod
    def _absolute(path: Path) -> Path:
        if ".." in path.parts:
            raise _UnsafeStorageError("Parent traversal is not allowed in local storage paths")
        return path.absolute()

    @staticmethod
    def _check_owner(info: os.stat_result) -> None:
        if info.st_uid != os.geteuid():
            raise _UnsafeStorageError("Local storage must be owned by the current user")

    @staticmethod
    def _check_windows_path(path: Path) -> None:
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise _UnsafeStorageError("Links and reparse points are not allowed in local storage")

    @staticmethod
    def _name(name: str) -> str:
        if not name or Path(name).name != name or name in (".", "..") or "/" in name or "\\" in name:
            raise _UnsafeStorageError("Invalid local storage filename")
        return name

    def open(self, name: str, flags: int = os.O_RDWR | os.O_CREAT) -> BinaryIO:
        """Open an owned, single-link regular file, private before any I/O.

        :param name: A filename within this directory.
        :type name: str
        :param flags: Non-truncating ``os.open`` flags.
        :type flags: int
        :return: The validated binary file handle.
        :rtype: BinaryIO
        """
        self._require_open()
        name = self._name(name)
        if flags & os.O_TRUNC:
            raise ValueError("Truncate only after validating the opened file")
        if self._fd is None:
            path = self.path / name
            if path.exists() or path.is_symlink():
                self._check_windows_path(path)
            fd = os.open(path, flags | getattr(os, "O_BINARY", 0), 0o600)
        else:
            try:
                fd = os.open(name, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=self._fd)
            except OSError as exc:
                if exc.errno == errno.ELOOP:
                    raise _UnsafeStorageError("Links are not allowed in local storage") from exc
                raise
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise _UnsafeStorageError("Local storage must be a single-link regular file")
            if self._fd is not None:
                self._check_owner(info)
                os.fchmod(fd, 0o600)
            else:
                self._check_windows_path(self.path / name)
                if not os.path.samestat(info, (self.path / name).stat()):
                    raise _UnsafeStorageError("Local storage file changed while opening")
            return os.fdopen(fd, "r+b" if flags & os.O_RDWR else "rb")
        except BaseException:
            os.close(fd)
            raise

    def read_text(self, name: str) -> str:
        with self.open(name, os.O_RDONLY) as source:
            return source.read().decode("utf-8")

    def validate(self, name: str) -> None:
        """Validate and tighten an existing destination, if any.

        :param name: The destination filename.
        :type name: str
        """
        try:
            with self.open(name, os.O_RDONLY):
                pass
        except FileNotFoundError:
            pass

    def entries(self, *, directories: bool = False) -> list[str]:
        """List entries without traversing links.

        :keyword directories: Select directories instead of regular files.
        :paramtype directories: bool
        :return: Matching entry names.
        :rtype: list[str]
        """
        self._require_open()
        with os.scandir(self._fd if self._fd is not None else self.path) as entries:
            result = []
            for entry in entries:
                if entry.is_symlink():
                    raise _UnsafeStorageError("Links are not allowed in local storage")
                if directories:
                    if entry.is_dir(follow_symlinks=False):
                        result.append(entry.name)
                elif entry.is_file(follow_symlinks=False):
                    result.append(entry.name)
            return result

    def temporary(self, name: str) -> tuple[str, BinaryIO]:
        temporary = f".{self._name(name)}.{uuid.uuid4().hex}.tmp"
        return temporary, self.open(temporary, os.O_RDWR | os.O_CREAT | os.O_EXCL)

    def replace(self, source: str, destination: str) -> None:
        self._require_open()
        self.validate(destination)
        source, destination = self._name(source), self._name(destination)
        if self._fd is not None:
            os.replace(source, destination, src_dir_fd=self._fd, dst_dir_fd=self._fd)
        else:
            os.replace(self.path / source, self.path / destination)

    def stat(self, name: str) -> os.stat_result:
        """Inspect the directory entry itself, not a link's target.

        :param name: The entry filename.
        :type name: str
        :return: Filesystem metadata for the entry.
        :rtype: os.stat_result
        """
        self._require_open()
        name = self._name(name)
        if self._fd is not None:
            return os.stat(name, dir_fd=self._fd, follow_symlinks=False)
        self._check_windows_path(self.path / name)
        return (self.path / name).lstat()

    def write_text(self, name: str, text: str) -> None:
        self.validate(name)
        temporary, target = self.temporary(name)
        try:
            with target:
                target.write(text.encode("utf-8"))
                target.flush()
            self.replace(temporary, name)
        finally:
            self.unlink(temporary)

    def unlink(self, name: str) -> None:
        self._require_open()
        name = self._name(name)
        try:
            info = self.stat(name)
            if self._fd is not None:
                self._check_owner(info)
            if self._fd is not None:
                os.unlink(name, dir_fd=self._fd)
            else:
                (self.path / name).unlink()
        except FileNotFoundError:
            pass

    def close(self) -> None:
        fd = getattr(self, "_fd", None)
        if fd is not None:
            os.close(fd)
            self._fd = None
        self._closed = True

    def _require_open(self) -> None:
        if self._closed:
            raise ValueError("Storage directory is closed")

    def __del__(self) -> None:
        self.close()

    def __enter__(self) -> PrivateDirectory:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()


def open_private(path: Path, mode: str) -> BinaryIO:
    """Open a private binary file using the replay writer's modes.

    :param path: The local persistence path.
    :type path: pathlib.Path
    :param mode: One of ``a+b``, ``r+b``, ``wb``, or ``x+b``.
    :type mode: str
    :return: The validated binary file handle.
    :rtype: BinaryIO
    """
    flags = {
        "a+b": os.O_RDWR | os.O_CREAT | os.O_APPEND,
        "r+b": os.O_RDWR,
        "wb": os.O_RDWR | os.O_CREAT,
        "x+b": os.O_RDWR | os.O_CREAT | os.O_EXCL,
    }
    with PrivateDirectory(path.parent) as directory:
        target = directory.open(path.name, flags[mode])
        try:
            if mode == "wb":
                target.truncate(0)
            return target
        except BaseException:
            target.close()
            raise


def replace_private(source: Path, destination: Path) -> None:
    """Atomically replace a file within one pinned storage directory.

    :param source: The prepared replacement path.
    :type source: pathlib.Path
    :param destination: The destination in the same directory.
    :type destination: pathlib.Path
    """
    if source.parent != destination.parent:
        raise ValueError("Local storage replacement must stay in the same directory")
    with PrivateDirectory(destination.parent) as directory:
        directory.replace(source.name, destination.name)


def unlink_private(path: Path) -> None:
    """Remove an entry without following links, ignoring an absent file.

    :param path: The entry to remove.
    :type path: pathlib.Path
    """
    with PrivateDirectory(path.parent) as directory:
        directory.unlink(path.name)


def stat_private(path: Path) -> os.stat_result:
    """Inspect an entry without following links.

    :param path: The entry to inspect.
    :type path: pathlib.Path
    :return: Filesystem metadata for the entry.
    :rtype: os.stat_result
    """
    with PrivateDirectory(path.parent) as directory:
        return directory.stat(path.name)
