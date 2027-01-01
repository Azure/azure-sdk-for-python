from .__openai_patcher import TestProxyConfig, TestProxyHttpxClientBase  # isort: split

import re
import os
import json
import hashlib
import ssl
import stat
import multiprocessing
import time
from datetime import datetime, timedelta
from io import BytesIO
import jwt
from copy import deepcopy
from logging import Logger
from enum import Enum
from pathlib import Path, PurePosixPath
from typing import Any, Dict, Final, Generator, Mapping, Literal, Optional
from unittest.mock import patch
from urllib.request import HTTPRedirectHandler, HTTPSHandler, build_opener
from uuid import uuid4
from zipfile import ZipFile
import nltk
import requests

import pytest
from devtools_testutils import (
    Sanitizer,
    add_batch_sanitizers,
    add_body_key_sanitizer,
    add_general_regex_sanitizer,
    add_header_regex_sanitizer,
    is_live,
    remove_batch_sanitizers,
    add_remove_header_sanitizer,
)
from devtools_testutils.config import PROXY_URL
from devtools_testutils.fake_credentials import FakeTokenCredential
from devtools_testutils.helpers import get_recording_id
from devtools_testutils.proxy_testcase import transform_request
from filelock import FileLock
from azure.ai.evaluation._legacy._adapters.client import PFClient
from pytest_mock import MockerFixture

from azure.ai.evaluation import AzureOpenAIModelConfiguration, OpenAIModelConfiguration
from azure.ai.evaluation._constants import TokenScope
from azure.ai.evaluation._azure._clients import LiteMLClient
from azure.core.credentials import TokenCredential

PROMPTFLOW_ROOT = Path(__file__, "..", "..", "..").resolve()
CONNECTION_FILE = (PROMPTFLOW_ROOT / "azure-ai-evaluation" / "connections.json").resolve()
RECORDINGS_TEST_CONFIGS_ROOT = Path(PROMPTFLOW_ROOT / "azure-ai-evaluation/tests/test_configs").resolve()
ZERO_GUID: Final[str] = "00000000-0000-0000-0000-000000000000"

# Connection file keys
KEY_AZURE_MODEL_CONFIG = "azure_openai_model_config"
KEY_ONE_DP_AZURE_MODEL_CONFIG = "azure_openai_model_config_onedp"
KEY_OPENAI_MODEL_CONFIG = "openai_model_config"
KEY_AZURE_PROJECT_SCOPE = "azure_ai_project_scope"
KEY_ONE_DP_PROJECT_SCOPE = "azure_ai_one_dp_project_scope"

# Pin official test data so setup does not depend on NLTK's proxy-restricted downloader.
_NLTK_TEST_PACKAGES = {
    "corpora/wordnet.zip": ("cbda5ea6eef7f36a97a43d4a75f85e07fccbb4f23657d27b4ccbc93e2646ab59", False),
    "misc/perluniprops.zip": ("57d54f591c4ed299b3cdf348eecf774ab2858f19e66955352d94ae555e2050ef", True),
    "tokenizers/punkt.zip": ("51c3078994aeaf650bfc8e028be4fb42b4a0d177d41c012b6a983979653660ec", True),
    "tokenizers/punkt_tab.zip": ("e57f64187974277726a3417ca6f181ec5403676c717672eef6a748a7b20e0106", True),
}


class _NoNltkRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _prepare_nltk_test_data(data_dir: Path) -> None:
    for resource, (checksum, unpack) in _NLTK_TEST_PACKAGES.items():
        archive_path = data_dir.joinpath(*resource.split("/"))
        if archive_path.is_file():
            contents = archive_path.read_bytes()
        else:
            url = f"https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/{resource}"
            # Include the Windows system CA store, which contains the CI proxy's trusted root.
            opener = build_opener(HTTPSHandler(context=ssl.create_default_context()), _NoNltkRedirects())
            with opener.open(url, timeout=60) as response:
                if response.status != 200:
                    raise RuntimeError(f"Unexpected HTTP status {response.status} for NLTK test data '{resource}'.")
                contents = response.read()

        if hashlib.sha256(contents).hexdigest() != checksum:
            raise RuntimeError(f"SHA-256 checksum mismatch for NLTK test data '{resource}'.")

        if not archive_path.is_file():
            archive_path.parent.mkdir(parents=True, exist_ok=True)
            temporary_path = archive_path.with_suffix(".zip.tmp")
            try:
                temporary_path.write_bytes(contents)
                temporary_path.replace(archive_path)
            finally:
                temporary_path.unlink(missing_ok=True)

        if unpack:
            with ZipFile(BytesIO(contents)) as archive:
                members = archive.infolist()
                for member in members:
                    member_path = PurePosixPath(member.filename)
                    if (
                        not member_path.parts
                        or member_path.parts[0] != archive_path.stem
                        or ".." in member_path.parts
                        or "\\" in member.filename
                        or any(":" in part for part in member_path.parts)
                    ):
                        raise RuntimeError(f"Unexpected member in NLTK test data '{resource}': {member.filename!r}.")
                if any(not (archive_path.parent / member.filename).exists() for member in members):
                    archive.extractall(archive_path.parent)

    _make_private_to_owner(data_dir)


