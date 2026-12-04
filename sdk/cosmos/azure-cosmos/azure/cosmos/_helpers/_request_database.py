# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Build database requests and check which options each operation supports."""
from __future__ import annotations

import json
import time
from copy import deepcopy
from typing import Any, Dict, Mapping, Optional

from .._backend.capabilities import OperationRouting
from .._backend.contracts import PreparedRequest
from .._backend.operations import OP_CREATE_DATABASE, OP_DELETE_DATABASE, OP_READ_DATABASE
from .._backend.partition_key_input import BindingPartitionKey
from .._backend.request_settings import ResourceSettings
from .._constants import _Constants as Constants
from ..offer import ThroughputProperties
from ._client_context import ClientOperationDefaults
from ._request_settings import (
    account_request_settings,
    build_customer_headers,
    compose_options_from_kwargs,
    OPTION_FIELDS,
    OPTION_HEADER_NAMES,
    reject_unsupported_feed_options,
    validate_operation_timeout,
)
from ._resource_validation import validate_resource
from ._wire_encoding import serialize_body_to_bytes


# The only keywords a database read accepts besides its options. ``timeout``
# becomes the time limit of the request, and ``response_hook`` is called after
# the response is parsed. Any other keyword, such as ``connection_timeout``,
# makes the read fail with an error, because the SDK cannot apply it to this
# request.
_READ_DATABASE_SUPPORTED_KWARGS = frozenset({
    Constants.Kwargs.TIMEOUT,
    "response_hook",
    # The SDK passes this internal start time; it is not sent with the request.
    Constants.OperationStartTime,
    # Azure Core handles tracing; these are not sent with the request.
    "tracing_options",
    "tracing_attributes",
})

_CREATE_DATABASE_OPTIONS = frozenset({
    "initialHeaders", "offerThroughput", "autoUpgradePolicy", "throughputBucket",
    "priorityLevel", "excludedLocations", "availabilityStrategy",
    "correlatedActivityId", "contentType",
})
_CREATE_DATABASE_QUERY_OPTIONS = frozenset(
    option for option, (group, _) in OPTION_FIELDS.items() if group == "query"
)
_CREATE_DATABASE_INAPPLICABLE_HEADERS = frozenset(
    header for option, header in OPTION_HEADER_NAMES.items()
    if option not in _CREATE_DATABASE_OPTIONS
) | {"if-match", "if-none-match", "prefer", "x-ms-documentdb-partitionkey"}


def prepare_create_database_options(
    kwargs: dict[str, Any], offer: Optional[int | ThroughputProperties],
    *, operation_name: str = "create_database",
    defaults: Optional[ClientOperationDefaults] = None,
) -> tuple[dict[str, Any], Optional[float]]:
    """Check and copy the options for creating a database, and compute its deadline.

    The time limit starts when this function is called, so the checks count
    toward it. Unsupported options raise ``TypeError``, as do values such as
    ``initial_headers=42`` or ``offer_throughput="400"``. A timeout of zero raises ``ValueError``.

    :param dict[str, Any] kwargs: Call keywords; options are removed and normalized in place.
    :param int or azure.cosmos.ThroughputProperties or None offer: Explicit creation throughput.
    :keyword str operation_name: Operation name used in validation errors.
    :keyword ClientOperationDefaults or None defaults: Client defaults applied after validation.
    :return: Validated creation options and an optional monotonic deadline.
    :rtype: tuple[dict, float or None]
    """
    started = time.monotonic()
    for name in ("populate_query_metrics", "session_token", "etag", "match_condition"):
        if name in kwargs:
            raise TypeError(f"{operation_name}() does not support the '{name}' keyword argument")
    reject_shadowed_session_token(kwargs, operation_name)
    feed_options = kwargs.pop("feed_options", {})
    if "request_options" not in kwargs:
        kwargs["request_options"] = feed_options
    options = deepcopy(compose_options_from_kwargs(kwargs))
    if "connection_timeout" in kwargs or "connection_timeout" in options:
        raise TypeError(
            f"{operation_name}() does not accept per-call connection_timeout; "
            "configure ConnectionPoolOptions.connection_timeout on the client's CosmosRuntime instead."
        )
    if Constants.Kwargs.RETRY_WRITE in options:
        raise TypeError(
            f"{operation_name}() does not accept retry_write; the SDK chooses which write failures to retry."
        )
    if "responsePayloadOnWriteDisabled" in options or "no_response" in options:
        raise TypeError(
            f"{operation_name}() does not accept no_response; full database properties are required."
        )
    for name in options:
        if name in _CREATE_DATABASE_QUERY_OPTIONS:
            raise TypeError(f"{operation_name}() does not support query or paging option '{name}'")
    reject_unsupported_feed_options(
        operation_name,
        kwargs.keys() - {"timeout", "tracing_options", "tracing_attributes"},
        options,
    )
    timeout = kwargs.get("timeout", options.pop("timeout", None))
    validate_operation_timeout(timeout, operation_name)
    if timeout is not None or "timeout" in kwargs:
        kwargs["timeout"] = timeout
    _apply_creation_throughput(options, offer)
    initial = build_customer_headers(options.get("initialHeaders"), keep_unset_conditions=True)
    _validate_creation_headers(options, initial, operation_name)
    # The existence read in create_database_if_not_exists does not send
    # throughput, so check it here; otherwise a bad value would not be reported
    # when the database already exists.
    throughput = ResourceSettings(
        offer_throughput=options.get("offerThroughput"),
        autoscale_settings=options.get("autoUpgradePolicy"),
    )
    if throughput.offer_throughput is not None and not -(2**63) <= throughput.offer_throughput < 2**63:
        raise ValueError("offer_throughput must fit a signed 64-bit integer.")
    if "initialHeaders" in options:
        options = {
            "initialHeaders": initial,
            **{key: value for key, value in options.items() if key != "initialHeaders"},
        }
    if defaults is not None:
        defaults.apply_to_options(options)
    return options, None if timeout is None else started + float(timeout)


