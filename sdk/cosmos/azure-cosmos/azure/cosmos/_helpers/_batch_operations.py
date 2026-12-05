# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Prepare transactional batches and interpret their per-operation results."""

from __future__ import annotations

import time
from dataclasses import replace
from typing import Any, Optional

from azure.core.utils import CaseInsensitiveDict

from .._backend.capabilities import OperationRouting, reject_max_item_count
from .._backend.contracts import BackendResponse, PreparedRequest
from .._backend.errors import BindingProtocolError
from .._backend.operations import OP_EXECUTE_ITEM_BATCH
from .._base import _format_batch_operations
from .._constants import _Constants as Constants
from .._cosmos_responses import CosmosList
from .._operation_deadline import remaining_timeout
from ..exceptions import CosmosBatchOperationError, CosmosHttpResponseError
from ._item_operations import normalize_item_partition_key, validate_item_options
from .._backend.capabilities import reject_query_metrics
from ._item_prep import prepare_item_deadline, reject_item_connection_timeout
from ._partition_key import normalize_partition_key
from ._request_settings import (
    build_request_headers_and_settings,
    compose_item_options,
    get_match_headers,
    reject_unsupported_feed_options,
)
from ._response_parse import (
    build_response_headers,
    call_response_hook,
    parse_response_body,
    validate_response_hook_is_synchronous,
)
from ._wire_encoding import serialize_body_to_bytes


def prepare_batch(
    proxy: Any, operations: Any, partition_key: Any, kwargs: dict[str, Any]
) -> tuple[PreparedRequest, Optional[float], Any]:
    """Copy the inputs, start the time limit, and build the batch request.

    :param Any proxy: Container proxy owning the execution context and resource link.
    :param Any operations: Batch operation tuples copied and converted to service operation dictionaries.
    :param Any partition_key: Public partition key shared by every operation.
    :param dict[str, Any] kwargs: Call options copied before request preparation.
    :return: Prepared batch request, monotonic deadline, and optional response callback.
    :rtype: tuple[PreparedRequest, float or None, callable or None]
    """
    started = time.monotonic()
    reject_max_item_count(kwargs, OP_EXECUTE_ITEM_BATCH)
    reject_query_metrics(kwargs, OP_EXECUTE_ITEM_BATCH)
    reject_item_connection_timeout(OP_EXECUTE_ITEM_BATCH, kwargs)
    kwargs = dict(kwargs)
    hook = kwargs.pop("response_hook", None)
    if hook is not None and not callable(hook):
        raise TypeError("execute_item_batch response_hook must be callable.")
    validate_response_hook_is_synchronous(hook, OP_EXECUTE_ITEM_BATCH)
    # Validate the deprecated batch-wide pair without applying it to any operation.
    get_match_headers({name: kwargs.pop(name) for name in ("etag", "match_condition") if name in kwargs})
    # Accept feed_options as another name for request_options; the time limit
    # below reads its timeout from request_options.
    if "request_options" not in kwargs:
        kwargs["request_options"] = kwargs.get("feed_options")
    deadline = prepare_item_deadline(kwargs, OP_EXECUTE_ITEM_BATCH, started)
    options = compose_item_options(kwargs)
    validate_item_options({"kwargs": kwargs}, options, operation=OP_EXECUTE_ITEM_BATCH)
    reject_unsupported_feed_options(
        OP_EXECUTE_ITEM_BATCH,
        kwargs.keys() - {"timeout", "tracing_options", "tracing_attributes", "logger", "logging_enable"},
        options,
    )
    # Batch preparation is part of the proxy implementation and shares its internal defaults.
    context = proxy._client_context  # pylint: disable=protected-access
    context.defaults.apply_to_options(options)
    headers, settings = build_request_headers_and_settings(options)
    body = _format_batch_operations(list(operations))
    # Compact UTF-8 applies only to item bodies. A batch with only reads and
    # deletes has none, so it stays ASCII-escaped, as earlier versions always were.
    compact_utf8 = context.defaults.enable_compact_utf8_item_writes and any(
        isinstance(operation, dict) and "resourceBody" in operation for operation in body
    )
    # As for single-item operations, the SDK does not look up whether the
    # container uses a system partition key, so NonePartitionKeyValue becomes
    # the undefined key.
    prepared = PreparedRequest(
        op=OP_EXECUTE_ITEM_BATCH,
        container_link=proxy.container_link,
        partition_key=normalize_partition_key(normalize_item_partition_key(partition_key, False)),
        body_bytes=serialize_body_to_bytes(
            body,
            ensure_ascii=not compact_utf8,
            allow_nan=False,
        ),
        headers=headers,
        settings=settings,
    )
    remaining_timeout(deadline)
    return prepared, deadline, hook


