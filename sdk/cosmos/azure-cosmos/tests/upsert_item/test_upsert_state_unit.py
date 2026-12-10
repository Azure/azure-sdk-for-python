# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Run the upsert test's real assertions against controlled stored-state failures."""

import asyncio
import copy
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, MagicMock

import pytest

from azure.cosmos.exceptions import CosmosHttpResponseError, CosmosResourceNotFoundError
from config.settings import TestSettings


ROOT = Path(__file__).resolve().parents[2]
COPY = ROOT / "tests" / "upsert_item" / "sync" / "test_crud.py"


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize(
    "id_fields,error_type,message",
    [({}, ValueError, "upsert_item requires a non-empty 'id' in the item body."),
     ({"id": ""}, ValueError, "upsert_item requires a non-empty 'id' in the item body."),
     ({"id": 7}, TypeError, "Id type must be a string."),
     ({"id": True}, TypeError, "Id type must be a string."),
     ({"id": ["doc"]}, TypeError, "Id type must be a string."),
     ({"id": "bad/id"}, ValueError, "Id contains illegal chars."),
     ({"id": "trailing "}, ValueError, "Id ends with a space or newline.")],
)
def test_upsert_rejects_invalid_id_before_execution(asynchronous, id_fields, error_type, message):
    from azure.cosmos._helpers._item_operations import ItemHelper
    from azure.cosmos.aio._helpers._item_operations import AsyncItemHelper

    backend = MagicMock()
    execute = AsyncMock() if asynchronous else MagicMock()
    execute.side_effect = AssertionError("Invalid ID reached backend execution")
    backend.execute = execute
    body = {"pk": "pk", **id_fields}
    original = copy.deepcopy(body)
    helper = AsyncItemHelper(backend) if asynchronous else ItemHelper(backend)
    with pytest.raises(error_type) as caught:
        if asynchronous:
            asyncio.run(helper.upsert_item(container_link="dbs/d/colls/c", body=body))
        else:
            helper.upsert_item(container_link="dbs/d/colls/c", body=body)
    assert str(caught.value) == message
    execute.assert_not_called()
    assert body == original


@pytest.mark.parametrize(
    "failure",
    [
        None,
        "create_not_saved",
        "replacement_not_saved",
        "wrong_stored_create",
        "wrong_stored_replacement",
        "data_client",
        "delete",
        "close",
        "setup_close",
        "replacement_and_delete",
    ],
)
def test_upsert_checks_both_stored_states_and_cleanup(monkeypatch, failure):
    spec = importlib.util.spec_from_file_location("upsert_crud_copy", COPY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    setup_client, client = MagicMock(), MagicMock()
    database = client.get_database_client.return_value
    container = database.get_container_client.return_value
    store = {}
    events, reads = [], []
    version = 0

    def upsert(body, **kwargs):
        nonlocal version
        if not isinstance(body["id"], str):
            raise TypeError("id must be a string")
        key = (body["id"], body["pk"])
        if kwargs.get("etag") is not None and kwargs["etag"] != store[key]["_etag"]:
            raise CosmosHttpResponseError(status_code=412, message="stale etag")
        version += 1
        result = copy.deepcopy(body)
        result["_etag"] = str(version)
        is_replacement = key in store
        if not (
            failure == "create_not_saved"
            or (is_replacement and failure in ("replacement_not_saved", "replacement_and_delete"))
        ):
            store[key] = copy.deepcopy(result)
        if (
            failure == "wrong_stored_create" and not is_replacement
            or failure == "wrong_stored_replacement" and is_replacement
        ):
            store[key]["spam"] = "wrong"
        return result

    def read(item, partition_key):
        value = copy.deepcopy(store[(item, partition_key)])
        reads.append(value)
        return value

    def delete(item, partition_key):
        item_id = item if isinstance(item, str) else item["id"]
        events.append(f"delete {item_id}")
        if failure in ("delete", "replacement_and_delete"):
            raise RuntimeError("delete failed")
        if (item_id, partition_key) not in store:
            raise CosmosResourceNotFoundError(status_code=404, message="not found")
        del store[(item_id, partition_key)]

    def close():
        events.append("data-close")
        if failure == "close":
            raise RuntimeError("close failed")

    def close_setup():
        events.append("setup-close")
        if failure == "setup_close":
            raise RuntimeError("setup close failed")

    container.upsert_item.side_effect = upsert
    container.read_item.side_effect = read
    container.query_items.side_effect = lambda query, partition_key: [
        item_id for item_id, pk in store if pk == partition_key]
    container.delete_item.side_effect = delete
    setup_client.close.side_effect = close_setup
    client.close.side_effect = close
    setup_factory = MagicMock(return_value=setup_client)
    data_factory = MagicMock(return_value=client)
    if failure == "data_client":
        data_factory.side_effect = RuntimeError("data client failed")
    monkeypatch.setattr(module, "create_setup_client", setup_factory)
    monkeypatch.setattr(module, "create_data_client", data_factory)
    monkeypatch.setenv("ACCOUNT_HOST", "https://example.invalid")
    monkeypatch.setenv("ACCOUNT_KEY", "unused")
    case = module.TestCRUDOperations("test_document_upsert")
    result = unittest.TestResult()
    case.run(result)

    assert result.wasSuccessful() is (failure is None)
    setup_factory.assert_called_once_with()
    data_factory.assert_called_once_with()
    setup_client.close.assert_called_once_with()
    if failure == "data_client":
        assert events == ["setup-close"]
        client.close.assert_not_called()
    else:
        # The test deletes its items itself when it gets that far; cleanup then deletes them again
        # (ignoring not found), even when the test fails, and closes both clients.
        in_test = {None: ["delete doc", "delete new id"], "close": ["delete doc", "delete new id"],
                   "setup_close": ["delete doc", "delete new id"], "delete": ["delete doc"]}.get(failure, [])
        assert events == in_test + ["delete new id", "delete doc", "data-close", "setup-close"]
        client.close.assert_called_once_with()
        client.get_database_client.assert_called_once_with(TestSettings.TEST_DATABASE_ID)
        database.get_container_client.assert_called_once_with(TestSettings.TEST_MULTI_PARTITION_CONTAINER_ID)
        if failure not in ("delete", "replacement_and_delete"):
            assert not store
    for owner in (setup_client, client):
        owner.create_database.assert_not_called()
        owner.delete_database.assert_not_called()
    if failure in (
        "create_not_saved",
        "replacement_not_saved",
        "wrong_stored_create",
        "wrong_stored_replacement",
        "replacement_and_delete",
    ):
        assert len(result.failures) == 1
    if failure in ("delete", "replacement_and_delete"):
        assert "delete failed" in result.errors[0][1]
    if failure == "setup_close":
        assert "setup close failed" in result.errors[0][1]
    if failure == "data_client":
        assert "data client failed" in result.errors[0][1]
    if failure is None:
        assert [row["spam"] for row in reads] == ["eggs", "not eggs"]
        assert [row["id"] for row in reads] == ["doc", "doc"]
        assert not store
