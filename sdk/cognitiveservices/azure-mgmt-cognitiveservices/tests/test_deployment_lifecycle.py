# --------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.
# --------------------------------------------------------------------------
"""Record against a dedicated test account using the usual SDK test credentials.

Set AZURE_SUBSCRIPTION_ID, AZURE_RESOURCE_GROUP, AZURE_COGNITIVE_SERVICES_ACCOUNT,
AZURE_COGNITIVE_SERVICES_DEPLOYMENT_MODEL_NAME, and AZURE_COGNITIVE_SERVICES_DEPLOYMENT_MODEL_VERSION.
Choose a public OpenAI model/version available on the account with GlobalStandard quota
for capacity 1. These tests provision deployments but do not send inference requests.
Live runs use the SDK's default API version unless AZURE_COGNITIVE_SERVICES_API_VERSION is set.
"""

import logging
import os
import sys
from contextlib import AsyncExitStack
from types import SimpleNamespace
from typing import Optional
from uuid import uuid4

import pytest

from azure.core.exceptions import ResourceNotFoundError
from azure.mgmt.cognitiveservices import CognitiveServicesManagementClient, models
from azure.mgmt.cognitiveservices.aio import CognitiveServicesManagementClient as AsyncClient
from devtools_testutils import (
    AzureMgmtRecordedTestCase,
    add_body_key_sanitizer,
    add_general_string_sanitizer,
    add_header_regex_sanitizer,
    recorded_by_proxy,
    set_custom_default_matcher,
)
from devtools_testutils.aio import recorded_by_proxy_async

from project_test_helpers import (
    DEFAULT_API_VERSION,
    ResponseDiagnostics,
    api_version,
    cleanup_failed,
    sanitize_polling_query,
)

RESOURCE_TYPE = "Microsoft.CognitiveServices/accounts/deployments"
SANITIZED_DEPLOYMENT_NAME = "sanitized-test-deployment"
MODEL_FORMAT = "OpenAI"
SKU_NAME = "GlobalStandard"
SKU_CAPACITY = 1
LOGGER = logging.getLogger("cognitiveservices.deployment_contract")


@pytest.fixture(autouse=True)
def deployment_contract_logging(caplog):
    caplog.set_level(logging.INFO, logger=LOGGER.name)


@pytest.fixture(autouse=True)
def deployment_polling_sleep(patch_sleep, patch_async_sleep):
    """Keep recorded Retry-After headers from delaying playback."""


def _configuration(
    test: AzureMgmtRecordedTestCase, variables: Optional[dict[str, str]]
) -> tuple[tuple[str, str, str], dict[str, str]]:
    sanitize_polling_query()
    for path in (
        "$.id",
        "$..systemData.createdBy",
        "$..systemData.lastModifiedBy",
        "$..correlation.operation",
        "$..correlation.request",
        "$..etag",
    ):
        add_body_key_sanitizer(json_path=path, value="Sanitized", function_scoped=True)
    for header in ("Request-Context", "X-MSEdge-Ref", "x-ms-request-id", "x-ms-client-request-id"):
        add_header_regex_sanitizer(key=header, value="Sanitized", function_scoped=True)

    if test.is_live:
        version = api_version(test, variables)
        recorded_version = "<not playback>"
    else:
        set_custom_default_matcher(ignored_query_parameters="api-version")
        recorded_version = api_version(test, variables)
        version = DEFAULT_API_VERSION
    LOGGER.info("Deployment contract api_version=%s recorded_api_version=%s", version, recorded_version)
    if not test.is_live:
        if not variables or not variables.get("model_name") or not variables.get("model_version"):
            pytest.fail("Re-record the deployment lifecycle test so the recording stores the model settings.")
        settings = {**variables, "api_version": version}
        return ("sanitized-resource-group", "sanitized-cognitive-account", SANITIZED_DEPLOYMENT_NAME), settings

    required = (
        "AZURE_SUBSCRIPTION_ID",
        "AZURE_RESOURCE_GROUP",
        "AZURE_COGNITIVE_SERVICES_ACCOUNT",
        "AZURE_COGNITIVE_SERVICES_DEPLOYMENT_MODEL_NAME",
        "AZURE_COGNITIVE_SERVICES_DEPLOYMENT_MODEL_VERSION",
    )
    missing = [key for key in required if not os.environ.get(key, "").strip()]
    if missing:
        pytest.fail("Set these variables before recording deployment tests: " + ", ".join(missing))
    _, group, account, model_name, model_version = (os.environ[key] for key in required)
    name = test.get_resource_name("sdkdeployment") + uuid4().hex[:12]
    add_general_string_sanitizer(target=name, value=SANITIZED_DEPLOYMENT_NAME, function_scoped=True)
    return (group, account, name), {
        "api_version": version,
        "model_name": model_name.strip(),
        "model_version": model_version.strip(),
    }


def test_playback_uses_sdk_default_api_version_for_client(monkeypatch, caplog):
    recorded_version = "2020-01-01"
    variables = {"api_version": recorded_version, "model_name": "model", "model_version": "1"}
    monkeypatch.setattr("test_deployment_lifecycle.sanitize_polling_query", lambda: None)
    monkeypatch.setattr("test_deployment_lifecycle.add_body_key_sanitizer", lambda **_: None)
    monkeypatch.setattr("test_deployment_lifecycle.add_header_regex_sanitizer", lambda **_: None)
    monkeypatch.setattr("test_deployment_lifecycle.set_custom_default_matcher", lambda **_: None)
    caplog.set_level(logging.INFO, logger=LOGGER.name)

    _, settings = _configuration(SimpleNamespace(is_live=False), variables)

    assert settings["api_version"] == DEFAULT_API_VERSION
    assert settings["model_name"] == variables["model_name"]
    assert settings["model_version"] == variables["model_version"]
    assert variables["api_version"] == recorded_version
    assert f"api_version={DEFAULT_API_VERSION} recorded_api_version={recorded_version}" in caplog.text


