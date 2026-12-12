# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Offline contract regressions for registering authored Command components."""

import json
import re
from copy import deepcopy
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import parse_qs, quote, unquote, urlparse

import pytest
import requests
from urllib3.response import HTTPResponse as Urllib3Response
from azure.core.exceptions import HttpResponseError, ResourceNotFoundError
from azure.core.pipeline.transport import (
    AsyncHttpResponse,
    AsyncioRequestsTransport,
    HttpRequest,
    HttpResponse,
    RequestsTransport,
)

from azure.ai.projects import AIProjectClient
from azure.ai.projects.aio import AIProjectClient as AsyncAIProjectClient
from azure.ai.projects.dsl import Output as ComponentOutput, component, load_component, pipeline
from azure.ai.projects.models import DatasetVersion, Input, InputOutputModes, PipelineJob
from azure.ai.projects.operations._job_helper import _command_component_versions

from test_pipeline_jobs import (
    _AsyncCredential,
    _AsyncJsonResponse,
    _AsyncTransport,
    _COMPUTE,
    _Credential,
    _DSL_RUNTIME,
    _ENDPOINT,
    _JsonResponse,
    _Transport,
    _response,
    _uploaded_code,
)

_SURFACES = ("pipeline_jobs", "beta.jobs")
_JOB_NAME = "hello-world"
_IMAGE = "mcr.microsoft.com/mirror/docker/library/python:3.11-slim"
# Fixture only: the returned physical-workspace ID must remain opaque.
_COMPONENT_ID = (
    "/subscriptions/test/resourceGroups/test/providers/Microsoft.MachineLearningServices/"
    "workspaces/fake-account@fake-project@AML/components/hello_world/versions/1"
)


def _author_job() -> PipelineJob:
    @component
    def hello_world(text: str, message: ComponentOutput(type="uri_file")) -> None:
        from pathlib import Path

        Path(message).write_text(text, encoding="utf-8")

    @pipeline(
        default_compute=_COMPUTE,
        user_assigned_identity_id="/subscriptions/test/identities/hello",
        instance_type="Singularity.D4_v3",
    )
    def workflow(text: str):
        hello = hello_world(text=text)
        return {"message": hello.outputs.message}

    return workflow(text="hello")


@pytest.fixture
def authored_job() -> Iterator[PipelineJob]:
    job = _author_job()
    try:
        yield job
    finally:
        for directory in job._component_code_dirs:
            directory.cleanup()


def _job_path(surface: str) -> str:  # pylint: disable=unused-argument
    # Both surfaces submit through the /jobs collection.
    return f"{urlparse(_ENDPOINT).path}/jobs/{_JOB_NAME}"


class _RegistrationScenario:
    def __init__(self, job: PipelineJob, surface: str, *, fail_registration: bool = False) -> None:
        self.authored = deepcopy(job.as_dict(exclude_readonly=True))
        self.spec = self.authored["jobs"]["hello_world"]["component"]
        self.component_prefix = f"{urlparse(_ENDPOINT).path}/components/{quote(self.spec['name'], safe='')}/versions/"
        self.job_path = _job_path(surface)
        self.fail_registration = fail_registration
        self.events: list[str] = []
        self.submissions: list[dict[str, Any]] = []
        self.registrations: list[dict[str, Any]] = []
        self.versions: list[str] = []
        self.code_uri: str = ""

    def uploaded_authoring(self) -> dict[str, Any]:
        authored = deepcopy(self.authored)
        authored["jobs"]["hello_world"]["component"]["code"] = self.code_uri
        return authored

    def registered_payload(self) -> dict[str, Any]:
        payload = self.uploaded_authoring()
        node = payload["jobs"]["hello_world"]
        del node["component"]
        node["componentId"] = _COMPONENT_ID
        return payload

    def respond(self, request: HttpRequest) -> tuple[dict[str, Any], int]:
        assert request.method == "PUT", "Submission must not GET each component by default."
        url = urlparse(request.url)
        body = json.loads(request.body)
        if url.path.startswith(self.component_prefix):
            self.events.append("register")
            assert self.code_uri, "Source upload must finish before component registration."
            assert parse_qs(url.query)["api-version"] == ["2026-01-15-preview"]
            version_segment = url.path[len(self.component_prefix) :]
            version = unquote(version_segment)
            explicit_version = self.spec.get("version")
            if explicit_version is None:
                assert re.fullmatch(r"[0-9a-f]{16}", version), "Component version must be derived from content."
            else:
                assert version_segment == quote(explicit_version, safe=""), "Explicit versions must be kept."
            spec = deepcopy(self.spec)
            spec["code"] = self.code_uri
            spec["version"] = version
            assert body == {"properties": {"componentSpec": spec}}
            self.versions.append(version)
            self.registrations.append(body)
            if self.fail_registration:
                return {"error": {"code": "InvalidComponent", "message": "Component registration rejected"}}, 400
            return {"id": _COMPONENT_ID, "properties": {"componentSpec": spec}}, 201
        assert url.path == self.job_path, f"Unexpected request: {request.method} {request.url}"
        self.events.append("job")
        assert request.headers["Foundry-Features"] == "Jobs=V1Preview"
        assert parse_qs(url.query)["api-version"] == ["2026-01-15-preview"]
        self.submissions.append(body["properties"])
        return {"name": _JOB_NAME, "id": f"/jobs/{_JOB_NAME}", "properties": body["properties"]}, 200


