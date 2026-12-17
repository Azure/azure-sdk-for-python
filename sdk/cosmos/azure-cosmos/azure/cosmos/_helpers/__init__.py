# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
import sys


def _caller_stacklevel() -> int:
    frame, level = sys._getframe(1), 1  # pylint: disable=protected-access
    while frame.f_back is not None:
        module = frame.f_globals.get("__name__", "")
        if module != "contextlib" and not module.startswith(("azure.cosmos.", "azure.core.")):
            break
        frame, level = frame.f_back, level + 1
    return level
