# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

import logging
import math
import os
import re
import reprlib
from typing import Any, Dict, List, Optional, Tuple, Union

from typing_extensions import overload, override

from azure.ai.evaluation._common._experimental import experimental
from azure.ai.evaluation._common.utils import _drop_mcp_approval_messages, _log_safe_summary, _stringify_tool_result
from azure.ai.evaluation._evaluators._common import PromptyEvaluatorBase
from azure.ai.evaluation._evaluators._common._decision_rubric import rubric_strategy, with_probability_threshold
from azure.ai.evaluation._evaluators._common._prompty_strategy import (
    NO_VALID_SCORE,
    judge_output_diagnostic,
    log_judge_output_diagnostic,
)
from azure.ai.evaluation._evaluators._common._validators import ToolDefinitionsValidator, ValidatorInterface
from azure.ai.evaluation._exceptions import ErrorBlame, ErrorCategory, ErrorTarget, EvaluationException

logger = logging.getLogger(__name__)

_NO_TOOL_CALLS_MESSAGE = "No tool calls found in response."
# Message content without tool activity. Any other content type may be a tool call or result.
_TEXT_CONTENT_TYPES = frozenset({"text", "input_text", "output_text"})
_CONVERSATION_ROLES = frozenset({"system", "developer", "user", "assistant"})
_TOOL_CALL_KEYS = ("tool_calls", "function_call")
# Tool calls and results written as text: this evaluator's [TOOL_CALL] and [TOOL_RESULT] markers, tags such as
# <tool_call>, [TOOL_CALLS] and <function_calls>, and the tool tokens of Llama and gpt-oss models.
_TOOL_TRACE_MARKER = re.compile(
    r"tool_call|tool_result|tool_response|function_call|function_result|<\|python_tag\|>|<function=|<\|call\|>",
    re.IGNORECASE,
)
# A line that starts with a tool step label, as ReAct agents ("Action:", "Observation 2:") and LangChain's printed
# messages ("Tool Calls:") write it, also in a Markdown list, quote, heading or emphasis, after a bullet or a list
# marker such as "1)", "(2)" or "a)", and with a fullwidth colon. The character classes hold no line breaks and the
# list marker is bounded, so a search takes time linear in the length of the text.
_TOOL_STEP_LABEL = re.compile(
    r"^[ \t\u00a0>*_#+`.\u2022\d-]*(?:\(?(?:\d{1,3}|[a-z])\)[ \t\u00a0]*)?"
    r"(?:action|observation|(?:tool|function)[ _-]?(?:call|result|response|output)s?)"
    r"[ \t\d*_#.()`]*[:\uff1a]",
    re.IGNORECASE | re.MULTILINE,
)
_APPROVAL_TYPES = frozenset({"mcp_approval_request", "mcp_approval_response"})
# Content items that hold no text and no tool activity for the judge, so the text-only check skips them.
_SKIPPED_TYPES = _APPROVAL_TYPES | {"reasoning"}


