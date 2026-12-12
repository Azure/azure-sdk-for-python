# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Offline checks for create-item fixture authentication, prerequisites, and observers."""

import pytest


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "aio"])
@pytest.mark.parametrize("failure", [None, "data-client", "database", "container", "delete"])
def test_none_options_closes_clients_and_deletes_owned_database(monkeypatch, asynchronous, failure):
    """The test class closes both clients and deletes the database it created, even when a setup step fails."""
    import unittest
    from unittest.mock import AsyncMock, MagicMock, Mock

    from azure.core.utils import CaseInsensitiveDict
    from azure.cosmos import CosmosDict
    from create_item.aio import test_none_options as aio
    from create_item.sync import test_none_options as sync

    module = aio if asynchronous else sync
    suffix = "_async" if asynchronous else ""
    cls = aio.TestNoneOptionsAsync if asynchronous else sync.TestNoneOptions
    case = cls(f"test_container_create_item_none_options{suffix}")
    key, data, database = MagicMock(), MagicMock(), MagicMock()
    events = []
    method = AsyncMock if asynchronous else Mock

    def stage(name, value=None):
        def action(*_args, **_kwargs):
            events.append(name)
            if name == failure:
                raise RuntimeError(name)
            return value
        return action

    key.close = method(side_effect=stage("key-close"))
    data.close = method(side_effect=stage("data-close"))
    key.create_database = method(side_effect=stage("database", database))
    database.create_container = method(side_effect=stage("container"))
    key.delete_database = method(side_effect=stage("delete"))
    container = data.get_database_client.return_value.get_container_client.return_value
    container.create_item = method(return_value=CosmosDict({}, response_headers=CaseInsensitiveDict({"etag": "1"})))
    monkeypatch.setattr(module, "create_setup_client" + suffix, Mock(return_value=key))
    monkeypatch.setattr(module, "create_data_client" + suffix, Mock(side_effect=stage("data-client", data)))

    result = unittest.TestResult()
    case.run(result)
    assert not result.failures
    assert len(result.errors) == int(failure is not None)
    if failure:
        assert f"RuntimeError: {failure}" in result.errors[0][1]
    cleanup = [name for name in events if name in {"key-close", "data-close", "delete"}]
    if failure == "data-client":
        assert cleanup == ["key-close"]
    elif failure == "database":
        assert cleanup == ["data-close", "key-close"]
    else:
        assert cleanup == ["delete", "data-close", "key-close"]
        key.delete_database.assert_called_once_with(case._db_id)
    key.get_database_client.assert_not_called()
    data.create_database.assert_not_called()
    data.delete_database.assert_not_called()


@pytest.mark.parametrize("mode", ["key", "aad"])
@pytest.mark.parametrize("surface", ["sync", "aio"])
@pytest.mark.parametrize("entrypoint", ["contract_fixture", "partition_keys", "unicode", "large_cjk", "header_fixture"])
def test_create_fixtures_use_configured_data_auth(monkeypatch, mode, surface, entrypoint):
    """Verify each create fixture uses the configured credential for data operations."""
    import asyncio
    import importlib
    from types import SimpleNamespace
    import unittest
    from unittest.mock import AsyncMock, MagicMock, Mock

    from config import clients

    asynchronous = surface == "aio"
    monkeypatch.setattr(clients.TestSettings, "host", "https://configured-auth.invalid")
    monkeypatch.setattr(clients.TestSettings, "masterKey", "offline-account-key")
    monkeypatch.setattr(clients.TestSettings, "is_emulator", False)
    monkeypatch.setattr(clients.TestSettings, "data_auth_mode", mode)
    token = object()
    credential = Mock(return_value=token)
    monkeypatch.setattr(clients, "_aad_credential", credential)
    data_client = MagicMock()
    data_client.__enter__.return_value = data_client
    data_client.__aenter__.return_value = data_client
    data_client.close = AsyncMock() if asynchronous else Mock()
    constructor = Mock(return_value=data_client)
    monkeypatch.setattr(clients, "AsyncCosmosClient" if asynchronous else "CosmosClient", constructor)
    container = data_client.get_database_client.return_value.get_container_client.return_value
    stored = {}

    def create(body, **_kwargs):
        stored.clear()
        stored.update(body)
        return dict(body)

    mock_type = AsyncMock if asynchronous else Mock
    container.create_item = mock_type(side_effect=create)
    container.read_item = mock_type(side_effect=lambda *_args, **_kwargs: dict(stored))
    container.delete_item = mock_type()
    module_name = "test_headers" if entrypoint == "header_fixture" else (
        "test_input_variants" if entrypoint in {"partition_keys", "unicode"} else "test_contracts"
    )
    module = importlib.import_module(f"create_item.{surface}.{module_name}")
    if entrypoint == "header_fixture":
        key_client = MagicMock()
        key_client.close = mock_type()
        key_client.delete_database = mock_type()
        key_client.__aenter__.return_value = key_client
        key_database = MagicMock()
        key_database.create_container = mock_type()
        key_client.create_database = mock_type(return_value=key_database)
        key_constructor = Mock(return_value=key_client)
        monkeypatch.setattr(module, "CosmosClient", key_constructor)
        cls = module.TestHeadersAsync if asynchronous else module.TestHeaders
        method = "test_container_create_item_throughput_bucket" + ("_async" if asynchronous else "")

        def verify(case):
            assert case.client is data_client
            assert case.container is container

        async def verify_async(case):
            verify(case)

        monkeypatch.setattr(cls, method, verify_async if asynchronous else verify)
        result = unittest.TestResult()
        unittest.TestSuite([cls(method)]).run(result)
        assert result.testsRun == 1
        assert result.errors == result.failures == []
        key_constructor.assert_called_once_with(module.HOST, module.KEY)
        key_client.delete_database.assert_called_once()
        key_client.close.assert_called_once()
        data_client.close.assert_called_once()
    elif entrypoint == "contract_fixture":
        fixture = module._contract_client_fixture.__wrapped__(SimpleNamespace(param={}))
        if asynchronous:
            async def consume():
                assert await anext(fixture) is data_client
                await fixture.aclose()
            asyncio.run(consume())
        else:
            assert next(fixture) is data_client
            fixture.close()
    else:
        monkeypatch.setattr(module, "observe_create", Mock())
        monkeypatch.setattr(module, "assert_created", Mock())
        monkeypatch.setattr(module, "assert_fields", Mock())
        if entrypoint == "large_cjk":
            monkeypatch.setattr(module, "assert_create_body", Mock())
        args = {"monkeypatch": monkeypatch}
        if entrypoint == "partition_keys":
            function = module.test_partitioned_collection_partition_key_extraction_special_chars
            args.update(
                variant_database=SimpleNamespace(id="offline-db"),
                make_variant_container=Mock(return_value=SimpleNamespace(id="offline-container")),
                case=module.CASES[0], client_suppressed=False, options={}, suppressed=False,
            )
        elif entrypoint == "unicode":
            function = module.test_unicode_characters_in_partition_key
            args["body"] = {"id": "offline", "pk": "\u00e9"}
        else:
            function = module.test_compact_utf8_large_cjk_item_stays_under_wire_limit
        if asynchronous:
            asyncio.run(function(**args))
        else:
            function(**args)
        container.create_item.assert_called_once()
    constructor.assert_called_once()
    assert constructor.call_args.args == (
        clients.TestSettings.host, token if mode == "aad" else clients.TestSettings.masterKey
    )
    if mode == "aad":
        credential.assert_called_once_with(asynchronous)
    else:
        credential.assert_not_called()


