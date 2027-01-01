# pylint: disable=line-too-long,useless-suppression
# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------

# Register MIME types before any other imports to ensure consistent Content-Type detection
# across Windows, macOS, and Linux when uploading files in tests
import mimetypes

mimetypes.add_type("text/csv", ".csv")
mimetypes.add_type("text/markdown", ".md")

import importlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict
import pytest
from dotenv import find_dotenv, load_dotenv
from devtools_testutils import (
    remove_batch_sanitizers,
    add_general_regex_sanitizer as _add_general_regex_sanitizer,
    add_header_regex_sanitizer,
    add_body_regex_sanitizer,
    add_body_string_sanitizer,
    add_body_key_sanitizer,
    add_remove_header_sanitizer,
    add_general_string_sanitizer,
    is_live,
)
from devtools_testutils.proxy_startup import test_proxy
from test_base import envVars
from sanitizer_conditions import uri_condition

_SERVICE_PREPARER_DEFAULTS = {key.value: value for key, value in envVars.items()}


def add_general_regex_sanitizer(*, regex: str, value: str, condition: Dict[str, str], **kwargs: Any) -> None:
    """Add a general regex sanitizer that is always scoped by a Test Proxy condition.

    :keyword regex: The regex to match.
    :paramtype regex: str
    :keyword value: The replacement value.
    :paramtype value: str
    :keyword condition: The Test Proxy condition, normally from ``uri_condition(...)``.
    :paramtype condition: dict[str, str]
    """
    if not condition or not condition.get("uriRegex"):
        raise ValueError("add_general_regex_sanitizer requires a condition with a non-empty 'uriRegex'.")
    _add_general_regex_sanitizer(regex=regex, value=value, condition=condition, **kwargs)


def _get_ci_environment_options():
    names = json.loads(os.environ.get("AZURE_AI_PROJECTS_TEST_ENVIRONMENT_NAMES", "[]"))
    if not isinstance(names, list) or any(
        not isinstance(name, str)
        or not re.fullmatch(r"[A-Z][A-Z0-9_]*", name)
        or {"PAT", "SECRET", "KEY", "TOKEN", "PASSWORD", "CREDENTIAL", "CREDENTIALS"} & set(name.split("_"))
        for name in names
    ):
        raise ValueError("CI environment option names must be a list of non-secret uppercase bindings.")
    return {name.lower(): name for name in names}


_CLI_ENV_OPTIONS = {
    **_get_ci_environment_options(),
    **{option_name: option_name.upper() for option_name in _SERVICE_PREPARER_DEFAULTS},
    "azure_test_run_live": "AZURE_TEST_RUN_LIVE",
    "azure_skip_live_recording": "AZURE_SKIP_LIVE_RECORDING",
}


def _has_cli_env_options() -> bool:
    option_names = {f"--{option_name}" for option_name in _CLI_ENV_OPTIONS} | {
        f"--{option_name.replace('_', '-')}" for option_name in _CLI_ENV_OPTIONS
    }
    return any(argument.split("=", 1)[0] in option_names for argument in sys.argv[1:])


_CLI_ENV_MODE = _has_cli_env_options()
_LIVE_TEST_STATE_PATH = os.environ.get("AZURE_AI_PROJECTS_LIVE_TEST_STATE")
_LIVE_TEST_NODES = set()
_LIVE_TEST_PASSED = set()
if _CLI_ENV_MODE or _LIVE_TEST_STATE_PATH is not None:
    os.environ["PYTHON_DOTENV_DISABLED"] = "true"
elif not load_dotenv(find_dotenv(), override=True):
    print("Did not find a .env file. Using default environment variable values for tests.")


def pytest_addoption(parser, pluginmanager):
    group = parser.getgroup("azure-ai-projects environment")
    for option_name in _CLI_ENV_OPTIONS:
        group.addoption(
            f"--{option_name}",
            f"--{option_name.replace('_', '-')}",
            dest=option_name,
            help=f"Set the {option_name.upper()} environment variable.",
        )
    # azpysdk drops PYTHONPATH before starting pytest, so `-p sample_ci_attachments` cannot import the plugin there.
    if _LIVE_TEST_STATE_PATH is not None and not pluginmanager.has_plugin("sample_ci_attachments"):
        pluginmanager.register(_import_sample_ci_module("sample_ci_attachments"), "sample_ci_attachments")