@experimental
class _ToolCallSuccessEvaluator(PromptyEvaluatorBase[Union[str, float]]):
    """The Tool Call Success evaluator determines whether tool calls done by an AI agent includes failures or not.

    This evaluator focuses solely on tool call results and tool definitions, disregarding user's query to
    the agent, conversation history and agent's final response. Although tool definitions is optional,
    providing them can help the evaluator better understand the context of the tool calls made by the
    agent. Please note that this evaluator validates tool calls for potential technical failures like
    errors, exceptions, timeouts and empty results (only in cases where empty results could indicate a
    failure). It does not assess the correctness or the tool result itself, like mathematical errors and
    unrealistic field values like name="668656".

    Scoring is binary:
    - TRUE: All tool calls were successful
    - FALSE: At least one tool call failed

    :param model_config: Configuration for the Azure OpenAI model, or a decision model configuration with
        ``type="decision"``, ``azure_endpoint`` and ``azure_deployment``.
    :type model_config: Union[~azure.ai.evaluation.AzureOpenAIModelConfiguration,
        ~azure.ai.evaluation.OpenAIModelConfiguration]
    :keyword probability_threshold: The decision model probability, in [0, 1], at or above which the score is 1.
        Defaults to 0.75 and overrides ``probability_threshold`` in a decision ``model_config``. Chat models
        ignore it with a warning.
    :paramtype probability_threshold: Optional[float]

    .. admonition:: Example:
        .. literalinclude:: ../samples/evaluation_samples_evaluate.py
            :start-after: [START tool_call_success_evaluator]
            :end-before: [END tool_call_success_evaluator]
            :language: python
            :dedent: 8
            :caption: Initialize and call a _ToolCallSuccessEvaluator with a tool definitions and response.

    .. admonition:: Example using Azure AI Project URL:

    .. literalinclude:: ../samples/evaluation_samples_evaluate_fdp.py
        :start-after: [START tool_call_success_evaluator]
        :end-before: [END tool_call_success_evaluator]
        :language: python
        :dedent: 8
        :caption: Initialize and call a _ToolCallSuccessEvaluator using Azure AI Project URL in the following
            format https://{resource_name}.services.ai.azure.com/api/projects/{project_name}

    """

    _PROMPTY_FILE = "tool_call_success.prompty"
    _DECISION_FILE = "tool_call_success.decision.yaml"
    _RESULT_KEY = "tool_call_success"
    _OPTIONAL_PARAMS = ["tool_definitions"]
    _supports_decision_models = True
    _binary_decision = True

    _validator: ValidatorInterface

    id = "azureai://built-in/evaluators/tool_call_success"
    """Evaluator identifier, experimental and to be used only with evaluation in cloud."""

    @override
    def __init__(self, model_config, *, credential=None, probability_threshold=None, **kwargs):
        """Initialize the Tool Call Success evaluator."""
        current_dir = os.path.dirname(__file__)
        prompty_path = os.path.join(current_dir, self._PROMPTY_FILE)

        # Initialize input validator
        self._validator = ToolDefinitionsValidator(
            error_target=ErrorTarget.TOOL_CALL_SUCCESS_EVALUATOR,
            requires_query=False,
            check_for_unsupported_tools=True,
        )

        super().__init__(
            model_config=with_probability_threshold(model_config, probability_threshold, type(self).__name__),
            prompty_file=prompty_path,
            result_key=self._RESULT_KEY,
            threshold=1,
            credential=credential,
            _higher_is_better=True,
            **kwargs,
        )
        self._decision = (
            rubric_strategy(
                self, os.path.join(current_dir, self._DECISION_FILE), ErrorTarget.TOOL_CALL_SUCCESS_EVALUATOR
            )
            if self._uses_decision_model
            else None
        )

    @override
    async def _real_call(self, **kwargs):
        """The asynchronous call where real end-to-end evaluation logic is performed.

        :keyword kwargs: The inputs to evaluate.
        :type kwargs: Dict
        :return: The evaluation result.
        :rtype: Union[DoEvalResult[T_EvalValue], AggregateResult[T_EvalValue]]
        """
        self._validator.validate_eval_input(kwargs)
        return await super()._real_call(**kwargs)

    @overload
    def __call__(
        self,
        *,
        response: Union[str, List[dict]],
        tool_definitions: Optional[Union[dict, List[dict]]] = None,
    ) -> Dict[str, Union[str, float]]:
        """Evaluate tool call success for a given response, and optionally tool definitions.

        Example with list of messages:
            evaluator = _ToolCallSuccessEvaluator(model_config)
            response = [
                {'role': 'assistant', 'content': [{'type': 'tool_call', 'tool_call_id': 'call_1',
                 'name': 'fetch_weather', 'arguments': {'location': 'Paris'}}]},
                {'role': 'tool', 'tool_call_id': 'call_1',
                 'content': [{'type': 'tool_result', 'tool_result': {'temperature': '20C'}}]},
                {'role': 'assistant', 'content': [{'type': 'text', 'text': 'It is 20C in Paris.'}]}]

            result = evaluator(response=response, )

        A list of messages that holds only text has no tool calls, so it is reported as not applicable without
        calling the judge model. A tool_calls, function_call or tool_call_id field that is None or empty does not
        count as a tool call. A list of text messages that looks like a tool transcript still goes to the judge model,
        as text with each message's role and every tool definition: text that contains tool_call, tool_result,
        tool_response, function_call or function_result in any letter case, as tags such as <tool_call> and
        [TOOL_CALLS] do, Llama's <|python_tag|> or <function= tags or the gpt-oss <|call|> token, or a line that starts
        with a label such as Action:, Observation:, Tool call: or Tool result:, as ReAct agents write. Pass a transcript
        in any other text format as a string so the judge model assesses it.

        :keyword response: The response being evaluated, either a string or a list of messages (full agent
            response potentially including tool calls)
        :paramtype response: Union[str, List[dict]]
        :keyword tool_definitions: Optional tool definitions to use for evaluation.
        :paramtype tool_definitions: Union[dict, List[dict]]
        :return: A dictionary with the Tool Call Success evaluation results.
        :rtype: Dict[str, Union[str, float]]
        """

    @override
    def __call__(  # pylint: disable=docstring-missing-param
        self,
        *args,
        **kwargs,
    ):
        """
        Invoke the instance using the overloaded __call__ signature.

        For detailed parameter types and return value documentation, see the overloaded __call__ definition.
        """
        return super().__call__(*args, **kwargs)

    @override
    async def _do_eval(self, eval_input: Dict) -> Dict[str, Union[str, float]]:  # type: ignore[override]
        """Do Tool Call Success evaluation.

        :param eval_input: The input to the evaluator. Expected to contain whatever inputs are
        needed for the _flow method
        :type eval_input: Dict
        :return: The evaluation result.
        :rtype: Dict
        """
        # Import helper functions from base class module
        from azure.ai.evaluation._evaluators._common._base_prompty_eval import (
            _is_intermediate_response,
            _preprocess_messages,
        )

        if "response" not in eval_input:
            raise EvaluationException(
                message="response is a required input to the Tool Call Success evaluator.",
                internal_message="response is a required input to the Tool Call Success evaluator.",
                blame=ErrorBlame.USER_ERROR,
                category=ErrorCategory.MISSING_FIELD,
                target=ErrorTarget.TOOL_CALL_SUCCESS_EVALUATOR,
            )
        if _is_intermediate_response(eval_input.get("response")):
            return self._return_not_applicable_result(
                "Intermediate response. Please provide the agent's final response for evaluation.",
                self._threshold,
            )
        if eval_input["response"] is None or eval_input["response"] == []:
            raise EvaluationException(
                message="response cannot be None or empty for the Tool Call Success evaluator.",
                internal_message="response cannot be None or empty for the Tool Call Success evaluator.",
                blame=ErrorBlame.USER_ERROR,
                category=ErrorCategory.INVALID_VALUE,
                target=ErrorTarget.TOOL_CALL_SUCCESS_EVALUATOR,
            )

        transcript = None
        if isinstance(eval_input.get("response"), list):
            # Decided on the raw list, so a list of only MCP approvals stays not applicable; the text of a message
            # that preprocessing drops for holding an MCP approval is not counted.
            if _has_no_tool_calls(eval_input["response"]):
                return self._return_not_applicable_result(_NO_TOOL_CALLS_MESSAGE, self._threshold)
            eval_input["response"] = _preprocess_messages(eval_input["response"])
            transcript = _tool_transcript(eval_input["response"])
            eval_input["tool_calls"] = (
                transcript if transcript is not None else _reformat_tool_calls_results(eval_input["response"], logger)
            )
        # If response is a string, pass directly without reformatting
        elif isinstance(eval_input["response"], str):
            eval_input["tool_calls"] = eval_input["response"]
        else:
            raise EvaluationException(
                message="response must be either a list of messages or a string.",
                blame=ErrorBlame.USER_ERROR,
                category=ErrorCategory.INVALID_VALUE,
                target=ErrorTarget.TOOL_CALL_SUCCESS_EVALUATOR,
            )

        if isinstance(eval_input.get("query"), list):
            eval_input["query"] = _preprocess_messages(eval_input["query"])

        # If tool definitions are string, pass directly without reformatting, else format it.
        if "tool_definitions" in eval_input and not isinstance(eval_input["tool_definitions"], str):
            tool_definitions = eval_input["tool_definitions"]
            # Keep only the tools that were called, unless the calls are in text: a string or a transcript.
            if not isinstance(eval_input["response"], str) and transcript is None:
                tool_definitions = _filter_to_used_tools(
                    tool_definitions=tool_definitions,
                    msgs_list=eval_input["response"],
                    logger=logger,
                )
            eval_input["tool_definitions"] = _reformat_tool_definitions(tool_definitions, logger)

        if self._uses_decision_model:
            state = {"tool_calls": eval_input["tool_calls"]}
            if eval_input.get("tool_definitions") is not None:
                state["tool_definitions"] = eval_input["tool_definitions"]
            return await self._decision.evaluate(state)

        prompty_output_dict = await self._flow(timeout=self._LLM_CALL_TIMEOUT, **eval_input)
        llm_output = prompty_output_dict.get("llm_output", prompty_output_dict)

        if isinstance(llm_output, dict):
            properties = llm_output.get("properties")
            llm_properties = properties if isinstance(properties, dict) else {}
            reason = _top_level_or_nested(llm_output, llm_properties, "reason", "")
            # Handle skipped status from LLM
            llm_status = _top_level_or_nested(llm_output, llm_properties, "status", "completed")
            if llm_status == "skipped":
                return self._return_not_applicable_result(reason, self._threshold)

            raw_score = _top_level_or_nested(llm_output, llm_properties, "score")
            score = _binary_score(raw_score)
            if score is None:
                diagnostic = judge_output_diagnostic(prompty_output_dict, NO_VALID_SCORE)
                log_judge_output_diagnostic(diagnostic)
                raise EvaluationException(
                    message=f"Invalid score value: {reprlib.repr(raw_score)}. Expected 0 or 1. {diagnostic}",
                    internal_message="Invalid score value.",
                    blame=ErrorBlame.SYSTEM_ERROR,
                    category=ErrorCategory.FAILED_EXECUTION,
                    target=ErrorTarget.TOOL_CALL_SUCCESS_EVALUATOR,
                )
            success_result = "pass" if score >= 1.0 else "fail"
            llm_properties.update(self._get_token_metadata(prompty_output_dict))
            return {
                self._result_key: score,
                f"{self._result_key}_score": score,
                f"{self._result_key}_passed": success_result == "pass",
                f"{self._result_key}_result": success_result,
                f"{self._result_key}_reason": reason,
                f"{self._result_key}_status": "completed",
                f"{self._result_key}_threshold": self._threshold,
                f"{self._result_key}_properties": llm_properties,
            }
        diagnostic = judge_output_diagnostic(prompty_output_dict)
        log_judge_output_diagnostic(diagnostic)
        raise EvaluationException(
            message=f"Evaluator returned invalid output. {diagnostic}",
            blame=ErrorBlame.SYSTEM_ERROR,
            category=ErrorCategory.FAILED_EXECUTION,
            target=ErrorTarget.EVALUATE,
        )


