# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
"""Offline checks for the live sample-test invocation contract."""

from contextlib import nullcontext
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from live_test_job import load_live_test_state, normalize_collected_node
import run_samples
from run_samples import build_command, wait_for_project


def ready_state():
    return {
        "schemaVersion": 1,
        "status": "Ready",
        "subscriptionId": "00000000-0000-0000-0000-000000000000",
        "tenantId": "22222222-2222-2222-2222-222222222222",
        "plan": {
            "queueName": "q1",
            "subscriptionId": "00000000-0000-0000-0000-000000000000",
            "tenantId": "22222222-2222-2222-2222-222222222222",
            "environmentBindings": [
                "AZURE_RESOURCE_GROUP",
                "AZURE_SUBSCRIPTION_ID",
                "AZURE_TENANT_ID",
                "FOUNDRY_AGENT_NAME",
                "FOUNDRY_MODEL_NAME",
                "FOUNDRY_PROJECT_ENDPOINT",
                "MCP_PROJECT_CONNECTION_ID",
            ],
            "selectedTests": [
                {"node_id": "tests/samples/test_samples.py::TestSamples::test_agent_tools_samples[sample_mcp]"}
            ],
        },
        "environment": {
            "FOUNDRY_PROJECT_ENDPOINT": "https://example.services.ai.azure.com/api/projects/test",
            "FOUNDRY_MODEL_NAME": "gpt-4.1",
            "FOUNDRY_AGENT_NAME": "sample-test",
            "MCP_PROJECT_CONNECTION_ID": "/subscriptions/example/connections/mcp",
            "AZURE_SUBSCRIPTION_ID": "00000000-0000-0000-0000-000000000000",
            "AZURE_TENANT_ID": "22222222-2222-2222-2222-222222222222",
            "AZURE_RESOURCE_GROUP": "example-ci-group",
        },
    }


@pytest.fixture
def live_job_state(monkeypatch):
    state = ready_state()
    bindings = {
        "AI_SEARCH_PROJECT_CONNECTION_ID": "/subscriptions/example/connections/search",
        "AI_SEARCH_INDEX_NAME": "sample-index",
        "AI_SEARCH_USER_INPUT": "What does this document say?",
        "OPENAPI_PROJECT_CONNECTION_ID": "/subscriptions/example/connections/openapi",
    }
    state["environment"].update(bindings)
    state["plan"]["environmentBindings"].extend(bindings)
    monkeypatch.setenv("AZURE_TEST_RUN_LIVE", "true")
    monkeypatch.setenv("AZURE_SKIP_LIVE_RECORDING", "true")
    # Decoy Library values: the target comes only from the deployment state.
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", "99999999-9999-9999-9999-999999999999")
    monkeypatch.setenv("AZURE_TENANT_ID", "88888888-8888-8888-8888-888888888888")
    monkeypatch.setenv("SAMPLE_QUEUE_NAME", state["plan"]["queueName"])
    monkeypatch.setenv(
        "LLM_VALIDATION_PROJECT_ENDPOINT",
        "https://validator.services.ai.azure.com/api/projects/test",
    )
    return state


def test_shared_job_accepts_the_queue_plan_and_sample_bindings(tmp_path, live_job_state):
    path = tmp_path / "deployment-state.json"
    path.write_text(json.dumps(live_job_state), encoding="utf-8")
    assert load_live_test_state(path) == live_job_state


