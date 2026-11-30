# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Token credentials for tests that sign in with a token instead of the account key.

Provides a sync and an async token credential. By default both build a token that
the emulator accepts, made from ACCOUNT_KEY. Having an account key does not turn on
token tests for a live account. If COSMOS_AAD_TENANT_ID, COSMOS_AAD_CLIENT_ID and
COSMOS_AAD_CLIENT_SECRET are all set, the helpers return a real azure-identity
credential instead.
"""
from __future__ import annotations

import base64
import json
import os
import time

import pytest
from azure.core.credentials import AccessToken
from azure.identity import ClientSecretCredential
from azure.identity.aio import ClientSecretCredential as AsyncClientSecretCredential

_ACCOUNT_KEY_VARIABLE = "ACCOUNT_KEY"
# Set all three to run against a real Microsoft Entra tenant instead of the emulator.
_AAD_ENV = ("COSMOS_AAD_TENANT_ID", "COSMOS_AAD_CLIENT_ID", "COSMOS_AAD_CLIENT_SECRET")


def have_real_aad() -> bool:
    """Return True when all three COSMOS_AAD_* variables are set."""
    return all(os.environ.get(v) for v in _AAD_ENV)


def _is_emulator_host() -> bool:
    """Return True when ACCOUNT_HOST contains localhost or 127.0.0.1. Does not contact
    the host.
    """
    host = os.environ.get("ACCOUNT_HOST", "")
    return "localhost" in host or "127.0.0.1" in host


def token_auth_configured() -> bool:
    """Return True when token tests can run: ACCOUNT_HOST points at the emulator, or
    all three COSMOS_AAD_* variables are set.

    This only checks settings. It does not check that a token can be fetched or
    that the account accepts it.
    """
    return _is_emulator_host() or have_real_aad()


def skip_unless_token_auth():
    """Skip the test unless token_auth_configured() returns True."""
    return pytest.mark.skipif(
        not token_auth_configured(),
        reason="Token sign-in tests need the emulator (ACCOUNT_HOST=localhost) or "
               "COSMOS_AAD_TENANT_ID, COSMOS_AAD_CLIENT_ID and COSMOS_AAD_CLIENT_SECRET set.",
    )


def _mint_emulator_token(master_key: str) -> AccessToken:
    """Build a token the emulator accepts from the account key."""
    header = ('{"typ":"JWT","alg":"RS256","x5t":"CosmosEmulatorPrimaryMaster",'
              '"kid":"CosmosEmulatorPrimaryMaster"}')
    claim = {"aud": "https://localhost.localhost",
             "iss": "https://sts.fake-issuer.net/7b1999a1-dfd7-440e-8204-00170979b984",
             "iat": int(time.time()), "nbf": int(time.time()), "exp": int(time.time() + 7200),
             "appid": "localhost", "appidacr": "1", "idp": "https://localhost:8081/",
             "oid": "96313034-4739-43cb-93cd-74193adbe5b6", "sub": "localhost",
             "tid": "EmulatorFederation", "ver": "1.0", "scp": "user_impersonation"}

    def b64(raw: bytes) -> str:
        return base64.urlsafe_b64encode(raw).decode("utf-8").rstrip("=")

    token = "{}.{}.{}".format(
        b64(header.encode()), b64(json.dumps(claim).replace(" ", "").encode()),
        b64(master_key.encode()),
    )
    return AccessToken(token, int(time.time() + 7200))


class SyncTokenCredential:
    """Emulator token credential with a sync get_token."""

    def get_token(self, *scopes, **kwargs) -> AccessToken:  # noqa: D401
        return _mint_emulator_token(os.environ[_ACCOUNT_KEY_VARIABLE])


class AsyncTokenCredential:
    """Emulator token credential with an async get_token.

    It does not start or pick an event loop; the client calls it on the
    application's loop.
    """

    async def get_token(self, *scopes, **kwargs) -> AccessToken:  # noqa: D401
        return _mint_emulator_token(os.environ[_ACCOUNT_KEY_VARIABLE])


def make_sync_token_credential():
    """Return a sync token credential: real Microsoft Entra if configured, otherwise
    the emulator one.
    """
    if have_real_aad():
        return ClientSecretCredential(
            os.environ["COSMOS_AAD_TENANT_ID"], os.environ["COSMOS_AAD_CLIENT_ID"],
            os.environ["COSMOS_AAD_CLIENT_SECRET"],
        )
    return SyncTokenCredential()


def make_async_token_credential():
    """Return an async token credential: real Microsoft Entra if configured, otherwise
    the emulator one.
    """
    if have_real_aad():
        return AsyncClientSecretCredential(
            os.environ["COSMOS_AAD_TENANT_ID"], os.environ["COSMOS_AAD_CLIENT_ID"],
            os.environ["COSMOS_AAD_CLIENT_SECRET"],
        )
    return AsyncTokenCredential()

