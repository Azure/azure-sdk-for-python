# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import datetime
import json
import logging
import os
import random
import stat
import threading
import errno
from contextlib import ExitStack, contextmanager, nullcontext
from typing import Union, Optional, Any, ContextManager, Generator, Iterator, Tuple, List, Type
from enum import Enum

from azure.monitor.opentelemetry.exporter._utils import PeriodicTask
from azure.monitor.opentelemetry.exporter._storage_directory import (
    _Directory,
    _ensure_storage_directory,
    _open_storage_directory,
)

from azure.monitor.opentelemetry.exporter.statsbeat.customer._state import (
    get_local_storage_setup_state_exception,
    get_local_storage_setup_state_readonly,
    set_local_storage_setup_state_exception,
    set_local_storage_setup_state_readonly,
)

logger = logging.getLogger(__name__)

_CAPACITY_LOCKS: dict[str, threading.Lock] = {}
_CAPACITY_LOCKS_GUARD = threading.Lock()


def _get_capacity_lock(path: str) -> threading.Lock:
    with _CAPACITY_LOCKS_GUARD:
        return _CAPACITY_LOCKS.setdefault(path, threading.Lock())


def _fmt(timestamp: datetime.datetime) -> str:
    return timestamp.strftime("%Y-%m-%dT%H%M%S.%f")


def _now() -> datetime.datetime:
    return datetime.datetime.now(tz=datetime.timezone.utc)


def _seconds(seconds: int) -> datetime.timedelta:
    return datetime.timedelta(seconds=seconds)


def _storage_file(directory: _Directory, name: str) -> Optional[os.stat_result]:
    try:
        info = os.stat(directory.entry(name), dir_fd=directory.fd, follow_symlinks=False)
    except FileNotFoundError:
        return None
    if stat.S_ISREG(info.st_mode) and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return info
    return None


class StorageExportResult(Enum):
    LOCAL_FILE_BLOB_SUCCESS = 0
    CLIENT_STORAGE_DISABLED = 1
    CLIENT_PERSISTENCE_CAPACITY_REACHED = 2
    CLIENT_READONLY = 3


# pylint: disable=broad-except
class LocalFileBlob:
    def __init__(self, fullpath: str, storage: Optional["LocalFileStorage"] = None) -> None:
        self.fullpath: str = fullpath
        self._storage = storage

    def _access(self) -> ContextManager[_Directory]:
        if self._storage is not None:
            return self._storage._access()  # pylint: disable=protected-access
        return nullcontext(_Directory(os.path.dirname(self.fullpath), None, ()))

    def delete(self) -> None:
        try:
            with self._access() as directory:
                os.remove(directory.entry(os.path.basename(self.fullpath)), dir_fd=directory.fd)
        except Exception:
            pass  # keep silent

    def get(self) -> Optional[Tuple[Any, ...]]:
        try:
            with self._access() as directory:
                flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
                fd = os.open(directory.entry(os.path.basename(self.fullpath)), flags, dir_fd=directory.fd)
                try:
                    with os.fdopen(fd, "r", encoding="utf-8", closefd=False) as file:
                        return tuple(json.loads(line.strip()) for line in file.readlines())
                finally:
                    os.close(fd)
        except Exception:
            pass  # keep silent
        return None

    def put(self, data: List[Any], lease_period: int = 0) -> Union[StorageExportResult, str]:
        try:
            with self._access() as directory:
                name = directory.entry(os.path.basename(self.fullpath))
                tmp = name + ".tmp"
                flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY  # cspell:disable-line
                fd = os.open(tmp, flags, 0o600, dir_fd=directory.fd)
                try:
                    file = os.fdopen(fd, "w", encoding="utf-8")
                except Exception:
                    os.close(fd)
                    raise
                with file:
                    for item in data:
                        file.write(json.dumps(item))
                        file.write("\n")
                if lease_period:
                    suffix = "@{}.lock".format(_fmt(_now() + _seconds(lease_period)))
                    name += suffix
                    self.fullpath += suffix
                os.rename(tmp, name, src_dir_fd=directory.fd, dst_dir_fd=directory.fd)
            return StorageExportResult.LOCAL_FILE_BLOB_SUCCESS
        except Exception as ex:
            return str(ex)

    def lease(self, period: int) -> Optional["LocalFileBlob"]:
        timestamp = _now() + _seconds(period)
        fullpath: str = self.fullpath
        if fullpath.endswith(".lock"):
            fullpath = fullpath[: fullpath.rindex("@")]
        fullpath += "@{}.lock".format(_fmt(timestamp))
        try:
            with self._access() as directory:
                os.rename(
                    directory.entry(os.path.basename(self.fullpath)),
                    directory.entry(os.path.basename(fullpath)),
                    src_dir_fd=directory.fd,
                    dst_dir_fd=directory.fd,
                )
        except Exception:
            return None
        self.fullpath = fullpath
        return self