def _deployment_body(settings: dict[str, str]) -> models.Deployment:
    return models.Deployment(
        properties=models.DeploymentProperties(
            model=models.DeploymentModel(
                format=MODEL_FORMAT, name=settings["model_name"], version=settings["model_version"]
            ),
            version_upgrade_option=models.DeploymentModelVersionUpgradeOption.NO_AUTO_UPGRADE,
        ),
        sku=models.Sku(name=SKU_NAME, capacity=SKU_CAPACITY),
    )


def _assert_deployment(
    deployment: models.Deployment, expected_id: str, settings: dict[str, str], *, is_live: bool
) -> None:
    assert deployment.id and deployment.id.lower() == (expected_id if is_live else "Sanitized").lower()
    assert deployment.name and deployment.name.rsplit("/", 1)[-1] == expected_id.rsplit("/", 1)[-1]
    assert deployment.type and deployment.type.lower() == RESOURCE_TYPE.lower()
    assert deployment.properties is not None
    assert deployment.properties.provisioning_state == models.DeploymentProvisioningState.SUCCEEDED
    deployed_model = deployment.properties.model
    assert deployed_model is not None
    assert (deployed_model.format, deployed_model.name, deployed_model.version) == (
        MODEL_FORMAT,
        settings["model_name"],
        settings["model_version"],
    )
    assert deployment.sku is not None
    assert (deployment.sku.name, deployment.sku.capacity) == (SKU_NAME, SKU_CAPACITY)


def _deployment_id(subscription: str, args: tuple[str, str, str]) -> str:
    group, account, name = args
    return (
        f"/subscriptions/{subscription}/resourceGroups/{group}/providers/"
        f"Microsoft.CognitiveServices/accounts/{account}/deployments/{name}"
    )


def _assert_deployment_not_found(error: ResourceNotFoundError) -> None:
    # A proxy playback mismatch can also return 404, but has no ARM error code.
    if not error.error or not error.error.code:
        raise error


class TestDeploymentLifecycle(AzureMgmtRecordedTestCase):
    def test_deployment_lifecycle(self):
        self._deployment_lifecycle()

    @recorded_by_proxy
    def _deployment_lifecycle(self, variables=None):
        args, settings = _configuration(self, variables)
        expected_id = _deployment_id(self.get_settings_value("SUBSCRIPTION_ID"), args)
        with self.create_mgmt_client(
            CognitiveServicesManagementClient, api_version=settings["api_version"], logging_enable=False
        ) as client:
            with pytest.raises(ResourceNotFoundError) as error:
                client.deployments.get(*args)
            _assert_deployment_not_found(error.value)
            try:
                # A failed response or poll can still leave a deployment behind.
                created = client.deployments.begin_create_or_update(
                    *args,
                    _deployment_body(settings),
                    raw_response_hook=ResponseDiagnostics(settings["api_version"], "create", resource="Deployment"),
                ).result()
                _assert_deployment(created, expected_id, settings, is_live=self.is_live)
                _assert_deployment(client.deployments.get(*args), expected_id, settings, is_live=self.is_live)
            finally:
                original_error = sys.exc_info()[0] is not None
                try:
                    client.deployments.begin_delete(
                        *args,
                        raw_response_hook=ResponseDiagnostics(settings["api_version"], "delete", resource="Deployment"),
                    ).result()
                except Exception as error:  # Cleanup must not mask a create/poll/assertion failure.
                    cleanup_failed(error, original_error, resource="Deployment")
            with pytest.raises(ResourceNotFoundError) as error:
                client.deployments.get(*args)
            _assert_deployment_not_found(error.value)
        return settings


class TestDeploymentLifecycleAsync(AzureMgmtRecordedTestCase):
    @pytest.mark.asyncio
    async def test_deployment_lifecycle(self):
        await self._deployment_lifecycle()

    @recorded_by_proxy_async
    async def _deployment_lifecycle(self, variables=None):
        args, settings = _configuration(self, variables)
        subscription = self.get_settings_value("SUBSCRIPTION_ID")
        expected_id = _deployment_id(subscription, args)
        credential = self.get_credential(AsyncClient, is_async=True)
        async with AsyncExitStack() as stack:
            stack.push_async_callback(credential.close)
            client = await stack.enter_async_context(
                self.create_client_from_credential(
                    AsyncClient,
                    credential,
                    subscription_id=subscription,
                    api_version=settings["api_version"],
                    logging_enable=False,
                )
            )
            with pytest.raises(ResourceNotFoundError) as error:
                await client.deployments.get(*args)
            _assert_deployment_not_found(error.value)
            try:
                poller = await client.deployments.begin_create_or_update(
                    *args,
                    _deployment_body(settings),
                    raw_response_hook=ResponseDiagnostics(settings["api_version"], "create", resource="Deployment"),
                )
                _assert_deployment(await poller.result(), expected_id, settings, is_live=self.is_live)
                _assert_deployment(await client.deployments.get(*args), expected_id, settings, is_live=self.is_live)
            finally:
                original_error = sys.exc_info()[0] is not None
                try:
                    poller = await client.deployments.begin_delete(
                        *args,
                        raw_response_hook=ResponseDiagnostics(settings["api_version"], "delete", resource="Deployment"),
                    )
                    await poller.result()
                except Exception as error:  # Cleanup must not mask a create/poll/assertion failure.
                    cleanup_failed(error, original_error, resource="Deployment")
            with pytest.raises(ResourceNotFoundError) as error:
                await client.deployments.get(*args)
            _assert_deployment_not_found(error.value)
        return settings
