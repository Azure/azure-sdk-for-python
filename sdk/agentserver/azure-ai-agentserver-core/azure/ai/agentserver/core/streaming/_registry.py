# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------
""":data:`streams` registry — process-level lifecycle owner.

Six methods:

- Three async lifecycle: :meth:`_StreamsRegistry.get`,
  :meth:`_StreamsRegistry.get_or_create`,
  :meth:`_StreamsRegistry.delete`.
- Three sync configurators: :meth:`_StreamsRegistry.use_in_memory_live`,
  :meth:`_StreamsRegistry.use_in_memory_replay`,
  :meth:`_StreamsRegistry.use_file_backed_replay`.

The registry is the lifecycle owner for the three SDK-bundled
backings. Third-party :class:`EventStream` impls do NOT plug into
this registry — they ship their own peer registry.

: ``get(id)`` restores an existing file-backed replay log when needed, but
never creates a log for an absent id. It raises
:class:`EventStreamNotFoundError` for ANY id that is not currently
a live stream — never registered, explicitly :meth:`delete`d, or
close-clock TTL elapsed. The registry retains tombstones for
deleted / auto-tombstoned ids primarily to support re-create-after-
delete semantics (a subsequent :meth:`get_or_create` clears the
tombstone and constructs a fresh stream), NOT to differentiate
the error type — there is only ONE error type for "id is missing".
All paths wire-map to HTTP 404.
"""

from __future__ import annotations

import asyncio  # pylint: disable=do-not-import-asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, Union

from ._concrete import (
    BroadcastEventStream,
    FileBackedReplayEventStream,
    ReplayEventStream,
    _FileBackedReplayDeletion,
    _FileBackedReplayRestoration,
    _ReplayFileNotFoundError,
    _safe_stream_filename,
)
from ._protocol import (
    EventStream,
    EventStreamNotFoundError,
)

logger = logging.getLogger("azure.ai.agentserver.streaming")


# Sentinel for tombstoned slots (rule 36a)
_TOMBSTONE: object = object()

#: Spec 037 #6 — default per-event TTL for file-backed replay streams when the
# caller does not specify one (10 minutes). Bounds on-disk growth; mirrors the
# .NET port's default. JSON serialization is the default already (a ``None``
# serializer/deserializer round-trips via JSON in the stream itself).
_DEFAULT_STREAM_TTL_SECONDS = 600.0


@dataclass
class _LifecycleLock:
    """A per-ID lock shared by its active holder and registered waiters."""

    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    users: int = 0


