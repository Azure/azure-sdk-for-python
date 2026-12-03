# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Build single-item requests from serialized bodies, partition keys and request options."""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Dict, Mapping, Optional

from .._backend.contracts import PreparedRequest
from .._backend.operations import (
    OP_CREATE_ITEM, OP_DELETE_ITEM, OP_DELETE_PARTITION, OP_PATCH_ITEM, OP_READ_ITEM,
    OP_REPLACE_ITEM, OP_UPSERT_ITEM,
)
from .._backend.partition_key_input import BindingPartitionKey
from .._backend.request_settings import RequestSettings
from ._request_settings import (
    stamp_container_rid,
    apply_no_response_on_write_default,
    build_request_headers_and_settings,
)
from ._document import SerializedDocument
from ._partition_key import normalize_partition_key


def _build_item_headers_and_settings(
    request_options: Mapping[str, Any],
    container_rid: Optional[str],
    no_response_on_write_default: bool = False,
) -> tuple[Dict[str, str], RequestSettings]:
    """Turn request options into request headers and request settings.

    :param Mapping[str, Any] request_options: Request options; copied, not changed.
    :param str or None container_rid: Container resource ID to use instead of any caller-supplied ID.
        None preserves the request options.
    :param bool no_response_on_write_default: Client default for leaving the body out of write responses.
    :return: The request headers and the request settings.
    :rtype: tuple[dict[str, str], ~azure.cosmos._backend.request_settings.RequestSettings]
    """
    options = dict(request_options)
    apply_no_response_on_write_default(options, no_response_on_write_default)
    if container_rid is not None:
        stamp_container_rid(options, container_rid)
    headers, settings = build_request_headers_and_settings(options)
    if container_rid is not None:
        # The container resource ID (rid) given here wins over one in the caller's headers.
        headers.pop("x-ms-cosmos-intended-collection-rid", None)
        settings = replace(settings, resource=replace(settings.resource, container_rid=container_rid))
    return headers, settings


def build_create_item_request(
    *,
    container_link: str,
    document: SerializedDocument,
    partition_key_value: Any,
    container_rid: Optional[str],
    request_options: Mapping[str, Any],
    indexing_directive: Optional[Any] = None,
    no_response_on_write_default: bool = False,
    extract_partition_key: bool = False,
) -> PreparedRequest:
    """Build a create request with an explicit partition key, or one read from the document.

    :keyword str container_link: Parent container resource link.
    :keyword SerializedDocument document: Serialized document and its resolved ID.
    :keyword Any partition_key_value: Public key to normalize when extraction is disabled.
    :keyword str or None container_rid: Container resource ID (rid) that replaces one in the caller's headers, or None.
    :keyword Mapping[str, Any] request_options: Internal options copied before header and settings translation.
    :keyword Any indexing_directive: Optional indexing directive overriding the request options.
    :keyword bool no_response_on_write_default: Client default for suppressing write response bodies.
    :keyword bool extract_partition_key: Whether the SDK reads the partition key from the document.
    :return: The prepared creation request.
    :rtype: ~azure.cosmos._backend.contracts.PreparedRequest
    """
    options = dict(request_options)
    if indexing_directive is not None:
        options["indexingDirective"] = indexing_directive
    return _build_write_prepared(
        op=OP_CREATE_ITEM,
        container_link=container_link,
        body_bytes=document.body_bytes,
        item_id=document.body_id,
        partition_key_value=partition_key_value,
        container_rid=container_rid,
        request_options=options,
        no_response_on_write_default=no_response_on_write_default,
        extract_partition_key=extract_partition_key,
    )


def build_partition_delete_request(
    *, container_link: str, partition_key_value: Any, container_rid: Optional[str],
    request_options: Mapping[str, Any],
) -> PreparedRequest:
    headers, settings = _build_item_headers_and_settings(request_options, container_rid)
    return PreparedRequest(
        op=OP_DELETE_PARTITION, container_link=container_link, body_bytes=b"",
        partition_key=normalize_partition_key(partition_key_value), headers=headers, settings=settings,
    )


