# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Unit tests for the setup client used by fault tests."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from config import clients


def test_fault_setup_clients_use_separate_runtimes_without_proxy(monkeypatch):
    runtimes = [object(), object()]
    create_runtime = Mock(side_effect=runtimes)
    constructor = Mock()
    monkeypatch.setattr(clients, "CosmosRuntime", SimpleNamespace(create=create_runtime))
    monkeypatch.setattr(clients, "CosmosClient", constructor)
    for runtime in runtimes:
        clients.create_fault_setup_client("https://localhost:8081/", "test-key")
        constructor.assert_called_with(
            "https://localhost:8081/", "test-key", runtime=runtime, timeout=30,
        )
    assert create_runtime.call_count == 2
    assert all(call.kwargs["connection_pool"].proxy_allowed is False for call in create_runtime.call_args_list)


def test_fault_setup_raises_runtime_creation_error(monkeypatch):
    create_runtime = Mock(side_effect=RuntimeError("runtime unavailable"))
    constructor = Mock()
    monkeypatch.setattr(clients, "CosmosRuntime", SimpleNamespace(create=create_runtime))
    monkeypatch.setattr(clients, "CosmosClient", constructor)
    with pytest.raises(RuntimeError, match="runtime unavailable"):
        clients.create_fault_setup_client("https://localhost:8081/", "test-key")
    constructor.assert_not_called()