def _top_level_or_nested(output: Dict, nested: Dict, key: str, default: Any = None) -> Any:
    """Return the judge output's value for ``key``, or the one nested in its properties when it has none."""
    value = output.get(key)
    return nested.get(key, default) if value is None else value


def _binary_score(value: Any) -> Optional[float]:
    """Return a judge's score as 1.0 or 0.0, or None when it is neither."""
    try:
        score = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if score == 1.0:
        return 1.0
    if score == 0.0:
        return 0.0
    return None


def _holds_nothing(value: Any) -> bool:
    """Return True for None and an empty string, list or dict."""
    return value is None or (isinstance(value, (str, list, dict)) and not value)


def _is_one_of(value: Any, names: frozenset) -> bool:
    """Return True when the value is one of the names; any other value, including an unhashable one, is not."""
    return isinstance(value, str) and value in names


def _texts_of_text_messages(messages) -> Optional[List[Tuple[str, str]]]:
    """Return the role and text of each text in a list of text messages, MCP approvals and reasoning items, or None
    for any other value.

    A tool_calls, function_call or tool_call_id field that holds nothing, such as the None that OpenAI's model_dump()
    writes, counts as absent. A list in any other format may hold tool activity this evaluator does not parse, so the
    judge assesses it. The text of a message that preprocessing drops for holding an MCP approval is left out, as no
    judge input includes it.
    """
    if not isinstance(messages, list) or not messages:
        return None
    texts = []
    for message in messages:
        if not isinstance(message, dict) or not all(_holds_nothing(message.get(key)) for key in _TOOL_CALL_KEYS):
            return None
        content = message.get("content")
        items = content
        if isinstance(content, list):
            items = [
                item
                for item in content
                if not (isinstance(item, dict) and _is_one_of(item.get("type"), _SKIPPED_TYPES))
            ]
            if content and not items:
                # Only MCP approval requests or responses, which are not tool calls (a response names its request
                # in tool_call_id), or reasoning items.
                continue
        role = message.get("role")
        if not _is_one_of(role, _CONVERSATION_ROLES) or not _holds_nothing(message.get("tool_call_id")):
            return None
        if isinstance(content, str):
            message_texts = [content]
        elif isinstance(items, list) and all(
            isinstance(item, dict) and _is_one_of(item.get("type"), _TEXT_CONTENT_TYPES) for item in items
        ):
            message_texts = [item.get("text") for item in items]
        else:
            return None
        if not all(isinstance(text, str) for text in message_texts):
            return None
        if _drop_mcp_approval_messages([message]):
            texts.extend((role, text) for text in message_texts)
    return texts


