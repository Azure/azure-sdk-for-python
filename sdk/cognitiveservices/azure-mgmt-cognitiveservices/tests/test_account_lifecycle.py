# --------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.
# --------------------------------------------------------------------------
"""Record account lifecycle tests in a resource group reserved for SDK testing.

Set AZURE_SUBSCRIPTION_ID, AZURE_RESOURCE_GROUP, and AZURE_COGNITIVE_SERVICES_LOCATION.
The tests create an AIServices S0 account without sending inference requests, then
delete and purge only the uniquely named account they created. Local/key
authentication is disabled to comply with Entra-only account policies.
"""

import logging
import os
import re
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
    add_general_regex_sanitizer,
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

RESOURCE_TYPE = "Microsoft.CognitiveServices/accounts"
SANITIZED_ACCOUNT_NAME = "sanitized-test-account"
ACCOUNT_KIND = "AIServices"
SKU_NAME = "S0"
LOGGER = logging.getLogger("cognitiveservices.account_contract")
UUID_PATTERN = r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"
SANITIZED_UUID = "00000000-0000-0000-0000-000000000000"


@pytest.fixture(autouse=True)
def account_contract_logging(caplog):
    caplog.set_level(logging.INFO, logger=LOGGER.name)


@pytest.fixture(autouse=True)
def account_polling_sleep(patch_sleep, patch_async_sleep):
    """Keep recorded Retry-After headers from delaying playback."""


def _configuration(
    test: AzureMgmtRecordedTestCase, variables: Optional[dict[str, str]]
) -> tuple[tuple[str, str], dict[str, str]]:
    sanitize_polling_query()
    for path in (
        "$.id",
        "$..properties.internalId",
        "$..amlWorkspace.internalId",
        "$..systemData.createdBy",
        "$..systemData.lastModifiedBy",
        "$..etag",
    ):
        add_body_key_sanitizer(json_path=path, value="Sanitized", function_scoped=True)
    for header in ("Request-Context", "X-MSEdge-Ref", "x-ms-request-id", "x-ms-client-request-id"):
        add_header_regex_sanitizer(key=header, value="Sanitized", function_scoped=True)
    add_general_regex_sanitizer(
        regex=rf"\b{UUID_PATTERN}\b",
        value=SANITIZED_UUID,
        function_scoped=True,
    )

    if test.is_live:
        version = api_version(test, variables)
        recorded_version = "<not playback>"
    else:
        set_custom_default_matcher(ignored_query_parameters="api-version")
        recorded_version = api_version(test, variables)
        version = DEFAULT_API_VERSION
    LOGGER.info("Account contract api_version=%s recorded_api_version=%s", version, recorded_version)

    if not test.is_live:
        if not variables or variables.get("account_name") != SANITIZED_ACCOUNT_NAME or not variables.get("location"):
            pytest.fail("Re-record the account lifecycle test with sanitized account_name and location variables.")
        return ("sanitized-resource-group", variables["account_name"]), {
            "api_version": version,
            "location": variables["location"],
        }

    required = ("AZURE_SUBSCRIPTION_ID", "AZURE_RESOURCE_GROUP", "AZURE_COGNITIVE_SERVICES_LOCATION")
    missing = [key for key in required if not os.environ.get(key, "").strip()]
    if missing:
        pytest.fail("Set these variables before recording account tests: " + ", ".join(missing))
    _, group, location = (os.environ[key].strip() for key in required)
    name = "sdkacct" + uuid4().hex[:16]
    add_general_string_sanitizer(target=name, value=SANITIZED_ACCOUNT_NAME, function_scoped=True)
    return (group, name), {"api_version": version, "location": location}


def _account_body(location: str, account_name: str, tags: dict[str, str]) -> models.Account:
    return models.Account(
        kind=ACCOUNT_KIND,
        location=location,
        properties=models.AccountProperties(
            allow_project_management=True,
            custom_sub_domain_name=account_name,
            disable_local_auth=True,
        ),
        sku=models.Sku(name=SKU_NAME),
        tags=tags,
    )


def _assert_account(
    account: models.Account,
    expected_id: str,
    account_name: str,
    location: str,
    tags: dict[str, str],
    *,
    is_live: bool,
) -> None:
    assert account.id and account.id.lower() == (expected_id if is_live else "Sanitized").lower()
    assert account.name == (account_name if is_live else SANITIZED_ACCOUNT_NAME)
    assert account.type and account.type.lower() == RESOURCE_TYPE.lower()
    assert account.kind == ACCOUNT_KIND
    assert account.location and account.location.lower() == location.lower()
    assert account.properties is not None
    assert account.properties.provisioning_state == "Succeeded"
    assert account.properties.allow_project_management is True
    assert account.properties.disable_local_auth is True
    assert account.properties.custom_sub_domain_name == (account_name if is_live else SANITIZED_ACCOUNT_NAME)
    assert account.sku is not None and account.sku.name == SKU_NAME
    assert account.tags == tags