# pylint: disable=broad-except
class LocalFileStorage:  # pylint: disable=too-many-instance-attributes
    def __init__(
        self,
        path: str,
        max_size: int = 50 * 1024 * 1024,  # 50MiB
        maintenance_period: int = 60,  # 1 minute
        retention_period: int = 48 * 60 * 60,  # 48 hours
        write_timeout: int = 60,  # 1 minute,
        name: Optional[str] = None,
        lease_period: int = 60,  # 1 minute
        capacity_path: Optional[str] = None,
    ) -> None:
        self._path = os.path.abspath(path)
        self._capacity_path = os.path.abspath(capacity_path) if capacity_path is not None else self._path
        self._capacity_lock = _get_capacity_lock(self._capacity_path) if capacity_path is not None else None
        self._max_size = max_size
        self._retention_period = retention_period
        self._write_timeout = write_timeout
        # Remote (OneSettings) on/off toggle, independent of _enabled (folder permissions).
        # When False, put()/gets() no-op but the instance and its maintenance thread stay alive,
        # so the FEATURE_LOCAL_STORAGE kill-switch can flip storage on/off without teardown.
        self._active = True
        self._enabled = self._check_and_set_folder_permissions()
        if self._enabled:
            self._maintenance_routine()
            self._maintenance_task = PeriodicTask(
                interval=maintenance_period,
                function=self._maintenance_routine,
                name=name,
            )
            self._lease_period = lease_period
            self._maintenance_task.daemon = True
            self._maintenance_task.start()
        else:
            logger.error("Could not set secure permissions on storage folder, local storage is disabled.")

    def close(self) -> None:
        if hasattr(self, "_maintenance_task"):
            self._maintenance_task.cancel()
            self._maintenance_task.join()

    def enable(self) -> None:
        # Turn the remote toggle on; put()/gets() resume. No-op if folder permissions were denied.
        self._active = True

    def disable(self) -> None:
        # Turn the remote toggle off; put()/gets() become no-ops. The instance and maintenance
        # thread are left running so storage can be re-enabled later without reconstruction. Any
        # telemetry already persisted to disk is left in place for retry once re-enabled.
        self._active = False

    def __enter__(self) -> "LocalFileStorage":
        return self

    # pylint: disable=redefined-builtin
    def __exit__(
        self, exc_type: Optional[Type[BaseException]], exc_value: Optional[BaseException], traceback: Optional[Any]
    ) -> None:
        self.close()

    def _maintenance_routine(self) -> None:
        try:
            # pylint: disable=unused-variable
            for blob in self.gets():
                pass  # keep silent
        except Exception:
            pass  # keep silent

    def gets(self) -> Generator[LocalFileBlob, None, None]:
        if self._enabled and self._active:
            now = _now()
            lease_deadline = _fmt(now)
            retention_deadline = _fmt(now - _seconds(self._retention_period))
            timeout_deadline = _fmt(now - _seconds(self._write_timeout))
            try:
                with ExitStack() as handles:
                    directory: Optional[_Directory]
                    directory = handles.enter_context(self._access())
                    for name in sorted(os.listdir(directory.listing)):
                        if directory is None:
                            directory = handles.enter_context(self._access())
                        blob = self._get_blob(directory, name, lease_deadline, retention_deadline, timeout_deadline)
                        if blob is not None:
                            # Allow directory rotation while the caller processes the blob.
                            handles.close()
                            directory = None
                            yield blob
            except Exception:
                pass

    def _get_blob(
        self, directory: _Directory, name: str, lease_deadline: str, retention_deadline: str, timeout_deadline: str
    ) -> Optional[LocalFileBlob]:
        path = directory.entry(name)
        if not _storage_file(directory, name):
            return None
        if name.endswith(".tmp") and name < timeout_deadline:
            try:
                os.remove(path, dir_fd=directory.fd)
                if self._capacity_lock is not None:
                    logger.warning("Retry write timed out. Check storage write access.")
            except OSError:
                pass
        if name.endswith(".lock"):
            base, sep, deadline = name.rpartition("@")
            if not sep or deadline[:-5] > lease_deadline:
                return None
            try:
                os.rename(path, directory.entry(base), src_dir_fd=directory.fd, dst_dir_fd=directory.fd)
            except OSError:
                return None
            name = base
            path = directory.entry(name)
        if name.endswith(".blob"):
            if name < retention_deadline:
                try:
                    os.remove(path, dir_fd=directory.fd)
                    if self._capacity_lock is not None:
                        logger.warning("Data expired. Check storage_retention_period.")
                except OSError:
                    pass
            else:
                return LocalFileBlob(os.path.join(directory.path, name), self)
        return None

    def get(self) -> Optional[LocalFileBlob]:
        # gets() already gates on _enabled and _active, so no need to re-check _active here.
        if not self._enabled:
            return None
        cursor = self.gets()
        try:
            return next(cursor)
        except StopIteration:
            pass
        return None

    def put(self, data: List[Any], lease_period: Optional[int] = None) -> Union[StorageExportResult, str]:
        try:
            # Storage is unavailable when remotely disabled (_active) or never set up (_enabled).
            if not self._active or not self._enabled:
                # Only report the specific setup-failure reason when not remotely disabled.
                if self._active:
                    if get_local_storage_setup_state_readonly():
                        return StorageExportResult.CLIENT_READONLY
                    if get_local_storage_setup_state_exception() != "":
                        # Type conversion has been done to match the return type of this function
                        return str(get_local_storage_setup_state_exception())
                return StorageExportResult.CLIENT_STORAGE_DISABLED
            if self._capacity_lock is None:
                return self._put(data, lease_period)
            with self._capacity_lock:
                return self._put(data, lease_period)
        except Exception as ex:
            return str(ex)

    def _put(self, data: List[Any], lease_period: Optional[int]) -> Union[StorageExportResult, str]:
        if not self._check_storage_size():
            return StorageExportResult.CLIENT_PERSISTENCE_CAPACITY_REACHED
        blob = LocalFileBlob(
            os.path.join(
                self._path,
                "{}-{}.blob".format(
                    _fmt(_now()),
                    "{:08x}".format(random.getrandbits(32)),  # thread-safe random
                ),
            ),
            self,
        )
        if lease_period is None:
            lease_period = self._lease_period
        return blob.put(data, lease_period=lease_period)

    def _check_and_set_folder_permissions(self) -> bool:
        """
        Validate and set folder permissions where the telemetry data will be stored.
        :return: True if folder was created and permissions set successfully, False otherwise.
        :rtype: bool
        """
        try:
            if self._capacity_lock is not None:
                _, self._capacity_identity = _ensure_storage_directory(self._capacity_path)
            self._verified_path, self._identity = _ensure_storage_directory(self._path)
            return True
        except OSError as error:
            if getattr(error, "errno", None) == errno.EROFS:  # cspell:disable-line
                set_local_storage_setup_state_readonly()
            else:
                set_local_storage_setup_state_exception(str(error))
        except Exception as ex:
            set_local_storage_setup_state_exception(str(ex))
        return False

    @contextmanager
    def _access(self, *, capacity: bool = False) -> Iterator[_Directory]:
        if not self._enabled:
            raise PermissionError("Retry storage is disabled")
        shared = capacity and self._capacity_lock is not None
        path = self._capacity_path if shared else self._path
        with ExitStack() as handles:
            try:
                directory = handles.enter_context(_open_storage_directory(path))
                self._verify_identity(directory, self._capacity_identity if shared else self._identity)
            except OSError:
                self._enabled = False
                logger.error("Retry storage directory changed or became inaccessible. Disabling disk retries.")
                raise
            yield directory

    def _verify_identity(self, directory: _Directory, expected: tuple[int, ...]) -> None:
        if directory.identity != expected:
            self._enabled = False
            raise PermissionError("Retry storage directory was replaced")

    def _walk_storage_files(self, directory: _Directory) -> Iterator[Tuple[_Directory, str, os.stat_result]]:
        with os.scandir(directory.listing) as entries:
            for entry in entries:
                if entry.is_dir(follow_symlinks=False):
                    with ExitStack() as handles:
                        try:
                            child = handles.enter_context(
                                _open_storage_directory(os.path.join(directory.path, entry.name), parent=directory)
                            )
                        except OSError:
                            logger.warning("Skipping an inaccessible or unsafe retry storage directory.")
                        else:
                            if os.path.normcase(child.path) == os.path.normcase(self._verified_path):
                                self._verify_identity(child, self._identity)
                            yield from self._walk_storage_files(child)
                else:
                    try:
                        info = _storage_file(directory, entry.name)
                    except OSError:
                        logger.error("Retry file is inaccessible. Check storage permissions.")
                        continue
                    if info is not None:
                        yield directory, entry.name, info

    def _check_storage_size(self) -> bool:
        if self._capacity_lock is not None:
            with self._access():
                self._cleanup_expired_capacity()
        size = 0
        with self._access(capacity=True) as directory:
            for _, _, info in self._walk_storage_files(directory):
                size += info.st_size
                if size >= self._max_size:
                    logger.warning(
                        "Persistent storage max capacity has been reached. Currently at %sKB. Telemetry will be "
                        "lost. Please consider increasing the value of 'storage_max_size' in exporter config.",
                        size / 1024,
                    )
                    return False
        return True

    def _cleanup_expired_capacity(self) -> None:
        now = _now()
        lease_deadline = _fmt(now)
        retention_deadline = _fmt(now - _seconds(self._retention_period))
        timeout_deadline = _fmt(now - _seconds(self._write_timeout))
        with self._access(capacity=True) as root:
            for directory, filename, _ in self._walk_storage_files(root):
                path = directory.entry(filename)
                if filename.endswith(".tmp"):
                    if filename < timeout_deadline:
                        try:
                            os.remove(path, dir_fd=directory.fd)
                            if self._capacity_lock is not None:
                                logger.warning("Retry write timed out. Check storage write access.")
                        except OSError:
                            pass
                    continue
                if filename.endswith(".lock"):
                    try:
                        if filename[filename.rindex("@") + 1 : -5] > lease_deadline:
                            continue
                    except ValueError:
                        continue
                elif not filename.endswith(".blob"):
                    continue
                if filename < retention_deadline:
                    try:
                        os.remove(path, dir_fd=directory.fd)
                        if self._capacity_lock is not None:
                            logger.warning("Data expired. Check storage_retention_period.")
                    except OSError:
                        pass