def _has_no_tool_calls(messages) -> bool:
    """Return True only for a list of text messages, MCP approvals and reasoning items with no tool calls, results
    or traces.

    Text that looks like a tool transcript, such as ReAct steps or <tool_call> tags, counts as tool activity.
    """
    texts = _texts_of_text_messages(messages)
    return texts is not None and not any(_holds_tool_transcript(text) for _, text in texts)


def _tool_transcript(messages) -> Optional[str]:
    """Return the text of a list of text messages that holds a tool transcript, with each message's role, or None.

    A Decision model can miss ReAct steps in a list of messages that it recognizes in the same text on its own.
    """
    texts = _texts_of_text_messages(messages)
    if texts is None or not any(_holds_tool_transcript(text) for _, text in texts):
        return None
    return "\n\n".join(f"{role}: {text}" for role, text in texts if text)


def _holds_tool_transcript(text: str) -> bool:
    """Return True when the text records tool calls or results in a text format this evaluator recognizes."""
    return _TOOL_TRACE_MARKER.search(text) is not None or _TOOL_STEP_LABEL.search(text) is not None


def _filter_to_used_tools(tool_definitions, msgs_list, logger=None):
    """Filter the tool definitions to only include those that were actually used in the messages lists."""
    try:
        used_tool_names = set()
        any_tools_used = False

        for msg in msgs_list:
            if msg.get("role") == "assistant" and "content" in msg:
                for content in msg.get("content", []):
                    if content.get("type") == "tool_call":
                        any_tools_used = True
                        if "tool_call" in content and "function" in content["tool_call"]:
                            used_tool_names.add(content["tool_call"]["function"])
                        elif "name" in content:
                            used_tool_names.add(content["name"])

        filtered_tools = [tool for tool in tool_definitions if tool.get("name") in used_tool_names]
        if any_tools_used and not filtered_tools:
            if logger:
                logger.warning("No tool definitions matched the tools used in the messages. Returning original list.")
            filtered_tools = tool_definitions

        return filtered_tools
    except Exception as e:
        if logger:
            logger.warning(f"Failed to filter tool definitions, returning original list. Error: {e}")
        return tool_definitions


