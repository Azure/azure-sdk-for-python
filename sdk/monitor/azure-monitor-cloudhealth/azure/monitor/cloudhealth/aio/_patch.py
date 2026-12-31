# coding=utf-8
# --------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.
# --------------------------------------------------------------------------
"""CloudHealth asynchronous client customizations.

See the synchronous client's _patch.py for the temporary emitter workaround.
Remove this workaround once regenerated clients pass the API-version tests.
"""

from typing import Any, TYPE_CHECKING

from ._client import DataPlaneClient as _GeneratedDataPlaneClient

if TYPE_CHECKING:
    from azure.core.credentials_async import AsyncTokenCredential


class DataPlaneClient(_GeneratedDataPlaneClient):
    """Asynchronous client for Azure Monitor Health Models."""

    __doc__ = _GeneratedDataPlaneClient.__doc__

    def __init__(self, endpoint: str, credential: "AsyncTokenCredential", **kwargs: Any) -> None:
        """Initialize the client.

        :param endpoint: The data-plane endpoint. Required.
        :type endpoint: str
        :param credential: Credential used to authenticate requests to the service. Required.
        :type credential: ~azure.core.credentials_async.AsyncTokenCredential
        :keyword api_version: API version to use. If omitted or None, use the operation's default version.
        :paramtype api_version: str
        """
        if kwargs.get("api_version") is None:
            kwargs.pop("api_version", None)
        super().__init__(endpoint=endpoint, credential=credential, **kwargs)


__all__ = ["DataPlaneClient"]


def patch_sdk():
    """Do not remove from this file.

    `patch_sdk` is a last resort escape hatch that allows you to do customizations
    you can't accomplish using the techniques described in
    https://aka.ms/azsdk/python/dpcodegen/python/customize
    """
