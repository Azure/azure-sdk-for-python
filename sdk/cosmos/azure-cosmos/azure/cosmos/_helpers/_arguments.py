# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

from enum import Enum
from typing import Any


class Unset(Enum):
    """An omitted argument where None is itself a meaningful value."""

    UNSET = 0


UNSET = Unset.UNSET


def call_options(**options: Any) -> dict[str, Any]:
    return {name: value for name, value in options.items() if value is not None}


def validate_seconds(value: float, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (float, int)):
        raise TypeError(f"{name} must be a number of seconds.")
    # A large integer below the limit can round up to it when sent as seconds.
    if not 0 <= value < 2**64 or float(value) >= 2**64:
        raise ValueError(f"{name} must be finite, not negative and less than 2**64.")
