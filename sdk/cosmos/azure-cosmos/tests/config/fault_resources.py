# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""A live database and container fixture shared by the fault tests."""

import os
import uuid

import pytest

from azure.cosmos import PartitionKey, exceptions
from config import clients, resources
from config.diagnostics import emit


@pytest.fixture
def owned_target(request):
    """Create a new database and container for one test, then delete them.

    Requires ACCOUNT_HOST and ACCOUNT_KEY. The fixture first checks that the
    database does not exist yet. If the create reports that it already exists,
    ownership is uncertain: leave it untouched and try a fresh name. Stop after
    three conflicting creates. Only setup is retried, never the test itself.
    """
    endpoint, key = os.environ.get("ACCOUNT_HOST"), os.environ.get("ACCOUNT_KEY")
    if not endpoint or not key:
        pytest.fail("Set ACCOUNT_HOST and ACCOUNT_KEY to an isolated test account")
    container_id = "orders_" + uuid.uuid4().hex
    with clients.create_fault_setup_client(endpoint, key) as client:
        for attempt in range(3):
            database_id = "fault_create_" + uuid.uuid4().hex
            with pytest.raises(exceptions.CosmosResourceNotFoundError) as absent:
                client.get_database_client(database_id).read()
            assert absent.value.status_code == 404
            emit("owned_database", database_id=database_id, nodeid=request.node.nodeid)
            database = None
            cleanup_allowed = True
            try:
                try:
                    database = resources.create_owned_database(client, id=database_id)
                except exceptions.CosmosResourceExistsError as error:
                    cleanup_allowed = False
                    emit(
                        "ownership_conflict", database_id=database_id, attempt=attempt + 1,
                        status=error.status_code, substatus=error.sub_status,
                        activity_id=error.headers.get("x-ms-activity-id"),
                    )
                    if error.status_code != 409 or attempt == 2:
                        raise
                    continue
                container = resources.create_owned_container(
                    database, id=container_id, partition_key=PartitionKey("/pk"),
                )
                yield database_id, container
                return
            finally:
                if cleanup_allowed:
                    try:
                        resources.retry_control_plane(client.delete_database, database_id)
                    except exceptions.CosmosResourceNotFoundError as error:
                        if database is not None or error.status_code != 404:
                            raise
                    with pytest.raises(exceptions.CosmosResourceNotFoundError) as absent:
                        client.get_database_client(database_id).read()
                    assert absent.value.status_code == 404
                    emit("cleanup", database_id=database_id, status=404)