def build_delete_item_request(
    *,
    container_link: str,
    item_id: Optional[str],
    partition_key_value: Any,
    container_rid: Optional[str],
    request_options: Mapping[str, Any],
    item_self_link: Optional[str] = None,
) -> PreparedRequest:
    """Preserve a returned resource address; otherwise delete by the explicit ID.

    :keyword str container_link: Parent container resource link.
    :keyword str or None item_id: Explicit target ID when no resource address is supplied.
    :keyword Any partition_key_value: Public key to normalize for the request.
    :keyword str or None container_rid: Container resource ID (rid) that replaces one in the caller's headers, or None.
    :keyword Mapping[str, Any] request_options: Internal options to translate into headers and settings.
    :keyword str or None item_self_link: Returned item resource address retained for routing.
    :return: The prepared deletion request.
    :rtype: ~azure.cosmos._backend.contracts.PreparedRequest
    """
    return _build_target_request(
        OP_DELETE_ITEM,
        container_link=container_link,
        item_id=item_id,
        partition_key_value=partition_key_value,
        container_rid=container_rid,
        request_options=request_options,
        item_self_link=item_self_link,
    )


def build_read_item_request(
    *,
    container_link: str,
    item_id: Optional[str],
    partition_key_value: Any,
    container_rid: Optional[str],
    request_options: Mapping[str, Any],
    item_self_link: Optional[str] = None,
) -> PreparedRequest:
    """Build a read, preserving resource addressing, conditions and cache staleness.

    :keyword str container_link: Parent container resource link.
    :keyword str or None item_id: Explicit target ID when no resource address is supplied.
    :keyword Any partition_key_value: Public key to normalize for the request.
    :keyword str or None container_rid: Container resource ID (rid) that replaces one in the caller's headers, or None.
    :keyword Mapping[str, Any] request_options: Internal options to translate into headers and settings.
    :keyword str or None item_self_link: Returned item resource address retained for routing.
    :return: The prepared read request.
    :rtype: ~azure.cosmos._backend.contracts.PreparedRequest
    """
    return _build_target_request(
        OP_READ_ITEM,
        container_link=container_link,
        item_id=item_id,
        partition_key_value=partition_key_value,
        container_rid=container_rid,
        request_options=request_options,
        item_self_link=item_self_link,
    )


def _build_target_request(
    op: str,
    *,
    container_link: str,
    item_id: Optional[str],
    partition_key_value: Any,
    container_rid: Optional[str],
    request_options: Mapping[str, Any],
    item_self_link: Optional[str],
) -> PreparedRequest:
    """Build a request with no body that targets one item (read or delete).

    :param str op: Backend operation identifier.
    :keyword str container_link: Parent container resource link.
    :keyword str or None item_id: Explicit target ID when no resource address is supplied.
    :keyword Any partition_key_value: Public key to normalize for the request.
    :keyword str or None container_rid: Container resource ID (rid) that replaces one in the caller's headers, or None.
    :keyword Mapping[str, Any] request_options: Internal options to translate into headers and settings.
    :keyword str or None item_self_link: Returned item resource address retained for routing.
    :return: The prepared request.
    :rtype: ~azure.cosmos._backend.contracts.PreparedRequest
    """
    headers, settings = _build_item_headers_and_settings(request_options, container_rid)
    return PreparedRequest(
        op=op,
        container_link=container_link,
        body_bytes=b"",
        partition_key=normalize_partition_key(partition_key_value),
        headers=headers,
        settings=settings,
        item_id=item_id,
        item_self_link=item_self_link,
    )


def _build_write_prepared(
    *,
    op: str,
    container_link: str,
    body_bytes: bytes,
    partition_key_value: Any,
    container_rid: Optional[str],
    request_options: Mapping[str, Any],
    item_id: Optional[str] = None,
    no_response_on_write_default: bool = False,
    extract_partition_key: bool = False,
) -> PreparedRequest:
    """Package a write without inspecting or serializing its body bytes again.

    :keyword str op: Backend operation identifier.
    :keyword str container_link: Parent container resource link.
    :keyword bytes body_bytes: Already serialized request body.
    :keyword Any partition_key_value: Public key to normalize when extraction is disabled.
    :keyword str or None container_rid: Container resource ID (rid) that replaces one in the caller's headers, or None.
    :keyword Mapping[str, Any] request_options: Internal options to translate into headers and settings.
    :keyword str or None item_id: Target or document ID carried by the request.
    :keyword bool no_response_on_write_default: Client default for suppressing write response bodies.
    :keyword bool extract_partition_key: Whether the SDK reads the partition key from the body when the request runs.
    :return: The prepared write request.
    :rtype: ~azure.cosmos._backend.contracts.PreparedRequest
    """
    headers, settings = _build_item_headers_and_settings(
        request_options, container_rid, no_response_on_write_default
    )
    return PreparedRequest(
        op=op,
        container_link=container_link,
        body_bytes=body_bytes,
        partition_key=(
            BindingPartitionKey("extract") if extract_partition_key else normalize_partition_key(partition_key_value)
        ),
        headers=headers,
        settings=settings,
        item_id=item_id,
    )


