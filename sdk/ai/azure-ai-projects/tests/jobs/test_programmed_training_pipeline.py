# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------

import pytest

from azure.ai.projects.dsl import pipeline
from azure.ai.projects.dsl import programmed_training as pt

_RUNTIME = {
    "default_compute": "/subscriptions/test/resourceGroups/test/providers/Microsoft.MachineLearningServices/virtualClusters/vc",
    "user_assigned_identity_id": "/subscriptions/test/identities/pt",
}


def test_create_session_and_follow_up_steps_share_the_session():
    @pipeline(**_RUNTIME)
    def training(connection: str):
        session = pt.create_session(
            base_model="Qwen/Qwen3.8-27B", lora_rank=16, connection=connection, training_type="GlobalStandard"
        )
        step = pt.optim_step(session_id=session.outputs.session_id, learning_rate=1e-5, connection="loom")
        pt.close_session(session_id=step.outputs.session_id, connection="loom")
        return {"session_id": session.outputs.session_id}

    jobs = training(connection="loom").as_dict()["jobs"]

    create = jobs["create_session"]
    assert create["type"] == "programmed_training"
    assert create["project_connection"] == "${{parent.inputs.connection}}"
    assert create["component"]["name"] == "create_session"
    assert create["component"]["operation"] == "create_session"
    assert create["component"]["api_version"] == "v1"
    assert create["component"]["request"] == {
        "type": "training",
        "base_model": "Qwen/Qwen3.8-27B",
        "lora_config": {"rank": 16},
        "training_type": "GlobalStandard",
    }
    assert create["outputs"]["session_id"] == {"job_output_type": "literal", "value": "${{parent.outputs.session_id}}"}

    optim = jobs["optim_step"]
    assert "session_id" not in optim
    assert optim["component"]["inputs"] == {"session_id": {"type": "string", "optional": True}}
    assert optim["inputs"]["session_id"] == {
        "job_input_type": "literal",
        "value": "${{parent.jobs.create_session.outputs.session_id}}",
    }
    assert "inputs" not in create["component"]
    assert optim["component"]["project_connection"] == "loom"
    assert optim["component"]["request"]["adam_params"]["learning_rate"] == 1e-5

    close = jobs["close_session"]
    assert close["inputs"]["session_id"]["value"] == "${{parent.jobs.optim_step.outputs.session_id}}"
    assert "request" not in close["component"]


def test_save_weights_for_sampler_needs_exactly_one_target():
    @pipeline(**_RUNTIME)
    def both():
        pt.save_weights_for_sampler(session_id="s", seq_id=1, path="ckpt", sampling_session_seq_id=2, connection="c")

    with pytest.raises(ValueError, match="exactly one"):
        both()


def test_step_outside_pipeline_raises():
    with pytest.raises(RuntimeError, match="inside a @pipeline"):
        pt.close_session(session_id="s", connection="c")
