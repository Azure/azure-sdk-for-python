# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

from __future__ import annotations

import asyncio
import contextvars
import datetime
import logging
from pathlib import Path
from typing import Any, TypedDict

import pytest
from opentelemetry import baggage as _otel_baggage, context as _otel_context, trace as _otel_trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from azure.ai.agentserver.core import (
    FoundryAgentRequestContext,
    get_request_context,
    reset_request_context,
    set_request_context,
)
from azure.ai.agentserver.core._tracing import (
    _BAGGAGE_SESSION_ID,
    _BaggageLogRecordProcessor,
    _FoundryEnrichmentSpanProcessor,
)
from azure.ai.agentserver.core.tasks import RetryPolicy, TaskContext, multi_turn_task, task
import azure.ai.agentserver.core.tasks._manager as mgr_mod
from azure.ai.agentserver.core.tasks._local_provider import LocalFileTaskProvider
from azure.ai.agentserver.core.tasks._manager import TaskManager, _TELEMETRY_SESSION_KEY, _call_id_from_input
from azure.ai.agentserver.core.tasks._models import TaskCreateRequest, TaskPatchRequest


class TaskInput(TypedDict):
    call_id: str
    prompt: str


def _config_stub(session_id: str = "test-session"):
    return type(
        "C",
        (),
        {
            "agent_name": "test-agent",
            "session_id": session_id,
            "agent_version": "1.0.0",
            "is_hosted": False,
        },
    )()


def test_call_id_extraction_accepts_mapping_and_typed_object() -> None:
    class InputObject:
        call_id = "object-call"

    assert _call_id_from_input({"call_id": "mapping-call"}) == "mapping-call"
    assert _call_id_from_input(InputObject()) == "object-call"
    assert _call_id_from_input({"call_id": ""}) is None
    assert _call_id_from_input({"call_id": 42}) is None


@pytest.mark.asyncio
async def test_task_handler_restores_only_call_id_and_resets_outer_context(tmp_path: Path) -> None:
    @task(name="request-context-restore")
    async def handler(ctx: TaskContext[TaskInput]) -> tuple[str | None, str | None, str | None]:
        request_context = get_request_context()
        return request_context.call_id, request_context.user_id, request_context.session_id

    manager = TaskManager(config=_config_stub(), provider=LocalFileTaskProvider(base_dir=tmp_path))
    mgr_mod._manager = manager
    outer_token = set_request_context(FoundryAgentRequestContext(call_id="outer-call", user_id="outer-user"))
    await manager.startup()
    try:
        result = await handler.run(
            task_id="request-context-task",
            input={"call_id": "persisted-call", "prompt": "hello"},
        )
        assert result == ("persisted-call", None, None)
        assert get_request_context().call_id == "outer-call"
        assert get_request_context().user_id == "outer-user"
    finally:
        await manager.shutdown()
        reset_request_context(outer_token)
        mgr_mod._manager = None


class _FakeLogRecord:
    def __init__(self, attributes: dict[str, Any] | None = None) -> None:
        self.attributes = attributes


class _FakeLogData:
    def __init__(self, attributes: dict[str, Any] | None = None) -> None:
        self.log_record = _FakeLogRecord(attributes)


def _attach_session_baggage(session_id: str) -> Any:
    ctx = _otel_baggage.set_baggage(_BAGGAGE_SESSION_ID, session_id, context=_otel_context.get_current())
    return _otel_context.attach(ctx)


def _run_in_bare_context(coro: Any) -> asyncio.Task[Any]:
    """Python 3.10-compatible task creation in a clean contextvars.Context."""
    return contextvars.Context().run(asyncio.create_task, coro)


class _SessionCaptureHandler(logging.Handler):
    def __init__(self, proc: _BaggageLogRecordProcessor) -> None:
        super().__init__()
        self._proc = proc
        self.records: list[tuple[str, str, dict[str, Any]]] = []

    def emit(self, record: logging.LogRecord) -> None:
        log_data = _FakeLogData({})
        self._proc.on_emit(log_data)
        self.records.append((record.name, record.getMessage(), dict(log_data.log_record.attributes or {})))


async def _expire_task_lease(provider: LocalFileTaskProvider, task_id: str) -> None:
    """Backdate lease expiry in LocalFileTaskProvider so the task appears stale."""
    import datetime as dt

    info = await provider.get(task_id)
    assert info is not None and info.lease is not None
    info.lease.expires_at = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=300)).isoformat()
    provider._write_task(info)  # pylint: disable=protected-access


