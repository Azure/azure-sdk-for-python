# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Merge non-None item arguments into request keywords and validate hedging settings."""
from __future__ import annotations

from typing import Any, Dict

from .._availability_strategy_config import _validate_request_hedging_strategy
from .._constants import _Constants as Constants


def _merge_explicit_item_kwargs(kwargs: Dict[str, Any], **values: Any) -> None:
    """Copy each value that is not None into ``kwargs``, in the order given.

    ``availability_strategy`` is checked and converted before it is stored, so
    a bad value stops the copy at that point. ``retry_write`` is stored under
    its internal option name.

    :param kwargs: Working options updated in place.
    :type kwargs: Dict[str, Any]
    :return: None.
    :rtype: None
    """
    for name, value in values.items():
        if value is None:
            continue
        if name == "availability_strategy":
            value = _validate_request_hedging_strategy(value)
        key = Constants.Kwargs.RETRY_WRITE if name == "retry_write" else name
        kwargs[key] = value


def merge_create_item_explicit_kwargs(
    kwargs: Dict[str, Any],
    *,
    session_token: Any = None,
    initial_headers: Any = None,
    priority: Any = None,
    no_response: Any = None,
    retry_write: Any = None,
    throughput_bucket: Any = None,
    availability_strategy: Any = None,
    response_hook: Any = None,
) -> None:
    """Copy the explicit ``create_item`` keywords that are not None into ``kwargs``.

    The sync and async ``create_item`` methods both call this. They call the
    response hook themselves after the item is created, so they do not pass it
    here.

    :param dict[str, Any] kwargs: Working call keywords updated in place.
    :keyword Any session_token: Session token copied when not None.
    :keyword Any initial_headers: Caller header overrides copied when not None.
    :keyword Any priority: Request priority copied when not None.
    :keyword Any no_response: Write-response suppression option copied when not None.
    :keyword Any retry_write: Write retry override copied under its internal option name.
    :keyword Any throughput_bucket: Throughput bucket copied when not None.
    :keyword Any availability_strategy: Hedging strategy validated before copying.
    :keyword Any response_hook: Response callback copied when not None.
    :return: None.
    :rtype: None
    """
    _merge_explicit_item_kwargs(
        kwargs,
        session_token=session_token,
        initial_headers=initial_headers,
        priority=priority,
        no_response=no_response,
        retry_write=retry_write,
        throughput_bucket=throughput_bucket,
        availability_strategy=availability_strategy,
        response_hook=response_hook,
    )


def merge_delete_item_explicit_kwargs(
    kwargs: Dict[str, Any],
    *,
    session_token: Any = None,
    initial_headers: Any = None,
    etag: Any = None,
    match_condition: Any = None,
    priority: Any = None,
    retry_write: Any = None,
    throughput_bucket: Any = None,
    availability_strategy: Any = None,
    response_hook: Any = None,
) -> None:
    """Copy the explicit ``delete_item`` keywords that are not None into ``kwargs``.

    Unlike create, delete takes ``etag`` and ``match_condition``, and has no
    ``no_response`` because a delete returns no item.

    :param dict[str, Any] kwargs: Working call keywords updated in place.
    :keyword Any session_token: Session token copied when not None.
    :keyword Any initial_headers: Caller header overrides copied when not None.
    :keyword Any etag: ETag copied for conditional request preparation.
    :keyword Any match_condition: Match condition copied for conditional request preparation.
    :keyword Any priority: Request priority copied when not None.
    :keyword Any retry_write: Write retry override copied under its internal option name.
    :keyword Any throughput_bucket: Throughput bucket copied when not None.
    :keyword Any availability_strategy: Hedging strategy validated before copying.
    :keyword Any response_hook: Response callback copied when not None.
    :return: None.
    :rtype: None
    """
    _merge_explicit_item_kwargs(
        kwargs,
        session_token=session_token,
        initial_headers=initial_headers,
        etag=etag,
        match_condition=match_condition,
        priority=priority,
        retry_write=retry_write,
        throughput_bucket=throughput_bucket,
        availability_strategy=availability_strategy,
        response_hook=response_hook,
    )


