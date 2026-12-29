# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# cspell:ignore ispytest
"""Offline regression of CLI-mode conftest configuration without loading service fixtures."""

import ast
import json
import os
from pathlib import Path
import sys
import re
from types import SimpleNamespace

import pytest


@pytest.fixture(autouse=True)
def isolated_configuration_environment(monkeypatch):
    monkeypatch.delenv("AZURE_AI_PROJECTS_TEST_ENVIRONMENT_NAMES", raising=False)
    monkeypatch.setenv("FOUNDRY_MODEL_NAME", "fixture-model")
    monkeypatch.setenv("LLM_VALIDATION_PROJECT_ENDPOINT", "fixture-endpoint")


class FakePluginManager:
    def __init__(self):
        self.plugins = {}

    def has_plugin(self, name):
        return name in self.plugins

    def register(self, plugin, name):
        self.plugins[name] = plugin


def live_test_config(attachments_dir="attachments", junit_logging="system-out"):
    options = {"sample_attachments_dir": attachments_dir}
    return SimpleNamespace(getoption=options.get, getini={"junit_logging": junit_logging}.get)


def load_cli_environment_hooks(live_test_state=None):
    """Load the real option registry and hooks without importing proxy fixtures or dotenv."""
    path = Path(__file__).resolve().parents[2] / "conftest.py"
    module = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    hooks = [
        node
        for node in module.body
        if (
            isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "_CLI_ENV_OPTIONS" for target in node.targets)
        )
        or (
            isinstance(node, ast.FunctionDef)
            and node.name
            in {"_get_ci_environment_options", "_has_cli_env_options", "pytest_addoption", "pytest_configure"}
        )
    ]
    namespace = {
        "os": os,
        "sys": sys,
        "json": json,
        "re": re,
        "Path": Path,
        "pytest": pytest,
        "_CLI_ENV_MODE": live_test_state is None,
        "_LIVE_TEST_STATE_PATH": None if live_test_state is None else "state.json",
        "_LIVE_TEST_NODES": set(),
        "_LIVE_TEST_PASSED": set(),
        "_import_live_test_job": lambda: SimpleNamespace(load_live_test_state=lambda _path: live_test_state),
        "_import_sample_ci_module": lambda name: SimpleNamespace(__name__=name),
        "_SERVICE_PREPARER_DEFAULTS": {
            "llm_validation_project_endpoint": "https://sanitized.services.ai.azure.com/api/projects/sanitized",
            "foundry_model_name": "sanitized-model",
        },
    }
    exec(compile(ast.Module(body=hooks, type_ignores=[]), str(path), "exec"), namespace)
    return namespace


def test_future_resource_binding_is_registered_without_a_python_option_mapping(monkeypatch):
    monkeypatch.setenv("AZURE_AI_PROJECTS_TEST_ENVIRONMENT_NAMES", '["NEW_RESOURCE_ENDPOINT"]')
    hooks = load_cli_environment_hooks()
    parser = pytest.Parser(_ispytest=True)
    hooks["pytest_addoption"](parser, FakePluginManager())
    options = vars(parser.parse(["--new-resource-endpoint=https://example.invalid/new"]))
    hooks["pytest_configure"](SimpleNamespace(getoption=options.get))
    assert os.environ["NEW_RESOURCE_ENDPOINT"] == "https://example.invalid/new"


def test_only_preparer_options_and_mode_flags_are_registered_without_dynamic_names():
    hooks = load_cli_environment_hooks()
    assert set(hooks["_CLI_ENV_OPTIONS"]) == set(hooks["_SERVICE_PREPARER_DEFAULTS"]) | {
        "azure_test_run_live",
        "azure_skip_live_recording",
    }


@pytest.mark.parametrize("existing", [None, "existing-endpoint"])
def test_dynamic_options_do_not_inject_sanitized_defaults(monkeypatch, existing):
    monkeypatch.setenv("AZURE_AI_PROJECTS_TEST_ENVIRONMENT_NAMES", '["NEW_RESOURCE_ENDPOINT"]')
    if existing is None:
        monkeypatch.delenv("NEW_RESOURCE_ENDPOINT", raising=False)
    else:
        monkeypatch.setenv("NEW_RESOURCE_ENDPOINT", existing)
    hooks = load_cli_environment_hooks()
    parser = pytest.Parser(_ispytest=True)
    hooks["pytest_addoption"](parser, FakePluginManager())
    options = vars(parser.parse([]))
    hooks["pytest_configure"](SimpleNamespace(getoption=options.get))
    assert os.environ.get("NEW_RESOURCE_ENDPOINT") == existing
    assert "new_resource_endpoint" not in hooks["_SERVICE_PREPARER_DEFAULTS"]


@pytest.mark.parametrize("names", ['["ACCESS_TOKEN"]', '["lowercase"]', '{"NAME": "value"}', "[123]", "not-json"])
def test_invalid_dynamic_option_names_fail_explicitly(monkeypatch, names):
    monkeypatch.setenv("AZURE_AI_PROJECTS_TEST_ENVIRONMENT_NAMES", names)
    with pytest.raises(ValueError):
        load_cli_environment_hooks()