class TestTaskTelemetrySessionPropagation:
    """Tests C5, C6, C6b, C7, C8 for Core TaskManager telemetry_session_id slot."""

    @pytest.mark.asyncio
    async def test_c5_create_persists_slot_only_when_baggage_present_and_rejects_extras_override(
        self, tmp_path: Path, caplog
    ) -> None:
        @multi_turn_task(name="c5-task")
        async def handler(ctx: TaskContext[dict[str, str]]) -> str | None:
            return _otel_baggage.get_baggage(_BAGGAGE_SESSION_ID)  # type: ignore[return-value]

        provider = LocalFileTaskProvider(base_dir=tmp_path)
        manager = TaskManager(config=_config_stub(), provider=provider)
        mgr_mod._manager = manager
        await manager.startup()
        try:
            with caplog.at_level(logging.ERROR):
                # Without session baggage -> slot absent, initial_payload_extras cannot inject it
                run_no_bag = await manager.create_and_start(
                    fn=handler._fn,  # pylint: disable=protected-access
                    fn_name="c5-task",
                    task_id="task-no-bag",
                    input_val={"k": "v"},
                    input_type=dict,
                    session_id=None,
                    title="t",
                    tags={},
                    opts=handler._opts,  # pylint: disable=protected-access
                    initial_payload_extras={_TELEMETRY_SESSION_KEY: "forged-session", "last_input_id": "m1"},
                )
                assert await run_no_bag.result() is None
                info_no_bag = await provider.get("task-no-bag")
                assert info_no_bag is not None and info_no_bag.payload is not None
                assert _TELEMETRY_SESSION_KEY not in info_no_bag.payload
                assert info_no_bag.payload.get("last_input_id") == "m1"

                # With valid session baggage -> slot persisted and cannot be clobbered by extras
                tok = _attach_session_baggage("cust-public-01")
                try:
                    run_with_bag = await manager.create_and_start(
                        fn=handler._fn,  # pylint: disable=protected-access
                        fn_name="c5-task",
                        task_id="task-with-bag",
                        input_val={"k": "v"},
                        input_type=dict,
                        session_id=None,
                        title="t",
                        tags={},
                        opts=handler._opts,  # pylint: disable=protected-access
                        initial_payload_extras={_TELEMETRY_SESSION_KEY: "forged-session"},
                    )
                finally:
                    _otel_context.detach(tok)
                assert await run_with_bag.result() == "cust-public-01"
                info_with_bag = await provider.get("task-with-bag")
                assert info_with_bag is not None and info_with_bag.payload is not None
                assert info_with_bag.payload[_TELEMETRY_SESSION_KEY] == "cust-public-01"
        finally:
            await manager.shutdown()
            mgr_mod._manager = None
        assert "Failed to detach context" not in caplog.text

    @pytest.mark.asyncio
    async def test_c6_bare_context_recovery_covers_spans_logs_retry_renewal_and_watchdog(
        self, tmp_path: Path, monkeypatch, caplog
    ) -> None:
        monkeypatch.setenv("FOUNDRY_AGENT_SESSION_ID", "wp-native-01")
        exporter = InMemorySpanExporter()
        span_provider = TracerProvider()
        span_provider.add_span_processor(_FoundryEnrichmentSpanProcessor())
        span_provider.add_span_processor(SimpleSpanProcessor(exporter))
        tracer = span_provider.get_tracer("test.c6")

        log_proc = _BaggageLogRecordProcessor(session_id="wp-native-01")
        capture = _SessionCaptureHandler(log_proc)
        task_logger = logging.getLogger("azure.ai.agentserver.tasks")
        lease_logger = logging.getLogger("azure.ai.agentserver.tasks.lease")
        task_logger.addHandler(capture)
        lease_logger.addHandler(capture)
        prev_task_level = task_logger.level
        prev_lease_level = lease_logger.level
        task_logger.setLevel(logging.INFO)
        lease_logger.setLevel(logging.INFO)

        attempts = 0

        retry_done = asyncio.Event()
        fail_done = asyncio.Event()

        @task(name="c6-fail-task")
        async def fail_handler(ctx: TaskContext[dict[str, str]]) -> str:
            with tracer.start_as_current_span("c6-fail-body"):
                task_logger.info("c6 fail body")
            fail_done.set()
            raise RuntimeError("transient-boom")

        @task(name="c6-retry-task", retry=RetryPolicy(max_attempts=2, initial_delay=0.01, backoff_coefficient=1.0))
        async def retry_handler(ctx: TaskContext[dict[str, str]]) -> str:
            nonlocal attempts
            attempts += 1
            with tracer.start_as_current_span(f"c6-body-attempt-{attempts}"):
                task_logger.info("c6 body attempt %s", attempts)
            if attempts == 1:
                raise RuntimeError("retry-once")
            retry_done.set()
            return "recovered-ok"

        lease_owner = "test-agent|session:wp-native-01"
        provider = LocalFileTaskProvider(base_dir=tmp_path)
        await provider.create(
            TaskCreateRequest(
                id="task-c6-recover",
                agent_name="test-agent",
                session_id="wp-native-01",
                status="in_progress",
                title="c6",
                payload={"input": {"k": "v"}, "schema_version": "1", _TELEMETRY_SESSION_KEY: "cust-public-01"},
                source={"type": "agentserver.task", "name": "c6-fail-task", "hosting_environment": ""},
                lease_owner=lease_owner,
                lease_instance_id="other-inst",
                lease_duration_seconds=60,
            )
        )
        await _expire_task_lease(provider, "task-c6-recover")

        manager = TaskManager(config=_config_stub("wp-native-01"), provider=provider)
        mgr_mod._manager = manager
        manager.register_resume_callback(
            "c6-fail-task", fail_handler._fn, fail_handler._opts
        )  # pylint: disable=protected-access

        # Also test lease renewal warning and watchdog timeout in bare-context recovery
        @task(name="c6-timeout-task", timeout=datetime.timedelta(seconds=0.25))
        async def timeout_handler(ctx: TaskContext[dict[str, str]]) -> str:
            await ctx.cancel.wait()
            return "timed-out-cleanly"

        await provider.create(
            TaskCreateRequest(
                id="task-c6-timeout",
                agent_name="test-agent",
                session_id="wp-native-01",
                status="in_progress",
                title="c6-t",
                payload={"input": {"k": "v"}, "schema_version": "1", _TELEMETRY_SESSION_KEY: "cust-public-01"},
                source={"type": "agentserver.task", "name": "c6-timeout-task", "hosting_environment": ""},
                lease_owner=lease_owner,
                lease_instance_id="other-inst",
                lease_duration_seconds=60,
            )
        )
        await _expire_task_lease(provider, "task-c6-timeout")
        manager.register_resume_callback(
            "c6-timeout-task", timeout_handler._fn, timeout_handler._opts
        )  # pylint: disable=protected-access

        # Force one lease-renewal error (after initial reclaim) to observe renewal log session
        orig_update = provider.update
        timeout_lease_updates = 0

        async def flaky_update(task_id: str, patch: TaskPatchRequest, **kwargs: Any) -> Any:
            nonlocal timeout_lease_updates
            if task_id == "task-c6-timeout" and patch.status is None and patch.payload is None:
                timeout_lease_updates += 1
                if timeout_lease_updates == 2:
                    raise RuntimeError("lease-renew-blip")
            return await orig_update(task_id, patch, **kwargs)

        monkeypatch.setattr(provider, "update", flaky_update)
        import azure.ai.agentserver.core.tasks._lease as lease_mod

        orig_wait = lease_mod._wait_for_event  # pylint: disable=protected-access
        fast_tick_events: set[int] = set()

        async def fast_first_tick(event: asyncio.Event) -> None:
            if id(event) not in fast_tick_events:
                fast_tick_events.add(id(event))
                await asyncio.sleep(0.03)
                raise asyncio.TimeoutError
            await orig_wait(event)

        monkeypatch.setattr(lease_mod, "_wait_for_event", fast_first_tick)

        try:
            with caplog.at_level(logging.ERROR):
                await _run_in_bare_context(manager.startup())
                await asyncio.wait_for(fail_done.wait(), timeout=5.0)
                active_fail = manager._active_tasks.get("task-c6-recover")  # pylint: disable=protected-access
                if active_fail is not None:
                    await asyncio.wait_for(active_fail.execution_task, timeout=5.0)
                active_timeout = manager._active_tasks.get("task-c6-timeout")  # pylint: disable=protected-access
                if active_timeout is not None:
                    await asyncio.wait_for(active_timeout.execution_task, timeout=5.0)

                # Direct _start_existing_task with retry policy in bare context
                retry_info = await provider.create(
                    TaskCreateRequest(
                        id="task-c6-retry-direct",
                        agent_name="test-agent",
                        session_id="wp-native-01",
                        status="in_progress",
                        title="c6-r",
                        payload={"input": {"k": "v"}, "schema_version": "1", _TELEMETRY_SESSION_KEY: "cust-public-01"},
                        source={"type": "agentserver.task", "name": "c6-retry-task", "hosting_environment": ""},
                        lease_owner=lease_owner,
                        lease_instance_id="other-inst",
                        lease_duration_seconds=60,
                    )
                )
                retry_run = await _run_in_bare_context(
                    manager._start_existing_task(  # pylint: disable=protected-access
                        fn=retry_handler._fn,  # pylint: disable=protected-access
                        fn_name="c6-retry-task",
                        task_info=retry_info,
                        entry_mode="recovered",
                        opts=retry_handler._opts,  # pylint: disable=protected-access
                        retry=retry_handler._opts.retry,  # pylint: disable=protected-access
                    )
                )
                assert await retry_run.result() == "recovered-ok"
                await asyncio.wait_for(retry_done.wait(), timeout=5.0)
                await asyncio.sleep(0.05)
        finally:
            await manager.shutdown()
            mgr_mod._manager = None
            task_logger.removeHandler(capture)
            lease_logger.removeHandler(capture)
            task_logger.setLevel(prev_task_level)
            lease_logger.setLevel(prev_lease_level)

        spans = exporter.get_finished_spans()
        body_spans = [s for s in spans if s.name.startswith("c6-")]
        assert len(body_spans) == 3
        for sp in body_spans:
            assert dict(sp.attributes or {}).get("microsoft.session.id") == "cust-public-01"

        def _find_log(substr: str) -> list[dict[str, Any]]:
            return [attrs for _name, msg, attrs in capture.records if substr in msg]

        for expected_substr in (
            "Reclaimed stale task task-c6-recover",
            "Recovered task task-c6-recover is now active",
            "Task task-c6-recover failed: transient-boom",
            "c6 body attempt 1",
            "c6 body attempt 2",
            "Task task-c6-retry-direct completed successfully",
            "Timeout watchdog fired cooperative cancel",
            "Lease renewal failed for task task-c6-timeout",
            "Task task-c6-timeout completed successfully",
        ):
            matches = _find_log(expected_substr)
            assert matches, f"Missing expected log containing {expected_substr!r}"
            assert all(
                m.get("microsoft.session.id") == "cust-public-01" for m in matches
            ), f"Wrong session on {expected_substr!r}: {matches}"
        assert "Failed to detach context" not in caplog.text

    @pytest.mark.asyncio
    @pytest.mark.parametrize("malformed_slot", [123, ["cust"], "bad+id"])
    async def test_c6_malformed_and_legacy_slots_do_not_fail_recovery(
        self, tmp_path: Path, malformed_slot: Any
    ) -> None:
        observed: dict[str, Any] = {}

        bare_done = asyncio.Event()
        ambient_done = asyncio.Event()

        @task(name="c6-malformed")
        async def handler(ctx: TaskContext[dict[str, str]]) -> str:
            observed[ctx.task_id] = _otel_baggage.get_baggage(_BAGGAGE_SESSION_ID)
            if "task-bad-slot" in observed and "task-legacy-slot" in observed:
                bare_done.set()
            if ctx.task_id == "task-legacy-ambient":
                ambient_done.set()
            return "ok"

        lease_owner = "test-agent|session:wp-native-01"
        provider = LocalFileTaskProvider(base_dir=tmp_path)
        await provider.create(
            TaskCreateRequest(
                id="task-bad-slot",
                agent_name="test-agent",
                session_id="wp-native-01",
                status="in_progress",
                title="bad",
                payload={"input": {"k": "v"}, "schema_version": "1", _TELEMETRY_SESSION_KEY: malformed_slot},
                source={"type": "agentserver.task", "name": "c6-malformed", "hosting_environment": ""},
                lease_owner=lease_owner,
                lease_instance_id="other-inst",
                lease_duration_seconds=60,
            )
        )
        await provider.create(
            TaskCreateRequest(
                id="task-legacy-slot",
                agent_name="test-agent",
                session_id="wp-native-01",
                status="in_progress",
                title="legacy",
                payload={"input": {"k": "v"}, "schema_version": "1"},
                source={"type": "agentserver.task", "name": "c6-malformed", "hosting_environment": ""},
                lease_owner=lease_owner,
                lease_instance_id="other-inst",
                lease_duration_seconds=60,
            )
        )
        await _expire_task_lease(provider, "task-bad-slot")
        await _expire_task_lease(provider, "task-legacy-slot")

        manager = TaskManager(config=_config_stub("wp-native-01"), provider=provider)
        mgr_mod._manager = manager
        manager.register_resume_callback("c6-malformed", handler._fn, handler._opts)  # pylint: disable=protected-access
        try:
            await _run_in_bare_context(manager.startup())
            await asyncio.wait_for(bare_done.wait(), timeout=5.0)

            # Legacy task without slot uses ambient session when present
            await provider.create(
                TaskCreateRequest(
                    id="task-legacy-ambient",
                    agent_name="test-agent",
                    session_id="wp-native-01",
                    status="in_progress",
                    title="legacy-ambient",
                    payload={"input": {"k": "v"}, "schema_version": "1"},
                    source={"type": "agentserver.task", "name": "c6-malformed", "hosting_environment": ""},
                    lease_owner=lease_owner,
                    lease_instance_id="other-inst",
                    lease_duration_seconds=60,
                )
            )
            await _expire_task_lease(provider, "task-legacy-ambient")
            legacy_info = await provider.get("task-legacy-ambient")
            assert legacy_info is not None
            tok = _attach_session_baggage("cust-ambient-legacy")
            try:
                await manager._recover_stale_task(legacy_info)  # pylint: disable=protected-access
                await asyncio.wait_for(ambient_done.wait(), timeout=5.0)
            finally:
                _otel_context.detach(tok)
        finally:
            await manager.shutdown()
            mgr_mod._manager = None

        assert observed == {
            "task-bad-slot": None,
            "task-legacy-slot": None,
            "task-legacy-ambient": "cust-ambient-legacy",
        }

    @pytest.mark.asyncio
    async def test_c6_slot_wins_over_conflicting_ambient_across_all_recovery_paths(
        self, tmp_path: Path, caplog
    ) -> None:
        observed: dict[str, Any] = {}

        after_restore_done = asyncio.Event()

        @multi_turn_task(name="c6-precedence")
        async def handler(ctx: TaskContext[dict[str, str]]) -> str:
            await asyncio.sleep(0.02)
            observed[ctx.task_id] = _otel_baggage.get_baggage(_BAGGAGE_SESSION_ID)
            if ctx.task_id == "task-after-restore":
                after_restore_done.set()
            return "ok"

        lease_owner = "test-agent|session:wp-native-01"
        provider = LocalFileTaskProvider(base_dir=tmp_path)

        async def _seed_stale(tid: str) -> None:
            await provider.create(
                TaskCreateRequest(
                    id=tid,
                    agent_name="test-agent",
                    session_id="wp-native-01",
                    status="in_progress",
                    title=tid,
                    payload={"input": {"k": "v"}, "schema_version": "1", _TELEMETRY_SESSION_KEY: "cust-slot-01"},
                    source={"type": "agentserver.task", "name": "c6-precedence", "hosting_environment": ""},
                    lease_owner=lease_owner,
                    lease_instance_id="other-inst",
                    lease_duration_seconds=60,
                )
            )
            await _expire_task_lease(provider, tid)

        await _seed_stale("task-after-restore")

        manager = TaskManager(config=_config_stub("wp-native-01"), provider=provider)
        mgr_mod._manager = manager
        manager.register_resume_callback(
            "c6-precedence", handler._fn, handler._opts
        )  # pylint: disable=protected-access
        try:
            with caplog.at_level(logging.ERROR):
                # 1. Real startup() inside after-restore request with conflicting ambient session
                tok = _attach_session_baggage("wp-restore-99")
                try:
                    await manager.startup()
                    await asyncio.wait_for(after_restore_done.wait(), timeout=5.0)
                    # Wait for background completion/suspend write to finish
                    for _ in range(50):
                        st1 = await provider.get("task-after-restore")
                        if st1 is not None and st1.status == "suspended":
                            break
                        await asyncio.sleep(0.02)

                    # 2. Inline get_active_run reclaim under conflicting request ambient
                    await _seed_stale("task-active-run")
                    run2 = await manager.get_active_run("task-active-run")
                    assert run2 is not None
                    assert await run2.result() == "ok"

                    # 3. _lifecycle_start_inner reclaim under conflicting request ambient
                    await _seed_stale("task-lifecycle-reclaim")
                    run3 = await handler.start(task_id="task-lifecycle-reclaim", input={"k": "ignored"})
                    assert await run3.result() == "ok"
                finally:
                    _otel_context.detach(tok)

            # Persisted slot must NEVER be overwritten by conflicting ambient on recovered entries
            for tid in ("task-after-restore", "task-active-run", "task-lifecycle-reclaim"):
                persisted = await provider.get(tid)
                assert persisted is not None
                assert (persisted.payload or {}).get(_TELEMETRY_SESSION_KEY) == "cust-slot-01"
        finally:
            await manager.shutdown()
            mgr_mod._manager = None

        assert observed == {
            "task-after-restore": "cust-slot-01",
            "task-active-run": "cust-slot-01",
            "task-lifecycle-reclaim": "cust-slot-01",
        }
        assert "Failed to detach context" not in caplog.text

    @pytest.mark.asyncio
    async def test_c6b_and_c7_request_driven_entries_refresh_backfill_and_survive_patches(
        self, tmp_path: Path, caplog
    ) -> None:
        observed_turns: list[tuple[str, str | None]] = []
        recovered_done = asyncio.Event()

        @multi_turn_task(name="c6b-multi-turn")
        async def mt_handler(ctx: TaskContext[dict[str, str]]) -> str:
            observed_turns.append((ctx.entry_mode, _otel_baggage.get_baggage(_BAGGAGE_SESSION_ID)))  # type: ignore[arg-type]
            if ctx.entry_mode == "recovered":
                recovered_done.set()
            return f"done-{ctx.input.get('turn')}"

        provider = LocalFileTaskProvider(base_dir=tmp_path)
        manager = TaskManager(config=_config_stub(), provider=provider)
        mgr_mod._manager = manager
        await manager.startup()
        try:
            with caplog.at_level(logging.ERROR):
                # Turn 1 created under cust-turn-1 -> suspends
                tok1 = _attach_session_baggage("cust-turn-1")
                try:
                    r1 = await mt_handler.start(task_id="mt-refresh", input={"turn": "1"})
                    assert await r1.result() == "done-1"
                finally:
                    _otel_context.detach(tok1)

                info_after_1 = await provider.get("mt-refresh")
                assert info_after_1 is not None and info_after_1.status == "suspended"
                assert (info_after_1.payload or {}).get(_TELEMETRY_SESSION_KEY) == "cust-turn-1"

                # Turn 2 resumed under cust-turn-2 -> request ambient wins & refreshes slot
                tok2 = _attach_session_baggage("cust-turn-2")
                try:
                    r2 = await mt_handler.start(task_id="mt-refresh", input={"turn": "2"})
                    assert await r2.result() == "done-2"
                finally:
                    _otel_context.detach(tok2)

                info_after_2 = await provider.get("mt-refresh")
                assert info_after_2 is not None and info_after_2.status == "suspended"
                assert (info_after_2.payload or {}).get(_TELEMETRY_SESSION_KEY) == "cust-turn-2"

                # Turn 2b resumed in bare context (no ambient) -> falls back to persisted slot without erasing it
                async def _resume_bare() -> str:
                    r_bare = await mt_handler.start(task_id="mt-refresh", input={"turn": "2b"})
                    return await r_bare.result()

                assert await _run_in_bare_context(_resume_bare()) == "done-2b"
                info_after_2b = await provider.get("mt-refresh")
                assert info_after_2b is not None and info_after_2b.status == "suspended"
                assert (info_after_2b.payload or {}).get(_TELEMETRY_SESSION_KEY) == "cust-turn-2"

                # Pending task (fresh entry) created with legacy slot-less payload -> backfilled by request ambient
                await provider.create(
                    TaskCreateRequest(
                        id="mt-pending-legacy",
                        agent_name="test-agent",
                        session_id="wp-native-01",
                        status="pending",
                        title="pending-legacy",
                        payload={"input": {"turn": "p"}, "schema_version": "1"},
                        source={"type": "agentserver.task", "name": "c6b-multi-turn", "hosting_environment": ""},
                    )
                )
                tok3 = _attach_session_baggage("cust-turn-3")
                try:
                    r3 = await mt_handler.start(task_id="mt-pending-legacy", input={"turn": "3"})
                    assert await r3.result() == "done-3"
                finally:
                    _otel_context.detach(tok3)

                info_legacy = await provider.get("mt-pending-legacy")
                assert info_legacy is not None
                assert (info_legacy.payload or {}).get(_TELEMETRY_SESSION_KEY) == "cust-turn-3"

                # Simulate crash after turn 2 refresh -> bare-context recovery sees refreshed cust-turn-2
                await provider.update(
                    "mt-refresh",
                    TaskPatchRequest(
                        status="in_progress",
                        lease_owner="other-owner",
                        lease_instance_id="other-inst",
                        lease_duration_seconds=60,
                        payload={"input": {"turn": "2-recover"}},
                    ),
                )
                await _expire_task_lease(provider, "mt-refresh")
                stale_info = await provider.get("mt-refresh")
                assert stale_info is not None
                await _run_in_bare_context(manager._recover_stale_task(stale_info))  # pylint: disable=protected-access
                await asyncio.wait_for(recovered_done.wait(), timeout=5.0)
        finally:
            await manager.shutdown()
            mgr_mod._manager = None

        assert observed_turns == [
            ("fresh", "cust-turn-1"),
            ("resumed", "cust-turn-2"),
            ("resumed", "cust-turn-2"),
            ("fresh", "cust-turn-3"),
            ("recovered", "cust-turn-2"),
        ]
        assert "Failed to detach context" not in caplog.text

    @pytest.mark.asyncio
    async def test_c7_steered_turn_and_retry_patch_preserve_telemetry_session_slot(
        self, tmp_path: Path, caplog
    ) -> None:
        observed: list[tuple[str, int, str | None]] = []
        turn1_started = asyncio.Event()
        turn1_release = asyncio.Event()
        turn2_done = asyncio.Event()
        turn2_attempts = 0

        @multi_turn_task(
            name="c7-steerable",
            steerable=True,
            retry=RetryPolicy(max_attempts=2, initial_delay=0.01),
        )
        async def steerable_handler(ctx: TaskContext[dict[str, str]]) -> str:
            nonlocal turn2_attempts
            turn = ctx.input["turn"]
            if turn == "1":
                observed.append((turn, 1, _otel_baggage.get_baggage(_BAGGAGE_SESSION_ID)))  # type: ignore[arg-type]
                turn1_started.set()
                await asyncio.wait_for(turn1_release.wait(), timeout=5.0)
                return "done-1"
            turn2_attempts += 1
            observed.append((turn, turn2_attempts, _otel_baggage.get_baggage(_BAGGAGE_SESSION_ID)))  # type: ignore[arg-type]
            if turn2_attempts == 1:
                raise RuntimeError("transient steer retry")
            turn2_done.set()
            return "done-2"

        provider = LocalFileTaskProvider(base_dir=tmp_path)
        manager = TaskManager(config=_config_stub(), provider=provider)
        mgr_mod._manager = manager
        await manager.startup()
        try:
            with caplog.at_level(logging.ERROR):
                tok = _attach_session_baggage("cust-steer-01")
                try:
                    run1 = await steerable_handler.start(task_id="mt-steerable", input={"turn": "1"})
                    await asyncio.wait_for(turn1_started.wait(), timeout=5.0)
                    # Steer while Turn 1 is still in_progress
                    await steerable_handler.start(task_id="mt-steerable", input={"turn": "2"})
                    turn1_release.set()
                    assert await run1.result() == "done-1"
                finally:
                    _otel_context.detach(tok)

                await asyncio.wait_for(turn2_done.wait(), timeout=5.0)
                for _ in range(50):
                    persisted = await provider.get("mt-steerable")
                    if persisted is not None and persisted.status == "suspended":
                        break
                    await asyncio.sleep(0.02)

                persisted = await provider.get("mt-steerable")
                assert persisted is not None and persisted.status == "suspended"
                assert (persisted.payload or {}).get(_TELEMETRY_SESSION_KEY) == "cust-steer-01"
        finally:
            await manager.shutdown()
            mgr_mod._manager = None

        assert observed == [
            ("1", 1, "cust-steer-01"),
            ("2", 1, "cust-steer-01"),
            ("2", 2, "cust-steer-01"),
        ]
        assert "Failed to detach context" not in caplog.text