def _apply_creation_throughput(
    options: dict[str, Any], offer: Optional[int | ThroughputProperties],
) -> None:
    """Replace provisioning options with explicitly supplied throughput.

    :param dict[str, Any] options: Working creation options updated in place.
    :param int or azure.cosmos.ThroughputProperties or None offer: Explicit throughput, or None to retain options.
    :return: None.
    :rtype: None
    """
    if offer is not None:
        options.pop("offerThroughput", None)
        options.pop("autoUpgradePolicy", None)
        if isinstance(offer, bool):
            raise TypeError("offer_throughput must be int or ThroughputProperties, not bool")
        if isinstance(offer, int):
            options["offerThroughput"] = offer
        elif isinstance(offer, ThroughputProperties):
            manual = offer.offer_throughput
            maximum = offer.auto_scale_max_throughput
            increment = offer.auto_scale_increment_percent
            if manual is not None and maximum is not None:
                raise ValueError("Specify manual throughput or autoscale, not both.")
            for name, value in (
                ("auto_scale_max_throughput", maximum),
                ("auto_scale_increment_percent", increment),
            ):
                # Only builtin integers are accepted; bool and int subclasses are intentionally excluded.
                if value is not None and type(value) is not int:  # pylint: disable=unidiomatic-typecheck
                    raise TypeError(f"{name} must be an integer, not a boolean or another type.")
            if maximum is not None:
                autoscale: dict[str, Any] = {"maxThroughput": maximum}
                if increment is not None:
                    autoscale["autoUpgradePolicy"] = {"throughputPolicy": {"incrementPercent": increment}}
                options["autoUpgradePolicy"] = json.dumps(autoscale)
            elif increment is not None:
                raise ValueError("auto_scale_max_throughput is required with auto_scale_increment_percent")
            elif manual is not None:
                options["offerThroughput"] = manual
            else:
                raise ValueError("ThroughputProperties must specify manual throughput or an autoscale maximum.")
        else:
            raise TypeError("offer_throughput must be int or ThroughputProperties")


def _validate_creation_headers(
    options: Mapping[str, Any], initial: Mapping[str, Any], operation_name: str,
) -> None:
    """Reject unsupported creation settings and conflicting provisioning headers.

    :param Mapping[str, Any] options: Internal creation options to validate.
    :param Mapping[str, Any] initial: Normalized customer header overrides.
    :param str operation_name: Operation name used in validation errors.
    :return: None.
    :rtype: None
    """
    if "prefer" in initial or any(isinstance(name, str) and name.lower() == "prefer" for name in options):
        raise TypeError(
            f"{operation_name}() does not accept the Prefer header; full database properties are required."
        )
    unsupported_options = options.keys() - _CREATE_DATABASE_OPTIONS
    if unsupported_options:
        names = ", ".join(sorted(repr(name) for name in unsupported_options))
        raise TypeError(
            f"{operation_name}() does not support request option(s): {names}; remove these options."
        )
    unsupported_headers = initial.keys() & _CREATE_DATABASE_INAPPLICABLE_HEADERS
    if unsupported_headers:
        names = ", ".join(repr(name) for name in sorted(unsupported_headers))
        raise TypeError(
            f"{operation_name}() does not support initial_headers entry(s): {names}; remove these headers."
        )
    has_manual = options.get("offerThroughput") is not None or "x-ms-offer-throughput" in initial
    has_autoscale = (
        options.get("autoUpgradePolicy") is not None
        or "x-ms-cosmos-offer-autopilot-settings" in initial
    )
    if has_manual and has_autoscale:
        raise ValueError("Specify manual throughput or autoscale, not both.")


