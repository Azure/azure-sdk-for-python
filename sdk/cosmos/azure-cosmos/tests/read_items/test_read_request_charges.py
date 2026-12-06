# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Read-many and scan response charges on the local emulator."""

from contextlib import ExitStack
import json
import math
from urllib.parse import urlsplit

import pytest
import pytest_asyncio

from azure.cosmos import CosmosClient, PartitionKey
from azure.cosmos.aio import CosmosClient as AsyncCosmosClient
from azure.cosmos._helpers import _read_many
from config.settings import TestSettings
from .test_read_items_native import native_database  # pylint: disable=unused-import

pytestmark = [pytest.mark.cosmosEmulator, pytest.mark.asyncio]


@pytest.fixture(scope="module", autouse=True)
def local_emulator():
    """Skip these tests unless they run against the local emulator."""
    if urlsplit(TestSettings.host).hostname not in ("localhost", "127.0.0.1", "::1"):
        pytest.skip("environment-gap: requires the local emulator.")


@pytest.fixture(scope="module")
def charge_database(native_database):
    """Create containers with one partition, several partitions and no items."""
    with ExitStack() as cleanup:
        for name, throughput, count in (("ru-by-id", 400, 70), ("ru-scan-empty", 400, 0), ("ru-scan-multi", 12000, 70)):
            container = native_database.create_container(
                id=name, partition_key=PartitionKey(path="/id"), offer_throughput=throughput
            )
            cleanup.callback(native_database.delete_container, name)
            ranges = list(container.read_feed_ranges())
            if name == "ru-by-id":
                assert len(ranges) == 1
            if name == "ru-scan-multi":
                assert len(ranges) > 1
            for index in range(count):
                container.create_item({"id": str(index), "nested": [index], "text": "\u00e9"})
        yield native_database


@pytest_asyncio.fixture(params=[False, True], ids=["sync", "async"])
async def reader(request, charge_database):
    """Yield a sync or async database client."""
    if request.param:
        async with AsyncCosmosClient(TestSettings.host, TestSettings.masterKey, timeout=30) as client:
            yield client.get_database_client(charge_database.id), True
    else:
        with CosmosClient(TestSettings.host, TestSettings.masterKey, timeout=30) as client:
            yield client.get_database_client(charge_database.id), False


@pytest.mark.parametrize("container_id,pairs,page_size", [
    ("ru-by-id", [], None),
    ("ru-by-id", [("0", "0")], None),
    ("ru-by-id", [("missing", "missing")], None),
    ("items", [(str(i), "p") for i in range(3)], None),
    ("ru-by-id", [(str(i), str(i)) for i in range(3)], None),
    ("ru-by-id", [(str(i), str(i)) for i in range(3)], 1),
    ("items", [(str(i), "p") for i in range(70)], 4),
    ("ru-by-id", [(str(i), str(i)) for i in range(70)], None),
    ("ru-by-id", [(str(i), str(i)) for i in range(70)], 4),
    ("ru-by-id", [("2", "2"), ("0", "0"), ("2", "2"), ("missing", "missing")], None),
    ("ru-by-id", [("missing", "missing"), ("also-missing", "also-missing")], None),
])
async def test_read_many_aggregates_page_charges(reader, monkeypatch, container_id, pairs, page_size):
    """The request charge of read_items is the total of its page charges, and the
    response hook gets the final headers and items.
    """
    database, asynchronous = reader
    container = database.get_container_client(container_id)
    page_charges = []

    class CapturingAccumulator(_read_many.ResponseHeaderAccumulator):
        def __call__(self, headers, body):
            if "x-ms-request-charge" in headers:
                page_charges.append(float(headers["x-ms-request-charge"]))
            return super().__call__(headers, body)

    monkeypatch.setattr(_read_many, "ResponseHeaderAccumulator", CapturingAccumulator)
    previous = None
    for _ in range(2):
        page_charges.clear()
        hooks = []
        options = {"response_hook": lambda headers, body: hooks.append((dict(headers), list(body)))}
        if page_size is not None:
            options["max_item_count"] = page_size
        result = container.read_items(pairs, **options)
        result = await result if asynchronous else result
        headers = dict(result.get_response_headers())
        assert [row["id"] for row in result] == [item_id for item_id, _ in pairs if item_id.isdecimal()]
        assert hooks == ([(headers, list(result))] if pairs else [])
        assert "x-ms-continuation" not in headers
        if pairs:
            charge = float(headers["x-ms-request-charge"])
            assert math.isfinite(charge) and charge > 0
            if len(pairs) > 1:
                assert page_charges
            if page_charges:
                assert sum(page_charges) == pytest.approx(charge)
        else:
            assert headers == {}
        if previous is not None:
            assert list(result) == previous
        previous = list(result)


@pytest.mark.parametrize("container_id,count,page_size", [
    ("ru-scan-empty", 0, None), ("hpk", 1, None),
    ("items", 76, None), ("items", 76, 4), ("items", 76, 100),
    ("ru-by-id", 70, None), ("ru-by-id", 70, 1), ("ru-by-id", 70, 4), ("ru-by-id", 70, 100),
    ("ru-scan-multi", 70, None), ("ru-scan-multi", 70, 4), ("ru-scan-multi", 70, 100),
])
async def test_scan_hooks_report_charges_and_documents(reader, container_id, count, page_size):
    """When reading all items or querying, the response hook gets a positive charge and the items of every page."""
    database, asynchronous = reader
    container = database.get_container_client(container_id)
    previous = None
    for use_query in (False, True, False, True):
        charges, hook_rows = [], []

        def hook(headers, body):
            charge = float(headers["x-ms-request-charge"])
            assert math.isfinite(charge) and charge > 0
            charges.append(charge)
            rows = body["Documents"] if isinstance(body, dict) else body
            assert isinstance(rows, list) and all(isinstance(row, dict) for row in rows)
            hook_rows.extend(rows)

        options = {"response_hook": hook}
        if page_size is not None:
            options["max_item_count"] = page_size
        pager = (container.query_items("SELECT * FROM c", enable_cross_partition_query=True, **options)
                 if use_query else container.read_all_items(**options))
        if asynchronous:
            rows = [row async for page in pager.by_page() async for row in page]
        else:
            rows = [row for page in pager.by_page() for row in page]
        rows.sort(key=lambda row: json.dumps(row, sort_keys=True))
        assert len(rows) == count and charges
        assert sorted(hook_rows, key=lambda row: json.dumps(row, sort_keys=True)) == rows
        if previous is not None:
            assert rows == previous
        previous = rows
