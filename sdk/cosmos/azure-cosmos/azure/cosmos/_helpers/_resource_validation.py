# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Check resource IDs for forbidden characters and endings."""
from __future__ import annotations

import re
from typing import Any, Mapping, Optional

_VALID_COSMOS_RESOURCE = re.compile(r"^[^/\\#?\t\r\n]*$")


def validate_resource(resource: Mapping[str, Any]) -> None:
    """Check the resource's id, if it has a nonempty one.

    A missing or empty id is not checked and is not added.

    :param Mapping[str, Any] resource: The resource properties.
    :return: None.
    :rtype: None
    :raises ValueError: The id contains ``/``, ``\\``, ``#``, ``?``, a tab, a carriage
        return or a newline, or it ends with a space or newline.
    :raises TypeError: A nonempty id is not a string.
    """
    id_: Optional[str] = resource.get("id")
    if id_:
        try:
            if _VALID_COSMOS_RESOURCE.match(id_) is None:
                raise ValueError("Id contains illegal chars.")
            if id_[-1] in [" ", "\n"]:
                raise ValueError("Id ends with a space or newline.")
        except TypeError as exc:
            raise TypeError("Id type must be a string.") from exc
