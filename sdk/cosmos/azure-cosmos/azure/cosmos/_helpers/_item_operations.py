# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Validate arguments, prepare requests and handle responses for single-item operations."""
from __future__ import annotations

import time
import warnings
from collections.abc import Callable, Mapping
from copy import deepcopy
from typing import Any, Dict, Optional

from .._backend.cosmos_backend import CosmosBackend
from .._backend.contracts import BackendResponse, PreparedRequest
from ..partition_key import (
    _Empty, NonePartitionKeyValue, NullPartitionKeyValue, PartitionKeyType,
    _return_undefined_or_empty_partition_key,
)
from . import _request_item
from ._client_context import ClientOperationDefaults, ClientLastResponseHeaders
from ._request_settings import (
    compose_item_options, validate_operation_timeout,
    overrides_driver_owned_header,
)
from ._item_prep import (
    prepare_item_deadline,
    prepare_patch_item_kwargs,
    prepare_replace_item_kwargs,
    serialize_patch_body,
    apply_patch_item_options,
    validate_item_arguments,
)
from ._document import build_create_document, serialize_document
from ._resource_validation import validate_resource
from ._response_parse import complete_item_response, process_backend_response, process_delete_response
from ._response_parse import validate_response_hook_is_synchronous
from .._operation_deadline import remaining_timeout


def normalize_item_arguments(
    op: str, arguments: Dict[str, Any], *, compact_utf8: bool = False,
    deadline: Optional[float] = None,
) -> tuple[Dict[str, Any], Dict[str, Any]]:
    """Split the caller's keyword arguments into request values and options.

    This does not look up the container. The container's resource ID (rid),
    and the partition key of a create, upsert or replace that has none, are
    found when the request runs.

    :param str op: Single-item operation identifier.
    :param dict[str, Any] arguments: Caller arguments copied before normalization.
    :keyword bool compact_utf8: Whether document and patch serialization emits non-ASCII UTF-8 directly.
    :keyword float or None deadline: Monotonic deadline to carry into execution.
    :return: Normalized request values and internal request options.
    :rtype: tuple[dict, dict]
    """
    validate_item_arguments(op, arguments)
    if op == "delete_all_items_by_partition_key":
        for name in ("etag", "match_condition"):
            if arguments.get(name) is not None:
                warnings.warn(f"'{name}' is deprecated for {op}.", DeprecationWarning, stacklevel=3)
    if op in ("delete_item", "delete_all_items_by_partition_key"):
        hook = arguments.get("response_hook")
        if hook is not None and not callable(hook):
            raise TypeError(f"{op} response_hook must be callable.")
        validate_response_hook_is_synchronous(hook, op)
    kwargs = dict(arguments)
    if op == "delete_all_items_by_partition_key":
        kwargs.setdefault("request_options", kwargs.get("feed_options"))
        deadline = prepare_item_deadline(kwargs, op, time.monotonic())
    if (
        op in ("read_item", "replace_item", "patch_item", "delete_item")
        and "_item_self_link" in kwargs
        and not isinstance(kwargs["_item_self_link"], str)
    ):
        raise TypeError(f"{op} target _self must be a string.")
    item_self_link = kwargs.pop("_item_self_link", None)
    if op == "patch_item":
        prepare_patch_item_kwargs(kwargs)
    elif op == "replace_item":
        prepare_replace_item_kwargs(kwargs)
    body = kwargs.pop("body", None)
    patch_operations = kwargs.pop("patch_operations", None)
    generate_id = kwargs.pop("enable_automatic_id_generation", False)
    inherited_deadline = kwargs.pop("_item_operation_deadline", deadline)
    args = {
        "container_link": kwargs.pop("container_link"),
        "item_id": kwargs.pop("item_id", None),
        "item_self_link": item_self_link if op in ("read_item", "replace_item", "patch_item", "delete_item") else None,
        "filter_predicate": kwargs.pop("filter_predicate", None),
        "indexing_directive": kwargs.pop("indexing_directive", None),
        "deadline": deadline if op == "create_item" else inherited_deadline,
    }
    if op in ("create_item", "upsert_item", "replace_item"):
        if op == "create_item":
            body = build_create_document(body, generate_id=generate_id)
        elif isinstance(body, dict) or (op == "upsert_item" and isinstance(body, Mapping)):
            body = dict(body)
            validate_resource(body)
            if op == "upsert_item" and body.get("id", "") == "":
                raise ValueError("upsert_item requires a non-empty 'id' in the item body.")
        args["document"] = serialize_document(
            body, operation=op, compact_utf8=compact_utf8,
        )
    populate_query_metrics = kwargs.pop("populate_query_metrics", None)
    options = compose_item_options(kwargs)
    if op in ("upsert_item", "replace_item") and populate_query_metrics is not None:
        warnings.warn(
            "the populate_query_metrics flag does not apply to this method "
            "and will be removed in the future",
            DeprecationWarning,
        )
        options["populateQueryMetrics"] = populate_query_metrics
    if op == "patch_item" and args["filter_predicate"] is not None:
        options["filterPredicate"] = args["filter_predicate"]
    if op == "patch_item":
        options = deepcopy(options)
        args["body_bytes"] = serialize_patch_body(
            patch_operations, compact_utf8=compact_utf8,
            filter_predicate=options.pop("filterPredicate", None),
        )
        apply_patch_item_options(options)
    args["kwargs"] = kwargs
    return args, options


