# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------

import asyncio
from io import BytesIO
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest

from azure.storage.blob import BlobClient
from azure.storage.blob.aio import BlobClient as AsyncBlobClient


class ShortWriter(BytesIO):
    """Accept at most two bytes per write, as a raw stream may do."""

    def write(self, data):
        return super().write(data[:2])


def download_range(**kwargs):
    data = b"abcdefghijklmn"
    start, end = map(int, kwargs["range"].removeprefix("bytes=").split("-"))
    chunk = data[start : end + 1]
    response = MagicMock(content_length=len(chunk))
    response.properties.content_range = f"bytes {start}-{start + len(chunk) - 1}/{len(data)}"
    response.response.headers = {}
    response.response.is_stream_consumed = False
    response.__iter__.return_value = [chunk]
    response.__aiter__.return_value = [chunk]
    return None, response


@pytest.mark.parametrize("concurrency", [1, 2])
def test_readinto_retries_short_writes(concurrency):
    client = BlobClient(
        "https://account.blob.core.windows.net", "container", "blob", max_single_get_size=5, max_chunk_get_size=4
    )
    client._client.blob.download = Mock(side_effect=download_range)
    downloader = client.download_blob(max_concurrency=concurrency)
    assert downloader.read(1) == b"a"
    target = ShortWriter()
    target.write(b">")

    assert downloader.readinto(target) == 13
    assert target.getvalue() == b">bcdefghijklmn"
    assert downloader.readinto(target) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("concurrency", [1, 2])
async def test_readinto_retries_short_writes_async(concurrency):
    client = AsyncBlobClient(
        "https://account.blob.core.windows.net", "container", "blob", max_single_get_size=5, max_chunk_get_size=4
    )
    client._client.blob.download = AsyncMock(side_effect=download_range)
    downloader = await client.download_blob(max_concurrency=concurrency)
    assert await downloader.read(1) == b"a"
    target = ShortWriter()
    target.write(b">")

    assert await downloader.readinto(target) == 13
    assert target.getvalue() == b">bcdefghijklmn"
    assert await downloader.readinto(target) == 0


@pytest.mark.parametrize("written", [0, None, -1, 15])
def test_readinto_rejects_invalid_write_counts(written):
    client = BlobClient("https://account.blob.core.windows.net", "container", "blob")
    client._client.blob.download = Mock(side_effect=download_range)
    downloader = client.download_blob()
    target = Mock()
    target.write.return_value = written

    with pytest.raises(OSError):
        downloader.readinto(target)
    target.write.assert_called_once_with(b"abcdefghijklmn")


@pytest.mark.asyncio
async def test_readinto_cancels_pending_ranges_on_write_failure():
    started = asyncio.Event()
    delayed = None

    async def download(**kwargs):
        nonlocal delayed
        if kwargs["range"] == "bytes=5-8":
            await started.wait()
        elif kwargs["range"] == "bytes=9-12":
            delayed = asyncio.current_task()
            started.set()
            await asyncio.Event().wait()
        return download_range(**kwargs)

    class StalledWriter(BytesIO):
        def write(self, data):
            if self.tell() == 5:
                return 0
            return super().write(data)

    client = AsyncBlobClient(
        "https://account.blob.core.windows.net", "container", "blob", max_single_get_size=5, max_chunk_get_size=4
    )
    client._client.blob.download = AsyncMock(side_effect=download)
    downloader = await client.download_blob(max_concurrency=2)
    target = StalledWriter()
    try:
        with pytest.raises(BlockingIOError):
            await asyncio.wait_for(downloader.readinto(target), timeout=5)
        assert delayed.cancelled()
        assert target.getvalue() == b"abcde"
    finally:
        if delayed is not None and not delayed.done():
            delayed.cancel()
            await asyncio.gather(delayed, return_exceptions=True)
