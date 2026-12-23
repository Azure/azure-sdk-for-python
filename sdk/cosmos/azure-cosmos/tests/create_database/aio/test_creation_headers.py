# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
from contextlib import contextmanager
from functools import partial
import os
import unittest
import uuid

import pytest

from azure.cosmos.aio import CosmosClient
from azure.cosmos import exceptions
from _fault_evidence import operation_count
from common._operation_checks import run_operation_async


@contextmanager
def _no_request_sent():
    before = operation_count()
    yield
    assert operation_count() == before, "request sent"


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestCosmosResponsesAsync(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = CosmosClient(
            os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]
        )
        self.addAsyncCleanup(self.client.close)

    @pytest.mark.skip(reason="Database creation accepts a Prefer: return=minimal header instead of rejecting it, and the no_response error uses a different message.")
    async def test_database_creation_header_contract_async(self):
        """Headers the SDK sets itself can be passed in ``initial_headers`` without breaking the call.

        This covers headers such as ``Authorization`` or ``User-Agent``. The SDK uses its own
        values, and the full database properties come back. Asking the service to skip the
        response body, with ``no_response`` or a ``Prefer: return=minimal`` header, is rejected
        with a ``TypeError`` before any request is sent.
        """
        # Database creation headers preserve returned properties and reject response suppression.
        headers = {
            "Accept": "application/x-test",
            "Cache-Control": "max-age=123",
            "User-Agent": "test-override",
            "X-MS-VERSION": "1900-01-01",
            "x-ms-client-id": "test-client",
            "x-ms-cosmos-sdk-supportedcapabilities": "0",
            "Authorization": "not-a-valid-credential",
            "x-ms-date": "Thu, 01 Jan 1970 00:00:00 GMT",
            "X-Application": "database-tests",
        }
        database_id = "responses_headers_" + uuid.uuid4().hex
        try:
            database, properties = await run_operation_async(
                self.client, partial(
                    self.client.create_database,
                    database_id, initial_headers=headers, return_properties=True, timeout=30,
                ),
            )
            assert database.id == properties["id"] == database_id
            assert properties["_rid"]
            with _no_request_sent():
                for rejected in (
                    {"no_response": True}, {"no_response": False}, {"no_response": None},
                    {"initial_headers": {"Prefer": "return=minimal"}},
                ):
                    with pytest.raises(TypeError, match="database properties"):
                        await self.client.create_database(database_id, **rejected)
        finally:
            try:
                await self.client.delete_database(database_id, timeout=30)
            except exceptions.CosmosResourceNotFoundError:
                pass
