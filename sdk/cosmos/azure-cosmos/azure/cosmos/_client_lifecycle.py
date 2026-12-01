# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Set up connections before use and release resources when initialization fails."""
import logging
from functools import wraps
from typing import Any, Awaitable, Callable, TypeVar
from typing_extensions import Concatenate, ParamSpec

_LOGGER = logging.getLogger(__name__)
_P = ParamSpec("_P")
_T = TypeVar("_T")


def initialize_legacy_connection(
    operation: Callable[Concatenate[Any, _P], _T],
) -> Callable[Concatenate[Any, _P], _T]:
    """Set up the account before running the connection method.

    :param operation: Connection method that needs the account setup.
    :type operation: typing.Callable
    :return: Wrapped method that runs setup before forwarding its arguments.
    :rtype: typing.Callable
    """
    @wraps(operation)
    def invoke(self: Any, /, *args: _P.args, **kwargs: _P.kwargs) -> _T:
        self._setup()  # pylint: disable=protected-access
        return operation(self, *args, **kwargs)
    return invoke


def initialize_async_legacy_connection(
    operation: Callable[Concatenate[Any, _P], Awaitable[_T]],
) -> Callable[Concatenate[Any, _P], Awaitable[_T]]:
    """Await account setup before running the connection method.

    :param operation: Async connection method that needs the account setup.
    :type operation: typing.Callable
    :return: Wrapped async method that awaits setup before forwarding its arguments.
    :rtype: typing.Callable
    """
    @wraps(operation)
    async def invoke(self: Any, /, *args: _P.args, **kwargs: _P.kwargs) -> _T:
        await self._setup()  # pylint: disable=protected-access
        return await operation(self, *args, **kwargs)
    return invoke


def _cleanup(action: Callable[[], Any]) -> None:
    """Run one cleanup action, logging an Exception rather than raising it.

    :param action: Resource-release callback invoked after a startup failure.
    :type action: typing.Callable
    """
    try:
        action()
    # Cleanup must not replace the original startup exception.
    except Exception:  # pylint: disable=broad-exception-caught
        _LOGGER.warning("Failed to release resources after client startup failure", exc_info=True)


def unwind_client_construction(
    constructor: Callable[Concatenate[Any, _P], None],
) -> Callable[Concatenate[Any, _P], None]:
    """Release client resources after a startup failure without closing the caller's credential.

    Cleanup errors are logged so the caller receives the original startup error.

    :param constructor: Client initializer to wrap.
    :type constructor: typing.Callable
    :return: Initializer that cleans up before re-raising startup errors.
    :rtype: typing.Callable
    """
    @wraps(constructor)
    def initialize(self: Any, /, *args: _P.args, **kwargs: _P.kwargs) -> None:
        try:
            constructor(self, *args, **kwargs)
        except BaseException:
            adapter = vars(self).get("_adapter")
            abort = getattr(adapter, "abort_construction", None)
            if callable(abort):
                _cleanup(abort)
            raise
    return initialize


def unwind_connection_construction(
    constructor: Callable[Concatenate[Any, _P], None],
) -> Callable[Concatenate[Any, _P], None]:
    """Release resources the connection acquired before its constructor failed.

    :param constructor: Connection initializer whose partially created resources may need cleanup.
    :type constructor: typing.Callable
    :return: Initializer that releases stored resources before re-raising startup errors.
    :rtype: typing.Callable
    """
    @wraps(constructor)
    def initialize(self: Any, /, *args: _P.args, **kwargs: _P.kwargs) -> None:
        try:
            constructor(self, *args, **kwargs)
        except BaseException:
            for name, method in (("_routing_map_provider", "release"), ("pipeline_client", "close")):
                resource = vars(self).get(name)
                if resource is not None:
                    _cleanup(getattr(resource, method))
            raise
    return initialize
