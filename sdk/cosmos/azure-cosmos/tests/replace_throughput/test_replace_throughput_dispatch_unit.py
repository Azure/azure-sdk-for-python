# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Unit coverage for replace_throughput dispatch on the Rust path.

These lock in the throughput-dispatch behavior: the public ``ContainerProxy.replace_throughput``
holds no engine logic. It delegates to the throughput coordinator, which routes the
read-modify-write (read the offer, then replace it) to the Rust backend when the call
is eligible, and rejects unsupported inputs without legacy fallback.
No network: the
backend and the client connection are test doubles.
"""
from __future__ import annotations

from typing import Any, Dict, List

import pytest

from azure.core.utils import CaseInsensitiveDict
from azure.cosmos._constants import _Constants as Constants
from azure.cosmos._cosmos_responses import CosmosDict, CosmosList
from azure.cosmos._helpers._client_context import CosmosClientContext
from azure.cosmos.aio._container import ContainerProxy as AsyncContainerProxy
from azure.cosmos.container import ContainerProxy as SyncContainerProxy


def _offer(throughput: int = 400) -> CosmosDict:
    """Return a minimal offer document with the given ``offerThroughput`` value."""
    return CosmosDict({
        "id": "off-1",
        "_rid": "AAAAAA==",
        "_self": "offers/AAAAAA==/",
        "content": {"offerThroughput": throughput},
    }, response_headers=CaseInsensitiveDict())


def test_sync_replace_throughput_routes_to_rust_when_supported_rust(monkeypatch: pytest.MonkeyPatch) -> None:
    """Both offer operations reach Rust, and the eligibility check receives the timeout."""
    container = SyncContainerProxy.__new__(SyncContainerProxy)
    container.container_link = "dbs/db/colls/coll"
    container._get_properties = lambda **kwargs: {"_self": "dbs/db/colls/coll", "_rid": "collRid"}

    gate_inputs: Dict[str, Any] = {}

    class _Backend:
        """A backend stub that records every ``run_operation`` call it receives."""

        def __init__(self) -> None:
            """Initialise the call log."""
            self.calls: List[str] = []

        def run_operation(self, *, routing: Any, **_kwargs: Any) -> Any:
            """Assert Rust eligibility, record the operation name, and return a canned offer."""
            assert routing.supported is True
            self.calls.append(routing.op)
            return CosmosList([_offer()], response_headers=CaseInsensitiveDict()) if routing.op == "get_throughput" else _offer(500)

    backend = _Backend()

    container._client_context = CosmosClientContext(backend)

    def _gate(*, options: Dict[str, Any], kwargs: Dict[str, Any]) -> bool:
        """Capture gate inputs for assertion and always approve Rust eligibility."""
        gate_inputs["options"] = dict(options)
        gate_inputs["kwargs"] = dict(kwargs)
        return True

    monkeypatch.setattr("azure.cosmos._helpers._container_throughput.are_throughput_options_supported", _gate)

    result = container.replace_throughput(500, timeout=9)

    assert result.offer_throughput == 500
    assert gate_inputs["kwargs"] == {}
    assert gate_inputs["options"][Constants.Kwargs.TIMEOUT] == 9
    assert backend.calls == ["get_throughput", "replace_throughput"]




@pytest.mark.asyncio
async def test_async_replace_throughput_routes_to_rust_when_supported_rust(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The async proxy forwards both offer operations and preserves the timeout."""
    container = AsyncContainerProxy.__new__(AsyncContainerProxy)
    container.container_link = "dbs/db/colls/coll"

    async def _get_properties(**kwargs: Any) -> Dict[str, Any]:
        """Return canned container properties including ``_self`` and ``_rid``."""
        return {"_self": "dbs/db/colls/coll", "_rid": "collRid"}

    container._get_properties = _get_properties

    gate_inputs: Dict[str, Any] = {}

    class _Backend:
        """A backend stub that records every ``run_operation`` call it receives."""

        def __init__(self) -> None:
            """Initialise the call log."""
            self.calls: List[str] = []

        async def run_operation(
            self, *, routing: Any, **_kwargs: Any
        ) -> Any:
            """Assert Rust eligibility, record the operation name, and return a canned offer."""
            assert routing.supported is True
            self.calls.append(routing.op)
            return CosmosList([_offer()], response_headers=CaseInsensitiveDict()) if routing.op == "get_throughput" else _offer(500)

    backend = _Backend()

    container._client_context = CosmosClientContext(backend)

    def _gate(*, options: Dict[str, Any], kwargs: Dict[str, Any]) -> bool:
        """Capture gate inputs for assertion and always approve Rust eligibility."""
        gate_inputs["options"] = dict(options)
        gate_inputs["kwargs"] = dict(kwargs)
        return True

    monkeypatch.setattr("azure.cosmos._helpers._container_throughput.are_throughput_options_supported", _gate)

    result = await container.replace_throughput(500, timeout=11)

    assert result.offer_throughput == 500
    assert gate_inputs["kwargs"] == {}
    assert gate_inputs["options"][Constants.Kwargs.TIMEOUT] == 11
    assert backend.calls == ["get_throughput", "replace_throughput"]
