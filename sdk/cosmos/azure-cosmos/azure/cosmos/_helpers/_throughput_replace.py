# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Validate throughput replacements and convert the updated offer to throughput properties."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Callable, Mapping, Optional, Union

from .._backend.capabilities import OperationRouting, REPLACE_THROUGHPUT
from .._base import _deserialize_throughput
from .._cosmos_responses import CosmosDict
from ..offer import ThroughputProperties
from ._response_parse import with_response_header_snapshot
from ._throughput_rust_routing import offer_response_headers


def validate_replacement_throughput(
    throughput: Union[int, ThroughputProperties],
) -> None:
    """Check the new throughput before any request is sent.

    It must be an int or ThroughputProperties, and cannot set both a manual
    value and autoscale values.

    :param int or azure.cosmos.ThroughputProperties throughput: Replacement manual or autoscale settings.
    :return: None.
    :rtype: None
    """
    if isinstance(throughput, bool) or not isinstance(throughput, (int, ThroughputProperties)):
        raise TypeError(
            "offer_throughput must be int or an instance of ThroughputProperties"
        )
    if isinstance(throughput, ThroughputProperties):
        if throughput.offer_throughput is not None and (
            throughput.auto_scale_max_throughput is not None
            or throughput.auto_scale_increment_percent is not None
        ):
            raise ValueError(
                "Manual and autoscale throughput settings cannot be combined"
            )


def replace_routing(read_routing: OperationRouting) -> OperationRouting:
    """Return the routing for the write step of a throughput replace.

    The write is allowed only when the read of the offer was allowed.

    :param OperationRouting read_routing: Routing used to read the offer.
    :return: Routing for writing the offer back.
    :rtype: ~azure.cosmos._backend.capabilities.OperationRouting
    """
    return OperationRouting("replace_throughput", read_routing.supported, capability=REPLACE_THROUGHPUT)


def finish_replacement(
    updated_offer: Mapping[str, Any],
    client_connection: Any,
    response_hook: Optional[Callable[[Mapping[str, Any], CosmosDict], None]],
) -> ThroughputProperties:
    """Turn the replaced offer into ThroughputProperties and call the response hook.

    The hook gets copies, so changing them does not change the result.

    :param Mapping[str, Any] updated_offer: The offer returned by the replace.
    :param Any client_connection: Connection whose last response headers are used for results
        that do not carry their own.
    :param callable or None response_hook: Callback that gets copies of the headers and offer.
    :return: The throughput settings.
    :rtype: ~azure.cosmos.ThroughputProperties
    """
    headers = offer_response_headers(updated_offer, client_connection)
    result = _deserialize_throughput(
        [CosmosDict(deepcopy(dict(updated_offer)), response_headers=headers)]
    )
    hook = with_response_header_snapshot(response_hook, copy_body=True)
    if hook is not None:
        hook(headers, CosmosDict(dict(updated_offer), response_headers=headers))
    return result
