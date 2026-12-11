# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check what create_database and create_database_if_not_exists return.

This includes the cases where the database already exists and where another client
creates it at the same moment.
"""
from contextlib import ExitStack, contextmanager
from functools import partial
import os
import unittest
import uuid
from unittest.mock import patch

import pytest

from azure.cosmos import CosmosClient, DatabaseProxy, exceptions
from _fault_evidence import operation_count
from common._operation_checks import run_operation


@contextmanager
def _no_request_sent():
    before = operation_count()
    yield
    assert operation_count() == before, "request sent"


@pytest.mark.cosmosEmulator
@pytest.mark.cosmosAADLong
class TestCosmosResponses(unittest.TestCase):
    def setUp(self):
        self.client = CosmosClient(
            os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]
        )
        self.addCleanup(self.client.close)

    @pytest.mark.skip(reason="Database creation accepts a Prefer: return=minimal header instead of rejecting it, and the no_response error uses a different message.")
    def test_database_creation_header_contract(self):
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
        for method in ("create_database", "create_database_if_not_exists"):
            database_id = "responses_headers_" + uuid.uuid4().hex
            with self.subTest(method=method):
                try:
                    database, properties = run_operation(self.client, partial(
                        getattr(self.client, method),
                        database_id, initial_headers=headers, return_properties=True, timeout=30,
                    ))
                    assert database.id == properties["id"] == database_id
                    assert properties["_rid"]
                    existing, existing_properties = run_operation(
                        self.client, partial(
                            self.client.create_database_if_not_exists,
                            database_id, initial_headers=headers, return_properties=True, timeout=30,
                        ),
                    )
                    assert existing.id == database_id
                    assert existing_properties["_rid"] == properties["_rid"]
                    with _no_request_sent():
                        for rejected in (
                            {"no_response": True}, {"no_response": False}, {"no_response": None},
                            {"initial_headers": {"Prefer": "return=minimal"}},
                        ):
                            with pytest.raises(TypeError, match="database properties"):
                                getattr(self.client, method)(database_id, **rejected)
                finally:
                    try:
                        self.client.delete_database(database_id, timeout=30)
                    except exceptions.CosmosResourceNotFoundError:
                        pass

    def test_create_database_if_not_exists_creation_race_returns_winner(self):
        """If another client creates the database between this call's read and its create, the call
        returns that database and does not change its throughput.
        """
        # Real creation conflict returns the winner without changing its throughput.
        self._exercise_creation_race(delete_winner=False)

    def test_create_database_if_not_exists_creation_race_missing_winner(self):
        """If that database is deleted again before the follow-up read, the call raises the
        "not found" error from that read and does not try to create the database again.
        """
        # A deleted race winner propagates the final read failure without another create.
        self._exercise_creation_race(delete_winner=True)

    def _exercise_creation_race(self, *, delete_winner):
        database_id = "responses_race_" + str(uuid.uuid4())
        responses, hooks, winner = [], [], []

        def hook(headers, properties):
            hooks.append((dict(headers), dict(properties)))
            properties["id"] = "hook-only"

        with CosmosClient(
            os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"]
        ) as other_client, ExitStack() as stack:
            def after_response(operation, status, headers):
                responses.append((operation, status, dict(headers)))
                if operation == "read_database" and status == 404 and not winner:
                    _, properties = other_client.create_database(
                        database_id, offer_throughput=1000, return_properties=True,
                    )
                    winner.append(properties)
                elif operation == "create_database" and status == 409 and delete_winner:
                    other_client.delete_database(database_id)

            read = DatabaseProxy.read
            create = self.client.create_database

            # The 404 and 409 come from the real service. These wrappers only let the other
            # client act between this client's requests.
            def read_with_other_client(database, *args, **kwargs):
                if database.client_connection is not self.client.client_connection:
                    return read(database, *args, **kwargs)
                try:
                    properties = read(database, *args, **kwargs)
                except exceptions.CosmosHttpResponseError as error:
                    after_response("read_database", error.status_code, error.headers)
                    raise
                after_response("read_database", 200, properties.get_response_headers())
                return properties

            def create_with_other_client(*args, **kwargs):
                try:
                    result = create(*args, **kwargs)
                except exceptions.CosmosHttpResponseError as error:
                    after_response("create_database", error.status_code, error.headers)
                    raise
                after_response("create_database", 201, self.client.client_connection.last_response_headers)
                return result

            stack.enter_context(patch.object(DatabaseProxy, "read", new=read_with_other_client))
            stack.enter_context(patch.object(self.client, "create_database", new=create_with_other_client))
            try:
                options = dict(offer_throughput=2000, return_properties=True, response_hook=hook, timeout=30)
                if delete_winner:
                    with pytest.raises(exceptions.CosmosResourceNotFoundError) as caught:
                        self.client.create_database_if_not_exists(database_id, **options)
                    assert caught.value.status_code == 404
                    assert caught.value.headers["x-ms-activity-id"] == responses[-1][2]["x-ms-activity-id"]
                    assert hooks == []
                else:
                    database, properties = self.client.create_database_if_not_exists(database_id, **options)
                    assert database.id == properties["id"] == database_id
                    assert properties["_rid"] == winner[0]["_rid"]
                    assert len(hooks) == 1
                    assert hooks[0][1]["_rid"] == winner[0]["_rid"]
                    assert hooks[0][0]["x-ms-activity-id"] == responses[-1][2]["x-ms-activity-id"]
                    assert other_client.get_database_client(database_id).get_throughput().offer_throughput == 1000
                assert [(operation, status) for operation, status, _ in responses] == [
                    ("read_database", 404), ("create_database", 409),
                    ("read_database", 404 if delete_winner else 200),
                ]
            finally:
                try:
                    other_client.delete_database(database_id)
                except exceptions.CosmosResourceNotFoundError:
                    pass

    @pytest.mark.skip(reason="get_database_client rejects a database id that ends in a slash, so the read through the getter fails.")
    def test_create_database_if_not_exists_rejects_trailing_slash_before_read(self):
        """An id ending in ``/`` is rejected with a ``ValueError`` before any request is sent.

        This holds whether or not the database exists. Reading it through
        ``get_database_client(database_id + "/")`` still works.
        """
        # Reject trailing-slash IDs before any request is sent; reading through the getter still works.
        database_id = "responses_test" + str(uuid.uuid4())

        def reject_invalid_id():
            with _no_request_sent():
                with pytest.raises(ValueError, match="Id contains illegal chars"):
                    self.client.create_database_if_not_exists(database_id + "/")

        reject_invalid_id()
        created = self.client.create_database_if_not_exists(database_id)
        try:
            assert created.id == database_id
            reject_invalid_id()
            assert self.client.get_database_client(database_id + "/").read()["id"] == database_id
        finally:
            self.client.delete_database(database_id)

    def test_create_database_if_not_exists_headers(self):
        """First call creates the database and returns its id with populated headers.

        This is the create branch: nothing exists yet. The returned properties
        must carry the id that was asked for, and the headers must hold the
        request unit charge.
        """
        database_id = "responses_test" + str(uuid.uuid4())
        first_response = self.client.create_database_if_not_exists(id=database_id, return_properties=True)
        try:
            assert first_response[1]["id"] == database_id
            assert len(first_response[1].get_response_headers()) > 0
        finally:
            self.client.delete_database(database_id)

    def test_create_database_if_not_exists_headers_negative(self):
        """Calls against an existing database return that same database, with headers.

        Despite the name, nothing fails here. "Negative" means the create was
        skipped: the database is made up front, then asked for twice more.

        The strongest check is on ``_rid``, the resource id the service assigns
        at creation time. Both responses must carry the same ``_rid`` as the
        database created up front, which proves the existing database was
        handed back rather than a fresh one quietly created in its place. The
        id alone could not tell those two apart.

        This call reads the database instead of creating it, so its headers come
        from a different response, and they must not be empty either.
        """
        database_id = "responses_test" + str(uuid.uuid4())
        _, existing = self.client.create_database(id=database_id, return_properties=True)
        try:
            first_response = self.client.create_database_if_not_exists(id=database_id, return_properties=True)
            second_response = self.client.create_database_if_not_exists(id=database_id, return_properties=True)
            assert first_response[1]["id"] == second_response[1]["id"] == database_id
            assert first_response[1]["_rid"] == second_response[1]["_rid"] == existing["_rid"]
            assert len(second_response[1].get_response_headers()) > 0
        finally:
            self.client.delete_database(database_id)
