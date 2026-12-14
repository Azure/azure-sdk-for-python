# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------

import pytest

from azure.ai.projects.dsl import Input, Output, component, pipeline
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


def test_with_session_chains_steps_and_closes_after_the_last_step():
    @pipeline(**_RUNTIME)
    def training(connection: str):
        with pt.create_session(base_model="m", lora_rank=8, connection=connection) as session:
            pt.forward_backward(data=[{"x": 1}], loss_fn="cross_entropy")
            pt.optim_step(learning_rate=1e-4)
        return {"session_id": session.session_id}

    pipeline_job = training(connection="loom").as_dict()
    jobs = pipeline_job["jobs"]
    assert list(jobs) == ["create_session", "forward_backward", "optim_step", "close_session"]
    assert jobs["forward_backward"]["inputs"]["session_id"]["value"] == "${{parent.jobs.create_session.outputs.session_id}}"
    assert jobs["optim_step"]["inputs"]["session_id"]["value"] == "${{parent.jobs.forward_backward.outputs.session_id}}"
    assert jobs["close_session"]["inputs"]["session_id"]["value"] == "${{parent.jobs.optim_step.outputs.session_id}}"
    for name in ("forward_backward", "optim_step", "close_session"):
        assert jobs[name]["project_connection"] == "${{parent.inputs.connection}}"
    assert jobs["close_session"]["outputs"]["session_id"]["value"] == "${{parent.outputs.session_id}}"


def test_with_session_does_not_close_twice():
    @pipeline(**_RUNTIME)
    def training():
        with pt.create_session(base_model="m", lora_rank=8, connection="loom"):
            pt.save_weights(path="ckpt")
            pt.close_session(display_name="done")

    jobs = training().as_dict()["jobs"]
    assert list(jobs) == ["create_session", "save_weights", "close_session"]
    assert jobs["close_session"]["display_name"] == "done"


def test_step_needs_session_id_outside_with_session():
    @pipeline(**_RUNTIME)
    def training():
        pt.optim_step(learning_rate=1e-4, connection="loom")

    with pytest.raises(TypeError, match="needs session_id"):
        training()


@component
def make_batch(step: int, batch: Output(type="uri_file")):
    del step, batch


@component
def advance(step: int) -> Output(type="integer"):
    return step + 1


@component
def keep_going(step: int) -> Output(type="boolean", is_control=True):
    return step < 3


@pipeline(**_RUNTIME)
def train_round(session_id: str, step: int):
    batch = make_batch(step=step)
    with pt.resume_session(session_id, connection="loom") as round_session:
        pt.forward_backward(data=batch.outputs.batch, loss_fn="cross_entropy")
        pt.optim_step(learning_rate=1e-4)
    nxt = advance(step=step)
    return {
        "session_id": round_session.session_id,
        "step": nxt.outputs.output,
        "keep_going": keep_going(step=nxt.outputs.output).outputs.output,
    }


def test_resume_session_chains_steps_without_closing():
    @pipeline(**_RUNTIME)
    def training(session_id: str):
        with pt.resume_session(session_id, connection="loom") as session:
            pt.optim_step(learning_rate=1e-4)
            pt.save_weights(path="ckpt")
        return {"session_id": session.session_id}

    jobs = training(session_id="existing").as_dict()["jobs"]
    assert list(jobs) == ["optim_step", "save_weights"]
    assert jobs["optim_step"]["inputs"]["session_id"]["value"] == "${{parent.inputs.session_id}}"
    assert jobs["save_weights"]["inputs"]["session_id"]["value"] == "${{parent.jobs.optim_step.outputs.session_id}}"
    assert jobs["save_weights"]["component"]["project_connection"] == "loom"
    assert jobs["save_weights"]["outputs"]["session_id"]["value"] == "${{parent.outputs.session_id}}"


def test_repeat_loops_the_round_and_closes_after_the_loop():
    @pipeline(**_RUNTIME)
    def training():
        with pt.create_session(base_model="m", lora_rank=8, connection="loom") as session:
            session.repeat(train_round, step=0, condition="keep_going", max_iteration_count=100)
            pt.save_weights(path="final")

    jobs = training().as_dict()["jobs"]
    assert list(jobs) == ["create_session", "train_round", "train_round_loop", "save_weights", "close_session"]
    body = jobs["train_round"]
    assert body["type"] == "pipeline"
    assert body["inputs"]["session_id"]["value"] == "${{parent.jobs.create_session.outputs.session_id}}"
    assert body["inputs"]["step"]["value"] == "0"
    assert jobs["train_round_loop"] == {
        "type": "do_while",
        "body": "${{parent.jobs.train_round}}",
        "condition": "keep_going",
        "mapping": {"session_id": ["session_id"], "step": ["step"]},
        "limits": {"max_iteration_count": 100},
    }
    assert jobs["save_weights"]["inputs"]["session_id"]["value"] == "${{parent.jobs.train_round.outputs.session_id}}"
    assert jobs["close_session"]["inputs"]["session_id"]["value"] == "${{parent.jobs.save_weights.outputs.session_id}}"
    inner = body["component"]["jobs"]
    assert "close_session" not in inner
    assert inner["forward_backward"]["inputs"]["session_id"]["value"] == "${{parent.inputs.session_id}}"