class _RegistrationTransport(_Transport):
    def __init__(self, scenario: _RegistrationScenario) -> None:
        super().__init__([])
        self.scenario = scenario

    def send(self, request: HttpRequest, **kwargs: Any) -> HttpResponse:
        self.requests.append(request)
        payload, status = self.scenario.respond(request)
        response = _JsonResponse(request, payload)
        response.status_code = status
        return response


class _AsyncRegistrationTransport(_AsyncTransport):
    def __init__(self, scenario: _RegistrationScenario) -> None:
        super().__init__([])
        self.scenario = scenario

    async def send(self, request: HttpRequest, **kwargs: Any) -> AsyncHttpResponse:
        self.requests.append(request)
        payload, status = self.scenario.respond(request)
        response = _AsyncJsonResponse(request, payload)
        response.status_code = status
        return response


def _mock_source_upload(
    operations: Any, scenario: _RegistrationScenario, monkeypatch: pytest.MonkeyPatch, *, is_async: bool = False
) -> None:
    def missing_asset(*, name: str, version: str) -> DatasetVersion:
        raise ResourceNotFoundError(f"Dataset {name}:{version} not found")

    def upload_folder(*, name: str, version: str, folder: str, **kwargs: Any) -> DatasetVersion:
        assert (Path(folder) / "component.py").is_file()
        scenario.events.append("upload")
        uploaded = _uploaded_code(name, version)
        assert uploaded.id is not None
        scenario.code_uri = uploaded.id
        return uploaded

    async def missing_asset_async(*, name: str, version: str) -> DatasetVersion:
        return missing_asset(name=name, version=version)

    async def upload_folder_async(*, name: str, version: str, folder: str, **kwargs: Any) -> DatasetVersion:
        return upload_folder(name=name, version=version, folder=folder, **kwargs)

    monkeypatch.setattr(operations._datasets, "get", missing_asset_async if is_async else missing_asset)
    monkeypatch.setattr(operations._datasets, "upload_folder", upload_folder_async if is_async else upload_folder)


def _assert_registered_submission(scenario: _RegistrationScenario, job: PipelineJob) -> None:
    assert scenario.events[:3] == ["upload", "register", "job"]
    assert scenario.submissions[-1] == scenario.registered_payload()
    # Existing code-URI resolution may update code; registration must retain the authored component.
    assert job.as_dict(exclude_readonly=True) == scenario.uploaded_authoring()


def _mock_requests_session(scenario: _RegistrationScenario, monkeypatch: pytest.MonkeyPatch) -> requests.Session:
    session = requests.Session()

    def respond(method: str, url: str, **kwargs: Any) -> requests.Response:
        request = HttpRequest(method, url, headers=kwargs.get("headers"), data=kwargs.get("data"))
        payload, status = scenario.respond(request)
        response = requests.Response()
        response.status_code = status
        response.headers["Content-Type"] = "application/json"
        response.url = url
        response._content = json.dumps(payload).encode()
        response._content_consumed = True
        response.raw = Urllib3Response(body=response._content, status=status, headers=response.headers)
        return response

    monkeypatch.setattr(session, "request", respond)
    return session


