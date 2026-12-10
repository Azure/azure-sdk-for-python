# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

from types import SimpleNamespace

import pytest

from azure.cosmos import ContainerProxy
from azure.cosmos._backend.item_client import ItemOperationClient

pytestmark = pytest.mark.cosmosEmulator


ITEM = {"id": "item", "pk": "partition"}
WRITE_OPERATIONS = [
    ("create_item", {"body": ITEM}),
    ("upsert_item", {"body": ITEM}),
    ("replace_item", {"item": ITEM["id"], "body": ITEM}),
    ("patch_item", {"item": ITEM["id"], "partition_key": ITEM["pk"],
                    "patch_operations": [{"op": "set", "path": "/value", "value": 1}]}),
    ("delete_item", {"item": ITEM["id"], "partition_key": ITEM["pk"]}),
]


def write_container(proxy_type):
    connection = SimpleNamespace(item_client=ItemOperationClient({}))
    return proxy_type(connection, "dbs/db", "items")


@pytest.mark.parametrize("operation,arguments", WRITE_OPERATIONS)
@pytest.mark.parametrize("option,value", [("retry_write", 2), ("availability_strategy", False)])
def test_single_item_write_rejects_retry_write_and_availability_strategy(operation, arguments, option, value):
    container = write_container(ContainerProxy)
    with pytest.raises(TypeError, match=rf"{operation}\(\) does not support option '{option}'"):
        getattr(container, operation)(**arguments, **{option: value})
