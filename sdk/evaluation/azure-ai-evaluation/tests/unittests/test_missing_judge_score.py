# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------
import math
from unittest.mock import MagicMock

import pytest

from azure.ai.evaluation._evaluators._task_adherence import TaskAdherenceEvaluator
from azure.ai.evaluation._evaluators._task_completion import _TaskCompletionEvaluator
from azure.ai.evaluation._evaluators._tool_output_utilization import _ToolOutputUtilizationEvaluator


async def _wrapped_reply_flow(timeout, **kwargs):
    # Some judge models wrap the whole reply in one more object, so there is
    # no top-level score even though the judge passed the answer.
    return {"llm_output": {"final": {"reason": "It answered the question.", "score": 1, "status": "completed"}}}


@pytest.mark.unittest
@pytest.mark.parametrize(
    "evaluator_cls,result_key",
    [
        (_TaskCompletionEvaluator, "task_completion"),
        (TaskAdherenceEvaluator, "task_adherence"),
        (_ToolOutputUtilizationEvaluator, "tool_output_utilization"),
    ],
)
def test_wrapped_judge_reply_without_top_level_score_is_unknown(mock_model_config, evaluator_cls, result_key):
    evaluator = evaluator_cls(model_config=mock_model_config)
    evaluator._flow = MagicMock(side_effect=_wrapped_reply_flow)

    tool_definitions = [
        {
            "name": "fetch_weather",
            "type": "function",
            "description": "Fetches the weather for a location.",
            "parameters": {"type": "object", "properties": {"location": {"type": "string"}}},
        }
    ]
    result = evaluator(
        query="Which grid operator covers Texas?", response="ERCOT.", tool_definitions=tool_definitions
    )

    assert math.isnan(result[result_key])
    assert result[f"{result_key}_result"] == "unknown"
    assert result[f"{result_key}_passed"] is False
