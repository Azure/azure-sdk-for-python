# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Offline wire and response tests for Command and Pipeline jobs."""

import importlib
from copy import deepcopy
import json
import os
import re
import runpy
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Optional, Union
from unittest.mock import AsyncMock, MagicMock, Mock
from urllib.parse import parse_qs, quote, urlparse

import pytest
from azure.core.credentials import AccessToken
from azure.core.exceptions import ResourceNotFoundError
from azure.core.pipeline.transport import (
    AsyncHttpResponse,
    AsyncHttpTransport,
    HttpRequest,
    HttpResponse,
    HttpTransport,
)

from azure.ai.projects import AIProjectClient, dsl
from azure.ai.projects.aio import AIProjectClient as AsyncAIProjectClient
from azure.ai.projects.models import (
    AssetTypes,
    BlobReference,
    CommandJob,
    DatasetVersion,
    Input,
    InputOutputModes,
    JobResourceConfiguration,
    JobType,
    Output,
    PipelineJob,
    QueueSettings,
)
from azure.ai.projects.operations._job_helper import _content_hash
from azure.ai.projects._component_source import _RUNNER_NAME, _stage_component_source

_ENDPOINT = "https://fake-account.services.ai.azure.com/api/projects/fake-project"
_COMPUTE = "/subscriptions/test/resourceGroups/test/providers/Microsoft.CognitiveServices/accounts/test/computes/cpu"
_DSL_RUNTIME = {
    "default_compute": _COMPUTE,
    "user_assigned_identity_id": "/subscriptions/test/identities/hello",
    "instance_type": "Singularity.D4_v3",
}
_TWO_CODE_BUILDER = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "samples" / "jobs" / "sample_pipeline_two_code.py")
)["build_job"]
_PIPELINE_PROPERTIES = {
    "jobType": "Pipeline",
    "displayName": "example pipeline",
    "computeId": _COMPUTE,
    "settings": {"continueOnStepFailure": False},
    "jobs": {
        "train": {
            "jobType": "Command",
            "command": "python train.py --data ${{parent.inputs.training_data}}",
            "environmentImageReference": "example.azurecr.io/train:latest",
            "inputs": {"training_data": {"path": "${{parent.inputs.training_data}}", "mode": "ro_mount"}},
        }
    },
    "inputs": {"training_data": {"type": "uri_folder", "path": "azureml://datastores/test/paths/training/"}},
    "outputs": {"model": {"type": "uri_folder", "mode": "rw_mount"}},
}
_COMMAND_PROPERTIES = {
    "jobType": "Command",
    "command": "echo hello",
    "environmentImageReference": "example.azurecr.io/train:latest",
    "computeId": _COMPUTE,
}
_INLINE_PIPELINE_PROPERTIES = {
    "jobType": "Pipeline",
    "computeId": _COMPUTE,
    "settings": {"default_compute": _COMPUTE, "force_rerun": True},
    "inputs": {"name": {"jobInputType": "literal", "value": "world"}},
    "outputs": {},
    "jobs": {
        "hello": {
            "type": "command",
            "identity": {"type": "managed", "msi_resource_id": "/subscriptions/test/identities/hello"},
            "component": {
                "name": "hello",
                "type": "command",
                "command": "echo hello ${{inputs.name}}",
                "environment": {"image": "example.azurecr.io/train:latest"},
                "inputs": {"name": {"type": "string"}},
                "outputs": {},
            },
            "resources": {
                "instance_count": 1,
                "instance_type": "Standard_D4_v3",
                "properties": {"AISuperComputer": {"SLATier": "Premium"}},
            },
            "inputs": {"name": {"job_input_type": "literal", "value": "${{parent.inputs.name}}"}},
            "outputs": {},
        }
    },
}


class _Credential:
    def get_token(self, *args: Any, **kwargs: Any) -> AccessToken:
        return AccessToken("fake-token", 9_999_999_999)


class _AsyncCredential:
    async def get_token(self, *args: Any, **kwargs: Any) -> AccessToken:
        return AccessToken("fake-token", 9_999_999_999)


class _JsonResponse(HttpResponse):
    def __init__(self, request: HttpRequest, payload: dict[str, Any]) -> None:
        super().__init__(request, None)
        self.status_code = 200
        self.headers["Content-Type"] = "application/json"
        self._content = json.dumps(payload).encode()

    def body(self) -> bytes:
        return self._content

    @property
    def content(self) -> bytes:
        return self._content

    def json(self) -> Any:
        return json.loads(self._content)


class _AsyncJsonResponse(AsyncHttpResponse):
    def __init__(self, request: HttpRequest, payload: dict[str, Any]) -> None:
        super().__init__(request, None)
        self.status_code = 200
        self.headers["Content-Type"] = "application/json"
        self._content = json.dumps(payload).encode()

    def body(self) -> bytes:
        return self._content

    @property
    def content(self) -> bytes:
        return self._content

    async def read(self) -> bytes:
        return self._content

    def json(self) -> Any:
        return json.loads(self._content)


class _Transport(HttpTransport):
    def __init__(self, responses: list[dict[str, Any]]) -> None:
        self._responses = iter(responses)
        self.requests: list[HttpRequest] = []

    def send(self, request: HttpRequest, **kwargs: Any) -> HttpResponse:
        self.requests.append(request)
        if "/components/" in urlparse(request.url).path:
            spec = json.loads(request.body)["properties"]["componentSpec"]
            return _JsonResponse(request, {"id": _registered_component_id(spec["name"], spec["version"])})
        return _JsonResponse(request, next(self._responses))

    def open(self) -> None:
        pass

    def close(self) -> None:
        pass

    def __exit__(self, *args: Any) -> None:
        pass


class _AsyncTransport(AsyncHttpTransport):
    def __init__(self, responses: list[dict[str, Any]]) -> None:
        self._responses = iter(responses)
        self.requests: list[HttpRequest] = []

    async def send(self, request: HttpRequest, **kwargs: Any) -> AsyncHttpResponse:
        self.requests.append(request)
        if "/components/" in urlparse(request.url).path:
            spec = json.loads(request.body)["properties"]["componentSpec"]
            return _AsyncJsonResponse(request, {"id": _registered_component_id(spec["name"], spec["version"])})
        return _AsyncJsonResponse(request, next(self._responses))

    async def open(self) -> None:
        pass

    async def close(self) -> None:
        pass

    async def __aexit__(self, *args: Any) -> None:
        pass


def _job(kind: str) -> tuple[Union[CommandJob, PipelineJob], dict[str, Any]]:
    if kind == "Pipeline":
        return (
            PipelineJob(
                display_name="example pipeline",
                compute_id=_COMPUTE,
                settings=_PIPELINE_PROPERTIES["settings"],
                jobs=_PIPELINE_PROPERTIES["jobs"],
                inputs=_PIPELINE_PROPERTIES["inputs"],
                outputs=_PIPELINE_PROPERTIES["outputs"],
            ),
            _PIPELINE_PROPERTIES,
        )
    return (
        CommandJob(
            command="echo hello",
            environment_image_reference="example.azurecr.io/train:latest",
            compute=_COMPUTE,
        ),
        _COMMAND_PROPERTIES,
    )


def _response(kind: str) -> dict[str, Any]:
    return {
        "name": kind.lower(),
        "id": f"/jobs/{kind.lower()}",
        "properties": _PIPELINE_PROPERTIES if kind == "Pipeline" else _COMMAND_PROPERTIES,
    }


def _assert_job(result: Union[CommandJob, PipelineJob], kind: str) -> None:
    if kind == "Pipeline":
        assert isinstance(result, PipelineJob)
        assert result.jobs == _PIPELINE_PROPERTIES["jobs"]
        assert result.inputs == _PIPELINE_PROPERTIES["inputs"]
        assert result.outputs == _PIPELINE_PROPERTIES["outputs"]
        assert result.settings == _PIPELINE_PROPERTIES["settings"]
    else:
        assert isinstance(result, CommandJob)
    assert result.job_type == kind
    assert result.name == kind.lower()
    assert result.id == f"/jobs/{kind.lower()}"


def _assert_requests(requests: list[HttpRequest], kind: str, expected: dict[str, Any]) -> None:
    assert len(requests) == 3
    assert [request.method for request in requests] == ["PUT", "GET", "GET"]
    for request in requests:
        assert request.headers["Foundry-Features"] == "Jobs=V1Preview"
        assert parse_qs(urlparse(request.url).query)["api-version"] == ["2026-01-15-preview"]
    assert urlparse(requests[0].url).path.endswith(f"/jobs/{kind.lower()}")
    assert json.loads(requests[0].body) == {"properties": expected}
    assert JobType.PIPELINE == "Pipeline"


def _assert_pipeline_jobs_requests(requests: list[HttpRequest], expected: dict[str, Any]) -> None:
    assert len(requests) == 3
    assert [request.method for request in requests] == ["PUT", "GET", "GET"]
    for request in requests:
        assert request.headers["Foundry-Features"] == "Jobs=V1Preview"
        assert parse_qs(urlparse(request.url).query)["api-version"] == ["2026-01-15-preview"]
    assert urlparse(requests[0].url).path.endswith("/jobs/pipeline")
    assert urlparse(requests[1].url).path.endswith("/jobs/pipeline")
    assert urlparse(requests[2].url).path.endswith("/jobs")
    assert parse_qs(urlparse(requests[2].url).query)["jobType"] == ["Pipeline"]
    assert json.loads(requests[0].body) == {"properties": expected}


def _download_job_response(kind: str) -> dict[str, Any]:
    return {
        "name": "download-job",
        "properties": {
            "jobType": kind,
            "status": "Completed",
            "outputs": {
                "message": {"jobOutputType": "uri_file", "assetName": "offline-output", "assetVersion": "1"},
            },
        },
    }


def _download_blob_response(prefix: str) -> dict[str, Any]:
    return {
        "blobUri": f"https://fake-storage.blob.core.windows.net/outputs/{prefix}",
        "storageAccountArmId": "/storageAccounts/fake-storage",
        "credential": {"sasUri": "https://fake-storage.blob.core.windows.net/outputs", "type": "SAS"},
    }


@pytest.mark.parametrize("kind", ["Pipeline", "Command"])
@pytest.mark.parametrize("download_all", [False, True])
def test_jobs_download_registered_outputs(
    kind: str, download_all: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    response = _download_job_response(kind)
    if download_all:
        response["properties"]["outputs"]["unregistered"] = {"jobOutputType": "uri_file"}
    blob_response = _download_blob_response("jobs/run/message")
    transport = _Transport([response, {"blobReference": blob_response}])
    download = Mock(return_value=(1, 12))
    artifacts = Mock()

    with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
        monkeypatch.setattr(
            "azure.ai.projects.operations._patch_jobs.JobsOperations._download_blob_reference", download
        )
        monkeypatch.setattr(
            "azure.ai.projects.operations._patch_jobs.JobsOperations._download_default_artifacts", artifacts
        )
        client.beta.jobs.download(
            "download-job", download_path=tmp_path, output_name=None if download_all else "message", all=download_all
        )

    download.assert_called_once()
    assert download.call_args.args[0].as_dict() == blob_response
    assert download.call_args.args[1] == tmp_path / "named-outputs" / "message"
    assert len(transport.requests) == 2
    assert urlparse(transport.requests[1].url).path.endswith("/datasets/offline-output/versions/1/credentials")
    if download_all:
        artifacts.assert_called_once()
        assert "Skipping output 'unregistered'" in caplog.text
        assert "has no registered asset" in caplog.text
    else:
        artifacts.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["Pipeline", "Command"])
@pytest.mark.parametrize("download_all", [False, True])
async def test_jobs_download_registered_outputs_async(
    kind: str, download_all: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    response = _download_job_response(kind)
    if download_all:
        response["properties"]["outputs"]["unregistered"] = {"jobOutputType": "uri_file"}
    blob_response = _download_blob_response("jobs/run/message")
    transport = _AsyncTransport([response, {"blobReference": blob_response}])
    download = AsyncMock(return_value=(1, 12))
    artifacts = AsyncMock()

    async with AsyncAIProjectClient(
        endpoint=_ENDPOINT, credential=_AsyncCredential(), transport=transport  # type: ignore[arg-type]
    ) as client:
        monkeypatch.setattr(
            "azure.ai.projects.aio.operations._patch_jobs_async.JobsOperations._download_blob_reference", download
        )
        monkeypatch.setattr(
            "azure.ai.projects.aio.operations._patch_jobs_async.JobsOperations._download_default_artifacts", artifacts
        )
        await client.beta.jobs.download(
            "download-job", download_path=tmp_path, output_name=None if download_all else "message", all=download_all
        )

    download.assert_awaited_once()
    assert download.call_args.args[0].as_dict() == blob_response
    assert download.call_args.args[1] == tmp_path / "named-outputs" / "message"
    assert len(transport.requests) == 2
    assert urlparse(transport.requests[1].url).path.endswith("/datasets/offline-output/versions/1/credentials")
    if download_all:
        artifacts.assert_awaited_once()
        assert "Skipping output 'unregistered'" in caplog.text
        assert "has no registered asset" in caplog.text
    else:
        artifacts.assert_not_awaited()


def test_jobs_download_unregistered_pipeline_output(tmp_path: Path) -> None:
    response = _download_job_response("Pipeline")
    response["properties"]["outputs"]["message"].update(assetName=None, assetVersion=None, uri=None)
    transport = _Transport([response])

    with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="Output 'message' has no registered asset"):
            client.beta.jobs.download("download-job", output_name="message", download_path=tmp_path)

    assert len(transport.requests) == 1


