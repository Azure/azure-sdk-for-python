# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Prepare options and build the offer query for a container or database."""
from __future__ import annotations

from typing import Any, Dict, Mapping

from .._base import build_options
from ._client_context import CosmosClientContext


def offer_query(resource_self_link: str) -> dict[str, Any]:
    """Build the query that finds a resource's throughput offer.

    :param str resource_self_link: Container or database self-link recorded by its offer.
    :return: Parameterized offer query matching the owning resource.
    :rtype: dict[str, Any]
    """
    # The offer names its container or database by self-link.
    return {
        "query": "SELECT * FROM root r WHERE r.resource=@link",
        "parameters": [{"name": "@link", "value": resource_self_link}],
    }


def gather_throughput_call_inputs(
    client_context: CosmosClientContext,
    kwargs: Mapping[str, Any],
) -> tuple[Any, Dict[str, Any], Dict[str, Any]]:
    """Return the client's adapter, the internal request options, and the leftover keywords.

    The leftover keywords are the ones build_options did not use; the option
    check rejects any that are not tracing keywords.

    :param CosmosClientContext client_context: The owning client's context.
    :param Mapping[str, Any] kwargs: Call keywords; copied, not changed.
    :return: The adapter, internal options, and leftover keywords.
    :rtype: tuple[Any, dict, dict]
    """
    adapter = client_context.adapter
    rust_kwargs = dict(kwargs)
    options = build_options(rust_kwargs)
    # build_options copies the timeout into the options and leaves it in the keywords.
    rust_kwargs.pop("timeout", None)
    return adapter, options, rust_kwargs
