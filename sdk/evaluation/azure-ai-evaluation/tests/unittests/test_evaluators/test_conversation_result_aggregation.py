import itertools

import pytest

from azure.ai.evaluation import CoherenceEvaluator
from azure.ai.evaluation._evaluators._common._base_eval import EvaluatorBase


class _PerTurnScoreEvaluator(EvaluatorBase):
    """Returns one fixed score per turn; pass/fail is derived from the threshold by EvaluatorBase."""

    def __init__(self, scores, threshold=3, higher_is_better=True, results=None):
        super().__init__(threshold=threshold, _higher_is_better=higher_is_better)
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
