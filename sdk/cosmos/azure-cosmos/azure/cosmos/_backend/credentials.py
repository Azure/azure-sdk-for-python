# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Check the credential given to a client before any request is sent.

A client accepts an account key, a dictionary with a "masterKey" entry, or a Microsoft Entra
token credential. Only the async client accepts an async token credential. Resource tokens
are not supported.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Optional, Tuple

from ._async_credential_bridge import _is_coroutine_method

_RESOURCE_TOKEN_ERROR = (
    "CosmosClient does not support resource tokens or permission lists. "
    "Use an account key or a Microsoft Entra token credential."
)


def is_async_credential(credential: Any) -> bool:
    """Return True if the async client must call this credential on an event loop.

    :param credential: The credential to inspect. Its methods are not called.
    :type credential: typing.Any
    :return: Whether the credential is asynchronous.
    :rtype: bool
    """
    return (
        hasattr(credential, "__aenter__")
        or _is_coroutine_method(credential, "get_token")
        or _is_coroutine_method(credential, "get_token_info")
    )


def validate_credential(credential: Any) -> None:
    """Check that the credential has a supported form.

    This does not contact the service, so a wrong key is reported by the first operation.

    :param credential: An account key, a dictionary with "masterKey", or a token credential.
    :type credential: typing.Any
    :raises TypeError: The credential type is not supported, or "masterKey" is not a string.
    :raises ValueError: The key is blank, or the credential holds resource tokens.
    """
    if isinstance(credential, str):
        if not credential.strip():
            raise ValueError("The account key must be a non-empty string.")
        return
    if isinstance(credential, Mapping):
        # Reject resource tokens even when a key is also present, so they are never ignored silently.
        if "resourceTokens" in credential or "permissionFeed" in credential:
            raise ValueError(_RESOURCE_TOKEN_ERROR)
        if "masterKey" not in credential:
            raise ValueError(_RESOURCE_TOKEN_ERROR)
        master_key = credential["masterKey"]
        if not isinstance(master_key, str):
            raise TypeError("CosmosClient requires the 'masterKey' entry to be a string.")
        if not master_key.strip():
            raise ValueError("CosmosClient requires the 'masterKey' entry to be a non-empty string.")
        return
    if callable(getattr(credential, "get_token", None)):
        return
    # A list of permission entries is the other resource-token form.
    if isinstance(credential, Sequence) and not isinstance(credential, (bytes, bytearray)):
        raise ValueError(_RESOURCE_TOKEN_ERROR)
    raise TypeError(
        "CosmosClient requires an account key (a string, or a dict with a 'masterKey' entry) "
        "or a Microsoft Entra token credential."
    )


def resolve_credential(credential: Any, *, allow_async: bool) -> Tuple[Optional[str], Optional[Any]]:
    """Check the credential and split it into an account key or a token credential.

    :param credential: An account key, a dictionary with "masterKey", or a token credential.
    :type credential: typing.Any
    :keyword bool allow_async: Whether an async token credential is accepted.
    :return: The account key and the token credential. Exactly one of them is set.
    :rtype: tuple[typing.Optional[str], typing.Any]
    :raises TypeError: The credential is not supported by this client.
    :raises ValueError: The key is blank, or the credential holds resource tokens.
    """
    validate_credential(credential)
    if isinstance(credential, str):
        return credential, None
    if isinstance(credential, Mapping):
        return credential["masterKey"], None
    # The sync client only calls get_token(). Other async methods, such as those for
    # "async with", do not stop it from using the credential.
    if not allow_async and _is_coroutine_method(credential, "get_token"):
        raise TypeError(
            "The synchronous CosmosClient requires a synchronous token credential. "
            "Use azure.cosmos.aio.CosmosClient with an async credential."
        )
    return None, credential
