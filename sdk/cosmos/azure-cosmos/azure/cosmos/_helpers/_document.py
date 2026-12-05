# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Prepare an item id and serialize its document before request execution."""

from __future__ import annotations
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Dict, Optional
from ._resource_validation import validate_resource
from ._wire_encoding import normalize_utf16_surrogates, serialize_body_to_bytes


def ensure_item_id(body: Dict[str, Any], *, generate: bool = True) -> Optional[str]:
    """Return the document id, minting a UUID4 in-place if needed.

    - Truthy existing id: returned unchanged, ``body`` is not mutated.
    - Missing/falsy id with ``generate=True``: mint a UUID4, write it
      into ``body["id"]``, return the same value.
    - Missing/falsy id with ``generate=False``: return ``None``,
      ``body`` is not mutated.

    :param body: The Cosmos document. Mutated in place only when an id
        is minted. The caller is responsible for copying first if the
        original dict must be preserved.
    :type body: Dict[str, Any]
    :keyword generate: When ``True`` (default), mint a UUID4 for a missing
        id. When ``False``, leave ``body`` alone and return ``None`` only if
        no truthy id already exists.
    :type generate: bool
    :returns: The id the body now carries, or ``None`` if id was missing
        and ``generate=False``.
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
    validate_resource(prepared)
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
    :rtype: ~azure.cosmos._helpers._document.SerializedDocument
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
