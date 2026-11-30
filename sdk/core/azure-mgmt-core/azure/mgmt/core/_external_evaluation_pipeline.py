# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

from collections.abc import Iterable
from copy import copy, Error as CopyError
from typing import Any

from azure.core.pipeline import AsyncPipeline, Pipeline
from azure.core.pipeline._base import _SansIOHTTPPolicyRunner
from azure.core.pipeline._base_async import _SansIOAsyncHTTPPolicyRunner

from .policies import (
    ARMAutoResourceProviderRegistrationPolicy,
    AsyncARMAutoResourceProviderRegistrationPolicy,
    AsyncExternalEvaluationPolicy,
    ExternalEvaluationPolicy,
)


def configure_external_evaluation(kwargs: dict[str, Any], *, asynchronous: bool = False) -> Any:
    enabled = kwargs.pop("external_evaluation", False)
    api_version = kwargs.pop("external_evaluation_api_version", "2026-07-01")
    if not isinstance(enabled, bool):
        raise TypeError("external_evaluation must be a bool.")
    if not enabled:
        return None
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
    policy = policy_type(api_version=api_version)
    kwargs["per_call_policies"] = per_call + [policy]
    return policy


def bind_acquisition_pipeline(pipeline: Any, policy: Any, *, asynchronous: bool = False) -> None:
    if policy is None:
        return
    acquisition_policies = []
    excluded = (
        ExternalEvaluationPolicy,
        AsyncExternalEvaluationPolicy,
        ARMAutoResourceProviderRegistrationPolicy,
        AsyncARMAutoResourceProviderRegistrationPolicy,
    )
    for runner in pipeline._impl_policies:  # pylint: disable=protected-access
        source = (
            runner._policy  # pylint: disable=protected-access
            if isinstance(runner, (_SansIOHTTPPolicyRunner, _SansIOAsyncHTTPPolicyRunner))
            else runner
        )
        if isinstance(source, excluded):
            continue
        try:
            cloned = copy(source)
        except (TypeError, CopyError) as error:
            raise ValueError("Dedicated acquisition requires shallow-copyable configured policies.") from error
        if cloned is source:
            raise ValueError("A dedicated acquisition policy copy must be a distinct instance.")
        acquisition_policies.append(cloned)
    # Do not reuse HTTPPolicy instances: constructing another pipeline rewires next.
    # Only the management pipeline owns and closes the shared transport.
    if asynchronous:
        policy._acquisition_pipeline = AsyncPipeline(  # pylint: disable=protected-access
            pipeline._transport, acquisition_policies  # pylint: disable=protected-access
        )
    else:
        policy._acquisition_pipeline = Pipeline(  # pylint: disable=protected-access
            pipeline._transport, acquisition_policies  # pylint: disable=protected-access
        )
