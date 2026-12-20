# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""A shared database layout for the read_items and query_items live tests."""

import uuid
from contextlib import contextmanager

from azure.cosmos import CosmosClient, PartitionKey
from azure.cosmos.partition_key import NonePartitionKeyValue
from config.settings import TestSettings


@contextmanager
def items_database():
    """Create a database with an ``items`` container (76 items) and an ``hpk`` container (1 item).

    ``items`` holds 70 items in partition ``"p"`` plus six items with the id ``"typed"``
    whose keys are True, 1, False, 0, None and a missing key.
    """
    with items_database_with_documents() as (database, _):
        yield database


@contextmanager
def items_database_with_documents():
    with CosmosClient(TestSettings.host, TestSettings.masterKey, timeout=30) as client:
        database = client.create_database("read-many-items-" + uuid.uuid4().hex)
        try:
            container = database.create_container(id="items", partition_key=PartitionKey(path="/pk"))
            items = [{"id": str(index), "pk": "p", "nested": [index], "text": "\u00e9"} for index in range(70)]
            items.extend({"id": "typed", "pk": key} for key in (True, 1, False, 0, None))
            items.append({"id": "typed"})
            saved = [container.create_item(item, no_response=False) for item in items]
            hpk = database.create_container(
                id="hpk", partition_key=PartitionKey(path=["/tenant", "/user"], kind="MultiHash")
            )
            hierarchical = hpk.create_item({"id": "a", "tenant": "t", "user": "u"}, no_response=False)
            yield database, {"items": saved, "hpk": [hierarchical]}
        finally:
            client.delete_database(database.id)


def key_identity(value):
    """Tell apart partition key values that compare equal in Python, such as True and 1."""
    if value is NonePartitionKeyValue:
        return ("missing",)
    return (type(value).__name__, value)
