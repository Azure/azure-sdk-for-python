# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Offline authoring and registration contracts; no parallel runtime execution."""

from copy import deepcopy
import json
from pathlib import Path
from unittest.mock import AsyncMock, Mock
from urllib.parse import urlparse

import pytest

from azure.ai.projects import AIProjectClient, dsl
from azure.ai.projects.aio import AIProjectClient as AsyncAIProjectClient
from azure.ai.projects.models import Input, JobResourceConfiguration
from azure.ai.projects.operations._job_helper import _command_component_versions

from test_pipeline_jobs import (
    _AsyncCredential,
    _Credential,
    _DSL_RUNTIME,
    _ENDPOINT,
    _Transport,
    _AsyncTransport,
    _registered_component_id,
)

_CODE = "azureai://accounts/fake-account/projects/fake-project/data/parallel-code/versions/1"
_ID = "/workspaces/fake-account@fake-project@AML/components/score/versions/1"


def _component(**kwargs):
    settings = {
        "name": "score",
        "inputs": {"data": Input(type="uri_folder")},
        "input_data": "${{inputs.data}}",
        "task": dsl.RunFunction(code=_CODE, entry_script="score.py", environment="example.azurecr.io/parallel:1"),
    }
    settings.update(kwargs)
    return dsl.parallel_run_function(**settings)


def _job(component=None, *, nested=False):
    score = component or _component()

    @dsl.pipeline(**_DSL_RUNTIME)
    def inner(data: Input(type="uri_folder")):
        node = score(data=data)
        node.set_resources(instance_count=2)
        return {"results": node.outputs.results} if hasattr(node.outputs, "results") else None

    @dsl.pipeline(**_DSL_RUNTIME)
    def outer(data: Input(type="uri_folder")):
        node = inner(data=data)
        return {"results": node.outputs.results} if hasattr(node.outputs, "results") else None

    return (outer if nested else inner)(data=Input(type="uri_folder", path=_CODE))


def test_parallel_graph_and_node_settings():
    score = _component(
        version="1",
        display_name="Batch score",
        outputs={"results": dsl.Output(type="uri_file")},
        task=dsl.RunFunction(
            code=_CODE,
            entry_script="score.py",
            environment="example.azurecr.io/parallel:1",
            program_arguments="--prefix hello",
            append_row_to="${{outputs.results}}",
        ),
        retry_settings={"max_retries": 2, "timeout": 120},
        logging_level="INFO",
    )
    job = _job(score)
    node = job.jobs["score"]
    assert node["component"] == {
        "name": "score",
        "version": "1",
        "display_name": "Batch score",
        "type": "parallel",
        "inputs": {"data": {"type": "uri_folder"}},
        "outputs": {"results": {"type": "uri_file"}},
        "input_data": "${{inputs.data}}",
        "mini_batch_size": "1",
        "mini_batch_error_threshold": 0,
        "error_threshold": 0,
        "retry_settings": {"max_retries": 2, "timeout": 120},
        "logging_level": "INFO",
        "max_concurrency_per_instance": 1,
        "task": {
            "type": "run_function",
            "code": _CODE,
            "entry_script": "score.py",
            "environment": {"image": "example.azurecr.io/parallel:1"},
            "program_arguments": "--prefix hello",
            "append_row_to": "${{outputs.results}}",
        },
    }
    assert node["inputs"] == {
        "data": {"job_input_type": "uri_folder", "uri": "${{parent.inputs.data}}", "mode": "Download"}
    }
    assert node["outputs"]["results"]["path"] == "${{parent.outputs.results}}"
    assert node["resources"] == {"instance_count": 2, "instance_type": _DSL_RUNTIME["instance_type"]}
    assert node["identity"]["msi_resource_id"] == _DSL_RUNTIME["user_assigned_identity_id"]

    @dsl.pipeline(**_DSL_RUNTIME)
    def settings(data: Input(type="uri_folder")):
        first = score(data=data)
        second = score(data=data)
        first.compute = "other-compute"
        assert first.compute == "other-compute"
        first.resources = JobResourceConfiguration(instance_count=3, instance_type="cpu")
        assert first.resources.instance_count == 3
        second.display_name = "Second"

    graph = settings(data=Input(type="uri_folder", path=_CODE)).jobs
    assert graph["score"]["computeId"] == "other-compute"
    assert "compute" not in graph["score"]
    assert graph["score_2"]["display_name"] == "Second"
    assert graph["score"]["component"] == graph["score_2"]["component"]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"inputs": {}},
        {"inputs": {"data": Input(type="uri_file")}},
        {"inputs": {"data": Input(type="uri_folder", path=_CODE)}},
        {"input_data": "${{inputs.other}}"},
        {"outputs": {"results": dsl.Output(type="uri_folder")}},
        {"outputs": {"results": dsl.Output(type="uri_file")}},
        {"task": dsl.RunFunction(_CODE, "score.py", {"image": "image"})},
        {"task": dsl.RunFunction(_CODE, "score.py", "image", append_row_to="${{outputs.results}}")},
    ],
)
def test_reject_unsupported_contract(kwargs):
    with pytest.raises((ValueError, TypeError)):
        _component(**kwargs)


def test_parallel_call_requires_pipeline_and_declared_input():
    score = _component()
    with pytest.raises(RuntimeError, match="@pipeline"):
        score(data=Input(type="uri_folder", path=_CODE))
    with pytest.raises(TypeError, match="uri_folder"):

        @dsl.pipeline(**_DSL_RUNTIME)
        def wrong(data: str):
            score(data=data)

        wrong(data="not-a-folder")