def _import_sample_ci_module(name):
    # The sample CI modules are not on sys.path when pytest runs from the package root.
    ci_dir = str(Path(__file__).resolve().parent / "samples" / "ci")
    if ci_dir not in sys.path:
        sys.path.insert(0, ci_dir)
    return importlib.import_module(name)


def _import_live_test_job():
    return _import_sample_ci_module("live_test_job")


def pytest_configure(config):
    global _LIVE_TEST_NODES
    _LIVE_TEST_PASSED.clear()
    if _LIVE_TEST_STATE_PATH is not None:
        load_live_test_state = _import_live_test_job().load_live_test_state

        try:
            state = load_live_test_state(Path(_LIVE_TEST_STATE_PATH))
            os.environ.update(state["environment"])
            _LIVE_TEST_NODES = {test["node_id"] for test in state["plan"]["selectedTests"]}
        except (KeyError, OSError, TypeError, ValueError) as error:
            raise pytest.UsageError(f"Invalid Foundry live-test deployment state: {error}") from None
        # Without these options the run passes but silently publishes no API/print log attachments.
        if not config.getoption("sample_attachments_dir") or config.getini("junit_logging") != "system-out":
            raise pytest.UsageError(
                "Foundry live tests require PYTEST_ADDOPTS with --sample-attachments-dir and "
                "-o junit_logging=system-out to publish sample log attachments."
            )
        # Live EnvironmentVariableLoader requires every key a test declares, including ones the selected sample never uses.
        for option_name, default in _SERVICE_PREPARER_DEFAULTS.items():
            os.environ.setdefault(option_name.upper(), default)

    if not _CLI_ENV_MODE:
        return

    for option_name, environment_variable in _CLI_ENV_OPTIONS.items():
        value = config.getoption(option_name)
        if value is None:
            value = _SERVICE_PREPARER_DEFAULTS.get(option_name)
        if value is not None:
            os.environ[environment_variable] = value


def pytest_collection_modifyitems(config, items):
    if _LIVE_TEST_STATE_PATH is not None:
        normalize_collected_node = _import_live_test_job().normalize_collected_node

        package_root = Path(__file__).resolve().parents[1]
        selected, seen, deselected = [], set(), []
        for item in items:
            node_id = normalize_collected_node(Path(item.path), item.nodeid, package_root)
            if node_id in _LIVE_TEST_NODES:
                selected.append(item)
                seen.add(node_id)
            else:
                deselected.append(item)
        if seen != _LIVE_TEST_NODES or len(selected) != len(_LIVE_TEST_NODES):
            raise pytest.UsageError("The queue deployment plan must match exactly the collected sample tests.")
        config.hook.pytest_deselected(items=deselected)
        items[:] = selected

    if os.environ.get("AZURE_TEST_RUN_LIVE") == "true":
        return
    for item in items:
        path = item.fspath.strpath
        if "tests\\evaluation" in path or "tests/evaluation" in path:
            # test_human_evaluations.py is a pure unit test with no Microsoft Foundry
            # dependency, so it must keep running in the PR pipeline.
            if "test_human_evaluations" in os.path.basename(path):
                continue
            item.add_marker(
                pytest.mark.skip(
                    reason="Skip running Evaluations tests in PR pipeline until we can sort out the failures related to Microsoft Foundry project settings"
                )
            )


def pytest_runtest_logreport(report):
    if _LIVE_TEST_STATE_PATH is None or report.when != "call" or not report.passed:
        return
    matched = [node for node in _LIVE_TEST_NODES if report.nodeid.endswith(node)]
    if len(matched) == 1:
        _LIVE_TEST_PASSED.add(matched[0])


def pytest_sessionfinish(session):
    if _LIVE_TEST_STATE_PATH is None or session.config.option.collectonly:
        return
    missing = _LIVE_TEST_NODES - _LIVE_TEST_PASSED
    if not missing:
        return
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.write_sep("=", "selected live samples did not all pass")
        for node in sorted(missing):
            reporter.write_line(node)
    session.exitstatus = pytest.ExitCode.TESTS_FAILED