def build_upsert_item_request(
    *,
    container_link: str,
    document: SerializedDocument,
    partition_key_value: Any,
    container_rid: Optional[str],
    request_options: Mapping[str, Any],
    no_response_on_write_default: bool = False,
    extract_partition_key: bool = False,
) -> PreparedRequest:
    """Build an upsert; the already-present body id identifies the target.

    :keyword str container_link: Parent container resource link.
    :keyword SerializedDocument document: Serialized document and its target ID.
    :keyword Any partition_key_value: Public key to normalize when extraction is disabled.
    :keyword str or None container_rid: Container resource ID (rid) that replaces one in the caller's headers, or None.
    :keyword Mapping[str, Any] request_options: Internal options to translate into headers and settings.
    :keyword bool no_response_on_write_default: Client default for suppressing write response bodies.
    :keyword bool extract_partition_key: Whether the SDK reads the partition key from the document.
    :return: The prepared upsert request.
    :rtype: ~azure.cosmos._backend.contracts.PreparedRequest
    """
    return _build_write_prepared(
        op=OP_UPSERT_ITEM, container_link=container_link,
        body_bytes=document.body_bytes, item_id=document.body_id,
        partition_key_value=partition_key_value, container_rid=container_rid,
        request_options=request_options,
        no_response_on_write_default=no_response_on_write_default,
        extract_partition_key=extract_partition_key,
    )


def build_replace_item_request(
    *,
    container_link: str,
    document: SerializedDocument,
    item_id: Optional[str],
    partition_key_value: Any,
    container_rid: Optional[str],
    request_options: Mapping[str, Any],
    no_response_on_write_default: bool = False,
    extract_partition_key: bool = False,
    item_self_link: Optional[str] = None,
) -> PreparedRequest:
    """Preserve a returned resource address; otherwise use the explicit target ID.

    :keyword str container_link: Parent container resource link.
    :keyword SerializedDocument document: Serialized replacement body.
    :keyword str or None item_id: Target ID when no item resource address is supplied.
    :keyword Any partition_key_value: Public key to normalize when extraction is disabled.
    :keyword str or None container_rid: Container resource ID (rid) that replaces one in the caller's headers, or None.
    :keyword Mapping[str, Any] request_options: Internal options to translate into headers and settings.
    :keyword bool no_response_on_write_default: Client default for suppressing write response bodies.
    :keyword bool extract_partition_key: Whether the SDK reads the partition key from the document.
    :keyword str or None item_self_link: Returned item resource address retained for routing.
    :return: The prepared replacement request.
    :rtype: ~azure.cosmos._backend.contracts.PreparedRequest
    """
    prepared = _build_write_prepared(
        op=OP_REPLACE_ITEM, container_link=container_link, body_bytes=document.body_bytes, item_id=item_id,
        partition_key_value=partition_key_value, container_rid=container_rid,
        request_options=request_options,
        no_response_on_write_default=no_response_on_write_default,
        extract_partition_key=extract_partition_key,
    )
    return replace(prepared, item_self_link=item_self_link)


def build_patch_item_request(
    *,
    container_link: str,
    item_id: Optional[str],
    body_bytes: bytes,
    partition_key_value: Any,
    container_rid: Optional[str],
    request_options: Mapping[str, Any],
    no_response_on_write_default: bool = False,
    item_self_link: Optional[str] = None,
) -> PreparedRequest:
    """Preserve the patch target's resource address and caller If-Match guard.

    :keyword str container_link: Parent container resource link.
    :keyword str or None item_id: Explicit target ID when no resource address is supplied.
    :keyword bytes body_bytes: Serialized patch operations and optional condition.
    :keyword Any partition_key_value: Public key to normalize for the request.
    :keyword str or None container_rid: Container resource ID (rid) that replaces one in the caller's headers, or None.
    :keyword Mapping[str, Any] request_options: Internal options to translate into headers and settings.
    :keyword bool no_response_on_write_default: Client default for suppressing write response bodies.
    :keyword str or None item_self_link: Returned item resource address retained for routing.
    :return: The prepared patch request.
    :rtype: ~azure.cosmos._backend.contracts.PreparedRequest
    """
    prepared = _build_write_prepared(
        op=OP_PATCH_ITEM,
        container_link=container_link,
        body_bytes=body_bytes,
        partition_key_value=partition_key_value,
        container_rid=container_rid,
        request_options=request_options,
        no_response_on_write_default=no_response_on_write_default,
        item_id=item_id,
    )
    return replace(prepared, item_self_link=item_self_link)