@pytest.mark.asyncio
async def test_jobs_download_unregistered_pipeline_output_async(tmp_path: Path) -> None:
    response = _download_job_response("Pipeline")
    response["properties"]["outputs"]["message"].update(assetName=None, assetVersion=None, uri=None)
    transport = _AsyncTransport([response])

    async with AsyncAIProjectClient(
        endpoint=_ENDPOINT, credential=_AsyncCredential(), transport=transport  # type: ignore[arg-type]
    ) as client:
        with pytest.raises(ValueError, match="Output 'message' has no registered asset"):
            await client.beta.jobs.download("download-job", output_name="message", download_path=tmp_path)

    assert len(transport.requests) == 1


_OUTPUT_DOWNLOAD_CASES = [
    pytest.param("jobs/run/message", {"message": b"hello world\n"}, set(), id="exact-file"),
    pytest.param("jobs/run/empty", {"empty": b""}, set(), id="empty-file"),
    pytest.param(
        "jobs/run/output/",
        {"nested/result.txt": b"nested\n", "zero": b""},
        {"nested", "empty-directory"},
        id="folder",
    ),
    pytest.param(
        "",
        {
            "jobs/run/message": b"hello world\n",
            "jobs/run/message-other": b"sibling",
            "jobs/run/empty": b"",
            "jobs/run/output/nested/result.txt": b"nested\n",
            "jobs/run/output/zero": b"",
            "jobs/run/output-other/ignored": b"sibling",
        },
        {
            "jobs",
            "jobs/run",
            "jobs/run/output",
            "jobs/run/output/nested",
            "jobs/run/output/empty-directory",
            "jobs/run/output-other",
        },
        id="container",
    ),
]


@pytest.fixture
def output_blob_contents() -> dict[str, bytes]:
    return {
        "jobs/run/message": b"hello world\n",
        "jobs/run/message-other": b"sibling",
        "jobs/run/empty": b"",
        "jobs/run/output": b"",
        "jobs/run/output/nested": b"",
        "jobs/run/output/nested/result.txt": b"nested\n",
        "jobs/run/output/zero": b"",
        "jobs/run/output/empty-directory": b"",
        "jobs/run/output-other/ignored": b"sibling",
    }


def _list_output_blobs(
    contents: dict[str, bytes], name_starts_with: Optional[str] = None, **kwargs: Any
) -> list[SimpleNamespace]:
    return [
        SimpleNamespace(
            name=name,
            size=len(content),
            metadata={"hdi_isfolder": "true"} if name.endswith("/empty-directory") else {},
        )
        for name, content in contents.items()
        if name.startswith(name_starts_with or "")
    ]


def _assert_downloaded_output(
    destination: Path, result: tuple[int, int], expected_files: dict[str, bytes], expected_dirs: set[str]
) -> None:
    assert result == (len(expected_files), sum(len(content) for content in expected_files.values()))
    assert {
        path.relative_to(destination).as_posix(): path.read_bytes() for path in destination.rglob("*") if path.is_file()
    } == expected_files
    assert {
        path.relative_to(destination).as_posix() for path in destination.rglob("*") if path.is_dir()
    } == expected_dirs


@pytest.mark.parametrize("prefix, expected_files, expected_dirs", _OUTPUT_DOWNLOAD_CASES)
def test_jobs_download_blob_reference(
    prefix: str,
    expected_files: dict[str, bytes],
    expected_dirs: set[str],
    output_blob_contents: dict[str, bytes],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    container = MagicMock()
    container.__enter__.return_value = container
    container.list_blobs.side_effect = lambda **kwargs: _list_output_blobs(output_blob_contents, **kwargs)
    container.download_blob.side_effect = lambda *, blob, **kwargs: SimpleNamespace(
        readinto=lambda stream: stream.write(output_blob_contents[blob])
    )
    monkeypatch.setattr(
        "azure.ai.projects.operations._patch_jobs.ContainerClient.from_container_url", Mock(return_value=container)
    )

    with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=_Transport([])) as client:  # type: ignore[arg-type]
        result = client.beta.jobs._download_blob_reference(BlobReference(_download_blob_response(prefix)), tmp_path)

    _assert_downloaded_output(tmp_path, result, expected_files, expected_dirs)
    assert container.download_blob.call_count == len(expected_files)


