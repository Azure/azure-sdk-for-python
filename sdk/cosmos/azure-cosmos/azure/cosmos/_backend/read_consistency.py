# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Read consistency strategies shared by client and request settings."""

from typing import Optional

_STRATEGIES = ("Default", "Eventual", "Session", "LatestCommitted", "GlobalStrong")


def validate_read_consistency_strategy(value: object) -> Optional[str]:
    """Return the strategy name unchanged, or None when no override was requested.

    :param value: Strategy supplied by the caller.
    :type value: object
    :return: Validated case-sensitive strategy name or None.
    :rtype: str or None
    """
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError("read_consistency_strategy must be a string or None.")
    if value in _STRATEGIES:
        return value
    raise ValueError(f"read_consistency_strategy must be one of {', '.join(_STRATEGIES)}, or None.")
