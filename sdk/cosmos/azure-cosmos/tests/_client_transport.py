# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Pass custom transports to the classic SDK in preserved legacy tests."""


def create_client_with_transport(factory, *args, transport=None, **kwargs):
    if transport is None:
        return factory(*args, **kwargs)
    return factory(*args, transport=transport, **kwargs)