@pytest.mark.asyncio
@pytest.mark.parametrize("prefix, expected_files, expected_dirs", _OUTPUT_DOWNLOAD_CASES)
async def test_jobs_download_blob_reference_async(
    prefix: str,
    expected_files: dict[str, bytes],
    expected_dirs: set[str],
    output_blob_contents: dict[str, bytes],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def list_blobs(**kwargs: Any) -> Any:
        for blob in _list_output_blobs(output_blob_contents, **kwargs):
            yield blob

    container = AsyncMock()
    container.__aenter__.return_value = container
    container.list_blobs = Mock(side_effect=list_blobs)
    container.download_blob.side_effect = lambda *, blob, **kwargs: SimpleNamespace(
        readinto=AsyncMock(side_effect=lambda stream: stream.write(output_blob_contents[blob]))
    )
    monkeypatch.setattr(
        "azure.ai.projects.aio.operations._patch_jobs_async.AsyncContainerClient.from_container_url",
        Mock(return_value=container),
    )

    async with AsyncAIProjectClient(
        endpoint=_ENDPOINT, credential=_AsyncCredential(), transport=_AsyncTransport([])  # type: ignore[arg-type]
    ) as client:
        result = await client.beta.jobs._download_blob_reference(
            BlobReference(_download_blob_response(prefix)), tmp_path
        )

    _assert_downloaded_output(tmp_path, result, expected_files, expected_dirs)
    assert container.download_blob.await_count == len(expected_files)


def _inline_pipeline() -> tuple[PipelineJob, CommandJob]:
    command = CommandJob(
        command="echo hello ${{inputs.name}}",
        environment_image_reference="example.azurecr.io/train:latest",
        compute=_COMPUTE,
        inputs={"name": Input(type=AssetTypes.LITERAL, value="${{parent.inputs.name}}")},
        user_assigned_identity_id="/subscriptions/test/identities/hello",
        resources=JobResourceConfiguration(
            {
                "instanceCount": 1,
                "instanceType": "Standard_D4_v3",
                "properties": {"AISuperComputer": {"SLATier": "Premium"}},
            }
        ),
    )
    pipeline = PipelineJob(
        compute_id=_COMPUTE,
        settings={"default_compute": _COMPUTE, "force_rerun": True},
        inputs={"name": Input(type=AssetTypes.LITERAL, value="world")},
        outputs={},
        jobs={"hello": command},
    )
    return pipeline, command


def _registered_component_id(name: str, version: str) -> str:
    return (
        "/subscriptions/test/resourceGroups/test/providers/Microsoft.MachineLearningServices/"
        f"workspaces/fake-account@fake-project@AML/components/{name}/versions/{version}"
    )


def _assert_registered_pipeline_requests(requests: list[HttpRequest], properties: dict[str, Any]) -> None:
    expected = deepcopy(properties)
    nodes = [
        node
        for node in expected["jobs"].values()
        if node.get("type") == "command" and isinstance(node.get("component"), dict)
    ]
    assert len(requests) == len(nodes) + 1
    for request, node in zip(requests[:-1], nodes):
        spec = node.pop("component")
        assert request.method == "PUT"
        prefix = f"{urlparse(_ENDPOINT).path}/components/{quote(spec['name'], safe='')}/versions/"
        path = urlparse(request.url).path
        assert path.startswith(prefix)
        spec["version"] = path[len(prefix) :]
        assert re.fullmatch(r"[0-9a-f]{16}", spec["version"])
        assert parse_qs(urlparse(request.url).query)["api-version"] == ["2026-01-15-preview"]
        assert json.loads(request.body) == {"properties": {"componentSpec": spec}}
        node["componentId"] = _registered_component_id(spec["name"], spec["version"])
    assert json.loads(requests[-1].body) == {"properties": expected}


def _assert_inline_request(requests: list[HttpRequest]) -> None:
    request = requests[-1]
    assert request.method == "PUT"
    assert request.headers["Foundry-Features"] == "Jobs=V1Preview"
    _assert_registered_pipeline_requests(requests, _INLINE_PIPELINE_PROPERTIES)


def _two_code_job(tmp_path: Path) -> tuple[PipelineJob, dict[str, Path]]:
    code_dirs = {node: tmp_path / node for node in ("produce", "consume")}
    for node, code_dir in code_dirs.items():
        code_dir.mkdir()
        (code_dir / f"{node}.py").write_text(f"print({node!r})", encoding="utf-8")
    job = _TWO_CODE_BUILDER(
        compute_id=_COMPUTE,
        image="example.azurecr.io/train:latest",
        node_uai_id="/subscriptions/test/identities/hello",
        instance_type="Singularity.D4_v3",
        producer_code_dir=str(code_dirs["produce"]),
        consumer_code_dir=str(code_dirs["consume"]),
    )
    return job, code_dirs


def _code_uri(name: str, version: str) -> str:
    return f"azureai://accounts/fake-account/projects/fake-project/data/{name}/versions/{version}"


def _uploaded_code(name: str, version: str) -> DatasetVersion:
    return DatasetVersion(
        {
            "id": _code_uri(name, version),
            "name": name,
            "version": version,
            "type": "uri_folder",
            "dataUri": "azureml://datastores/test/paths/code/",
        }
    )


def _assert_two_code_request(requests: list[HttpRequest], code_uris: dict[str, str]) -> None:
    request = requests[-1]
    assert request.method == "PUT"
    assert request.headers["Foundry-Features"] == "Jobs=V1Preview"
    assert parse_qs(urlparse(request.url).query)["api-version"] == ["2026-01-15-preview"]
    assert urlparse(request.url).path.endswith("/jobs/two-code")
    resources = {
        "instance_count": 1,
        "instance_type": "Singularity.D4_v3",
        "properties": {"AISuperComputer": {"SLATier": "Premium"}},
    }
    identity = {"type": "managed", "msi_resource_id": "/subscriptions/test/identities/hello"}
    expected = {
        "properties": {
            "jobType": "Pipeline",
            "displayName": "Two-step code SDK test",
            "computeId": _COMPUTE,
            "settings": {"default_compute": _COMPUTE, "force_rerun": True},
            "inputs": {},
            "outputs": {},
            "jobs": {
                "produce": {
                    "type": "command",
                    "component": {
                        "name": "produce",
                        "version": "1",
                        "type": "command",
                        "command": "python produce.py ${{outputs.message}}",
                        "environment": {"image": "example.azurecr.io/train:latest"},
                        "inputs": {},
                        "outputs": {"message": {"type": "uri_file"}},
                        "code": code_uris["produce"],
                    },
                    "identity": identity,
                    "resources": resources,
                    "inputs": {},
                    "outputs": {"message": {"job_output_type": "uri_file", "mode": "ReadWriteMount"}},
                },
                "consume": {
                    "type": "command",
                    "component": {
                        "name": "consume",
                        "version": "1",
                        "type": "command",
                        "command": "python consume.py ${{inputs.message}}",
                        "environment": {"image": "example.azurecr.io/train:latest"},
                        "inputs": {"message": {"type": "uri_file"}},
                        "outputs": {},
                        "code": code_uris["consume"],
                    },
                    "inputs": {
                        "message": {
                            "job_input_type": "literal",
                            "value": "${{parent.jobs.produce.outputs.message}}",
                        }
                    },
                    "outputs": {},
                    "identity": identity,
                    "resources": resources,
                },
            },
        }
    }
    _assert_registered_pipeline_requests(requests, expected["properties"])


def test_jobs_sync_create_from_command_node() -> None:
    pipeline, command = _inline_pipeline()
    transport = _Transport([_response("Pipeline")])

    with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
        _assert_job(client.pipeline_jobs.create_or_update("pipeline", pipeline), "Pipeline")

    _assert_inline_request(transport.requests)
    assert command.inputs is not None
    assert command.inputs["name"].value == "${{parent.inputs.name}}"
    assert command.resources is not None
    assert command.resources.instance_type == "Standard_D4_v3"


@pytest.mark.asyncio
async def test_jobs_async_create_from_command_node() -> None:
    pipeline, _ = _inline_pipeline()
    transport = _AsyncTransport([_response("Pipeline")])

    async with AsyncAIProjectClient(
        endpoint=_ENDPOINT, credential=_AsyncCredential(), transport=transport  # type: ignore[arg-type]
    ) as client:
        _assert_job(await client.pipeline_jobs.create_or_update("pipeline", pipeline), "Pipeline")

    _assert_inline_request(transport.requests)


def test_jobs_sync_create_from_mapping_with_command_node() -> None:
    _, command = _inline_pipeline()
    pipeline = PipelineJob(
        {
            "computeId": _COMPUTE,
            "settings": {"default_compute": _COMPUTE, "force_rerun": True},
            "inputs": {"name": Input(type=AssetTypes.LITERAL, value="world")},
            "outputs": {},
            "jobs": {"hello": command},
        }
    )

    transport = _Transport([_response("Pipeline")])
    with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
        _assert_job(client.pipeline_jobs.create_or_update("pipeline", pipeline), "Pipeline")

    _assert_inline_request(transport.requests)


def test_pipeline_composes_commands_and_preserves_raw_graph_nodes() -> None:
    first, _ = _inline_pipeline()
    raw_node = {"type": "command", "component": {"name": "raw", "version": "1"}}
    pipeline = PipelineJob(
        compute_id=_COMPUTE,
        jobs={
            "hello": CommandJob(
                command="echo hello", environment_image_reference="example.azurecr.io/train:latest", compute=_COMPUTE
            ),
            "second": CommandJob(
                command="echo again", environment_image_reference="example.azurecr.io/train:latest", compute=_COMPUTE
            ),
            "raw": raw_node,
        },
    )

    assert pipeline.jobs is not None
    assert pipeline.jobs["hello"]["component"]["command"] == "echo hello"
    assert pipeline.jobs["second"]["component"]["command"] == "echo again"
    assert pipeline.jobs["raw"] == raw_node
    assert first.jobs is not None
    assert first.jobs["hello"] == _INLINE_PIPELINE_PROPERTIES["jobs"]["hello"]


def test_pipeline_converts_value_bound_uri_folder_input() -> None:
    producer = CommandJob(
        command="python produce.py ${{outputs.bundle}}",
        environment_image_reference="example.azurecr.io/train:latest",
        compute=_COMPUTE,
        outputs={
            "bundle": Output(
                type=AssetTypes.URI_FOLDER,
                asset_name="bundle",
                mode=InputOutputModes.READ_WRITE_MOUNT,
            )
        },
    )
    consumer = CommandJob(
        command="python consume.py ${{inputs.bundle}}",
        environment_image_reference="example.azurecr.io/train:latest",
        compute=_COMPUTE,
        inputs={
            "bundle": Input(
                type=AssetTypes.URI_FOLDER,
                value="${{parent.jobs.producer.outputs.bundle}}",
            )
        },
    )

    pipeline = PipelineJob(
        compute_id=_COMPUTE,
        settings={"default_compute": _COMPUTE},
        jobs={"producer": producer, "consumer": consumer},
    )
    graph = pipeline.as_dict(exclude_readonly=True)["jobs"]

    assert graph["producer"]["component"]["outputs"]["bundle"] == {"type": "uri_folder"}
    assert graph["producer"]["outputs"]["bundle"] == {
        "job_output_type": "uri_folder",
        "mode": "ReadWriteMount",
    }
    assert graph["consumer"]["component"]["inputs"]["bundle"] == {"type": "uri_folder"}
    assert graph["consumer"]["inputs"]["bundle"] == {
        "job_input_type": "literal",
        "value": "${{parent.jobs.producer.outputs.bundle}}",
    }

    transport = _Transport([_response("Pipeline")])
    with AIProjectClient(
        endpoint=_ENDPOINT,
        credential=_Credential(),
        transport=transport,  # type: ignore[arg-type]
    ) as client:
        _assert_job(
            client.pipeline_jobs.create_or_update("folder-handoff", pipeline),
            "Pipeline",
        )

    _assert_registered_pipeline_requests(transport.requests, pipeline.as_dict(exclude_readonly=True))
    submitted_jobs = json.loads(transport.requests[-1].body)["properties"]["jobs"]
    assert re.fullmatch(r".*/components/consumer/versions/[0-9a-f]{16}", submitted_jobs["consumer"]["componentId"])
    assert submitted_jobs["consumer"]["inputs"]["bundle"] == {
        "job_input_type": "literal",
        "value": "${{parent.jobs.producer.outputs.bundle}}",
    }


def test_pipeline_uploads_both_local_code_folders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pipeline, code_dirs = _two_code_job(tmp_path)
    transport = _Transport([_response("Pipeline")])
    uploads: list[tuple[str, str, str]] = []

    def missing_asset(*, name: str, version: str) -> DatasetVersion:
        raise ResourceNotFoundError(f"Dataset {name}:{version} not found")

    def upload_folder(*, name: str, version: str, folder: str, **kwargs: Any) -> DatasetVersion:
        uploads.append((name, version, folder))
        return _uploaded_code(name, version)

    with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
        monkeypatch.setattr(client.pipeline_jobs._datasets, "get", missing_asset)
        monkeypatch.setattr(client.pipeline_jobs._datasets, "upload_folder", upload_folder)
        _assert_job(
            client.pipeline_jobs.create_or_update(
                "two-code",
                pipeline,
            ),
            "Pipeline",
        )

    assert [(name, folder) for name, _, folder in uploads] == [
        ("pipeline-component-code", str(code_dirs["produce"])),
        ("pipeline-component-code", str(code_dirs["consume"])),
    ]
    assert uploads[0][1] != uploads[1][1]
    _assert_two_code_request(
        transport.requests,
        {node: _code_uri(name, version) for node, (name, version, _) in zip(("produce", "consume"), uploads)},
    )


@pytest.mark.asyncio
async def test_pipeline_uploads_both_local_code_folders_async(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pipeline, code_dirs = _two_code_job(tmp_path)
    transport = _AsyncTransport([_response("Pipeline")])
    uploads: list[tuple[str, str, str]] = []

    async def missing_asset(*, name: str, version: str) -> DatasetVersion:
        raise ResourceNotFoundError(f"Dataset {name}:{version} not found")

    async def upload_folder(*, name: str, version: str, folder: str, **kwargs: Any) -> DatasetVersion:
        uploads.append((name, version, folder))
        return _uploaded_code(name, version)

    async with AsyncAIProjectClient(
        endpoint=_ENDPOINT, credential=_AsyncCredential(), transport=transport  # type: ignore[arg-type]
    ) as client:
        monkeypatch.setattr(client.pipeline_jobs._datasets, "get", missing_asset)
        monkeypatch.setattr(client.pipeline_jobs._datasets, "upload_folder", upload_folder)
        _assert_job(
            await client.pipeline_jobs.create_or_update(
                "two-code",
                pipeline,
            ),
            "Pipeline",
        )

    assert [(name, folder) for name, _, folder in uploads] == [
        ("pipeline-component-code", str(code_dirs["produce"])),
        ("pipeline-component-code", str(code_dirs["consume"])),
    ]
    _assert_two_code_request(
        transport.requests,
        {node: _code_uri(name, version) for node, (name, version, _) in zip(("produce", "consume"), uploads)},
    )


def test_pipeline_does_not_submit_when_code_upload_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pipeline, _ = _two_code_job(tmp_path)
    transport = _Transport([])

    def missing_asset(*, name: str, version: str) -> DatasetVersion:
        raise ResourceNotFoundError(f"Dataset {name}:{version} not found")

    def upload_folder(*, name: str, version: str, folder: str, **kwargs: Any) -> DatasetVersion:
        raise RuntimeError("upload failed")

    with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
        monkeypatch.setattr(client.pipeline_jobs._datasets, "get", missing_asset)
        monkeypatch.setattr(client.pipeline_jobs._datasets, "upload_folder", upload_folder)
        with pytest.raises(RuntimeError, match="upload failed"):
            client.pipeline_jobs.create_or_update("two-code", pipeline)

    assert transport.requests == []


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        ({"priority": "High"}, "priority"),
        ({"inputs": {"data": Input(type=AssetTypes.URI_FILE, path="azureai:data:1")}}, "input 'data'"),
        (
            {"outputs": {"message": {"job_output_type": "uri_file", "mode": "ReadWriteMount"}}},
            "output 'message'",
        ),
        (
            {
                "inputs": {
                    "folder": Input(
                        type=AssetTypes.URI_FOLDER,
                        value="${{parent.inputs.folder}}",
                        mode=InputOutputModes.READ_ONLY_MOUNT,
                    )
                }
            },
            "input 'folder'",
        ),
        ({"compute": "/subscriptions/test/computes/other"}, "default compute"),
        ({"resources": JobResourceConfiguration({"shmSize": "1g"})}, "shmSize"),
    ],
)
def test_pipeline_rejects_unmapped_command_fields(extra: dict[str, Any], message: str) -> None:
    fields: dict[str, Any] = {
        "command": "echo hello",
        "environment_image_reference": "example.azurecr.io/train:latest",
        "compute": _COMPUTE,
    }
    fields.update(extra)
    with pytest.raises(ValueError, match=message):
        PipelineJob(compute_id=_COMPUTE, jobs={"hello": CommandJob(**fields)})


@pytest.mark.parametrize("kind", ["Command", "Pipeline"])
def test_jobs_sync_create_get_and_list(kind: str) -> None:
    job, expected = _job(kind)
    transport = _Transport([_response(kind), _response(kind), {"value": [_response("Command"), _response("Pipeline")]}])

    with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
        _assert_job(client.beta.jobs.create_or_update(kind.lower(), job), kind)
        _assert_job(client.beta.jobs.get(kind.lower()), kind)
        listed = list(client.beta.jobs.list())
        assert len(listed) == 2
        _assert_job(listed[0], "Command")
        _assert_job(listed[1], "Pipeline")

    _assert_requests(transport.requests, kind, expected)


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["Command", "Pipeline"])
async def test_jobs_async_create_get_and_list(kind: str) -> None:
    job, expected = _job(kind)
    transport = _AsyncTransport(
        [_response(kind), _response(kind), {"value": [_response("Command"), _response("Pipeline")]}]
    )

    async with AsyncAIProjectClient(
        endpoint=_ENDPOINT, credential=_AsyncCredential(), transport=transport  # type: ignore[arg-type]
    ) as client:
        _assert_job(await client.beta.jobs.create_or_update(kind.lower(), job), kind)
        _assert_job(await client.beta.jobs.get(kind.lower()), kind)
        listed = [item async for item in client.beta.jobs.list()]
        assert len(listed) == 2
        _assert_job(listed[0], "Command")
        _assert_job(listed[1], "Pipeline")

    _assert_requests(transport.requests, kind, expected)


def test_pipeline_jobs_sync_create_get_and_list() -> None:
    job, expected = _job("Pipeline")
    transport = _Transport([_response("Pipeline"), _response("Pipeline"), {"value": [_response("Pipeline")]}])

    with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
        _assert_job(client.pipeline_jobs.create_or_update("pipeline", job), "Pipeline")  # type: ignore[arg-type]
        _assert_job(client.pipeline_jobs.get("pipeline"), "Pipeline")
        listed = list(client.pipeline_jobs.list())
        assert len(listed) == 1
        _assert_job(listed[0], "Pipeline")

        with pytest.raises(TypeError, match="PipelineJob"):
            client.pipeline_jobs.create_or_update("command", _job("Command")[0])  # type: ignore[arg-type]

    _assert_pipeline_jobs_requests(transport.requests, expected)


@pytest.mark.asyncio
async def test_pipeline_jobs_async_create_get_and_list() -> None:
    job, expected = _job("Pipeline")
    transport = _AsyncTransport([_response("Pipeline"), _response("Pipeline"), {"value": [_response("Pipeline")]}])

    async with AsyncAIProjectClient(
        endpoint=_ENDPOINT, credential=_AsyncCredential(), transport=transport  # type: ignore[arg-type]
    ) as client:
        _assert_job(await client.pipeline_jobs.create_or_update("pipeline", job), "Pipeline")  # type: ignore[arg-type]
        _assert_job(await client.pipeline_jobs.get("pipeline"), "Pipeline")
        listed = [item async for item in client.pipeline_jobs.list()]
        assert len(listed) == 1
        _assert_job(listed[0], "Pipeline")

        with pytest.raises(TypeError, match="PipelineJob"):
            await client.pipeline_jobs.create_or_update("command", _job("Command")[0])  # type: ignore[arg-type]

    _assert_pipeline_jobs_requests(transport.requests, expected)


