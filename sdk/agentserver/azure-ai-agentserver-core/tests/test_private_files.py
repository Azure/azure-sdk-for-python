# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.
"""Regression tests for private state, task, and replay persistence."""

import errno
import os
import stat
from pathlib import Path

import pytest

from azure.ai.agentserver.core._private_files import PrivateDirectory
from azure.ai.agentserver.core.storage import FoundryStateStore
from azure.ai.agentserver.core.streaming._concrete import FileBackedReplayEventStream
from azure.ai.agentserver.core.tasks._local_provider import LocalFileTaskProvider
from azure.ai.agentserver.core.tasks._models import TaskCreateRequest, TaskPatchRequest


@pytest.fixture
def storage_root(tmp_path, monkeypatch):
    root = tmp_path / "state"
    monkeypatch.setenv("AGENTSERVER_STATE_ROOT", str(root))
    monkeypatch.delenv("FOUNDRY_HOSTING_ENVIRONMENT", raising=False)
    return root


@pytest.fixture
def posix_umask():
    if os.name != "posix":
        pytest.skip("POSIX permission modes")
    previous = os.umask(0o022)
    try:
        yield
    finally:
        os.umask(previous)


def _mode(path):
    return stat.S_IMODE(path.stat().st_mode)


@pytest.mark.asyncio
async def test_state_writes_and_replacements_are_private(storage_root, posix_umask):
    store = await FoundryStateStore.get_or_create("permissions")
    try:
        path = next((storage_root / "state_stores").glob("*.json"))
        assert _mode(storage_root) == 0o700
        assert _mode(path.parent) == 0o700
        assert _mode(path) == 0o600
        await store.set_item("item", {"value": 1})
        assert _mode(path) == 0o600
        path.chmod(0o644)
        path.parent.chmod(0o755)
        await store.set_item("item", {"value": 2})
        assert _mode(path) == 0o600
        assert _mode(path.parent) == 0o700
        assert (await store.get_item("item")).value == {"value": 2}
    finally:
        await store.aclose()


@pytest.mark.asyncio
async def test_task_writes_tighten_only_managed_directories(storage_root, posix_umask):
    storage_root.mkdir(mode=0o755)
    provider = LocalFileTaskProvider()
    request = TaskCreateRequest(agent_name="agent", session_id="session", title="task", status="pending", payload={})
    task = await provider.create(request)
    path = storage_root / "tasks" / "agent" / "session" / f"{task.id}.json"
    assert _mode(storage_root) == 0o755
    assert all(_mode(directory) == 0o700 for directory in (path.parent, path.parent.parent, path.parent.parent.parent))
    assert _mode(path) == 0o600
    path.chmod(0o666)
    path.parent.chmod(0o777)
    await provider.update(task.id, TaskPatchRequest(payload={"updated": True}, if_match=task.etag))
    assert _mode(path) == 0o600
    assert _mode(path.parent) == 0o700
    assert (await provider.get(task.id)).payload == {"updated": True}


@pytest.mark.asyncio
async def test_replay_compaction_is_private_and_retains_lock(storage_root, posix_umask):
    path = storage_root / "streams" / "stream.jsonl"
    stream = FileBackedReplayEventStream(path=path, cursor_fn=lambda event: event["n"])
    try:
        await stream.emit({"n": 1})
        assert _mode(path) == 0o600
        path.chmod(0o644)
        path.parent.chmod(0o755)
        stream._compact_on_disk()
        assert _mode(path) == 0o600
        with pytest.raises(RuntimeError, match="another process"):
            FileBackedReplayEventStream(path=path)
        assert _mode(path.parent) == 0o700
        await stream.emit({"n": 2})
        stream._cleanup_locks()
        stream = FileBackedReplayEventStream(path=path, cursor_fn=lambda event: event["n"])
        assert [entry.payload["n"] for entry in stream._buffer] == [1, 2]
    finally:
        await stream._on_delete()