def _get_tool_calls_results(agent_response_msgs):
    """Extract formatted agent tool calls and results from response."""
    agent_response_text = []
    tool_results = {}

    # First pass: collect tool results

    for msg in agent_response_msgs:
        if msg.get("role") == "tool" and "tool_call_id" in msg:
            for content in msg.get("content", []):
                if content.get("type") == "tool_result":
                    result = content.get("tool_result")
                    tool_results[msg["tool_call_id"]] = f"[TOOL_RESULT] {_stringify_tool_result(result)}"

    # Second pass: parse assistant messages and tool calls
    for msg in agent_response_msgs:
        if "role" in msg and msg.get("role") == "assistant" and "content" in msg:

            for content in msg.get("content", []):

                if content.get("type") == "tool_call":
                    if "tool_call" in content and "function" in content.get("tool_call", {}):
                        tc = content.get("tool_call", {})
                        func_name = tc.get("function", {}).get("name", "")
                        args = tc.get("function", {}).get("arguments", {})
                        tool_call_id = tc.get("id")
                    else:
                        tool_call_id = content.get("tool_call_id")
                        func_name = content.get("name", "")
                        args = content.get("arguments", {})
                    args_str = ", ".join(f'{k}="{v}"' for k, v in args.items())
                    call_line = f"[TOOL_CALL] {func_name}({args_str})"
                    agent_response_text.append(call_line)
                    if tool_call_id in tool_results:
                        agent_response_text.append(tool_results[tool_call_id])

    return agent_response_text


