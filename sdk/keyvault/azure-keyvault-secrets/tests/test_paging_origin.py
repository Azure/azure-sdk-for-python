# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
import json
from unittest.mock import AsyncMock, Mock

import pytest

from azure.core.pipeline import AsyncPipeline, Pipeline
from azure.keyvault.secrets import DeletedSecret, SecretClient, SecretProperties
from azure.keyvault.secrets._generated import KeyVaultClient
from azure.keyvault.secrets._generated.aio import KeyVaultClient as AsyncKeyVaultClient
from azure.keyvault.secrets.aio import SecretClient as AsyncSecretClient


VAULT = "https://vault.example.invalid"
OTHER = "https://other.example.invalid/secrets"
PAGERS = [
    ("list_properties_of_secrets", ()),
    ("list_properties_of_secret_versions", ("sample",)),
    ("list_deleted_secrets", ()),
]


def make_client(client_type, responses=(), *, mode="default", vault=VAULT, **kwargs):
    credential = Mock(spec_set=["get_token"])
    is_async = client_type is AsyncSecretClient
    send = AsyncMock() if is_async else Mock()
    send.side_effect = responses
    transport = Mock(send=send)
    if mode == "pipeline":
        kwargs["pipeline"] = (AsyncPipeline if is_async else Pipeline)(transport=transport, policies=[])
    elif mode == "policies":
        kwargs["policies"] = []
    elif mode == "generated_client":
        generated = AsyncKeyVaultClient if is_async else KeyVaultClient
        kwargs["generated_client"] = generated(vault, credential, policies=[], transport=transport)
    return client_type(vault, credential, transport=transport, **kwargs), credential, send


async def next_page(iterator):
    if hasattr(iterator, "__anext__"):
        return await anext(iterator)
    return next(iterator)


def response(status=200, *, headers=None, next_link=None):
    result = Mock(status_code=status, headers=headers or {}, content_type="application/json")
    result.json.return_value = {"value": [], "nextLink": next_link}
    result.text.return_value = json.dumps(result.json.return_value)
    return result


@pytest.mark.asyncio
@pytest.mark.parametrize("client_type", [SecretClient, AsyncSecretClient])
@pytest.mark.parametrize(("name", "args"), PAGERS)
@pytest.mark.parametrize(
    "mode, verify",
    [("default", True), ("default", False), ("policies", True), ("pipeline", True), ("generated_client", True)],
)
async def test_resume_rejects_other_vault_before_io(client_type, name, args, mode, verify):
    client, credential, send = make_client(client_type, mode=mode, verify_challenge_resource=verify)
    pages = getattr(client, name)(*args).by_page(continuation_token=OTHER)
    with pytest.raises(ValueError, match="configured HTTPS vault origin"):
        await next_page(pages)
    send.assert_not_called()
    credential.get_token.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("client_type", [SecretClient, AsyncSecretClient])
@pytest.mark.parametrize("mode", ["default", "policies", "pipeline", "generated_client"])
@pytest.mark.parametrize(
    "target",
    [
        "//other.example.invalid/secrets",
        VAULT + "//other.example.invalid/secrets",
        "https://user@vault.example.invalid/secrets",
        "https://vault.example.invalid.attacker.invalid/secrets",
        "https://vault.example.invalid%2eattacker.invalid/secrets",
        "https://vault.example.invalid:invalid/secrets",
        "https://[invalid",
    ],
)
async def test_ambiguous_or_invalid_continuations_are_rejected_before_io(client_type, mode, target):
    client, credential, send = make_client(client_type, mode=mode)
    with pytest.raises(ValueError, match="configured HTTPS vault origin"):
        await next_page(client.list_properties_of_secrets().by_page(continuation_token=target))
    send.assert_not_called()
    credential.get_token.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("client_type", [SecretClient, AsyncSecretClient])
@pytest.mark.parametrize("mode", ["default", "pipeline"])
@pytest.mark.parametrize(
    "target",
    [
        OTHER,
        VAULT + ":8443/secrets",
        "http://vault.example.invalid/secrets",
        VAULT + "//other.example.invalid/secrets",
    ],
)
async def test_service_next_link_stays_on_vault(client_type, mode, target):
    client, credential, send = make_client(client_type, [response(next_link=target)], mode=mode)
    pages = client.list_properties_of_secrets().by_page()
    await next_page(pages)
    with pytest.raises(ValueError, match="configured HTTPS vault origin"):
        await next_page(pages)
    assert send.call_count == 1
    credential.get_token.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("client_type", [SecretClient, AsyncSecretClient])
async def test_paging_redirect_stays_on_vault(client_type):
    client, credential, send = make_client(client_type, [response(307, headers={"location": OTHER})])
    with pytest.raises(ValueError, match="configured HTTPS vault origin"):
        await next_page(client.list_properties_of_secrets().by_page())
    assert send.call_count == 1
    credential.get_token.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("client_type", [SecretClient, AsyncSecretClient])
