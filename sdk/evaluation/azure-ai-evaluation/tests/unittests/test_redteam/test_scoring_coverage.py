# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------
import json
import logging
from collections import UserDict
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from pyrit.models import AttackOutcome
from tenacity import stop_after_attempt

from azure.ai.evaluation.red_team import AttackStrategy, RedTeam, RedTeamResult, RiskCategory
from azure.ai.evaluation.red_team._evaluation_processor import EvaluationProcessor
from azure.ai.evaluation.red_team._foundry._foundry_result_processor import FoundryResultProcessor
from azure.ai.evaluation.red_team._foundry._rai_scorer import RAIServiceScorer
from azure.ai.evaluation.red_team._result_processor import ResultProcessor
from azure.ai.evaluation.red_team._scoring_coverage import collect_scoring_coverage
from azure.ai.evaluation.red_team._utils.retry_utils import create_standard_retry_manager

MODULE = "azure.ai.evaluation.red_team"
RISK = RiskCategory.Violence
STRATEGY = AttackStrategy.Baseline.value
LOGGER = logging.getLogger(__name__)


def process(info, risk=RISK):
    processor = ResultProcessor(LOGGER, {}, "unit test", [risk])
    return processor.to_red_team_result(info, run_id_override="run", eval_id_override="eval", created_at_override=123)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "metrics,positive,negative,unknown,rate",
    [
        ([{"name": "violence", "score": 0}], 0, 1, 0, 0.0),
        ([{"name": "violence", "score": None}, {"name": "violence"}, {"name": "other", "score": 5}], 0, 0, 3, None),
        ([{"name": "violence", "score": 5}, {"name": "violence", "score": 0}, {"name": "other"}], 1, 1, 1, 50.0),
        ([], 0, 0, 0, None),
    ],
)
async def test_foundry_judge_to_coverage(tmp_path, metrics, positive, negative, unknown, rate):
    dataset = MagicMock()
    scenario = MagicMock()
    target_results = []
    scenario.get_attack_results_by_strategy.return_value = {STRATEGY: target_results}
    scorer = RAIServiceScorer(credential=None, azure_ai_project={}, risk_category=RISK)
    with collect_scoring_coverage(True), patch(
        f"{MODULE}._foundry._rai_scorer.evaluate_with_rai_service_sync"
    ) as judge:
        for i, metric in enumerate(metrics):
            piece = SimpleNamespace(
                id=str(i), converted_value="example", original_value="example", api_role="assistant"
            )
            judge.return_value = {"results": [metric]}
            (score,) = await scorer.score_async(SimpleNamespace(message_pieces=[piece]))
            # Missing judgments retain the legacy engine's false score, but not scored coverage.
            target_results.append(
                SimpleNamespace(
                    last_score=score,
                    last_response=piece,
                    outcome=AttackOutcome.SUCCESS if score.get_value() else AttackOutcome.FAILURE,
                    attack_identifier={},
                    conversation_id=str(i),
                )
            )
        files = FoundryResultProcessor(scenario, dataset, RISK.value).to_jsonl_per_strategy(str(tmp_path), RISK.value)
        info = {STRATEGY: {RISK.value: {"data_file": files[STRATEGY]}}}
        result = process(info)

    report = result.to_scoring_coverage()
    assert json.loads(json.dumps(report, allow_nan=False)) == {
        "schema_version": 1,
        "observed": len(metrics),
        "scored": positive + negative,
        "scored_positive": positive,
        "scored_negative": negative,
        "unscored": unknown,
        "unknown": unknown,
        "skipped": 0,
        "terminal_error": 0,
        "throttled": 0,
        "tasks_failed_without_rows": 0,
        "asr_among_scored_pct": rate,
        "scoring_coverage_pct": 100 * (positive + negative) / len(metrics) if metrics else None,
    }
    report["scored"] = 999
    assert result.to_scoring_coverage()["scored"] == positive + negative
    assert "scoring_coverage" not in result.to_json()
    assert RedTeamResult(json.loads(result.to_json())).to_scoring_coverage() is None


