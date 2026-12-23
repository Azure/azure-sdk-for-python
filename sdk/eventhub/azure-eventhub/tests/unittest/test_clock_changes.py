# --------------------------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.
# --------------------------------------------------------------------------------------------
"""max_wait_time must be kept when the system clock is set back while events are waiting."""
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import Mock, patch

from azure.eventhub import EventData
from azure.eventhub._buffered_producer._buffered_producer import BufferedProducer
from azure.eventhub._consumer import EventHubConsumer
from azure.eventhub._transport._pyamqp_transport import PyamqpTransport


def test_buffered_producer_sends_after_clock_set_back():
    sent = Event()
    producer = BufferedProducer(
        Mock(send=lambda *args, **kwargs: sent.set()),
        "0",
        Mock(),
        Mock(),
        1024 * 1024,
        executor=ThreadPoolExecutor(1),
        amqp_transport=PyamqpTransport,
        max_buffer_length=10,
        max_wait_time=0.1,
    )
    real_time = time.time
    producer.start()
    producer.put_events(EventData("a"))
    with patch("time.time", lambda: real_time() - 3600):
        try:
            assert sent.wait(5)
        finally:
            producer.stop(flush=False)


def test_receive_batch_returns_after_clock_set_back():
    received = []
    consumer = EventHubConsumer.__new__(EventHubConsumer)
    consumer._client = Mock(_config=Mock(max_retries=0))
    consumer._handler = Mock()
    consumer._open = lambda: True
    consumer._prefetch = 300
    consumer._receive_start_time = None
    consumer._message_buffer = ["a"]
    consumer._next_message_in_buffer = lambda: consumer._message_buffer.pop(0)
    consumer._on_event_received = received.extend

    real_time = time.time
    consumer.receive(batch=True, max_batch_size=300, max_wait_time=0.1)
    assert not received
    time.sleep(0.2)
    with patch("time.time", lambda: real_time() - 3600):
        consumer.receive(batch=True, max_batch_size=300, max_wait_time=0.1)
    assert received == ["a"]