@pytest.mark.parametrize("mode", ["default", "policies", "pipeline", "generated_client"])
@pytest.mark.parametrize(
    "vault, authority",
    [
        (VAULT, "VAULT.example.invalid:443"),
        (VAULT + ":8443", "vault.example.invalid:8443"),
        ("https://[::1]", "[::1]:443"),
        ("https://vault.vault.azure.net", "vault.vault.azure.net:443"),
        ("https://vault.vault.usgovcloudapi.net", "vault.vault.usgovcloudapi.net:443"),
        ("https://vault.vault.azure.cn", "vault.vault.azure.cn:443"),
        ("https://vault.vault.microsoftazure.de", "vault.vault.microsoftazure.de:443"),
        ("https://vault.managedhsm.azure.net", "vault.managedhsm.azure.net:443"),
    ],
)
async def test_valid_next_link_can_be_followed_and_resumed(client_type, mode, vault, authority):
    link = f"https://{authority}/secrets?marker=two"
    client, _, send = make_client(
        client_type, [response(next_link=link), response(), response()], mode=mode, vault=vault
    )
    pager = client.list_properties_of_secrets()
    pages = pager.by_page()
    await next_page(pages)
    assert pages.continuation_token == link
    await next_page(pages)
    assert pages.continuation_token is None
    await next_page(pager.by_page(continuation_token=link))
    assert send.call_count == 3
    for call in send.call_args_list[1:]:
        assert "marker=two" in call.args[0].url
        assert "_paging_vault_url" not in call.kwargs


@pytest.mark.asyncio
@pytest.mark.parametrize("client_type", [SecretClient, AsyncSecretClient])
@pytest.mark.parametrize("mode", ["default", "policies", "pipeline", "generated_client"])
@pytest.mark.parametrize("token", ["/secrets?marker=two", "secrets?marker=two"])
async def test_relative_continuations_keep_the_configured_vault(client_type, mode, token):
    client, _, send = make_client(client_type, [response(next_link=token), response(), response()], mode=mode)
    pager = client.list_properties_of_secrets()
    pages = pager.by_page()
    await next_page(pages)
    assert pages.continuation_token == token
    await next_page(pages)
    await next_page(pager.by_page(continuation_token=token))
    assert send.call_count == 3
    for call in send.call_args_list[1:]:
        assert call.args[0].url.startswith(VAULT + "/secrets?")
        assert "marker=two" in call.args[0].url


@pytest.mark.asyncio
@pytest.mark.parametrize("client_type", [SecretClient, AsyncSecretClient])
@pytest.mark.parametrize("mode", ["default", "policies", "pipeline", "generated_client"])
async def test_empty_continuation_keeps_initial_page_behavior(client_type, mode):
    client, _, send = make_client(client_type, [response()], mode=mode)
    await next_page(client.list_properties_of_secrets().by_page(continuation_token=""))
    assert send.call_count == 1
    assert send.call_args.args[0].url.startswith(VAULT + "/secrets?")


@pytest.mark.asyncio
@pytest.mark.parametrize("client_type", [SecretClient, AsyncSecretClient])
@pytest.mark.parametrize(("name", "args"), PAGERS)
@pytest.mark.parametrize("mode", ["default", "policies", "pipeline", "generated_client"])
async def test_paging_converts_models_for_all_list_operations(client_type, name, args, mode):
    item = {"id": VAULT + "/secrets/sample/second", "attributes": {"enabled": True}, "tags": {"a": "b"}}
    if name == "list_deleted_secrets":
        item.update({"recoveryId": VAULT + "/deletedsecrets/sample", "deletedDate": 1700000000})
    first = response()
    first.json.return_value["value"] = [item]
    first.text.return_value = json.dumps(first.json.return_value)
    client, _, send = make_client(client_type, [first], mode=mode)
    result = await next_page(getattr(client, name)(*args))
    assert send.call_count == 1
    if name == "list_deleted_secrets":
        assert isinstance(result, DeletedSecret)
        assert result.recovery_id == item["recoveryId"]
        assert result.deleted_date is not None
    else:
        assert isinstance(result, SecretProperties)
    assert result.name == "sample"
    properties = result.properties if isinstance(result, DeletedSecret) else result
    assert properties.tags == {"a": "b"}


@pytest.mark.asyncio
@pytest.mark.parametrize("client_type", [SecretClient, AsyncSecretClient])
@pytest.mark.parametrize("mode", ["default", "pipeline"])
async def test_iterating_items_checks_subsequent_pages(client_type, mode):
    first = response(next_link=OTHER)
    first.json.return_value["value"] = [{"id": VAULT + "/secrets/sample", "attributes": {"enabled": True}}]
    client, _, send = make_client(client_type, [first], mode=mode)
    items = client.list_properties_of_secrets(max_page_size=1)
    send.assert_not_called()
    assert (await next_page(items)).name == "sample"
    assert "maxresults=1" in send.call_args.args[0].url
    with pytest.raises(ValueError, match="configured HTTPS vault origin"):
        await next_page(items)
    assert send.call_count == 1