def configure_cli_environment(values):
    namespace = load_cli_environment_hooks()
    namespace["pytest_configure"](SimpleNamespace(getoption=values.get))


@pytest.mark.parametrize("separator", ["-", "_"])
def test_function_cli_options_are_registered_and_applied(separator, monkeypatch):
    environment = {
        "FUNCTION_APP_NAME": "example-function",
        "FUNCTION_APP_URL": "https://example-function.azurewebsites.net",
        "STORAGE_INPUT_QUEUE_NAME": "weather-input-queue",
        "STORAGE_OUTPUT_QUEUE_NAME": "weather-output-queue",
        "STORAGE_QUEUE_SERVICE_ENDPOINT": "https://example.queue.core.windows.net",
    }
    monkeypatch.setenv("AZURE_AI_PROJECTS_TEST_ENVIRONMENT_NAMES", json.dumps(list(environment)))
    hooks = load_cli_environment_hooks()
    parser = pytest.Parser(_ispytest=True)
    hooks["pytest_addoption"](parser, FakePluginManager())
    arguments = [f"--{name.lower().replace('_', separator)}={value}" for name, value in environment.items()]
    for name in environment:
        monkeypatch.setenv(name, "old-value")
    monkeypatch.setattr(sys, "argv", ["pytest", *arguments])
    assert hooks["_has_cli_env_options"]()
    options = vars(parser.parse(arguments))
    hooks["pytest_configure"](SimpleNamespace(getoption=options.get))
    for name, value in environment.items():
        assert os.environ[name] == value


def test_secret_endpoint_is_not_overwritten_by_preparer_default(monkeypatch):
    endpoint = "https://external-validator.services.ai.azure.com/api/projects/validator"
    monkeypatch.setenv("LLM_VALIDATION_PROJECT_ENDPOINT", endpoint)
    configure_cli_environment({"foundry_model_name": "gpt-4.1"})
    assert os.environ["LLM_VALIDATION_PROJECT_ENDPOINT"] == endpoint
    assert os.environ["FOUNDRY_MODEL_NAME"] == "gpt-4.1"


def test_explicit_local_cli_option_still_has_precedence(monkeypatch):
    monkeypatch.setenv("LLM_VALIDATION_PROJECT_ENDPOINT", "existing-env-value")
    configure_cli_environment({"llm_validation_project_endpoint": "explicit-cli-value"})
    assert os.environ["LLM_VALIDATION_PROJECT_ENDPOINT"] == "explicit-cli-value"


def test_playback_default_remains_available_without_secret(monkeypatch):
    monkeypatch.delenv("LLM_VALIDATION_PROJECT_ENDPOINT", raising=False)
    configure_cli_environment({})
    assert (
        os.environ["LLM_VALIDATION_PROJECT_ENDPOINT"]
        == "https://sanitized.services.ai.azure.com/api/projects/sanitized"
    )


def test_other_unspecified_options_still_use_preparer_defaults():
    configure_cli_environment({})
    assert os.environ["FOUNDRY_MODEL_NAME"] == "sanitized-model"


def test_live_test_state_fills_only_missing_preparer_keys(monkeypatch):
    monkeypatch.delenv("LLM_VALIDATION_PROJECT_ENDPOINT", raising=False)
    state = {
        "environment": {"FOUNDRY_MODEL_NAME": "gpt-5.2"},
        "plan": {"selectedTests": [{"node_id": "tests/samples/test_samples.py::TestSamples::test_a"}]},
    }
    hooks = load_cli_environment_hooks(live_test_state=state)
    hooks["pytest_configure"](live_test_config())
    assert os.environ["FOUNDRY_MODEL_NAME"] == "gpt-5.2"
    assert (
        os.environ["LLM_VALIDATION_PROJECT_ENDPOINT"]
        == "https://sanitized.services.ai.azure.com/api/projects/sanitized"
    )
    assert hooks["_LIVE_TEST_NODES"] == {"tests/samples/test_samples.py::TestSamples::test_a"}


def test_live_test_state_registers_attachment_plugin_without_pythonpath():
    hooks = load_cli_environment_hooks(live_test_state={})
    pluginmanager = FakePluginManager()
    hooks["pytest_addoption"](pytest.Parser(_ispytest=True), pluginmanager)
    assert pluginmanager.plugins["sample_ci_attachments"].__name__ == "sample_ci_attachments"
    existing = pluginmanager.plugins["sample_ci_attachments"]
    hooks["pytest_addoption"](pytest.Parser(_ispytest=True), pluginmanager)
    assert pluginmanager.plugins["sample_ci_attachments"] is existing


def test_cli_mode_does_not_register_attachment_plugin():
    pluginmanager = FakePluginManager()
    load_cli_environment_hooks()["pytest_addoption"](pytest.Parser(_ispytest=True), pluginmanager)
    assert not pluginmanager.plugins


@pytest.mark.parametrize("config", [live_test_config(attachments_dir=None), live_test_config(junit_logging="no")])
def test_live_test_state_requires_attachment_options(config):
    state = {"environment": {}, "plan": {"selectedTests": []}}
    hooks = load_cli_environment_hooks(live_test_state=state)
    with pytest.raises(pytest.UsageError, match="sample log attachments"):
        hooks["pytest_configure"](config)
