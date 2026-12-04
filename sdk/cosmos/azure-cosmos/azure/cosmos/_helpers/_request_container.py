# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Build container requests and check which options each operation supports."""
from __future__ import annotations

import time
from typing import Any, Mapping, Optional, Union

from .._backend.contracts import PreparedRequest
from .._backend.capabilities import GET_OR_CREATE_CONTAINER, OperationRouting
from .._backend.operations import OP_CREATE_CONTAINER, OP_READ_CONTAINER, OP_DELETE_CONTAINER, OP_REPLACE_CONTAINER
from .._backend.partition_key_input import BindingPartitionKey
from .._base import _validate_resource, build_options, _set_throughput_options
from .._constants import _Constants as Constants
from ..offer import ThroughputProperties
from ._request_database import _database_id_from_link, resource_request_options_error
from ._request_settings import (
    OPTION_HEADER_NAMES, account_request_settings, build_customer_headers, validate_operation_timeout,
)
from ._wire_encoding import serialize_body_to_bytes


def container_write_deadline(started: float, timeout: Any, deadline: Optional[float]) -> Optional[float]:
    """Keep the caller's deadline or start one budget for source lookup and write."""
    validate_operation_timeout(timeout)
    if deadline is None and timeout is not None:
        return started + float(timeout)
    return deadline


def parse_container_create_args(
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
    *,
    method_name: str = "create_container",
    target_parameter: str = "id",
) -> tuple[Any, Any]:
    """Return the container target and partition key.

    Callers may pass both by position or by keyword. The errors match the ones
    Python raises for a normal function: too many positional arguments, a value
    given twice, or a missing argument.

    :param tuple args: Positional target and partition key supplied by the caller.
    :param dict kwargs: Keyword arguments; bound required arguments are removed.
    :keyword str method_name: Operation name used in argument errors.
    :keyword str target_parameter: Name of the required container target argument.
    :return: The container target and partition key.
    :rtype: tuple
    """
    required = (target_parameter, "partition_key")
    if len(args) > len(required):
        raise TypeError(
            "Unexpected positional parameters for {}(): only '{}' and "
            "'partition_key' may be positional; pass optional settings by keyword.".format(
                method_name, target_parameter
            )
        )
    for name in required[:len(args)]:
        if name in kwargs:
            raise TypeError("{}() got multiple values for argument '{}'".format(method_name, name))
    for name in required[len(args):]:
        if name not in kwargs:
            raise TypeError("{}() missing required argument: '{}'".format(method_name, name))
    return (
        args[0] if args else kwargs.pop(target_parameter),
        args[1] if len(args) > 1 else kwargs.pop("partition_key"),
    )


def reject_container_no_response(kwargs: Mapping[str, Any], operation: str) -> None:
    """Reject ``no_response`` on container writes, whatever its value.

    Skipping the reply body is supported only for item writes, so the option
    would have no effect. It is looked for as a keyword and, also as
    ``responsePayloadOnWriteDisabled``, inside ``request_options`` and
    ``feed_options``. The client-level ``no_response_on_write`` default applies
    only to item writes and is not affected.

    :param Mapping[str, Any] kwargs: Call keywords, including nested request or feed options.
    :param str operation: Operation name used in the error.
    :return: None.
    :rtype: None
    """
    for options in (kwargs, kwargs.get("request_options"), kwargs.get("feed_options")):
        if isinstance(options, Mapping) and (
            "no_response" in options or "responsePayloadOnWriteDisabled" in options
        ):
            raise TypeError(
                f"{operation}() does not support the 'no_response' option; "
                "skipping the reply body applies only to item writes."
            )


