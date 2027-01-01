# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------

import json
from copy import deepcopy

import pytest

from azure.ai.evaluation import FluencyEvaluator, RetrievalEvaluator, SimilarityEvaluator, evaluate

pytestmark = pytest.mark.unittest

MODEL_CONFIG = {
    "azure_endpoint": "https://example.invalid",
    "azure_deployment": "gpt",
    "api_key": "fake-key",
}


def _ref(path):
    return "$" + "{" + path + "}"


def _conversation(content="conversation answer"):
    return {
        "messages": [
            {"role": "user", "content": "question"},
            {"role": "assistant", "content": content},
        ]
    }


def _fluency(seen):
    evaluator = FluencyEvaluator(dict(MODEL_CONFIG))

    async def do_eval(eval_input):
        seen.append(eval_input["response"])
        return {"fluency_score": 5}

    evaluator._do_eval = do_eval  # pylint: disable=protected-access
    return evaluator


def _target(query):  # pylint: disable=unused-argument
    return {"response": "individual answer", "conversation": _conversation()}


def _write(tmp_path, rows):
    path = tmp_path / "data.jsonl"
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return str(path)


@pytest.mark.parametrize("use_target", [True, False])
@pytest.mark.parametrize("config_name", ["conv", "default"])
def test_explicit_mapping_selects_conversation_or_individual_inputs(  # pylint: disable=too-many-locals
    tmp_path, use_target, config_name
):
    row = {"query": "question"}
    if not use_target:
        row.update(_target("question"))
    data = _write(tmp_path, [row])
    prefix = "target." if use_target else "data."

    conv_seen, individual_seen, custom_seen = [], [], []
    conversation_evaluator = _fluency(conv_seen)
    individual_evaluator = _fluency(individual_seen)

    def custom(conversation=None, response=None, **kwargs):  # pylint: disable=unused-argument
        custom_seen.append((conversation, response))
        return {"custom_score": 1}

    conversation_mapping = {"conversation": _ref(prefix + "conversation")}
    individual_mapping = {"response": _ref(prefix + "response")}
    config = {
        config_name: {"column_mapping": conversation_mapping},
        "individual": {"column_mapping": individual_mapping},
    }
    snapshot = deepcopy(config)

    result = evaluate(
        data=data,
        target=_target if use_target else None,
        evaluators={
            "conv": conversation_evaluator,
            "individual": individual_evaluator,
            "custom": custom,
        },
        evaluator_config=config,
    )

    assert conv_seen == ["conversation answer"]
    assert individual_seen == ["individual answer"]
    assert result["metrics"]["conv.fluency_score"] == 5
    assert result["metrics"]["individual.fluency_score"] == 5
    assert len(custom_seen) == 1
    assert custom_seen[0] == (_conversation(), "individual answer")
    assert result["rows"][0]["outputs.response" if use_target else "inputs.response"] == "individual answer"
    assert config == snapshot

    # The evaluator instances themselves are unchanged and still reject ambiguous direct calls.
    with pytest.raises(Exception, match="Cannot provide both"):
        conversation_evaluator(response="individual answer", conversation=_conversation())


@pytest.mark.parametrize(
    "config_keys",
    [
        None,
        ["conversation", "response"],
    ],
)
def test_ambiguous_input_still_fails(tmp_path, config_keys):
    data = _write(tmp_path, [{"query": "question"}])
    seen = []
    config = None
    if config_keys:
        config = {"f": {"column_mapping": {key: _ref("target." + key) for key in config_keys}}}
    result = evaluate(
        data=data,
        target=_target,
        evaluators={"f": _fluency(seen)},
        evaluator_config=config,
    )
    assert not seen
    assert "f.fluency_score" not in result["metrics"]


@pytest.mark.parametrize(
    "mapped, expected",
    [
        ("conversation", ["conversation answer", "individual only", "conversation only"]),
        ("response", ["individual answer", "individual only", "conversation only"]),
    ],
)
def test_rows_without_conflicting_inputs_keep_previous_behavior(tmp_path, mapped, expected):
    data = _write(tmp_path, [{"query": "both"}, {"query": "individual"}, {"query": "conversation"}])

    def target(query):
        if query == "individual":
            return {"response": "individual only", "conversation": None}
        if query == "conversation":
            return {"response": None, "conversation": _conversation("conversation only")}
        return _target(query)

    seen = []
    evaluate(
        data=data,
        target=target,
        evaluators={"f": _fluency(seen)},
        evaluator_config={"default": {"column_mapping": {mapped: _ref("target." + mapped)}}},
    )
    assert sorted(seen) == sorted(expected)


def test_individual_mapping_drops_automatically_added_messages(tmp_path):
    data = _write(
        tmp_path,
        [{"response": "individual answer", "messages": _conversation()["messages"]}],
    )
    seen = []
    # The default mapping also passes the unmapped messages column.
    evaluate(
        data=data,
        evaluators={"f": _fluency(seen)},
        evaluator_config={"default": {"column_mapping": {"response": _ref("data.response")}}},
    )
    assert seen == ["individual answer"]


@pytest.mark.parametrize("mapped", ["messages", "conversation"])
@pytest.mark.parametrize("evaluator_name", ["FluencyEvaluator", "SimilarityEvaluator"])
def test_conversation_mapping_for_messages_and_similarity(tmp_path, mapped, evaluator_name):
    row = {"response": "individual answer", "query": "individual question"}
    if mapped == "messages":
        row["messages"] = _conversation()["messages"]
    else:
        row["conversation"] = _conversation()
    data = _write(tmp_path, [row])
    evaluator = {
        "FluencyEvaluator": FluencyEvaluator,
        "RetrievalEvaluator": RetrievalEvaluator,
        "SimilarityEvaluator": SimilarityEvaluator,
    }[evaluator_name](dict(MODEL_CONFIG))
    seen = []

    async def do_eval(eval_input):
        seen.append(dict(eval_input))
        return {"score": 5}

    evaluator._do_eval = do_eval  # pylint: disable=protected-access
    evaluate(
        data=data,
        evaluators={"e": evaluator},
        evaluator_config={"default": {"column_mapping": {mapped: _ref("data." + mapped)}}},
    )
    assert len(seen) == 1
    assert seen[0]["response"] == "conversation answer"


@pytest.mark.parametrize(
    "evaluator_name, adjunct, value",
    [
        ("RetrievalEvaluator", "context", "retrieved context"),
        ("SimilarityEvaluator", "ground_truth", "expected answer"),
    ],
)
def test_messages_keep_adjunct_fields(tmp_path, evaluator_name, adjunct, value):
    data = _write(tmp_path, [{"messages": _conversation()["messages"], adjunct: value}])
    evaluator = {
        "FluencyEvaluator": FluencyEvaluator,
        "RetrievalEvaluator": RetrievalEvaluator,
        "SimilarityEvaluator": SimilarityEvaluator,
    }[evaluator_name](dict(MODEL_CONFIG))
    seen = []

    async def do_eval(eval_input):
        seen.append(dict(eval_input))
        return {"score": 5}

    evaluator._do_eval = do_eval  # pylint: disable=protected-access
    evaluate(
        data=data,
        evaluators={"e": evaluator},
        evaluator_config={"default": {"column_mapping": {adjunct: _ref("data." + adjunct)}}},
    )
    assert len(seen) == 1
    assert value in str(seen[0].get(adjunct))