def _make_private_to_owner(data_dir: Path) -> None:
    # On POSIX, NLTK 3.10.4 and later refuse data that another account can write to.
    if os.name != "posix" or not data_dir.is_dir():
        return
    for path in (data_dir, *data_dir.rglob("*")):
        if not path.is_symlink():
            path.chmod(stat.S_IMODE(path.stat().st_mode) & ~(stat.S_IWGRP | stat.S_IWOTH))


def pytest_configure(config: pytest.Config) -> None:
    # register Azure test markers to reduce spurious warnings on test runs
    config.addinivalue_line("markers", "azuretest: mark test as an Azure test.")
    config.addinivalue_line("markers", "localtest: mark test as a local test.")
    config.addinivalue_line("markers", "unittest: mark test as a unit test.")
    config.addinivalue_line("markers", "performance_test: mark test as a performance test.")

    # suppress deprecation warnings for now
    config.addinivalue_line("filterwarnings", "ignore::DeprecationWarning")


class SanitizedValues:
    SUBSCRIPTION_ID = ZERO_GUID
    RESOURCE_GROUP_NAME = "00000"
    WORKSPACE_NAME = "00000"
    TENANT_ID = ZERO_GUID
    USER_OBJECT_ID = ZERO_GUID
    IMAGE_NAME = "00000000.png"


@pytest.fixture(scope="session", autouse=True)
def ensure_nltk_data() -> Generator[None, None, None]:
    """Provision verified NLTK test data in the package cache without relaxing downloader security."""
    cache_dir = Path(__file__).resolve().parent.parent / ".pytest_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    data_dir = cache_dir / "nltk_data"
    with FileLock(cache_dir / "nltk_data.lock"):
        _prepare_nltk_test_data(data_dir)
        if os.name == "posix":
            for d in (cache_dir, data_dir):
                if d.exists():
                    d.chmod(d.stat().st_mode & ~0o022)
            for root, _, files in os.walk(data_dir):
                p = Path(root)
                p.chmod(p.stat().st_mode & ~0o022)
                for f in files:
                    try:
                        (p / f).chmod((p / f).stat().st_mode & ~0o022)
                    except OSError:
                        pass

    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setenv("NLTK_DATA", str(data_dir), prepend=os.pathsep)
        monkeypatch.setattr(nltk.data, "path", [str(data_dir), *nltk.data.path])
        yield


