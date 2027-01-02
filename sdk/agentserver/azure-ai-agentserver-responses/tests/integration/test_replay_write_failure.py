# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.
"""Stored SSE requests finish when the replay log can no longer be written."""

import asyncio
import errno
import json
import os

import httpx
import pytest

from azure.ai.agentserver.core.streaming._concrete import FileBackedReplayEventStream
from azure.ai.agentserver.responses import ResponsesAgentServerHost, ResponsesServerOptions, ResponseEventStream


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("failure", "background", "keep_alive"),
    [("first-write", True, None), ("emit", True, None), ("emit", False, 1), ("close", True, 1)],
)
async def test_stored_sse_finishes_after_replay_write_failure(monkeypatch, failure, background, keep_alive):
    emit = FileBackedReplayEventStream.emit
    close = FileBackedReplayEventStream.close
    producer_closed = asyncio.Event()
    wrote_delta = False

    def fail_fsync(_fd):
        raise OSError(errno.ENOSPC, "private storage detail")

    async def emit_with_fault(stream, event, **kwargs):
        nonlocal wrote_delta
        with monkeypatch.context() as patch:
            if failure == "first-write" or (failure == "emit" and wrote_delta):
                patch.setattr(os, "fsync", fail_fsync)
            await emit(stream, event, **kwargs)
        wrote_delta = wrote_delta or event["type"] == "response.output_text.delta"

    async def close_with_fault(stream):
        try:
            with monkeypatch.context() as patch:
                patch.setattr(os, "fsync", fail_fsync)
                await close(stream)
        finally:
            producer_closed.set()

    monkeypatch.setattr(FileBackedReplayEventStream, "emit", emit_with_fault)
    monkeypatch.setattr(FileBackedReplayEventStream, "close", close_with_fault)
    app = ResponsesAgentServerHost(
        options=ResponsesServerOptions(resilient_background=True, sse_keep_alive_interval_seconds=keep_alive)
    )

    @app.response_handler
    async def handler(request, context, cancellation_signal):
        stream = ResponseEventStream(response_id=context.response_id, request=request)
        yield stream.emit_created()
        for event in stream.output_item_message("Hello"):
            yield event
        yield stream.emit_completed()

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client,
    ):
        response = await asyncio.wait_for(
            client.post(
                "/responses",
                json={"model": "test", "input": "hi", "stream": True, "store": True, "background": background},
            ),
            5,
        )
        assert response.status_code == 200
        await asyncio.wait_for(producer_closed.wait(), 5)
        assert "private storage detail" not in response.text
        events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
        if failure == "first-write":
            assert len(events) == 1
            assert events[0]["type"] == "error"
            assert events[0]["code"] == "server_error"
            return

        assert any(event["type"] == "response.output_text.delta" for event in events)
        terminal = [event for event in events if event["type"] in {"response.completed", "response.failed", "error"}]
        assert terminal == events[-1:]
        assert terminal[0]["sequence_number"] == events[-2]["sequence_number"] + 1
        if failure == "emit":
            assert terminal[0]["type"] == "response.failed"
            assert terminal[0]["response"]["error"]["code"] == "server_error"
        else:
            assert terminal[0]["type"] == "response.completed"

        response_id = events[0]["response"]["id"]
        persisted = await client.get(f"/responses/{response_id}")
        assert persisted.json()["status"] == "completed"
        if background:
            cursor = events[-1 if failure == "close" else -2]["sequence_number"]
            replay = await asyncio.wait_for(
                client.get(f"/responses/{response_id}", params={"stream": "true", "starting_after": cursor}), 5
            )
            assert replay.status_code == 200
            replayed = [json.loads(line[6:]) for line in replay.text.splitlines() if line.startswith("data: ")]
            assert replayed == ([] if failure == "close" else terminal)