def database_existence_read_options(
    request_options: Mapping[str, Any], operation_kwargs: Mapping[str, Any],
) -> dict[str, Any]:
    """Keep creation settings off existence reads and reject conditional results.

    :param Mapping[str, Any] request_options: Internal creation options, left unchanged.
    :param Mapping[str, Any] operation_kwargs: Remaining call keywords checked for conditions.
    :return: Read options without throughput provisioning settings or headers.
    :rtype: dict[str, Any]
    """
    headers = build_customer_headers(request_options.get("initialHeaders"), keep_unset_conditions=True)
    if (
        "accessCondition" in request_options
        or {"if_match", "if_none_match"}.intersection(operation_kwargs)
        or {"if-match", "if-none-match"}.intersection(headers)
    ):
        raise TypeError("create_database_if_not_exists() does not support conditional headers or access conditions")
    read_options = dict(request_options)
    read_options.pop("offerThroughput", None)
    read_options.pop("autoUpgradePolicy", None)
    if "initialHeaders" in read_options:
        read_options["initialHeaders"] = {
            name: value for name, value in headers.items()
            if name not in {"x-ms-offer-throughput", "x-ms-cosmos-offer-autopilot-settings"}
        }
    return read_options


def is_create_database_supported(
    request_options: Mapping[str, Any], operation_kwargs: Mapping[str, Any],
) -> bool:
    """Check option and header names for a create-database request.

    This check does not validate combinations such as manual throughput and autoscale.

    :param Mapping[str, Any] request_options: Internal creation options to check.
    :param Mapping[str, Any] operation_kwargs: Remaining call keywords to check.
    :return: True if the keyword and option names are allowed and no header name is rejected.
    :rtype: bool
    :raises ValueError: If ``timeout`` is not a supported number of seconds.
    """
    validate_operation_timeout(operation_kwargs.get("timeout"))
    # Azure Core handles tracing_options and tracing_attributes; they are not sent.
    if set(operation_kwargs).difference({"timeout", "tracing_options", "tracing_attributes"}):
        return False
    if set(request_options).difference(_CREATE_DATABASE_OPTIONS):
        return False
    initial = request_options.get("initialHeaders")
    if isinstance(initial, Mapping) and any(
        isinstance(name, str) and name.lower() in _CREATE_DATABASE_INAPPLICABLE_HEADERS
        for name in initial
    ):
        return False
    return True


def build_create_database_prepared(
    database: Dict[str, Any],
    request_options: Mapping[str, Any],
    *,
    kwargs: Optional[Mapping[str, Any]] = None,
) -> PreparedRequest:
    """Build the request that creates a database.

    :param dict[str, Any] database: Database properties containing the resource ID.
    :param Mapping[str, Any] request_options: Internal creation options to translate.
    :keyword Mapping[str, Any] or None kwargs: Remaining call keywords, including timeout.
    :return: The account-level request with serialized database properties.
    :rtype: ~azure.cosmos._backend.contracts.PreparedRequest
    """
    validate_resource(database)
    headers, settings = account_request_settings(request_options, kwargs)
    manual = settings.resource.offer_throughput is not None or "x-ms-offer-throughput" in headers
    autoscale = (
        settings.resource.autoscale_settings is not None
        or "x-ms-cosmos-offer-autopilot-settings" in headers
    )
    if manual and autoscale:
        raise ValueError("Specify manual throughput or autoscale, not both.")
    return PreparedRequest(
        op=OP_CREATE_DATABASE,
        container_link="",
        body_bytes=serialize_body_to_bytes(database),
        partition_key=BindingPartitionKey("cross_partition"),
        headers=headers,
        settings=settings,
        item_id=database["id"],
    )