def validate_item_options(
    args: Dict[str, Any], options: Dict[str, Any], *, operation: Optional[str] = None,
) -> None:
    """Reject options the SDK cannot honor, before anything is sent.

    Unsupported controls raise TypeError. An invalid timeout raises ValueError.

    :param dict[str, Any] args: Normalized request values containing remaining call keywords.
    :param dict[str, Any] options: Internal request options checked for unsupported controls.
    :keyword str or None operation: Item operation name used in the error,
        or None if no operation name was supplied.
    :return: None.
    :rtype: None
    """
    name = f"{operation}()" if operation else "This operation"
    for key in ("connection_timeout", "retry_write"):
        if args["kwargs"].get(key) is not None or options.get(key) is not None:
            raise TypeError(f"{name} does not support per-call {key}.")
    if operation in ("create_item", "upsert_item", "replace_item", "patch_item", "delete_item", "execute_item_batch"):
        for option_name in ("availabilityStrategy", "availability_strategy"):
            strategy = options.get(option_name)
            if strategy is not None and strategy is not False:
                raise TypeError(
                    f"{name} does not support write hedging through availability_strategy; "
                    "omit it or pass None or False."
                )
    timeout = args["kwargs"].get("timeout", options.get("timeout"))
    validate_operation_timeout(timeout, "Item")
    if overrides_driver_owned_header(options):
        raise TypeError(
            f"{name} cannot set accept, cache-control, user-agent or x-ms-version in "
            "initial_headers; the SDK sets these headers itself."
        )


def normalize_item_partition_key(value: Any, system_key: bool) -> Any:
    """Normalize the public partition-key sentinels before request building.

    A caller can pass NonePartitionKeyValue or NullPartitionKeyValue in place
    of a real key. What the first of those should become depends on whether
    the container uses a system key, so that answer has to be handed in by
    whoever already knows the container's definition.

    :param Any value: Public partition key or sentinel.
    :param bool system_key: Whether the container uses a system partition key.
    :return: The original key or the corresponding undefined, empty, or null representation.
    :rtype: Any
    """
    if value == NonePartitionKeyValue:
        return _return_undefined_or_empty_partition_key(system_key)
    if value == NullPartitionKeyValue:
        return None
    return value


