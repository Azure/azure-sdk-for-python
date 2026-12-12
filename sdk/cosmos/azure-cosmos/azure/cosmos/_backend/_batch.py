# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Prepare transactional batches and check the result of each operation."""
import time
from dataclasses import replace

from azure.core.utils import CaseInsensitiveDict

from .._base import _format_batch_operations
from .._constants import _Constants
from ..exceptions import CosmosBatchOperationError, CosmosHttpResponseError
from ._item_request import binding_partition_key, item_settings, normalized_key
from ._write_body import serialize_body_to_bytes
from ._write_request import PreparedWrite, resolve_no_response, validate_write_options


def prepare_batch(container, operations, partition_key, kwargs, default_timeout, client_headers=None):
    started = time.monotonic()
    op = "execute_item_batch"
    for key in ("etag", "match_condition"):
        if kwargs.pop(key, None) is not None:
            raise TypeError(f"{op}() does not support batch-wide {key}; set a condition on an individual entry.")
    validate_write_options(op, kwargs)
    options = dict(kwargs.pop("request_options", kwargs.pop("feed_options", None)) or {})
    kwargs["request_options"] = options
    if kwargs.get("timeout", options.get("timeout")) is None:
        kwargs["timeout"] = default_timeout
    connection = container.client_connection
    no_response = resolve_no_response(kwargs, options, connection)
    headers, settings, deadline = item_settings(
        kwargs, CaseInsensitiveDict(connection.default_headers), operation=op, started=started,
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
    ), deadline


def check_batch_results(results, headers):
    if not isinstance(results, list) or any(not isinstance(row, dict) or "statusCode" not in row for row in results):
        raise RuntimeError("Transactional batch response must contain per-operation status codes.")
    if results and all(
            type(row["statusCode"]) is int  # pylint: disable=unidiomatic-typecheck
            and row["statusCode"] == -1 for row in results
    ):
        error = CosmosHttpResponseError(
            status_code=400, message="The service rejected the whole transactional batch without running any operation."
            " Check the call's options; a malformed session_token can cause this."
        )
        error.headers = headers
        raise error
    cause = None
    failed = False
    for index, row in enumerate(results):
        status = row["statusCode"]
        if type(status) is not int or not 200 <= status < 600:  # pylint: disable=unidiomatic-typecheck
            raise RuntimeError(f"Transactional batch response has an invalid statusCode at index {index}.")
        if status >= 400:
            failed = True
            if status != 424:
                cause = index, status
    if cause is not None:
        index, status = cause
        raise CosmosBatchOperationError(
            index, headers=headers, status_code=status, operation_responses=results,
            message=f"There was an error in the transactional batch on index {index}. "
                    f"Error message: {_Constants.ERROR_TRANSLATIONS.get(status)}",
        )
    if failed:
        raise RuntimeError("Every failed operation returned 424 (failed dependency); the failing operation is unknown.")