def test_shared_job_rejects_duplicate_selection(tmp_path, live_job_state):
    path = tmp_path / "deployment-state.json"
    tests = live_job_state["plan"]["selectedTests"]
    live_job_state["plan"]["selectedTests"] = [tests[0], tests[0]]
    path.write_text(json.dumps(live_job_state), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate sample tests"):
        load_live_test_state(path)


def test_shared_job_normalizes_pytest_node_ids_from_repository_root(tmp_path):
    package_root = tmp_path / "sdk" / "ai" / "azure-ai-projects"
    path = package_root / "tests" / "samples" / "test_samples.py"
    node_id = (
        "sdk/ai/azure-ai-projects/tests/samples/test_samples.py::"
        "TestSamples::test_agent_tools_samples[sample_agent_ai_search]"
    )
    assert normalize_collected_node(path, node_id, package_root) == (
        "tests/samples/test_samples.py::" "TestSamples::test_agent_tools_samples[sample_agent_ai_search]"
    )


def test_command_executes_pytest_live_without_recording():
    state = ready_state()
    original = deepcopy(state)
    command = build_command(state, Path("results.xml"))
    assert command[1:3] == ["-m", "pytest"]
    assert state["plan"]["selectedTests"][0]["node_id"] in command
    assert "--azure-test-run-live=true" in command
    assert "--azure-skip-live-recording=true" in command
    assert command[command.index("-p") + 1] == "sample_ci_attachments"
    assert "junit_logging=system-out" in command
    assert "junit_log_passing_tests=true" in command
    assert "--capture=fd" in command
    assert "log_cli=false" in command
    assert "addopts=" in command
    assert "-s" not in command
    assert f"--sample-attachments-dir={Path('results.xml').resolve().parent / 'attachments'}" in command
    assert "--foundry-model-name=gpt-4.1" in command
    assert not any(argument.startswith("--azure-tenant-id") for argument in command)
    assert not any("llm-validation-project-endpoint" in argument for argument in command)
    assert "--mcp-project-connection-id=/subscriptions/example/connections/mcp" in command
    assert state == original


def test_function_deployment_outputs_become_live_sample_options():
    state = ready_state()
    environment = {
        "FUNCTION_APP_NAME": "example-function",
        "FUNCTION_APP_URL": "https://example-function.azurewebsites.net",
        "STORAGE_INPUT_QUEUE_NAME": "weather-input-queue",
        "STORAGE_OUTPUT_QUEUE_NAME": "weather-output-queue",
        "STORAGE_QUEUE_SERVICE_ENDPOINT": "https://example.queue.core.windows.net",
    }
    state["plan"]["environmentBindings"].extend(environment)
    state["environment"].update(environment)
    command = build_command(state, Path("results.xml"))
    for name, value in environment.items():
        assert f"--{name.lower().replace('_', '-')}={value}" in command


@pytest.mark.parametrize("status", ["Provisioning", "CleanupRequested", "CleanedUp", "Failed", None])
def test_incomplete_provisioning_is_rejected(status):
    state = ready_state()
    state["status"] = status
    with pytest.raises(ValueError, match="provisioning must complete"):
        build_command(state, Path("results.xml"))


def test_no_tests_never_falls_back_to_running_everything():
    state = ready_state()
    state["plan"]["selectedTests"] = []
    with pytest.raises(ValueError, match="Only collected"):
        build_command(state, Path("results.xml"))


@pytest.mark.parametrize("node", ["tests/test_base.py", "-k", "--collect-only", "test_anything", "test\nnext"])
def test_nodes_cannot_be_pytest_options_or_other_tests(node):
    state = ready_state()
    state["plan"]["selectedTests"][0]["node_id"] = node
    with pytest.raises(ValueError, match="Only collected"):
        build_command(state, Path("results.xml"))


def test_async_sample_node_is_preserved():
    state = ready_state()
    node = "tests/samples/test_samples_async.py::TestSamplesAsync::test_agent_tools_samples_async[sample_mcp_async]"
    state["plan"]["selectedTests"][0]["node_id"] = node
    assert node in build_command(state, Path("results.xml"))


@pytest.mark.parametrize(
    "key",
    [
        "MCP_GITHUB_PAT",
        "PROJ_CONN_OPEN_API_KEY",
        "LLM_VALIDATION_PROJECT_ENDPOINT",
        "PROJ_CONN_MCP_KEY",
        "UNKNOWN_SETTING",
    ],
)
def test_unexpected_or_secret_bindings_cannot_become_cli_options(key):
    state = ready_state()
    state["environment"][key] = "do-not-log-this"
    with pytest.raises(ValueError, match="only the expected non-secret"):
        build_command(state, Path("results.xml"))


def test_binding_declared_by_the_plan_becomes_a_cli_option():
    state = ready_state()
    state["plan"]["environmentBindings"].append("NEW_RESOURCE_ENDPOINT")
    state["environment"]["NEW_RESOURCE_ENDPOINT"] = "https://example.invalid/new"
    assert "--new-resource-endpoint=https://example.invalid/new" in build_command(state, Path("results.xml"))


@pytest.mark.parametrize("name", ["MCP_PROJECT_CONNECTION_ID", "FOUNDRY_MODEL_NAME"])
def test_every_declared_binding_must_be_produced(name):
    state = ready_state()
    state["environment"][name] = ""
    with pytest.raises(ValueError, match="only the expected non-secret"):
        build_command(state, Path("results.xml"))


@pytest.mark.parametrize(
    "bindings",
    [None, [], ["FOUNDRY_MODEL_NAME"], "FOUNDRY_MODEL_NAME", ["lowercase", "AZURE_SUBSCRIPTION_ID"]],
)
def test_plan_must_declare_valid_bindings(bindings):
    state = ready_state()
    if bindings is None:
        del state["plan"]["environmentBindings"]
    else:
        state["plan"]["environmentBindings"] = bindings
    with pytest.raises(ValueError, match="must list its environment bindings"):
        build_command(state, Path("results.xml"))


@pytest.mark.parametrize(
    "name", ["MCP_GITHUB_PAT", "PROJ_CONN_OPEN_API_KEY", "PROJ_CONN_MCP_KEY", "ACCESS_TOKEN", "DB_PASSWORD"]
)
def test_plan_cannot_declare_secret_looking_bindings(name):
    state = ready_state()
    state["plan"]["environmentBindings"].append(name)
    state["environment"][name] = "do-not-log-this"
    with pytest.raises(ValueError, match="secret-looking"):
        build_command(state, Path("results.xml"))


@pytest.fixture
def readiness_probe(monkeypatch):
    import azure.ai.projects
    import azure.identity

    client = SimpleNamespace(agents=SimpleNamespace(list=Mock(return_value=iter(()))))
    monkeypatch.setattr(azure.identity, "AzureCliCredential", lambda: nullcontext(object()))
    monkeypatch.setattr(azure.ai.projects, "AIProjectClient", lambda *_args: nullcontext(client))
    clock = [0.0]
    monkeypatch.setattr(run_samples.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(run_samples.time, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    return client, clock


def readiness_error(status, code, message):
    from azure.core.exceptions import HttpResponseError

    response = Mock(status_code=status, reason="Readiness error")
    response.text.return_value = json.dumps({"error": {"code": code, "message": message}})
    return HttpResponseError(response=response)


AGENT_INDEX_TIMEOUT = (
    "Listing agents timed out after 8s while reading the agent index. "
    "This usually indicates the project's bring-your-own Cosmos DB endpoint is unreachable or misconfigured."
)


def test_agent_index_timeout_is_retried_before_sample_starts(readiness_probe, capsys):
    client, clock = readiness_probe
    error = readiness_error(400, "invalid_configuration", AGENT_INDEX_TIMEOUT)
    client.agents.list.side_effect = [error, iter(())]
    wait_for_project("https://example.services.ai.azure.com/api/projects/test", timeout=30)
    assert client.agents.list.call_count == 2
    assert clock[0] == 10
    assert "agent-index-timeout" in capsys.readouterr().out


@pytest.mark.parametrize("status", [403, 404, 409, 429, 500, 502, 503, 504])
def test_existing_propagation_errors_are_still_retried(readiness_probe, status):
    client, _ = readiness_probe
    client.agents.list.side_effect = [readiness_error(status, "Pending", "Not ready"), iter(())]
    wait_for_project("https://example.services.ai.azure.com/api/projects/test", timeout=30)
    assert client.agents.list.call_count == 2


@pytest.mark.parametrize(
    "status,code,message",
    [
        (400, "invalid_configuration", "The Cosmos DB connection is missing."),
        (400, "invalid_configuration", "Invalid model configuration."),
        (400, "BadRequest", AGENT_INDEX_TIMEOUT),
        (401, "Unauthorized", "Credentials are invalid."),
    ],
)
def test_unrelated_configuration_and_authentication_errors_fail_fast(readiness_probe, status, code, message):
    client, clock = readiness_probe
    error = readiness_error(status, code, message)
    client.agents.list.side_effect = error
    with pytest.raises(type(error)) as failure:
        wait_for_project("https://example.services.ai.azure.com/api/projects/test", timeout=30)
    assert failure.value is error
    assert client.agents.list.call_count == 1
    assert clock[0] == 0


def test_persistent_agent_index_timeout_is_bounded_and_does_not_start_pytest(readiness_probe, monkeypatch):
    client, clock = readiness_probe
    client.agents.list.side_effect = readiness_error(400, "invalid_configuration", AGENT_INDEX_TIMEOUT)
    sample_process = Mock(side_effect=AssertionError("Samples must not run before readiness succeeds."))
    monkeypatch.setattr(run_samples.subprocess, "run", sample_process)
    with pytest.raises(TimeoutError, match="Project readiness did not succeed"):
        wait_for_project("https://example.services.ai.azure.com/api/projects/test", timeout=15)
    assert client.agents.list.call_count == 2
    assert clock[0] == 15
    sample_process.assert_not_called()


def test_readiness_probe_limits_the_read_request(readiness_probe):
    client, _ = readiness_probe
    wait_for_project("https://example.services.ai.azure.com/api/projects/test")
    client.agents.list.assert_called_once_with(limit=1, connection_timeout=10, read_timeout=30, retry_total=0)


@pytest.mark.parametrize(
    "value",
    [
        "",
        "$(LLM_VALIDATION_PROJECT_ENDPOINT)",
        "https://example.services.ai.azure.com",
        "http://example.services.ai.azure.com/api/projects/validator",
        "https://example.services.ai.azure.com/api/projects/validator?token=do-not-log",
        " https://example.services.ai.azure.com/api/projects/validator",
    ],
)
def test_external_validation_endpoint_is_required_without_echoing_invalid_values(monkeypatch, value):
    monkeypatch.setenv("LLM_VALIDATION_PROJECT_ENDPOINT", value)
    with pytest.raises(ValueError, match="pipeline environment variable") as failure:
        run_samples.require_validation_endpoint()
    assert "do-not-log" not in str(failure.value)
    assert "example.services" not in str(failure.value)


def test_endpoint_preflight_never_calls_azure_or_starts_samples(monkeypatch, capsys):
    endpoint = "https://external-validator.services.ai.azure.com/api/projects/validator"
    monkeypatch.setenv("LLM_VALIDATION_PROJECT_ENDPOINT", endpoint)
    monkeypatch.setattr(run_samples.sys, "argv", ["run_samples.py", "--check-validation-config"])
    readiness = Mock(side_effect=AssertionError("Configuration preflight must not call Azure."))
    sample_process = Mock(side_effect=AssertionError("Configuration preflight must not start pytest."))
    monkeypatch.setattr(run_samples, "wait_for_project", readiness)
    monkeypatch.setattr(run_samples.subprocess, "run", sample_process)
    assert run_samples.main() == 0
    assert endpoint not in capsys.readouterr().out
    readiness.assert_not_called()
    sample_process.assert_not_called()


def test_external_validation_endpoint_is_env_only_in_real_runner_invocation(tmp_path, monkeypatch):
    endpoint = "https://external-validator.services.ai.azure.com/api/projects/validator"
    state = ready_state()
    state_path = tmp_path / "state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")
    junit = tmp_path / "results.xml"
    monkeypatch.setenv("LLM_VALIDATION_PROJECT_ENDPOINT", endpoint)
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", state["subscriptionId"])
    monkeypatch.setenv("AZURE_TENANT_ID", state["tenantId"])
    monkeypatch.setenv("SAMPLE_QUEUE_NAME", "q1")
    monkeypatch.setenv("SYSTEM_ACCESSTOKEN", "unit-test-ado-token")
    monkeypatch.setenv("MCP_GITHUB_PAT", "github_pat_unit_test_placeholder")
    monkeypatch.setenv("PROJ_CONN_OPEN_API_KEY", "unit-test-openapi-key")
    monkeypatch.setattr(run_samples.sys, "argv", ["run_samples.py", "--state", str(state_path), "--junit", str(junit)])
    monkeypatch.setattr(run_samples, "wait_for_project", Mock())
    process = Mock(return_value=SimpleNamespace(returncode=0))
    monkeypatch.setattr(run_samples.subprocess, "run", process)
    assert run_samples.main() == 0
    command = process.call_args.args[0]
    environment = process.call_args.kwargs["env"]
    assert environment["LLM_VALIDATION_PROJECT_ENDPOINT"] == endpoint
    assert environment["AZURE_SUBSCRIPTION_ID"] == state["subscriptionId"]
    assert environment["AZURE_TENANT_ID"] == state["tenantId"]
    assert environment["AZURE_TEST_USE_CLI_AUTH"] == "true"
    assert environment["AZURE_TOKEN_CREDENTIALS"] == "AzureCliCredential"
    assert environment["PYTHON_DOTENV_DISABLED"] == "true"
    assert set(json.loads(environment["AZURE_AI_PROJECTS_TEST_ENVIRONMENT_NAMES"])) == set(
        state["plan"]["environmentBindings"]
    )
    assert "MCP_GITHUB_PAT" not in environment
    assert "PROJ_CONN_OPEN_API_KEY" not in environment
    assert "SYSTEM_ACCESSTOKEN" not in environment
    assert all(endpoint not in argument and "llm-validation-project-endpoint" not in argument for argument in command)
    assert endpoint not in state_path.read_text(encoding="utf-8")
    assert state["environment"] == ready_state()["environment"]


@pytest.mark.parametrize("binding", ["state", "plan", "environment"])
@pytest.mark.parametrize(
    "key,variable,label",
    [("subscriptionId", "AZURE_SUBSCRIPTION_ID", "subscription"), ("tenantId", "AZURE_TENANT_ID", "tenant")],
)
def test_runner_rejects_target_mismatch_without_falling_back(binding, key, variable, label):
    state = ready_state()
    changed = state if binding == "state" else state[binding]
    changed[variable if binding == "environment" else key] = "11111111-1111-1111-1111-111111111111"
    with pytest.raises(ValueError, match=f"same explicit {label}"):
        build_command(state, Path("results.xml"))


@pytest.mark.parametrize("value", ["", "$(AZURE_SUBSCRIPTION_ID)", "invalid-subscription", None, 12345])
@pytest.mark.parametrize("key,label", [("subscriptionId", "subscription"), ("tenantId", "tenant")])
def test_runner_rejects_missing_or_invalid_target(value, key, label):
    state = ready_state()
    state[key] = value
    with pytest.raises(ValueError, match=f"same explicit {label}"):
        build_command(state, Path("results.xml"))


@pytest.mark.parametrize("variable", ["AZURE_SUBSCRIPTION_ID", "AZURE_TENANT_ID"])
def test_runner_ignores_library_target_and_uses_the_deployment_state(tmp_path, monkeypatch, variable):
    state = ready_state()
    state_path = tmp_path / "state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")
    monkeypatch.setenv("LLM_VALIDATION_PROJECT_ENDPOINT", "https://example.services.ai.azure.com/api/projects/test")
    monkeypatch.setenv("AZURE_SUBSCRIPTION_ID", state["subscriptionId"])
    monkeypatch.setenv("AZURE_TENANT_ID", state["tenantId"])
    monkeypatch.setenv("SAMPLE_QUEUE_NAME", "q1")
    monkeypatch.setenv(variable, "11111111-1111-1111-1111-111111111111")
    monkeypatch.setattr(
        run_samples.sys, "argv", ["run_samples.py", "--state", str(state_path), "--junit", str(tmp_path / "result.xml")]
    )
    monkeypatch.setattr(run_samples, "wait_for_project", Mock())
    process = Mock(return_value=SimpleNamespace(returncode=0))
    monkeypatch.setattr(run_samples.subprocess, "run", process)
    assert run_samples.main() == 0
    environment = process.call_args.kwargs["env"]
    assert environment["AZURE_SUBSCRIPTION_ID"] == state["subscriptionId"]
    assert environment["AZURE_TENANT_ID"] == state["tenantId"]


@pytest.mark.parametrize("queue", ["q2", "", "$(QueueName)", "q5"])
def test_runner_rejects_sibling_queue_before_readiness(tmp_path, monkeypatch, queue):
    state = ready_state()
    state_path = tmp_path / "state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")
    monkeypatch.setenv("LLM_VALIDATION_PROJECT_ENDPOINT", "https://example.services.ai.azure.com/api/projects/test")
    monkeypatch.setenv("SAMPLE_QUEUE_NAME", queue)
    monkeypatch.setattr(
        run_samples.sys, "argv", ["run_samples.py", "--state", str(state_path), "--junit", str(tmp_path / "result.xml")]
    )
    readiness = Mock()
    process = Mock()
    monkeypatch.setattr(run_samples, "wait_for_project", readiness)
    monkeypatch.setattr(run_samples.subprocess, "run", process)
    with pytest.raises(ValueError, match="SAMPLE_QUEUE_NAME"):
        run_samples.main()
    readiness.assert_not_called()
    process.assert_not_called()
