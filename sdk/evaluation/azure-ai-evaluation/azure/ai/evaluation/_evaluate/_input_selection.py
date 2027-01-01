# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------

import inspect
from typing import Any, Callable, Dict, Mapping, Optional

from typing_extensions import get_overloads

from .._evaluators._common._base_eval import AsyncEvaluatorBase, EvaluatorBase


def _make_input_filter(evaluator: Callable, explicit_mapping: Optional[Mapping[str, str]]) -> Optional[Callable]:
    """Create a per-row filter when the caller explicitly maps only one type of evaluator input."""
    if (
        not explicit_mapping
        or not isinstance(evaluator, EvaluatorBase)
        or not type(evaluator).__module__.startswith("azure.ai.evaluation.")
        or getattr(evaluator, "_use_legacy_endpoint", False)
    ):
        return None

    owner = next(cls for cls in type(evaluator).__mro__ if "_convert_kwargs_to_eval_input" in vars(cls))
    # These evaluators implement their own conversion and do not reject conflicting inputs in the base class.
    if owner.__module__ in (
        "azure.ai.evaluation._evaluators._tool_call_accuracy._tool_call_accuracy",
        "azure.ai.evaluation._evaluators._tool_input_accuracy._tool_input_accuracy",
        "azure.ai.evaluation._evaluators._tool_selection._tool_selection",
    ):
        return None
    hoists_messages = owner.__module__ in (
        "azure.ai.evaluation._evaluators._fluency._fluency",
        "azure.ai.evaluation._evaluators._relevance._relevance",
        "azure.ai.evaluation._evaluators._retrieval._retrieval",
        "azure.ai.evaluation._evaluators._response_completeness._response_completeness",
        "azure.ai.evaluation._evaluators._similarity._similarity",
        "azure.ai.evaluation._evaluators._common._base_rai_svc_eval",
    )

    singletons = evaluator._get_all_singleton_inputs()  # pylint: disable=protected-access
    mapped = set(explicit_mapping)
    maps_conversation = "conversation" in mapped
    maps_singletons = bool(mapped.intersection(singletons))
    # hoist_messages_to_conversation folds these fields into a conversation built from bare messages.
    adjuncts = {"context", "ground_truth", "tool_definitions"} if hoists_messages else set()
    message_conflicts = [key for key in singletons if key not in adjuncts]

    if hoists_messages and "messages" in mapped and not maps_conversation:
        if mapped.intersection(message_conflicts):
            return None

        def use_messages(kwargs: Dict[str, Any]) -> Dict[str, Any]:
            if (
                kwargs.get("conversation") is None
                and kwargs.get("messages") is not None
                and any(kwargs.get(key) for key in message_conflicts)
            ):
                return {key: value for key, value in kwargs.items() if key not in message_conflicts}
            return kwargs

        return use_messages

    if maps_conversation and not maps_singletons:
        signatures = [inspect.signature(o) for o in (get_overloads(evaluator.__call__) or [evaluator.__call__])]
        if not hoists_messages and not any("conversation" in signature.parameters for signature in signatures):
            return None

        def use_conversation(kwargs: Dict[str, Any]) -> Dict[str, Any]:
            if kwargs.get("conversation") is not None and any(kwargs.get(key) for key in singletons):
                return {key: value for key, value in kwargs.items() if key not in singletons}
            return kwargs

        return use_conversation

    if maps_singletons and not maps_conversation and "messages" not in mapped:

        def use_singletons(kwargs: Dict[str, Any]) -> Dict[str, Any]:
            conversation = kwargs.get("conversation")
            has_messages = hoists_messages and kwargs.get("messages") is not None
            checked = singletons
            if conversation is None and has_messages and not mapped.intersection(message_conflicts):
                # An adjunct field such as context is part of a bare-messages conversation.
                checked = message_conflicts
            if (conversation is not None or has_messages) and any(kwargs.get(key) for key in checked):
                excluded = {"conversation", "messages"} if hoists_messages else {"conversation"}
                return {key: value for key, value in kwargs.items() if key not in excluded}
            return kwargs

        return use_singletons

    return None


def _filtered_async_evaluator(evaluator: Any, input_filter: Callable) -> AsyncEvaluatorBase:
    original = evaluator._to_async()  # pylint: disable=protected-access
    real_call = original._real_call  # pylint: disable=protected-access

    async def filtered_call(**kwargs: Any) -> Any:
        return await real_call(**input_filter(kwargs))

    return AsyncEvaluatorBase(filtered_call)
