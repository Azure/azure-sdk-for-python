# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Clear error messages for public members that were removed from the SDK.

Looking up a removed member still raises ``AttributeError``, as for any missing
attribute, but the message also says why the member is gone and what to use
instead. Misspelled names get Python's usual message with nothing added.
"""

from functools import wraps
from inspect import iscoroutinefunction, signature
from typing import Any, Callable, Mapping, TypeVar

from .._diagnostic_logging import operation_logging
from .._diagnostic_settings import _SCALARS, _explicit_settings

_Func = TypeVar("_Func", bound=Callable[..., Any])

_USERS_REMOVED = "Cosmos DB users and permissions are not supported in this version of the SDK."
_OFFER_REMOVED = "It was removed in this version of the SDK. Use get_throughput() instead."
_REPLACE_THROUGHPUT_REMOVED = "Use begin_replace_throughput() and call result() on the returned poller."
_CONFLICTS_NOT_AVAILABLE = "Conflict APIs are not available in the preview."

REMOVED_CLIENT_ATTRIBUTES: Mapping[str, str] = {
    "create_database_if_not_exists": (
        "Use create_database() to create a database or get_database_client() to access an existing one."
    ),
    "get_database_account": (
        "Account settings are not part of this client. Read them through the Azure "
        "management API, for example with the azure-mgmt-cosmosdb package."
    ),
}

REMOVED_DATABASE_ATTRIBUTES: Mapping[str, str] = {
    "create_container_if_not_exists": (
        "Use create_container() to create a container or get_container_client() to access an existing one."
    ),
    "read_offer": _OFFER_REMOVED,
    "replace_throughput": _REPLACE_THROUGHPUT_REMOVED,
    "get_user_client": _USERS_REMOVED,
    "list_users": _USERS_REMOVED,
    "query_users": _USERS_REMOVED,
    "create_user": _USERS_REMOVED,
    "upsert_user": _USERS_REMOVED,
    "replace_user": _USERS_REMOVED,
    "delete_user": _USERS_REMOVED,
}

REMOVED_CONTAINER_ATTRIBUTES: Mapping[str, str] = {
    "semantic_rerank": "Semantic reranking is not a Cosmos DB operation. Use a separate reranking service.",
    "read_all_items": 'Use container.query_items("SELECT * FROM c") to read every item.',
    "scripts": (
        "Stored procedures, triggers, and user-defined functions are not supported in this "
        "version of the SDK."
    ),
    "is_system_key": (
        "Containers with a system-defined partition key are not supported in this version "
        "of the SDK. To check a container, use "
        'container.read()["partitionKey"].get("systemKey", False).'
    ),
    "read_offer": _OFFER_REMOVED,
    "replace_throughput": _REPLACE_THROUGHPUT_REMOVED,
    "list_conflicts": _CONFLICTS_NOT_AVAILABLE,
    "query_conflicts": _CONFLICTS_NOT_AVAILABLE,
    "get_conflict": _CONFLICTS_NOT_AVAILABLE,
    "delete_conflict": _CONFLICTS_NOT_AVAILABLE,
}

# The async client must await read(), so its example differs.
REMOVED_ASYNC_CONTAINER_ATTRIBUTES: Mapping[str, str] = {
    **REMOVED_CONTAINER_ATTRIBUTES,
    "is_system_key": (
        "Containers with a system-defined partition key are not supported in this version "
        "of the SDK. To check a container, use "
        '(await container.read())["partitionKey"].get("systemKey", False).'
    ),
}


RESULT_HEADERS = "Call get_response_headers() on the returned value to read the response headers."
THROUGHPUT_HEADERS = (
    "If the result is not None, call result.get_response_headers(). "
    "To inspect calls that return None, set diagnostics_handler on CosmosClient "
    "and read request_charge from the diagnostics summary."
)
PROPERTIES_HEADERS = (
    "Pass return_properties=True and call get_response_headers() on the returned properties "
    "to read the response headers."
)
DELETE_HEADERS = (
    "The call returns an empty result; call get_response_headers() on it to read the response headers."
)
PAGER_HEADERS = (
    "After fetching a page, call get_response_headers() on the returned pager to read that page's "
    "response headers."
)


def validate_operation_keywords(
    replacement: str, *, ignore_if_none: tuple[str, ...] = ()
) -> Callable[[_Func], _Func]:
    """Validate before tracing and condition decorators can consume undeclared keywords.

    :param str replacement: How to read the response headers instead, shown when a removed keyword is passed.
    :keyword tuple[str, ...] ignore_if_none: Undeclared keywords treated as omitted only when set to None.
    :returns: A decorator that checks the keywords passed to the method.
    :rtype: Callable
    """
    def decorate(method: _Func) -> _Func:
        parameters = signature(method).parameters
        positional = tuple(
            (i, name) for i, (name, param) in enumerate(parameters.items())
            if param.kind == param.POSITIONAL_OR_KEYWORD and name in _SCALARS
        )
        operation = {"DatabaseProxy.read": "read_database", "ContainerProxy.read": "read_container"}.get(
            method.__qualname__, method.__name__
        )

        def validate(kwargs: dict[str, Any]) -> None:
            for name in ignore_if_none:
                if kwargs.get(name) is None:
                    kwargs.pop(name, None)
            unknown = kwargs.keys() - parameters.keys()
            if unknown:
                _check_removed_keywords(kwargs, method.__name__, replacement)
                names = ", ".join(repr(key) for key in sorted(unknown))
                raise TypeError(f"{method.__name__}() got unexpected keyword arguments: {names}")
            for name in ("tracing_options", "tracing_attributes"):
                if kwargs.get(name) is None:
                    kwargs.pop(name, None)

        def diagnostics(args, kwargs):
            owner = args[0] if args else kwargs.get("self")
            overrides = _explicit_settings(kwargs) if kwargs else None
            if positional and len(args) > positional[0][0]:
                supplied = _explicit_settings({name: args[i] for i, name in positional if i < len(args)})
                if supplied:
                    overrides = {**supplied, **(overrides or {})}
            return operation_logging(owner, operation, timeout=kwargs.get("timeout"), overrides=overrides)

        if iscoroutinefunction(method):
            @wraps(method)
            async def invoke_async(*args, **kwargs):
                validate(kwargs)
                with diagnostics(args, kwargs) as summary:
                    result = await method(*args, **kwargs)
                return summary.complete(result, pager=replacement == PAGER_HEADERS)

            return invoke_async  # type: ignore[return-value]

        @wraps(method)
        def invoke(*args, **kwargs):
            validate(kwargs)
            if operation == "query_items" and len(args) > 4:
                raise TypeError("The fourth positional argument (enable_cross_partition_query) was removed. "
                                "Pass partition_key to restrict the query and use keywords for other options.")
            with diagnostics(args, kwargs) as summary:
                result = method(*args, **kwargs)
            return summary.complete(result, pager=replacement == PAGER_HEADERS)

        return invoke  # type: ignore[return-value]
    return decorate


def _check_removed_keywords(kwargs: Mapping[str, object], operation: str, replacement: str) -> None:
    """Explain removed keywords and unsupported batch conditions before any work starts.

    Each keyword is refused even when its value is ``None`` or ``False``, so code written for earlier
    versions fails clearly instead of silently losing the callback or the log entries.

    :param kwargs: The keyword arguments the operation received.
    :type kwargs: Mapping[str, object]
    :param str operation: The operation name to show in the error.
    :param str replacement: How to read the response headers instead.
    :raises TypeError: One of the removed keywords was passed.
    """
    if "response_hook" in kwargs:
        if operation == "read_feed_ranges":
            raise TypeError(
                "read_feed_ranges does not accept response_hook in this version of the SDK. "
                "To receive a summary of each lookup, set diagnostics_handler on CosmosClient."
            )
        raise TypeError(f"{operation} does not accept response_hook in this version of the SDK. {replacement}")
    for name in ("logger", "logging_enable", "enable_diagnostics_logging", "diagnostics_handler"):
        if name in kwargs:
            if operation == "read_feed_ranges":
                raise TypeError(
                    f"read_feed_ranges does not accept {name} in this version of the SDK. Set the log level on "
                    "azure.cosmos.diagnostics or your custom logger. To receive a summary of each lookup, "
                    "set diagnostics_handler on CosmosClient."
                )
            raise TypeError(
                f"{operation} does not accept {name} in this version of the SDK. Set the log level on "
                f"azure.cosmos.diagnostics or your custom logger. For every operation or page, "
                f"set diagnostics_handler on CosmosClient. {replacement}"
            )
    if operation == "create_item" and "enable_automatic_id_generation" in kwargs:
        raise TypeError("create_item() no longer accepts enable_automatic_id_generation; "
                        "supply a non-empty 'id' in the item body.")
    if operation == "query_items" and "enable_cross_partition_query" in kwargs:
        raise TypeError("enable_cross_partition_query was removed; pass partition_key or feed_range "
                        "to restrict the query, or omit both to query the whole container.")
    if operation == "execute_item_batch":
        for name in ("etag", "match_condition"):
            if name in kwargs:
                raise TypeError(
                    f"{operation}() does not support batch-wide {name}; set a condition on an individual entry."
                )


def missing_attribute(owner: object, name: str, removed: Mapping[str, str]) -> AttributeError:
    """Build the error for a missing attribute, explaining it if the member was removed.

    :param object owner: The object the attribute was looked up on.
    :param str name: The attribute name.
    :param removed: The removed members of the owner's class, with the reason for each.
    :type removed: Mapping[str, str]
    :returns: The error to raise.
    :rtype: AttributeError
    """
    message = f"'{type(owner).__name__}' object has no attribute '{name}'"
    reason = removed.get(name)
    if reason:
        # Leaving out ``name`` stops Python from adding a "Did you mean" hint,
        # which would point at an unrelated member.
        return AttributeError(f"{message}. {reason}", obj=owner)
    return AttributeError(message, name=name, obj=owner)