def reject_container_max_item_count(kwargs: Mapping[str, Any], operation: str) -> None:
    """Reject ``max_item_count`` on container writes, whatever its value.

    The option sets a page size for queries and lists; a container write sends
    one request about one container and has no pages. It is looked for as a
    keyword and, also as ``maxItemCount``, inside ``request_options`` and
    ``feed_options``. An ``x-ms-max-item-count`` entry in ``initial_headers`` is
    a raw header and is not checked.

    :param Mapping[str, Any] kwargs: Call keywords, including nested request or feed options.
    :param str operation: Operation name used in the error.
    :return: None.
    :rtype: None
    """
    for options in (kwargs, kwargs.get("request_options"), kwargs.get("feed_options")):
        if isinstance(options, Mapping) and ("max_item_count" in options or "maxItemCount" in options):
            raise TypeError(
                f"{operation}() does not support the 'max_item_count' option; "
                "this call works on one container and returns no pages."
            )


def prepare_container_get_or_create_read(
    kwargs: Mapping[str, Any],
    *,
    initial_headers: Optional[dict[str, str]],
    offer_throughput: Optional[Union[int, ThroughputProperties]],
) -> tuple[dict[str, Any], dict[str, Any], OperationRouting, Optional[float]]:
    """Prepare the read and the create of ``create_container_if_not_exists``.

    The read and the create each get their own copy of the options, so neither
    changes the other or the caller's dictionaries. One deadline covers both.

    :param Mapping[str, Any] kwargs: Caller options copied separately for the read and the create.
    :keyword dict[str, str] or None initial_headers: Header overrides applied to both operations.
    :keyword int or azure.cosmos.ThroughputProperties or None offer_throughput: Creation throughput.
    :return: Read options, remaining read keywords, routing for the combined operation, and its deadline.
    :rtype: tuple[dict, dict, OperationRouting, float or None]
    """
    started = time.monotonic()
    read_kwargs = dict(kwargs)
    create_kwargs = dict(kwargs)
    # build_options changes the dictionaries it is given, so each step gets its own copy.
    for working_kwargs in (read_kwargs, create_kwargs):
        for name in ("request_options", "feed_options"):
            if name in working_kwargs:
                working_kwargs[name] = dict(working_kwargs[name])
    if initial_headers is not None:
        read_kwargs["initial_headers"] = initial_headers
        create_kwargs["initial_headers"] = initial_headers
    read_extras = {}
    for name, option in (
        ("populate_partition_key_range_statistics", "populatePartitionKeyRangeStatistics"),
        ("populate_quota_info", "populateQuotaInfo"),
    ):
        value = read_kwargs.pop(name, None)
        if value is not None:
            read_extras[option] = value
    read_options = build_options(read_kwargs)
    read_options.update(read_extras)
    create_options = build_options(create_kwargs)
    read_kwargs.pop("etag", None)
    create_kwargs.pop("etag", None)
    _set_throughput_options(offer=offer_throughput, request_options=create_options)
    error = resource_request_options_error(read_options, read_kwargs) or _container_change_options_error(
        create_options, create_kwargs
    )
    routing = OperationRouting(
        OP_READ_CONTAINER, error is None, capability=GET_OR_CREATE_CONTAINER,
        unsupported_message=f"{GET_OR_CREATE_CONTAINER}() {error}" if error is not None else None,
    )
    timeout = read_kwargs.get("timeout")
    # No deadline is set when an option is not supported; the call then fails
    # with the unsupported-option error before any request is sent.
    deadline = started + float(timeout) if routing.supported and timeout is not None else None
    return read_options, read_kwargs, routing, deadline


def container_creation_read_options(
    request_options: Mapping[str, Any],
) -> dict[str, Any]:
    """Return the create options without the settings that only apply to a create.

    Used for the read that fetches the container properties when the create
    response had no body.

    :param Mapping[str, Any] request_options: Creation options, left unchanged.
    :return: Options with creation-only settings and headers removed.
    :rtype: dict[str, Any]
    """
    create_only = {
        "accessCondition",
        "responsePayloadOnWriteDisabled",
        Constants.Kwargs.RETRY_WRITE,
        "offerThroughput",
        "autoUpgradePolicy",
        "offerType",
        "offerEnableRUPerMinuteThroughput",
    }
    create_headers = {"if-match", "if-none-match"} | {
        OPTION_HEADER_NAMES[name] for name in create_only if name in OPTION_HEADER_NAMES
    }
    read_options = {
        name: value
        for name, value in request_options.items()
        if name not in create_only and name.lower() not in create_headers
    }
    if "initialHeaders" in read_options:
        read_options["initialHeaders"] = {
            name: value
            for name, value in build_customer_headers(
                read_options["initialHeaders"]
            ).items()
            if name not in create_headers
        }
    return read_options


