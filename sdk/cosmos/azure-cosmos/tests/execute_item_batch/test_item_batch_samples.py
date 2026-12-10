# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Run the document-management batch samples with an isolated database."""

import asyncio
import json
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, mock_open

import pytest

pytestmark = pytest.mark.cosmosEmulator


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("file_input", ["not-requested", "valid", "malformed"])
def test_document_management_file_batch(monkeypatch, asynchronous, file_input):
    settings = dict.fromkeys(("host", "master_key", "database_id", "container_id", "container_mh_id"), "unused")
    monkeypatch.setitem(sys.modules, "config", SimpleNamespace(settings=settings))
    name = "document_management_async.py" if asynchronous else "document_management.py"
    sample = Path(__file__).resolve().parents[2] / "samples" / name
    records = [
        {"id": "order-1", "account_number": "Account1", "description": "café", "quantity": 2},
        {"id": "order-2", "account_number": "Account1", "details": {"paid": True}},
    ]
    contents = "\n".join(json.dumps(doc, ensure_ascii=False) for doc in records) + "\n"
    opened = mock_open(read_data=contents + ("invalid-json\n" if file_input == "malformed" else ""))
    example = runpy.run_path(str(sample), init_globals={"open": opened})["execute_item_batch"]
    call = AsyncMock if asynchronous else Mock
    item = SimpleNamespace(get_response_headers=lambda: {"etag": "etag"})
    send = call(return_value=[])
    container = SimpleNamespace(create_item=call(return_value=item), execute_item_batch=send)
    database = SimpleNamespace(create_container_if_not_exists=call(return_value=container))
    kwargs = {} if file_input == "not-requested" else {"file_path": Path("orders.jsonl")}

    def run():
        result = example(database, **kwargs)
        if asynchronous:
            asyncio.run(result)

    if file_input == "malformed":
        with pytest.raises(json.JSONDecodeError):
            run()
    else:
        run()
    calls = send.await_args_list if asynchronous else send.call_args_list
    if file_input == "not-requested":
        opened.assert_not_called()
        assert len(calls) == 2  # Only the two built-in examples.
    else:
        opened.assert_called_once_with(kwargs["file_path"], "r", encoding="utf-8")
        if file_input == "valid":
            assert len(calls) == 3
            assert calls[1].args == ([("upsert", (doc,)) for doc in records],)
            assert calls[1].kwargs == {"partition_key": "Account1"}
        else:
            assert len(calls) == 1  # Do not submit a partial transaction.
