# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Run single-item operations asynchronously.

A patch deadline covers the request and response handling. Cancellation
cannot interrupt a running synchronous hook or undo a completed write.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any, Dict, Optional

from ..._helpers._client_context import ClientOperationDefaults, ClientLastResponseHeaders
from ..._helpers._item_operations import (
    normalize_item_arguments, validate_item_options,
    build_item_request, finish_item_response,
)
from ..._operation_deadline import run_with_deadline
from ...partition_key import PartitionKeyType
from .._backend.cosmos_adapter import AsyncCosmosAdapter


class AsyncItemHelper:
    """Runs one awaited item operation, from caller arguments to result.

    Holds the same things as ItemHelper: the client's adapter, the client-wide
    defaults, and an optional place to record the headers of the most recent
    response.
    """

    def __init__(
        self, adapter: AsyncCosmosAdapter, defaults: Optional[ClientOperationDefaults] = None,
        response_state: Optional[ClientLastResponseHeaders] = None,
    ) -> None:
        if defaults is not None and not isinstance(defaults, ClientOperationDefaults):
            raise TypeError("defaults must be ClientOperationDefaults, not a client connection")
        if response_state is not None and not isinstance(response_state, ClientLastResponseHeaders):
            raise TypeError("response_state must be ClientLastResponseHeaders")
        self._adapter = adapter
        self._defaults = defaults if defaults is not None else ClientOperationDefaults()
        self._response_state = response_state

    async def _run(
        self, op: str, arguments: Dict[str, Any], *, deadline: Optional[float] = None,
        resolve_key: Optional[Callable[[PartitionKeyType, Dict[str, Any]], Awaitable[PartitionKeyType]]] = None,
    ) -> Any:
        """Build a prepared request, await execution, and process the backend response.

        finish_item_response turns the response into the result, the same way
        as for sync calls. For patch, run_with_deadline wraps the send and
        finish_item_response together. Without a deadline, that work is
        awaited directly rather than placed in a separate task.

        :param str op: Single-item operation identifier.
        :param dict[str, Any] arguments: Target, body, and caller request options to normalize.
        :keyword float or None deadline: Monotonic deadline passed through preparation and execution.
        :keyword resolve_key: Optional coroutine function that receives the partition key and the
            request options and returns the partition key to send.
        :paramtype resolve_key: callable or None
        :return: Parsed item properties, or None for deletion.
        :rtype: ~azure.cosmos.CosmosDict or None
        """
        args, options = normalize_item_arguments(
            op, arguments, compact_utf8=self._defaults.enable_compact_utf8_item_writes,
            deadline=deadline,
        )
        validate_item_options(args, options, operation=op)
        if resolve_key is not None:
            options["partitionKey"] = await resolve_key(
                options["partitionKey"], dict(options, _item_operation_deadline=args["deadline"])
            )
        self._defaults.apply_to_options(options)
        prepared = build_item_request(op, args, options, self._defaults)
        response_hook = args["kwargs"].get("response_hook")
        if op == "patch_item":
            # With a deadline, time the send and the response handling together.
            # The timer cannot interrupt synchronous parsing or the hook.
            async def execute_patch() -> Any:
                response = await self._adapter.execute(prepared, deadline=args["deadline"])
                return finish_item_response(op, response, self._response_state, response_hook, args["deadline"])

            return await run_with_deadline(execute_patch, args["deadline"])
        response = await self._adapter.execute(prepared, deadline=args["deadline"])
        return finish_item_response(op, response, self._response_state, response_hook, args["deadline"])

    async def create_item(self, *, deadline: Optional[float], **kwargs: Any) -> Any:
        """Create an item, failing if that id and partition key already exist.

        The time limit arrives as its own argument because the public method
        started the clock before calling in.

        ``kwargs`` contains the container link, document body, and creation options to normalize.

        :keyword float or None deadline: Monotonic creation deadline established by the public method.
        :return: Created item properties with response headers.
        :rtype: ~azure.cosmos.CosmosDict
        """
        return await self._run("create_item", kwargs, deadline=deadline)

    async def read_item(self, **kwargs: Any) -> Any:
        """Read one item by its id and partition key.

        ``kwargs`` contains the container link, item target, partition key, and read options.

        :return: Item properties with response headers.
        :rtype: ~azure.cosmos.CosmosDict
        """
        return await self._run("read_item", kwargs)

    async def delete_all_items_by_partition_key(
        self, resolve_key: Callable[[PartitionKeyType, Dict[str, Any]], Awaitable[PartitionKeyType]], /, **kwargs: Any
    ) -> None:
        await self._run("delete_all_items_by_partition_key", kwargs, resolve_key=resolve_key)

    async def delete_item(self, **kwargs: Any) -> Any:
        """Delete an item; parse its backend response for headers and return None.

        ``kwargs`` contains the container link, item target, partition key, and deletion options.

        :return: None.
        :rtype: None
        """
        return await self._run("delete_item", kwargs)

    async def upsert_item(self, **kwargs: Any) -> Any:
        """Create an item, or replace the item with the same id and partition key.

        ``kwargs`` contains the container link, document body, and upsert options.

        :return: Upserted item properties with response headers.
        :rtype: ~azure.cosmos.CosmosDict
        """
        return await self._run("upsert_item", kwargs)

    async def replace_item(self, **kwargs: Any) -> Any:
        """Replace the item with this id and partition key, failing if it is absent.

        ``kwargs`` contains the container link, item target, replacement body, and request options.

        :return: Replaced item properties with response headers.
        :rtype: ~azure.cosmos.CosmosDict
        """
        return await self._run("replace_item", kwargs)

    async def patch_item(self, **kwargs: Any) -> Any:
        """Apply a list of changes to one item.

        This helper also completes the patch result. A supplied deadline uses
        the cancellation handling described by _run.

        ``kwargs`` contains the container link, item target, patch operations, and request options.

        :return: Patched item properties with response headers.
        :rtype: ~azure.cosmos.CosmosDict
        """
        return await self._run("patch_item", kwargs)
