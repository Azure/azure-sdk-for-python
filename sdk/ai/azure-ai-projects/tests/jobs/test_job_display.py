# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
import datetime
import io
import json

import pytest
from azure.ai.projects.models import CommandJob, JobPriority, JobResourceConfiguration, load_job
from azure.ai.projects.models._models import CommandJob as RestCommandJob, Job
from azure.ai.projects.models._models import JobResourceConfiguration as RestJobResourceConfiguration
from azure.ai.projects._utils.model_base import SdkJSONEncoder, _deserialize


@pytest.mark.parametrize(
    "sku,label",
    [
        ("Singularity.D4_v3", "D4_v3"),
        ("Singularity.ND96r_H100_v5-n1", "ND96r_H100_v5-n1"),
        ("singularity.nd12_h100_v5-n1", "nd12_h100_v5-n1"),
        ("Standard_D4s_v5", "Standard_D4s_v5"),
        ("Singularity.custom-cluster", "Singularity.custom-cluster"),
        ("Singularity.cluster1", "Singularity.cluster1"),
        ("Singularity.gpu2-prod", "Singularity.gpu2-prod"),
        ("Singularity.D4_v3-custom-cluster", "Singularity.D4_v3-custom-cluster"),
        ("/accounts/example/computes/Singularity.D4_v3", "/accounts/example/computes/Singularity.D4_v3"),
        ("", ""),
        (None, None),
    ],
)
@pytest.mark.parametrize("from_rest", [False, True])
def test_job_display_preserves_canonical_values(sku, label, from_rest):
    data = {
        "jobType": "Command",
        "computeId": sku,
        "resources": {"instanceType": sku, "instanceCount": 1},
        "command": "echo Singularity.D4_v3",
        "tags": {"note": "Singularity.D4_v3"},
    }
    job = (
        CommandJob._from_rest_object(Job(name="test-job", properties=RestCommandJob(data)))
        if from_rest
        else CommandJob(data)
    )
    serialized = json.dumps(job, cls=SdkJSONEncoder)
    for display in (str(job), repr(job)):
        assert f"'computeId': {label!r}" in display
        assert f"'instanceType': {label!r}" in display
        assert "'command': 'echo Singularity.D4_v3'" in display
        assert "'note': 'Singularity.D4_v3'" in display
    assert isinstance(job.resources, JobResourceConfiguration)
    for display in (str(job.resources), repr(job.resources)):
        assert f"'instanceType': {label!r}" in display
    assert job.compute == sku
    assert job.resources.instance_type == sku
    assert job.as_dict() == data
    assert json.dumps(job, cls=SdkJSONEncoder) == serialized
    assert json.loads(serialized) == data


def test_direct_resources_and_missing_resources():
    resources = JobResourceConfiguration({"instanceType": "Singularity.D4_v3"})
    assert str(resources) == "{'instanceType': 'D4_v3'}"
    assert repr(resources) == "{'instanceType': 'D4_v3'}"
    assert resources.as_dict() == {"instanceType": "Singularity.D4_v3"}
    for data in ({}, {"resources": None}, {"resources": {}}):
        job = CommandJob(data)
        assert repr(job) == repr(job.as_dict())


def test_display_from_raw_response_preserves_request_values():
    arm_id = "/subscriptions/sub/resourceGroups/rg/providers/Microsoft.CognitiveServices/accounts/account/computes/gpu"
    raw = {
        "name": "test-job",
        "properties": {
            "jobType": "Command",
            "computeId": arm_id,
            "resources": {"instanceType": "Singularity.ND96r_H100_v5-n1", "instanceCount": 1},
            "command": "python train.py",
            "environmentImageReference": "mcr.microsoft.com/example",
        },
    }
    response = _deserialize(Job, raw)
    assert type(response.properties) is RestCommandJob
    assert "'instanceType': 'ND96r_H100_v5-n1'" in repr(response)
    job = CommandJob._from_rest_object(response)
    assert f"'computeId': '{arm_id}'" in repr(job)
    assert "'instanceType': 'ND96r_H100_v5-n1'" in repr(job)
    assert job.resources.instance_type == "Singularity.ND96r_H100_v5-n1"
    body = json.loads(json.dumps(job, cls=SdkJSONEncoder, exclude_readonly=True))
    assert body["computeId"] == arm_id
    assert "instanceType" not in body["resources"]


def test_direct_job_formats_generated_command_without_changing_type():
    raw = {
        "jobType": "Command",
        "computeId": "Singularity.D4_v3",
        "resources": {"instanceType": "Singularity.ND96r_H100_v5-n1"},
    }
    job = Job({"properties": raw})
    assert type(job.properties) is RestCommandJob
    assert "'computeId': 'D4_v3'" in repr(job)
    assert "'instanceType': 'ND96r_H100_v5-n1'" in repr(job)
    assert job.properties.compute == "Singularity.D4_v3"
    assert job.properties.resources.instance_type == "Singularity.ND96r_H100_v5-n1"


@pytest.mark.parametrize("resource_type", [JobResourceConfiguration, RestJobResourceConfiguration])
def test_display_does_not_mutate_resource_properties(resource_type):
    resources = resource_type({"instanceType": "Singularity.D4_v3", "properties": {}})
    properties = resources.properties
    properties["blob"] = b"abc"
    properties["when"] = datetime.datetime(2025, 1, 1)
    properties["elapsed"] = datetime.timedelta(seconds=5)
    properties["priority"] = JobPriority.HIGH
    job = CommandJob({"resources": resources})

    assert "'instanceType': 'D4_v3'" in repr(job)
    assert resources.properties is properties
    assert properties["blob"] == b"abc"
    assert properties["when"] == datetime.datetime(2025, 1, 1)
    assert properties["elapsed"] == datetime.timedelta(seconds=5)
    assert properties["priority"] is JobPriority.HIGH


def test_job_uses_custom_resource_repr():
    class CustomResources(JobResourceConfiguration):
        def __repr__(self):
            return "<custom resources>"

    job = CommandJob({"resources": CustomResources({"instanceType": "Singularity.D4_v3"})})
    assert "'resources': <custom resources>" in repr(job)


@pytest.mark.parametrize("model_type", [CommandJob, JobResourceConfiguration, RestCommandJob])
def test_recursive_repr(model_type):
    model = model_type({})
    model["extension"] = model
    assert "'extension': ..." in repr(model)


def test_keyword_and_yaml_job_display():
    keyword_job = CommandJob(compute="Singularity.D4_v3", resources=JobResourceConfiguration(instance_count=1))
    yaml_job = load_job(io.StringIO("type: command\ncompute: Singularity.D4_v3\ncommand: echo hello\n"))
    for job in (keyword_job, yaml_job):
        assert "'computeId': 'D4_v3'" in repr(job)
        assert job.compute == "Singularity.D4_v3"


def test_resource_model_keeps_generated_documentation():
    assert JobResourceConfiguration.__doc__ == RestJobResourceConfiguration.__doc__