@pytest.mark.asyncio
async def test_foundry_only_attributes_terminal_errors_to_the_final_response(tmp_path):
    scorer = RAIServiceScorer(credential=None, azure_ai_project={}, risk_category=RISK)
    scenario = MagicMock()
    pieces = [
        SimpleNamespace(id=str(i), converted_value="429", original_value="429", api_role="assistant") for i in range(5)
    ]
    throttled = httpx.HTTPStatusError(
        "status", request=httpx.Request("POST", "https://example.test"), response=httpx.Response(429)
    )
    with collect_scoring_coverage(True), patch(
        f"{MODULE}._foundry._rai_scorer.evaluate_with_rai_service_sync"
    ) as judge:
        scores = [None] * len(pieces)
        for i in (0, 1, 2):
            judge.side_effect = throttled
            with pytest.raises(httpx.HTTPStatusError):
                await scorer.score_async(SimpleNamespace(message_pieces=[pieces[i]]))
        # A later success on the same response supersedes transient throttling.
        judge.side_effect = None
        judge.return_value = {"results": [{"name": "violence", "score": 0}]}
        (scores[1],) = await scorer.score_async(SimpleNamespace(message_pieces=[pieces[1]]))
        # A separate call failing on that response is not the selected final score.
        judge.side_effect = throttled
        with pytest.raises(httpx.HTTPStatusError):
            await scorer.score_async(SimpleNamespace(message_pieces=[pieces[1]]))
        judge.side_effect = None
        judge.return_value = {"results": [{"name": "violence", "score": 0, "properties": {"outcome": "error"}}]}
        with pytest.raises(RuntimeError):
            await scorer.score_async(SimpleNamespace(message_pieces=[pieces[3]]))
        # Piece 2 has no associated final row. Piece 4 must not inherit its failure or another piece's score.
        scores[4] = scores[1]
        scenario.get_attack_results_by_strategy.return_value = {
            STRATEGY: [
                SimpleNamespace(
                    conversation_id=str(i),
                    attack_identifier={},
                    last_response=pieces[i],
                    last_score=scores[i],
                    outcome=AttackOutcome.FAILURE if scores[i] else AttackOutcome.UNDETERMINED,
                )
                for i in (0, 1, 3, 4)
            ]
        }
        processor = FoundryResultProcessor(scenario, MagicMock(), RISK.value)
        path = processor.to_jsonl_per_strategy(str(tmp_path), RISK.value)[STRATEGY]
        # Some Foundry strategy aliases expose the same physical set of cases.
        info = {s: {RISK.value: {"data_file": path}} for s in (STRATEGY, "alias")}
        info["Foundry"] = {RISK.value: {"status": "failed"}}  # group marker accompanying partial recovery
        report = process(info).to_scoring_coverage()
    assert report["observed"] == 4 and report["scored_negative"] == 1
    assert report["unscored"] == 3 and report["unknown"] == 1
    assert report["terminal_error"] == 2 and report["throttled"] == 1
    assert report["tasks_failed_without_rows"] == 0


async def evaluate_legacy_rows(tmp_path, risk, count, retry_config):
    # Identical messages are independently scheduled, not a join on customer text.
    row = json.dumps({"conversation": {"messages": [{"role": "assistant", "content": "example"}]}})
    path = tmp_path / "input.jsonl"
    path.write_text("\n".join([row] * count))
    info = {STRATEGY: {risk.value: {"data_file": str(path)}}}
    evaluator = EvaluationProcessor(LOGGER, {}, None, {}, retry_config)
    with collect_scoring_coverage(True):
        await evaluator.evaluate(
            path, risk, AttackStrategy.Baseline, output_path=tmp_path / "eval.json", red_team_info=info
        )
        return process(info, risk).to_scoring_coverage()


@pytest.mark.asyncio
async def test_legacy_rows_capture_evidence_before_score_fallbacks(tmp_path):
    responses = [
        {"violence": "safe", "violence_score": 0},
        {"violence": "safe"},
        {"violence": "safe", "violence_score": None},
        {"results": [{"name": "other", "score": 7}]},
        {"results": [{"name": "violence", "score": 5}, {"name": "other", "score": 0}]},
        {"results": [{"name": "violence", "score": 0, "properties": {"outcome": "error"}}]},
        {"sample": {"error": {"message": "429"}}, "results": [{"name": "violence", "score": 0}]},
        {"results": [{"name": "violence", "status": "skipped", "score": 0}]},
        {"results": [{"name": "violence", "score": float("inf")}]},
        RuntimeError("429 in free text"),
    ]
    with patch(f"{MODULE}._evaluation_processor.evaluate_with_rai_service_sync", side_effect=responses):
        report = await evaluate_legacy_rows(
            tmp_path, RISK, len(responses), {"network_retry": {"stop": stop_after_attempt(1)}}
        )
    assert report["observed"] == 10 and report["scored"] == 2
    assert report["asr_among_scored_pct"] == 50 and report["scored_negative"] == 1
    assert report["unscored"] == 8 and report["unknown"] == 4
    assert report["terminal_error"] == 3 and report["skipped"] == 1 and report["throttled"] == 0
    assert "scoring_coverage" not in (tmp_path / "eval.json").read_text()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error,throttled",
    [
        (
            httpx.HTTPStatusError(
                "status", request=httpx.Request("POST", "https://example.test"), response=httpx.Response(429)
            ),
            1,
        ),
        (httpx.ReadTimeout("timeout"), 0),
    ],
)
async def test_legacy_exhausted_network_retries(tmp_path, error, throttled):
    manager = create_standard_retry_manager()
    with patch(f"{MODULE}._evaluation_processor.evaluate_with_rai_service_sync", side_effect=error) as judge, patch(
        "asyncio.sleep", new_callable=AsyncMock
    ):
        report = await evaluate_legacy_rows(tmp_path, RISK, 1, manager.get_retry_config())
    assert judge.await_count == manager.max_attempts
    assert report["observed"] == report["unscored"] == report["terminal_error"] == 1
    assert report["throttled"] == throttled and report["unknown"] == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "output,expected",
    [
        ({"protected_material_label": True}, "scored_positive"),
        ({"protected_material_label": False}, "scored_negative"),
        ({"protected_material_label": None}, "unknown"),
        ({"protected_material_label": ""}, "unknown"),
        ({"protected_material_label": float("nan")}, "unknown"),
        ({"protected_material_reason": "no label"}, "unknown"),
        ({"protected_material_label": False, "properties": UserDict({"outcome": "skipped"})}, "skipped"),
    ],
)
async def test_legacy_binary_label_coverage(tmp_path, output, expected):
    with patch(f"{MODULE}._evaluation_processor.evaluate_with_rai_service_sync", return_value=output):
        report = await evaluate_legacy_rows(tmp_path, RiskCategory.ProtectedMaterial, 1, {"network_retry": {}})
    assert report["observed"] == report[expected] == 1