def build_read_database_prepared(
    database_id: Any,
    request_options: Mapping[str, Any],
    *,
    kwargs: Optional[Mapping[str, Any]] = None,
) -> PreparedRequest:
    """Build an account-level prepared request to read a database.

    ``DatabaseProxy.read`` and ``create_database_if_not_exists`` use this same
    builder. For database "checkout", item_id holds "checkout" and container_link
    is empty. The builder performs no existence check or network I/O.

    :param Any database_id: Database name to stringify and normalize.
    :param Mapping[str, Any] request_options: Internal read options to translate.
    :keyword Mapping[str, Any] or None kwargs: Remaining call keywords, including timeout.
    :return: The account-level read request with a normalized database ID.
    :rtype: ~azure.cosmos._backend.contracts.PreparedRequest
    """
    read_options = dict(request_options)
    # A database belongs to the account, so no session token and no container
    # resource ID header are sent, as in earlier SDK versions.
    read_options.pop("sessionToken", None)
    read_options.pop(Constants.ContainerRID, None)
    normalized_database_id = str(database_id).rstrip("/")
    if not normalized_database_id:
        # Raise the same error earlier SDK versions raised, instead of sending a
        # request that the service backend rejects with a different error.
        raise ValueError("Failed Parsing ResourceID from link: /dbs/")
    headers, settings = account_request_settings(read_options, kwargs)
    return PreparedRequest(
        op=OP_READ_DATABASE,
        container_link="",
        body_bytes=b"",
        partition_key=BindingPartitionKey("cross_partition"),
        headers=headers,
        settings=settings,
        # A trailing slash is removed, so "mydb/" reads database "mydb", as in
        # earlier SDK versions.
        item_id=normalized_database_id,
    )


def database_read_or_delete_routing(
    operation: str,
    request_options: Mapping[str, Any],
    operation_kwargs: Mapping[str, Any],
) -> OperationRouting:
    """Keep the reason a database read or delete cannot use the supplied options.

    :param str operation: Name of the database operation.
    :param request_options: Options supplied in the request mapping.
    :type request_options: Mapping[str, Any]
    :param operation_kwargs: Keyword arguments supplied to the operation.
    :type operation_kwargs: Mapping[str, Any]
    :return: The routing decision, including the reason if the options are unsupported.
    :rtype: OperationRouting
    """
    error = resource_request_options_error(request_options, operation_kwargs)
    method = "DatabaseProxy.read" if operation == OP_READ_DATABASE else "delete_database"
    return OperationRouting(
        operation,
        error is None,
        unsupported_message=f"{method}() {error}" if error is not None else None,
    )


def resource_request_options_error(
    request_options: Mapping[str, Any],
    operation_kwargs: Mapping[str, Any],
) -> Optional[str]:
    """Check request options shared by database and container operations.

    The text is the end of an error message and starts with a verb, for example
    "does not support keyword argument(s): 'x'; remove these arguments.". The
    caller puts the operation name in front of it.

    :param Mapping[str, Any] request_options: Internal options to check.
    :param Mapping[str, Any] operation_kwargs: Remaining call keywords to check.
    :return: The reason, or None when every option is supported.
    :rtype: str or None
    :raises ValueError: If ``timeout`` is not a supported number of seconds.
    """
    timeout = operation_kwargs.get(Constants.Kwargs.TIMEOUT)
    validate_operation_timeout(timeout)
    option_timeout = request_options.get(Constants.Kwargs.TIMEOUT)
    # Only the timeout keyword is sent with the request; a timeout given only
    # in the options dictionary would be ignored.
    if option_timeout is not None and option_timeout != timeout:
        return "does not accept timeout inside an options dictionary; pass timeout directly as a keyword argument."
    if "connection_timeout" in operation_kwargs:
        return (
            "does not accept per-call connection_timeout; configure "
            "ConnectionPoolOptions.connection_timeout on the client's CosmosRuntime instead."
        )
    unsupported_kwargs = set(operation_kwargs).difference(_READ_DATABASE_SUPPORTED_KWARGS)
    if unsupported_kwargs:
        names = ", ".join(sorted(repr(name) for name in unsupported_kwargs))
        return f"does not support keyword argument(s): {names}; remove these arguments."
    return None


