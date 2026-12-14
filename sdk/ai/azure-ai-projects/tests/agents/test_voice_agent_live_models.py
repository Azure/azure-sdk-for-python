# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Offline coverage for persisted Live definitions, not session-update DTOs."""

import json

import pytest

from azure.ai.projects import models

_DELEGATIONS = [
    pytest.param(
        models.VoiceAgentLiveClientDelegation,
        {"acknowledgement_delay_ms": 0},
        {"type": "client", "acknowledgement_delay_ms": 0},
        id="client",
    ),
    pytest.param(
        models.VoiceAgentLiveResponsesDelegation,
        {
            "acknowledgement_delay_ms": 0,
            "responses": models.LiveResponsesDelegationSettingsInputParam(
                model="backend-deployment-test", instructions="Answer briefly."
            ),
        },
        {
            "type": "responses",
            "acknowledgement_delay_ms": 0,
            "responses": {"model": "backend-deployment-test", "instructions": "Answer briefly."},
        },
        id="responses",
    ),
    pytest.param(
        models.VoiceAgentLiveManagedAgentDelegation,
        {"agent_name": "prompt-agent-test", "agent_version": "7"},
        {"type": "foundry_managed_agent", "agent_name": "prompt-agent-test", "agent_version": "7"},
        id="foundry_managed_agent",
    ),
]


def _definition_payload(delegation):
    return {
        "kind": "voice",
        "sub_protocol": "live",
        "model_type": "self_deployed",
        "model": "live-deployment-test",
        "instructions": "Delegate the spoken question.",
        "store": False,
        "audio": {
            "format": {"type": "audio/pcm", "rate": 24000},
            "output": {"voice": "marin"},
        },
        "delegation": delegation,
    }


@pytest.mark.parametrize("delegation_type,kwargs,payload", _DELEGATIONS)
def test_live_delegation_writable_json_roundtrip(delegation_type, kwargs, payload):
    delegation = delegation_type(**kwargs)
    writable = delegation.as_dict(exclude_readonly=True)
    assert writable == payload
    restored = delegation_type(json.loads(json.dumps(writable)))
    assert restored.as_dict() == payload
    assert restored.type == payload["type"]
    if "acknowledgement_delay_ms" in payload:
        assert restored.acknowledgement_delay_ms == 0
    else:
        assert restored.agent_name == "prompt-agent-test"
        assert restored.agent_version == "7"


@pytest.mark.parametrize("delegation_type,kwargs,payload", _DELEGATIONS)
def test_live_definition_writable_json_roundtrip(delegation_type, kwargs, payload):
    definition = models.VoiceAgentLiveDefinition(
        model_type=models.VoiceModelType.SELF_DEPLOYED,
        model="live-deployment-test",
        instructions="Delegate the spoken question.",
        store=False,
        audio=models.LiveInitialSessionAudioParam(
            format=models.LiveSessionAudioFormatPCMParam(rate=24000),
            output=models.LiveInitialSessionAudioOutputParam(voice="marin"),
        ),
        delegation=delegation_type(**kwargs),
    )
    expected = _definition_payload(payload)
    assert definition.as_dict(exclude_readonly=True) == expected

    restored = models.VoiceAgentLiveDefinition(json.loads(json.dumps(expected)))
    assert restored.kind == "voice"
    assert restored.sub_protocol == "live"
    assert restored.model_type == "self_deployed"
    assert restored.store is False
    assert isinstance(restored.audio, models.LiveInitialSessionAudioParam)
    assert isinstance(restored.audio.format, models.LiveSessionAudioFormatPCMParam)
    assert restored.audio.format.rate == 24000
    assert isinstance(restored.delegation, delegation_type)
    assert restored.delegation.as_dict() == payload
    assert restored.as_dict() == expected


@pytest.mark.parametrize("delegation_type,kwargs,payload", _DELEGATIONS)
def test_live_agent_version_readback_uses_both_native_discriminators(delegation_type, kwargs, payload):
    wire = {
        "object": "agent.version",
        "id": "live-agent-test:3",
        "name": "live-agent-test",
        "version": "3",
        "created_at": 1700000000,
        "metadata": {},
        "definition": _definition_payload(payload),
    }
    version = models.AgentVersionDetails(json.loads(json.dumps(wire)))
    assert isinstance(version.definition, models.VoiceAgentLiveDefinition)
    assert version.definition.kind == "voice"
    assert version.definition.sub_protocol == "live"
    assert version.definition.model_type == "self_deployed"
    assert isinstance(version.definition.delegation, delegation_type)
    assert version.definition.delegation.as_dict() == delegation_type(**kwargs).as_dict() == payload
    assert version.as_dict() == wire
    if "acknowledgement_delay_ms" in payload:
        assert version.definition.delegation.acknowledgement_delay_ms == 0
    else:
        assert version.definition.delegation.agent_name == "prompt-agent-test"
        assert version.definition.delegation.agent_version == "7"


