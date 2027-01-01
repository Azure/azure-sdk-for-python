# --------------------------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.
# --------------------------------------------------------------------------------------------
"""max_wait_time must be kept when the system clock is set back while events are waiting."""
import asyncio
import time
from unittest.mock import AsyncMock, Mock, patch

import pytest
from azure.eventhub import EventData
from azure.eventhub.aio._buffered_producer._buffered_producer_async import BufferedProducer
from azure.eventhub.aio._transport._pyamqp_transport_async import PyamqpTransportAsync


@pytest.mark.asyncio
async def test_buffered_producer_sends_after_clock_set_back_async():
    sent = asyncio.Event()

    async def send(*args, **kwargs):
        sent.set()

    producer = BufferedProducer(
        Mock(send=send, close=AsyncMock()),
        "0",
        AsyncMock(),
        AsyncMock(),
        1024 * 1024,
        amqp_transport=PyamqpTransportAsync,
        max_buffer_length=10,
        max_wait_time=0.1,
    )
    real_time = time.time
    await producer.start()
    await producer.put_events(EventData("a"))
    with patch("time.time", lambda: real_time() - 3600):
        try:
            await asyncio.wait_for(sent.wait(), 5)
        finally:
            await producer.stop(flush=False)


@pytest.mark.asyncio
async def test_receive_batch_calls_back_after_clock_set_back_async():
    called = asyncio.Event()

    async def on_event_received(events):
        called.set()

    consumer = Mock(
        _callback_task_run=True,
        _message_buffer=[],
        _message_buffer_lock=asyncio.Lock(),
        _on_event_received=on_event_received,
        _open=AsyncMock(),
        _handler=Mock(do_work_async=AsyncMock(return_value=True)),
    )
    consumer._client._config.max_retries = 0
    real_time = time.time
    receive = asyncio.create_task(PyamqpTransportAsync.receive_messages_async(consumer, True, 300, 0.3))
    await asyncio.sleep(0.1)
    with patch("time.time", lambda: real_time() - 3600):
        try:
            await asyncio.wait_for(called.wait(), 5)
        finally:
            consumer._callback_task_run = False
            await receive
