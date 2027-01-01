# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Build Test Proxy sanitizer ``condition`` values from operation keys.

Example:
    add_general_regex_sanitizer(regex=..., value=..., condition=uri_condition("beta.models.pending_upload"))

A condition limits a sanitizer to recorded entries whose request URI matches. The proxy cannot tell
HTTP methods apart, so operations that share a URI (for example `get` and `delete`) share a condition.
Only scope a sanitizer when the value it removes cannot appear in the traffic of any other operation.
"""

from typing import Dict

from operation_uri_conditions import OPERATION_URI_CONDITIONS
from operation_uri_conditions_patch import PATCH_URI_CONDITIONS

_overlap = OPERATION_URI_CONDITIONS.keys() & PATCH_URI_CONDITIONS.keys()
if _overlap:
    raise ValueError(f"operation_uri_conditions_patch.py redefines generated keys: {sorted(_overlap)}")

URI_CONDITIONS = {**OPERATION_URI_CONDITIONS, **PATCH_URI_CONDITIONS}


def uri_condition(*keys: str) -> Dict[str, str]:
    """Return a sanitizer condition that matches the request URIs of any of the given keys.

    :param keys: Keys from operation_uri_conditions.py (for example "beta.models.pending_upload")
        or operation_uri_conditions_patch.py (for example "arm" or "all").
    :type keys: str
    :return: A condition for the `condition` argument of the devtools_testutils sanitizer functions.
    :rtype: dict[str, str]
    :raises KeyError: If a key is unknown.
    :raises ValueError: If no keys are given.
    """
    if not keys:
        raise ValueError("uri_condition requires at least one key")
    unknown = [key for key in keys if key not in URI_CONDITIONS]
    if unknown:
        raise KeyError(f"Unknown sanitizer condition key(s): {unknown}")
    regexes = list(dict.fromkeys(URI_CONDITIONS[key]["uriRegex"] for key in keys))
    if len(regexes) == 1:
        return {"uriRegex": regexes[0]}
    return {"uriRegex": "|".join(f"(?:{regex})" for regex in regexes)}