def complete_batch(
    proxy: Any, response: BackendResponse, hook: Any, deadline: Optional[float]
) -> CosmosList:
    """Preserve batch error indices, operation results, response headers and hooks.

    :param Any proxy: Container proxy owning the client response-header state.
    :param BackendResponse response: Batch response carrying per-operation statuses.
    :param callable or None hook: Callback receiving copied headers and successful operation results.
    :param float or None deadline: Monotonic deadline checked before success completion.
    :return: Successful operation results with response headers.
    :rtype: ~azure.cosmos.CosmosList
    """
    headers = build_response_headers(response)
    # Completion publishes diagnostic headers to the proxy's internal client context.
    context = proxy._client_context  # pylint: disable=protected-access
    context.response_state.last_response_headers = CaseInsensitiveDict(headers)
    results = parse_response_body(replace(response, headers=headers))
    if not isinstance(results, list) or any(
        not isinstance(result, dict) or "statusCode" not in result for result in results
    ):
        raise BindingProtocolError("Transactional batch response must contain per-operation status codes.")
    # The service can reply 200 with statusCode -1 on every entry when it refuses the
    # whole batch, for example for a malformed session_token. Report this as a 400
    # error, because the request was rejected, not as a response the SDK cannot read.
    if results and all(result["statusCode"] == -1 for result in results):
        error = CosmosHttpResponseError(
            status_code=400,
            message=(
                "The service rejected the whole transactional batch without running any "
                "operation and gave no reason (every operation result has statusCode -1). "
                "Check the call's options; a malformed session_token can cause this."
            ),
        )
        error.headers = headers
        raise error
    statuses = []
    for index, result in enumerate(results):
        status = result["statusCode"]
        if (
            not isinstance(status, int)
            or isinstance(status, bool)
            or not 200 <= status < 600
        ):
            raise BindingProtocolError(
                f"Transactional batch response has an invalid statusCode at index {index}; "
                "expected an integer HTTP status from 200 to 599."
            )
        statuses.append(status)
    failed = [i for i, status in enumerate(statuses) if status >= 400]
    if failed:
        causes = [i for i in failed if statuses[i] != 424]
        if not causes:
            raise BindingProtocolError(
                "The transactional batch response marks every failed operation as 424 "
                "(failed dependency), so the failing operation is unknown."
            )
        index = causes[-1]
        status = statuses[index]
        raise CosmosBatchOperationError(
            index,
            headers=headers,
            status_code=status,
            message="There was an error in the transactional batch on index {}. Error message: {}".format(
                index, Constants.ERROR_TRANSLATIONS.get(status)
            ),
            operation_responses=results,
        )
    remaining_timeout(deadline)
    if hook is not None:
        call_response_hook(hook, CaseInsensitiveDict(headers), results)
    return CosmosList(results, response_headers=headers)


def execute_batch(proxy: Any, operations: Any, partition_key: Any, kwargs: dict[str, Any]) -> CosmosList:
    """Run a transactional batch and return the result of each operation.

    :param Any proxy: Container proxy that runs the batch.
    :param Any operations: Batch operation tuples.
    :param Any partition_key: Partition key shared by every operation.
    :param dict[str, Any] kwargs: The caller's execute_item_batch keywords.
    :return: The result of each operation, with response headers.
    :rtype: ~azure.cosmos.CosmosList
    :raises CosmosBatchOperationError: An operation in the batch failed.
    """
    prepared, deadline, hook = prepare_batch(proxy, operations, partition_key, kwargs)
    # The proxy delegates execution to its already-selected internal adapter.
    return proxy._client_context.adapter.run_operation(  # pylint: disable=protected-access
        routing=OperationRouting(OP_EXECUTE_ITEM_BATCH),
        build_request=lambda: prepared,
        process_response=lambda response: complete_batch(proxy, response, hook, deadline),
        deadline=deadline,
    )


async def execute_batch_async(
    proxy: Any, operations: Any, partition_key: Any, kwargs: dict[str, Any]
) -> CosmosList:
    """Run a transactional batch asynchronously and return each operation's result.

    :param Any proxy: Async container proxy that runs the batch.
    :param Any operations: Batch operation tuples.
    :param Any partition_key: Partition key shared by every operation.
    :param dict[str, Any] kwargs: The caller's execute_item_batch keywords.
    :return: The result of each operation, with response headers.
    :rtype: ~azure.cosmos.CosmosList
    :raises CosmosBatchOperationError: An operation in the batch failed.
    """
    prepared, deadline, hook = prepare_batch(proxy, operations, partition_key, kwargs)
    # The proxy delegates execution to its already-selected internal adapter.
    return await proxy._client_context.adapter.run_operation(  # pylint: disable=protected-access
        routing=OperationRouting(OP_EXECUTE_ITEM_BATCH),
        build_request=lambda: prepared,
        process_response=lambda response: complete_batch(proxy, response, hook, deadline),
        deadline=deadline,
    )
