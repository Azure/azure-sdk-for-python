# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------

import json
import runpy
import shlex
import sys
from pathlib import Path
from types import SimpleNamespace
from urllib import request

import pytest

from azure.ai.projects.dsl import Output, component, do_while, pipeline

_RUNTIME = {
    "default_compute": "/subscriptions/test/resourceGroups/test/providers/Microsoft.MachineLearningServices/virtualClusters/vc",
    "user_assigned_identity_id": "/subscriptions/test/identities/loop",
}


@component
def update(state: str, previous: str = "") -> Output(type="string"):
    return state + previous + "!"


@component
def check(state: str) -> Output(type="boolean", is_control=True):
    return len(state) < 3


@pipeline(**_RUNTIME)
def loop_body(state: str):
    result = update(state=state)
    condition = check(state=result.outputs.output)
    return {"next_state": result.outputs.output, "keep_going": condition.outputs.output}


def test_nested_loop_promotes_control_output_and_binds_final_iteration():
    @pipeline(**_RUNTIME)
    def flow():
        body = loop_body(state="start")
        do_while(
            body=body,
            condition=body.outputs.keep_going,
            mapping={"next_state": body.inputs.state},
            max_iteration_count=5,
        )
        final = update(state=body.outputs.next_state)
        return {"result": final.outputs.output}

    job = flow()
    jobs = job.as_dict()["jobs"]
    assert jobs["loop_body_loop"] == {
        "type": "do_while",
        "body": "${{parent.jobs.loop_body}}",
        "condition": "keep_going",
        "mapping": {"next_state": ["state"]},
        "limits": {"max_iteration_count": 5},
    }
    spec = jobs["loop_body"]["component"]
    assert spec["outputs"] == {
        "next_state": {"type": "string"},
        "keep_going": {"type": "boolean", "is_control": True},
    }
    assert spec["jobs"]["check"]["outputs"]["output"] == {
        "job_output_type": "literal",
        "value": "${{parent.outputs.keep_going}}",
    }
    assert jobs["update"]["inputs"]["state"]["value"] == "${{parent.jobs.loop_body.outputs.next_state}}"
    assert job.outputs == {"result": {"jobOutputType": "string"}}


def test_command_loop_maps_multiple_inputs_and_omits_condition():
    @pipeline(**_RUNTIME)
    def flow():
        body = update(state="")
        do_while(
            body=body,
            mapping={body.outputs.output: [body.inputs.state, body.inputs.previous]},
            max_iteration_count=1000,
        )
        do_while(body=check(state=""), max_iteration_count=1)

    jobs = flow().jobs
    assert jobs["update_loop"] == {
        "type": "do_while",
        "body": "${{parent.jobs.update}}",
        "mapping": {"output": ["state", "previous"]},
        "limits": {"max_iteration_count": 1000},
    }
    assert jobs["check_loop"]["mapping"] == {}


@pytest.mark.parametrize("limit", [0, 1001, True, 1.5])
def test_loop_rejects_invalid_iteration_limits(limit):
    @pipeline(**_RUNTIME)
    def flow():
        do_while(body=check(state=""), max_iteration_count=limit)

    with pytest.raises(ValueError, match="integer from 1 to 1000"):
        flow()


@pytest.mark.parametrize("invalid", ["other_condition", "non_control", "other_input", "unknown_output"])
def test_loop_rejects_invalid_ports(invalid):
    @component
    def plain_boolean() -> Output(type="boolean"):
        return False

    @pipeline(**_RUNTIME)
    def flow():
        body = update(state="")
        other = check(state="")
        if invalid == "other_condition":
            do_while(body=body, condition=other.outputs.output, max_iteration_count=1)
        elif invalid == "non_control":
            plain = plain_boolean()
            do_while(body=plain, condition=plain.outputs.output, max_iteration_count=1)
        elif invalid == "other_input":
            do_while(body=body, mapping={body.outputs.output: other.inputs.state}, max_iteration_count=1)
        else:
            do_while(body=body, mapping={"not_an_output": body.inputs.state}, max_iteration_count=1)

    with pytest.raises(
        ValueError, match="condition" if invalid.endswith("condition") or invalid == "non_control" else "mapping"
    ):
        flow()


@pytest.mark.parametrize("source_backed", [False, True])
def test_component_runner_publishes_returned_boolean(source_backed, tmp_path, monkeypatch):
    predicate = check
    if source_backed:
        source = tmp_path / "source_predicate.py"
        source.write_text(
            "from azure.ai.projects.dsl import Output, component\n"
            "@component(code='.')\n"
            "def check(state: str) -> Output(type='boolean', is_control=True):\n"
            "    return len(state) < 3\n",
            encoding="utf-8",
        )
        predicate = runpy.run_path(str(source))["check"]

    @pipeline(**_RUNTIME)
    def flow():
        body = predicate(state="long")
        do_while(body=body, condition=body.outputs.output, max_iteration_count=5)

    job = flow()
    spec = job.jobs["check"]["component"]
    assert spec["outputs"]["output"] == {"type": "boolean", "is_control": True}
    assert "${{outputs.output}}" not in spec["command"]

    requests = []

    class RunHistoryResponse:
        def __enter__(self):
            return SimpleNamespace(status=200)

        def __exit__(self, *_):
            return None

    def open_run_history(req, *, timeout):
        requests.append(req)
        return RunHistoryResponse()

    monkeypatch.setattr(request, "urlopen", open_run_history)
    monkeypatch.setenv("MLFLOW_TRACKING_URI", "https://example.test/mlflow/v2.0/workspaces/ws")
    monkeypatch.setenv("MLFLOW_TRACKING_TOKEN", "fake-token")
    monkeypatch.setenv("MLFLOW_EXPERIMENT_ID", "exp")
    monkeypatch.setenv("MLFLOW_RUN_ID", "run")
    code = Path(spec["code"])
    _, script, *args, _ = shlex.split(spec["command"])
    monkeypatch.syspath_prepend(str(code))
    monkeypatch.setattr(sys, "argv", [script, *args, "long"])
    monkeypatch.delitem(sys.modules, "__foundry_component_runner__", raising=False)
    try:
        runpy.run_path(str(code / script), run_name="__main__")
    finally:
        sys.modules.pop("__foundry_component_runner__", None)
        sys.modules.pop("source_predicate", None)
    [patch] = requests
    assert patch.method == "PATCH"
    assert patch.full_url == "https://example.test/history/v1.0/workspaces/ws/experimentids/exp/runs/run"
    assert json.loads(json.loads(patch.data)["properties"]["azureml.pipeline.control"]) == {"output": False}
