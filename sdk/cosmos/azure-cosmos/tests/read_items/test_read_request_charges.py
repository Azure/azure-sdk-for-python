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
from azure.cosmos._backend import _read_many
from azure.cosmos.partition_key import NonePartitionKeyValue
from config.settings import TestSettings
from ._items_database import items_database_with_documents, key_identity

pytestmark = [pytest.mark.cosmosEmulator, pytest.mark.asyncio]


@pytest.fixture(scope="module", autouse=True)
def local_emulator():
    """Skip these tests unless they run against the local emulator."""
    if urlsplit(TestSettings.host).hostname not in ("localhost", "127.0.0.1", "::1"):
        pytest.skip("environment-gap: requires the local emulator.")


@pytest.fixture(scope="module")
def charge_database():
    """Create containers with one partition, several partitions and no items."""
    with items_database_with_documents() as (read_database, documents), ExitStack() as cleanup:
        for name, throughput, count in (("ru-by-id", 400, 70), ("ru-scan-empty", 400, 0), ("ru-scan-multi", 12000, 70)):
            container = read_database.create_container(
                id=name, partition_key=PartitionKey(path="/id"), offer_throughput=throughput
            )
            cleanup.callback(read_database.delete_container, name)
            ranges = list(container.read_feed_ranges())
            if name == "ru-by-id":
                assert len(ranges) == 1
            if name == "ru-scan-multi":
                assert len(ranges) > 1
            documents[name] = [
                container.create_item({"id": str(index), "nested": [index], "text": "\u00e9"}, no_response=False)
                for index in range(count)
            ]
        yield read_database, documents


@pytest_asyncio.fixture(params=[False, True], ids=["sync", "async"])
async def reader(request, charge_database):
    """Yield a sync or async database client."""
    database, documents = charge_database
    if request.param:
        async with AsyncCosmosClient(TestSettings.host, TestSettings.masterKey, timeout=30) as client:
            yield client.get_database_client(database.id), True, documents
    else:
        with CosmosClient(TestSettings.host, TestSettings.masterKey, timeout=30) as client:
            yield client.get_database_client(database.id), False, documents


def _sorted_documents(rows):
    return sorted(json.dumps(row, sort_keys=True) for row in rows)


@pytest.mark.parametrize("container_id,pairs,page_size", [
    ("ru-by-id", [], None),
    ("ru-by-id", [("0", "0")], None),
    ("ru-by-id", [("missing", "missing")], None),
    ("items", [(str(i), "p") for i in range(3)], None),
    ("items", [("typed", True), ("typed", 1), ("typed", True), ("0", "wrong")], None),
    ("ru-by-id", [(str(i), str(i)) for i in range(3)], None),
    ("ru-by-id", [(str(i), str(i)) for i in range(3)], 1),
    ("items", [(str(i), "p") for i in range(70)], 4),
    ("ru-by-id", [(str(i), str(i)) for i in range(70)], None),
    ("ru-by-id", [(str(i), str(i)) for i in range(70)], 4),
    ("ru-by-id", [("2", "2"), ("0", "0"), ("2", "2"), ("missing", "missing")], None),
    ("ru-by-id", [("missing", "missing"), ("also-missing", "also-missing")], None),
])
async def test_read_many_aggregates_page_charges(reader, monkeypatch, container_id, pairs, page_size):
    """The request charge of read_items is the total of its page charges."""
    database, asynchronous, documents = reader
    container = database.get_container_client(container_id)
    page_charges = []

    consume = _read_many.ReadManyRequest.consume

    def capturing_consume(self, response):
        if "x-ms-request-charge" in response.headers:
            page_charges.append(float(response.headers["x-ms-request-charge"]))
        return consume(self, response)

    monkeypatch.setattr(_read_many.ReadManyRequest, "consume", capturing_consume)
    selected = {(item_id, key_identity(key)) for item_id, key in pairs}
    key_field = "pk" if container_id == "items" else "id"
    expected = _sorted_documents(
        row for row in documents[container_id]
        if (row["id"], key_identity(row.get(key_field, NonePartitionKeyValue))) in selected
    )
    for _ in range(2):
        page_charges.clear()
        options = {}
        if page_size is not None:
            options["max_item_count"] = page_size
        result = container.read_items(pairs, **options)
        result = await result if asynchronous else result
        headers = dict(result.get_response_headers())
        assert _sorted_documents(result) == expected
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


@pytest.mark.parametrize("container_id,count,page_size", [
    ("ru-scan-empty", 0, None), ("hpk", 1, None),
    ("items", 76, None), ("items", 76, 4), ("items", 76, 100),
    ("ru-by-id", 70, None), ("ru-by-id", 70, 1), ("ru-by-id", 70, 4), ("ru-by-id", 70, 100),
    ("ru-scan-multi", 70, None), ("ru-scan-multi", 70, 4), ("ru-scan-multi", 70, 100),
])
async def test_scan_pages_report_charges(reader, container_id, count, page_size):
    """Every query page reports a positive request charge."""
    database, asynchronous, documents = reader
    container = database.get_container_client(container_id)
    charges, rows = [], []
    options = {}
    if page_size is not None:
        options["max_item_count"] = page_size
    pager = container.query_items("SELECT * FROM c", **options)
    if asynchronous:
        async for page in pager.by_page():
            rows.extend([row async for row in page])
            charges.append(float(pager.get_response_headers()["x-ms-request-charge"]))
    else:
        for page in pager.by_page():
            rows.extend(page)
            charges.append(float(pager.get_response_headers()["x-ms-request-charge"]))
    assert all(math.isfinite(charge) and charge > 0 for charge in charges)
    assert all(isinstance(row, dict) for row in rows)
    assert len(rows) == count
    assert _sorted_documents(rows) == _sorted_documents(documents[container_id])
    if count:
        assert charges
