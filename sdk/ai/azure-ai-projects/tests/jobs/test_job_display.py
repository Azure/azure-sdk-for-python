# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
import json

import pytest
from azure.ai.projects.models import CommandJob, JobResourceConfiguration
from azure.ai.projects.models._models import CommandJob as RestCommandJob, Job
from azure.ai.projects._utils.model_base import SdkJSONEncoder


@pytest.mark.parametrize(
    "sku,label",
    [
        ("Singularity.D4_v3", "D4_v3"),
        ("Singularity.ND96r_H100_v5-n1", "ND96r_H100_v5-n1"),
        ("singularity.nd12_h100_v5-n1", "nd12_h100_v5-n1"),
        ("Standard_D4s_v5", "Standard_D4s_v5"),
        ("Singularity.custom-cluster", "Singularity.custom-cluster"),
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
    assert f"'instanceType': {label!r}" in str(job.resources)
    assert job.compute == sku
    assert job.resources.instance_type == sku
    assert job.as_dict() == data
    assert json.dumps(job, cls=SdkJSONEncoder) == serialized
    assert json.loads(serialized) == data


def test_direct_resources_and_missing_resources():
    resources = JobResourceConfiguration({"instanceType": "Singularity.D4_v3"})
    assert str(resources) == "{'instanceType': 'D4_v3'}"
    assert resources.as_dict() == {"instanceType": "Singularity.D4_v3"}
    for data in ({}, {"resources": None}, {"resources": {}}):
        job = CommandJob(data)
        assert repr(job) == repr(job.as_dict())