@pytest.mark.parametrize("nested", [False, True])
@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.asyncio
async def test_register_before_submission_and_preserve_authoring(monkeypatch, nested, is_async):
    job = _job(_component(version="1"), nested=nested)
    original = deepcopy(job.as_dict())
    client_class = AsyncAIProjectClient if is_async else AIProjectClient
    credential = _AsyncCredential() if is_async else _Credential()
    transport = _AsyncTransport([]) if is_async else _Transport([])
    client = client_class(_ENDPOINT, credential, transport=transport)
    operations = client.beta.jobs
    registrar = AsyncMock(return_value={"id": _ID}) if is_async else Mock(return_value={"id": _ID})
    monkeypatch.setattr(operations._component_registration, "_register_command_component", registrar)
    submission = (
        await operations._resolve_pipeline_code("parallel", job)
        if is_async
        else operations._resolve_pipeline_code("parallel", job)
    )
    node = submission.jobs["inner"]["component"]["jobs"]["score"] if nested else submission.jobs["score"]
    assert node["componentId"] == _ID
    assert "component" not in node
    spec = registrar.call_args.kwargs["component"]["properties"]["componentSpec"]
    assert spec["type"] == "parallel"
    assert spec["task"]["code"] == _CODE
    assert job.as_dict() == original
    assert registrar.call_count == 1


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.asyncio
async def test_local_task_code_upload_and_content_version(monkeypatch, tmp_path, is_async):
    script = tmp_path / "score.py"
    script.write_text("def init(): pass\ndef run(mini_batch): return mini_batch\n", encoding="utf-8")
    job = _job(_component(task=dsl.RunFunction(tmp_path, "score.py", "image")))
    versions = _command_component_versions(job.jobs, {})
    script.write_text("def init(): pass\ndef run(mini_batch): return []\n", encoding="utf-8")
    assert _command_component_versions(job.jobs, {}) != versions
    client = (
        AsyncAIProjectClient(_ENDPOINT, _AsyncCredential(), transport=_AsyncTransport([]))
        if is_async
        else AIProjectClient(_ENDPOINT, _Credential(), transport=_Transport([]))
    )
    operations = client.beta.jobs
    events = []

    def resolve(code, asset):
        assert Path(code) == tmp_path
        events.append("upload")
        return _CODE

    def register(**kwargs):
        events.append("register")
        spec = kwargs["component"]["properties"]["componentSpec"]
        assert spec["task"]["code"] == _CODE
        assert spec["version"] == _command_component_versions(job.jobs, job._component_code_digests)["score"]
        return {"id": _ID}

    async def resolve_async(*args):
        return resolve(*args)

    async def register_async(**kwargs):
        return register(**kwargs)

    monkeypatch.setattr(operations, "_resolve_asset_uri", resolve_async if is_async else resolve)
    monkeypatch.setattr(
        operations._component_registration,
        "_register_command_component",
        register_async if is_async else register,
    )
    submission = (
        await operations._resolve_pipeline_code("parallel", job)
        if is_async
        else operations._resolve_pipeline_code("parallel", job)
    )
    assert events == ["upload", "register"]
    assert submission.jobs["score"]["componentId"] == _ID


@pytest.mark.parametrize("surface", ["pipeline_jobs", "beta.jobs"])
@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.asyncio
async def test_wire_registration_then_component_reference(surface, is_async):
    job = _job(_component(version="1"))
    original = deepcopy(job.as_dict())
    submitted = deepcopy(original)
    node = submitted["jobs"]["score"]
    spec = node.pop("component")
    node["componentId"] = _registered_component_id("score", "1")
    responses = [{"name": "parallel", "properties": submitted}] * 2
    transport = _AsyncTransport(responses) if is_async else _Transport(responses)
    client = (
        AsyncAIProjectClient(_ENDPOINT, _AsyncCredential(), transport=transport)
        if is_async
        else AIProjectClient(_ENDPOINT, _Credential(), transport=transport)
    )
    operations = client.pipeline_jobs if surface == "pipeline_jobs" else client.beta.jobs
    if is_async:
        await operations.create_or_update("parallel", job)
    else:
        operations.create_or_update("parallel", job)
    assert len(transport.requests) == 2
    registration, request = transport.requests
    assert registration.method == "PUT"
    assert urlparse(registration.url).path.endswith("/components/score/versions/1")
    assert json.loads(registration.body) == {"properties": {"componentSpec": spec}}
    assert json.loads(request.body)["properties"] == submitted
    assert job.as_dict() == original

    # Reusing an already registered graph must not register it again or rewrite its reference.
    from azure.ai.projects.models import PipelineJob

    if is_async:
        await operations.create_or_update("parallel", PipelineJob(submitted))
    else:
        operations.create_or_update("parallel", PipelineJob(submitted))
    assert len(transport.requests) == 3
    assert json.loads(transport.requests[-1].body)["properties"] == submitted


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.asyncio
async def test_registration_without_id_never_submits(monkeypatch, is_async):
    transport = _AsyncTransport([]) if is_async else _Transport([])
    client = (
        AsyncAIProjectClient(_ENDPOINT, _AsyncCredential(), transport=transport)
        if is_async
        else AIProjectClient(_ENDPOINT, _Credential(), transport=transport)
    )
    operations = client.pipeline_jobs
    registrar = AsyncMock(return_value={}) if is_async else Mock(return_value={})
    monkeypatch.setattr(operations._component_registration, "_register_command_component", registrar)
    with pytest.raises(ValueError, match="executable ID"):
        if is_async:
            await operations.create_or_update("parallel", _job())
        else:
            operations.create_or_update("parallel", _job())
    assert transport.requests == []