@pytest.fixture(scope="session", autouse=True)
def add_sanitizers(
    test_proxy,
    mock_model_config: AzureOpenAIModelConfiguration,
    mock_project_scope: Dict[str, str],
    mock_onedp_project_scope: Dict[str, str],
    connection_file: Dict[str, Any],
) -> None:
    def azureopenai_connection_sanitizer():
        """Sanitize the openai deployment name."""
        mock_deployment = mock_model_config["azure_deployment"]

        add_general_regex_sanitizer(
            regex=r"/openai/deployments/([^\/&#\"]+)", value=mock_deployment, group_for_replace="1"
        )
        add_body_key_sanitizer(json_path="$.model", value=mock_deployment)

    def azure_workspace_triad_sanitizer():
        """Sanitize subscription, resource group, and workspace."""
        add_general_regex_sanitizer(
            regex=r"/subscriptions/([-\w\._\(\)]+)",
            value=mock_project_scope["subscription_id"],
            group_for_replace="1",
        )
        add_general_regex_sanitizer(
            regex=r"/resource[gG]roups/([-\w\._\(\)]+)",
            value=mock_project_scope["resource_group_name"],
            group_for_replace="1",
        )
        add_general_regex_sanitizer(
            regex=r"/workspaces/([-\w\._\(\)]+)", value=mock_project_scope["project_name"], group_for_replace="1"
        )
        add_general_regex_sanitizer(
            regex=r"/projects/([-\w\._\(\)]+)", value=mock_project_scope["project_name"], group_for_replace="1"
        )
        add_general_regex_sanitizer(
            regex=r"image_understanding/([-\w\._\(\)/]+)", value=mock_project_scope["image_name"], group_for_replace="1"
        )

    def default_datastore_name_sanitizer():
        # Protect the one name LiteMLClient uses in its listSecrets URI while scrubbing every other name.
        default_datastore_list = (
            r"https://(?:management|sanitized)\.azure\.com/subscriptions/[^/?#]+/resourcegroups/[^/?#]+/"
            r"providers/Microsoft\.MachineLearningServices/workspaces/[^/?#]+/datastores\?"
            r"(?=(?:[^&#]+&)*api-version=[^&#]+(?:&|$))"
            r"(?=(?:[^&#]+&)*isDefault=true(?:&|$))(?=(?:[^&#]+&)*count=1(?:&|$))"
            r"(?=(?:[^&#]+&)*orderByAsc=false(?:&|$))(?:[^&#]+&){3}[^&#]+$"
        )
        matching_list = {"uriRegex": rf"(?i)^{default_datastore_list}"}
        other_requests = {"uriRegex": rf"(?i)^(?!{default_datastore_list})"}
        datastore_name = "$.value[0].name"
        marker = f"__preserved_datastore_{uuid4().hex}__"
        add_batch_sanitizers(
            {
                Sanitizer.BODY_KEY: [
                    {"json_path": datastore_name, "regex": "^", "value": marker, "condition": matching_list},
                    {
                        "json_path": "$..name",
                        "regex": rf"\A(?!{marker})(?s:.+)",
                        "value": "Sanitized",
                        "condition": matching_list,
                    },
                    {"json_path": datastore_name, "regex": rf"^{marker}", "value": "", "condition": matching_list},
                    {"json_path": "$..name", "value": "Sanitized", "condition": other_requests},
                ]
            },
            check_status=True,
        )
        remove_batch_sanitizers(["AZSDK3493"])

    def openai_stainless_default_headers():
        """Sanitize the default headers added by the stainless SDK generator to every request.

        The headers are meant as telemetry, so their values shouldn't matter

          .. note::

              The openai SDK is generated with Stainless

          .. see-also::

              https://app.stainlessapi.com/docs/guides/configure#default-headers
        """

        replacements = [
            ("Package-Version", "vX.X.X"),
            ("OS", "Other:XXX"),
            ("Arch", "x64"),
            ("Runtime", "CPython"),
            ("Runtime-Version", "3.X.X"),
            ("Async", "async:asyncio"),
        ]

        for header_suffix, value in replacements:
            add_header_regex_sanitizer(key=f"X-Stainless-{header_suffix}", regex="^.*$", value=value)

    def azure_ai_generative_sanitizer():
        """Sanitize header values from azure-ai-generative"""
        add_header_regex_sanitizer(key="X-CV", regex="^.*$", value=ZERO_GUID)
        add_body_key_sanitizer(json_path="$.headers.X-CV", value=ZERO_GUID)

    def live_connection_file_values():
        """Sanitize the live values from connections.json"""

        if not connection_file:
            return

        project_scope = connection_file[KEY_AZURE_PROJECT_SCOPE]["value"]
        model_config = connection_file[KEY_AZURE_MODEL_CONFIG]["value"]

        add_general_regex_sanitizer(regex=project_scope["subscription_id"], value=SanitizedValues.SUBSCRIPTION_ID)
        add_general_regex_sanitizer(
            regex=project_scope["resource_group_name"], value=SanitizedValues.RESOURCE_GROUP_NAME
        )
        add_general_regex_sanitizer(regex=project_scope["project_name"], value=SanitizedValues.WORKSPACE_NAME)
        add_general_regex_sanitizer(regex=model_config["azure_endpoint"], value=mock_model_config["azure_endpoint"])

    def promptflow_root_run_id_sanitizer():
        """Sanitize the promptflow service isolation values."""
        add_general_regex_sanitizer(
            value="root_run_id",
            regex=r'"root_run_id": "azure_ai_evaluation_evaluators_common_base_eval_asyncevaluatorbase_[^"]+"',
            replacement='"root_run_id": "azure_ai_evaluation_evaluators_common_base_eval_asyncevaluatorbase_SANITIZED"',
        )

    def evaluatation_run_sanitizer() -> None:
        # By default, the test proxy will sanitize all "key" values in a JSON body to "Sanitized". Unfortunately,
        # when retrieving the datastore secrets, the key that comes back needs to be a valid Base64 encoded string.
        # So we disable this default rule, and add a replacement rule to santize to MA== (which is "0")
        remove_batch_sanitizers(["AZSDK3447"])
        add_body_key_sanitizer(json_path="$.key", value="MA==")

        # Sanitize the start_time, timestamp, and end_time to a fixed value in recordings
        convert = lambda dt: str(int(dt.timestamp() * 1000))
        start = datetime(2024, 11, 1, 0, 0, 0)
        mid = start + timedelta(seconds=10)
        end = start + timedelta(minutes=1)
        add_body_key_sanitizer(json_path="$..start_time", value=convert(start))
        add_body_key_sanitizer(json_path="$..timestamp", value=convert(mid))
        add_body_key_sanitizer(json_path="$..end_time", value=convert(end))

        # Since we use a santizied configuration when in playback mode, force the dataPath.dataStoreName in the
        # register request in the eval run
        add_body_key_sanitizer(json_path="$.dataPath.dataStoreName", value="Sanitized")

        # In the eval run history, sanitize additional values such as the upn (which contains the user's email)
        add_body_key_sanitizer(json_path="$..userObjectId", value=ZERO_GUID)
        add_body_key_sanitizer(json_path="$..userPuId", value="0000000000000000")
        add_body_key_sanitizer(json_path="$..userIss", value="https://sts.windows.net/" + ZERO_GUID)
        add_body_key_sanitizer(json_path="$..userTenantId", value=ZERO_GUID)
        add_body_key_sanitizer(json_path="$..upn", value="Sanitized")

        # removes some headers since they are causing some unnecessary mismatches in recordings
        headers_to_ignore = [
            "accept-encoding",
            "ms-azure-ai-promptflow",
            "ms-azure-ai-promptflow-called-from",
            "x-ms-useragent",
            "x-stainless-retry-count",
            "x-stainless-read-timeout",
        ]
        add_remove_header_sanitizer(headers=",".join(headers_to_ignore))

        # Sanitize the aml-user-token header to prevent recording mismatches
        add_header_regex_sanitizer(key="aml-user-token", regex="^.*$", value="YOU SHALL NOT PASS")

        # Sanitize the category field in sync_evals requests to handle taxonomy variations
        # The category comes from risk_sub_type/taxonomy and can vary between live and playback
        add_body_key_sanitizer(
            json_path="$.data_source.source.content.item.properties.category", value="sanitized_category"
        )
        add_body_key_sanitizer(
            json_path="$.data_source.source.content.item.properties.taxonomy", value="sanitized_taxonomy"
        )

        # Sanitize the response field in sync_evals requests to handle variable content
        # The response can include conversation_objective which varies per attack
        # Use (?s).+ regex so multi-line response values are fully replaced (default .+ doesn't match newlines).
        add_body_key_sanitizer(
            json_path="$.data_source.source.content.item.response", value="sanitized_response", regex="(?s).+"
        )

        # Sanitize the query field in sync_evals requests to handle dynamic adversarial prompts.
        # The query contains generated attack text that varies between live and playback.
        # Use (?s).+ regex so multi-line query values are fully replaced (default .+ doesn't match newlines).
        add_body_key_sanitizer(
            json_path="$.data_source.source.content.item.query", value="sanitized_query", regex="(?s).+"
        )

    azure_workspace_triad_sanitizer()
    default_datastore_name_sanitizer()
    azureopenai_connection_sanitizer()
    openai_stainless_default_headers()
    azure_ai_generative_sanitizer()
    live_connection_file_values()
    promptflow_root_run_id_sanitizer()
    evaluatation_run_sanitizer()