def test_files_and_temporary_files_private_from_creation(storage_root, posix_umask, monkeypatch):
    real_open = os.open
    created_modes = []

    def checked_open(path, flags, mode=0o777, **kwargs):
        fd = real_open(path, flags, mode, **kwargs)
        if flags & os.O_CREAT:
            created_modes.append(stat.S_IMODE(os.fstat(fd).st_mode))
        return fd

    monkeypatch.setattr(os, "open", checked_open)
    with PrivateDirectory(storage_root / "state_stores") as directory:
        directory.write_text("state.json", "{}")
        name, lock = directory.temporary("stream.jsonl.lock")
        lock.close()
        directory.unlink(name)
    assert created_modes and set(created_modes) == {0o600}


@pytest.mark.parametrize("kind", ["file", "directory", "ancestor", "hardlink"])
def test_unsafe_entries_are_rejected_without_chmod(tmp_path, storage_root, posix_umask, kind):
    target = tmp_path / "target"
    target.mkdir(mode=0o755)
    victim = target / "victim.json"
    victim.write_text("{}")
    victim.chmod(0o644)
    directory_path = storage_root / "state_stores"
    directory_path.mkdir(parents=True)
    if kind == "file":
        (directory_path / "state.json").symlink_to(victim)
    elif kind == "hardlink":
        os.link(victim, directory_path / "state.json")
    else:
        link = directory_path if kind == "directory" else storage_root
        if kind == "ancestor":
            directory_path.rmdir()
        link.rmdir()
        link.symlink_to(target, target_is_directory=True)
    with pytest.raises(OSError):
        with PrivateDirectory(directory_path) as directory:
            directory.write_text("state.json", "{}")
    assert _mode(target) == 0o755
    assert _mode(victim) == 0o644
    assert victim.read_text() == "{}"


def test_pinned_directory_does_not_follow_replaced_parent(tmp_path, storage_root, posix_umask):
    directory_path = storage_root / "state_stores"
    other = tmp_path / "other"
    other.mkdir(mode=0o755)
    with PrivateDirectory(directory_path) as directory:
        moved = storage_root / "moved"
        directory_path.rename(moved)
        directory_path.symlink_to(other, target_is_directory=True)
        directory.write_text("state.json", "{}")
    assert (moved / "state.json").exists()
    assert not (other / "state.json").exists()
    assert _mode(other) == 0o755


def test_default_root_tightened_but_home_unchanged(tmp_path, posix_umask, monkeypatch):
    monkeypatch.delenv("AGENTSERVER_STATE_ROOT", raising=False)
    home = tmp_path / "home"
    home.mkdir(mode=0o755)
    monkeypatch.setattr(Path, "home", lambda: home)
    root = home / ".agentserver"
    root.mkdir(mode=0o755)
    with PrivateDirectory(root / "streams") as directory:
        directory.write_text("stream.jsonl", "{}")
    assert _mode(home) == 0o755
    assert _mode(root) == 0o700


def test_unsafe_configured_root_is_not_modified(storage_root, posix_umask):
    storage_root.mkdir(mode=0o777)
    storage_root.chmod(0o777)
    with pytest.raises(PermissionError):
        PrivateDirectory(storage_root / "streams")
    assert _mode(storage_root) == 0o777
    assert not (storage_root / "streams").exists()


def test_unowned_entries_are_not_modified(storage_root, posix_umask):
    if os.geteuid() != 0:
        pytest.skip("Changing fixture ownership requires root")
    directory_path = storage_root / "streams"
    directory_path.mkdir(parents=True)
    path = directory_path / "stream.jsonl"
    path.write_text("{}")
    path.chmod(0o644)
    os.chown(path, 65534, -1)
    try:
        with PrivateDirectory(directory_path) as directory:
            with pytest.raises(PermissionError):
                directory.write_text(path.name, "{}")
        assert _mode(path) == 0o644
        os.chown(directory_path, 65534, -1)
        directory_path.chmod(0o755)
        with pytest.raises(PermissionError):
            PrivateDirectory(directory_path)
        assert _mode(directory_path) == 0o755
    finally:
        os.chown(directory_path, 0, -1)
        os.chown(path, 0, -1)


@pytest.mark.asyncio
async def test_task_symlink_rejected(storage_root, tmp_path, posix_umask):
    target = tmp_path / "external"
    target.mkdir(mode=0o755)
    tasks = storage_root / "tasks"
    tasks.mkdir(parents=True)
    (tasks / "agent").symlink_to(target, target_is_directory=True)
    provider = LocalFileTaskProvider()
    with pytest.raises(OSError):
        await provider.create(
            TaskCreateRequest(agent_name="agent", session_id="session", title="task", status="pending", payload={})
        )
    assert _mode(target) == 0o755
    assert not list(target.iterdir())