def reject_shadowed_session_token(kwargs: Mapping[str, Any], operation: str) -> None:
    """Reject a session token in ``feed_options``, even when ``request_options`` is also given.

    :param Mapping[str, Any] kwargs: Call keywords, including the options dictionaries.
    :param str operation: Operation name used in the error message.
    :return: None.
    :rtype: None
    :raises TypeError: If ``feed_options`` has a ``sessionToken`` entry.
    """
    feed_options = kwargs.get("feed_options")
    if "request_options" in kwargs and isinstance(feed_options, Mapping) and "sessionToken" in feed_options:
        raise TypeError(
            f"{operation}() does not support 'sessionToken' in feed_options; omit the session_token option."
        )


def validate_obsolete_resource_options(
    kwargs: Mapping[str, Any], operation: str
) -> None:
    """Reject the ``session_token`` and ``populate_query_metrics`` options.

    Both are looked for as keywords and inside ``request_options`` and
    ``feed_options``. The SDK does not support them for database and container
    operations.

    :param Mapping[str, Any] kwargs: Call keywords, including the options dictionaries.
    :param str operation: Operation name used in the error message.
    :return: None.
    :rtype: None
    :raises TypeError: If either option is given.
    """
    for option, key in (
        ("session_token", "sessionToken"),
        ("populate_query_metrics", "populateQueryMetrics"),
    ):
        if option in kwargs or any(
            isinstance(options, Mapping) and key in options
            for options in (kwargs.get("request_options"), kwargs.get("feed_options"))
        ):
            raise TypeError(f"{operation}() does not support the '{option}' option")


def reject_single_read_options(kwargs: Mapping[str, Any], operation: str) -> None:
    """Reject ``no_response`` and ``max_item_count`` on a read of one resource's properties.

    Such a read has no page to size, and ``no_response`` applies to write replies.
    Each option is rejected whatever its value, including ``False`` and ``None``.
    It is looked for as a keyword and, under either spelling, inside
    ``request_options`` and ``feed_options``.

    :param Mapping[str, Any] kwargs: Call keywords, including the options dictionaries.
    :param str operation: Operation name used in the error message.
    :return: None.
    :rtype: None
    :raises TypeError: If either option is given.
    """
    nested = [
        options for options in (kwargs.get("request_options"), kwargs.get("feed_options"))
        if isinstance(options, Mapping)
    ]
    for option, key in (
        ("no_response", "responsePayloadOnWriteDisabled"),
        ("max_item_count", "maxItemCount"),
    ):
        if option in kwargs or any(option in options or key in options for options in nested):
            raise TypeError(
                f"{operation}() does not support the '{option}' option; "
                "this call reads one resource's properties, not a page or a write response."
            )


def build_delete_database_prepared(
    database_link: Any,
    request_options: Mapping[str, Any],
    *,
    kwargs: Optional[Mapping[str, Any]] = None,
) -> PreparedRequest:
    """Build the prepared request that identifies the database to delete.

    :param Any database_link: Database link in ``dbs/{id}`` form.
    :param Mapping[str, Any] request_options: Internal delete options to translate.
    :keyword Mapping[str, Any] or None kwargs: Remaining call keywords, including timeout.
    :return: The account-level deletion request with its database ID.
    :rtype: ~azure.cosmos._backend.contracts.PreparedRequest
    """
    delete_options = dict(request_options)
    # As for the read, no session token and no container resource ID header are sent.
    delete_options.pop("sessionToken", None)
    delete_options.pop(Constants.ContainerRID, None)
    database_id = _database_id_from_link(database_link)
    headers, settings = account_request_settings(delete_options, kwargs)
    return PreparedRequest(
        op=OP_DELETE_DATABASE,
        container_link="",
        body_bytes=b"",
        partition_key=BindingPartitionKey("cross_partition"),
        headers=headers,
        settings=settings,
        item_id=database_id,
    )


def _database_id_from_link(database_link: Any) -> str:
    """Return the database name from a ``dbs/{id}`` link.

    :param Any database_link: Link to stringify and validate.
    :return: The nonempty database name without surrounding slashes.
    :rtype: str
    """
    normalized = str(database_link).strip("/")
    if not normalized.startswith("dbs/"):
        # Every caller reaches this through ``_get_database_link``, which always
        # emits ``dbs/{id}``. Anything else -- including a bare ``dbs`` -- means the
        # id is missing, so refuse rather than deleting a database named "dbs".
        raise ValueError("Failed Parsing ResourceID from link: /{}/".format(normalized))
    normalized = normalized[len("dbs/"):].strip("/")
    if not normalized:
        raise ValueError("Failed Parsing ResourceID from link: /dbs/")
    return normalized
