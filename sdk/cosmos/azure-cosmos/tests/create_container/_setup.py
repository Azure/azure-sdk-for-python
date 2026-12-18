# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Shared setup for the create_container tests.

Each test gets a new database, which is deleted afterwards.
"""

import unittest
import uuid

from azure.cosmos import exceptions
from common._operation_checks import run_operation, run_operation_async
from config.clients import create_setup_client, create_setup_client_async
from config.settings import TestSettings


class SyncCreationCase(unittest.TestCase):
    """Give each test a new database and delete it afterwards."""

    def _create_client(self):
        """Create the client. Tests can override this to use a different account."""
        return create_setup_client()

    def setUp(self):
        self.host = TestSettings.host
        self.client = self._create_client()
        self.addCleanup(self.client.close)
        self._database_id = "create_container_" + uuid.uuid4().hex
        self.addCleanup(self._delete_owned_database)
        # The tests use different names for the same database, so set all of them.
        self.test_db = self.test_database = self.databaseForTest = (
            self.client.create_database(self._database_id)
        )
        # Check that every create_container call sends a request to the service.
        create = self.test_db.create_container

        def guarded_create(*args, **kwargs):
            return run_operation(self.client, lambda: create(*args, **kwargs))

        self.test_db.create_container = guarded_create

    def _delete_owned_database(self):
        try:
            self.client.delete_database(self._database_id)
        except exceptions.CosmosResourceNotFoundError:
            pass


class AsyncCreationCase(unittest.IsolatedAsyncioTestCase):
    """Async version of SyncCreationCase."""

    def _create_client(self):
        """Create the client. Tests can override this to use a different account."""
        return create_setup_client_async()

    async def asyncSetUp(self):
        self.host = TestSettings.host
        self.client = self._create_client()
        self.addAsyncCleanup(self.client.close)
        await self.client.__aenter__()
        self._database_id = "create_container_async_" + uuid.uuid4().hex
        self.addAsyncCleanup(self._delete_owned_database)
        # The tests use different names for the same database, so set all of them.
        self.test_db = self.test_database = self.database_for_test = (
            await self.client.create_database(self._database_id)
        )
        # Check that every create_container call sends a request to the service.
        create = self.test_db.create_container

        async def guarded_create(*args, **kwargs):
            return await run_operation_async(self.client, lambda: create(*args, **kwargs))

        self.test_db.create_container = guarded_create

    async def _delete_owned_database(self):
        try:
            await self.client.delete_database(self._database_id)
        except exceptions.CosmosResourceNotFoundError:
            pass