@pytest.mark.asyncio
async def test_state_symlink_rejected_on_update(storage_root, tmp_path, posix_umask):
    store = await FoundryStateStore.get_or_create("permissions")
    target = tmp_path / "external.json"
    target.write_text("{}")
    target.chmod(0o644)
    path = next((storage_root / "state_stores").glob("*.json"))
    path.unlink()
    path.symlink_to(target)
    try:
        with pytest.raises(OSError):
            await store.set_item("item", {"value": 1})
        assert _mode(target) == 0o644
        assert target.read_text() == "{}"
    finally:
        await store.aclose()


@pytest.mark.asyncio
async def test_stream_symlink_rejected_on_open_and_compaction(storage_root, tmp_path, posix_umask):
    target = tmp_path / "external.jsonl"
    target.write_text("{}")
    target.chmod(0o644)
    path = storage_root / "streams" / "stream.jsonl"
    path.parent.mkdir(parents=True)
    path.symlink_to(target)
    with pytest.raises(OSError):
        FileBackedReplayEventStream(path=path)
    path.unlink()
    stream = FileBackedReplayEventStream(path=path)
    try:
        await stream.emit({"value": 1})
        path.unlink()
        path.symlink_to(target)
        with pytest.raises(OSError):
            stream._compact_on_disk()
        assert not path.with_suffix(".jsonl.compact").exists()
        assert _mode(target) == 0o644
        assert target.read_text() == "{}"
    finally:
        path.unlink(missing_ok=True)
        stream._cleanup_locks()


@pytest.mark.asyncio
async def test_stream_lock_fallback_and_compaction(storage_root, monkeypatch):
    import azure.ai.agentserver.core.streaming._concrete as concrete

    monkeypatch.setattr(concrete, "fcntl", None)
    path = storage_root / "streams" / "fallback.jsonl"
    stream = FileBackedReplayEventStream(path=path)
    lock = path.with_suffix(".jsonl.lock")
    try:
        assert lock.exists()
        if os.name == "posix":
            assert _mode(lock) == 0o600
        await stream.emit({"n": 1})
        stream._compact_on_disk()
        await stream.emit({"n": 2})
        assert len(path.read_text().splitlines()) == 2
        with pytest.raises(RuntimeError, match="another process"):
            FileBackedReplayEventStream(path=path)
    finally:
        await stream._on_delete()
    assert not lock.exists()


@pytest.mark.asyncio
async def test_compaction_io_failure_keeps_original_stream_writable(storage_root, monkeypatch):
    import azure.ai.agentserver.core.streaming._concrete as concrete

    path = storage_root / "streams" / "stream.jsonl"
    stream = FileBackedReplayEventStream(path=path)
    open_file = concrete._open_private

    def disk_full(candidate, mode):
        if mode == "wb":
            raise OSError(errno.ENOSPC, "No space for compaction")
        return open_file(candidate, mode)

    try:
        await stream.emit({"n": 1})
        monkeypatch.setattr(concrete, "_open_private", disk_full)
        stream._compact_on_disk()
        await stream.emit({"n": 2})
        assert len(path.read_text().splitlines()) == 2
    finally:
        await stream._on_delete()


@pytest.mark.asyncio
async def test_compaction_never_changes_or_removes_unowned_temporary(storage_root, posix_umask):
    if os.geteuid() != 0:
        pytest.skip("Changing fixture ownership requires root")
    path = storage_root / "streams" / "stream.jsonl"
    stream = FileBackedReplayEventStream(path=path)
    temporary = path.with_suffix(".jsonl.compact")
    temporary.write_text("{}")
    temporary.chmod(0o644)
    os.chown(temporary, 65534, -1)
    try:
        with pytest.raises(PermissionError):
            stream._compact_on_disk()
        assert temporary.stat().st_uid == 65534
        assert _mode(temporary) == 0o644
        assert temporary.read_text() == "{}"
    finally:
        os.chown(temporary, 0, -1)
        temporary.unlink()
        await stream._on_delete()