@pytest.mark.parametrize("agent_version", [None, "7"], ids=["active-version", "pinned-version"])
def test_live_managed_agent_delegation_keeps_optional_version(agent_version):
    kwargs = {"agent_name": "prompt-agent-test"}
    expected = {"type": "foundry_managed_agent", **kwargs}
    if agent_version is not None:
        kwargs["agent_version"] = agent_version
        expected["agent_version"] = agent_version
    definition = models.VoiceAgentLiveDefinition(
        model_type="self_deployed",
        model="live-deployment-test",
        delegation=models.VoiceAgentLiveManagedAgentDelegation(**kwargs),
    )
    writable = json.loads(json.dumps(definition.as_dict(exclude_readonly=True)))
    assert writable["delegation"] == expected
    restored = models.VoiceAgentLiveDefinition(writable)
    assert isinstance(restored.delegation, models.VoiceAgentLiveManagedAgentDelegation)
    assert restored.delegation.type == "foundry_managed_agent"
    assert restored.delegation.agent_version == agent_version


@pytest.mark.parametrize("source", ["self_deployed", "managed"])
def test_live_responses_mcp_round_trip_preserves_tool_discriminators(source):
    mcp = models.LiveMCPToolInputParam(
        server_label="docs",
        server_url="https://docs.example.com/mcp",
        server_description="Reference docs",
        allowed_tools=["search"],
        require_approval={"never": {"tool_names": ["search"]}},
    )
    settings = models.LiveResponsesDelegationSettingsInputParam(
        model="backend", tools=[models.LiveFunctionToolInputParam(name="clock"), mcp]
    )
    definition = models.VoiceAgentLiveDefinition(
        model_type=source, model="live", delegation=models.VoiceAgentLiveResponsesDelegation(responses=settings)
    )
    wire = definition.as_dict(exclude_readonly=True)
    assert wire["delegation"]["responses"]["tools"][1] == {
        "type": "mcp",
        "server_label": "docs",
        "server_url": "https://docs.example.com/mcp",
        "server_description": "Reference docs",
        "allowed_tools": ["search"],
        "require_approval": {"never": {"tool_names": ["search"]}},
    }
    restored = models.AgentVersionDetails({"definition": json.loads(json.dumps(wire))}).definition
    function, remote = restored.delegation.responses.tools
    assert isinstance(function, models.LiveFunctionToolInputParam)
    assert isinstance(remote, models.LiveMCPToolInputParam)
    assert remote.server_label == "docs"
    assert restored.as_dict(exclude_readonly=True) == wire


@pytest.mark.parametrize("source", ["self_deployed", "managed"])
def test_live_responses_foundry_tools_keep_their_authored_references(source):
    tools = [
        models.LiveMCPToolInputParam(server_label="orders", project_connection_id="order-connection"),
        models.LiveMCPToolInputParam(
            server_label="iq",
            server_url="https://search.example.com/knowledgebases/policies/mcp",
            project_connection_id="knowledge-connection",
            allowed_tools=["knowledge_base_retrieve"],
        ),
        models.LiveToolboxToolInputParam(
            toolbox_name="support", toolbox_version="3", allowed_tools=["lookup"], require_approval="always"
        ),
        models.LiveToolboxToolInputParam(toolbox_name="catalog", toolbox_version="1", allowed_tools=["lookup"]),
    ]
    definition = models.VoiceAgentLiveDefinition(
        model_type=source,
        model="live",
        delegation=models.VoiceAgentLiveResponsesDelegation(
            responses=models.LiveResponsesDelegationSettingsInputParam(model="backend", tools=tools)
        ),
    )
    wire = definition.as_dict(exclude_readonly=True)
    saved = wire["delegation"]["responses"]["tools"]
    assert saved[0] == {"type": "mcp", "server_label": "orders", "project_connection_id": "order-connection"}
    assert saved[1]["project_connection_id"] == "knowledge-connection"
    assert "require_approval" not in saved[1]
    assert "require_approval" not in saved[3]
    assert saved[2] == {
        "type": "toolbox",
        "toolbox_name": "support",
        "toolbox_version": "3",
        "allowed_tools": ["lookup"],
        "require_approval": "always",
    }
    restored = models.AgentVersionDetails({"definition": json.loads(json.dumps(wire))}).definition
    assert isinstance(restored.delegation.responses.tools[2], models.LiveToolboxToolInputParam)
    assert restored.as_dict(exclude_readonly=True) == wire


def test_live_responses_update_preserves_mcp_and_unrecognized_tool_types():
    tools = [
        {
            "type": "mcp",
            "server_label": "docs",
            "server_url": "https://docs.example.com/mcp",
            "require_approval": "always",
        },
        {"type": "web_search"},
        {"type": "future_tool", "value": True},
    ]
    update = models.LiveResponsesDelegationSettingsUpdateInputParam({"tools": tools})
    assert isinstance(update.tools[0], models.LiveMCPToolInputParam)
    assert isinstance(update.tools[1], models.LiveWebSearchToolInputParam)
    assert update.as_dict() == {"tools": tools}