def test_data_reference_binds_a_uri_file_input_and_leaves_it_out_of_the_request():
    @pipeline(**_RUNTIME)
    def training(examples: Input(type="uri_file")):
        with pt.create_session(base_model="m", lora_rank=8, connection="loom"):
            batch = make_batch(step=1)
            pt.forward_backward(data=batch.outputs.batch, loss_fn="cross_entropy")
            pt.forward(data=examples, loss_fn="cross_entropy", loss_fn_config={"k": 1})

    jobs = training(examples=Input(type="uri_file", path="azureml://datastores/d/paths/x.json")).as_dict()["jobs"]
    step = jobs["forward_backward"]
    assert step["component"]["inputs"]["data"] == {"type": "uri_file"}
    assert step["inputs"]["data"] == {
        "job_input_type": "literal",
        "value": "${{parent.jobs.make_batch.outputs.batch}}",
    }
    assert step["component"]["request"] == {"forward_backward_input": {"loss_fn": "cross_entropy"}}
    forward = jobs["forward"]
    assert forward["inputs"]["data"]["value"] == "${{parent.inputs.examples}}"
    assert forward["component"]["request"] == {"forward_input": {"loss_fn": "cross_entropy", "loss_fn_config": {"k": 1}}}


def test_data_reference_must_be_a_uri_file():
    @pipeline(**_RUNTIME)
    def training(name: str):
        pt.forward(session_id="s", connection="loom", data=name, loss_fn="cross_entropy")

    with pytest.raises(ValueError, match="uri_file input"):
        training(name="x")


def test_repeat_rejects_invalid_bodies_and_conditions():
    @pipeline(**_RUNTIME)
    def no_session(step: int):
        return {"step": advance(step=step).outputs.output}

    @pipeline(**_RUNTIME)
    def no_session_output(session_id: str, step: int):
        return {"step": advance(step=step).outputs.output}

    cases = [
        (no_session, {}, "needs a 'session_id' input"),
        (no_session_output, {}, "return a 'session_id' output"),
        (train_round, {"condition": "missing"}, "no output named 'missing'"),
        (train_round, {"condition": "step"}, "boolean control output"),
    ]
    for body, options, message in cases:

        @pipeline(**_RUNTIME)
        def training():
            with pt.create_session(base_model="m", lora_rank=8, connection="loom") as session:
                session.repeat(body, step=0, max_iteration_count=3, **options)  # pylint: disable=cell-var-from-loop

        with pytest.raises(ValueError, match=message):
            training()


def test_repeat_needs_an_open_session():
    @pipeline(**_RUNTIME)
    def training():
        session = pt.create_session(base_model="m", lora_rank=8, connection="loom")
        session.repeat(train_round, step=0, max_iteration_count=3)

    with pytest.raises(RuntimeError, match="inside the session's with block"):
        training()


@component
def read_loss(response: Input(type="uri_file")) -> Output(type="number"):
    del response
    return 0.0


def test_step_result_is_declared_only_when_referenced():
    @pipeline(**_RUNTIME)
    def training():
        with pt.create_session(base_model="m", lora_rank=8, connection="loom"):
            step = pt.forward_backward(data=[{"x": 1}], loss_fn="cross_entropy")
            read_loss(response=step.outputs.result)
            pt.optim_step(learning_rate=1e-4)

    jobs = training().as_dict()["jobs"]
    step = jobs["forward_backward"]
    assert step["component"]["outputs"]["result"] == {"type": "uri_file"}
    assert step["outputs"]["result"] == {"job_output_type": "uri_file", "mode": "ReadWriteMount"}
    assert jobs["read_loss"]["inputs"]["response"]["value"] == "${{parent.jobs.forward_backward.outputs.result}}"
    assert "result" not in jobs["optim_step"]["component"]["outputs"]
    assert jobs["optim_step"]["outputs"] == {}