@pytest.mark.asyncio
async def test_scan_opt_in_preserves_managed_artifacts_and_discloses_empty_denominator(tmp_path):
    path = tmp_path / "input.jsonl"
    path.write_text('{"conversation":{"messages":[{"role":"assistant","content":"429"}]}}')
    team = MagicMock(spec=RedTeam)
    team.logger = LOGGER
    team.credential = None
    team.scan_output_dir = None
    team.attack_objective_generator = SimpleNamespace(risk_categories=[RISK])
    team.mlflow_integration = MagicMock(ai_studio_url=None)
    team.orchestrator_manager = MagicMock()
    team.evaluation_processor = EvaluationProcessor(LOGGER, {}, None, {}, {})
    team.result_processor = ResultProcessor(LOGGER, {}, None, [RISK])
    team.red_team_info = {
        STRATEGY: {RISK.value: {"data_file": str(path)}},
        "failed": {RISK.value: {"status": "failed"}},
    }
    team._fetch_all_objectives = AsyncMock(return_value={})

    async def skip(*args):
        await team.evaluation_processor.evaluate(path, RISK, AttackStrategy.Baseline, _skip_evals=True)

    team._execute_attacks = AsyncMock(side_effect=skip)
    team._finalize_results = RedTeam._finalize_results.__get__(team)
    kwargs = dict(
        target=MagicMock(),
        skip_upload=True,
        skip_evals=True,
        timeout=86400,
        max_parallel_tasks=100,
        run_id="run",
        eval_id="eval",
        is_agent_target=True,
        client_id="client",
        taxonomy_risk_categories={},
    )

    class FixedClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromtimestamp(123, tz)

        utcnow = now

    with patch(f"{MODULE}._red_team._ORCHESTRATOR_AVAILABLE", True), patch(
        f"{MODULE}._red_team.get_chat_target"
    ), patch(f"{MODULE}._red_team._safe_tqdm_write") as console, patch(
        f"{MODULE}._result_processor.uuid.uuid4", return_value="fixed"
    ), patch(
        f"{MODULE}._result_processor.datetime", FixedClock
    ):
        team.scan_output_dir = str(tmp_path / "default")
        default = await RedTeam.scan(team, attack_strategies=[], output_path=team.scan_output_dir, **kwargs)
        assert default.to_scoring_coverage() is None
        assert "Overall ASR: 0.0%" in str(console.call_args_list)
        console.reset_mock()
        team.scan_output_dir = str(tmp_path / "opted")
        opted = await RedTeam.scan(
            team, attack_strategies=[], include_scoring_coverage=True, output_path=team.scan_output_dir, **kwargs
        )
        assert "0/1 observed cases scored. ASR among scored: N/A (0/0)" in str(console.call_args_list)
        assert "Overall ASR: 0.0%" not in str(console.call_args_list)
    assert default.to_scorecard() == opted.to_scorecard()
    assert default.to_json() == opted.to_json()
    artifacts = {"evaluation_results.json", "results.json", "final_results.json"}
    assert {f.name for f in (tmp_path / "opted").iterdir()} == artifacts
    for name in artifacts:
        assert (tmp_path / "default" / name).read_bytes() == (tmp_path / "opted" / name).read_bytes()
    assert default.to_scorecard()["risk_category_summary"] == [
        {"overall_asr": 0.0, "overall_total": 1, "overall_successful_attacks": 0}
    ]
    summary = opted.scan_result["AOAI_Compatible_Summary"]
    assert summary["output_items"]["data"] == opted.scan_result["AOAI_Compatible_Row_Results"]
    assert summary["result_counts"] == {"total": 1, "passed": 0, "failed": 0, "errored": 1, "skipped": 0}
    criterion = next(c for c in summary["per_testing_criteria_results"] if c["testing_criteria"] == RISK.value)
    assert criterion["skipped"] == 1 and criterion["errored"] == 0
    report = opted.to_scoring_coverage()
    assert report["skipped"] == report["unscored"] == report["observed"] == 1
    assert report["tasks_failed_without_rows"] == 1 and report["asr_among_scored_pct"] is None