def _dsl_job(monkeypatch: pytest.MonkeyPatch, sample_name: str = "sample_pipeline_dsl.py") -> PipelineJob:
    monkeypatch.setenv("JOB_COMPUTE_ID", _COMPUTE)
    monkeypatch.setenv("JOB_NODE_UAI_RESOURCE_ID", "/subscriptions/test/identities/hello")
    monkeypatch.setenv("JOB_INSTANCE_TYPE", "Singularity.D4_v3")
    sample = runpy.run_path(str(Path(__file__).resolve().parents[2] / "samples" / "jobs" / sample_name))
    return sample["workflow"](text="hello")


def _source_dsl_job(monkeypatch: pytest.MonkeyPatch, *, nested: bool = False) -> PipelineJob:
    monkeypatch.setenv("JOB_COMPUTE_ID", _COMPUTE)
    monkeypatch.setenv("JOB_NODE_UAI_RESOURCE_ID", "/subscriptions/test/identities/hello")
    monkeypatch.setenv("JOB_INSTANCE_TYPE", "Singularity.D4_v3")
    sample = Path(__file__).resolve().parents[2] / "samples" / "jobs" / "pipeline_source"
    monkeypatch.syspath_prepend(str(sample))
    source = runpy.run_path(str(sample / "sample_pipeline_source.py"))
    if not nested:
        return source["workflow"](text=" world ")

    @dsl.pipeline(**_DSL_RUNTIME)
    def text_subgraph(text: str):
        stage = source["workflow"](text=text)
        return {"message": stage.outputs.receipt}

    @dsl.pipeline(**_DSL_RUNTIME)
    def parent_workflow(text: str):
        stage = text_subgraph(text=text)
        final = source["consume"](message=stage.outputs.message)
        return {"receipt": final.outputs.receipt}

    return parent_workflow(text=" world ")


def _dsl_components(jobs: dict[str, Any], prefix: str = "") -> dict[str, dict[str, Any]]:
    components: dict[str, dict[str, Any]] = {}
    for name, node in jobs.items():
        component = node.get("component")
        if not isinstance(component, dict):
            continue
        qualified_name = f"{prefix}{name}"
        if node["type"] == "pipeline":
            components.update(_dsl_components(component["jobs"], qualified_name + "-"))
        elif node["type"] == "command":
            components[qualified_name] = component
    return components


def _dsl_code_paths(job: PipelineJob) -> dict[str, Path]:
    assert job.jobs is not None
    return {name: Path(component["code"]) for name, component in _dsl_components(job.jobs).items()}


def test_dsl_nested_pipeline_preserves_graph_and_boundary_bindings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = _dsl_job(monkeypatch, "sample_pipeline_nested.py")
    paths = _dsl_code_paths(job)
    try:
        assert isinstance(job, PipelineJob)
        assert list(job.jobs) == ["text_subgraph", "consume"]
        stage = job.jobs["text_subgraph"]
        assert stage["type"] == "pipeline"
        assert stage["component"]["name"] == "text_subgraph"
        assert stage["component"]["version"] == "1"
        assert stage["component"]["type"] == "pipeline"
        assert stage["component"]["inputs"] == {"text": {"type": "string"}}
        assert stage["component"]["outputs"] == {"message": {"type": "uri_file"}}
        assert stage["inputs"] == {"text": {"job_input_type": "literal", "value": "${{parent.inputs.text}}"}}
        assert stage["outputs"] == {"message": {"job_output_type": "uri_file", "mode": "ReadWriteMount"}}
        children = stage["component"]["jobs"]
        assert list(children) == ["produce", "normalize"]
        assert children["produce"]["inputs"]["text"]["value"] == "${{parent.inputs.text}}"
        assert children["normalize"]["inputs"]["message"]["value"] == "${{parent.jobs.produce.outputs.message}}"
        assert children["normalize"]["outputs"]["normalized"] == {
            "job_output_type": "literal",
            "value": "${{parent.outputs.message}}",
        }
        assert job.jobs["consume"]["inputs"]["message"]["value"] == ("${{parent.jobs.text_subgraph.outputs.message}}")
        assert job.jobs["consume"]["outputs"]["receipt"] == {
            "job_output_type": "uri_file",
            "mode": "ReadWriteMount",
            "path": "${{parent.outputs.receipt}}",
        }
        assert job.outputs == {"receipt": {"jobOutputType": "uri_file", "mode": "ReadWriteMount"}}
        assert set(paths) == {"text_subgraph-produce", "text_subgraph-normalize", "consume"}
        assert len(job._component_code_dirs) == 3

        message, normalized, receipt = (tmp_path / name for name in ("message.txt", "normalized.txt", "receipt.txt"))
        for node, arguments in (
            ("text_subgraph-produce", [" hello ", str(message)]),
            ("text_subgraph-normalize", [str(message), str(normalized)]),
            ("consume", [str(normalized), str(receipt)]),
        ):
            subprocess.run(
                [sys.executable, str(paths[node] / "component.py"), *arguments],
                check=True,
                capture_output=True,
                text=True,
            )
        assert receipt.read_text(encoding="utf-8") == "HELLO"
    finally:
        for directory in job._component_code_dirs:
            directory.cleanup()

    sample = runpy.run_path(str(Path(__file__).resolve().parents[2] / "samples" / "jobs" / "sample_pipeline_nested.py"))
    standalone = sample["text_subgraph"](text="hello")
    try:
        assert isinstance(standalone, PipelineJob)
        assert list(standalone.jobs) == ["produce", "normalize"]
        assert standalone.jobs["normalize"]["outputs"]["normalized"] == {
            "job_output_type": "uri_file",
            "mode": "ReadWriteMount",
            "path": "${{parent.outputs.message}}",
        }
    finally:
        for directory in standalone._component_code_dirs:
            directory.cleanup()


def test_dsl_nested_pipeline_accepts_parent_node_outputs_and_repeated_calls() -> None:
    @dsl.component
    def produce(text: str, message: dsl.Output(type="uri_file")) -> None:
        Path(message).write_text(text, encoding="utf-8")

    @dsl.component
    def relay(message: dsl.Input(type="uri_file"), result: dsl.Output(type="uri_file")) -> None:
        Path(result).write_text(Path(message).read_text(encoding="utf-8"), encoding="utf-8")

    @dsl.pipeline(**_DSL_RUNTIME)
    def subgraph(source: dsl.Input(type="uri_file")):
        return {"file": relay(message=source).outputs.result}

    @dsl.pipeline(**_DSL_RUNTIME)
    def workflow(text: str):
        first = produce(text=text)
        stage = subgraph(source=first.outputs.message)
        repeated = subgraph(source=stage.outputs.file)
        return {"receipt": repeated.outputs.file}

    job = workflow(text="hello")
    try:
        assert list(job.jobs) == ["produce", "subgraph", "subgraph_2"]
        first, second = job.jobs["subgraph"], job.jobs["subgraph_2"]
        assert first["inputs"]["source"]["value"] == "${{parent.jobs.produce.outputs.message}}"
        assert second["inputs"]["source"]["value"] == "${{parent.jobs.subgraph.outputs.file}}"
        assert first["component"]["inputs"] == {"source": {"type": "uri_file"}}
        assert first["component"]["jobs"]["relay"]["inputs"]["message"]["value"] == "${{parent.inputs.source}}"
        assert first["component"]["jobs"]["relay"]["outputs"]["result"] == {
            "job_output_type": "literal",
            "value": "${{parent.outputs.file}}",
        }
        assert second["outputs"]["file"]["path"] == "${{parent.outputs.receipt}}"
    finally:
        for directory in job._component_code_dirs:
            directory.cleanup()


@pytest.mark.parametrize("surface", ["jobs", "pipeline_jobs"])
@pytest.mark.parametrize("different_compute", [False, True], ids=["inherited", "explicit"])
def test_dsl_nested_pipeline_preserves_compute(
    monkeypatch: pytest.MonkeyPatch, surface: str, different_compute: bool
) -> None:
    inner_compute = _COMPUTE + "-nested" if different_compute else _COMPUTE

    @dsl.component
    def write(text: str, message: dsl.Output(type="uri_file")) -> None:
        Path(message).write_text(text, encoding="utf-8")

    @dsl.pipeline(**{**_DSL_RUNTIME, "default_compute": inner_compute})
    def text_subgraph(text: str):
        return {"message": write(text=text).outputs.message}

    @dsl.pipeline(**_DSL_RUNTIME, description="Root job", tags={"scope": "root"})
    def workflow(text: str):
        return {"receipt": text_subgraph(text=text).outputs.message}

    job = workflow(text="hello")
    paths = _dsl_code_paths(job)
    transport = _Transport([_response("Pipeline")])

    def get(*, name: str, version: str) -> DatasetVersion:
        return _uploaded_code(name, version)

    try:
        assert job.compute_id == _COMPUTE
        assert job.settings["default_compute"] == _COMPUTE
        stage = job.jobs["text_subgraph"]
        expected_compute = {"compute": inner_compute} if different_compute else {}
        assert {key: value for key, value in stage.items() if key == "compute"} == expected_compute
        assert "compute" not in stage["component"]["jobs"]["write"]
        assert not {"description", "tags"} & stage["component"].keys()
        with AIProjectClient(
            endpoint=_ENDPOINT, credential=_Credential(), transport=transport  # type: ignore[arg-type]
        ) as client:
            operations = client.beta.jobs if surface == "jobs" else client.pipeline_jobs
            monkeypatch.setattr(operations._datasets, "get", get)
            operations.create_or_update(name="nested-compute", job=job)
        properties = json.loads(transport.requests[0].body)["properties"]
        wire_stage = properties["jobs"]["text_subgraph"]
        assert {key: value for key, value in wire_stage.items() if key == "compute"} == expected_compute
        assert properties["computeId"] == _COMPUTE
        assert properties["settings"]["default_compute"] == _COMPUTE
        assert properties["description"] == "Root job"
        assert properties["tags"] == {"scope": "root"}
        assert all(not path.exists() for path in paths.values())
    finally:
        for directory in job._component_code_dirs:
            directory.cleanup()


