# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Prepare offer lookups and convert the results to throughput properties."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Callable, Mapping, Optional

from .._backend.capabilities import OperationRouting, option_mappings
from .._base import _deserialize_throughput
from .._cosmos_responses import CosmosDict, CosmosList
from ..offer import ThroughputProperties
from ._request_settings import COMMON_OPTIONS, prepare_service_request_settings, validate_operation_timeout
from ._response_parse import call_response_hook, with_response_header_snapshot
from ._throughput_requests import offer_response_headers


def prepare_throughput_kwargs(
    kwargs: Mapping[str, Any],
    response_hook: Optional[Callable[..., None]],
) -> dict[str, Any]:
    """Check the response hook and copy the caller's options.

    Nested option dictionaries are copied so the SDK never changes the
    caller's dictionaries.

    :param Mapping[str, Any] kwargs: Call keywords whose nested request options are copied.
    :param callable or None response_hook: Callback checked for callability.
    :return: Call keywords with independent nested option mappings.
    :rtype: dict[str, Any]
    """
    if response_hook is not None and not callable(response_hook):
        raise TypeError("response_hook must be callable or None")
    for options in option_mappings(kwargs):
        if "session_token" in options or "sessionToken" in options:
            raise TypeError("Throughput operations do not support the 'session_token' option.")
    copied = dict(kwargs)
    for name in ("request_options", "feed_options"):
        if name in copied:
            if not isinstance(copied[name], Mapping):
                raise TypeError(f"{name} must be a mapping")
            copied[name] = deepcopy(dict(copied[name]))
    for name in COMMON_OPTIONS:
        if name in copied:
            copied[name] = deepcopy(copied[name])
    if isinstance(copied.get("options"), Mapping):
        copied["options"] = deepcopy(dict(copied["options"]))
    return copied


def read_routing(
    options: Mapping[str, Any],
    *,
    supported: bool,
    capability: str,
) -> OperationRouting:
    """Build the routing for an offer lookup.

    For prepared requests, validate the timeout, supported options and request
    settings before reading metadata.

    :param Mapping[str, Any] options: Internal request options to check.
    :keyword bool supported: Whether every option is supported.
    :keyword str capability: Name of the public operation, used in errors.
    :return: The routing for the offer lookup.
    :rtype: ~azure.cosmos._backend.capabilities.OperationRouting
    """
    routing = OperationRouting("get_throughput", supported, capability=capability)
    validate_operation_timeout(options.get("timeout"))
    routing.raise_if_unsupported()
    prepare_service_request_settings(options, {}, resource_type="offers")
    return routing


def finish_read(
    offers: CosmosList,
    response_hook: Optional[Callable[[Mapping[str, Any], list[dict[str, Any]]], None]],
) -> ThroughputProperties:
    """Turn the found offers into ThroughputProperties and call the response hook.

    The hook gets copies, so changing them does not change the result.

    :param list[dict] offers: Offers found; not empty. The first one gives the throughput.
    :param callable or None response_hook: Callback that gets copies of the headers and offers.
    :return: The throughput settings.
    :rtype: ~azure.cosmos.ThroughputProperties
    """
    headers = offer_response_headers(offers)
    result = _deserialize_throughput(
        throughput=[CosmosDict(deepcopy(offers[0]), response_headers=headers)]
    )
    hook = with_response_header_snapshot(response_hook, copy_body=True)
    if hook is not None:
        call_response_hook(hook, headers, offers)
    return result
