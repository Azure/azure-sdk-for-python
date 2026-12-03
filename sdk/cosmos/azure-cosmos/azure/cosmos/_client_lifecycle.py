# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Release adapter resources when client initialization fails."""
import logging
from functools import wraps
from typing import Any, Callable
from typing_extensions import Concatenate, ParamSpec

_LOGGER = logging.getLogger(__name__)
_P = ParamSpec("_P")


def unwind_client_construction(
    constructor: Callable[Concatenate[Any, _P], None],
) -> Callable[Concatenate[Any, _P], None]:
    """Release client resources after a startup failure without closing the caller's credential.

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
            abort = getattr(vars(self).get("_adapter"), "abort_construction", None)
            if callable(abort):
                try:
                    abort()
                except Exception:  # pylint: disable=broad-exception-caught
                    _LOGGER.warning("Failed to release resources after client startup failure", exc_info=True)
            raise
    return initialize
