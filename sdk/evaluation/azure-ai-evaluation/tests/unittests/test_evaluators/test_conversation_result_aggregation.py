import itertools

import pytest

from azure.ai.evaluation import CoherenceEvaluator
from azure.ai.evaluation._constants import _AggregationType
from azure.ai.evaluation._evaluators._common import ModelEvaluatorBase
from azure.ai.evaluation._evaluators._common._base_eval import EvaluatorBase
from azure.ai.evaluation._evaluators._common._decision_strategy import BinaryScoring


class _PerTurnScoreEvaluator(EvaluatorBase):
    """Returns one fixed score per turn; pass/fail is derived from the threshold by EvaluatorBase."""

    def __init__(self, scores, threshold=3, higher_is_better=True, results=None, aggregation=_AggregationType.MEAN):
        super().__init__(
            threshold=threshold, _higher_is_better=higher_is_better, conversation_aggregation_type=aggregation
        )
        self._scores = scores
        self._results = results

    def _convert_kwargs_to_eval_input(self, **kwargs):
        return [{"turn": i} for i in range(len(self._scores))]

    async def _do_eval(self, eval_input):
        turn = eval_input["turn"]
        score = float(self._scores[turn])
        result = {"fake": score, "fake_score": score}
        if self._results is not None:
            result["fake_result"] = self._results[turn]
            result["fake_threshold"] = self._threshold
        return result

    def __call__(self, **kwargs):
        return super().__call__(**kwargs)


class _BinaryDecisionEvaluator(ModelEvaluatorBase):
    """Per-turn results as a binary Decision evaluator reports them: pass only at a score of 1."""

    _supports_decision_models = True
    _binary_decision = True

    def __init__(self, scores, threshold):
        super().__init__(
            result_key="task_completion",
            model_config={
                "type": "decision",
                "azure_endpoint": "https://example.services.ai.azure.com",
                "azure_deployment": "Decision-1",
                "api_key": "offline-key",
            },
            threshold=threshold,
            _higher_is_better=True,
        )
        self._scores = iter(scores)

    def _derive_singleton_inputs(self):
        return [["query", "response"]]

    async def _do_eval(self, eval_input):
        score = float(next(self._scores))
        passed = BinaryScoring(0.75).passes(score, self._threshold)
        return {
            "task_completion": score,
            "task_completion_score": score,
            "task_completion_result": "pass" if passed else "fail",
            "task_completion_threshold": self._threshold,
        }


def _conversation(turns):
    messages = []
    for i in range(turns):
        messages.append({"role": "user", "content": f"q{i}"})
        messages.append({"role": "assistant", "content": f"a{i}"})
    return {"messages": messages}


@pytest.mark.unittest
class TestConversationResultAggregation:
    def test_result_follows_mean_score_not_last_turn(self):
        result = _PerTurnScoreEvaluator([5, 5, 5, 1])(query="q")

        assert result["fake_score"] == 4.0
        assert result["evaluation_per_turn"]["fake_result"] == ["pass", "pass", "pass", "fail"]
        assert result["fake_result"] == "pass"

    def test_passing_last_turn_does_not_hide_failing_mean(self):
        result = _PerTurnScoreEvaluator([1, 1, 1, 5])(query="q")

        assert result["fake_score"] == 2.0
        assert result["fake_result"] == "fail"

    def test_lower_is_better(self):
        result = _PerTurnScoreEvaluator([1, 1, 1, 5], higher_is_better=False)(query="q")

        assert result["evaluation_per_turn"]["fake_result"] == ["pass", "pass", "pass", "fail"]
        assert result["fake_score"] == 2.0
        assert result["fake_result"] == "pass"

    def test_result_not_derived_from_score_is_left_as_promoted(self):
        # Per-turn results that do not follow from score vs threshold (e.g. a separate cutoff)
        # keep the existing last-turn promotion.
        results = ["fail", "fail", "fail", "pass"]
        result = _PerTurnScoreEvaluator([5, 5, 5, 5], results=results)(query="q")

        assert result["fake_result"] == "pass"

    def test_non_string_result_is_left_as_promoted(self):
        # A custom evaluator may report a structured result; it is promoted unchanged, not hashed.
        results = [["fail"], ["pass"]]
        result = _PerTurnScoreEvaluator([5, 5], results=results)(query="q")

        assert result["fake_result"] == ["pass"]

    def test_summed_score_is_compared_with_summed_threshold(self):
        result = _PerTurnScoreEvaluator([2, 2], aggregation=_AggregationType.SUM)(query="q")

        assert result["evaluation_per_turn"]["fake_result"] == ["fail", "fail"]
        assert result["fake_score"] == 4.0
        assert result["fake_threshold"] == 6
        assert result["fake_result"] == "fail"

    def test_binary_decision_result_is_left_as_promoted(self):
        # Binary Decision scoring passes only at a score of 1, so a mean of 0.5 at threshold 0.5
        # must not be turned into a pass.
        result = _BinaryDecisionEvaluator([1, 0], threshold=0.5)(conversation=_conversation(2))

        assert result["evaluation_per_turn"]["task_completion_result"] == ["pass", "fail"]
        assert result["task_completion_score"] == 0.5
        assert result["task_completion_result"] == "fail"

    def test_coherence_conversation_result_matches_reported_score(self, monkeypatch):
        evaluator = CoherenceEvaluator(
            {
                "azure_endpoint": "https://example.invalid",
                "api_key": "key",
                "azure_deployment": "deployment",
                "api_version": "2024-02-01",
            },
            threshold=3,
        )
        judge_scores = itertools.cycle([5, 5, 5, 1])

        async def fake_model_runner(timeout=None, **kwargs):
            return {"llm_output": {"score": next(judge_scores), "reason": "r"}}

        monkeypatch.setattr(
            type(evaluator), "_prompty_model_runner", property(lambda self: fake_model_runner), raising=False
        )

        result = evaluator(conversation=_conversation(4))

        assert result["evaluation_per_turn"]["coherence_score"] == [5.0, 5.0, 5.0, 1.0]
        assert result["coherence_score"] == 4.0
        assert result["coherence_threshold"] == 3
        assert result["coherence_result"] == "pass"