@pytest.fixture
def redirect_asyncio_requests_traffic() -> Generator[None, Any, None]:
    """Redirects requests sent through AsyncioRequestsTransport to the test proxy.

    .. note::

    This implementation is taken verbatim from devtools_testutils/proxy_fixtures.py

    It's necessary for two reasons:
        * The only async transport that gets patched is AioHttpTransport
        * The test infra selectively patches the Sync/Async implementations based on whether the test is sync/async
    """
    import urllib.parse as url_parse

    from azure.core.pipeline.transport import AsyncioRequestsTransport

    original_transport_func = AsyncioRequestsTransport.send
    recording_id = get_recording_id()

    def transform_args(*args, **kwargs):
        copied_positional_args = list(args)
        request = copied_positional_args[1]

        transform_request(request, recording_id)

        return tuple(copied_positional_args), kwargs

    async def combined_call(*args, **kwargs):
        adjusted_args, adjusted_kwargs = transform_args(*args, **kwargs)
        result = await original_transport_func(*adjusted_args, **adjusted_kwargs)

        # make the x-recording-upstream-base-uri the URL of the request
        # this makes the request look like it was made to the original endpoint instead of to the proxy
        # without this, things like LROPollers can get broken by polling the wrong endpoint
        parsed_result = url_parse.urlparse(result.request.url)
        upstream_uri = url_parse.urlparse(result.request.headers["x-recording-upstream-base-uri"])
        upstream_uri_dict = {"scheme": upstream_uri.scheme, "netloc": upstream_uri.netloc}
        original_target = parsed_result._replace(**upstream_uri_dict).geturl()

        result.request.url = original_target
        return result

    AsyncioRequestsTransport.send = combined_call

    yield

    AsyncioRequestsTransport.send = original_transport_func


