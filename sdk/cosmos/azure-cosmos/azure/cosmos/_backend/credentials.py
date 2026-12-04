# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Validate account keys and token credentials without authenticating a request.

Only the asynchronous client accepts asynchronous credentials. It binds them to the running event
loop on first use. Resource tokens are not supported.
"""

from __future__ import annotations

# Recognize asyncio-marked credential methods, not transport sleeps.
import asyncio  # pylint: disable=do-not-import-asyncio
import inspect
from collections.abc import Mapping
from collections.abc import Sequence as _AbcSequence
from typing import Any, Optional, Tuple

_RESOURCE_TOKEN_ERROR = (
    "CosmosClient does not support resource-token (per-user / permission) credentials. "
    "This capability is intentionally excluded. "
    "Use an account key or a Microsoft Entra token credential."
)


def reject_resource_token_fields(credential: Mapping[str, Any]) -> None:
    """Reject removed authentication fields even alongside a supported credential.

    :param credential: Credential mapping to check for removed resource-token fields.
    :type credential: typing.Mapping[str, typing.Any]
    """
    if "resourceTokens" in credential or "permissionFeed" in credential:
        raise ValueError(_RESOURCE_TOKEN_ERROR)


def _is_coroutine_method(credential: Any, name: str) -> bool:
    """Recognize async methods, including decorated and asyncio-marked wrappers.

    :param credential: Object whose token method is inspected without invoking it.
    :type credential: typing.Any
    :param name: Method name to inspect.
    :type name: str
    :return: Whether the method or its unwrapped implementation is a coroutine function.
    :rtype: bool
    """
    method = getattr(credential, name, None)
    if method is None:
        return False
    if asyncio.iscoroutinefunction(method) or inspect.iscoroutinefunction(method):
        return True
    unwrapped = inspect.unwrap(method) if callable(method) else method
    return asyncio.iscoroutinefunction(unwrapped) or inspect.iscoroutinefunction(unwrapped)


def _is_async_credential(credential: Any) -> bool:
    """Detect token credentials that require the application's event loop.

    Async token methods and async context entry are hints for wrapped methods. Check the actual
    result on first use without calling credential code during detection.

    :param credential: Credential candidate to inspect without obtaining tokens.
    :type credential: typing.Any
    :return: Whether the credential requires asynchronous handling.
    :rtype: bool
    """
    for attr in ("get_token", "get_token_info"):
        if _is_coroutine_method(credential, attr):
            return True
    # Also recognize async context entry when the method check did not detect it.
    if hasattr(credential, "__aenter__") and (
        hasattr(credential, "get_token") or hasattr(credential, "get_token_info")
    ):
        return True
    return False


def _is_resource_token_credential(credential: Any) -> bool:
    """Identify inputs treated as unsupported resource-token credentials.

    These include dictionaries without masterKey and sequences such as lists
    of permission entries. The resolver checks master keys and token methods
    first, then uses this check to report why the remaining input is rejected.

    :param credential: Credential candidate remaining after supported forms are considered.
    :type credential: typing.Any
    :return: Whether the value has an unsupported resource-token credential shape.
    :rtype: bool
    """
    if isinstance(credential, str):
        return False
    if isinstance(credential, Mapping):
        # The resolver already handled dictionaries containing masterKey.
        return "masterKey" not in credential
    if isinstance(credential, bytes):
        return False
    # Accept sequences for this check, not every iterable: a custom credential
    # may support iteration without being a list of permission entries.
    return isinstance(credential, _AbcSequence)


def validate_credential(credential: Any) -> None:
    """Check that the credential has a supported form.

    Supported forms are an account key string, a dict with a "masterKey" entry,
    or a Microsoft Entra token credential (sync or async). Raise TypeError for
    an unsupported credential type or a non-string key, and ValueError for a
    blank key or resource tokens. This does not
    contact the service, so it cannot tell whether the key is correct.

    :param credential: Account key, master-key mapping, or token credential to validate.
    :type credential: typing.Any
    :raises TypeError: The credential type is unsupported, or the 'masterKey' entry is not a string.
    :raises ValueError: The key is blank, or the credential is a resource token.
    """
    if isinstance(credential, Mapping):
        reject_resource_token_fields(credential)
    if isinstance(credential, str):
        if not credential.strip():
            raise ValueError("The account key must be a non-empty string.")
        return
    if isinstance(credential, Mapping) and "masterKey" in credential:
        master_key = credential["masterKey"]
        if not isinstance(master_key, str):
            raise TypeError("CosmosClient requires the 'masterKey' entry to be a string.")
        if not master_key.strip():
            # Reject a blank key before any request is sent.
            raise ValueError(
                "CosmosClient requires the 'masterKey' entry to be a non-empty string."
            )
        return
    if _is_async_credential(credential):
        return
    get_token = getattr(credential, "get_token", None)
    if callable(get_token):
        return
    if _is_resource_token_credential(credential):
        raise ValueError(_RESOURCE_TOKEN_ERROR)
    raise TypeError(
        "CosmosClient requires a master-key credential (a string, or a dict "
        "with a 'masterKey' entry) or a Microsoft Entra token credential "
        "(synchronous or asynchronous). Resource-token authentication is intentionally excluded."
    )


def resolve_credential(
    credential: Any,
    *,
    allow_async: bool = False,
) -> Tuple[Optional[str], Optional[Any]]:
    """Split a supported credential into an account key or a token credential.

    :param credential: Account key, master-key mapping, or token credential.
    :type credential: typing.Any
    :keyword allow_async: Whether asynchronous token credentials are accepted.
    :paramtype allow_async: bool
    :return: Account key and token credential pair, with exactly one non-None entry.
    :rtype: tuple[typing.Optional[str], typing.Any]
    """
    validate_credential(credential)
    if isinstance(credential, str):
        return credential, None
    if isinstance(credential, Mapping) and "masterKey" in credential:
        return credential["masterKey"], None
    if _is_async_credential(credential):
        if not allow_async:
            raise TypeError(
                "Synchronous CosmosClient requires a synchronous token credential. "
                "Use azure.cosmos.aio.CosmosClient with an async credential."
            )
    return None, credential
