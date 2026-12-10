# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Shared create cases and live fixtures.

The partition-key cases are read from partition_key_reference_cases.json. The
compiled part of the SDK (azure.cosmos._rust) has its own tests that read the
same file. The Unicode strings check that text is stored unchanged.
"""

import json
import logging
import os
from pathlib import Path
from unittest.mock import Mock
import uuid

import pytest

from common._rust_checks import adapter_name
from config.provisioning import create_owned_container
from config.resources import wait_for_container_aad
from config.settings import TestSettings
from common.throughput_fixtures import owned_database

from azure.cosmos import CosmosClient, exceptions

_LOGGER = logging.getLogger(__name__)

CASES = json.loads(Path(__file__).with_name("partition_key_reference_cases.json").read_text(encoding="utf-8"))
# (client no_response setting, call options, expect an empty result)
RESPONSE_MODES = [
    pytest.param(False, {}, False, id="body-default"),
    pytest.param(True, {}, True, id="suppressed-client-default"),
    pytest.param(False, {"no_response": True}, True, id="suppressed-call"),
    pytest.param(True, {"no_response": False}, False, id="body-call-override"),
]
UNICODE_KEY = "€€ کلید پارتیشن विभाजन कुंजी \t123"  # cspell:disable-line
UNICODE_CONTENT = (
    "Line Separator (\u2028) & Paragraph Separator (\u2029) & Next Line (\x85) & نیم\u200cفاصله"  # cspell:disable-line
)
ENCODING_CASES = [
    pytest.param({"id": "unicode-key", "pk": UNICODE_KEY}, id="unicode-partition-key"),
    pytest.param({"id": "unicode-separators", "pk": "pk", "unicode_content": UNICODE_CONTENT}, id="unicode-separators"),
]


@pytest.fixture(scope="module", name="variant_database")
def _variant_database_fixture():
    with CosmosClient(os.environ["ACCOUNT_HOST"], os.environ["ACCOUNT_KEY"], timeout=30) as client:
        with owned_database(client, "create_variants_" + uuid.uuid4().hex) as database:
            yield database


@pytest.fixture(name="make_variant_container")
def _make_variant_container_fixture(variant_database, request):
    owned = []

    def create(definition, **kwargs):
        name = "variant_" + uuid.uuid4().hex
        owned.append(name)
        try:
            container = create_owned_container(variant_database, id=name, partition_key=definition, **kwargs)
        except exceptions.CosmosResourceExistsError:
            owned.remove(name)
            raise
        key = ["aad-readiness"] * len(definition["paths"]) if definition["kind"] == "MultiHash" else "aad-readiness"
        wait_for_container_aad(variant_database.id, name, key=key, query=True)
        return container

    try:
        yield create
    finally:
        for name in reversed(owned):
            try:
                variant_database.delete_container(name)
            except exceptions.CosmosResourceNotFoundError:
                pass
            except exceptions.CosmosHttpResponseError as error:
                # Log the service's error details on one line before the traceback.
                _LOGGER.error(
                    "Variant container cleanup failed: test=%s database=%s container=%s "
                    "configured_auth=ACCOUNT_KEY backend=rust status=%s substatus=%s "
                    "activity_id=%s service_message=%s",
                    request.node.nodeid,
                    variant_database.id,
                    name,
                    error.status_code,
                    error.sub_status,
                    error.headers.get("x-ms-activity-id"),
                    error.http_error_message,
                )
                raise


def shared_container(client, *, single_partition=False):
    """Return a /pk container created at session start (multi-partition unless single_partition).

    Like legacy, tests that need only the /pk path use it instead of creating a container.
    """
    container_id = (TestSettings.TEST_SINGLE_PARTITION_CONTAINER_ID if single_partition
                    else TestSettings.TEST_MULTI_PARTITION_CONTAINER_ID)
    return client.get_database_client(TestSettings.TEST_DATABASE_ID).get_container_client(container_id)


def unique_case_body(case):
    """Copy the case body with a unique id, so repeated cases don't collide in the shared container."""
    return dict(case["body"], id=f"{case['body']['id']}-{uuid.uuid4().hex}")


def observe_rust_create(monkeypatch, client, *, asynchronous=False):
    """Wrap the Rust create function so tests can count calls and inspect their arguments."""
    assert adapter_name(client) == "rust"
    from azure.cosmos import _rust

    name = "create_item_async" if asynchronous else "create_item"
    rust_create = Mock(wraps=getattr(_rust, name))
    monkeypatch.setattr(_rust, name, rust_create)
    return rust_create


def assert_created(created, body, suppressed, rust_create):
    rust_create.assert_called_once()
    if suppressed:
        assert created == {}
    else:
        assert_fields(created, body)
    assert created.get_response_headers().get("etag"), "Create lost response headers"


def assert_fields(actual, expected):
    for key, value in expected.items():
        assert actual[key] == value, f"Stored field changed: {key}"
