# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Run the delete test's real assertions against controlled outcomes."""

import copy
import importlib.util
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from azure.cosmos.exceptions import CosmosHttpResponseError


ROOT = Path(__file__).resolve().parents[2]
COPY = ROOT / "tests" / "delete_item" / "sync" / "test_none_options.py"


@pytest.mark.parametrize(
    "scenario",
    ["deleted", "still_present", "post_503", "post_403", "missing_before", "wrong_before"],
)
def test_delete_requires_existing_item_then_not_found_rust(scenario):
    spec = importlib.util.spec_from_file_location("delete_outcome_test", COPY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    method_name = "test_delete_item_none_options_rust"
    case = module.TestNoneOptions(method_name)
    container = MagicMock()
    case.container = container
    state = {}
    events = []

    def create(body, **kwargs):
        state.update(copy.deepcopy(body))
        events.append("create")
        return dict(body)

    def read(item_id, partition_key, **kwargs):
        assert item_id == state["id"]
        assert partition_key == state["pk"]
        after_delete = "delete" in events
        events.append("read_after" if after_delete else "read_before")
        if after_delete:
            if scenario == "still_present":
                return dict(state)
            status = {"post_503": 503, "post_403": 403}.get(scenario, 404)
            raise CosmosHttpResponseError(status_code=status, message="controlled read result")
        if scenario == "missing_before":
            raise CosmosHttpResponseError(status_code=404, message="missing before delete")
        result = dict(state)
        if scenario == "wrong_before":
            result["value"] = 0
        return result

    def delete(item_id, partition_key, **kwargs):
        assert item_id == state["id"]
        assert partition_key == state["pk"]
        events.append("delete")

    container.create_item.side_effect = create
    container.read_item.side_effect = read
    container.delete_item.side_effect = delete
    if scenario == "deleted":
        getattr(case, method_name)()
        assert events == ["create", "read_before", "delete", "read_after"]
    else:
        error = CosmosHttpResponseError if scenario == "missing_before" else AssertionError
        with pytest.raises(error):
            getattr(case, method_name)()
        if scenario in ("missing_before", "wrong_before"):
            container.delete_item.assert_not_called()
