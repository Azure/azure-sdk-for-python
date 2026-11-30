# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
# Rust behavior test
"""create_container raises CosmosResourceExistsError (status 409) when the container ID is already taken."""

from __future__ import annotations

import os
import uuid

import pytest

from azure.cosmos import CosmosClient, exceptions
from azure.cosmos.partition_key import PartitionKey
from common._rust_checks import run_on_rust

pytestmark = pytest.mark.cosmosLong


def _create_client():
    return CosmosClient(
        os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"], _backend="rust"
    )


@pytest.fixture(scope="module")
def database_id():
    """A new database shared by the tests in this file.

    It is deleted, with everything in it, after they finish.
    """
    name = "create_container_conflict_" + uuid.uuid4().hex[:8]
    with _create_client() as client:
        try:
            client.create_database(id=name)
            yield name
        finally:
            try:
                client.delete_database(name)
            except exceptions.CosmosResourceNotFoundError:
                pass


def test_create_existing_container_raises_conflict_rust(database_id):
    """Creating a container whose id is already taken raises CosmosResourceExistsError with status 409."""
    taken_id = "already_taken_" + uuid.uuid4().hex[:8]
    with _create_client() as client:
        database = client.get_database_client(database_id)
        database.create_container(
            id=taken_id, partition_key=PartitionKey(path="/pk", kind="Hash")
        )

        with pytest.raises(exceptions.CosmosResourceExistsError) as raised:
            run_on_rust(
                client,
                lambda: database.create_container(
                    id=taken_id, partition_key=PartitionKey(path="/pk", kind="Hash")
                ),
            )

    assert raised.value.status_code == 409