def build_item_request(
    op: str, args: Dict[str, Any], options: Dict[str, Any],
    defaults: ClientOperationDefaults,
) -> PreparedRequest:
    """Build the prepared request for one item operation.

    Picks the builder that matches the operation and gives it what that
    operation needs: a read needs an id or resource address, a create needs a document. Returns
    the finished request and nothing else. No lookups, no sending.

    Both the sync and async paths call this and get identical results.

    :param str op: Single-item operation identifier selecting the request builder.
    :param dict[str, Any] args: Normalized target, serialized body, and operation-specific values.
    :param dict[str, Any] options: Internal request options containing any explicit partition key.
    :param ClientOperationDefaults defaults: Client defaults for write response bodies.
    :return: The prepared item request without performing I/O.
    :rtype: ~azure.cosmos._backend.contracts.PreparedRequest
    """
    # The SDK does not look up whether the container uses a system partition
    # key; that would need a lookup before the request is built. So False is
    # passed, and NonePartitionKeyValue always becomes the undefined key.
    # Earlier versions of the SDK sent an empty key for system-key containers.
    partition_key = normalize_item_partition_key(options.get("partitionKey", _Empty()), False)
    common = {
        "container_link": args["container_link"],
        "partition_key_value": partition_key,
        "container_rid": None,
        "request_options": options,
    }
    if op in ("create_item", "upsert_item", "replace_item"):
        common["extract_partition_key"] = "partitionKey" not in options
    if op == "create_item":
        return _request_item.build_create_item_request(
            document=args["document"],
            indexing_directive=args["indexing_directive"],
            no_response_on_write_default=defaults.no_response_on_write,
            **common,
        )
    if op in ("upsert_item", "replace_item"):
        if op == "replace_item":
            common["item_id"] = args["item_id"]
            common["item_self_link"] = args["item_self_link"]
        builder = (
            _request_item.build_upsert_item_request if op == "upsert_item"
            else _request_item.build_replace_item_request
        )
        return builder(
            document=args["document"],
            no_response_on_write_default=defaults.no_response_on_write, **common,
        )
    if op == "patch_item":
        return _request_item.build_patch_item_request(
            item_id=args["item_id"],
            item_self_link=args["item_self_link"],
            body_bytes=args["body_bytes"],
            no_response_on_write_default=defaults.no_response_on_write, **common,
        )
    if op == "read_item":
        return _request_item.build_read_item_request(
            item_id=args["item_id"], item_self_link=args["item_self_link"], **common
        )
    if op == "delete_all_items_by_partition_key":
        return _request_item.build_partition_delete_request(**common)
    return _request_item.build_delete_item_request(
        item_id=args["item_id"], item_self_link=args["item_self_link"], **common
    )


def finish_item_response(
    op: str,
    response: BackendResponse,
    response_state: Optional[ClientLastResponseHeaders],
    response_hook: Any,
    deadline: Optional[float],
) -> Any:
    """Parse the item response and invoke the operation's response hook, if supplied.

    The sync and async item helpers both use this.

    - Patch: parse the response, check the time limit, then call the hook
      with copies of the headers and body.
    - Replace: check the time limit, then parse the response and call the hook.
    - Delete: record the headers, call the hook with None as the body, and
      return None.
    - Create, read and upsert: parse the response and call the hook. Create
      and read pass no hook here; their public methods call it.

    :param str op: Single-item operation identifier.
    :param BackendResponse response: Backend response to check and parse.
    :param ClientLastResponseHeaders or None response_state: Where to record the response headers, or None.
    :param callable or None response_hook: Synchronous callback, or None.
    :param float or None deadline: Monotonic deadline checked for patch and replace.
    :return: Parsed item properties, or None for deletion.
    :rtype: ~azure.cosmos.CosmosDict or None
    """
    if op == "patch_item":
        parsed = process_backend_response(response, response_state=response_state)
        return complete_item_response(parsed, response_hook, deadline)
    if op == "replace_item":
        remaining_timeout(deadline)
    if op in ("delete_item", "delete_all_items_by_partition_key"):
        return process_delete_response(response, response_state=response_state, response_hook=response_hook)
    return process_backend_response(response, response_state=response_state, response_hook=response_hook)


