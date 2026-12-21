# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Prepare transactional batches and check the result of each operation."""
import time
from dataclasses import replace

from azure.core.exceptions import DecodeError

from .._base import _format_batch_operations
from .._constants import _Constants
from ..exceptions import CosmosBatchOperationError, CosmosHttpResponseError
from ._item_request import binding_partition_key, item_settings, normalized_key
from ._write_body import serialize_body_to_bytes
from ._write_request import PreparedWrite, resolve_no_response, take_request_options, validate_write_options


def prepare_batch(container, operations, partition_key, kwargs, default_timeout, client_headers=None):
    started = time.monotonic()
    op = "execute_item_batch"
    validate_write_options(op, kwargs)
    options = take_request_options(kwargs, default_timeout)
    connection = container.client_connection
    no_response = resolve_no_response(kwargs, options, connection)
    headers, settings, deadline = item_settings(
        kwargs, connection.default_headers, operation=op, started=started,
        client_headers=client_headers,
    )
    body = _format_batch_operations(list(operations))
    compact = connection._enable_compact_utf8_item_writes and any(  # pylint: disable=protected-access
        "resourceBody" in entry for entry in body
    )
    return PreparedWrite(
        op, container.container_link, None, None, binding_partition_key(normalized_key(partition_key)),
        serialize_body_to_bytes(body, ensure_ascii=not compact, allow_nan=False),
        replace(settings, no_response=no_response), headers,
    ), deadline, len(body)


def check_batch_results(results, response, expected_count):
    if not isinstance(results, list) or any(not isinstance(row, dict) or "statusCode" not in row for row in results):
        raise DecodeError(
            message="Transactional batch response must contain per-operation status codes.", response=response
        )
    if results and all(
            type(row["statusCode"]) is int  # pylint: disable=unidiomatic-typecheck
            and row["statusCode"] == -1 for row in results
    ):
        error = CosmosHttpResponseError(
            status_code=400, message="The service rejected the whole transactional batch without running any operation."
            " Check the call's options; a malformed session_token can cause this."
        )
        error.headers = response.headers
        raise error
    cause = None
    failed = False
    for index, row in enumerate(results):
        status = row["statusCode"]
        if type(status) is not int or not (  # pylint: disable=unidiomatic-typecheck
            200 <= status < 300 or 400 <= status < 600
        ):
            raise DecodeError(
                message=f"Transactional batch response has an invalid statusCode at index {index}.", response=response
            )
        if status >= 400:
            failed = True
            if status != 424:
                cause = index, status
    if cause is not None:
        index, status = cause
        raise CosmosBatchOperationError(
            index, headers=response.headers, status_code=status, operation_responses=results,
            message=f"There was an error in the transactional batch on index {index}. "
                    f"Error message: {_Constants.ERROR_TRANSLATIONS.get(status)}",
        )
    if failed:
        raise DecodeError(
            message="Every failed operation returned 424 (failed dependency); the failing operation is unknown.",
            response=response,
        )
    if len(results) != expected_count:
        raise DecodeError(
            message=f"Batch result count mismatch: expected {expected_count}, received {len(results)}.",
            response=response,
        )