def build_create_container_prepared(
    database_link: Any,
    container_definition: Mapping[str, Any],
    request_options: Mapping[str, Any],
    *,
    kwargs: Optional[Mapping[str, Any]] = None,
) -> PreparedRequest:
    """Build a prepared request to create a container in its parent database.

    :param Any database_link: Parent database link in ``dbs/{id}`` form.
    :param Mapping[str, Any] container_definition: Container properties to validate and serialize.
    :param Mapping[str, Any] request_options: Internal request options to translate.
    :keyword Mapping[str, Any] or None kwargs: Remaining operation keywords, including timeout.
    :return: The serialized container creation request.
    :rtype: ~azure.cosmos._backend.contracts.PreparedRequest
    """
    _validate_resource(container_definition)
    create_options = dict(request_options)
    # A container is account metadata, so no session token is sent, as in earlier SDK versions.
    create_options.pop("sessionToken", None)
    headers, settings = account_request_settings(create_options, kwargs)
    return PreparedRequest(
        op=OP_CREATE_CONTAINER,
        container_link="",
        body_bytes=serialize_body_to_bytes(container_definition),
        partition_key=BindingPartitionKey("cross_partition"),
        headers=headers,
        settings=settings,
        item_id=_database_id_from_link(database_link),
    )


def preflight_create_container(
    database_link: Any,
    container_definition: Mapping[str, Any],
    request_options: Mapping[str, Any],
    kwargs: Mapping[str, Any],
) -> PreparedRequest:
    """Check the options and build the create request before any request is sent.

    The SDK calls this before it looks up the source container of a global
    secondary index, so an unsupported option fails before that lookup.

    :param Any database_link: Parent database link in ``dbs/{id}`` form.
    :param Mapping[str, Any] container_definition: Container properties to validate and serialize.
    :param Mapping[str, Any] request_options: Internal creation options to check.
    :param Mapping[str, Any] kwargs: Remaining operation keywords to check.
    :return: The create request, after the option check passed.
    :rtype: ~azure.cosmos._backend.contracts.PreparedRequest
    """
    container_change_routing(OP_CREATE_CONTAINER, request_options, kwargs).raise_if_unsupported()
    return build_create_container_prepared(database_link, container_definition, request_options, kwargs=kwargs)


def _container_change_options_error(
    request_options: Mapping[str, Any],
    operation_kwargs: Mapping[str, Any],
) -> Optional[str]:
    """Return the reason a container create, replace or delete cannot use the options.

    :param request_options: Options supplied in the request mapping.
    :type request_options: Mapping[str, Any]
    :param operation_kwargs: Keyword arguments supplied to the operation.
    :type operation_kwargs: Mapping[str, Any]
    :return: The reason the options are unsupported, or None if they are supported.
    :rtype: str or None
    """
    if request_options.get(Constants.ContainerRID) is not None:
        return "does not accept a container resource ID in the request options."
    return resource_request_options_error(request_options, operation_kwargs)


def build_read_container_prepared(
    container_link: Any,
    request_options: Mapping[str, Any],
    *,
    kwargs: Optional[Mapping[str, Any]] = None,
) -> PreparedRequest:
    """Build a prepared request to read a container's properties.

    :param Any container_link: Container link in ``dbs/{db}/colls/{container}`` form.
    :param Mapping[str, Any] request_options: Internal read options to translate.
    :keyword Mapping[str, Any] or None kwargs: Remaining operation keywords, including timeout.
    :return: The container read request with a normalized link.
    :rtype: ~azure.cosmos._backend.contracts.PreparedRequest
    """
    read_options = dict(request_options)
    # A container is account metadata, so no session token is sent, as in earlier SDK versions.
    read_options.pop("sessionToken", None)
    headers, settings = account_request_settings(read_options, kwargs)
    return PreparedRequest(
        op=OP_READ_CONTAINER,
        container_link=_normalized_container_link(container_link),
        body_bytes=b"",
        partition_key=BindingPartitionKey("cross_partition"),
        headers=headers,
        settings=settings,
    )