@pytest.fixture
def simple_conversation():
    return {
        "messages": [
            {
                "content": "What is the capital of France?`''\"</>{}{{]",
                "role": "user",
                "context": "Customer wants to know the capital of France",
            },
            {"content": "Paris", "role": "assistant", "context": "Paris is the capital of France"},
            {
                "content": "What is the capital of Hawaii?",
                "role": "user",
                "context": "Customer wants to know the capital of Hawaii",
            },
            {"content": "Honolulu", "role": "assistant", "context": "Honolulu is the capital of Hawaii"},
        ],
        "context": "Global context",
    }


@pytest.fixture
def redirect_openai_requests():
    """Route requests from the openai package to the test proxy."""
    proxy_url = PROXY_URL() if callable(PROXY_URL) else PROXY_URL
    config = TestProxyConfig(
        recording_id=get_recording_id(), recording_mode="record" if is_live() else "playback", proxy_url=proxy_url
    )

    with TestProxyHttpxClientBase.record_with_proxy(config):
        yield


@pytest.fixture
def recorded_test(
    recorded_test, redirect_openai_requests, redirect_asyncio_requests_traffic, mock_azure_management_api
):
    return recorded_test


@pytest.fixture(scope="session")
def connection_file() -> Dict[str, Any]:
    if not CONNECTION_FILE.exists():
        return _get_connection_from_env()

    with open(CONNECTION_FILE) as f:
        return json.load(f)


def _get_connection_from_env() -> Dict[str, Any]:
    """Get connection configuration from environment variables.

    This is used when connections.json doesn't exist, typically in CI/CD pipelines
    where test-resources.json ARM template provisions resources and sets environment variables.

    Returns:
        Dict[str, Any]: A dictionary matching the connections.json format, where each key
            maps to a dict with a "value" key containing the actual configuration.
            Example: {"azure_ai_project_scope": {"value": {"subscription_id": "...", ...}}}
    """
    connections = {}

    # Build azure_ai_project_scope from environment variables if available
    subscription_id = os.getenv("AZURE_AI_PROJECT_SUBSCRIPTION_ID")
    resource_group_name = os.getenv("AZURE_AI_PROJECT_RESOURCE_GROUP_NAME")
    project_name = os.getenv("AZURE_AI_PROJECT_NAME")

    if subscription_id and resource_group_name and project_name:
        connections[KEY_AZURE_PROJECT_SCOPE] = {
            "value": {
                "subscription_id": subscription_id,
                "resource_group_name": resource_group_name,
                "project_name": project_name,
            }
        }

    # Build azure_openai_model_config from environment variables if available
    azure_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
    api_version = os.getenv("AZURE_OPENAI_API_VERSION")
    deployment_name = os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME")
    api_key = os.getenv("AZURE_OPENAI_KEY")

    if azure_endpoint and deployment_name:
        connections[KEY_AZURE_MODEL_CONFIG] = {
            "value": {
                "azure_endpoint": azure_endpoint,
                "api_version": api_version or "2023-07-01-preview",
                "azure_deployment": deployment_name,
            }
        }
        if api_key:
            connections[KEY_AZURE_MODEL_CONFIG]["value"]["api_key"] = api_key

    return connections


