# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Execute batch examples without service calls or sample configuration."""

import ast
import asyncio
from itertools import takewhile
import json
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from azure.cosmos.exceptions import CosmosBatchOperationError


SAMPLES = Path(__file__).resolve().parents[2] / "samples"


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("failed_call,status", [(2, 409), (1, 409), (2, 412)])
def test_document_batch_handles_only_the_deliberate_conflict(asynchronous, failed_call, status, monkeypatch):
    filename = "document_management_async.py" if asynchronous else "document_management.py"
    settings = dict.fromkeys(("host", "master_key", "database_id", "container_id", "container_mh_id"), "")
    with monkeypatch.context() as context:
        context.setitem(sys.modules, "config", SimpleNamespace(settings=settings))
        example = runpy.run_path(str(SAMPLES / filename))["execute_item_batch"]

    error = CosmosBatchOperationError(
        error_index=0, headers={}, status_code=status,
        operation_responses=[{"statusCode": status}, {"statusCode": 424}],
    )
    mock = AsyncMock if asynchronous else Mock
    batch = mock(side_effect=[error] if failed_call == 1 else [[], error])
    response = SimpleNamespace(get_response_headers=lambda: {"etag": "original-version"})
    container = SimpleNamespace(create_item=mock(return_value=response), execute_item_batch=batch)
    database = SimpleNamespace(create_container=mock(return_value=container))

    def run():
        result = example(database)
        if asynchronous:
            asyncio.run(result)

    if failed_call == 2 and status == 409:
        run()
    else:
        with pytest.raises(CosmosBatchOperationError) as caught:
            run()
        assert caught.value is error

    calls = batch.await_args_list if asynchronous else batch.call_args_list
    assert len(calls) == failed_call
    operations = calls[0].kwargs["batch_operations"]
    assert [entry[0] for entry in operations] == ["create", "upsert", "read", "delete", "replace"]
    assert operations[-1][2] == {"if_match_etag": "original-version"}
    if failed_call == 2:
        assert calls[1].args[0] == [operations[0], operations[0]]
    assert all(call.kwargs["partition_key"] == "Account1" for call in calls)


def _file_batch_example(filename, asynchronous):
    source = (SAMPLES / filename).read_text(encoding="utf-8")
    tree = ast.parse(("async " if asynchronous else "") + "def example(container):\n    pass\n")
    if filename.startswith("transactional_batch"):
        lines = source.splitlines()
        start = lines.index("    # import json")
        snippet = "\n".join(line[6:] for line in takewhile(lambda line: line.startswith("    # "), lines[start:]))
        statements = ast.parse(snippet).body
    else:
        sample = ast.parse(source)
        json_import = next(
            node
            for node in sample.body
            if isinstance(node, ast.Import) and any(alias.name == "json" for alias in node.names)
        )
        function = next(
            node
            for node in sample.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "execute_item_batch"
        )
        statements = [json_import, next(node for node in function.body if isinstance(node, ast.If))]
        tree.body[0].args.kwonlyargs = function.args.kwonlyargs
        tree.body[0].args.kw_defaults = function.args.kw_defaults
    tree.body[0].body = statements
    namespace = {}
    exec(compile(ast.fix_missing_locations(tree), filename, "exec"), namespace)  # pylint: disable=exec-used
    return namespace["example"]


@pytest.mark.parametrize("sample", ["document_management", "transactional_batch"])
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("malformed", [False, True], ids=["valid-json", "invalid-json"])
def test_file_batch_example_decodes_documents_and_supplies_partition_key(
    sample, asynchronous, malformed, tmp_path, monkeypatch
):
    documents = [
        {"id": "order-1", "account_number": "Account1", "description": "caf\u00e9", "quantity": 2},
        {"id": "order-2", "account_number": "Account1", "details": {"paid": True}},
    ]
    content = "\n".join(json.dumps(document, ensure_ascii=False) for document in documents) + "\n"
    if malformed:
        content += "invalid-json\n"
    path = tmp_path / ("orders.jsonl" if sample == "document_management" else "file_name.txt")
    path.write_text(content, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    batch = AsyncMock() if asynchronous else Mock()
    container = SimpleNamespace(execute_item_batch=batch)
    filename = sample + ("_async" if asynchronous else "") + ".py"
    example = _file_batch_example(filename, asynchronous)

    def run(**kwargs):
        result = example(container, **kwargs)
        if asynchronous:
            asyncio.run(result)

    kwargs = {}
    if sample == "document_management":
        (tmp_path / "file_name.txt").write_text("not a sample input", encoding="utf-8")
        run()
        batch.assert_not_called()
        kwargs["file_path"] = path

    if malformed:
        with pytest.raises(json.JSONDecodeError):
            run(**kwargs)
        batch.assert_not_called()
    else:
        run(**kwargs)
        operations = [("upsert", (document,)) for document in documents]
        if asynchronous:
            batch.assert_awaited_once_with(operations, partition_key="Account1")
        else:
            batch.assert_called_once_with(operations, partition_key="Account1")