def _normalized_container_link(container_link: Any) -> str:
    """Validate and return ``dbs/{db}/colls/{container}``.

    :param Any container_link: Link to stringify and validate.
    :return: The container link without leading or trailing slashes.
    :rtype: str
    """
    normalized = str(container_link).strip("/")
    parts = normalized.split("/")
    if len(parts) != 4 or parts[0] != "dbs" or parts[2] != "colls" or not parts[1] or not parts[3]:
        raise ValueError(
            "Failed Parsing ResourceID from link: /{}".format(normalized)
        )
    return normalized


def build_delete_container_prepared(
    container_link: Any,
    request_options: Mapping[str, Any],
    *,
    kwargs: Optional[Mapping[str, Any]] = None,
) -> PreparedRequest:
    """Build the request that deletes a container.

    :param Any container_link: Container link in ``dbs/{db}/colls/{container}`` form.
    :param Mapping[str, Any] request_options: Internal delete options to translate.
    :keyword Mapping[str, Any] or None kwargs: Remaining operation keywords, including timeout.
    :return: The container deletion request with a normalized link.
    :rtype: ~azure.cosmos._backend.contracts.PreparedRequest
    """
    delete_options = dict(request_options)
    # A container is account metadata, so no session token is sent, as in earlier SDK versions.
    delete_options.pop("sessionToken", None)
    headers, settings = account_request_settings(delete_options, kwargs)
    return PreparedRequest(
        op=OP_DELETE_CONTAINER,
        container_link=_normalized_container_link(container_link),
        body_bytes=b"",
        partition_key=BindingPartitionKey("cross_partition"),
        headers=headers,
        settings=settings,
    )


def container_change_routing(
    operation: str,
    request_options: Mapping[str, Any],
    operation_kwargs: Mapping[str, Any],
) -> OperationRouting:
    """Keep the reason the operation cannot use the supplied container options.

    :param str operation: Name of the container operation.
    :param request_options: Options supplied in the request mapping.
    :type request_options: Mapping[str, Any]
    :param operation_kwargs: Keyword arguments supplied to the operation.
    :type operation_kwargs: Mapping[str, Any]
    :return: The routing decision, including the reason if the options are unsupported.
    :rtype: OperationRouting
    """
    error = _container_change_options_error(request_options, operation_kwargs)
    return OperationRouting(
        operation, error is None,
        unsupported_message=f"{operation}() {error}" if error is not None else None,
    )


def build_replace_container_prepared(
    container_link: Any,
    container_definition: Mapping[str, Any],
    request_options: Mapping[str, Any],
    *,
    kwargs: Optional[Mapping[str, Any]] = None,
) -> PreparedRequest:
    """Build the request that replaces a container's properties.

    :param Any container_link: Container link in ``dbs/{db}/colls/{container}`` form.
    :param Mapping[str, Any] container_definition: Replacement properties to validate and serialize.
    :param Mapping[str, Any] request_options: Internal replacement options to translate.
    :keyword Mapping[str, Any] or None kwargs: Remaining operation keywords, including timeout.
    :return: The container replacement request with serialized properties.
    :rtype: ~azure.cosmos._backend.contracts.PreparedRequest
    """
    _validate_resource(container_definition)
    replace_options = dict(request_options)
    # A container is account metadata, so no session token is sent, as in earlier SDK versions.
    replace_options.pop("sessionToken", None)
    headers, settings = account_request_settings(replace_options, kwargs)
    return PreparedRequest(
        op=OP_REPLACE_CONTAINER,
        container_link=_normalized_container_link(container_link),
        body_bytes=serialize_body_to_bytes(container_definition),
        partition_key=BindingPartitionKey("cross_partition"),
        headers=headers,
        settings=settings,
    )