def _account_id(subscription: str, group: str, account_name: str) -> str:
    return f"/subscriptions/{subscription}/resourceGroups/{group}/providers/" f"{RESOURCE_TYPE}/{account_name}"


def _cleanup_account(client, args: tuple[str, str], location: str, original_error: bool, api_version: str) -> None:
    group, account_name = args
    cleanup_errors = []
    try:
        client.accounts.begin_delete(
            *args,
            raw_response_hook=ResponseDiagnostics(api_version, "delete", resource="Account"),
        ).result()
    except ResourceNotFoundError:
        pass
    except Exception as error:  # Cleanup must not mask a create/poll/assertion failure.
        cleanup_errors.append(error)

    try:
        client.deleted_accounts.begin_purge(
            location,
            group,
            account_name,
            raw_response_hook=ResponseDiagnostics(api_version, "purge", resource="Account"),
        ).result()
    except Exception as error:  # Purge the test-created account even if the delete poll failed.
        cleanup_errors.append(error)

    if cleanup_errors:
        cleanup_failed(cleanup_errors[0], original_error, resource="Account")


def test_account_create_disables_local_authentication():
    body = _account_body("eastus", SANITIZED_ACCOUNT_NAME, {"sdk-contract-test": "created"})

    assert body.as_dict()["properties"]["disableLocalAuth"] is True


def test_account_metadata_sanitizers_cover_workspace_and_polling_uuids(monkeypatch):
    body_sanitizers = []
    regex_sanitizers = []
    monkeypatch.setattr("test_account_lifecycle.sanitize_polling_query", lambda: None)
    monkeypatch.setattr(
        "test_account_lifecycle.add_body_key_sanitizer", lambda **kwargs: body_sanitizers.append(kwargs)
    )
    monkeypatch.setattr(
        "test_account_lifecycle.add_header_regex_sanitizer",
        lambda **_: None,
    )
    monkeypatch.setattr(
        "test_account_lifecycle.add_general_regex_sanitizer",
        lambda **kwargs: regex_sanitizers.append(kwargs),
    )
    monkeypatch.setattr("test_account_lifecycle.set_custom_default_matcher", lambda **_: None)

    _configuration(
        SimpleNamespace(is_live=False),
        {"api_version": "2026-11-15-preview", "account_name": SANITIZED_ACCOUNT_NAME, "location": "eastus"},
    )

    assert any(sanitizer["json_path"] == "$..amlWorkspace.internalId" for sanitizer in body_sanitizers)
    uuid_sanitizer = next(sanitizer for sanitizer in regex_sanitizers if sanitizer["value"] == SANITIZED_UUID)
    operation_id = "12345678-1234-5678-90ab-cdef12345678"
    assert re.fullmatch(uuid_sanitizer["regex"], operation_id)
    assert uuid_sanitizer["function_scoped"] is True


def test_playback_uses_sdk_default_api_version_for_client(monkeypatch, caplog):
    recorded_version = "2020-01-01"
    variables = {
        "api_version": recorded_version,
        "account_name": SANITIZED_ACCOUNT_NAME,
        "location": "eastus",
    }
    monkeypatch.setattr("test_account_lifecycle.sanitize_polling_query", lambda: None)
    monkeypatch.setattr("test_account_lifecycle.add_body_key_sanitizer", lambda **_: None)
    monkeypatch.setattr("test_account_lifecycle.add_header_regex_sanitizer", lambda **_: None)
    monkeypatch.setattr("test_account_lifecycle.add_general_regex_sanitizer", lambda **_: None)
    monkeypatch.setattr("test_account_lifecycle.set_custom_default_matcher", lambda **_: None)
    caplog.set_level(logging.INFO, logger=LOGGER.name)

    _, settings = _configuration(SimpleNamespace(is_live=False), variables)

    assert settings["api_version"] == DEFAULT_API_VERSION
    assert settings["location"] == variables["location"]
    assert variables["api_version"] == recorded_version
    assert f"api_version={DEFAULT_API_VERSION} recorded_api_version={recorded_version}" in caplog.text


