# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Turn request bodies into bytes, and write request charges as header text."""

from __future__ import annotations
import json
from typing import Any, Union

# No spaces after "," and ":". Earlier versions of this SDK sent bodies in
# the same form.
_COMPACT_SEPARATORS = (",", ":")


def normalize_utf16_surrogates(value: str) -> str:
    """Join each pair of UTF-16 surrogates into one character.

    A surrogate without a partner is kept as it is.

    :param str value: Text that may contain surrogates.
    :return: The text with each surrogate pair joined into one character.
    :rtype: str
    """
    return value.encode("utf-16-le", "surrogatepass").decode(
        "utf-16-le", "surrogatepass"
    )


def encode_json_to_utf8(json_body: str) -> bytes:
    """Encode JSON text as UTF-8.

    A surrogate pair becomes one character. A surrogate without a partner is
    written as a ``\\uXXXX`` escape.

    :param str json_body: JSON text to encode.
    :return: The UTF-8 bytes.
    :rtype: bytes
    """
    try:
        return json_body.encode("utf-8")
    except UnicodeEncodeError:
        normalized = normalize_utf16_surrogates(json_body)
        return normalized.encode("utf-8", "backslashreplace")


def serialize_body_to_bytes(
    body: Any, *, ensure_ascii: bool = True, allow_nan: bool = True
) -> bytes:
    """Return the exact bytes to put in the request body.

    :param body: A dictionary, list, tuple, string, bytes, bytearray or None.
    :type body: Any
    :keyword bool ensure_ascii: Escape non-ASCII characters when serializing JSON.
    :keyword bool allow_nan: Allow NaN and infinity when serializing JSON.
    :returns: Bytes and bytearrays retain their contents. Strings and serialized
        JSON are encoded as UTF-8. None produces an empty body.
    :rtype: bytes
    :raises TypeError: when ``body`` is not one of the accepted shapes.
    """
    if body is None:
        return b""
    if isinstance(body, (bytes, bytearray)):
        return bytes(body)
    if isinstance(body, str):
        return body.encode("utf-8")
    if isinstance(body, (dict, list, tuple)):
        return encode_json_to_utf8(
            json.dumps(
                body,
                separators=_COMPACT_SEPARATORS,
                ensure_ascii=ensure_ascii,
                allow_nan=allow_nan,
            )
        )
    raise TypeError(
        "Cannot serialize request body of type "
        f"{type(body).__name__!r}; expected dict, list, tuple, str, "
        f"bytes, bytearray, or None."
    )


SerializableBody = Union[None, bytes, bytearray, str, dict, list, tuple]


def format_ru_charge(charge: float) -> str:
    """Render a request charge as a response-header string (``str(float)``).

    :param charge: The request charge as a float.
    :type charge: float
    :returns: The header value, e.g. ``"1.0"``, ``"1.43"``.
    :rtype: str
    """
    return str(float(charge))
