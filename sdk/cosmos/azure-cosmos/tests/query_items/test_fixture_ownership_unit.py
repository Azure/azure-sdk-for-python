# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Query fixtures use the right client and release the resources they own."""

import importlib.util
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, MagicMock

import pytest

from azure.cosmos import exceptions


def test_split_query_uses_data_client_not_provisioning_client_rust(monkeypatch):
    from query_items.sync import test_query_feed_range_multipartition as split

    setup = MagicMock()
    data = MagicMock()
    monkeypatch.setattr(split, "create_setup_client", lambda **_: setup)
    monkeypatch.setattr(split, "create_data_client", lambda **_: data)
    monkeypatch.setattr(split, "REPRO_DOC_COUNT", 0)
    fixture = split.repro_setup.__wrapped__()
    try:
        next(fixture)
        data_db = data.__enter__.return_value.get_database_client.return_value
        assert split._get_container() is data_db.get_container_client.return_value
        setup.get_database_client.assert_not_called()
    finally:
        fixture.close()
    setup.delete_database.assert_called_once_with(split.DATABASE_ID)
    assert not split._REPRO_STATE


@pytest.mark.parametrize("failure,expected", [
    ("key-enter", ["key-close"]),
    ("data-factory", ["key-close"]),
    ("data-enter", ["data-close", "key-close"]),
    ("database-conflict", ["data-close", "key-close"]),
    ("database-proxy", ["database-delete", "data-close", "key-close"]),
    ("database-delete", ["body", "database-delete", "data-close", "key-close"]),
    ("data-close", ["body", "database-delete", "data-close", "key-close"]),
])
def test_async_subpartition_fixture_releases_owned_resources_rust(monkeypatch, failure, expected):
    path = Path(__file__).parent / "aio" / "test_crud_subpartition_async.py"
    spec = importlib.util.spec_from_file_location("query_subpartition_fixture", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    key_client = MagicMock()
    data_client = MagicMock()
    events = []

    def cleanup(stage):
        def run(*_args):
            events.append(stage)
            if failure == stage:
                raise RuntimeError(stage)
        return run

    key_client.__aenter__ = AsyncMock(
        side_effect=RuntimeError(failure) if failure == "key-enter" else None,
    )
    key_client.create_database = AsyncMock(return_value=MagicMock())
    key_client.delete_database = AsyncMock(side_effect=cleanup("database-delete"))
    key_client.close = AsyncMock(side_effect=cleanup("key-close"))
    data_client.__aenter__ = AsyncMock(
        side_effect=RuntimeError(failure) if failure == "data-enter" else None,
    )
    data_client.close = AsyncMock(side_effect=cleanup("data-close"))
    if failure == "database-conflict":
        key_client.create_database.side_effect = exceptions.CosmosResourceExistsError(status_code=409)
    if failure == "database-proxy":
        data_client.get_database_client.side_effect = RuntimeError(failure)
    monkeypatch.setattr(module, "create_setup_client_async", MagicMock(return_value=key_client))
    monkeypatch.setattr(module, "create_data_client_async", MagicMock(
        return_value=data_client,
        side_effect=RuntimeError(failure) if failure == "data-factory" else None,
    ))
    method = "test_partitioned_collection_document_crud_and_query_subpartition_async_rust"
    case = module.TestSubpartitionCrudAsync(method)

    async def body():
        events.append("body")

    setattr(case, method, body)
    result = unittest.TestResult()
    case.run(result)

    assert len(result.errors) == 1
    assert not result.failures
    assert events == expected
    if "database-delete" in expected:
        key_client.delete_database.assert_awaited_once_with(case._db_id)
    else:
        key_client.delete_database.assert_not_awaited()


@pytest.mark.parametrize(
    "message,accepted",
    [
        ("Expected String, but got Number.", True),
        ("Expected Number, but got String.", True),
        ("Unexpected query error.", False),
        (None, False),
    ],
)
def test_retained_orderby_error_assertion_checks_both_core_python_messages_rust(monkeypatch, message, accepted):
    from query_items.sync import test_orderby

    case = test_orderby.TestCrossPartitionTopOrderBy("test_orderby_query_noncomparable_orderby_item_rust")
    case.document_definitions = []

    def execute_query(*_args):
        if message is not None:
            raise ValueError(message)

    monkeypatch.setattr(case, "execute_query_and_validate_results", execute_query)
    # Exercise only the assertion offline; the service test's skip stays in place.
    monkeypatch.setattr(test_orderby.pytest, "skip", lambda *_args, **_kwargs: None)
    if accepted:
        case.test_orderby_query_noncomparable_orderby_item_rust()
    else:
        with pytest.raises(AssertionError):
            case.test_orderby_query_noncomparable_orderby_item_rust()