def _reformat_tool_calls_results(response, logger=None):
    try:
        if response is None or response == []:
            return ""
        agent_response = _get_tool_calls_results(response)
        if agent_response == []:
            # If no message could be extracted, likely the format changed,
            # fallback to the original response in that case
            if logger:
                logger.warning(
                    "Empty agent response extracted, likely due to input schema change. "
                    "Falling back to using the original response. %s",
                    _log_safe_summary(response),
                )
            return response
        return "\n".join(agent_response)
    except Exception as e:  # pylint: disable=broad-except
        # If the agent response cannot be parsed for whatever
        # reason (e.g. the converter format changed), the original response is returned
        # This is a fallback to ensure that the evaluation can still proceed.
        # See comments on reformat_conversation_history for more details.
        if logger:
            logger.warning(
                "Agent response could not be parsed, falling back to original response. Error: %s. %s",
                e,
                _log_safe_summary(response),
            )
        return response


def _reformat_tool_definitions(tool_definitions, logger=None):
    try:
        output_lines = ["TOOL_DEFINITIONS:"]
        for tool in tool_definitions:
            name = tool.get("name", "unnamed_tool")
            desc = tool.get("description", "").strip()
            params = tool.get("parameters", {}).get("properties", {})
            param_names = ", ".join(params.keys()) if params else "no parameters"
            output_lines.append(f"- {name}: {desc} (inputs: {param_names})")
        return "\n".join(output_lines)
    except Exception as e:  # pylint: disable=broad-except
        # If the tool definitions cannot be parsed for whatever reason, the original tool definitions are returned
        # This is a fallback to ensure that the evaluation can still proceed.
        # See comments on reformat_conversation_history for more details.
        if logger:
            logger.warning(
                "Tool definitions could not be parsed; falling back to raw definitions. Input shape: %s. Error: %s",
                _log_safe_summary(tool_definitions),
                e,
            )
        return tool_definitions
