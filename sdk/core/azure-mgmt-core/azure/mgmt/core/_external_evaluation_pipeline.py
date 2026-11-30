# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

from collections.abc import Iterable
from typing import Any

from .policies import AsyncExternalEvaluationPolicy, ExternalEvaluationPolicy


def configure_external_evaluation(kwargs: dict[str, Any], *, asynchronous: bool = False) -> None:
    enabled = kwargs.pop("external_evaluation", False)
    api_version = kwargs.pop("external_evaluation_api_version", "2026-07-01")
    if not isinstance(enabled, bool):
        raise TypeError("external_evaluation must be a bool.")
    if not enabled:
        return
    if kwargs.get("pipeline") is not None:
        raise ValueError("external_evaluation cannot modify a caller-supplied opaque pipeline.")
    per_call = kwargs.get("per_call_policies") or []
    per_call = list(per_call) if isinstance(per_call, Iterable) else [per_call]
    policies = list(kwargs.get("policies") or [])
    if kwargs.get("policies") is not None:
        kwargs["policies"] = policies
    if any(
        isinstance(policy, (ExternalEvaluationPolicy, AsyncExternalEvaluationPolicy)) for policy in per_call + policies
    ):
        raise ValueError("Do not combine external_evaluation=True with an explicit external-evaluation policy.")
    policy_type = AsyncExternalEvaluationPolicy if asynchronous else ExternalEvaluationPolicy
    kwargs["per_call_policies"] = per_call + [policy_type(api_version=api_version)]