def get_config(
    connection_file: Mapping[str, Any], key: str, defaults: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    if is_live():
        assert key in connection_file, f"Connection '{key}' not found in dev connections."

    config = deepcopy(connection_file.get(key, {}).get("value", {}))

    for k, v in (defaults or {}).items():
        config.setdefault(k, v)

    return config


@pytest.fixture(scope="session")
def mock_model_config() -> AzureOpenAIModelConfiguration:
    return AzureOpenAIModelConfiguration(
        azure_endpoint="https://Sanitized.api.cognitive.microsoft.com",
        api_key="aoai-api-key",
        api_version="2023-07-01-preview",
        azure_deployment="aoai-deployment",
    )


@pytest.fixture(scope="session")
def mock_model_config_onedp() -> AzureOpenAIModelConfiguration:
    return AzureOpenAIModelConfiguration(
        azure_endpoint="https://Sanitized.services.ai.azure.com",
        api_version="2024-12-01-preview",
        azure_deployment="aoai-deployment",
    )


@pytest.fixture(scope="session")
def mock_project_scope() -> Dict[str, str]:
    return {
        "subscription_id": f"{SanitizedValues.SUBSCRIPTION_ID}",
        "resource_group_name": f"{SanitizedValues.RESOURCE_GROUP_NAME}",
        "project_name": f"{SanitizedValues.WORKSPACE_NAME}",
        "image_name": f"{SanitizedValues.IMAGE_NAME}",
        "project_name": f"{SanitizedValues.WORKSPACE_NAME}",
    }


@pytest.fixture(scope="session")
def mock_onedp_project_scope() -> str:
    return "https://Sanitized.services.ai.azure.com/api/projects/00000"


@pytest.fixture(scope="session")
def model_config(
    connection_file: Dict[str, Any], mock_model_config: AzureOpenAIModelConfiguration
) -> AzureOpenAIModelConfiguration:
    if not is_live():
        return mock_model_config

    config = get_config(connection_file, KEY_AZURE_MODEL_CONFIG)
    model_config = AzureOpenAIModelConfiguration(**config)
    AzureOpenAIModelConfiguration.__repr__ = lambda self: "<sensitive data redacted>"

    return model_config


@pytest.fixture(scope="session")
def model_config_onedp(
    connection_file: Dict[str, Any], mock_model_config_onedp: AzureOpenAIModelConfiguration
) -> AzureOpenAIModelConfiguration:
    if not is_live():
        return mock_model_config_onedp

    config = get_config(connection_file, KEY_ONE_DP_AZURE_MODEL_CONFIG)
    model_config = AzureOpenAIModelConfiguration(**config)
    AzureOpenAIModelConfiguration.__repr__ = lambda self: "<sensitive data redacted>"

    return model_config


@pytest.fixture
def non_azure_openai_model_config(connection_file: Mapping[str, Any]) -> OpenAIModelConfiguration:
    """Requires the following in your local connections.json file. If not present, ask around the team.

        "openai_model_config": {
            "value": {
                "api_key": "<Actual API key>,
                "base_url": "https://api.openai.com/v1",
                "model": "gpt-35-turbo"
            }
        }
    }
    """
    config = get_config(
        connection_file,
        KEY_OPENAI_MODEL_CONFIG,
        {
            "api_key": "openai-api-key",
            "model": "gpt-35-turbo",
            "base_url": "https://api.openai.com/v1",
        },
    )
    model_config = OpenAIModelConfiguration(**config)
    OpenAIModelConfiguration.__repr__ = lambda self: "<sensitive data redacted>"

    return model_config


@pytest.fixture
def project_scope(connection_file: Mapping[str, Any], mock_project_scope: Dict[str, Any]) -> Dict[str, Any]:
    config = get_config(connection_file, KEY_AZURE_PROJECT_SCOPE) if is_live() else mock_project_scope
    return config


@pytest.fixture
def project_scope_onedp(connection_file: Mapping[str, Any], mock_onedp_project_scope: Dict[str, Any]) -> Dict[str, Any]:
    config = get_config(connection_file, KEY_ONE_DP_PROJECT_SCOPE) if is_live() else mock_onedp_project_scope
    return config


@pytest.fixture
def datastore_project_scopes(connection_file, project_scope, mock_project_scope) -> Dict[str, Any]:
    keys = {"none": "azure_ai_entra_id_project_scope", "private": "azure_ai_private_connection_project_scope"}

    scopes: Dict[str, Any] = {
        "sas": project_scope,
    }

    if not is_live():
        for key in keys.keys():
            scopes[key] = mock_project_scope
    else:
        for key, value in keys.items():
            if value not in connection_file:
                raise ValueError(f"Connection '{value}' not found in dev connections.")
            scopes[key] = connection_file[value]["value"]

    return scopes


@pytest.fixture
def mock_trace_destination_to_cloud(project_scope: dict):
    """Mock trace destination to cloud."""

    subscription_id = project_scope["subscription_id"]
    resource_group_name = project_scope["resource_group_name"]
    workspace_name = project_scope["project_name"]

    trace_destination = (
        f"azureml://subscriptions/{subscription_id}/resourceGroups/{resource_group_name}/"
        f"providers/Microsoft.MachineLearningServices/workspaces/{workspace_name}"
    )
    with patch("promptflow._sdk._configuration.Configuration.get_trace_destination", return_value=trace_destination):
        yield


@pytest.fixture
def mock_validate_trace_destination():
    """Mock validate trace destination config to use in unit tests."""
    try:
        with patch("promptflow._sdk._tracing.TraceDestinationConfig.validate", return_value=None):
            yield
    except (ModuleNotFoundError, AttributeError, ImportError):
        yield


@pytest.fixture
def azure_ml_client(project_scope: dict, azure_cred: TokenCredential) -> LiteMLClient:
    """The fixture, returning LiteMLClient."""
    return LiteMLClient(
        subscription_id=project_scope["subscription_id"],
        resource_group=project_scope["resource_group_name"],
        logger=Logger("azure_ml_client"),
        credential=azure_cred,
    )


@pytest.fixture
def pf_client() -> PFClient:
    """The fixture, returning PFClient"""
    return PFClient()


# ==================== Recording injection ====================
# To inject patches in subprocesses, add new mock method in setup_recording_injection_if_enabled
# in fork mode, this is automatically enabled.
# in spawn mode, we need to declare recording in each process separately.


@pytest.fixture
def recording_injection(mocker: MockerFixture):
    yield


@pytest.fixture
def azure_cred() -> TokenCredential:
    from azure.identity import AzureCliCredential, DefaultAzureCredential

    """get credential for azure tests"""
    # resolve requests
    if not is_live():
        return FakeTokenCredential()

    try:
        credential = AzureCliCredential()
        token = credential.get_token(TokenScope.DEFAULT_AZURE_MANAGEMENT)
    except Exception:
        credential = DefaultAzureCredential()
        # ensure we can get token
        token = credential.get_token(TokenScope.DEFAULT_AZURE_MANAGEMENT)

    assert token is not None
    return credential


@pytest.fixture
def azure_cred_onedp() -> TokenCredential:
    from azure.identity import AzureCliCredential, DefaultAzureCredential

    """get credential for azure tests"""
    # resolve requests
    if not is_live():
        return FakeTokenCredential()

    try:
        credential = AzureCliCredential()
        token = credential.get_token("https://ai.azure.com/.default")
    except Exception:
        credential = DefaultAzureCredential()
        # ensure we can get token
        token = credential.get_token("https://ai.azure.com/.default")

    assert token is not None
    return credential


@pytest.fixture
def user_object_id(azure_cred: TokenCredential) -> str:
    if not is_live():
        return SanitizedValues.USER_OBJECT_ID
    access_token = azure_cred.get_token(TokenScope.DEFAULT_AZURE_MANAGEMENT)
    decoded_token = jwt.decode(access_token.token, options={"verify_signature": False})
    return decoded_token["oid"]


@pytest.fixture
def tenant_id(azure_cred: TokenCredential) -> str:
    if not is_live():
        return SanitizedValues.TENANT_ID
    access_token = azure_cred.get_token(TokenScope.DEFAULT_AZURE_MANAGEMENT)
    decoded_token = jwt.decode(access_token.token, options={"verify_signature": False})
    return decoded_token["tid"]


@pytest.fixture()
def mock_token():
    expiration_time = time.time() + 3600  # 1 hour in the future
    return jwt.encode({"exp": expiration_time}, "secret", algorithm="HS256")


@pytest.fixture()
def mock_expired_token():
    expiration_time = time.time() - 3600  # 1 hour in the past
    return jwt.encode({"exp": expiration_time}, "secret", algorithm="HS256")


def pytest_collection_modifyitems(items):
    parents = {}
    for item in items:
        # Check if parent contains 'localtest' marker and remove it.
        if any(mark.name == "localtest" for mark in item.parent.own_markers) or id(item.parent) in parents:
            if id(item.parent) not in parents:
                item.parent.own_markers = [
                    marker for marker in item.own_markers if getattr(marker, "name", None) != "localtest"
                ]
                parents[id(item.parent)] = item.parent
            if not item.get_closest_marker("azuretest"):
                # If item's parent was marked as 'localtest', mark the child as such, but not if
                # it was marked as 'azuretest'.
                item.add_marker(pytest.mark.localtest)


def pytest_sessionfinish() -> None:
    def stop_promptflow_service() -> None:
        """Ensure that the promptflow service is stopped when pytest exits.

        .. note::

            The azure-sdk-for-python CI performs a cleanup step that deletes
            the python environment that the tests run in.

            At time of writing, at least one test starts the promptflow service
            (served from `waitress-serve`). The promptflow service is a separate
            process that gets orphaned by pytest.

            Crucially, that process has a handles on files in the python environment.
            On Windows, this causes the cleanup step to fail with a permission issue
            since the OS disallows deletion of files in use by a process.
        """
        from azure.ai.evaluation._legacy._adapters._service import stop_service

        stop_service()

    stop_promptflow_service()


@pytest.fixture
def run_from_temp_dir(tmp_path):
    original_cwd = os.getcwd()
    os.chdir(tmp_path)
    yield
    os.chdir(original_cwd)


@pytest.fixture
def mock_azure_management_api(project_scope: dict):
    """Mock Azure Management API calls for service discovery during playback mode."""
    if is_live():
        # In live mode, let the real API calls go through
        yield
        return

    # Mock response for the Azure Management API workspace discovery call
    mock_response_data = {
        "id": f"/subscriptions/{project_scope['subscription_id']}/resourceGroups/{project_scope['resource_group_name']}/providers/Microsoft.MachineLearningServices/workspaces/{project_scope['project_name']}",
        "name": project_scope["project_name"],
        "type": "Microsoft.MachineLearningServices/workspaces",
        "location": "swedencentral",
        "properties": {
            "discoveryUrl": "https://swedencentral.api.azureml.ms",
            "mlFlowTrackingUri": f"https://swedencentral.api.azureml.ms/mlflow/v1.0/subscriptions/{project_scope['subscription_id']}/resourceGroups/{project_scope['resource_group_name']}/providers/Microsoft.MachineLearningServices/workspaces/{project_scope['project_name']}",
            "workspaceId": project_scope["subscription_id"],
            "friendlyName": project_scope["project_name"],
            "description": "Test workspace for Azure AI evaluation",
            "keyVault": f"/subscriptions/{project_scope['subscription_id']}/resourceGroups/{project_scope['resource_group_name']}/providers/Microsoft.KeyVault/vaults/kv-{project_scope['project_name']}",
            "applicationInsights": f"/subscriptions/{project_scope['subscription_id']}/resourceGroups/{project_scope['resource_group_name']}/providers/Microsoft.Insights/components/ai-{project_scope['project_name']}",
            "storageAccount": f"/subscriptions/{project_scope['subscription_id']}/resourceGroups/{project_scope['resource_group_name']}/providers/Microsoft.Storage/storageAccounts/st{project_scope['project_name']}",
        },
    }

    class MockResponse:
        def __init__(self, json_data, status_code):
            self.json_data = json_data
            self.status_code = status_code

        def json(self):
            return self.json_data

    def mock_requests_get(url, **kwargs):
        # Check if this is an Azure Management API call for workspace discovery
        if (
            "management.azure.com" in url
            and "Microsoft.MachineLearningServices/workspaces" in url
            and "api-version=" in url
        ):
            return MockResponse(mock_response_data, 200)

        # For any other requests, call the original function
        # This preserves other functionality while only mocking the specific API we need
        return original_requests_get(url, **kwargs)

    # Store the original requests.get function
    original_requests_get = requests.get

    # Apply the mock
    with patch("requests.get", side_effect=mock_requests_get):
        yield
