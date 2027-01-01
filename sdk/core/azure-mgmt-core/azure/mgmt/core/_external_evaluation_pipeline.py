# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

from collections.abc import Iterable
from typing import Any, Callable, Optional
import weakref

from .policies import (
    AsyncExternalEvaluationPolicy,
    ExternalEvaluationPolicy,
)


def configure_external_evaluation(
    kwargs: dict[str, Any], *, asynchronous: bool = False
) -> Optional[Callable[[Any], None]]:
    explicit = "disable_external_evaluation" in kwargs
    disabled = kwargs.pop("disable_external_evaluation", False)
    api_version = kwargs.pop("external_evaluation_api_version", "2026-07-01")
    if not isinstance(disabled, bool):
        raise TypeError("disable_external_evaluation must be a bool.")
    if disabled:
        return None
    if kwargs.get("pipeline") is not None:
        if explicit:
            raise ValueError("disable_external_evaluation cannot modify a caller-supplied opaque pipeline.")
        return None
    per_call = kwargs.get("per_call_policies") or []
    per_call = list(per_call) if isinstance(per_call, Iterable) else [per_call]
    policies = list(kwargs.get("policies") or [])
    if kwargs.get("policies") is not None:
        kwargs["policies"] = policies
    if any(
        isinstance(policy, (ExternalEvaluationPolicy, AsyncExternalEvaluationPolicy)) for policy in per_call + policies
    ):
        if explicit:
            raise ValueError(
                "Do not combine disable_external_evaluation=False with an explicit external-evaluation policy."
            )
        return None

    pipeline_ref: list[weakref.ReferenceType[Any]] = []

    def get_pipeline() -> Any:
        return pipeline_ref[0]() if pipeline_ref else None

    def bind_pipeline(pipeline: Any) -> None:
        pipeline_ref.clear()
        pipeline_ref.append(weakref.ref(pipeline))

    policy_type = AsyncExternalEvaluationPolicy if asynchronous else ExternalEvaluationPolicy
    policy = policy_type(api_version=api_version, _pipeline_getter=get_pipeline)
    kwargs["per_call_policies"] = per_call + [policy]
    return bind_pipeline