class SanitizedValues:
    SUBSCRIPTION_ID = "00000000-0000-0000-0000-000000000000"
    RESOURCE_GROUP_NAME = "sanitized-resource-group-name"
    ACCOUNT_NAME = "sanitized-account-name"
    PROJECT_NAME = "sanitized-project-name"
    COMPONENT_NAME = "sanitized-component-name"
    AGENT_NAME = "sanitized-agent-name"
    API_KEY = "sanitized-api-key"
    MODEL_DEPLOYMENT_NAME = "sanitized-model-deployment-name"


@pytest.fixture(scope="session")
def sanitized_values():
    return {
        "subscription_id": f"{SanitizedValues.SUBSCRIPTION_ID}",
        "resource_group_name": f"{SanitizedValues.RESOURCE_GROUP_NAME}",
        "project_name": f"{SanitizedValues.PROJECT_NAME}",
        "account_name": f"{SanitizedValues.ACCOUNT_NAME}",
        "component_name": f"{SanitizedValues.COMPONENT_NAME}",
        "agent_name": f"{SanitizedValues.AGENT_NAME}",
        "api_key": f"{SanitizedValues.API_KEY}",
        "model_deployment_name": f"{SanitizedValues.MODEL_DEPLOYMENT_NAME}",
    }


# From: https://github.com/Azure/azure-sdk-for-python/blob/main/doc/dev/tests.md#start-the-test-proxy-server
# autouse=True will trigger this fixture on each pytest run, even if it's not explicitly used by a test method
# test_proxy auto-starts the test proxy
# patch_sleep and patch_async_sleep streamline tests by disabling wait times during LRO polling
@pytest.fixture(scope="session", autouse=True)
def start_proxy(test_proxy):
    return


@pytest.fixture
def sanitizer_configuration():
    """Expose this package's sanitizer setup without importing a conftest module."""
    return add_sanitizers.__wrapped__


def add_agent_insights_sanitizers() -> None:
    add_general_regex_sanitizer(
        regex=r"\bmonitor_[0-9a-f-]{32,36}\b",
        value="monitor_00000000000000000000000000000000",
        condition=uri_condition(
            "agent_insight_monitors.begin_create_run",
            "agent_insight_monitors.cancel_run",
            "agent_insight_monitors.create",
            "agent_insight_monitors.delete",
            "agent_insight_monitors.get",
            "agent_insight_monitors.get_insight",
            "agent_insight_monitors.get_run",
            "agent_insight_monitors.list",
            "agent_insight_monitors.list_insights",
            "agent_insight_monitors.list_runs",
            "agent_insight_monitors.reset",
            "agent_insight_monitors.update",
            "agent_insight_monitors.update_insight",
        ),
    )
    add_general_regex_sanitizer(
        regex=r"\brun_[0-9a-f-]{32,36}\b",
        value="run_00000000000000000000000000000000",
        condition=uri_condition(
            "agent_insight_monitors.begin_create_run",
            "agent_insight_monitors.cancel_run",
            "agent_insight_monitors.get_insight",
            "agent_insight_monitors.get_run",
            "agent_insight_monitors.list_insights",
            "agent_insight_monitors.list_runs",
            "agent_insight_monitors.update_insight",
        ),
    )
    add_general_regex_sanitizer(
        regex=r"\binsight_[0-9a-f]{24,64}\b",
        value="insight_000000000000000000000000",
        condition=uri_condition(
            "agent_insight_monitors.get_insight",
            "agent_insight_monitors.get_run",
            "agent_insight_monitors.list_insights",
            "agent_insight_monitors.list_runs",
            "agent_insight_monitors.update_insight",
        ),
    )
    add_body_key_sanitizer(
        json_path="$..trace_id",
        value="00000000000000000000000000000000",
    )
    # The Agent Insights endpoint host is the host of every request in those tests.
    add_general_regex_sanitizer(
        regex=r"https://(?:agent-insights|Sanitized)\.[a-z0-9-]+\.hyena\.infra\.ai\.azure\.com",
        value="https://sanitized-agent-insights.azure.com",
        condition=uri_condition("all"),
    )


