# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import asyncio
import inspect
import uuid

import pytest

from azure.cosmos import _rust


requires_fault_probes = pytest.mark.skipif(
    not hasattr(_rust, "_debug_fault_injection_rule_hit_count"),
    reason="environment-gap: Batch ENV-3 - checking injected faults requires a test-probes build.",
)


async def invoke(method, *args, **kwargs):
    if inspect.iscoroutinefunction(method):
        return await method(*args, **kwargs)
    return await asyncio.to_thread(method, *args, **kwargs)


def rule(observer, operation_type="BatchItem", **result):
    return {
        "id": uuid.uuid4().hex,
        "operation_type": operation_type,
        "container_id": observer.id,
        "probability": 1.0,
        **result,
    }