class ItemHelper:
    """Runs one item operation, from caller arguments to finished result.

    Holds the client's backend, the client-wide defaults, and an optional
    place to record the headers of the most recent response.
    """

    def __init__(
        self, backend: CosmosBackend, defaults: Optional[ClientOperationDefaults] = None,
        response_state: Optional[ClientLastResponseHeaders] = None,
    ) -> None:
        if defaults is not None and not isinstance(defaults, ClientOperationDefaults):
            raise TypeError("defaults must be ClientOperationDefaults, not a client connection")
        if response_state is not None and not isinstance(response_state, ClientLastResponseHeaders):
            raise TypeError("response_state must be ClientLastResponseHeaders")
        self._backend = backend
        self._defaults = defaults if defaults is not None else ClientOperationDefaults()
        self._response_state = response_state

    def _run(
        self, op: str, arguments: Dict[str, Any], *, deadline: Optional[float] = None,
        resolve_key: Optional[Callable[[PartitionKeyType, Dict[str, Any]], PartitionKeyType]] = None,
    ) -> Any:
        """Prepare, send, and interpret one operation.

        :param str op: Single-item operation identifier.
        :param dict[str, Any] arguments: Target, body, and caller request options to normalize.
        :keyword float or None deadline: Monotonic deadline passed through preparation and execution.
        :return: Parsed item properties, or None for deletion.
        :rtype: ~azure.cosmos.CosmosDict or None
        """
        args, options = normalize_item_arguments(
            op, arguments, compact_utf8=self._defaults.enable_compact_utf8_item_writes,
            deadline=deadline,
        )
        validate_item_options(args, options, operation=op)
        if resolve_key is not None:
            options["partitionKey"] = resolve_key(
                options["partitionKey"], dict(options, _item_operation_deadline=args["deadline"])
            )
        self._defaults.apply_to_options(options)
        prepared = build_item_request(op, args, options, self._defaults)
        response = self._backend.execute(prepared, deadline=args["deadline"])
        return finish_item_response(
            op, response, self._response_state, args["kwargs"].get("response_hook"), args["deadline"]
        )

    def create_item(self, *, deadline: Optional[float], **kwargs: Any) -> Any:
        """Create an item, failing if that id and partition key already exist.

        Use the deadline set by the caller so that request preparation counts
        toward the timeout.

        :keyword float or None deadline: Monotonic creation deadline established by the public method.
        :return: Created item properties with response headers.
        :rtype: ~azure.cosmos.CosmosDict
        """
        return self._run("create_item", kwargs, deadline=deadline)

    def read_item(self, **kwargs: Any) -> Any:
        """Read one item by its id and partition key.

        ``kwargs`` contains the container link, item target, partition key, and read options.

        :return: Item properties with response headers.
        :rtype: ~azure.cosmos.CosmosDict
        """
        return self._run("read_item", kwargs)

    def delete_all_items_by_partition_key(
        self, resolve_key: Callable[[PartitionKeyType, Dict[str, Any]], PartitionKeyType], /, **kwargs: Any
    ) -> None:
        self._run("delete_all_items_by_partition_key", kwargs, resolve_key=resolve_key)

    def delete_item(self, **kwargs: Any) -> Any:
        """Delete an item. Returns nothing; the reply is read for its headers.

        ``kwargs`` contains the container link, item target, partition key, and deletion options.

        :return: None.
        :rtype: None
        """
        return self._run("delete_item", kwargs)

    def upsert_item(self, **kwargs: Any) -> Any:
        """Create an item, or replace the item with the same id and partition key.

        ``kwargs`` contains the container link, document body, and upsert options.

        :return: Upserted item properties with response headers.
        :rtype: ~azure.cosmos.CosmosDict
        """
        return self._run("upsert_item", kwargs)

    def replace_item(self, **kwargs: Any) -> Any:
        """Replace the item with this id and partition key, failing if it is absent.

        ``kwargs`` contains the container link, item target, replacement body, and request options.

        :return: Replaced item properties with response headers.
        :rtype: ~azure.cosmos.CosmosDict
        """
        return self._run("replace_item", kwargs)

    def patch_item(self, **kwargs: Any) -> Any:
        """Apply changes to one item and complete its response, including the hook.

        ``kwargs`` contains the container link, item target, patch operations, and request options.

        :return: Patched item properties with response headers.
        :rtype: ~azure.cosmos.CosmosDict
        """
        return self._run("patch_item", kwargs)