@pytest.fixture(scope="session", autouse=True)
def add_sanitizers(test_proxy, sanitized_values):

    # Resource names in URL paths can appear in any request or response, so these apply to all traffic.
    def sanitize_url_paths():

        add_general_regex_sanitizer(
            regex=r"/subscriptions/([-\w\._\(\)]+)",
            value=sanitized_values["subscription_id"],
            group_for_replace="1",
            condition=uri_condition("all"),
        )

        add_general_regex_sanitizer(
            regex=r"/resource[gG]roups/([-\w\._\(\)]+)",
            value=sanitized_values["resource_group_name"],
            group_for_replace="1",
            condition=uri_condition("all"),
        )

        add_general_regex_sanitizer(
            regex=r"/projects/([-\w\._\(\)]+)",
            value=sanitized_values["project_name"],
            group_for_replace="1",
            condition=uri_condition("all"),
        )

        add_general_regex_sanitizer(
            regex=r"/accounts/([-\w\._\(\)]+)",
            value=sanitized_values["account_name"],
            group_for_replace="1",
            condition=uri_condition("all"),
        )

        add_general_regex_sanitizer(
            regex=r"/components/([-\w\._\(\)]+)",
            value=sanitized_values["component_name"],
            group_for_replace="1",
            condition=uri_condition("all"),
        )

    sanitize_url_paths()

    # Sanitize fine-tuning job IDs in URLs and response bodies
    add_general_regex_sanitizer(
        regex=r"ftjob-[a-f0-9]+",
        value="sanitized-ftjob-id",
        condition=uri_condition("openai.conversations", "openai.fine_tuning", "openai.responses"),
    )

    # Sanitize deployment names that are derived from job IDs (e.g., test-6158cfe2). The fine-tuning tests
    # create the deployment through ARM and then call it through the Responses API.
    add_general_regex_sanitizer(
        regex=r"test-[a-f0-9]{8}",
        value="test-ftjob-id",
        condition=uri_condition("arm", "openai.responses"),
    )

    # Sanitize file IDs in URLs and response bodies
    add_general_regex_sanitizer(
        regex=r"file-[a-f0-9]+",
        value="sanitized-file-id",
        condition=uri_condition("datasets.list", "openai.files", "openai.fine_tuning", "openai.responses"),
    )

    # Sanitize checkpoint IDs in URLs and response bodies
    add_general_regex_sanitizer(
        regex=r"ftchkpt-[a-f0-9]+",
        value="sanitized-checkpoint-id",
        condition=uri_condition("openai.fine_tuning"),
    )

    # Shared by Agent Insights and Voice Agents. Campaign tests sanitize IDs separately
    # to keep the response header and follow-up GET URL in sync.
    add_header_regex_sanitizer(
        key="Operation-Id",
        regex=r".+",
        value="00000000-0000-0000-0000-000000000000",
        condition={"uriRegex": r"^(?!.*?/telephony_campaigns(?:[/?]|$))"},
    )
    add_agent_insights_sanitizers()

    # Sanitize eval dataset names with timestamps (e.g., eval-data-2026-01-19_040648_UTC)
    add_general_regex_sanitizer(
        regex=r"eval-data-\d{4}-\d{2}-\d{2}_\d{6}_UTC",
        value="eval-data-sanitized-timestamp",
        condition=uri_condition(
            "datasets.create_or_update",
            "datasets.delete",
            "datasets.get",
            "datasets.pending_upload",
            "datasets.upload_file",
            "datasets.upload_folder",
            "openai.evals",
        ),
    )

    # Preserve distinct job/dataset names while stabilizing their timestamp/UUID suffixes.
    add_general_regex_sanitizer(
        regex=r"simulation-seed(?:-sample)?-(\d{12}-[a-f0-9]{4})",
        value="sanitized-run-id",
        group_for_replace="1",
        condition=uri_condition(
            "datasets.begin_create_generation_job",
            "datasets.create_or_update",
            "datasets.delete",
            "datasets.delete_generation_job",
            "datasets.get",
            "datasets.get_credentials",
            "datasets.get_generation_job",
            "datasets.list_generation_jobs",
            "datasets.upload_file",
            "datasets.upload_folder",
            "blob",
        ),
    )

    # Sanitize Unix timestamps in eval names (from sample_redteam_evaluations.py)
    # Pattern 1: "Red Team Agent Safety Evaluation -<timestamp>"
    add_general_regex_sanitizer(
        regex=r"Evaluation -\d{10}", value="Evaluation -SANITIZED-TS", condition=uri_condition("openai.evals")
    )
    # Pattern 2: "Eval Run for <agent_name> -<timestamp>" (agent name already sanitized)
    add_general_regex_sanitizer(
        regex=r"sanitized-agent-name -\d{10}",
        value="sanitized-agent-name -SANITIZED-TS",
        condition=uri_condition("openai.evals"),
    )

    # Sanitize per-recording random model name used by `.beta.models` sample tests.
    # Live re-recordings need a unique `<name>/<version>` namespace (Foundry's
    # asset store reserves it permanently after `delete`), so we use a random
    # suffix at recording time and normalize it here so playback URLs match.
    add_general_regex_sanitizer(
        regex=r"recsmplmdl[a-f0-9]+",
        value="recsmplmdl00000000",
        condition=uri_condition(
            "beta.models.create",
            "beta.models.delete",
            "beta.models.get",
            "beta.models.get_credentials",
            "beta.models.list",
            "beta.models.list_versions",
            "beta.models.pending_create_version",
            "beta.models.pending_upload",
            "beta.models.update",
        ),
    )

    # The storage account and container below come back from `pending_upload` and `get_credentials`,
    # and are then echoed by other operations on the same asset and by the blob uploads to the SAS URL.

    # Sanitize Foundry project-managed Azure Storage account hostnames returned
    # by `.beta.models.pending_upload` (shape: `sa<14 hex chars>.blob.core.windows.net`).
    add_general_regex_sanitizer(
        regex=r"sa[a-z0-9]{14,}\.blob\.core\.windows\.net",
        value="sanitized-storage-account.blob.core.windows.net",
        condition=uri_condition(
            "beta.evaluators.get_credentials",
            "beta.evaluators.pending_upload",
            "beta.models.create",
            "beta.models.delete",
            "beta.models.get",
            "beta.models.get_credentials",
            "beta.models.list",
            "beta.models.list_versions",
            "beta.models.pending_create_version",
            "beta.models.pending_upload",
            "beta.models.update",
            "datasets.get_credentials",
            "datasets.pending_upload",
            "datasets.upload_file",
            "datasets.upload_folder",
            "blob",
        ),
    )

    # Sanitize the per-pending-upload container name returned by Foundry
    # (shape: `<prefix>-pr-<uuid>`).
    add_general_regex_sanitizer(
        regex=r"/[a-z0-9-]+-pr-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
        value="/sanitized-pending-upload-container",
        condition=uri_condition(
            "beta.evaluators.get_credentials",
            "beta.evaluators.pending_upload",
            "beta.models.create",
            "beta.models.delete",
            "beta.models.get",
            "beta.models.get_credentials",
            "beta.models.list",
            "beta.models.list_versions",
            "beta.models.pending_create_version",
            "beta.models.pending_upload",
            "beta.models.update",
            "datasets.get_credentials",
            "datasets.pending_upload",
            "datasets.upload_file",
            "datasets.upload_folder",
            "blob",
        ),
    )

    # Sanitize SAS-token query strings returned by `pending_upload` and `get_credentials`
    # (signed URLs to a Foundry-managed Storage container) and sent with the blob uploads.
    # Connections are included because `connections.get` can return SAS credentials.
    add_general_regex_sanitizer(
        regex=r"sig=[A-Za-z0-9%]+",
        value="sig=sanitized-sas-sig",
        condition=uri_condition(
            "beta.evaluators.get_credentials",
            "beta.evaluators.pending_upload",
            "beta.models.create",
            "beta.models.get_credentials",
            "beta.models.pending_upload",
            "connections.get",
            "connections.get_default",
            "connections.list",
            "datasets.get_credentials",
            "datasets.pending_upload",
            "datasets.upload_file",
            "datasets.upload_folder",
            "blob",
        ),
    )
    add_general_regex_sanitizer(
        regex=r"skoid=[A-Fa-f0-9\-]+",
        value="skoid=00000000-0000-0000-0000-000000000000",
        condition=uri_condition(
            "beta.evaluators.get_credentials",
            "beta.evaluators.pending_upload",
            "beta.models.create",
            "beta.models.get_credentials",
            "beta.models.pending_upload",
            "connections.get",
            "connections.get_default",
            "connections.list",
            "datasets.get_credentials",
            "datasets.pending_upload",
            "datasets.upload_file",
            "datasets.upload_folder",
            "blob",
        ),
    )
    add_general_regex_sanitizer(
        regex=r"sktid=[A-Fa-f0-9\-]+",
        value="sktid=00000000-0000-0000-0000-000000000000",
        condition=uri_condition(
            "beta.evaluators.get_credentials",
            "beta.evaluators.pending_upload",
            "beta.models.create",
            "beta.models.get_credentials",
            "beta.models.pending_upload",
            "connections.get",
            "connections.get_default",
            "connections.list",
            "datasets.get_credentials",
            "datasets.pending_upload",
            "datasets.upload_file",
            "datasets.upload_folder",
            "blob",
        ),
    )

    # Sanitize `/workspaces/<name>` URL segments (some Foundry asset-store URLs
    # reference the underlying ML workspace by name, which leaks the project
    # resource name).
    add_general_regex_sanitizer(
        regex=r"/workspaces/([-\w\._\(\)]+)",
        value=sanitized_values["account_name"],
        group_for_replace="1",
        condition=uri_condition("all"),
    )

    # Sanitize Foundry `azureai://` asset URIs whose `accounts/<name>` and
    # `projects/<name>` segments embed the project resource name.
    add_general_regex_sanitizer(
        regex=r"azureai://accounts/([^/]+)/projects/([^/]+)",
        value=f"azureai://accounts/{sanitized_values['account_name']}/projects/{sanitized_values['project_name']}",
        condition=uri_condition("all"),
    )

    # Sanitize the live Foundry project's account/project names anywhere they
    # appear in URLs, headers, or bodies. Derived from the live endpoint shape
    # `https://<account>.services.ai.azure.com/api/projects/<project>` so we
    # cover trailing leaks like `<workspace>@<project>@AML/...` asset IDs and
    # `publisherId` fields that aren't matched by URL-segment sanitizers.
    _live_endpoint = os.environ.get("FOUNDRY_PROJECT_ENDPOINT") or os.environ.get("foundry_project_endpoint")
    if _live_endpoint:
        _ep_match = re.match(
            r"https?://(?P<account>[^.]+)\.[^/]+/api/projects/(?P<project>[^/?#]+)",
            _live_endpoint,
        )
        if _ep_match:
            _live_account = _ep_match.group("account")
            _live_project = _ep_match.group("project")
            # Order matters: the longer (account) name often contains the shorter
            # (project) name as a prefix; replace the longer one first.
            for _name, _placeholder in (
                (_live_account, sanitized_values["account_name"]),
                (_live_project, sanitized_values["project_name"]),
            ):
                add_general_regex_sanitizer(regex=re.escape(_name), value=_placeholder, condition=uri_condition("all"))
                add_body_string_sanitizer(target=_name, value=_placeholder)

    # Sanitize image-generation deployment name from live env when present.
    # This value is commonly emitted in request headers (for example
    # `x-ms-oai-image-generation-deployment`) and may come from either
    # upper/lowercase environment variable naming paths.
    image_generation_models = {
        value
        for value in (
            os.environ.get("IMAGE_GENERATION_MODEL_DEPLOYMENT_NAME"),
            os.environ.get("image_generation_model_deployment_name"),
        )
        if value
    }
    for image_generation_model in image_generation_models:
        add_general_regex_sanitizer(
            regex=re.escape(image_generation_model), value="sanitized-gpt-image", condition=uri_condition("all")
        )
        add_header_regex_sanitizer(
            key="x-ms-oai-image-generation-deployment",
            regex=re.escape(image_generation_model),
            value="sanitized-gpt-image",
        )
        add_body_string_sanitizer(target=image_generation_model, value="sanitized-gpt-image")

    model_deployment_names = {
        value
        for value in (
            os.environ.get("FOUNDRY_MODEL_NAME"),
            os.environ.get("foundry_model_name"),
            os.environ.get("MODEL_DEPLOYMENT_NAME"),
            os.environ.get("model_deployment_name"),
            os.environ.get("MEMORY_STORE_CHAT_MODEL_DEPLOYMENT_NAME"),
            os.environ.get("memory_store_chat_model_deployment_name"),
        )
        if value and value != sanitized_values["model_deployment_name"]
    }
    agent_names = {
        value
        for value in (
            os.environ.get("FOUNDRY_AGENT_NAME"),
            os.environ.get("foundry_agent_name"),
        )
        if value and value != sanitized_values["agent_name"]
    }
    names_to_sanitize = [(name, sanitized_values["model_deployment_name"]) for name in model_deployment_names] + [
        (name, sanitized_values["agent_name"]) for name in agent_names
    ]
    # Replace full names before any model or agent name contained within them.
    for name, placeholder in sorted(names_to_sanitize, key=lambda item: len(item[0]), reverse=True):
        add_general_regex_sanitizer(
            regex=re.escape(name),
            value=placeholder,
            condition=uri_condition("all"),
        )
        add_body_string_sanitizer(
            target=name,
            value=placeholder,
        )

    # Deterministic fallback sanitization for model deployment names returned by
    # OpenAI-compatible endpoints. These can appear in response bodies and headers
    # even when the live value was not supplied through a known environment variable.
    add_general_regex_sanitizer(
        regex=r"(?<![A-Za-z0-9._-])gpt-(?!image\b)[A-Za-z0-9][A-Za-z0-9._-]*",
        value=sanitized_values["model_deployment_name"],
        condition=uri_condition("all"),
    )

    add_header_regex_sanitizer(key="api-key", value=SanitizedValues.API_KEY)

    # Deterministic fallback sanitization for image generation deployment/model values.
    # These do not depend on environment variables and ensure recordings are redacted even
    # when runtime values come from unexpected sources.
    add_header_regex_sanitizer(
        key="x-ms-oai-image-generation-deployment",
        regex=r".+",
        value="sanitized-gpt-image",
    )
    add_body_regex_sanitizer(
        regex=r'"model"\s*:\s*"gpt-image[^"]*"',
        value='"model": "sanitized-gpt-image"',
    )

    # Sanitize API key from service response (this includes Application Insights connection string)
    add_body_key_sanitizer(json_path="credentials.key", value=SanitizedValues.API_KEY)

    # Sanitize GitHub personal access tokens that may appear in connection credentials
    add_general_regex_sanitizer(
        regex=r"github_pat_[A-Za-z0-9_]+", value="sanitized-github-pat", condition=uri_condition("all")
    )
    add_body_key_sanitizer(
        json_path="$..authorization",
        value="Bearer sanitized-github-pat",
        regex=r"(?i)^Bearer\s+github_pat_[A-Za-z0-9_]+$",
    )

    # Sanitize raw Entra-ID JWTs (no "Bearer " prefix) passed via MCPTool.authorization
    # to match the `fake_token` value the FakeTokenCredential returns during playback.
    add_body_key_sanitizer(
        json_path="$..authorization",
        value="fake_token",
        regex=r"^eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+$",
    )

    # Sanitize Cognitive Services / Foundry account hostnames inside request and
    # response bodies (e.g. MCPTool.server_url built from FOUNDRY_PROJECT_ENDPOINT).
    # URL-path sanitizers above already redact /accounts/<x>, /projects/<x>, etc.,
    # but the host is built into body fields and needs its own redaction so
    # recordings match the playback FOUNDRY_PROJECT_ENDPOINT.
    add_body_regex_sanitizer(
        regex=r"https://[a-z0-9-]+\.services\.ai\.azure\.com",
        value=f"https://{SanitizedValues.ACCOUNT_NAME}.services.ai.azure.com",
    )

    # Sanitize Azure Blob account host while preserving container path and SAS shape.
    # This avoids creating inconsistent recordings where sasUri points to a different
    # container than the corresponding blob RequestUri entries.
    add_general_regex_sanitizer(
        regex=r"https://([a-z0-9-]+)\.blob\.core\.windows\.net",
        value="Sanitized",
        group_for_replace="1",
        condition=uri_condition("all"),
    )

    add_body_key_sanitizer(
        json_path="$..project_connection_id",
        value="/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/00000/providers/Microsoft.MachineLearningServices/workspaces/00000/connections/connector-name",
    )

    # Remove Stainless headers from OpenAI client requests, since they include platform and OS specific info, which we can't have in recorded requests.
    # Here is an example of all the `x-stainless` headers from a Responses call:
    #   x-stainless-arch: other:amd64
    #   x-stainless-async: false
    #   x-stainless-lang: python
    #   x-stainless-os: Windows
    #   x-stainless-package-version: 2.8.1
    #   x-stainless-read-timeout: 600
    #   x-stainless-retry-count: 0
    #   x-stainless-runtime: CPython
    #   x-stainless-runtime-version: 3.14.0
    # Note that even though the doc string for `add_remove_header_sanitizer` says `condition` is supported, it is not implemented. So we can't do this:
    #   add_remove_header_sanitizer(condition='{"uriRegex": "(?i)^x-stainless-.*$"}')
    # We have to explicitly list all the headers to remove:
    add_remove_header_sanitizer(
        headers="x-stainless-arch, x-stainless-async, x-stainless-lang, x-stainless-os, x-stainless-package-version, x-stainless-read-timeout, x-stainless-retry-count, x-stainless-runtime, x-stainless-runtime-version"
    )
    add_remove_header_sanitizer(headers="openai-organization, openai-project, azureml-served-by-cluster")

    # Strip Content-Encoding so playback doesn't try to decompress a body that the test-proxy
    # has already stored decoded (notably brotli responses from openai endpoints which httpx
    # would otherwise fail to decode -> UnicodeDecodeError).
    add_remove_header_sanitizer(headers="Content-Encoding")

    # Strip Foundry-Features from record/playback matching. Its value is a comma-joined list of
    # preview opt-in flags that legitimately changes over time as new preview features are added
    # (e.g. VoiceAgents=V1Preview was added later); exact-matching it against older cassettes
    # would otherwise cause spurious playback failures unrelated to what a given test is actually
    # validating. Some affected cassettes (test_ai_agents_instrumentor.py/_async.py) have been
    # re-recorded and no longer need this, but others still rely on it pending re-recording (see
    # test_responses_instrumentor_workflow.py, which currently fails to re-record live due to an
    # unrelated pre-existing gap in its expected span-attribute list vs. actual gen_ai.usage.*
    # token attributes now returned by the service). Tests that specifically need to assert on
    # this header's value use a dedicated unit-test suite (tests/foundry_features_header) with a
    # capturing transport instead of the test-proxy, so this does not reduce coverage of the
    # header-injection behavior itself.
    add_remove_header_sanitizer(headers="Foundry-Features")

    # Strip Accept from record/playback matching. It's a content-negotiation hint set by the
    # HTTP client/transport layer, not something the tests are validating, and its value has been
    # observed to drift across environments independent of any SDK code change here (e.g. the
    # azure-storage-blob generated client hardcodes "application/xml" for blob uploads, but some
    # environments send "*/*" instead depending on transport/dependency versions). Exact-matching
    # it would otherwise cause spurious playback failures on samples like
    # sample_models_create_and_poll.py and sample_datasets*.py that upload blobs via
    # container_client.upload_blob(), unrelated to what those samples actually validate.
    add_remove_header_sanitizer(headers="Accept")

    # Remove the following sanitizers since certain fields are needed in tests and are non-sensitive:
    #  - AZSDK3493: $..name
    #  - AZSDK3430: $..id
    remove_batch_sanitizers(["AZSDK3493"])
    remove_batch_sanitizers(["AZSDK3430"])

    # Sanitize ARM operation headers that contain certificates and identifiers. The short query-parameter
    # patterns would also rewrite unrelated text (for example "?s=..." in a prompt), so limit them to ARM.
    add_general_regex_sanitizer(regex=r"[?&]t=[0-9]+", value="&t=sanitized-timestamp", condition=uri_condition("arm"))
    add_general_regex_sanitizer(
        regex=r"[?&]c=[^&\"]+", value="&c=sanitized-certificate", condition=uri_condition("arm")
    )
    add_general_regex_sanitizer(regex=r"[?&]s=[^&\"]+", value="&s=sanitized-signature", condition=uri_condition("arm"))
    add_general_regex_sanitizer(regex=r"[?&]h=[^&\"]+", value="&h=sanitized-hash", condition=uri_condition("arm"))
    add_general_regex_sanitizer(
        regex=r"operationResults/[a-f0-9\-]+",
        value="operationResults/sanitized-operation-id",
        condition=uri_condition("arm"),
    )
    add_general_regex_sanitizer(
        regex=r"https://management\.azure\.com/", value="https://sanitized.azure.com/", condition=uri_condition("arm")
    )

    # Tests load only the env vars they declare via servicePreparer, and EnvironmentVariableLoader
    # registers real->fake sanitizers only for those keys. Register them for every known key so recordings
    # never depend on which tests ran earlier in the session.
    if is_live():
        real_to_fake = {
            os.environ[key.value.upper()]: fake
            for key, fake in envVars.items()
            if os.environ.get(key.value.upper()) and os.environ[key.value.upper()] != fake
        }
        for real, fake in sorted(real_to_fake.items(), key=lambda item: len(item[0]), reverse=True):
            add_general_string_sanitizer(target=real, value=fake)