def merge_read_item_explicit_kwargs(
    kwargs: Dict[str, Any],
    *,
    session_token: Any = None,
    initial_headers: Any = None,
    etag: Any = None,
    match_condition: Any = None,
    max_integrated_cache_staleness_in_ms: Any = None,
    priority: Any = None,
    throughput_bucket: Any = None,
    availability_strategy: Any = None,
    response_hook: Any = None,
) -> None:
    """Copy the explicit ``read_item`` keywords that are not None into ``kwargs``.

    The caller validates the cache-staleness bound before passing it here.

    :param dict[str, Any] kwargs: Working call keywords updated in place.
    :keyword Any session_token: Session token copied when not None.
    :keyword Any initial_headers: Caller header overrides copied when not None.
    :keyword Any etag: ETag copied for conditional request preparation.
    :keyword Any match_condition: Match condition copied for conditional request preparation.
    :keyword Any max_integrated_cache_staleness_in_ms: Cache-staleness bound copied when not None.
    :keyword Any priority: Request priority copied when not None.
    :keyword Any throughput_bucket: Throughput bucket copied when not None.
    :keyword Any availability_strategy: Hedging strategy validated before copying.
    :keyword Any response_hook: Response callback copied when not None.
    :return: None.
    :rtype: None
    """
    _merge_explicit_item_kwargs(
        kwargs,
        session_token=session_token,
        initial_headers=initial_headers,
        etag=etag,
        match_condition=match_condition,
        max_integrated_cache_staleness_in_ms=max_integrated_cache_staleness_in_ms,
        priority=priority,
        throughput_bucket=throughput_bucket,
        availability_strategy=availability_strategy,
        response_hook=response_hook,
    )


def merge_upsert_replace_item_kwargs(
    kwargs: Dict[str, Any],
    *,
    session_token: Any = None,
    initial_headers: Any = None,
    etag: Any = None,
    match_condition: Any = None,
    priority: Any = None,
    no_response: Any = None,
    retry_write: Any = None,
    throughput_bucket: Any = None,
    availability_strategy: Any = None,
    response_hook: Any = None,
) -> None:
    """Copy the explicit ``upsert_item`` or ``replace_item`` keywords that are not None into ``kwargs``.

    Both operations take ``no_response``, ``etag`` and ``match_condition``.
    Neither takes ``indexing_directive`` or ``enable_automatic_id_generation``.

    :param dict[str, Any] kwargs: Working call keywords updated in place.
    :keyword Any session_token: Session token copied when not None.
    :keyword Any initial_headers: Caller header overrides copied when not None.
    :keyword Any etag: ETag copied for conditional request preparation.
    :keyword Any match_condition: Match condition copied for conditional request preparation.
    :keyword Any priority: Request priority copied when not None.
    :keyword Any no_response: Write-response suppression option copied when not None.
    :keyword Any retry_write: Write retry override copied under its internal option name.
    :keyword Any throughput_bucket: Throughput bucket copied when not None.
    :keyword Any availability_strategy: Hedging strategy validated before copying.
    :keyword Any response_hook: Response callback copied when not None.
    :return: None.
    :rtype: None
    """
    _merge_explicit_item_kwargs(
        kwargs,
        session_token=session_token,
        initial_headers=initial_headers,
        etag=etag,
        match_condition=match_condition,
        priority=priority,
        no_response=no_response,
        retry_write=retry_write,
        throughput_bucket=throughput_bucket,
        availability_strategy=availability_strategy,
        response_hook=response_hook,
    )


def merge_patch_item_explicit_kwargs(
    kwargs: Dict[str, Any],
    *,
    session_token: Any = None,
    etag: Any = None,
    match_condition: Any = None,
    priority: Any = None,
    no_response: Any = None,
    retry_write: Any = None,
    throughput_bucket: Any = None,
    availability_strategy: Any = None,
    response_hook: Any = None,
) -> None:
    """Copy the explicit ``patch_item`` keywords that are not None into ``kwargs``.

    ``filter_predicate`` and ``patch_operations`` are not copied here; the
    patch helper receives them as separate arguments.

    :param dict[str, Any] kwargs: Working call keywords updated in place.
    :keyword Any session_token: Session token copied when not None.
    :keyword Any etag: ETag copied for conditional request preparation.
    :keyword Any match_condition: Match condition copied for conditional request preparation.
    :keyword Any priority: Request priority copied when not None.
    :keyword Any no_response: Write-response suppression option copied when not None.
    :keyword Any retry_write: Write retry override copied under its internal option name.
    :keyword Any throughput_bucket: Throughput bucket copied when not None.
    :keyword Any availability_strategy: Hedging strategy validated before copying.
    :keyword Any response_hook: Response callback copied when not None.
    :return: None.
    :rtype: None
    """
    _merge_explicit_item_kwargs(
        kwargs,
        session_token=session_token,
        etag=etag,
        match_condition=match_condition,
        priority=priority,
        no_response=no_response,
        retry_write=retry_write,
        throughput_bucket=throughput_bucket,
        availability_strategy=availability_strategy,
        response_hook=response_hook,
    )
