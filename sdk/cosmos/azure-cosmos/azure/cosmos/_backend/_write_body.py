# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Serialize single-item write bodies without changing caller data."""

from __future__ import annotations
import json
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Dict, Optional

from .._base import _validate_resource

# Write item bodies without spaces after "," and ":".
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


def ensure_item_id(body: Dict[str, Any], *, generate: bool = True) -> Optional[str]:
    """Return the item id, creating a random one if needed.

    - If the item already has a non-empty id, return it and leave ``body`` unchanged.
    - If the id is missing or empty and ``generate=True``, create a random
      UUID, store it in ``body["id"]`` and return it.
    - If the id is missing or empty and ``generate=False``, return ``None``
      and leave ``body`` unchanged.

    :param body: The item. It is changed only when a new id is created.
        Copy it first if the caller's dict must stay unchanged.
    :type body: Dict[str, Any]
    :keyword generate: When ``True`` (the default), create an id if the item
        has none. When ``False``, never change ``body``.
    :type generate: bool
    :returns: The item's id, or ``None`` if it has none and ``generate=False``.
    :rtype: Optional[str]
    """
    existing = body.get("id")
    if existing:
        return existing

    if not generate:
        return None

    new_id = str(uuid.uuid4())
    body["id"] = new_id
    return new_id


def require_item_body(body: Any, operation: str) -> None:
    """Check that a write was given a body of a type it accepts.

    Every write accepts a mapping. ``replace_item`` also accepts a JSON object
    that is already encoded as ``str``, ``bytes`` or ``bytearray``; whether that
    text holds a JSON object is checked later, when it is parsed.

    :param Any body: The body the caller passed.
    :param str operation: One of create_item, upsert_item, or replace_item.
    :return: None.
    :rtype: None
    :raises TypeError: The body has a type the operation does not accept.
    """
    if isinstance(body, Mapping):
        return
    if operation == "replace_item":
        if isinstance(body, (str, bytes, bytearray)):
            return
        raise TypeError(
            "replace_item body must be a mapping, or a JSON object encoded as str, bytes or bytearray."
        )
    raise TypeError(f"{operation} body must be a mapping.")


@dataclass(frozen=True)
class SerializedDocument:
    """The serialized document and its body ID.

    A replace request can specify a target ID separately from the body ID.
    """

    body_id: Optional[str]
    body_bytes: bytes


def build_create_document(body: Any, *, generate_id: bool) -> dict[str, Any]:
    """Resolve the ID in a shallow top-level copy without changing caller data.

    :param Any body: Document mapping to validate and copy.
    :keyword bool generate_id: Whether to generate a UUID for a missing or falsy ID.
    :return: A shallow document copy with a valid nonempty string ID.
    :rtype: dict[str, Any]
    """
    require_item_body(body, "create_item")
    prepared = dict(body)
    _validate_resource(prepared)
    item_id = ensure_item_id(prepared, generate=generate_id)
    if not isinstance(item_id, str):
        if prepared.get("id") is not None and not isinstance(prepared["id"], str):
            raise TypeError("Item id must be a string.")
        raise ValueError(
            "Item body requires a non-empty 'id' or enable_automatic_id_generation=True."
        )
    if not item_id:
        raise ValueError("Item id must not be empty.")
    return prepared


def serialize_document(
    body: Any, *, operation: str, compact_utf8: bool = False
) -> SerializedDocument:
    """Encode a normalized document without generating an ID or changing input.

    :param Any body: Document to encode, or a pre-encoded replacement body.
    :keyword str operation: One of create_item, upsert_item, or replace_item.
    :keyword bool compact_utf8: Whether to emit non-ASCII characters directly as UTF-8.
    :return: Serialized body bytes and the normalized body ID, when present.
    :rtype: ~azure.cosmos._backend._write_body.SerializedDocument
    """
    if operation not in ("create_item", "upsert_item", "replace_item"):
        raise ValueError(f"Cannot serialize a document for {operation!r}.")
    encoded = serialize_body_to_bytes(
        body, ensure_ascii=not compact_utf8, allow_nan=operation != "create_item"
    )
    # replace_item also accepts a body that is already encoded (str or bytes).
    # It has no id to read; the target id is passed separately.
    if isinstance(body, dict):
        body_id = dict.get(body, "id")
    elif operation != "replace_item" or isinstance(body, Mapping):
        body_id = body.get("id")
    else:
        body_id = None
    if isinstance(body_id, str) and body_id:
        # Use a plain str, even if the caller passed a str subclass.
        body_id = str.__str__(body_id)
        if not body_id.isascii():
            # The service reads the id from the body and joins each surrogate pair
            # into one character, so join them here too. This keeps the request's
            # item id equal to the id in the body.
            body_id = normalize_utf16_surrogates(body_id)
    else:
        body_id = None
    return SerializedDocument(body_id=body_id, body_bytes=encoded)


def build_patch_operations_payload(
    patch_operations: Any, *, filter_predicate: Optional[str] = None
) -> dict[str, Any]:
    """Build the patch request body: ``{"operations": [...]}`` plus an optional ``"condition"``.

    The service names the increment operation ``"incr"``. An operation given
    as ``"increment"`` is sent as ``"incr"``. The caller's operation
    dictionaries are not changed.

    :param list[dict] patch_operations: A non-empty list of patch operation dictionaries.
    :keyword str or None filter_predicate: SQL condition the item must match for the patch to run.
    :return: The patch body.
    :rtype: dict[str, Any]
    """
    if not isinstance(patch_operations, list):
        raise TypeError("patch_operations must be a list of operation dictionaries.")
    if not patch_operations:
        raise ValueError("patch_operations must not be empty.")
    translated = []
    for operation in patch_operations:
        if not isinstance(operation, dict):
            raise TypeError("Each patch operation must be a dictionary.")
        if operation.get("op") == "increment":
            operation = {**operation, "op": "incr"}
        translated.append(operation)
    payload: dict[str, Any] = {"operations": translated}
    if filter_predicate is not None:
        if not isinstance(filter_predicate, str):
            raise TypeError("patch_item filter_predicate must be a string.")
        payload["condition"] = filter_predicate
    return payload