def test_registration_with_standard_core_rest_responses(
    authored_job: PipelineJob, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenario = _RegistrationScenario(authored_job, "pipeline_jobs")
    with _mock_requests_session(scenario, monkeypatch) as session:
        transport = RequestsTransport(session=session, session_owner=False)
        with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
            _mock_source_upload(client.pipeline_jobs, scenario, monkeypatch)
            client.pipeline_jobs.create_or_update(_JOB_NAME, authored_job)
    _assert_registered_submission(scenario, authored_job)


@pytest.mark.asyncio
async def test_registration_with_standard_core_rest_responses_async(
    authored_job: PipelineJob, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenario = _RegistrationScenario(authored_job, "pipeline_jobs")
    with _mock_requests_session(scenario, monkeypatch) as session:
        transport = AsyncioRequestsTransport(session=session, session_owner=False)
        async with AsyncAIProjectClient(
            endpoint=_ENDPOINT, credential=_AsyncCredential(), transport=transport  # type: ignore[arg-type]
        ) as client:
            _mock_source_upload(client.pipeline_jobs, scenario, monkeypatch, is_async=True)
            await client.pipeline_jobs.create_or_update(_JOB_NAME, authored_job)
    _assert_registered_submission(scenario, authored_job)


@pytest.mark.parametrize("surface", _SURFACES)
@pytest.mark.parametrize(
    "component_name, component_version",
    [("hello_world", "1"), ("hello/world name", "release/1+candidate")],
)
def test_pipeline_registers_command_after_upload_and_preserves_reusable_authoring(
    authored_job: PipelineJob,
    surface: str,
    component_name: str,
    component_version: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    authored_job.jobs["hello_world"]["component"]["name"] = component_name
    authored_job.jobs["hello_world"]["component"]["version"] = component_version
    scenario = _RegistrationScenario(authored_job, surface)
    transport = _RegistrationTransport(scenario)
    with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
        operations = client.pipeline_jobs if surface == "pipeline_jobs" else client.beta.jobs
        _mock_source_upload(operations, scenario, monkeypatch)
        for _ in range(2):
            assert isinstance(operations.create_or_update(_JOB_NAME, authored_job), PipelineJob)
            _assert_registered_submission(scenario, authored_job)
    assert len(scenario.submissions) == 2
    assert all(request.method == "PUT" for request in transport.requests)


@pytest.mark.asyncio
@pytest.mark.parametrize("surface", _SURFACES)
@pytest.mark.parametrize(
    "component_name, component_version",
    [("hello_world", "1"), ("hello/world name", "release/1+candidate")],
)
async def test_pipeline_registers_command_after_upload_and_preserves_reusable_authoring_async(
    authored_job: PipelineJob,
    surface: str,
    component_name: str,
    component_version: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    authored_job.jobs["hello_world"]["component"]["name"] = component_name
    authored_job.jobs["hello_world"]["component"]["version"] = component_version
    scenario = _RegistrationScenario(authored_job, surface)
    transport = _AsyncRegistrationTransport(scenario)
    async with AsyncAIProjectClient(
        endpoint=_ENDPOINT, credential=_AsyncCredential(), transport=transport  # type: ignore[arg-type]
    ) as client:
        operations = client.pipeline_jobs if surface == "pipeline_jobs" else client.beta.jobs
        _mock_source_upload(operations, scenario, monkeypatch, is_async=True)
        for _ in range(2):
            assert isinstance(await operations.create_or_update(_JOB_NAME, authored_job), PipelineJob)
            _assert_registered_submission(scenario, authored_job)
    assert len(scenario.submissions) == 2
    assert all(request.method == "PUT" for request in transport.requests)


@pytest.mark.parametrize("surface", _SURFACES)
def test_component_registration_failure_prevents_job_without_inline_fallback(
    authored_job: PipelineJob, surface: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenario = _RegistrationScenario(authored_job, surface, fail_registration=True)
    transport = _RegistrationTransport(scenario)
    with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
        operations = client.pipeline_jobs if surface == "pipeline_jobs" else client.beta.jobs
        _mock_source_upload(operations, scenario, monkeypatch)
        with pytest.raises(HttpResponseError, match="Component registration rejected"):
            operations.create_or_update(_JOB_NAME, authored_job)
    assert scenario.events == ["upload", "register"]
    assert scenario.submissions == []
    assert authored_job.as_dict(exclude_readonly=True) == scenario.uploaded_authoring()


@pytest.mark.asyncio
@pytest.mark.parametrize("surface", _SURFACES)
async def test_component_registration_failure_prevents_job_without_inline_fallback_async(
    authored_job: PipelineJob, surface: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenario = _RegistrationScenario(authored_job, surface, fail_registration=True)
    transport = _AsyncRegistrationTransport(scenario)
    async with AsyncAIProjectClient(
        endpoint=_ENDPOINT, credential=_AsyncCredential(), transport=transport  # type: ignore[arg-type]
    ) as client:
        operations = client.pipeline_jobs if surface == "pipeline_jobs" else client.beta.jobs
        _mock_source_upload(operations, scenario, monkeypatch, is_async=True)
        with pytest.raises(HttpResponseError, match="Component registration rejected"):
            await operations.create_or_update(_JOB_NAME, authored_job)
    assert scenario.events == ["upload", "register"]
    assert scenario.submissions == []
    assert authored_job.as_dict(exclude_readonly=True) == scenario.uploaded_authoring()


@pytest.mark.parametrize("surface", _SURFACES)
@pytest.mark.parametrize("reference_field", ("componentId", "component"))
def test_existing_component_references_are_not_registered_or_rewritten(
    authored_job: PipelineJob, surface: str, reference_field: str
) -> None:
    assert authored_job.jobs is not None
    node = authored_job.jobs["hello_world"]
    del node["component"]
    node[reference_field] = _COMPONENT_ID
    expected = deepcopy(authored_job.as_dict(exclude_readonly=True))
    transport = _Transport([_response("Pipeline")])
    with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
        operations = client.pipeline_jobs if surface == "pipeline_jobs" else client.beta.jobs
        assert isinstance(operations.create_or_update(_JOB_NAME, authored_job), PipelineJob)
    assert len(transport.requests) == 1
    assert transport.requests[0].method == "PUT"
    assert urlparse(transport.requests[0].url).path == _job_path(surface)
    assert json.loads(transport.requests[0].body) == {"properties": expected}
    assert authored_job.as_dict(exclude_readonly=True) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("surface", _SURFACES)
@pytest.mark.parametrize("reference_field", ("componentId", "component"))
async def test_existing_component_references_are_not_registered_or_rewritten_async(
    authored_job: PipelineJob, surface: str, reference_field: str
) -> None:
    assert authored_job.jobs is not None
    node = authored_job.jobs["hello_world"]
    del node["component"]
    node[reference_field] = _COMPONENT_ID
    expected = deepcopy(authored_job.as_dict(exclude_readonly=True))
    transport = _AsyncTransport([_response("Pipeline")])
    async with AsyncAIProjectClient(
        endpoint=_ENDPOINT, credential=_AsyncCredential(), transport=transport  # type: ignore[arg-type]
    ) as client:
        operations = client.pipeline_jobs if surface == "pipeline_jobs" else client.beta.jobs
        assert isinstance(await operations.create_or_update(_JOB_NAME, authored_job), PipelineJob)
    assert len(transport.requests) == 1
    assert transport.requests[0].method == "PUT"
    assert urlparse(transport.requests[0].url).path == _job_path(surface)
    assert json.loads(transport.requests[0].body) == {"properties": expected}
    assert authored_job.as_dict(exclude_readonly=True) == expected


def test_component_decorators_and_pipeline_serialization_stay_offline() -> None:
    transport = _Transport([])
    with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport):  # type: ignore[arg-type]
        job = _author_job()
        try:
            payload = job.as_dict(exclude_readonly=True)
            spec = payload["jobs"]["hello_world"]["component"]
            assert spec["name"] == "hello_world"
            assert "version" not in spec
            assert spec["inputs"] == {"text": {"type": "string"}}
            assert spec["outputs"] == {"message": {"type": "uri_file"}}
            assert spec["environment"] == {"image": _IMAGE}
            assert transport.requests == []
        finally:
            for directory in job._component_code_dirs:
                directory.cleanup()


@pytest.mark.asyncio
async def test_component_decorators_and_pipeline_serialization_stay_offline_async() -> None:
    transport = _AsyncTransport([])
    async with AsyncAIProjectClient(
        endpoint=_ENDPOINT, credential=_AsyncCredential(), transport=transport  # type: ignore[arg-type]
    ):
        job = _author_job()
        try:
            payload = job.as_dict(exclude_readonly=True)
            spec = payload["jobs"]["hello_world"]["component"]
            assert spec["name"] == "hello_world"
            assert "version" not in spec
            assert spec["inputs"] == {"text": {"type": "string"}}
            assert spec["outputs"] == {"message": {"type": "uri_file"}}
            assert spec["environment"] == {"image": _IMAGE}
            assert transport.requests == []
        finally:
            for directory in job._component_code_dirs:
                directory.cleanup()


def _submit_fresh_authoring(monkeypatch: pytest.MonkeyPatch) -> _RegistrationScenario:
    job = _author_job()
    try:
        scenario = _RegistrationScenario(job, "pipeline_jobs")
        transport = _RegistrationTransport(scenario)
        with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
            _mock_source_upload(client.pipeline_jobs, scenario, monkeypatch)
            client.pipeline_jobs.create_or_update(_JOB_NAME, job)
        return scenario
    finally:
        for directory in job._component_code_dirs:
            directory.cleanup()


def test_identical_content_reuses_component_version_and_code_across_submissions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = _submit_fresh_authoring(monkeypatch)
    second = _submit_fresh_authoring(monkeypatch)
    assert first.versions == second.versions
    assert first.code_uri == second.code_uri
    assert "/data/pipeline-component-code/versions/" in first.code_uri
    # Identical PUT bodies keep the immutable component "code" field unchanged on re-registration.
    assert first.registrations == second.registrations


def test_resubmitting_same_job_object_reuses_component_version(
    authored_job: PipelineJob, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenario = _RegistrationScenario(authored_job, "pipeline_jobs")
    transport = _RegistrationTransport(scenario)
    with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
        _mock_source_upload(client.pipeline_jobs, scenario, monkeypatch)
        client.pipeline_jobs.create_or_update(_JOB_NAME, authored_job)
        # The first submission replaced the staged local code with its uploaded URI.
        client.pipeline_jobs.create_or_update(_JOB_NAME, authored_job)
    assert scenario.events == ["upload", "register", "job", "register", "job"]
    assert len(scenario.versions) == 2 and scenario.versions[0] == scenario.versions[1]
    assert scenario.registrations[0] == scenario.registrations[1]
    assert scenario.versions[0] == _submit_fresh_authoring(monkeypatch).versions[0]


@pytest.mark.asyncio
async def test_resubmitting_same_job_object_reuses_component_version_async(
    authored_job: PipelineJob, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenario = _RegistrationScenario(authored_job, "pipeline_jobs")
    transport = _AsyncRegistrationTransport(scenario)
    async with AsyncAIProjectClient(
        endpoint=_ENDPOINT, credential=_AsyncCredential(), transport=transport  # type: ignore[arg-type]
    ) as client:
        _mock_source_upload(client.pipeline_jobs, scenario, monkeypatch, is_async=True)
        await client.pipeline_jobs.create_or_update(_JOB_NAME, authored_job)
        await client.pipeline_jobs.create_or_update(_JOB_NAME, authored_job)
    assert scenario.events == ["upload", "register", "job", "register", "job"]
    assert len(scenario.versions) == 2 and scenario.versions[0] == scenario.versions[1]
    assert scenario.registrations[0] == scenario.registrations[1]


def _versions_for(code_dir: Path, **overrides: Any) -> dict[str, str]:
    component_spec = {
        "name": "fan_out",
        "type": "command",
        "command": "python component.py",
        "code": str(code_dir),
        "environment": {"image": _IMAGE},
    }
    component_spec.update(overrides)
    return _command_component_versions({"fan_out": {"type": "command", "component": component_spec}}, {})


def test_component_version_changes_with_code_or_spec_content(tmp_path: Path) -> None:
    first, second = tmp_path / "first", tmp_path / "second"
    for directory in (first, second):
        directory.mkdir()
        (directory / "component.py").write_text("print('a')\n", encoding="utf-8")
    baseline = _versions_for(first)["fan_out"]
    assert re.fullmatch(r"[0-9a-f]{16}", baseline)
    # The staging location does not participate; only content does.
    assert _versions_for(second)["fan_out"] == baseline
    (second / "component.py").write_text("print('b')\n", encoding="utf-8")
    assert _versions_for(second)["fan_out"] != baseline
    assert _versions_for(first, command="python other.py")["fan_out"] != baseline
    # Explicit versions are not derived.
    assert _versions_for(first, version="2") == {}


def _author_greeting_job(greeting: str) -> PipelineJob:
    if greeting == "hello":

        @component
        def hello_world(message: ComponentOutput(type="uri_file")) -> None:
            from pathlib import Path

            Path(message).write_text("hello", encoding="utf-8")

    else:

        @component
        def hello_world(message: ComponentOutput(type="uri_file")) -> None:  # type: ignore[no-redef]
            from pathlib import Path

            Path(message).write_text("hello again", encoding="utf-8")

    @pipeline(
        default_compute=_COMPUTE,
        user_assigned_identity_id="/subscriptions/test/identities/hello",
        instance_type="Singularity.D4_v3",
    )
    def workflow():
        return {"message": hello_world().outputs.message}

    return workflow()


def _submit_job(job: PipelineJob, monkeypatch: pytest.MonkeyPatch) -> _RegistrationScenario:
    try:
        scenario = _RegistrationScenario(job, "pipeline_jobs")
        transport = _RegistrationTransport(scenario)
        with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
            _mock_source_upload(client.pipeline_jobs, scenario, monkeypatch)
            client.pipeline_jobs.create_or_update(_JOB_NAME, job)
        return scenario
    finally:
        for directory in job._component_code_dirs:
            directory.cleanup()


def test_changed_component_code_without_explicit_version_registers_new_version(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = _submit_job(_author_greeting_job("hello"), monkeypatch)
    unchanged = _submit_job(_author_greeting_job("hello"), monkeypatch)
    changed = _submit_job(_author_greeting_job("hello again"), monkeypatch)
    assert unchanged.versions == first.versions
    assert changed.versions != first.versions
    assert all(re.fullmatch(r"[0-9a-f]{16}", version) for version in first.versions + changed.versions)


def test_explicit_component_version_is_kept_when_code_changes(monkeypatch: pytest.MonkeyPatch) -> None:
    versions = []
    for greeting in ("hello", "hello again"):
        job = _author_greeting_job(greeting)
        assert job.jobs is not None
        job.jobs["hello_world"]["component"]["version"] = "2.0.0"
        versions += _submit_job(job, monkeypatch).versions
    assert versions == ["2.0.0", "2.0.0"]


def _author_metadata_job(**metadata: Any) -> PipelineJob:
    @component(**metadata)
    def hello_world(message: ComponentOutput(type="uri_file")) -> None:
        """Write a greeting.

        Preserve the full component docstring in registration.
        """
        from pathlib import Path

        Path(message).write_text("hello", encoding="utf-8")

    @pipeline(
        default_compute=_COMPUTE,
        user_assigned_identity_id="/subscriptions/test/identities/hello",
    )
    def workflow():
        return {"message": hello_world().outputs.message}

    return workflow()


def test_component_metadata_is_registered_under_component_name(monkeypatch: pytest.MonkeyPatch) -> None:
    metadata = {
        "name": "greeting_writer",
        "version": "3",
        "description": "Write a greeting",
        "tags": {"team": "training"},
        "is_deterministic": False,
    }
    scenario = _submit_job(_author_metadata_job(**metadata), monkeypatch)
    assert scenario.versions == ["3"]
    spec = scenario.registrations[0]["properties"]["componentSpec"]
    assert {key: spec[key] for key in metadata} == metadata
    assert scenario.component_prefix.endswith("/components/greeting_writer/versions/")
    assert "hello_world" in scenario.submissions[-1]["jobs"]


@pytest.mark.parametrize("metadata", [{}, {"description": None}, {"description": ""}])
def test_component_docstring_description_reaches_registration(
    monkeypatch: pytest.MonkeyPatch, metadata: dict[str, Any]
) -> None:
    job = _author_metadata_job(**metadata)
    assert job.jobs is not None
    expected = metadata.get("description")
    if expected is None:
        expected = "Write a greeting.\n\n        Preserve the full component docstring in registration.\n        "
    scenario = _submit_job(job, monkeypatch)
    assert scenario.registrations[0]["properties"]["componentSpec"]["description"] == expected
    submitted = scenario.submissions[-1]["jobs"]["hello_world"]
    assert submitted["componentId"] == _COMPONENT_ID
    assert "component" not in submitted


def test_component_name_without_version_still_derives_content_version(monkeypatch: pytest.MonkeyPatch) -> None:
    named = _submit_job(_author_metadata_job(name="greeting_writer"), monkeypatch)
    renamed = _submit_job(_author_metadata_job(name="greeting_writer_v2"), monkeypatch)
    assert named.component_prefix.endswith("/components/greeting_writer/versions/")
    assert re.fullmatch(r"[0-9a-f]{16}", named.versions[0])
    assert re.fullmatch(r"[0-9a-f]{16}", renamed.versions[0])
    assert named.versions != renamed.versions


def test_component_image_is_registered_and_changes_content_version(monkeypatch: pytest.MonkeyPatch) -> None:
    default = _submit_job(_author_metadata_job(), monkeypatch)
    custom = _submit_job(_author_metadata_job(environment_image_reference="example.azurecr.io/custom:1"), monkeypatch)
    assert default.registrations[0]["properties"]["componentSpec"]["environment"] == {"image": _IMAGE}
    assert custom.registrations[0]["properties"]["componentSpec"]["environment"] == {
        "image": "example.azurecr.io/custom:1"
    }
    assert custom.versions != default.versions


_REGISTRY_COMPONENT_ID = "azureml://registries/shared/components/greet/versions/2"


def test_loaded_component_is_a_component_id_node_sent_without_registration() -> None:
    greet = load_component(_REGISTRY_COMPONENT_ID)

    @pipeline(**_DSL_RUNTIME)
    def workflow(audience: str):
        first = greet(audience=audience)
        greet(audience="again", previous=first.outputs.greeting)

    job = workflow(audience="docs")
    assert job.jobs == {
        "greet": {
            "type": "command",
            "componentId": _REGISTRY_COMPONENT_ID,
            "inputs": {"audience": {"job_input_type": "literal", "value": "${{parent.inputs.audience}}"}},
            "outputs": {},
            "identity": {"type": "managed", "msi_resource_id": _DSL_RUNTIME["user_assigned_identity_id"]},
            "resources": {"instance_type": _DSL_RUNTIME["instance_type"]},
        },
        "greet_2": {
            "type": "command",
            "componentId": _REGISTRY_COMPONENT_ID,
            "inputs": {
                "audience": {"job_input_type": "literal", "value": "again"},
                "previous": {"job_input_type": "literal", "value": "${{parent.jobs.greet.outputs.greeting}}"},
            },
            "outputs": {},
            "identity": {"type": "managed", "msi_resource_id": _DSL_RUNTIME["user_assigned_identity_id"]},
            "resources": {"instance_type": _DSL_RUNTIME["instance_type"]},
        },
    }
    expected = deepcopy(job.as_dict(exclude_readonly=True))
    transport = _Transport([_response("Pipeline")])
    with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
        client.pipeline_jobs.create_or_update(_JOB_NAME, job)
    assert [request.method for request in transport.requests] == ["PUT"]
    assert json.loads(transport.requests[0].body) == {"properties": expected}


def test_loaded_component_output_feeds_an_authored_component() -> None:
    greet = load_component(_REGISTRY_COMPONENT_ID)

    @component
    def shout(greeting: Input(type="uri_file"), loud: ComponentOutput(type="uri_file")) -> None:
        from pathlib import Path

        Path(loud).write_text(Path(greeting).read_text(encoding="utf-8").upper(), encoding="utf-8")

    @pipeline(**_DSL_RUNTIME)
    def workflow():
        loud = shout(greeting=greet(audience="docs").outputs.greeting)
        return {"loud": loud.outputs.loud}

    job = workflow()
    try:
        assert job.jobs is not None
        assert job.jobs["shout"]["inputs"]["greeting"] == {
            "job_input_type": "literal",
            "value": "${{parent.jobs.greet.outputs.greeting}}",
        }
        # The consuming port's type is declared on the loaded node so the service links the edge.
        assert job.jobs["greet"]["outputs"] == {
            "greeting": {"job_output_type": "uri_file", "mode": InputOutputModes.READ_WRITE_MOUNT}
        }
    finally:
        for directory in job._component_code_dirs:
            directory.cleanup()


def test_loaded_component_output_cannot_be_a_pipeline_output() -> None:
    greet = load_component(_REGISTRY_COMPONENT_ID)

    @pipeline(**_DSL_RUNTIME)
    def workflow():
        return {"greeting": greet(audience="docs").outputs.greeting}

    with pytest.raises(TypeError, match="output of a loaded component"):
        workflow()


@pytest.mark.parametrize("component_id", ("greet", "azureml:greet:2", "azureml://registries/shared/components/greet"))
def test_load_component_requires_a_component_version_id(component_id: str) -> None:
    with pytest.raises(ValueError, match="component version ID"):
        load_component(component_id)


def test_loaded_component_must_be_called_inside_a_pipeline() -> None:
    with pytest.raises(RuntimeError, match="inside a @pipeline"):
        load_component(_REGISTRY_COMPONENT_ID)(audience="docs")


_PROJECT_COMPONENT_ID = (
    "/subscriptions/sub/resourceGroups/rg/providers/Microsoft.MachineLearningServices/workspaces/"
    "hub@project@AML/components/shout/versions/1"
)
_SHOUT_RESOURCE = {
    "id": _PROJECT_COMPONENT_ID,
    "properties": {
        "componentSpec": {
            "name": "shout",
            "version": "1",
            "type": "command",
            "inputs": {"greeting": {"type": "uri_file"}},
            "outputs": {"loud": {"type": "uri_file"}},
        }
    },
}


class _ComponentGetTransport(_Transport):
    def __init__(self, payload: dict[str, Any], status: int = 200) -> None:
        super().__init__([])
        self.payload, self.status = payload, status

    def send(self, request: HttpRequest, **kwargs: Any) -> HttpResponse:
        self.requests.append(request)
        response = _JsonResponse(request, self.payload)
        response.status_code = self.status
        return response


class _AsyncComponentGetTransport(_AsyncTransport):
    def __init__(self, payload: dict[str, Any], status: int = 200) -> None:
        super().__init__([])
        self.payload, self.status = payload, status

    async def send(self, request: HttpRequest, **kwargs: Any) -> AsyncHttpResponse:
        self.requests.append(request)
        response = _AsyncJsonResponse(request, self.payload)
        response.status_code = self.status
        return response


def _build_with_fetched_shout(shout: Any) -> PipelineJob:
    greet = load_component(_REGISTRY_COMPONENT_ID)

    @pipeline(**_DSL_RUNTIME)
    def workflow():
        loud = shout(greeting=greet(audience="docs").outputs.greeting)
        return {"loud": loud.outputs.loud}

    return workflow()


def _assert_fetched_shout_job(job: PipelineJob) -> None:
    assert job.jobs is not None
    assert job.jobs["shout"]["componentId"] == _PROJECT_COMPONENT_ID
    assert job.jobs["shout"]["inputs"] == {
        "greeting": {"job_input_type": "literal", "value": "${{parent.jobs.greet.outputs.greeting}}"}
    }
    assert job.jobs["shout"]["outputs"] == {
        "loud": {
            "job_output_type": "uri_file",
            "mode": InputOutputModes.READ_WRITE_MOUNT,
            "path": "${{parent.outputs.loud}}",
        }
    }
    assert job.outputs == {"loud": {"jobOutputType": "uri_file", "mode": "ReadWriteMount"}}


def test_components_get_returns_a_typed_step_referencing_the_registered_version() -> None:
    transport = _ComponentGetTransport(_SHOUT_RESOURCE)
    with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
        shout = client.beta.components.get("shout", "1")
    request = transport.requests[0]
    url = urlparse(request.url)
    assert request.method == "GET"
    assert url.path.endswith("/components/shout/versions/1")
    assert parse_qs(url.query)["api-version"] == ["2026-01-15-preview"]
    assert request.headers["Foundry-Features"] == "Jobs=V1Preview"
    _assert_fetched_shout_job(_build_with_fetched_shout(shout))


@pytest.mark.asyncio
async def test_async_components_get_returns_a_typed_step_referencing_the_registered_version() -> None:
    transport = _AsyncComponentGetTransport(_SHOUT_RESOURCE)
    async with AsyncAIProjectClient(
        endpoint=_ENDPOINT, credential=_AsyncCredential(), transport=transport  # type: ignore[arg-type]
    ) as client:
        shout = await client.beta.components.get("shout", "1")
    assert transport.requests[0].method == "GET"
    _assert_fetched_shout_job(_build_with_fetched_shout(shout))


def test_components_get_missing_version_raises_not_found() -> None:
    transport = _ComponentGetTransport({"error": {"code": "UserError", "message": "ComponentNotFound"}}, 404)
    with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
        with pytest.raises(ResourceNotFoundError):
            client.beta.components.get("missing", "1")


def test_components_get_rejects_non_command_components() -> None:
    resource = deepcopy(_SHOUT_RESOURCE)
    resource["properties"]["componentSpec"]["type"] = "pipeline"
    transport = _ComponentGetTransport(resource)
    with AIProjectClient(endpoint=_ENDPOINT, credential=_Credential(), transport=transport) as client:  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="only command components"):
            client.beta.components.get("shout", "1")


_YAML_COMPONENT = """\
$schema: https://azuremlschemas.azureedge.net/latest/commandComponent.schema.json
type: command
name: count_words
display_name: Count words
version: 1
description: Count the words in each file of a folder.
tags: {team: docs}
inputs:
  corpus: {type: uri_folder, description: Files to count}
  min_length: {type: integer, default: 1}
  label: {type: string, default: all}
outputs:
  counts: {type: uri_folder, mode: upload}
code: ./src
environment:
  image: mcr.microsoft.com/azureml/openmpi4.1.0-ubuntu22.04
command: >-
  python count.py --corpus ${{inputs.corpus}} --min-length ${{inputs.min_length}}
  --label ${{inputs.label}} --counts ${{outputs.counts}}
"""


def _write_yaml_component(tmp_path: Path, text: str = _YAML_COMPONENT) -> Path:
    (tmp_path / "src").mkdir(exist_ok=True)
    (tmp_path / "src" / "count.py").write_text("print('count')\n", encoding="utf-8")
    (tmp_path / "src" / ".env").write_text("SECRET=1\n", encoding="utf-8")
    path = tmp_path / "count_words.yml"
    path.write_text(text, encoding="utf-8")
    return path


def _author_yaml_job(component_path: Any) -> PipelineJob:
    count_words = load_component(component_path)

    @component
    def make_corpus(corpus: ComponentOutput(type="uri_folder")) -> None:
        from pathlib import Path

        (Path(corpus) / "a.txt").write_text("hello world", encoding="utf-8")

    @pipeline(**_DSL_RUNTIME)
    def workflow():
        counted = count_words(corpus=make_corpus().outputs.corpus, min_length=3)
        return {"counts": counted.outputs.counts}

    return workflow()


@pytest.mark.parametrize("as_str", (False, True))
def test_yaml_component_becomes_an_inline_command_node(tmp_path: Path, as_str: bool) -> None:
    path = _write_yaml_component(tmp_path)
    job = _author_yaml_job(str(path) if as_str else path)
    try:
        assert job.jobs is not None
        node = job.jobs["count_words"]
        spec = node["component"]
        assert spec["command"] == (
            "python count.py --corpus ${{inputs.corpus}} --min-length ${{inputs.min_length}} "
            "--label ${{inputs.label}} --counts ${{outputs.counts}}"
        )
        assert spec["environment"] == {"image": "mcr.microsoft.com/azureml/openmpi4.1.0-ubuntu22.04"}
        assert spec["inputs"] == {
            "corpus": {"type": "uri_folder", "description": "Files to count"},
            "min_length": {"type": "integer", "default": 1},
            "label": {"type": "string", "default": "all"},
        }
        assert spec["outputs"] == {"counts": {"type": "uri_folder"}}
        assert {key: spec[key] for key in ("name", "version", "display_name", "description", "tags")} == {
            "name": "count_words",
            "version": "1",
            "display_name": "Count words",
            "description": "Count the words in each file of a folder.",
            "tags": {"team": "docs"},
        }
        assert node["display_name"] == "Count words"
        assert node["inputs"] == {
            "corpus": {"job_input_type": "literal", "value": "${{parent.jobs.make_corpus.outputs.corpus}}"},
            "min_length": {"job_input_type": "literal", "value": "3"},
            "label": {"job_input_type": "literal", "value": "all"},
        }
        assert node["outputs"]["counts"]["mode"] == "upload"
        assert sorted(path.name for path in Path(spec["code"]).iterdir()) == ["count.py"]
        assert job.outputs is not None and "counts" in job.outputs
    finally:
        for directory in job._component_code_dirs:
            directory.cleanup()


@pytest.mark.parametrize(
    ("change", "message"),
    (
        (("type: command", "type: parallel"), "only command components"),
        (("code: ./src", "code: ./src\ndistribution: {type: pytorch}"), "unsupported fields"),
        (("code: ./src", "code: azureml:code:1"), "local folder"),
        (("code: ./src", "code: ./missing"), "local folder"),
        (("  image: mcr.microsoft.com", "  conda_file: env.yml\n  image: mcr.microsoft.com"), "only an image"),
        (("label: {type: string", "label: {type: mltable"), "unsupported type"),
        (("label: {type: string, default: all}", "label: {type: string, optional: true}"), "mapping with only"),
        (("--label ${{inputs.label}}", "$[[--label ${{inputs.label}}]]"), "optional"),
        (("counts: {type: uri_folder", "counts: {type: mlflow_model"), "uri_file or uri_folder"),
        (("name: count_words", "name: count-words"), "valid identifier"),
    ),
)
def test_yaml_component_rejects_unsupported_specs(tmp_path: Path, change: tuple, message: str) -> None:
    path = _write_yaml_component(tmp_path, _YAML_COMPONENT.replace(*change))
    with pytest.raises(ValueError, match=message):
        load_component(path)


def test_yaml_component_checks_inputs_when_called(tmp_path: Path) -> None:
    count_words = load_component(_write_yaml_component(tmp_path))

    @pipeline(**_DSL_RUNTIME)
    def missing():
        count_words(min_length=2)

    @pipeline(**_DSL_RUNTIME)
    def unexpected(corpus: Input(type="uri_folder")):
        count_words(corpus=corpus, colour="blue")

    with pytest.raises(TypeError, match=r"missing required inputs \['corpus'\]"):
        missing()
    with pytest.raises(TypeError, match=r"unexpected inputs \['colour'\]"):
        unexpected(corpus=Input(type="uri_folder", path="azureml://datastores/data/paths/corpus"))
