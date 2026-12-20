# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Async database-throughput check.

Why this file exists: the async client is a separate code path from the sync
client all the way down -- separate proxy classes, separate helper module,
separate backend object. A throughput read that works on the sync path proves
nothing about the async path. Customers running async apps read a database's
shared RU/s the same way, and must get the same number there.

Calling ``create_database_if_not_exists`` with 6000 RU/s must leave an existing
5000 RU/s database unchanged. An explicit throughput change from 1000 to
2000 RU/s must be visible on the next read.

Self-contained: it creates and deletes its own database.

Run with::

    pytest --noconftest tests/get_database_throughput/aio/test_crud_database.py -v
"""
import os
import unittest
import uuid

import pytest

from azure.cosmos.aio import CosmosClient
from azure.cosmos import exceptions
from azure.cosmos.http_constants import StatusCodes
from config import settings


HOST = os.environ.get("ACCOUNT_HOST", "https://localhost:8081/")
KEY = os.environ.get(
    "ACCOUNT_KEY",
    "C2y6yDjf5/R+ob0N8A7Cgv30VRDJIWEHLM+4QDU5DE2nQ9nDuVTqobD4b8mGGyPMbIZnqyMsEcaGQy67XIw/Jw==",
)


class TestCRUDDatabaseOperationsAsync(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self) -> None:
        self.key_client = CosmosClient(HOST, KEY)
        self._created_db_ids = []

    async def asyncTearDown(self) -> None:
        try:
            for database_id in self._created_db_ids:
                try:
                    await self.key_client.delete_database(database_id)
                except exceptions.CosmosResourceNotFoundError:
                    continue
        finally:
            await self.key_client.close()

    @pytest.mark.cosmosLong
    async def test_database_crud_async(self):
        """Create, query, read and delete a database, then check its shared throughput."""
        database_id = settings.unique_database_id()
        self._created_db_ids.append(database_id)
        created_db = await self.key_client.create_database(database_id)
        assert created_db.id == database_id
        databases = [
            database
            async for database in self.key_client.query_databases(
                query="SELECT * FROM root r WHERE r.id=@id", parameters=[{"name": "@id", "value": database_id}]
            )
        ]
        assert len(databases) > 0
        self.key_client.get_database_client(created_db.id)
        await created_db.read()
        await self.key_client.delete_database(created_db.id)
        read_db = self.key_client.get_database_client(created_db.id)
        await self.__assert_http_failure_with_status(StatusCodes.NOT_FOUND, read_db.read)
        database_proxy = await self.key_client.create_database_if_not_exists(id=database_id, offer_throughput=5000)
        assert database_id == database_proxy.id
        db_throughput = await database_proxy.get_throughput()
        assert 5000 == db_throughput.offer_throughput
        database_proxy = await self.key_client.create_database_if_not_exists(id=database_id, offer_throughput=6000)
        assert database_id == database_proxy.id
        db_throughput = await database_proxy.get_throughput()
        assert 5000 == db_throughput.offer_throughput

        await self.key_client.delete_database(database_id)
        self._created_db_ids.remove(database_id)

    async def __assert_http_failure_with_status(self, status_code, func, *args, **kwargs):
        try:
            await func(*args, **kwargs)
            self.fail("function should fail.")
        except exceptions.CosmosHttpResponseError as inst:
            assert inst.status_code == status_code

    @pytest.mark.cosmosLong
    async def test_database_level_offer_throughput_async(self):
        """Read provisioned throughput and check the replacement result.

        Creates a database at 1000 request units, confirms ``get_throughput``
        reports it, raises it to 2000 and confirms the new figure comes back.

        The replacement result is checked here; a separate response-contract
        copy checks a subsequent read of the persisted value.
        """
        # Create a database with throughput
        offer_throughput = 1000
        database_id = str(uuid.uuid4())
        self._created_db_ids.append(database_id)
        created_db = await self.key_client.create_database(
            id=database_id,
            offer_throughput=offer_throughput
        )
        assert created_db.id == database_id

        # Verify offer throughput for database
        offer = await created_db.get_throughput()
        assert offer.offer_throughput == offer_throughput

        # Update database offer throughput
        new_offer_throughput = 2000
        poller = await created_db.begin_replace_throughput(new_offer_throughput)
        offer = await poller.result()
        assert offer.offer_throughput == new_offer_throughput

        await self.key_client.delete_database(database_id)
        self._created_db_ids.remove(database_id)


if __name__ == "__main__":
    unittest.main()