class TestAccountLifecycle(AzureMgmtRecordedTestCase):
    def test_account_lifecycle(self):
        self._account_lifecycle()

    @recorded_by_proxy
    def _account_lifecycle(self, variables=None):
        args, settings = _configuration(self, variables)
        group, account_name = args
        location = settings["location"]
        expected_id = _account_id(self.get_settings_value("SUBSCRIPTION_ID"), group, account_name)
        initial_tags = {"sdk-contract-test": "created"}
        updated_tags = {"sdk-contract-test": "updated"}

        with self.create_mgmt_client(
            CognitiveServicesManagementClient, api_version=settings["api_version"], logging_enable=False
        ) as client:
            with pytest.raises(ResourceNotFoundError):
                client.accounts.get(*args)
            try:
                created = client.accounts.begin_create(
                    *args,
                    _account_body(location, account_name, initial_tags),
                    raw_response_hook=ResponseDiagnostics(settings["api_version"], "create", resource="Account"),
                ).result()
                _assert_account(created, expected_id, account_name, location, initial_tags, is_live=self.is_live)
                _assert_account(
                    client.accounts.get(*args), expected_id, account_name, location, initial_tags, is_live=self.is_live
                )

                updated = client.accounts.begin_update(
                    *args,
                    models.Account(tags=updated_tags),
                    raw_response_hook=ResponseDiagnostics(settings["api_version"], "update", resource="Account"),
                ).result()
                _assert_account(updated, expected_id, account_name, location, updated_tags, is_live=self.is_live)
                _assert_account(
                    client.accounts.get(*args), expected_id, account_name, location, updated_tags, is_live=self.is_live
                )
            finally:
                original_error = sys.exc_info()[0] is not None
                _cleanup_account(client, args, location, original_error, settings["api_version"])

            with pytest.raises(ResourceNotFoundError):
                client.accounts.get(*args)
        return {"account_name": SANITIZED_ACCOUNT_NAME, "location": location, "api_version": settings["api_version"]}


class TestAccountLifecycleAsync(AzureMgmtRecordedTestCase):
    @pytest.mark.asyncio
    async def test_account_lifecycle(self):
        await self._account_lifecycle()

    @recorded_by_proxy_async
    async def _account_lifecycle(self, variables=None):
        args, settings = _configuration(self, variables)
        group, account_name = args
        location = settings["location"]
        subscription = self.get_settings_value("SUBSCRIPTION_ID")
        expected_id = _account_id(subscription, group, account_name)
        initial_tags = {"sdk-contract-test": "created"}
        updated_tags = {"sdk-contract-test": "updated"}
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
            with pytest.raises(ResourceNotFoundError):
                await client.accounts.get(*args)
            try:
                poller = await client.accounts.begin_create(
                    *args,
                    _account_body(location, account_name, initial_tags),
                    raw_response_hook=ResponseDiagnostics(settings["api_version"], "create", resource="Account"),
                )
                created = await poller.result()
                _assert_account(created, expected_id, account_name, location, initial_tags, is_live=self.is_live)
                fetched = await client.accounts.get(*args)
                _assert_account(fetched, expected_id, account_name, location, initial_tags, is_live=self.is_live)

                poller = await client.accounts.begin_update(
                    *args,
                    models.Account(tags=updated_tags),
                    raw_response_hook=ResponseDiagnostics(settings["api_version"], "update", resource="Account"),
                )
                updated = await poller.result()
                _assert_account(updated, expected_id, account_name, location, updated_tags, is_live=self.is_live)
                fetched = await client.accounts.get(*args)
                _assert_account(fetched, expected_id, account_name, location, updated_tags, is_live=self.is_live)
            finally:
                original_error = sys.exc_info()[0] is not None
                await _cleanup_account_async(client, args, location, original_error, settings["api_version"])

            with pytest.raises(ResourceNotFoundError):
                await client.accounts.get(*args)
        return {"account_name": SANITIZED_ACCOUNT_NAME, "location": location, "api_version": settings["api_version"]}


async def _cleanup_account_async(
    client, args: tuple[str, str], location: str, original_error: bool, api_version: str
) -> None:
    group, account_name = args
    cleanup_errors = []
    try:
        poller = await client.accounts.begin_delete(
            *args,
            raw_response_hook=ResponseDiagnostics(api_version, "delete", resource="Account"),
        )
        await poller.result()
    except ResourceNotFoundError:
        pass
    except Exception as error:  # Cleanup must not mask a create/poll/assertion failure.
        cleanup_errors.append(error)

    try:
        poller = await client.deleted_accounts.begin_purge(
            location,
            group,
            account_name,
            raw_response_hook=ResponseDiagnostics(api_version, "purge", resource="Account"),
        )
        await poller.result()
    except Exception as error:  # Purge the test-created account even if the delete poll failed.
        cleanup_errors.append(error)

    if cleanup_errors:
        cleanup_failed(cleanup_errors[0], original_error, resource="Account")