@pytest.mark.parametrize("surface", ["sync", "aio"])
def test_aad_gap_skips_precede_fixture_setup(surface):
    """The Microsoft Entra ID create-item tests are skipped by a ``driver-gap`` mark
    before any fixture setup runs.
    """
    import importlib

    module = importlib.import_module(f"create_item.{surface}.test_contracts")
    for name in ("test_compact_utf8_item_write_with_aad", "test_aad_credentials"):
        function = getattr(module, name)
        skips = [mark for mark in function.pytestmark if mark.name == "skip"]
        assert len(skips) == 1
        assert skips[0].kwargs["reason"].startswith("driver-gap:")
        assert not any(mark.name == "skipif" for mark in function.pytestmark)


def test_default_session_requires_session_before_provisioning(monkeypatch):
    """The default-consistency test fails on a non-Session account before it creates a database."""
    from unittest.mock import MagicMock
    from create_item.sync.test_user_configs import TestUserConfigs

    case = TestUserConfigs("test_default_account_consistency")
    case.key_client = MagicMock()
    case.data_client = MagicMock()
    monkeypatch.setattr(
        "create_item.sync.test_user_configs.read_account",
        lambda endpoint, key: {"userConsistencyPolicy": {"defaultConsistencyLevel": "BoundedStaleness"}},
    )
    with pytest.raises(AssertionError, match="BoundedStaleness"):
        case.test_default_account_consistency()
    case.key_client.create_database.assert_not_called()
    case.data_client.get_database_client.assert_not_called()


def test_async_suppression_observer_uses_last_write_session(monkeypatch):
    """The async test reads the items back using the session token from its last write."""
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock

    from create_item.aio import test_contracts as contracts
    from azure.core.utils import CaseInsensitiveDict
    from azure.cosmos import CosmosDict, exceptions

    stored = []
    tokens = []
    create_spy = MagicMock()

    async def create(body, **kwargs):
        if len(stored) == 4:
            raise exceptions.CosmosResourceExistsError(status_code=409)
        item = dict(body)
        create_spy(None, SimpleNamespace(item_id=item["id"]))
        stored.append(item)
        tokens.append(f"0:-1#{len(stored)}")
        return CosmosDict(
            {} if kwargs.get("no_response", True) else item,
            response_headers=CaseInsensitiveDict({"x-ms-session-token": tokens[-1]}),
        )

    async def query(_query, **kwargs):
        # A fresh reader need not see the writes without the writer's token.
        if kwargs.get("session_token") == tokens[-1]:
            for item in stored:
                yield item

    writer = MagicMock(id="container")
    writer.create_item = AsyncMock(side_effect=create)
    reader = MagicMock()
    reader.query_items.side_effect = query
    client = MagicMock()
    client.get_database_client.return_value.get_container_client.return_value = writer
    observer = MagicMock()
    observer.get_database_client.return_value.get_container_client.return_value = reader
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=observer)
    context.__aexit__ = AsyncMock(return_value=False)
    monkeypatch.setattr(contracts.clients, "create_data_client_async", MagicMock(return_value=context))
    monkeypatch.setattr(contracts, "observe_create", MagicMock(return_value=create_spy))
    asyncio.run(contracts.test_document_crud_response_payload_on_write_disabled(
        client, monkeypatch,
    ))
    reader.query_items.assert_called_once_with(
        "SELECT * FROM c", partition_key=stored[0]["pk"], session_token=tokens[-1],
    )