def test_dsl_nested_authoring_failures_preserve_parent_sources_and_cleanup_new_directories(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sample = Path(__file__).resolve().parents[2] / "samples" / "jobs" / "pipeline_source"
    monkeypatch.syspath_prepend(str(sample))
    source = importlib.import_module("steps.source_pipeline_components")
    original_directory = dsl.TemporaryDirectory
    paths: list[Path] = []

    def temporary_directory(*args: Any, **kwargs: Any) -> Any:
        directory = original_directory(*args, **kwargs)
        paths.append(Path(directory.name))
        return directory

    monkeypatch.setattr(dsl, "TemporaryDirectory", temporary_directory)

    @dsl.component
    def fresh(text: str, result: dsl.Output(type="uri_file")) -> None:
        Path(result).write_text(text, encoding="utf-8")

    @dsl.pipeline(**_DSL_RUNTIME)
    def broken(text: str):
        source.produce(text=text)
        fresh(text=text)
        raise RuntimeError("child authoring failed")

    @dsl.pipeline(**_DSL_RUNTIME)
    def workflow(text: str):
        first = source.produce(text=text)
        with pytest.raises(RuntimeError, match="child authoring failed"):
            broken(text=text)
        final = source.consume(message=first.outputs.message)
        return {"receipt": final.outputs.receipt}

    job = workflow(text="hello")
    try:
        assert list(job.jobs) == ["produce", "consume"]
        assert len(paths) == 2
        assert paths[0].is_dir()
        assert not paths[1].exists()
        assert len(job._component_code_dirs) == 1
        assert set(_dsl_code_paths(job).values()) == {paths[0]}
    finally:
        for directory in job._component_code_dirs:
            directory.cleanup()

    @dsl.pipeline(**_DSL_RUNTIME)
    def failing_parent(text: str):
        workflow(text=text)
        raise RuntimeError("parent authoring failed")

    with pytest.raises(RuntimeError, match="parent authoring failed"):
        failing_parent(text="hello")
    assert len(paths) == 4
    assert all(not path.exists() for path in paths)


@pytest.mark.asyncio
@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
@pytest.mark.parametrize("surface", ["jobs", "pipeline_jobs"])
@pytest.mark.parametrize("source_backed", [False, True], ids=["function-body", "source-backed"])
@pytest.mark.parametrize("outcome", ["uploaded", "cached", "upload_failed", "submit_failed"])
async def test_dsl_nested_pipeline_resolves_code_and_cleans_all_submission_paths(
    monkeypatch: pytest.MonkeyPatch, asynchronous: bool, surface: str, source_backed: bool, outcome: str
) -> None:
    job = (
        _source_dsl_job(monkeypatch, nested=True)
        if source_backed
        else _dsl_job(monkeypatch, "sample_pipeline_nested.py")
    )
    paths = _dsl_code_paths(job)
    snapshots = set(paths.values())
    versions = {_content_hash(path) for path in snapshots}
    lookups: list[tuple[str, str]] = []
    uploads: list[str] = []
    registered = {"type": "pipeline", "component": "azureml:registered-pipeline:1"}
    registered_command = {"type": "command", "component": "azureml:registered-command:1"}
    job.jobs["registered"] = registered
    job.jobs["registered_command"] = registered_command

    def get(*, name: str, version: str) -> DatasetVersion:
        assert all(path.is_dir() for path in snapshots)
        lookups.append((name, version))
        if outcome == "cached":
            return _uploaded_code(name, version)
        raise ResourceNotFoundError(f"Dataset {name}:{version} not found")

    def upload_folder(*, name: str, version: str, folder: str, **kwargs: Any) -> DatasetVersion:
        assert all(path.is_dir() for path in snapshots)
        if source_backed:
            assert (Path(folder) / "steps" / "helpers.py").is_file()
        uploads.append(folder)
        if outcome == "upload_failed" and len(uploads) == len(snapshots):
            raise RuntimeError("upload_failed")
        return _uploaded_code(name, version)

    async def get_async(**kwargs: Any) -> DatasetVersion:
        return get(**kwargs)

    async def upload_folder_async(**kwargs: Any) -> DatasetVersion:
        return upload_folder(**kwargs)

    if asynchronous:
        async_transport = _AsyncTransport([_response("Pipeline")])
        requests = async_transport.requests

        original_send_async = async_transport.send

        async def send_async(request: HttpRequest, **kwargs: Any) -> AsyncHttpResponse:
            if "/components/" in urlparse(request.url).path:
                return await original_send_async(request, **kwargs)
            requests.append(request)
            raise RuntimeError("submit_failed")

        if outcome == "submit_failed":
            monkeypatch.setattr(async_transport, "send", send_async)
        async with AsyncAIProjectClient(
            endpoint=_ENDPOINT, credential=_AsyncCredential(), transport=async_transport  # type: ignore[arg-type]
        ) as client:
            operations = client.beta.jobs if surface == "jobs" else client.pipeline_jobs
            monkeypatch.setattr(operations._datasets, "get", get_async)
            monkeypatch.setattr(operations._datasets, "upload_folder", upload_folder_async)
            if outcome.endswith("_failed"):
                with pytest.raises(RuntimeError, match=outcome):
                    await operations.create_or_update(name="nested", job=job)
            else:
                assert isinstance(await operations.create_or_update(name="nested", job=job), PipelineJob)
    else:
        sync_transport = _Transport([_response("Pipeline")])
        requests = sync_transport.requests

        original_send = sync_transport.send

        def send(request: HttpRequest, **kwargs: Any) -> HttpResponse:
            if "/components/" in urlparse(request.url).path:
                return original_send(request, **kwargs)
            requests.append(request)
            raise RuntimeError("submit_failed")

        if outcome == "submit_failed":
            monkeypatch.setattr(sync_transport, "send", send)
        with AIProjectClient(
            endpoint=_ENDPOINT, credential=_Credential(), transport=sync_transport  # type: ignore[arg-type]
        ) as sync_client:
            sync_operations = sync_client.beta.jobs if surface == "jobs" else sync_client.pipeline_jobs
            monkeypatch.setattr(sync_operations._datasets, "get", get)
            monkeypatch.setattr(sync_operations._datasets, "upload_folder", upload_folder)
            if outcome.endswith("_failed"):
                with pytest.raises(RuntimeError, match=outcome):
                    sync_operations.create_or_update(name="nested", job=job)
            else:
                assert isinstance(sync_operations.create_or_update(name="nested", job=job), PipelineJob)

    assert all(not path.exists() for path in snapshots)
    assert job._component_code_dirs == []
    assert len(snapshots) == (1 if source_backed else 3)
    assert len(lookups) == len(snapshots)
    assert {version for _, version in lookups} == versions
    assert len(uploads) == (0 if outcome == "cached" else len(snapshots))
    if outcome == "upload_failed":
        assert requests == []
    else:
        component_requests = [r for r in requests if "/components/" in urlparse(r.url).path]
        job_requests = [r for r in requests if r not in component_requests]
        assert len(job_requests) == 1
        request = job_requests[0]
        assert request.method == "PUT"
        assert urlparse(request.url).path.endswith("/jobs/nested")
        assert request.headers["Foundry-Features"] == "Jobs=V1Preview"
        assert parse_qs(urlparse(request.url).query)["api-version"] == ["2026-01-15-preview"]
        properties = json.loads(request.body)["properties"]
        components = _dsl_components(properties["jobs"])
        # Only top-level inline Commands are registered; nested Pipeline Commands stay inline.
        registered_nodes = [name for name, node in properties["jobs"].items() if "componentId" in node]
        assert len(registered_nodes) == len(component_requests) == 1
        for node_name, component_request in zip(registered_nodes, component_requests):
            spec = json.loads(component_request.body)["properties"]["componentSpec"]
            assert properties["jobs"][node_name]["componentId"] == _registered_component_id(
                spec["name"], spec["version"]
            )
            components[node_name] = spec
        assert len(components) == 3
        assert {component["code"] for component in components.values()} == {
            _code_uri(name, version) for name, version in lookups
        }
        assert properties["jobs"]["registered"] == registered
        assert properties["jobs"]["registered_command"] == registered_command


def _assert_dsl_request(requests: list[HttpRequest], uploaded: dict[str, str]) -> None:
    request = requests[-1]
    assert request.method == "PUT"
    assert request.headers["Foundry-Features"] == "Jobs=V1Preview"
    assert parse_qs(urlparse(request.url).query)["api-version"] == ["2026-01-15-preview"]
    assert re.fullmatch(r"/api/projects/fake-project/jobs/pipeline-[0-9a-f]{32}", urlparse(request.url).path)
    resources = {
        "instance_type": "Singularity.D4_v3",
        "properties": {"AISuperComputer": {"SLATier": "Premium"}},
    }
    identity = {"type": "managed", "msi_resource_id": "/subscriptions/test/identities/hello"}
    expected = {
        "properties": {
            "jobType": "Pipeline",
            "displayName": "workflow",
            "experimentName": "pipeline_samples",
            "computeId": _COMPUTE,
            "settings": {"default_compute": _COMPUTE, "force_rerun": True},
            "inputs": {"text": {"jobInputType": "literal", "value": "hello"}},
            "outputs": {"receipt": {"jobOutputType": "uri_file", "mode": "ReadWriteMount"}},
            "jobs": {
                "produce": {
                    "type": "command",
                    "component": {
                        "name": "produce",
                        "version": "1",
                        "type": "command",
                        "command": 'python component.py "${{inputs.text}}" "${{outputs.message}}"',
                        "environment": {"image": dsl._DEFAULT_IMAGE},
                        "inputs": {"text": {"type": "string"}},
                        "outputs": {"message": {"type": "uri_file"}},
                        "code": uploaded["produce"],
                    },
                    "identity": identity,
                    "resources": resources,
                    "inputs": {"text": {"job_input_type": "literal", "value": "${{parent.inputs.text}}"}},
                    "outputs": {"message": {"job_output_type": "uri_file", "mode": "ReadWriteMount"}},
                },
                "consume": {
                    "type": "command",
                    "component": {
                        "name": "consume",
                        "version": "1",
                        "type": "command",
                        "command": 'python component.py "${{inputs.message}}" "${{outputs.receipt}}"',
                        "environment": {"image": dsl._DEFAULT_IMAGE},
                        "inputs": {"message": {"type": "uri_file"}},
                        "outputs": {"receipt": {"type": "uri_file"}},
                        "code": uploaded["consume"],
                    },
                    "identity": identity,
                    "resources": resources,
                    "inputs": {
                        "message": {
                            "job_input_type": "literal",
                            "value": "${{parent.jobs.produce.outputs.message}}",
                        }
                    },
                    "outputs": {
                        "receipt": {
                            "job_output_type": "uri_file",
                            "mode": "ReadWriteMount",
                            "path": "${{parent.outputs.receipt}}",
                        }
                    },
                },
            },
        }
    }
    _assert_registered_pipeline_requests(requests, expected["properties"])


def test_dsl_component_bodies_execute_with_module_level_imports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = _dsl_job(monkeypatch)
    code = _dsl_code_paths(job)
    try:
        assert code["produce"] != code["consume"]
        assert all(path.is_dir() for path in code.values())
        for path in code.values():
            script = (path / "component.py").read_text(encoding="utf-8")
            assert "from pathlib import Path" in script
            assert "azure.ai.projects" not in script

        message = tmp_path / "message.txt"
        receipt = tmp_path / "receipt.txt"
        subprocess.run(
            [sys.executable, str(code["produce"] / "component.py"), "hello", str(message)],
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            [sys.executable, str(code["consume"] / "component.py"), str(message), str(receipt)],
            check=True,
            capture_output=True,
            text=True,
        )
        assert receipt.read_text(encoding="utf-8") == "HELLO"
    finally:
        for directory in job._component_code_dirs:
            directory.cleanup()


def test_dsl_sync_uploads_code_and_cleans_after_submission(monkeypatch: pytest.MonkeyPatch) -> None:
    job = _dsl_job(monkeypatch)
    paths = _dsl_code_paths(job)
    transport = _Transport([_response("Pipeline")])
    uploads: list[tuple[str, str]] = []

    def missing_asset(*, name: str, version: str) -> DatasetVersion:
        raise ResourceNotFoundError(f"Dataset {name}:{version} not found")

    def upload_folder(*, name: str, version: str, folder: str, **kwargs: Any) -> DatasetVersion:
        assert Path(folder).is_dir()
        uploads.append((name, folder))
        return _uploaded_code(name, version)

    with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
        monkeypatch.setattr(client.pipeline_jobs._datasets, "get", missing_asset)
        monkeypatch.setattr(client.pipeline_jobs._datasets, "upload_folder", upload_folder)
        created = client.pipeline_jobs.create_or_update(job, experiment_name="pipeline_samples")

    assert isinstance(created, PipelineJob)
    assert job.experiment_name == "pipeline_samples"
    assert len(uploads) == 2
    assert [name for name, _ in uploads] == ["pipeline-component-code", "pipeline-component-code"]
    assert [folder for _, folder in uploads] == [str(paths["produce"]), str(paths["consume"])]
    assert all(not path.exists() for path in paths.values())
    code_uris = {node: job.jobs[node]["component"]["code"] for node in ("produce", "consume")}
    _assert_dsl_request(transport.requests, code_uris)


@pytest.mark.asyncio
async def test_dsl_async_uploads_code_and_cleans_after_submission(monkeypatch: pytest.MonkeyPatch) -> None:
    job = _dsl_job(monkeypatch)
    paths = _dsl_code_paths(job)
    transport = _AsyncTransport([_response("Pipeline")])
    uploads: list[tuple[str, str]] = []

    async def missing_asset(*, name: str, version: str) -> DatasetVersion:
        raise ResourceNotFoundError(f"Dataset {name}:{version} not found")

    async def upload_folder(*, name: str, version: str, folder: str, **kwargs: Any) -> DatasetVersion:
        assert Path(folder).is_dir()
        uploads.append((name, folder))
        return _uploaded_code(name, version)

    async with AsyncAIProjectClient(
        endpoint=_ENDPOINT, credential=_AsyncCredential(), transport=transport  # type: ignore[arg-type]
    ) as client:
        monkeypatch.setattr(client.pipeline_jobs._datasets, "get", missing_asset)
        monkeypatch.setattr(client.pipeline_jobs._datasets, "upload_folder", upload_folder)
        created = await client.pipeline_jobs.create_or_update(job, experiment_name="pipeline_samples")

    assert isinstance(created, PipelineJob)
    assert len(uploads) == 2
    assert [folder for _, folder in uploads] == [str(paths["produce"]), str(paths["consume"])]
    assert all(not path.exists() for path in paths.values())
    _assert_registered_pipeline_requests(transport.requests, job.as_dict(exclude_readonly=True))
    assert json.loads(transport.requests[-1].body)["properties"]["experimentName"] == "pipeline_samples"


def test_dsl_upload_failure_cleans_code_without_put(monkeypatch: pytest.MonkeyPatch) -> None:
    job = _dsl_job(monkeypatch)
    paths = _dsl_code_paths(job)
    transport = _Transport([])
    uploads: list[str] = []

    def missing_asset(*, name: str, version: str) -> DatasetVersion:
        raise ResourceNotFoundError(f"Dataset {name}:{version} not found")

    def upload_folder(*, name: str, version: str, folder: str, **kwargs: Any) -> DatasetVersion:
        uploads.append(folder)
        if len(uploads) == 2:
            raise RuntimeError("upload failed")
        return _uploaded_code(name, version)

    with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
        monkeypatch.setattr(client.pipeline_jobs._datasets, "get", missing_asset)
        monkeypatch.setattr(client.pipeline_jobs._datasets, "upload_folder", upload_folder)
        with pytest.raises(RuntimeError, match="upload failed"):
            client.pipeline_jobs.create_or_update(job)

    assert len(uploads) == 2
    assert transport.requests == []
    assert all(not path.exists() for path in paths.values())


@pytest.mark.asyncio
async def test_dsl_async_upload_failure_cleans_code_without_put(monkeypatch: pytest.MonkeyPatch) -> None:
    job = _dsl_job(monkeypatch)
    paths = _dsl_code_paths(job)
    transport = _AsyncTransport([])
    uploads: list[str] = []

    async def missing_asset(*, name: str, version: str) -> DatasetVersion:
        raise ResourceNotFoundError(f"Dataset {name}:{version} not found")

    async def upload_folder(*, name: str, version: str, folder: str, **kwargs: Any) -> DatasetVersion:
        uploads.append(folder)
        if len(uploads) == 2:
            raise RuntimeError("upload failed")
        return _uploaded_code(name, version)

    async with AsyncAIProjectClient(
        endpoint=_ENDPOINT, credential=_AsyncCredential(), transport=transport  # type: ignore[arg-type]
    ) as client:
        monkeypatch.setattr(client.pipeline_jobs._datasets, "get", missing_asset)
        monkeypatch.setattr(client.pipeline_jobs._datasets, "upload_folder", upload_folder)
        with pytest.raises(RuntimeError, match="upload failed"):
            await client.pipeline_jobs.create_or_update(job)

    assert len(uploads) == 2
    assert transport.requests == []
    assert all(not path.exists() for path in paths.values())


@pytest.mark.parametrize(
    "default_compute, instance_type, expected_resources",
    [
        (
            "/subscriptions/test/resourceGroups/test/providers/Microsoft.MachineLearningServices/virtualClusters/vc",
            "Singularity.D4_v3",
            {"instance_type": "Singularity.D4_v3"},
        ),
        (
            "/subscriptions/test/resourceGroups/test/providers/Microsoft.CognitiveServices/accounts/test"
            "/attachedAksClusters/cpu-20261105",
            None,
            None,
        ),
    ],
)
def test_dsl_sends_only_the_resources_it_was_given(
    default_compute: str, instance_type: Optional[str], expected_resources: Optional[dict]
) -> None:
    @dsl.component
    def write(text: str, result: dsl.Output(type="uri_file")) -> None:
        from pathlib import Path

        Path(result).write_text(text, encoding="utf-8")

    settings = {
        "default_compute": default_compute,
        "user_assigned_identity_id": "/subscriptions/test/identities/hello",
    }
    if instance_type is not None:
        settings["instance_type"] = instance_type

    @dsl.pipeline(**settings)
    def workflow(text: str):
        return {"result": write(text=text).outputs.result}

    job = workflow(text="hello")
    try:
        assert job.jobs["write"].get("resources") == expected_resources
    finally:
        for directory in job._component_code_dirs:
            directory.cleanup()


def test_dsl_node_runtime_settings_write_through_to_graph() -> None:
    vc = "/subscriptions/test/resourceGroups/test/providers/Microsoft.MachineLearningServices/virtualClusters/vc"
    aks = "/subscriptions/test/resourceGroups/test/providers/Microsoft.CognitiveServices/accounts/test/attachedAksClusters/aks"
    premium = {"AISuperComputer": {"SLATier": "Premium"}}

    @dsl.component
    def write(text: str, result: dsl.Output(type="uri_file")) -> None:
        from pathlib import Path

        Path(result).write_text(text, encoding="utf-8")

    @dsl.pipeline(
        default_compute=vc,
        user_assigned_identity_id="/subscriptions/test/identities/hello",
        instance_type="Singularity.D4_v3",
    )
    def workflow(text: str):
        default = write(text=text)
        default.set_resources(properties=premium)
        scaled = write(text=text)
        scaled.set_resources(instance_count=2, shm_size="2g")
        tiered = write(text=text)
        tiered.set_resources(instance_type="Singularity.D8_v3", properties={"AISuperComputer": {"SLATier": "Basic"}})
        moved = write(text=text)
        moved.compute = aks
        moved.resources = JobResourceConfiguration(
            {"instanceCount": 3, "instanceType": "Standard_D8ds_v5", "shmSize": "4g"}
        )
        assert moved.compute == aks
        assert moved.resources.instance_count == 3
        assert moved.resources.shm_size == "4g"
        assert scaled.resources.shm_size == "2g"
        assert default.compute == vc
        return {"result": default.outputs.result}

    job = workflow(text="hello")
    try:
        nodes = job.jobs
        assert "compute" not in nodes["write"]
        assert nodes["write"]["resources"] == {
            "instance_type": "Singularity.D4_v3",
            "properties": premium,
        }
        assert nodes["write_2"]["resources"] == {
            "instance_count": 2,
            "instance_type": "Singularity.D4_v3",
            "shm_size": "2g",
        }
        assert nodes["write_3"]["resources"] == {
            "instance_type": "Singularity.D8_v3",
            "properties": {"AISuperComputer": {"SLATier": "Basic"}},
        }
        assert nodes["write_4"]["compute"] == aks
        assert nodes["write_4"]["resources"] == {
            "instance_count": 3,
            "instance_type": "Standard_D8ds_v5",
            "shm_size": "4g",
        }
    finally:
        for directory in job._component_code_dirs:
            directory.cleanup()


def test_dsl_node_queue_settings_write_through_to_graph() -> None:
    @dsl.component
    def write(text: str, result: dsl.Output(type="uri_file")) -> None:
        from pathlib import Path

        Path(result).write_text(text, encoding="utf-8")

    @dsl.pipeline(**_DSL_RUNTIME)
    def workflow(text: str):
        tiered = write(text=text)
        tiered.set_queue_settings(job_tier="Premium")
        tiered.set_queue_settings(priority="high")
        assigned = write(text=text)
        assigned.queue_settings = QueueSettings({"jobTier": "Basic", "priority": "low"})
        plain = write(text=text)
        assert tiered.queue_settings.job_tier == "Premium"
        assert tiered.queue_settings.get("priority") == "high"
        assert plain.queue_settings is None
        return {"result": tiered.outputs.result}

    job = workflow(text="hello")
    try:
        nodes = job.as_dict()["jobs"]
        assert nodes["write"]["queue_settings"] == {"job_tier": "Premium", "priority": "high"}
        assert nodes["write_2"]["queue_settings"] == {"job_tier": "Basic", "priority": "low"}
        assert "queue_settings" not in nodes["write_3"]
        assert "properties" not in nodes["write"]["resources"]
    finally:
        for directory in job._component_code_dirs:
            directory.cleanup()


def test_dsl_display_names_match_azure_ml_authoring() -> None:
    @dsl.command_component(display_name="Write greeting")
    def write(text: str, result: dsl.Output(type="uri_file")) -> None:
        from pathlib import Path

        Path(result).write_text(text, encoding="utf-8")

    @dsl.component
    def show(message: Input(type="uri_file")) -> None:
        print(message)

    @dsl.pipeline(**_DSL_RUNTIME, display_name="Greeting step")
    def greet(text: str):
        node = write(text=text)
        return {"result": node.outputs.result}

    @dsl.pipeline(**_DSL_RUNTIME, display_name="Hello world")
    def workflow(text: str):
        first = write(text=text)
        renamed = write(text=text)
        renamed.display_name = "Write again"
        cleared = write(text=text)
        cleared.display_name = None
        plain = show(message=first.outputs.result)
        nested = greet(text=text)
        assert first.display_name == "Write greeting"
        assert plain.display_name is None
        with pytest.raises(ValueError):
            plain.display_name = " "
        show(message=nested.outputs.result)

    job = workflow(text="hello")
    try:
        assert job.display_name == "Hello world"
        nodes = job.as_dict()["jobs"]
        assert nodes["write"]["display_name"] == "Write greeting"
        assert nodes["write"]["component"]["display_name"] == "Write greeting"
        assert nodes["write_2"]["display_name"] == "Write again"
        assert nodes["write_2"]["component"]["display_name"] == "Write greeting"
        assert "display_name" not in nodes["write_3"]
        assert "display_name" not in nodes["show"]
        assert "display_name" not in nodes["show"]["component"]
        assert nodes["greet"]["display_name"] == "Greeting step"
        assert nodes["greet"]["component"]["display_name"] == "Greeting step"
    finally:
        for directory in job._component_code_dirs:
            directory.cleanup()
    with pytest.raises(ValueError):
        dsl.component(display_name="")


def _dsl_metadata_job() -> PipelineJob:
    @dsl.pipeline(
        **_DSL_RUNTIME,
        display_name="Training run",
        description="Train a model",
        tags={"team": "training"},
    )
    def workflow():
        pass

    return workflow()


@pytest.mark.parametrize("surface", ["jobs", "pipeline_jobs"])
def test_dsl_metadata_maps_to_job_and_sync_submission(surface: str) -> None:
    job = _dsl_metadata_job()
    assert (job.description, job.tags) == ("Train a model", {"team": "training"})
    transport = _Transport([_response("Pipeline")])
    with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
        operations = client.beta.jobs if surface == "jobs" else client.pipeline_jobs
        operations.create_or_update(job)
    properties = json.loads(transport.requests[-1].body)["properties"]
    assert properties["description"] == job.description == "Train a model"
    assert properties["tags"] == job.tags == {"team": "training"}
    assert properties["displayName"] == "Training run"
    assert properties["computeId"] == _COMPUTE
    assert properties["settings"] == {"default_compute": _COMPUTE, "force_rerun": True}


@pytest.mark.asyncio
@pytest.mark.parametrize("surface", ["jobs", "pipeline_jobs"])
async def test_dsl_metadata_maps_to_async_submission(surface: str) -> None:
    job = _dsl_metadata_job()
    transport = _AsyncTransport([_response("Pipeline")])
    async with AsyncAIProjectClient(
        endpoint=_ENDPOINT, credential=_AsyncCredential(), transport=transport  # type: ignore[arg-type]
    ) as client:
        operations = client.beta.jobs if surface == "jobs" else client.pipeline_jobs
        await operations.create_or_update(job)
    properties = json.loads(transport.requests[-1].body)["properties"]
    assert properties["description"] == "Train a model"
    assert properties["tags"] == {"team": "training"}


@pytest.mark.parametrize(
    "metadata",
    [
        {"tags": {"team": "training"}},
        {"tags": {}},
    ],
)
def test_dsl_nested_pipeline_rejects_job_only_metadata_without_running_builder(metadata: dict) -> None:
    calls = []

    @dsl.pipeline(**_DSL_RUNTIME, **metadata)
    def inner():
        calls.append("inner")

    @dsl.pipeline(**_DSL_RUNTIME)
    def outer():
        inner()

    with pytest.raises(ValueError, match="top-level PipelineJob metadata.*nested pipeline"):
        outer()
    assert calls == []
    job = inner()
    assert calls == ["inner"]
    assert all(getattr(job, name) == value for name, value in metadata.items())


@pytest.mark.parametrize("description", [None, "", "Explicit pipeline description"])
def test_dsl_pipeline_description_matches_azure_ml_for_jobs_and_nested_components(description: Optional[str]) -> None:
    @dsl.pipeline(**_DSL_RUNTIME, description=description)
    def inner():
        """Pipeline summary.

        Full details retain their indentation and trailing newline.
        """

    @dsl.pipeline(**_DSL_RUNTIME)
    def outer():
        inner()

    expected = description if description else inner.__doc__
    assert inner().description == expected
    node = outer().as_dict()["jobs"]["inner"]
    assert node["component"]["description"] == expected
    assert "description" not in node


def test_dsl_repeated_component_calls_get_distinct_nodes() -> None:
    @dsl.component
    def write(text: str, result: dsl.Output(type="uri_file", mode="Upload")) -> None:
        from pathlib import Path

        Path(result).write_text(text, encoding="utf-8")

    @dsl.pipeline(
        default_compute=_COMPUTE,
        user_assigned_identity_id="/subscriptions/test/identities/hello",
        instance_type="Singularity.D4_v3",
    )
    def workflow(text: str):
        first = write(text=text)
        second = write(text=text)
        return {"first": first.outputs.result, "second": second.outputs.result}

    job = workflow(text="hello")
    try:
        assert list(job.jobs) == ["write", "write_2"]
        assert job.jobs["write"]["outputs"]["result"]["path"] == "${{parent.outputs.first}}"
        assert job.jobs["write_2"]["outputs"]["result"]["path"] == "${{parent.outputs.second}}"
        assert job.jobs["write"]["outputs"]["result"]["mode"] == "Upload"
        assert _dsl_code_paths(job)["write"] != _dsl_code_paths(job)["write_2"]
    finally:
        for directory in job._component_code_dirs:
            directory.cleanup()


def test_dsl_typed_primitives_and_remote_file_input(tmp_path: Path) -> None:
    assert dsl.command_component is dsl.component

    @dsl.component
    def transform(
        count: int,
        scale: float,
        enabled: bool,
        source: dsl.Input(type="uri_file"),
        result: dsl.Output(type="uri_file"),
    ) -> None:
        from pathlib import Path

        if enabled:
            Path(result).write_text(Path(source).read_text(encoding="utf-8") * count + str(scale), encoding="utf-8")

    @dsl.pipeline(
        default_compute=_COMPUTE,
        user_assigned_identity_id="/subscriptions/test/identities/hello",
        instance_type="Singularity.D4_v3",
    )
    def workflow(count: int, scale: float, enabled: bool, source: dsl.Input(type="uri_file")):
        node = transform(count=count, scale=scale, enabled=enabled, source=source)
        return {"result": node.outputs.result}

    job = workflow(
        count=3,
        scale=1.5,
        enabled=True,
        source=dsl.Input(type="uri_file", path="azureml://datastores/test/paths/input.txt"),
    )
    try:
        assert job.inputs["count"] == {"jobInputType": "literal", "value": "3"}
        assert job.inputs["scale"] == {"jobInputType": "literal", "value": "1.5"}
        assert job.inputs["enabled"] == {"jobInputType": "literal", "value": "True"}
        assert job.inputs["source"] == {
            "jobInputType": "uri_file",
            "uri": "azureml://datastores/test/paths/input.txt",
        }
        node = job.jobs["transform"]
        assert node["component"]["inputs"] == {
            "count": {"type": "integer"},
            "scale": {"type": "number"},
            "enabled": {"type": "boolean"},
            "source": {"type": "uri_file"},
        }
        assert node["inputs"]["source"]["value"] == "${{parent.inputs.source}}"

        source = tmp_path / "source.txt"
        output = tmp_path / "output.txt"
        source.write_text("go", encoding="utf-8")
        subprocess.run(
            [
                sys.executable,
                str(_dsl_code_paths(job)["transform"] / "component.py"),
                "3",
                "1.5",
                "True",
                str(source),
                str(output),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        assert output.read_text(encoding="utf-8") == "gogogo1.5"
    finally:
        for directory in job._component_code_dirs:
            directory.cleanup()


def test_dsl_folder_handoff_with_pipeline_file_input_and_output(tmp_path: Path) -> None:
    @dsl.component
    def produce(source: dsl.Input(type="uri_file"), parts: dsl.Output(type="uri_folder")) -> None:
        from pathlib import Path

        folder = Path(parts)
        folder.mkdir(parents=True, exist_ok=True)
        for index, word in enumerate(Path(source).read_text(encoding="utf-8").split()):
            (folder / f"part-{index:04d}.txt").write_text(word, encoding="utf-8")

    @dsl.component
    def consume(parts: dsl.Input(type="uri_folder"), receipt: dsl.Output(type="uri_file")) -> None:
        from pathlib import Path

        words = [path.read_text(encoding="utf-8") for path in sorted(Path(parts).glob("part-*.txt"))]
        Path(receipt).write_text(" ".join(words).upper() + "\n", encoding="utf-8")

    @dsl.pipeline(
        default_compute=_COMPUTE,
        user_assigned_identity_id="/subscriptions/test/identities/hello",
        instance_type="Singularity.D4_v3",
    )
    def workflow(source: dsl.Input(type="uri_file")):
        first = produce(source=source)
        second = consume(parts=first.outputs.parts)
        return {"receipt": second.outputs.receipt}

    uri = "azureai://accounts/test/projects/demo/data/message/versions/1"
    job = workflow(source=dsl.Input(type="uri_file", path=uri, mode="ReadOnlyMount"))
    try:
        assert job.inputs["source"] == {"jobInputType": "uri_file", "uri": uri, "mode": "ReadOnlyMount"}
        assert job.outputs["receipt"]["jobOutputType"] == "uri_file"
        assert job.jobs["produce"]["component"]["outputs"]["parts"]["type"] == "uri_folder"
        assert job.jobs["produce"]["outputs"]["parts"] == {
            "job_output_type": "uri_folder",
            "mode": "ReadWriteMount",
        }
        assert job.jobs["consume"]["component"]["inputs"]["parts"]["type"] == "uri_folder"
        assert job.jobs["consume"]["inputs"]["parts"]["value"] == "${{parent.jobs.produce.outputs.parts}}"
        assert job.jobs["consume"]["outputs"]["receipt"]["path"] == "${{parent.outputs.receipt}}"

        source = tmp_path / "message.txt"
        source.write_text("hello foundry", encoding="utf-8")
        folder = tmp_path / "parts"
        receipt = tmp_path / "receipt.txt"
        code = _dsl_code_paths(job)
        subprocess.run(
            [sys.executable, str(code["produce"] / "component.py"), str(source), str(folder)],
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            [sys.executable, str(code["consume"] / "component.py"), str(folder), str(receipt)],
            check=True,
            capture_output=True,
            text=True,
        )
        assert receipt.read_text(encoding="utf-8") == "HELLO FOUNDRY\n"
    finally:
        for directory in job._component_code_dirs:
            directory.cleanup()


def test_dsl_rejects_unsupported_module_globals_and_outside_calls() -> None:
    @dsl.component
    def write_with_global(result: dsl.Output(type="uri_file")) -> None:
        Path(result).write_text(_COMPUTE, encoding="utf-8")

    @dsl.pipeline(
        default_compute=_COMPUTE,
        user_assigned_identity_id="/subscriptions/test/identities/hello",
        instance_type="Singularity.D4_v3",
    )
    def workflow() -> None:
        write_with_global()

    with pytest.raises(RuntimeError, match="inside a @pipeline"):
        write_with_global()
    with pytest.raises(ValueError, match="unsupported module globals"):
        workflow()


def test_dsl_source_components_run_with_helpers_imports_and_resources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = _source_dsl_job(monkeypatch)
    paths = _dsl_code_paths(job)
    snapshot = paths["produce"]
    try:
        assert snapshot == paths["consume"]
        assert len(job._component_code_dirs) == 1
        assert (snapshot / _RUNNER_NAME).is_file()
        assert (snapshot / "steps" / "source_pipeline_components.py").is_file()
        assert (snapshot / "steps" / "helpers.py").is_file()
        assert (snapshot / "steps" / "greeting.txt").read_text(encoding="utf-8").strip() == "hello"
        assert job.jobs["produce"]["component"]["command"] == (
            f"python {_RUNNER_NAME} steps.source_pipeline_components produce text:str,message:str "
            '"${{inputs.text}}" "${{outputs.message}}"'
        )
        assert job.jobs["consume"]["inputs"]["message"]["value"] == "${{parent.jobs.produce.outputs.message}}"

        source_root = Path(__file__).resolve().parents[2]
        environment = os.environ.copy()
        environment["PYTHONPATH"] = os.pathsep.join([str(source_root), environment.get("PYTHONPATH", "")])
        message = tmp_path / "message.txt"
        receipt = tmp_path / "receipt.txt"
        subprocess.run(
            [
                sys.executable,
                str(snapshot / _RUNNER_NAME),
                "steps.source_pipeline_components",
                "produce",
                "text:str,message:str",
                " world ",
                str(message),
            ],
            cwd=tmp_path,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            [
                sys.executable,
                str(snapshot / _RUNNER_NAME),
                "steps.source_pipeline_components",
                "consume",
                "message:str,receipt:str",
                str(message),
                str(receipt),
            ],
            cwd=tmp_path,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
        )
        assert message.read_text(encoding="utf-8") == "hello world"
        assert receipt.read_text(encoding="utf-8") == "HELLO WORLD"
    finally:
        for directory in job._component_code_dirs:
            directory.cleanup()


def test_dsl_source_sync_uploads_shared_snapshot_once(monkeypatch: pytest.MonkeyPatch) -> None:
    job = _source_dsl_job(monkeypatch)
    snapshot = _dsl_code_paths(job)["produce"]
    transport = _Transport([_response("Pipeline")])
    uploads: list[tuple[str, str]] = []

    def missing_asset(*, name: str, version: str) -> DatasetVersion:
        raise ResourceNotFoundError(f"Dataset {name}:{version} not found")

    def upload_folder(*, name: str, version: str, folder: str, **kwargs: Any) -> DatasetVersion:
        assert (Path(folder) / "steps" / "helpers.py").is_file()
        uploads.append((name, folder))
        return _uploaded_code(name, version)

    with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
        monkeypatch.setattr(client.pipeline_jobs._datasets, "get", missing_asset)
        monkeypatch.setattr(client.pipeline_jobs._datasets, "upload_folder", upload_folder)
        client.pipeline_jobs.create_or_update(job, experiment_name="pipeline_samples")

    assert len(uploads) == 1
    assert uploads[0][1] == str(snapshot)
    assert not snapshot.exists()
    _assert_registered_pipeline_requests(transport.requests, job.as_dict(exclude_readonly=True))
    specs = [json.loads(request.body)["properties"]["componentSpec"] for request in transport.requests[:-1]]
    assert specs[0]["code"] == specs[1]["code"] == job.jobs["produce"]["component"]["code"]
    properties = json.loads(transport.requests[-1].body)["properties"]
    assert properties["experimentName"] == "pipeline_samples"


@pytest.mark.asyncio
async def test_dsl_source_async_uploads_shared_snapshot_once(monkeypatch: pytest.MonkeyPatch) -> None:
    job = _source_dsl_job(monkeypatch)
    snapshot = _dsl_code_paths(job)["produce"]
    transport = _AsyncTransport([_response("Pipeline")])
    uploads: list[str] = []

    async def missing_asset(*, name: str, version: str) -> DatasetVersion:
        raise ResourceNotFoundError(f"Dataset {name}:{version} not found")

    async def upload_folder(*, name: str, version: str, folder: str, **kwargs: Any) -> DatasetVersion:
        uploads.append(folder)
        return _uploaded_code(name, version)

    async with AsyncAIProjectClient(
        endpoint=_ENDPOINT, credential=_AsyncCredential(), transport=transport  # type: ignore[arg-type]
    ) as client:
        monkeypatch.setattr(client.pipeline_jobs._datasets, "get", missing_asset)
        monkeypatch.setattr(client.pipeline_jobs._datasets, "upload_folder", upload_folder)
        await client.pipeline_jobs.create_or_update(job, experiment_name="pipeline_samples")

    assert uploads == [str(snapshot)]
    assert not snapshot.exists()
    _assert_registered_pipeline_requests(transport.requests, job.as_dict(exclude_readonly=True))
    specs = [json.loads(request.body)["properties"]["componentSpec"] for request in transport.requests[:-1]]
    assert specs[0]["code"] == specs[1]["code"]


def test_dsl_source_snapshot_filters_files_before_hash_and_upload(tmp_path: Path) -> None:
    root = tmp_path / "code"
    nested = root / "pkg"
    nested.mkdir(parents=True)
    (root / ".gitignore").write_text("*.tmp\n!keep.tmp\n", encoding="utf-8")
    (root / ".env").write_text("not-for-upload", encoding="utf-8")
    (root / "discard.tmp").write_text("ignored", encoding="utf-8")
    (root / "keep.tmp").write_text("included", encoding="utf-8")
    (nested / ".gitignore").write_text("private.txt\n", encoding="utf-8")
    (nested / "private.txt").write_text("ignored", encoding="utf-8")
    (nested / "public.txt").write_text("included", encoding="utf-8")

    snapshots = [tmp_path / "first", tmp_path / "second"]
    snapshots[0].mkdir()
    _stage_component_source(root, snapshots[0])
    (root / "discard.tmp").write_text("changed", encoding="utf-8")
    (nested / "private.txt").write_text("changed", encoding="utf-8")
    snapshots[1].mkdir()
    _stage_component_source(root, snapshots[1])

    assert _content_hash(snapshots[0]) == _content_hash(snapshots[1])
    assert sorted(path.relative_to(snapshots[0]).as_posix() for path in snapshots[0].rglob("*") if path.is_file()) == [
        _RUNNER_NAME,
        "keep.tmp",
        "pkg/public.txt",
    ]


def test_dsl_source_snapshot_amlignore_overrides_gitignore_and_excludes_directories(tmp_path: Path) -> None:
    root = tmp_path / "code"
    root.mkdir()
    (root / ".gitignore").write_text("keep.txt\n", encoding="utf-8")
    (root / ".amlignore").write_text("private/\n", encoding="utf-8")
    (root / "keep.txt").write_text("included", encoding="utf-8")
    private = root / "private"
    private.mkdir()
    (private / "secret.txt").write_text("excluded", encoding="utf-8")
    stage = tmp_path / "stage"
    stage.mkdir()

    _stage_component_source(root, stage)

    assert (stage / "keep.txt").read_text(encoding="utf-8") == "included"
    assert not (stage / "private").exists()
    assert not (stage / ".gitignore").exists()
    assert not (stage / ".amlignore").exists()


def test_dsl_source_snapshot_rejects_included_symlinks(tmp_path: Path) -> None:
    root = tmp_path / "code"
    root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("outside", encoding="utf-8")
    try:
        (root / "link.txt").symlink_to(outside)
    except OSError:
        pytest.skip("Symbolic links are unavailable on this host")
    stage = tmp_path / "stage"
    stage.mkdir()
    with pytest.raises(ValueError, match="included symbolic link"):
        _stage_component_source(root, stage)


@pytest.mark.skipif(os.name != "nt", reason="Windows junctions only")
def test_dsl_source_snapshot_rejects_included_junctions(tmp_path: Path) -> None:
    root = tmp_path / "code"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    link = str(root / "link").replace("'", "''")
    target = str(outside).replace("'", "''")
    subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            f"New-Item -ItemType Junction -Path '{link}' -Target '{target}' | Out-Null",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    stage = tmp_path / "stage"
    stage.mkdir()
    with pytest.raises(ValueError, match="included junction"):
        _stage_component_source(root, stage)


def test_dsl_source_requires_importable_function_inside_root(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="inside its code root"):

        @dsl.component(code=tmp_path)
        def outside(result: dsl.Output(type="uri_file")) -> None:
            Path(result).write_text("outside", encoding="utf-8")

    with pytest.raises(ValueError, match="module-level"):

        @dsl.component(code=Path(__file__).resolve().parent)
        def nested(result: dsl.Output(type="uri_file")) -> None:
            Path(result).write_text("nested", encoding="utf-8")


def test_dsl_source_runner_converts_primitive_ports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    code_root = tmp_path / "code"
    code_root.mkdir()
    module_name = "source_numeric_component"
    (code_root / f"{module_name}.py").write_text(
        "from pathlib import Path\n"
        "from azure.ai.projects.dsl import Output, component\n"
        "@component(code='.')\n"
        "def write(count: int, ratio: float, enabled: bool, result: Output(type='uri_file')) -> None:\n"
        "    Path(result).write_text(f'{count}|{ratio}|{enabled}', encoding='utf-8')\n",
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(code_root))
    writer = importlib.import_module(module_name).write

    @dsl.pipeline(
        default_compute=_COMPUTE,
        user_assigned_identity_id="/subscriptions/test/identities/hello",
        instance_type="Singularity.D4_v3",
    )
    def workflow():
        return {"result": writer(count=3, ratio=1.5, enabled=True).outputs.result}

    job = workflow()
    try:
        stage = _dsl_code_paths(job)["write"]
        assert job.jobs["write"]["component"]["command"].startswith(
            f"python {_RUNNER_NAME} {module_name} write count:int,ratio:float,enabled:bool,result:str "
        )
        environment = os.environ.copy()
        environment["PYTHONPATH"] = os.pathsep.join(
            [str(Path(__file__).resolve().parents[2]), environment.get("PYTHONPATH", "")]
        )
        result = tmp_path / "result.txt"
        subprocess.run(
            [
                sys.executable,
                str(stage / _RUNNER_NAME),
                module_name,
                "write",
                "count:int,ratio:float,enabled:bool,result:str",
                "3",
                "1.5",
                "True",
                str(result),
            ],
            cwd=tmp_path,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
        )
        assert result.read_text(encoding="utf-8") == "3|1.5|True"
    finally:
        for directory in job._component_code_dirs:
            directory.cleanup()


def test_jobs_sync_job_only_names_are_unique() -> None:
    job = PipelineJob(compute_id=_COMPUTE, jobs={})
    transport = _Transport([_response("Pipeline"), _response("Pipeline")])
    with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
        client.pipeline_jobs.create_or_update(job)
        client.pipeline_jobs.create_or_update(job)
        with pytest.raises(TypeError, match="one PipelineJob"):
            client.pipeline_jobs.create_or_update("missing-job")
        with pytest.raises(TypeError, match="A job cannot be supplied"):
            client.pipeline_jobs.create_or_update(job, job)

    paths = [urlparse(request.url).path for request in transport.requests]
    assert len(paths) == len(set(paths)) == 2
    assert all(re.fullmatch(r"/api/projects/fake-project/jobs/pipeline-[0-9a-f]{32}", path) for path in paths)


@pytest.mark.asyncio
async def test_jobs_async_job_only_names_are_unique() -> None:
    job = PipelineJob(compute_id=_COMPUTE, jobs={})
    transport = _AsyncTransport([_response("Pipeline"), _response("Pipeline")])
    async with AsyncAIProjectClient(
        endpoint=_ENDPOINT, credential=_AsyncCredential(), transport=transport  # type: ignore[arg-type]
    ) as client:
        await client.pipeline_jobs.create_or_update(job)
        await client.pipeline_jobs.create_or_update(job)

    paths = [urlparse(request.url).path for request in transport.requests]
    assert len(paths) == len(set(paths)) == 2
    assert all(re.fullmatch(r"/api/projects/fake-project/jobs/pipeline-[0-9a-f]{32}", path) for path in paths)


def test_dsl_pipeline_accepts_and_ignores_experiment_name() -> None:
    @dsl.pipeline(**_DSL_RUNTIME, experiment_name="aml-experiment")
    def inner():
        pass

    @dsl.pipeline(**_DSL_RUNTIME, experiment_name="aml-experiment")
    def outer():
        inner()

    assert inner().experiment_name is None
    job = outer()
    assert job.experiment_name is None
    assert "experimentName" not in job.as_dict()


def test_dsl_command_component_maps_azure_ml_metadata_to_component_spec() -> None:
    @dsl.command_component(
        name="custom_writer",
        version="3",
        description="Write a greeting",
        tags={"team": "training"},
        is_deterministic=False,
    )
    def write(text: str, result: dsl.Output(type="uri_file")) -> None:
        from pathlib import Path

        Path(result).write_text(text, encoding="utf-8")

    @dsl.component
    def plain(text: str) -> None:
        print(text)

    @dsl.pipeline(**_DSL_RUNTIME)
    def workflow(text: str):
        write(text=text)
        write(text=text)
        plain(text=text)

    job = workflow(text="hello")
    try:
        nodes = job.as_dict()["jobs"]
        assert set(nodes) == {"write", "write_2", "plain"}
        for node_name in ("write", "write_2"):
            spec = nodes[node_name]["component"]
            assert spec["name"] == "custom_writer"
            assert spec["version"] == "3"
            assert spec["description"] == "Write a greeting"
            assert spec["tags"] == {"team": "training"}
            assert spec["is_deterministic"] is False
        assert nodes["plain"]["component"]["name"] == "plain"
        assert not {"version", "description", "tags", "is_deterministic"} & nodes["plain"]["component"].keys()
    finally:
        for directory in job._component_code_dirs:
            directory.cleanup()


@pytest.mark.parametrize("description", [None, "", "Explicit component description"])
def test_dsl_command_component_description_matches_mldesigner(description: Optional[str]) -> None:
    @dsl.command_component(description=description)
    def write() -> None:
        """Component summary.

        Full details retain their indentation and trailing newline.
        """
        print("hello")

    @dsl.pipeline(**_DSL_RUNTIME)
    def workflow():
        write()

    job = workflow()
    try:
        expected = write.__doc__ if description is None else description
        assert job.as_dict()["jobs"]["write"]["component"]["description"] == expected
    finally:
        for directory in job._component_code_dirs:
            directory.cleanup()


@pytest.mark.parametrize(
    "unsupported, message",
    [
        ({"environment": "example.azurecr.io/other:latest"}, "environment_image_reference="),
        ({"environment": SimpleNamespace(image="example.azurecr.io/other:latest")}, "environment_image_reference="),
        ({"environment_image_reference": {"image": "example.azurecr.io/other:latest"}}, "non-empty container image"),
        ({"environment_image_reference": " "}, "non-empty container image"),
        ({"distribution": {"type": "pytorch"}}, "distribution"),
    ],
)
def test_dsl_command_component_rejects_environment_invalid_image_and_distribution(
    unsupported: dict, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        dsl.command_component(**unsupported)

    with pytest.raises(ValueError, match=message):

        @dsl.component(**unsupported)
        def write(text: str) -> None:
            print(text)


def test_dsl_command_component_image_overrides_sdk_default_image_per_component() -> None:
    @dsl.component(environment_image_reference="example.azurecr.io/prep:1")
    def prep(text: str) -> None:
        print(text)

    @dsl.command_component(environment_image_reference="example.azurecr.io/train:2")
    def train(text: str) -> None:
        print(text)

    @dsl.component
    def plain(text: str) -> None:
        print(text)

    @dsl.pipeline(**_DSL_RUNTIME)
    def inner(text: str):
        prep(text=text)
        plain(text=text)

    @dsl.pipeline(**_DSL_RUNTIME)
    def workflow(text: str):
        prep(text=text)
        prep(text=text)
        train(text=text)
        plain(text=text)
        inner(text=text)

    job = workflow(text="hello")
    try:
        nodes = job.as_dict()["jobs"]
        images = {name: node["component"]["environment"]["image"] for name, node in nodes.items() if name != "inner"}
        assert images == {
            "prep": "example.azurecr.io/prep:1",
            "prep_2": "example.azurecr.io/prep:1",
            "train": "example.azurecr.io/train:2",
            "plain": "mcr.microsoft.com/mirror/docker/library/python:3.11-slim",
        }
        nested = nodes["inner"]["component"]["jobs"]
        assert nested["prep"]["component"]["environment"]["image"] == "example.azurecr.io/prep:1"
        assert nested["plain"]["component"]["environment"]["image"] == dsl._DEFAULT_IMAGE
    finally:
        for directory in job._component_code_dirs:
            directory.cleanup()


def test_dsl_pipeline_rejects_environment_image_reference() -> None:
    with pytest.raises(TypeError, match="environment_image_reference"):
        dsl.pipeline(**_DSL_RUNTIME, environment_image_reference="example.azurecr.io/train:latest")  # type: ignore[call-arg]


def test_dsl_command_component_resources_default_each_node_and_nodes_override() -> None:
    premium = {"AISuperComputer": {"SLATier": "Premium"}}

    @dsl.component(resources={"instance_count": 2, "instance_type": "Singularity.D8_v3", "properties": premium})
    def write(text: str) -> None:
        print(text)

    @dsl.component(resources=JobResourceConfiguration({"instanceCount": 4, "shmSize": "2g"}))
    def train(text: str) -> None:
        print(text)

    @dsl.pipeline(**_DSL_RUNTIME)
    def workflow(text: str):
        write(text=text)
        overridden = write(text=text)
        overridden.set_resources(instance_count=1, properties={"AISuperComputer": {"SLATier": "Basic"}})
        train(text=text)
        resized = train(text=text)
        resized.set_resources(instance_type="Singularity.D16_v3")

    job = workflow(text="hello")
    try:
        nodes = job.as_dict()["jobs"]
        assert nodes["write"]["resources"] == {
            "instance_count": 2,
            "instance_type": "Singularity.D8_v3",
            "properties": premium,
        }
        assert nodes["write_2"]["resources"] == {
            "instance_count": 1,
            "instance_type": "Singularity.D8_v3",
            "properties": {"AISuperComputer": {"SLATier": "Basic"}},
        }
        assert nodes["train"]["resources"] == {
            "instance_count": 4,
            "instance_type": "Singularity.D4_v3",
            "shm_size": "2g",
        }
        assert nodes["train_2"]["resources"] == {
            "instance_count": 4,
            "instance_type": "Singularity.D16_v3",
            "shm_size": "2g",
        }
    finally:
        for directory in job._component_code_dirs:
            directory.cleanup()