class _StreamsRegistry:
    """Implementation of the module-level :data:`streams` singleton.

    Do not instantiate directly — use the exported ``streams``
    instance. This is the SDK-private implementation type; the
    public surface is the singleton + the six methods on it.
    """

    def __init__(self) -> None:
        # Streams keyed by id; value is either an EventStream
        # instance OR _TOMBSTONE for destroyed ids.
        self._slots: dict[str, Union[EventStream, object]] = {}
        # Entries live only while lifecycle operations hold or await the lock.
        self._id_locks: dict[str, _LifecycleLock] = {}
        # Factory closure — set by use_* configurators. Default:
        # use_in_memory_live per rule 37a (also).
        self._factory: Callable[[str], EventStream] = lambda _id: BroadcastEventStream()
        self._restore: Callable[[str, bool], Optional[EventStream]] = lambda _id, _for_deletion: None

    # ----- Configurators (sync) -----

    def use_in_memory_live(self) -> None:
        """Configure the registry to construct in-memory **live** streams
        (multicast, no replay buffer). Subscribers see events emitted
        after they subscribe — late subscribers miss earlier events.
        Suitable when consumers attach before the producer starts.
        """
        self._factory = lambda _id: BroadcastEventStream()
        self._restore = lambda _id, _for_deletion: None

    def use_in_memory_replay(
        self,
        *,
        cursor_fn: Optional[Callable[[Any], int]] = None,
        ttl_seconds: Optional[float] = None,
    ) -> None:
        """Configure the registry to construct in-memory **replay** streams.

        Each stream retains its event history (subject to ``ttl_seconds``
        per-event TTL eviction once the stream is closed). Late
        subscribers see the full retained history. Pass ``cursor_fn``
        to enable cursored re-subscription via ``subscribe(after=...)``.

        :keyword cursor_fn: Optional cursor extractor enabling
            ``subscribe(after=...)`` re-subscription.
        :paramtype cursor_fn: Optional[Callable[[Any], int]]
        :keyword ttl_seconds: Optional per-event TTL eviction window.
        :paramtype ttl_seconds: Optional[float]
        """
        self._factory = lambda _id: ReplayEventStream(cursor_fn=cursor_fn, ttl_seconds=ttl_seconds)
        self._restore = lambda _id, _for_deletion: None

    def use_file_backed_replay(
        self,
        *,
        storage_dir: Optional[Path] = None,
        cursor_fn: Optional[Callable[[Any], int]] = None,
        ttl_seconds: Optional[float] = None,
        serializer: Optional[Callable[[Any], bytes]] = None,
        deserializer: Optional[Callable[[bytes], Any]] = None,
    ) -> None:
        """Configure the registry to construct **file-backed replay** streams.

        Each stream persists its event log to ``storage_dir / "<file>.jsonl"``
        (the id is sanitized to a filesystem-safe name) and rehydrates on
        construction if the file already exists (crash-recovery friendly). Same
        replay + TTL + cursor semantics as :meth:`use_in_memory_replay`.

        Ergonomic defaults (Spec 037 #6) — the common case is a single call
        supplying only ``cursor_fn``:

        - ``storage_dir`` defaults to ``resolve_state_subdir("streams")`` (a
          ``streams`` directory under the shared agent-server state root,
          alongside ``tasks``).
        - ``ttl_seconds`` defaults to ``600`` (10 minutes).
        - ``serializer`` / ``deserializer`` default to JSON.

        :keyword storage_dir: Directory the per-stream event logs are written to.
            Defaults to ``resolve_state_subdir("streams")``.
        :paramtype storage_dir: Optional[~pathlib.Path]
        :keyword cursor_fn: Optional cursor extractor enabling
            ``subscribe(after=...)`` re-subscription.
        :paramtype cursor_fn: Optional[Callable[[Any], int]]
        :keyword ttl_seconds: Optional per-event TTL eviction window. Defaults to
            600 seconds (10 minutes).
        :paramtype ttl_seconds: Optional[float]
        :keyword serializer: Optional payload-to-bytes serializer. Defaults to JSON.
        :paramtype serializer: Optional[Callable[[Any], bytes]]
        :keyword deserializer: Optional bytes-to-payload deserializer. Defaults to JSON.
        :paramtype deserializer: Optional[Callable[[bytes], Any]]
        """
        if (serializer is None) != (deserializer is None):
            # C-STR-FBR-3 — fail fast at config time on a half-configured pair.
            raise ValueError(
                "use_file_backed_replay: 'serializer' and 'deserializer' must be "
                "supplied both-or-neither (C-STR-FBR-3)"
            )
        if storage_dir is None:
            from .._config import resolve_state_subdir  # pylint: disable=import-outside-toplevel

            storage_dir = resolve_state_subdir("streams")
        if ttl_seconds is None:
            ttl_seconds = _DEFAULT_STREAM_TTL_SECONDS
        storage_dir = Path(storage_dir)
        from .._private_files import PrivateDirectory  # pylint: disable=import-outside-toplevel

        with PrivateDirectory(storage_dir):
            pass

        def open_replay(_id: str, backing: type[FileBackedReplayEventStream]) -> EventStream:
            path = storage_dir / _safe_stream_filename(_id)
            try:
                return backing(
                    path=path,
                    cursor_fn=cursor_fn,
                    ttl_seconds=ttl_seconds,
                    serializer=serializer,
                    deserializer=deserializer,
                )
            except OSError as error:
                setattr(error, "_replay_cleanup_id", None)
                owner = getattr(error, "_replay_cleanup_owner", None)
                if isinstance(owner, FileBackedReplayEventStream) and getattr(owner, "_path", None) == path:
                    setattr(error, "_replay_cleanup_id", _id)
                raise

        self._factory = lambda _id: open_replay(_id, FileBackedReplayEventStream)

        def restore(_id: str, for_deletion: bool) -> Optional[EventStream]:
            try:
                backing = _FileBackedReplayDeletion if for_deletion else _FileBackedReplayRestoration
                return open_replay(_id, backing)
            except _ReplayFileNotFoundError:
                return None

        self._restore = restore

    # ----- Lifecycle (async) -----

    @asynccontextmanager
    async def _hold_id_lock(self, id: str) -> AsyncIterator[None]:
        """Share a lifecycle lock until its last holder or waiter exits.

        :param id: The stream lifecycle identifier.
        :type id: str
        :return: A context manager holding the per-ID lock.
        :rtype: AsyncIterator[None]
        """
        # These structural mutations contain no await: they are atomic within
        # the event loop, and cancellation cannot interrupt reference cleanup.
        entry = self._id_locks.get(id)
        if entry is None:
            entry = _LifecycleLock()
            self._id_locks[id] = entry
        entry.users += 1
        try:
            async with entry.lock:
                yield
        finally:
            entry.users -= 1
            if entry.users == 0 and self._id_locks.get(id) is entry:
                del self._id_locks[id]

    async def get(self, id: str) -> EventStream:
        """Look up an existing stream, restoring a persisted replay if present.

        Lookup and restoration share the per-id lifecycle lock with creation
        and deletion. An absent replay log is never created by this operation.

          — every "id is not currently a live
        stream" condition raises :class:`EventStreamNotFoundError`:

        - Unregistered id with no persisted replay log.
        - Explicitly :meth:`delete`d id (tombstoned).
        - Closed stream whose close-clock TTL deadline has elapsed
          (auto-tombstoned).

        :param id: The stream id to look up.
        :type id: str
        :return: The live stream instance for ``id``.
        :rtype: EventStream
        """
        async with self._hold_id_lock(id):
            slot = self._load_existing(id)
            if slot is None or slot is _TOMBSTONE:
                raise EventStreamNotFoundError(id)
            if await self._tombstone_if_close_clock_elapsed(id, slot):
                raise EventStreamNotFoundError(id)
            return slot  # type: ignore[return-value]

    def _load_existing(self, id: str, *, for_deletion: bool = False) -> Union[EventStream, object, None]:
        """Load an existing slot or replay while holding the per-id lock.

        :param id: The stream id to look up.
        :type id: str
        :keyword for_deletion: Open only the backing resources without replay
            deserialization, retaining the cleanup owner if deletion fails.
        :paramtype for_deletion: bool
        :return: An existing stream, tombstone, or ``None``.
        :rtype: EventStream | object | None
        """
        slot = self._slots.get(id)
        if slot is None:
            try:
                slot = self._restore(id, for_deletion)
            except OSError as error:
                self._retain_cleanup_owner(id, error)
                raise
            if slot is not None:
                self._slots[id] = slot
        return slot

    def _retain_cleanup_owner(self, id: str, error: OSError) -> None:
        """Retain only the failed constructor's exact owned cleanup resources.

        :param id: The stream lifecycle identifier.
        :type id: str
        :param error: The constructor cleanup error.
        :type error: OSError
        """
        owner = getattr(error, "_replay_cleanup_owner", None)
        if getattr(error, "_replay_cleanup_id", None) == id and isinstance(owner, FileBackedReplayEventStream):
            self._slots[id] = owner

    async def _tombstone_if_close_clock_elapsed(self, id: str, slot: Any) -> bool:
        """If the stream's close-clock TTL elapsed, run its
        ``_on_delete`` cleanup hook and install the registry
        tombstone. Returns True iff the tombstone was installed.

          /  — file-backed cleanup happens
        BEFORE the registry tombstone install per C-STR-FBR-4.

        :param id: The stream id to check.
        :type id: str
        :param slot: The registry slot (stream instance) for ``id``.
        :type slot: Any
        :return: True iff the tombstone was installed.
        :rtype: bool
        """
        maybe_check = getattr(slot, "_maybe_auto_transition_to_gone", None)
        if maybe_check is None:
            return False
        # Trigger the check; the instance may flip its state to GONE.
        try:
            async with getattr(slot, "_lock", asyncio.Lock()):
                maybe_check()
        except Exception:  # pylint: disable=broad-except
            return False
        # Read the state attribute non-strictly.
        if getattr(slot, "_state", None) != "GONE":
            return False
        # State has transitioned — perform cleanup + install tombstone.
        on_delete = getattr(slot, "_on_delete", None)
        if on_delete is not None:
            try:
                await on_delete()
            except Exception:  # pylint: disable=broad-except
                logger.warning(
                    "EventStream %s: _on_delete cleanup hook failed during auto-tombstone", id, exc_info=True
                )
                raise
        self._slots[id] = _TOMBSTONE
        logger.debug("EventStream %s auto-tombstoned (close-clock TTL elapsed)", id)
        return True

    async def get_or_create(self, id: str) -> EventStream:
        """Return cached instance for ``id``, or create a new one.

        Atomic across concurrent callers: a per-id lock prevents
        split-brain construction when two coroutines race to create
        the same id. A previously-destroyed id is cleared on
        re-creation.

        :param id: The stream id to return or create.
        :type id: str
        :return: The cached or newly-created stream instance.
        :rtype: EventStream
        """
        async with self._hold_id_lock(id):
            slot = self._slots.get(id, None)
            if slot is not None and slot is not _TOMBSTONE:
                return slot  # type: ignore[return-value]
            try:
                instance = self._factory(id)
            except OSError as error:
                self._retain_cleanup_owner(id, error)
                raise
            self._slots[id] = instance
            logger.debug("EventStream %s created (%s)", id, type(instance).__name__)
            return instance

    async def delete(self, id: str) -> None:
        """Destroy the registered or persisted stream for ``id``.

        Idempotent — calling on an unregistered or already-destroyed
        id is a no-op (but still ensures the tombstone is in place so
        subsequent ``get(id)`` raises ``EventStreamNotFoundError``).

        Cleans up backing resources (e.g. file handles for the
        file-backed replay backing) before installing the tombstone
        / C-STR-FBR-4. Cold deletion locks an existing log without
        deserializing events, so corrupt replay data remains removable.

        :param id: The stream id to destroy.
        :type id: str
        """
        async with self._hold_id_lock(id):
            slot = self._load_existing(id, for_deletion=True)
            if slot is _TOMBSTONE:
                return
            on_delete = getattr(slot, "_on_delete", None)
            if on_delete is not None:
                await on_delete()
            self._slots[id] = _TOMBSTONE
            logger.debug("EventStream %s deleted", id)


# Module-level singleton — THE public registry.
streams = _StreamsRegistry()


__all__ = ["streams"]
