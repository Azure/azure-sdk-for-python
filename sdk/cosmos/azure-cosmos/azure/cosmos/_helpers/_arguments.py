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
