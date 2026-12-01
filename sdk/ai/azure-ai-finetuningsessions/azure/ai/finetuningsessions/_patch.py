# pylint: disable=line-too-long,useless-suppression,too-many-lines
# coding=utf-8
# --------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.
# --------------------------------------------------------------------------
"""Convenience methods for fine-tuning session workflows.

``FineTuningSession`` provides training, sampling, checkpoint, and lifecycle
methods. Request-based operations submit work and poll the returned request
identifier until completion. Successful submission does not establish that
the requested work has completed.

The raw operation groups also support request-ID polling through their default
``begin_*`` methods. Convenience methods additionally provide session
heartbeats, chunking, result normalization, and service-specific error handling.
"""

from __future__ import annotations

import concurrent.futures as _futures
import json as _json
import logging as _logging
import math as _math
import os as _os
import random as _random
import re as _re
import threading as _threading
import time as _time
from typing import TYPE_CHECKING, Any, Callable, List, Literal, Optional, Union, cast
from urllib.request import parse_http_list as _parse_http_list

from azure.core.credentials import AzureKeyCredential, TokenCredential
from azure.core.exceptions import AzureError as _AzureError
from azure.core.exceptions import DecodeError as _DecodeError
from azure.core.exceptions import HttpResponseError as _HttpResponseError
from azure.core.exceptions import ServiceRequestError as _ServiceRequestError
from azure.core.exceptions import ServiceResponseError as _ServiceResponseError
from azure.core.rest import HttpRequest as _HttpRequest

from ._capabilities import (
    _CAPABILITIES_REQUEST_HEADER,
    _AdvertisedCapabilities,
    _completion_feed_negotiated,
)
from ._client import FineTuningSessionClient as FineTuningSessionClientGenerated
from ._client_options import _prepare_client_options
from ._completion_feed import _SyncCompletionObserver
from ._exceptions import (
    BatchTooLargeError,
    ContentionError,
    EngineDeadError,
    FineTuningSessionsError,
    MalformedDatumError,
    MalformedResponseError,
    NoCapacityError,
    OperationResultUnavailableError,
    RateLimitedError,
    RequestRetryableError,
    RequestValidationError,
    SubscriptionNotAuthorizedError,
    TextOnlyTrainingChunkError,
    TrainingEngineError,
    _classify_http_error,
    _classify_poll_failure,
)
from ._experimental import _check_experimental_request, _resolve_experimental_settings
from ._logging_setup import install_default_logging as _install_default_logging
from ._text_only import (
    _is_protected_mutation,
    _operation_result,
    _text_sample_body,
    _text_training_body,
    _text_training_response,
)
from ._utils.model_base import SdkJSONEncoder as _SdkJSONEncoder
from .models import (
    AdamParams,
    CreateSessionRequest,
    Datum,
    ForwardBackwardInput,
    ForwardBackwardOperationResult,
    ForwardBackwardRequest,
    FoundryFeaturesOptInKeys,
    FromCheckpoint,
    LoRAConfig,
    LossFn,
    LossFnConfig,
    ModelInput,
    ModelInputChunk,
    OperationResult,
    OptimStepRequest,
    SampleRequest,
    SamplingParams,
    SaveCheckpointRequest,
    SaveSamplerWeightsRequest,
    TensorData,
    TextOnlySampleInput,
    TextOnlyTrainingInput,
    TrainingType,
)

_RequestRetryableError = RequestRetryableError

if TYPE_CHECKING:
    from azure.core.rest import AsyncHttpResponse, HttpResponse

# Preserve the reference initializer's setup before import-time SDK warnings.
# This installs no handler and is idempotent.
_install_default_logging()

# ── Wire-format → OperationResult discriminator map ────────────────────────────
# Maps the last path segment of an action URL to the SDK's "type" value.
# Forward and forward_backward share the same output shape. Forward-only
# responses omit the aggregate training loss.
_LOOM_SUBPATH_TO_OP_TYPE: dict[str, str] = {
    "forward_backward": "forward_backward",
    "forward": "forward_backward",
    "optim_step": "optim_step",
    "checkpoint": "save_checkpoint",
    "checkpoint_sample": "save_sampler_weights",
    "sample": "sample",
}


# ---------------------------------------------------------------------------
# Chunked forward_backward helpers
# ---------------------------------------------------------------------------

#: Maximum number of datums in a single forward_backward HTTP request.
_MAX_CHUNK_LEN = 1024

#: Default approximate maximum payload size (bytes) for a single request.
_DEFAULT_MAX_CHUNK_BYTES = 5_000_000

#: Set before importing the SDK to override the request-size estimator budget.
_MAX_CHUNK_BYTES_ENV = "AZURE_AI_FINETUNING_MAX_CHUNK_BYTES"


def _max_chunk_bytes_from_env() -> int:
    """Resolve a positive request-size estimator budget without changing service limits.

    Unset, non-integer, or non-positive values retain the existing default.
    Invalid values produce a warning. This runs before the module-level logger
    is initialized, so it obtains its own logger.

    :return: Maximum estimated bytes in a request chunk.
    :rtype: int
    """
    raw = _os.environ.get(_MAX_CHUNK_BYTES_ENV)
    if raw is None:
        return _DEFAULT_MAX_CHUNK_BYTES
    log = _logging.getLogger(__name__)
    try:
        value = int(raw)
    except ValueError:
        log.warning(
            "Invalid %s=%r; must be a positive integer, using default %d",
            _MAX_CHUNK_BYTES_ENV,
            raw,
            _DEFAULT_MAX_CHUNK_BYTES,
        )
        return _DEFAULT_MAX_CHUNK_BYTES
    if value <= 0:
        log.warning(
            "Invalid %s=%r; must be a positive integer, using default %d",
            _MAX_CHUNK_BYTES_ENV,
            raw,
            _DEFAULT_MAX_CHUNK_BYTES,
        )
        return _DEFAULT_MAX_CHUNK_BYTES
    return value


#: Resolved once at import time; an unset override retains the existing default.
_MAX_CHUNK_BYTES = _max_chunk_bytes_from_env()

# Bound per-call synchronous fan-out independently of caller batch size.
_MAX_CONCURRENT_CHUNKS = 32

_TEXT_ONLY_CHUNK_ERRORS = (_AzureError, RuntimeError, ValueError, TimeoutError)


def _chunk_text_training_data(
    text_only_input: TextOnlyTrainingInput,
    batch: Optional[List[Datum]],
    loss_fn: Union[str, LossFn],
    loss_fn_config: Optional[LossFnConfig],
) -> List[dict]:
    """Validate the entire reference batch, then pack whole entries by wire size.

    :param text_only_input: Reference-based training input.
    :type text_only_input: ~azure.ai.finetuningsessions.models.TextOnlyTrainingInput
    :param batch: Legacy token batch, which must be omitted in reference mode.
    :type batch: list or None
    :param loss_fn: Legacy loss argument; reference loss belongs inside the input.
    :type loss_fn: str or ~azure.ai.finetuningsessions.models.LossFn
    :param loss_fn_config: Legacy loss configuration, which must be omitted.
    :type loss_fn_config: ~azure.ai.finetuningsessions.models.LossFnConfig or None
    :return: Validated whole-reference chunks within the existing request budgets.
    :rtype: list[dict]
    """
    data = _text_training_body(text_only_input, batch, loss_fn, loss_fn_config)["text_only_input"]
    empty_body = {"text_only_input": {**data, "samples": []}}
    overhead = len(_json.dumps(empty_body, cls=_SdkJSONEncoder, exclude_readonly=True).encode("utf-8"))
    chunks: List[dict] = []
    current: list[dict] = []
    current_bytes = overhead
    for sample in data["samples"]:
        size = len(_json.dumps(sample, cls=_SdkJSONEncoder, exclude_readonly=True).encode("utf-8"))
        separator = 2 if current else 0
        if current and (len(current) >= _MAX_CHUNK_LEN or current_bytes + separator + size > _MAX_CHUNK_BYTES):
            chunks.append({"text_only_input": {**data, "samples": current}})
            current = []
            current_bytes = overhead
            separator = 0
        current.append(sample)
        current_bytes += separator + size
    chunks.append({"text_only_input": {**data, "samples": current}})
    return chunks


def _combine_text_training_results(
    results: List[OperationResult],
    chunk_sizes: List[int],
) -> ForwardBackwardOperationResult:
    """Keep scalar output without inventing metric reduction rules.

    :param results: Completed training results in submission order.
    :type results: list[~azure.ai.finetuningsessions.models.OperationResult]
    :param chunk_sizes: Number of sample references in each corresponding chunk.
    :type chunk_sizes: list[int]
    :return: Scalar-only combined result with preserved metric labels.
    :rtype: ~azure.ai.finetuningsessions.models.ForwardBackwardOperationResult
    """
    typed: List[ForwardBackwardOperationResult] = []
    for result in results:
        if not isinstance(result, ForwardBackwardOperationResult):
            raise MalformedResponseError("Protected training returned an unexpected result type")
        typed.append(result)
    combined = _combine_fwd_bwd_results(typed, chunk_sizes)
    metrics = dict(combined.metrics or {})
    reduced_keys = set(metrics)
    for index, result in enumerate(typed):
        for key, value in (result.metrics or {}).items():
            if key not in reduced_keys:
                metric_key = f"chunk_{index + 1}/{key}"
                while metric_key in metrics:
                    metric_key = f"chunk_{index + 1}/{metric_key}"
                metrics[metric_key] = value
    return ForwardBackwardOperationResult(
        total_loss=combined.total_loss,
        loss_fn_output_type="scalar",
        loss_fn_outputs=[],
        metrics=metrics,
    )


def _estimate_bytes_count(datum: Datum) -> int:
    """Estimate the serialised size of a single Datum.

    :param datum: Training datum whose model input chunks and loss-function
        tensors contribute to the estimate.
    :type datum: ~azure.ai.finetuningsessions.models.Datum
    :return: Approximate payload size in bytes, counting ten bytes per token or
        tensor element and base64 expansion for image data, excluding JSON
        property names and punctuation.
    :rtype: int
    """
    size = 0
    # Token IDs average about 10 bytes in JSON; image bytes are base64 encoded.
    for chunk in datum.model_input.chunks:
        if hasattr(chunk, "tokens"):
            size += len(cast(Any, chunk).tokens) * 10
        elif hasattr(chunk, "data"):
            size += 4 * ((len(cast(Any, chunk).data) + 2) // 3)
    # Loss function inputs — each TensorData field's data list × 10.
    lfi = datum.loss_fn_inputs
    for field_name in ("target_tokens", "weights", "advantages", "logprobs"):
        td = getattr(lfi, field_name, None)
        if td is not None and hasattr(td, "data") and td.data is not None:
            size += len(td.data) * 10
    return size


def _chunk_data(data: List[Datum]) -> List[List[Datum]]:
    """Split Datum list into chunks respecting size limits.

    :param data: Non-empty training batch to partition without reordering its datums.
    :type data: list[~azure.ai.finetuningsessions.models.Datum]
    :return: Consecutive chunks bounded by the datum-count and estimated-byte
        limits. A single oversized datum is kept intact in its own chunk.
    :rtype: list[list[~azure.ai.finetuningsessions.models.Datum]]
    :raises ValueError: If the training batch is empty.
    """
    if not data:
        raise ValueError("Training batch must not be empty")
    chunks: List[List[Datum]] = []
    current: List[Datum] = []
    current_bytes = 0
    for datum in data:
        est = _estimate_bytes_count(datum)
        if (len(current) > 0 and current_bytes + est > _MAX_CHUNK_BYTES) or len(current) == _MAX_CHUNK_LEN:
            chunks.append(current)
            current = []
            current_bytes = 0
        current.append(datum)
        current_bytes += est
    if current:
        chunks.append(current)
    return chunks


# ── Metric reduction ──────────────────────────────────────────────────────


def _reduce_mean(xs: List[float], weights: Optional[List[int]] = None) -> float:
    if weights is None or sum(weights) == 0:
        return sum(xs) / len(xs) if xs else 0.0
    total = sum(x * w for x, w in zip(xs, weights))
    return total / sum(weights)


def _reduce_sum(xs: List[float]) -> float:
    return sum(xs)


def _reduce_min(xs: List[float]) -> float:
    return min(xs)


def _reduce_max(xs: List[float]) -> float:
    return max(xs)


def _reduce_slack(xs: List[float], weights: Optional[List[int]] = None) -> float:
    return max(xs) - _reduce_mean(xs, weights)


def _order_insensitive_hash(xs: list) -> int:
    """Order-insensitive hash for metric deduplication.

    :param xs: Metric values convertible to integers, or a list of sets whose
        elements can be sorted and hashed together.
    :type xs: list
    :return: Hash of the sorted integer values, or of the sorted elements
        flattened from the input sets. Repeated values retain their multiplicity.
    :rtype: int
    """
    if xs and isinstance(xs[0], set):
        return hash(tuple(sorted([y for x in xs for y in x])))
    return hash(tuple(sorted(int(x) for x in xs)))


_REDUCE_MAP: dict[str, Callable[..., Any]] = {
    "mean": _reduce_mean,
    "sum": _reduce_sum,
    "min": _reduce_min,
    "max": _reduce_max,
    "slack": _reduce_slack,
    "hash_unordered": _order_insensitive_hash,
    "unique": lambda xs: xs,
}


def _metrics_reduction(
    results: List[ForwardBackwardOperationResult],
    chunk_sizes: List[int],
) -> dict:
    """Reduce metrics across chunked forward_backward results.

    Uses ``chunk_sizes`` (number of datums per chunk) as weights.

    :param results: Per-chunk forward/backward results containing the metrics to aggregate.
    :type results: list[~azure.ai.finetuningsessions.models.ForwardBackwardOperationResult]
    :param chunk_sizes: Datum counts aligned with ``results``, used by the
        ``mean`` and ``slack`` reductions.
    :type chunk_sizes: list[int]
    :return: Metrics reduced by their ``name:reduction`` suffixes, with token
        and duration totals, recomputed throughput, and cache-hit counts when
        available. Empty when ``results`` is empty.
    :rtype: dict[str, typing.Any]
    """
    if not results:
        return {}
    first_metrics = getattr(results[0], "metrics", None) or {}
    keys = first_metrics.keys()
    res: dict = {}
    for key in keys:
        parts = key.split(":")
        if len(parts) != 2:
            continue
        name, reduction = parts
        if reduction not in _REDUCE_MAP:
            _logger.debug(
                "Invalid reduction=%s for metric name=%s. Expecting one of %s",
                reduction,
                name,
                list(_REDUCE_MAP.keys()),
            )
            continue
        if not all(key in (getattr(m, "metrics", None) or {}) for m in results):
            continue
        values = [(getattr(m, "metrics", None) or {})[key] for m in results]
        reduce_fn = _REDUCE_MAP[reduction]

        if reduction in ("mean", "slack"):
            res[key] = reduce_fn(values, chunk_sizes)
        elif reduction == "unique":
            res[key] = values[0]
            res.update({f"{key}_{i + 1}": v for i, v in enumerate(values[1:])})
        else:
            res[key] = reduce_fn(values)
    for prefix in ("prefill", "sample", "training"):
        tokens_key = f"{prefix}_tokens"
        duration_key = f"{prefix}_duration_s"
        throughput_key = f"{prefix}_tokens_per_sec"
        if all(
            tokens_key in (getattr(result, "metrics", None) or {})
            and duration_key in (getattr(result, "metrics", None) or {})
            for result in results
        ):
            tokens = sum((getattr(result, "metrics", None) or {})[tokens_key] for result in results)
            duration = sum((getattr(result, "metrics", None) or {})[duration_key] for result in results)
            res[tokens_key] = tokens
            res[duration_key] = duration
            res[throughput_key] = tokens / duration if duration > 0 and tokens > 0 else None

    cache_key = "prefill_cache_hit_tokens"
    cache_values = [(getattr(result, "metrics", None) or {}).get(cache_key) for result in results]
    if cache_values and all(value is not None for value in cache_values):
        res[cache_key] = sum(cast(List[float], cache_values))
    elif any(cache_key in (getattr(result, "metrics", None) or {}) for result in results):
        res[cache_key] = None

    return res


def _combine_fwd_bwd_results(
    results: List[ForwardBackwardOperationResult],
    chunk_sizes: List[int],
) -> ForwardBackwardOperationResult:
    """Combine results from multiple forward_backward chunks.

    :param results: Per-chunk forward/backward results in the original chunk order.
    :type results: list[~azure.ai.finetuningsessions.models.ForwardBackwardOperationResult]
    :param chunk_sizes: Datum counts aligned with ``results``, used to weight metric reductions.
    :type chunk_sizes: list[int]
    :return: Result with concatenated per-datum outputs and log probabilities,
        reduced metrics, and summed total loss when every chunk provides one.
        Empty input produces a result with no loss and an empty output list.
    :rtype: ~azure.ai.finetuningsessions.models.ForwardBackwardOperationResult
    """
    if not results:
        return ForwardBackwardOperationResult(
            total_loss=None,
            loss_fn_output_type=None,
            loss_fn_outputs=[],
        )

    combined_metrics = _metrics_reduction(results, chunk_sizes)
    combined_logprobs: List[TensorData] = []
    for r in results:
        if r.per_datum_logprobs:
            combined_logprobs.extend(r.per_datum_logprobs)
    # Combine loss_fn_outputs (extra JSON field carrying per-datum logprobs
    # from the service).  The cookbook reads this field first, falling
    # back to per_datum_logprobs only when it is absent.
    combined_lfo: list = []
    for r in results:
        lfo = r.loss_fn_outputs
        if lfo:
            combined_lfo.extend(lfo)
    losses = [r.total_loss for r in results]
    total_loss = sum(cast(List[float], losses)) if all(loss is not None for loss in losses) else None
    combined: dict = {
        "total_loss": total_loss,
        "loss_fn_output_type": next(
            (r.loss_fn_output_type for r in results if r.loss_fn_output_type is not None),
            None,
        ),
        "loss_fn_outputs": combined_lfo or None,
        "per_datum_logprobs": combined_logprobs or None,
        "metrics": combined_metrics or None,
    }
    return ForwardBackwardOperationResult(combined)


def _normalize_loom_result(data: dict, op_type: str, request_id: str) -> dict:
    """Normalize a polling result into an OperationResult dictionary.

    Responses can omit the ``"type"`` discriminator and report metrics
    under namespaced keys like ``"total_loss:sum"``. This function supplies the
    discriminator and promotes metric fields so ``_deserialize(OperationResult, ...)``
    returns the correct typed subclass.

    :param data: Result dictionary returned by the polling endpoint.
    :type data: dict[str, typing.Any]
    :param op_type: SDK operation discriminator used to supply missing result
        fields and select operation-specific normalization.
    :type op_type: str
    :param request_id: Request identifier used as ``operation_id`` when that field is absent.
    :type request_id: str
    :return: A shallow copy with SDK discriminator, identity, status, and
        operation-specific fields populated for deserialization.
    :rtype: dict[str, typing.Any]
    """
    out = dict(data)
    out.setdefault("type", op_type)
    out.setdefault("operation_id", request_id)
    out.setdefault("status", "succeeded")

    metrics: dict = out.get("metrics") or {}

    if op_type == "forward_backward":
        if "total_loss" not in out and "total_loss:sum" in metrics:
            out["total_loss"] = float(metrics["total_loss:sum"])

    elif op_type == "optim_step":
        if "grad_norm" not in out:
            out["grad_norm"] = float(metrics.get("skyrl.ai/grad_norm", 0.0))
        if "step_count" not in out:
            out["step_count"] = int(metrics.get("step_count", 0))

    elif op_type == "save_sampler_weights":
        # Server may return "type": "save_weights_for_sampler" — normalise to SDK value.
        out["type"] = "save_sampler_weights"
        out.setdefault("checkpoint_id", out.get("checkpoint_id", ""))
        out.setdefault("sampling_session_id", out.get("sampling_session_id", ""))

    elif op_type == "save_checkpoint":
        out["type"] = "save_checkpoint"  # force, in case server returns a different value
        out.setdefault("checkpoint_id", out.get("checkpoint_id", ""))
        out.setdefault("path", out.get("path", ""))

    return out


_PREVIEW: Literal[FoundryFeaturesOptInKeys.FINETUNING_SESSIONS_V1_PREVIEW] = (
    FoundryFeaturesOptInKeys.FINETUNING_SESSIONS_V1_PREVIEW
)
_API_VERSION = "v1"
_logger = _logging.getLogger(__name__)


def _canonical_session_id(session_id: str) -> str:
    if session_id.startswith("session_"):
        return session_id
    return f"session_{session_id.removeprefix('model_')}"


def _parse_checkpoint_path(checkpoint_path: str) -> tuple[str, str]:
    if checkpoint_path.startswith("loom://"):
        parts = checkpoint_path.removeprefix("loom://").split("/")
        if len(parts) == 3 and parts[1] == "weights" and parts[0] and parts[2]:
            return _canonical_session_id(parts[0]), parts[2]
    else:
        parts = checkpoint_path.split("/")
        if len(parts) == 2 and parts[0] and parts[1]:
            return _canonical_session_id(parts[0]), parts[1]
    raise ValueError(
        "checkpoint_path must be '<source_session_id>/<checkpoint_name>' or "
        "'loom://<source_session_id>/weights/<checkpoint_name>', "
        f"got: {checkpoint_path!r}"
    )


def _resource_session_id(session_id: str) -> str:
    if session_id.startswith(("session_", "model_")):
        return session_id
    return f"model_{session_id}"


#: Per-call HTTP timeout for the (now short-poll) retrieve-status endpoint.
#: The server returns immediately, so this only needs to cover network RTT and
#: a one-shot DB read.
_RETRIEVE_TIMEOUT = 15.0

#: Adaptive poll backoff bounds (seconds) for the retrieve-status endpoint.
#: We start at MIN (catches fast operations cheaply) and double up to MAX
#: (bounds RPS for long-running operations).  Backoff resets on every new
#: poll loop (i.e. per-request), so each future starts polling at MIN.
_RETRIEVE_POLL_MIN = 1.0
_RETRIEVE_POLL_MAX = 15.0

#: Maximum automatic resubmits of a request that failed with a retryable
#: (``should_retry``) envelope. Each resubmit uses a NEW request id. Kept small
#: to bound extra load; retries are a safety net for transient, server-signalled
#: failures (pod restarts, read timeouts, ...), not a substitute for capacity.
_MAX_REQUEST_RETRIES = 2

#: Fallback wait before a retryable resubmit when the server did not supply a
#: ``retry_after_sec`` hint.
_DEFAULT_RESUBMIT_WAIT_SEC = 15.0

_PROXY_JWT_RETRY_TIMEOUT_SEC = 120.0


class _BoundedRetryState:
    """Track exponential retry delays within a wall-clock limit."""

    def __init__(
        self,
        *,
        limit_sec: float,
        base_delay_sec: float,
        max_delay_sec: float,
    ) -> None:
        self._started_at = _time.monotonic()
        self.limit_sec = limit_sec
        self.base_delay_sec = base_delay_sec
        self.max_delay_sec = max_delay_sec
        self.attempts = 0
        self.elapsed = 0.0

    def next_delay(self) -> Optional[float]:
        """Return the next delay, or None when the limit is exhausted."""
        self.elapsed = _time.monotonic() - self._started_at
        if self.elapsed >= self.limit_sec:
            return None
        self.attempts += 1
        return min(
            self.base_delay_sec * (2 ** (self.attempts - 1)),
            self.max_delay_sec,
            self.limit_sec - self.elapsed,
        )


def _is_proxy_jwt_rejection(response: Union["HttpResponse", "AsyncHttpResponse"]) -> bool:
    """Match Envoy's local JWT rejection, not an application's auth failure.

    :param response: HTTP response whose status, headers, and error body are inspected.
    :type response: ~azure.core.rest.HttpResponse or ~azure.core.rest.AsyncHttpResponse
    :return: ``True`` only for a 401 from ``istio-envoy`` with an
        ``invalid_token`` challenge and the ``Jwt verification fails`` message.
    :rtype: bool
    """
    # Keep the tested proxy-auth rejection guards explicit.
    # pylint: disable=too-many-return-statements
    if response.status_code != 401:
        return False
    headers = {name.lower(): value for name, value in response.headers.items()}
    if headers.get("server", "").lower() != "istio-envoy":
        return False
    challenge = headers.get("www-authenticate", "")
    if not _re.fullmatch(r'(?:[^"\\\r\n]|"(?:[^"\\\r\n]|\\[^\r\n])*")*', challenge):
        return False
    if not any(
        _re.fullmatch(
            r'(?:Bearer[ \t]+)?error[ \t]*=[ \t]*"invalid_token"',
            parameter,
            _re.IGNORECASE,
        )
        for parameter in _parse_http_list(challenge)
    ):
        return False
    try:
        body = response.json()
    except ValueError:
        return response.text().strip() == "Jwt verification fails"
    if not isinstance(body, dict):
        return False
    error = body.get("error", body)
    return isinstance(error, dict) and error.get("message") == "Jwt verification fails"


class _ProxyJwtRetryState:
    """Track the deadline and backoff for proxy JWT rejections."""

    def __init__(self) -> None:
        self._deadline: Optional[float] = None
        self._delay = 1.0

    def update_and_get_delay(
        self,
        response: Union["HttpResponse", "AsyncHttpResponse"],
        *,
        method: str,
        path: str,
    ) -> Optional[float]:
        """Update JWT retry state; return seconds to wait, or None for normal handling.

        :param response: Latest submit or poll response; a 200 resets the retry window and backoff.
        :type response: ~azure.core.rest.HttpResponse or ~azure.core.rest.AsyncHttpResponse
        :keyword method: HTTP method included in retry warning messages.
        :paramtype method: str
        :keyword path: Request path included in retry warning messages.
        :paramtype path: str
        :return: Jittered backoff in seconds for a recognized proxy JWT rejection,
            limited by the remaining retry window, or ``None`` for normal response
            handling or an exhausted window.
        :rtype: float or None
        """
        if response.status_code == 200:
            self._deadline = None
            self._delay = 1.0
            return None
        if not _is_proxy_jwt_rejection(response):
            return None

        now = _time.monotonic()
        if self._deadline is None:
            self._deadline = now + _PROXY_JWT_RETRY_TIMEOUT_SEC
        remaining = self._deadline - now
        apim_request_id = response.headers.get("apim-request-id", "n/a")
        if remaining <= 0:
            _logger.warning(
                "[proxy-jwt] %s %s retry window exhausted (apim_request_id=%s)",
                method,
                path,
                apim_request_id,
            )
            return None

        wait = min(self._delay * (1 + 0.25 * _random.random()), remaining)
        _logger.warning(
            "[proxy-jwt] %s %s rejected before application; retry in %.1fs (apim_request_id=%s)",
            method,
            path,
            wait,
            apim_request_id,
        )
        self._delay = min(self._delay * 2, 10.0)
        return wait


def _retryable_resubmit_wait(retry_after_sec: Optional[float]) -> float:
    """Compute seconds to wait before resubmitting a ``should_retry`` failure.

    Honors the server's ``retry_after_sec`` hint (falling back to a default),
    then adds up to 25% jitter so a fleet of simultaneously-failed
    requests doesn't stampede the rate limiter on the same tick.

    :param retry_after_sec: Server-provided delay in seconds. A positive value
        is used; otherwise the default resubmit delay is used.
    :type retry_after_sec: float or None
    :return: Selected delay in seconds with up to 25 percent positive jitter.
    :rtype: float
    """
    base = retry_after_sec if retry_after_sec and retry_after_sec > 0 else _DEFAULT_RESUBMIT_WAIT_SEC
    return base * (1 + 0.25 * _random.random())


def _operation_timeout_from_env() -> Optional[float]:
    env_name = "AZURE_AI_FINETUNING_SESSIONS_OPERATION_TIMEOUT_SEC"
    raw = _os.environ.get(env_name)
    if raw is None:
        _logger.debug("%s not set; using default 3600s operation timeout", env_name)
        return 3600.0  # not set -> default
    try:
        value = float(raw)
    except ValueError:
        _logger.warning("Invalid %s=%r; using default 3600s", env_name, raw)
        return 3600.0  # invalid -> default
    if value > 0:
        _logger.debug("%s=%s; operation timeout set to %.0fs", env_name, raw, value)
        return value
    _logger.warning("%s=%s; operation timeout DISABLED (retries can run unbounded)", env_name, raw)
    return None  # 0 (or negative) -> disabled


# Per-operation polling timeout for training/sample/checkpoint requests. This
# bounds retry loops on repeated 5xx/network failures while still allowing long
# operations; set env var to 0 (or negative) to disable.
_DEFAULT_OPERATION_TIMEOUT_SEC = _operation_timeout_from_env()


#: Lifecycle-scoped sampling concurrency limit. Unlike ``_post_semaphore`` (which
#: only bounds the in-flight POST), this permit is held across the FULL sample
#: submit+poll lifecycle so a throttled or slow-generating sample does not
#: release capacity to a burst queued behind it.
_MAX_CONCURRENT_SAMPLES = 400

#: Wall-clock cap on the sample admission (429) phase. A throttled sample submit
#: is retried in place — honoring ``Retry-After`` + jitter — until this deadline,
#: then a typed ``RateLimitedError`` is raised.
_SAMPLE_THROTTLE_TIMEOUT_SEC = 3 * 60 * 60  # 3 hours


class _ErrorBudget:
    """Bounds a sustained error streak; healthy progress is unbounded.

    ``budget_sec=None`` disables the budget. ``on_exhausted(reason, budget_sec)``
    builds the exception to raise, where ``reason`` is the short error label
    (e.g. ``"HTTP 503"``) and ``budget_sec`` is the configured budget in seconds.
    """

    def __init__(
        self,
        budget_sec: Optional[float],
        *,
        on_exhausted: Callable[[str, float], BaseException],
    ) -> None:
        self._budget = budget_sec
        self._on_exhausted = on_exhausted
        self._deadline: Optional[float] = None

    @classmethod
    def for_polling(
        cls,
        budget_sec: Optional[float],
        *,
        op_type: str,
        request_id: str,
    ) -> "_ErrorBudget":
        """Build a poll-loop budget that raises ``TimeoutError`` when exhausted.

        Shared by the sync and async poll loops so the exhaustion message lives
        in one place.

        :param budget_sec: Maximum duration in seconds of a sustained polling
            error streak; ``None`` disables exhaustion checks.
        :type budget_sec: float or None
        :keyword op_type: Operation type included in the exhaustion exception;
            an empty string is displayed as ``"operation"``.
        :paramtype op_type: str
        :keyword request_id: Request identifier included in the exhaustion exception.
        :paramtype request_id: str
        :return: An initially unarmed polling error budget that raises
            ``TimeoutError`` when a sustained error streak exhausts it.
        :rtype: ~azure.ai.finetuningsessions._patch._ErrorBudget
        """
        return cls(
            budget_sec,
            on_exhausted=lambda reason, budget: TimeoutError(
                f"Timed out after {budget:.0f}s of sustained "
                f"errors ({reason}) waiting for {op_type or 'operation'} request {request_id}"
            ),
        )

    def clear(self) -> None:
        """Disarm; call on every healthy poll."""
        self._deadline = None

    def consume(self, reason: str) -> None:
        """Arm on the first error, raise once the streak outlasts the budget.

        :param reason: Short label for the current error, passed to the
            exhaustion exception factory if the armed deadline has expired.
        :type reason: str
        """
        if self._budget is None:
            return
        now = _time.monotonic()
        if self._deadline is None:
            self._deadline = now + self._budget
        elif now >= self._deadline:
            raise self._on_exhausted(reason, self._budget)

    def clamp_delay(self, delay: float) -> float:
        """Bound an error wait to the remaining armed budget.

        :param delay: Proposed wait in seconds; a non-finite or negative value
            falls back to the minimum polling interval.
        :type delay: float
        :return: Sanitized wait in seconds, capped at the remaining armed budget
            when one exists and reduced to zero if its deadline has elapsed.
        :rtype: float
        """
        delay = delay if _math.isfinite(delay) and delay >= 0 else _RETRIEVE_POLL_MIN
        if self._deadline is None:
            return delay
        return min(delay, max(0.0, self._deadline - _time.monotonic()))


def _creation_wait(deadline: float, delay: float, timeout_sec: float, session_id: str) -> float:
    """Clamp creation backoff and reject an already-expired deadline.

    :param deadline: Absolute session-creation deadline from ``time.monotonic()``.
    :type deadline: float
    :param delay: Proposed wait in seconds; non-finite or negative values use
        the minimum polling interval.
    :type delay: float
    :param timeout_sec: Original creation timeout in seconds, used in the timeout error message.
    :type timeout_sec: float
    :param session_id: Session identifier included in the timeout error message.
    :type session_id: str
    :return: Non-negative wait in seconds, no greater than the time remaining
        before the creation deadline.
    :rtype: float
    :raises RuntimeError: If the creation deadline has already expired.
    """
    remaining = deadline - _time.monotonic()
    if remaining <= 0:
        raise RuntimeError(f"Timed out after {timeout_sec}s waiting for session_id={session_id} to become ready")
    if not _math.isfinite(delay) or delay < 0:
        delay = _RETRIEVE_POLL_MIN
    return min(delay, remaining)


# Poll-progress state shared by sync and async clients.
_poll_log_last: dict[tuple[str, str], float] = {}
_request_active_since: dict[tuple[str, str], float] = {}
_POLL_LOG_DEDUP_SEC = 30.0


def _resolve_poll_warn_sec() -> float:
    """Seconds a single request may stay pending before INFO poll logs escalate
    to WARNING. A long-pending request may still be healthy, but warning logs
    help identify requests that need investigation. The supported polling-warning
    environment override controls this threshold. Default 600s (10 min).

    :return: Pending-duration warning threshold in seconds, or 600 seconds if the
        environment override is unset or cannot be parsed as a float. A non-positive
        threshold disables escalation.
    :rtype: float
    """
    raw = _os.environ.get("LOOM_POLL_WARN_SEC")
    if raw is None:
        return 600.0
    try:
        return float(raw)
    except ValueError:
        _logger.warning("Invalid LOOM_POLL_WARN_SEC=%r; using default 600s", raw)
        return 600.0


_POLL_WARN_SEC = _resolve_poll_warn_sec()
# Warnings re-fire at most once per this interval per (session, op, request) so a
# single genuinely-stuck request does not spam the log every poll cycle. Keying
# on request_id (not just op) means a short request of the same op completing
# cannot reset a long-pending request's dedup window, and every distinct stuck
# request stays individually visible.
_POLL_WARN_DEDUP_SEC = 300.0
_poll_warn_last: dict[tuple[str, str, str], float] = {}


def _maybe_log_poll_progress(
    envelope: dict,
    session_id: str,
    request_id: str,
    op_type: str,
    elapsed: float,
) -> None:
    """Emit a throttled poll-progress log for a pending request.

    :param envelope: Pending poll response; ``phase="resuming_session"`` marks
        time spent queued rather than actively executing.
    :type envelope: dict[str, typing.Any]
    :param session_id: Session identifier used in logs and progress-state keys.
    :type session_id: str
    :param request_id: Request identifier used to track active time and warning throttling.
    :type request_id: str
    :param op_type: Operation type included in logs and shared INFO throttling.
    :type op_type: str
    :param elapsed: Elapsed polling time in seconds to display for a queued
        request; active time is tracked separately.
    :type elapsed: float
    """
    now = _time.monotonic()
    is_queued = envelope.get("phase") == "resuming_session"
    req_key = (session_id, request_id)

    if is_queued:
        # Restart active timing if a request moves back to the queue.
        _request_active_since.pop(req_key, None)
        display_elapsed = elapsed
    else:
        active_since = _request_active_since.get(req_key)
        if active_since is None:
            _request_active_since[req_key] = now
            display_elapsed = 0.0
        else:
            display_elapsed = now - active_since

    dedup_key = (session_id, op_type)
    warn_key = (session_id, op_type, request_id)

    # Escalate to WARNING once a request has been pending past the warn
    # threshold. Tracked per-request on a separate, slower dedup so it surfaces
    # even when the INFO line was recently emitted, and so a
    # sibling request of the same op completing cannot reset this window.
    if (
        not is_queued
        and 0 < _POLL_WARN_SEC <= display_elapsed
        and now - _poll_warn_last.get(warn_key, 0.0) >= _POLL_WARN_DEDUP_SEC
    ):
        _poll_warn_last[warn_key] = now
        _poll_log_last[dedup_key] = now
        _logger.warning(
            "[poller] %s/%s (op=%s) still pending after %.0fs (%.1f min) \u2014 likely a "
            "slow/cold inference fleet; if it never clears the run may be wedged.",
            session_id,
            request_id,
            op_type,
            display_elapsed,
            display_elapsed / 60.0,
        )
        return

    if display_elapsed < _POLL_LOG_DEDUP_SEC:
        return
    if now - _poll_log_last.get(dedup_key, 0.0) < _POLL_LOG_DEDUP_SEC:
        return
    _poll_log_last[dedup_key] = now
    if is_queued:
        _logger.info(
            "[poller] %s/%s (op=%s) queued waiting for capacity \u2014 %.0fs elapsed",
            session_id,
            request_id,
            op_type,
            display_elapsed,
        )
    else:
        _logger.info(
            "[poller] %s/%s (op=%s) in progress \u2014 %.0fs elapsed",
            session_id,
            request_id,
            op_type,
            display_elapsed,
        )


def _clear_poll_log_state(session_id: str, request_id: str, op_type: str) -> None:
    """Drop poll-progress state for a finished request.

    :param session_id: Session identifier used in the progress-state keys.
    :type session_id: str
    :param request_id: Finished request whose active-time and warning entries are removed.
    :type request_id: str
    :param op_type: Operation type whose session-level INFO entry and
        request-level warning entry are removed.
    :type op_type: str
    """
    _request_active_since.pop((session_id, request_id), None)
    _poll_log_last.pop((session_id, op_type), None)
    _poll_warn_last.pop((session_id, op_type, request_id), None)


# ---------------------------------------------------------------------------
# Verbose HTTP logging toggle
# ---------------------------------------------------------------------------
# Set to True (or set env var FINETUNING_VERBOSE_HTTP=1) to log every request
# URL + body and response status + body for all SDK API calls.
VERBOSE_HTTP: bool = _os.environ.get("FINETUNING_VERBOSE_HTTP", "").lower() in ("1", "true", "yes")


def _log_http(direction: str, method: str, url: str, status: Optional[int] = None, body: Any = None) -> None:
    """Log an HTTP request or response if VERBOSE_HTTP is enabled.

    :param direction: ``"request"`` for an outbound request; other values select response logging.
    :type direction: str
    :param method: HTTP method written in the log entry.
    :type method: str
    :param url: Request URL or path written in the log entry.
    :type url: str
    :param status: Optional response status code, ignored for request logs.
        Missing status codes are logged as zero.
    :type status: int or None
    :param body: Request or response body. Dictionaries and lists are formatted
        as indented JSON and other values as text; ``None`` omits the body.
    :type body: typing.Any
    """
    if not VERBOSE_HTTP:
        return
    body_str = ""
    if body is not None:
        try:
            body_str = _json.dumps(body, indent=2) if isinstance(body, (dict, list)) else str(body)
        except Exception:  # pylint: disable=broad-exception-caught  # pragma: no cover
            # Best-effort logging keeps its repr fallback for arbitrary formatting errors.
            body_str = repr(body)
        body_str = f"\n{body_str}"
    if direction == "request":
        _logger.info("[HTTP] --> %s %s%s", method, url, body_str)
    else:
        _logger.info("[HTTP] <-- %s %s  status=%d%s", method, url, status or 0, body_str)


#: Compatibility mappings for explicitly configured resource-context headers.
_DIRECT_PATH_HEADER_ENV: tuple[tuple[str, str], ...] = (
    ("azure-resource-id", "LOOM_AZURE_RESOURCE_ID"),
    ("azure-resource-tenant-id", "LOOM_AZURE_RESOURCE_TENANT_ID"),
    ("azure-resource-location", "LOOM_AZURE_RESOURCE_LOCATION"),
    ("X-Workspace-Resource-Id", "LOOM_WORKSPACE_RESOURCE_ID"),
)


def _base_headers(extra: Optional[dict] = None) -> dict:
    """Build preview and explicitly configured request-context headers.

    Optional compatibility headers are included only when configured.
    Caller overrides are merged last. Authentication is applied separately
    by the client's HTTP pipeline.

    :param extra: Optional header overrides merged after the default and
        environment-derived headers.
    :type extra: dict[str, str] or None
    :return: JSON acceptance and preview headers, available environment-derived
        identity and resource headers, and caller overrides.
    :rtype: dict[str, str]
    """
    headers: dict = {
        "Accept": "application/json",
        "Foundry-Features": _PREVIEW.value,
    }
    sub_id = (
        _os.environ.get("X_COGNITIVE_SUBSCRIPTION_ID")
        or _os.environ.get("COGNITIVE_SUBSCRIPTION_ID")
        or _os.environ.get("AZURE_SUBSCRIPTION_ID")
    )
    if sub_id:
        headers["apim-subscription-id"] = sub_id

    for header_name, env_var in _DIRECT_PATH_HEADER_ENV:
        value = _os.environ.get(env_var)
        if value:
            headers[header_name] = value

    if extra:
        headers.update(extra)
    return headers


class FineTuningSessionClient(FineTuningSessionClientGenerated):  # pylint: disable=client-accepts-api-version-keyword
    """FineTuningSessionClient.

    :ivar sessions: SessionsOperations operations
    :vartype sessions: azure.ai.finetuningsessions.operations.SessionsOperations
    :ivar training: TrainingOperations operations
    :vartype training: azure.ai.finetuningsessions.operations.TrainingOperations
    :ivar checkpoints: CheckpointsOperations operations
    :vartype checkpoints: azure.ai.finetuningsessions.operations.CheckpointsOperations
    :ivar sampling: SamplingOperations operations
    :vartype sampling: azure.ai.finetuningsessions.operations.SamplingOperations
    :ivar operations: Operations operations
    :vartype operations: azure.ai.finetuningsessions.operations.Operations
    :param endpoint: Foundry Project endpoint in the form
     "https://{ai-services-account-name}.services.ai.azure.com/api/projects/{project-name}". If you
     only have one Project in your Foundry Hub, or to target the default Project in your Hub, use
     the form "https://{ai-services-account-name}.services.ai.azure.com/api/projects/_project".
     Required.
    :type endpoint: str
    :param credential: Credential used to authenticate requests to the service. Required.
    :type credential: ~azure.core.credentials.TokenCredential or ~azure.core.credentials.AzureKeyCredential
    :keyword allow_insecure_http: Allow bearer token authentication over HTTP for local loopback
     endpoints only. Defaults to ``False``.
    :paramtype allow_insecure_http: bool
    :keyword polling_interval: Default waiting time between two polls for LRO operations if no
     Retry-After header is present.
    :paramtype polling_interval: int
    """

    def __init__(
        self,
        endpoint: str,
        credential: Union[TokenCredential, AzureKeyCredential],
        *,
        allow_insecure_http: bool = False,
        **kwargs: Any,
    ) -> None:
        settings = _resolve_experimental_settings(kwargs.pop("experimental_settings", None))
        original_kwargs = _prepare_client_options(endpoint, credential, kwargs, allow_insecure_http=allow_insecure_http)
        # The generated base is token-only typed; the supplied policy handles
        # the supported AzureKeyCredential without calling get_token on it.
        super().__init__(endpoint=endpoint, credential=cast(TokenCredential, credential), **original_kwargs)
        cast(Any, self._config).allow_insecure_http = allow_insecure_http
        cast(Any, self._config).api_version = kwargs.get("api_version", "v1")
        cast(Any, self._config).experimental_settings = settings
        # One pipeline owns one transport. Inherited close/context-manager paths
        # now release sessions as well, and custom policies are passed only once.
        self._session_client = self._client
        # Lifecycle-scoped semaphore bounding concurrent sample() calls across
        # their full submit+poll lifecycle (shared by all sessions on this client).
        self._sample_semaphore = _threading.BoundedSemaphore(_MAX_CONCURRENT_SAMPLES)
        self._completion_feed_enabled: dict[str, bool] = {}
        self._session_resource_ids: dict[str, str] = {}
        self._completion_observer: _SyncCompletionObserver | None = None
        self._completion_observer_lock = _threading.Lock()
        self._observer_closed = False

    def _get_completion_observer(self) -> _SyncCompletionObserver:
        with self._completion_observer_lock:
            if self._observer_closed:
                raise RuntimeError("Fine-tuning session client is closed")
            if self._completion_observer is None:
                self._completion_observer = _SyncCompletionObserver(self)
            return self._completion_observer

    def _close_with_observation(self, close_pipeline: Callable[[], None], *, body_failed: bool = False) -> None:
        with self._completion_observer_lock:
            self._observer_closed = True
            observer = self._completion_observer
        if observer is None:
            close_pipeline()
            return
        try:
            observer.close(close_pipeline)
        except Exception as exc:  # pylint: disable=broad-exception-caught
            if not body_failed:
                raise
            _logger.warning(
                "[completion_feed] preserving context body exception after client cleanup failed (%s)",
                type(exc).__name__,
            )

    def close(self) -> None:
        """Drain completion observation before closing the synchronous pipeline."""
        self._close_with_observation(super().close)

    def __exit__(self, *exc_details: object) -> None:
        """Drain completion observation on synchronous context exit.

        :param exc_details: Exception details supplied by the context manager.
        :type exc_details: object
        """
        exit_pipeline = super().__exit__
        self._close_with_observation(
            lambda: exit_pipeline(*exc_details),
            body_failed=len(exc_details) > 1 and exc_details[1] is not None,
        )


class FineTuningSession:
    """Convenience wrapper around a single fine-tuning session.

    Provides training, sampling, checkpoint, and lifecycle methods without
    requiring callers to construct raw request bodies.

    :param client: The generated ``FineTuningSessionClient``.
    :type client: ~azure.ai.finetuningsessions.FineTuningSessionClient
    :param session_id: The session ID returned by the server after creating a session.
    :type session_id: str
    """

    def __init__(
        self,
        client: "FineTuningSessionClient",
        session_id: str,
    ) -> None:
        """Wrap an existing session and start its background heartbeat.

        :param client: The generated ``FineTuningSessionClient``.
        :type client: ~azure.ai.finetuningsessions.FineTuningSessionClient
        :param session_id: The session ID returned by the server after creating a session.
        :type session_id: str
        :return: None.
        :rtype: None
        """
        self._client = client
        self.session_id = _canonical_session_id(session_id)
        self._resource_session_id = _resource_session_id(session_id)
        self._heartbeat_session_id = self.session_id
        self._heartbeat_stop = _threading.Event()
        self._heartbeat_thread: Optional[_threading.Thread] = None
        self._start_heartbeat()

    # ── Background heartbeat ──────────────────────────────────────────────────

    def _start_heartbeat(self, interval_sec: float = 30.0) -> None:
        """Start a daemon thread that sends periodic session heartbeats.

        :param interval_sec: Seconds to wait before the first heartbeat and
            between subsequent heartbeat attempts. Defaults to ``30.0``.
        :type interval_sec: float
        """

        def _heartbeat_loop() -> None:
            while not self._heartbeat_stop.wait(interval_sec):
                try:
                    self.heartbeat(connection_timeout=5.0, read_timeout=5.0)
                except Exception as exc:  # pylint: disable=broad-exception-caught
                    # Isolate worker failures so subsequent heartbeat attempts still run.
                    _logger.warning("[heartbeat] failed for %s: %s", self._heartbeat_session_id, exc)

        self._heartbeat_thread = _threading.Thread(target=_heartbeat_loop, name="fts-heartbeat", daemon=True)
        self._heartbeat_thread.start()
        _logger.info("[heartbeat] started (interval=%.0fs, session=%s)", interval_sec, self._heartbeat_session_id)

    def _stop_heartbeat(self) -> None:
        """Stop the background heartbeat thread."""
        self._heartbeat_stop.set()
        if self._heartbeat_thread is not None:
            self._heartbeat_thread.join(timeout=5.0)
            if self._heartbeat_thread.is_alive():
                raise RuntimeError("Heartbeat is still running; session lifecycle request was not sent")
            self._heartbeat_thread = None

    # ── Factory ───────────────────────────────────────────────────────────────

    @classmethod
    def create(
        cls,
        client: "FineTuningSessionClient",
        *,
        base_model: str,
        lora_config: LoRAConfig,
        type: str = "training",
        from_checkpoint: Optional[FromCheckpoint] = None,
        timeout_sec: float = 600.0,
        user_metadata: Optional[dict[str, Any]] = None,
        training_type: Optional[Union[str, TrainingType]] = None,
        text_only: bool = False,
    ) -> "FineTuningSession":
        """Create a fine-tuning session and wait until the model is loaded.

        Combines ``POST /fine_tuning/sessions`` (which triggers an async model-load
        on the server) with polling of the returned ``request_id`` until the load
        completes, then returns a ready-to-use :class:`FineTuningSession`.

        :param client: The :class:`~azure.ai.finetuningsessions.FineTuningSessionClient`.
        :type client: ~azure.ai.finetuningsessions.FineTuningSessionClient
        :keyword base_model: Name of the base model to load (e.g. ``"Llama-3.1-8B"``).
        :paramtype base_model: str
        :keyword lora_config: Required LoRA adapter configuration, including rank.
        :paramtype lora_config: ~azure.ai.finetuningsessions.models.LoRAConfig
        :keyword type: Session type string. Defaults to ``"training"``.
        :paramtype type: str
        :keyword from_checkpoint: Optional :class:`FromCheckpoint` specifying the
            source session and checkpoint to bootstrap from (continual fine-tuning
            / resume from checkpoint).
        :paramtype from_checkpoint: ~azure.ai.finetuningsessions.models.FromCheckpoint or None
        :keyword timeout_sec: Maximum seconds to wait for the model to load. Defaults to ``600.0``.
        :paramtype timeout_sec: float
        :keyword user_metadata: Optional user-defined metadata to associate with the session.
            Defaults to ``None``.
        :paramtype user_metadata: dict[str, typing.Any] or None
        :keyword training_type: Training tier, specified as a string or :class:`TrainingType`.
            Set this explicitly to select a tier; omission leaves selection to the service.
        :paramtype training_type: str or ~azure.ai.finetuningsessions.models.TrainingType or None
        :keyword text_only: Opt in to immutable public text/function-tool mode.
            Omission preserves token-native behavior.
        :paramtype text_only: bool
        :note: Poll cadence is controlled by an internal adaptive backoff
            (``_RETRIEVE_POLL_MIN`` doubling up to ``_RETRIEVE_POLL_MAX``);
            it is not currently caller-configurable.
        :raises RuntimeError: If the server reports status ``"failed"`` or the timeout expires.
        :return: A :class:`FineTuningSession` instance ready for training operations.
        :rtype: ~azure.ai.finetuningsessions.FineTuningSession
        """
        # Keep the tested model-load retry and polling state machine intact.
        # pylint: disable=too-many-locals,too-many-branches,too-many-statements
        create_request = CreateSessionRequest(
            type=type,
            base_model=base_model,
            lora_config=lora_config,
            user_metadata=user_metadata,
            training_type=training_type,
        )
        body = _json.loads(
            _json.dumps(
                create_request,
                cls=_SdkJSONEncoder,
                exclude_readonly=True,
            )
        )
        if not isinstance(text_only, bool):
            raise ValueError("text_only must be a bool")
        if text_only:
            body["text_only"] = True
        if from_checkpoint is not None:
            body["from_checkpoint"] = _json.loads(
                _json.dumps(from_checkpoint, cls=_SdkJSONEncoder, exclude_readonly=True)
            )
            body["from_checkpoint"]["source_session_id"] = _canonical_session_id(
                body["from_checkpoint"]["source_session_id"]
            )
        body_json = _json.dumps(body)
        post_req = _HttpRequest(
            "POST",
            "{endpoint}/fine_tuning/sessions",
            headers=_base_headers(
                {
                    "Content-Type": "application/json",
                    _CAPABILITIES_REQUEST_HEADER: _AdvertisedCapabilities.COMPLETION_FEED,
                }
            ),
            params={"api-version": _API_VERSION},
            content=body_json,
        )
        _log_http("request", "POST", "/fine_tuning/sessions", body=_json.loads(body_json))
        post_resp = client.send_request(post_req)
        _log_http("response", "POST", "/fine_tuning/sessions", status=post_resp.status_code, body=post_resp.json())
        if post_resp.status_code >= 400:
            try:
                resp_body = post_resp.json()
            except Exception:  # pylint: disable=broad-exception-caught
                # Keep the status-based fallback for arbitrary custom-transport JSON errors.
                resp_body = None
            typed = _classify_http_error(post_resp.status_code, resp_body, response=post_resp)
            if typed is not None:
                raise typed
            post_resp.raise_for_status()
        data = post_resp.json()
        raw_session_id: str = data["session_id"]
        request_id: str = data["request_id"]
        _logger.info(
            "[create] POST /fine_tuning/sessions response: raw_session_id=%s, request_id=%s",
            raw_session_id,
            request_id,
        )

        session_id = _canonical_session_id(raw_session_id)
        resource_session_id = _resource_session_id(raw_session_id)
        client._session_resource_ids[session_id] = resource_session_id  # pylint: disable=protected-access
        client._completion_feed_enabled.setdefault(  # pylint: disable=protected-access
            session_id,
            _completion_feed_negotiated(post_resp.headers),
        )
        _logger.info(
            "[create] session_id normalized: raw=%s -> session_id=%s, resource_session_id=%s",
            raw_session_id,
            session_id,
            resource_session_id,
        )

        # Wait for the model-load request to complete.
        # The retrieve-status endpoint (GET /fine_tuning/sessions/{id}/request/{rid})
        # is now non-blocking: each call returns a {status, result, error} envelope
        # immediately. We short-poll until status=="completed" (or "failed")
        # using adaptive backoff (MIN doubling up to MAX) to keep poll RPS bounded
        # for slow model loads while still reacting quickly when ready.
        deadline = _time.monotonic() + timeout_sec
        _create_conn_backoff = 1.0
        _create_poll_backoff = _RETRIEVE_POLL_MIN
        _create_poll_start = _time.monotonic()
        not_found_retry = _BoundedRetryState(limit_sec=120.0, base_delay_sec=1.0, max_delay_sec=10.0)
        while True:
            _creation_wait(deadline, 0, timeout_sec, raw_session_id)
            try:
                poll_req = _HttpRequest(
                    "GET",
                    "{endpoint}" + f"/fine_tuning/sessions/{resource_session_id}/request/{request_id}",
                    headers=_base_headers(),
                    params={"api-version": _API_VERSION},
                )
                poll_path = f"/fine_tuning/sessions/{resource_session_id}/request/{request_id}"
                _log_http("request", "GET", poll_path)
                poll_resp = client.send_request(poll_req)
                # Parse JSON once — `azure.core.rest` responses do not guarantee
                # the body can be read more than once.
                envelope = poll_resp.json() if poll_resp.status_code == 200 else None
                _log_http("response", "GET", poll_path, status=poll_resp.status_code, body=envelope)

                if poll_resp.status_code == 200:
                    if not isinstance(envelope, dict):
                        raise RuntimeError(f"Unexpected response envelope for create request {request_id}")
                    env_status = envelope.get("status")
                    if env_status == "completed":
                        _logger.info(
                            "[create] model load completed: session_id=%s request_id=%s", session_id, request_id
                        )
                        _clear_poll_log_state(session_id, request_id, "create_session")
                        break
                    if env_status == "failed":
                        _clear_poll_log_state(session_id, request_id, "create_session")
                        typed = _classify_poll_failure(envelope, session_id=session_id)
                        if typed is not None:
                            raise typed
                        raise RuntimeError(
                            f"Model load failed for session_id={raw_session_id} "
                            f"[{envelope.get('error_code') or envelope.get('code') or 'unknown'}]: "
                            f"{envelope.get('error') or 'unknown error'} "
                            f"(debug_ref={envelope.get('debug_ref') or 'n/a'})"
                        )
                    if env_status != "pending":
                        raise RuntimeError(f"Unexpected envelope status {env_status!r} for create request {request_id}")
                    # pending -> sleep with adaptive backoff and retry (subject to deadline).
                    if _time.monotonic() > deadline:
                        raise RuntimeError(
                            f"Timed out after {timeout_sec}s waiting for session_id={raw_session_id} to become ready"
                        )
                    elapsed = _time.monotonic() - _create_poll_start
                    _maybe_log_poll_progress(envelope, session_id, request_id, "create_session", elapsed)
                    _create_conn_backoff = 1.0  # reset on successful HTTP exchange
                    _time.sleep(_creation_wait(deadline, _create_poll_backoff, timeout_sec, raw_session_id))
                    _create_poll_backoff = min(_create_poll_backoff * 2, _RETRIEVE_POLL_MAX)
                    continue

                if poll_resp.status_code == 404:
                    wait = not_found_retry.next_delay()
                    if wait is not None:
                        _time.sleep(_creation_wait(deadline, wait, timeout_sec, raw_session_id))
                        continue

                # Retry on 5xx and on transient client-side conditions:
                #   408 Request Timeout  -- intermittent network/proxy timeout
                #   429 Too Many Requests -- server-side throttling
                # Both are safe to retry with the same adaptive backoff used
                # for pending polls.
                if 500 <= poll_resp.status_code < 600 or poll_resp.status_code in (408, 429):
                    if _time.monotonic() > deadline:
                        raise RuntimeError(
                            f"Timed out after {timeout_sec}s waiting for session_id={raw_session_id} to become ready"
                        )
                    elapsed = _time.monotonic() - _create_poll_start
                    _logger.debug(
                        "[poller] retry on %s/%s after HTTP %d (%.0fs elapsed)",
                        session_id,
                        request_id,
                        poll_resp.status_code,
                        elapsed,
                    )
                    _create_conn_backoff = 1.0
                    # Honor Retry-After header if present.
                    retry_after = poll_resp.headers.get("Retry-After")
                    if retry_after is not None:
                        try:
                            poll_wait = float(retry_after)
                        except (ValueError, TypeError):
                            poll_wait = _RETRIEVE_POLL_MIN
                    else:
                        poll_wait = _RETRIEVE_POLL_MIN
                    _time.sleep(_creation_wait(deadline, poll_wait, timeout_sec, raw_session_id))
                    continue

                # Any other error — fail immediately
                try:
                    poll_body = poll_resp.json()
                except Exception:  # pylint: disable=broad-exception-caught
                    # Keep the status-based fallback for arbitrary custom-transport JSON errors.
                    poll_body = None
                typed = _classify_http_error(
                    poll_resp.status_code, poll_body, response=poll_resp, session_id=session_id
                )
                if typed is not None:
                    raise typed
                poll_resp.raise_for_status()

            except (_ServiceRequestError, _ServiceResponseError) as exc:
                # Transient network error — exponential backoff then retry.
                if _time.monotonic() > deadline:
                    raise RuntimeError(
                        f"Timed out after {timeout_sec}s waiting for session_id={raw_session_id} to become ready"
                    ) from exc
                elapsed = _time.monotonic() - _create_poll_start
                _logger.warning(
                    "[poller] retry on %s/%s after %s(%s) (%.0fs elapsed), backoff %.1fs",
                    session_id,
                    request_id,
                    exc.__class__.__name__,
                    exc,
                    elapsed,
                    _create_conn_backoff,
                )
                _time.sleep(_creation_wait(deadline, _create_conn_backoff, timeout_sec, raw_session_id))
                _create_conn_backoff = min(_create_conn_backoff * 2, 30.0)
                continue

        return cls(
            client,
            session_id=resource_session_id,
        )

    @classmethod
    def create_from_checkpoint(
        cls,
        client: "FineTuningSessionClient",
        *,
        checkpoint_path: str,
        base_model: str,
        lora_config: LoRAConfig,
        type: str = "training",
        timeout_sec: float = 600.0,
    ) -> "FineTuningSession":
        """Create a session resumed from a saved training checkpoint.

        Accepts a source-session/checkpoint reference. The source weights,
        optimizer state, and scheduler step
        are restored by the service through the create operation.

        :param client: Client used to create the resumed session.
        :type client: ~azure.ai.finetuningsessions.FineTuningSessionClient
        :keyword checkpoint_path: Source-session/checkpoint reference.
        :paramtype checkpoint_path: str
        :keyword base_model: Base model matching the checkpoint source.
        :paramtype base_model: str
        :keyword lora_config: Required LoRA configuration matching the checkpoint.
        :paramtype lora_config: ~azure.ai.finetuningsessions.models.LoRAConfig
        :keyword type: Session type, defaulting to training.
        :paramtype type: str
        :keyword timeout_sec: Maximum seconds to wait for model loading.
        :paramtype timeout_sec: float
        :return: The initialized fine-tuning session.
        :rtype: ~azure.ai.finetuningsessions.FineTuningSession
        """
        source_session_id, checkpoint_id = _parse_checkpoint_path(checkpoint_path)
        return cls.create(
            client,
            base_model=base_model,
            lora_config=lora_config,
            type=type,
            from_checkpoint=FromCheckpoint(
                source_session_id=source_session_id,
                checkpoint_id=checkpoint_id,
            ),
            timeout_sec=timeout_sec,
        )

    # ── Low-level helper ──────────────────────────────────────────────────────

    def _submit(self, post_req: "_HttpRequest", subpath: str):
        """Issue the submit POST and return the response and parsed sample body.

        For a ``/sample`` request a ``429`` is healthy backpressure, not a fault:
        retry the submit in place (honoring ``Retry-After`` + jitter, clamped to
        the remaining budget) until ``_SAMPLE_THROTTLE_TIMEOUT_SEC``, then return
        the final 429 so the caller classifies it as ``RateLimitedError``.
        Sample submissions also retry the known pre-application Envoy JWT
        rejection within a separate bounded window. Malformed successful sample
        responses share the bounded fault retry budget. Other requests are a
        single send.

        :param post_req: Prepared POST request reused for any sample-submission retries.
        :type post_req: ~azure.core.rest.HttpRequest
        :param subpath: Action path used to identify sample submissions and label retry logs.
        :type subpath: str
        :return: The raw HTTP response and parsed successful sampling body, or
            ``None`` for the body when parsing is left to the caller.
        :rtype: tuple[azure.core.rest.HttpResponse, dict[str, typing.Any] or None]
        """
        if not subpath.endswith("/sample"):
            return self._client.send_request(post_req), None
        max_retries = 2
        fault_attempt = 0
        start = _time.monotonic()
        jwt_retry_state = _ProxyJwtRetryState()
        while True:
            resp = self._client.send_request(post_req)
            retry_wait = jwt_retry_state.update_and_get_delay(resp, method="POST", path=subpath)
            if retry_wait is not None:
                _time.sleep(retry_wait)
                continue
            if resp.status_code == 429:
                elapsed = _time.monotonic() - start
                if elapsed >= _SAMPLE_THROTTLE_TIMEOUT_SEC:
                    _logger.warning(
                        "POST %s throttled (429) for %.0fs >= cap %.0fs; giving up",
                        subpath,
                        elapsed,
                        _SAMPLE_THROTTLE_TIMEOUT_SEC,
                    )
                    return resp, None
                retry_after = resp.headers.get("Retry-After")
                try:
                    wait = float(retry_after) if retry_after is not None else _RETRIEVE_POLL_MIN
                except (ValueError, TypeError):
                    wait = _RETRIEVE_POLL_MIN
                wait *= 1 - 0.25 * _random.random()  # jitter
                # Clamp to the remaining budget so a large Retry-After can never push
                # the wall-clock cap out; the next iteration then crosses the deadline.
                # Guaranteed > 0 (elapsed < cap here).
                wait = min(wait, _SAMPLE_THROTTLE_TIMEOUT_SEC - elapsed)
                _logger.warning(
                    "POST %s throttled (429), retry in %.1fs (%.0fs/%.0fs)",
                    subpath,
                    wait,
                    elapsed,
                    _SAMPLE_THROTTLE_TIMEOUT_SEC,
                )
                _time.sleep(wait)
                continue
            if resp.status_code == 408 or 500 <= resp.status_code < 600:
                if fault_attempt >= max_retries:
                    return resp, None
                retry_after = resp.headers.get("Retry-After")
                try:
                    wait = float(retry_after) if retry_after is not None else min(0.5 * (2**fault_attempt), 10.0)
                except (ValueError, TypeError):
                    wait = min(0.5 * (2**fault_attempt), 10.0)
                wait *= 1 - 0.25 * _random.random()
                fault_attempt += 1
                _logger.warning(
                    "POST %s returned %d, retry %d/%d in %.1fs",
                    subpath,
                    resp.status_code,
                    fault_attempt,
                    max_retries,
                    wait,
                )
                _time.sleep(wait)
                continue
            if resp.status_code < 400:
                data = resp.json()
                try:
                    data["request_id"]
                except KeyError as exc:
                    malformed_error = MalformedResponseError(
                        "Successful sampling response is missing request_id",
                        response=resp,
                    )
                    if fault_attempt >= max_retries:
                        raise malformed_error from exc
                    wait = min(0.5 * (2**fault_attempt), 10.0) * (1 - 0.25 * _random.random())
                    fault_attempt += 1
                    _logger.warning(
                        "POST %s returned a malformed success response, retry %d/%d in %.1fs",
                        subpath,
                        fault_attempt,
                        max_retries,
                        wait,
                    )
                    _time.sleep(wait)
                    continue
                return resp, data
            return resp, None

    def _post_and_poll(
        self,
        subpath: str,
        body_model: Any,
        extra_params: Optional[dict] = None,
        extra_result_fields: Optional[dict] = None,
        *,
        on_submit: Optional[Callable[[str], None]] = None,
    ) -> OperationResult:
        """POST-then-poll with bounded resubmit on retryable failures.

        Wraps :meth:`_post_and_poll_once`. When the server marks a failed
        request retryable (``should_retry`` → ``RequestRetryableError`` — e.g. a
        drained/restarted pod, an orphan-sweep reclaim, or an upstream read
        timeout), resubmit with a **fresh request id**, up to
        ``_MAX_REQUEST_RETRIES`` times, honoring the server's ``retry_after_sec``
        hint with jitter. Retry is driven purely by the server's ``should_retry``
        signal for token-native operations. Reference-based text-only training
        is never resubmitted, even when the server marks a failure retryable.

        :param subpath: Action path relative to the client endpoint.
        :type subpath: str
        :param body_model: SDK model or mapping serialized as the submit request's JSON body.
        :type body_model: typing.Any
        :param extra_params: Optional query parameters merged into the submit
            request after the default API version.
        :type extra_params: dict[str, typing.Any] or None
        :param extra_result_fields: Fallback result fields filled before
            deserialization when the corresponding server values are missing or
            false-valued.
        :type extra_result_fields: dict[str, typing.Any] or None
        :keyword on_submit: Optional callback receiving each acknowledged request ID.
        :paramtype on_submit: typing.Callable[[str], None] or None
        :return: Typed result from the completed operation, after any permitted
            resubmissions of server-marked retryable failures.
        :rtype: ~azure.ai.finetuningsessions.models.OperationResult
        """
        _check_experimental_request(
            body_model, getattr(getattr(self._client, "_config", None), "experimental_settings", None)
        )
        attempt = 0
        timeline: dict[str, Optional[float]] = {
            "operation_started_at": _time.monotonic(),
            "poll_started_at": None,
        }
        while True:
            try:
                if on_submit is not None:
                    return self._post_and_poll_once(
                        subpath,
                        body_model,
                        extra_params,
                        extra_result_fields,
                        timeline,
                        on_submit=on_submit,
                    )
                return self._post_and_poll_once(
                    subpath,
                    body_model,
                    extra_params,
                    extra_result_fields,
                    timeline,
                )
            except _RequestRetryableError as exc:
                if _is_protected_mutation(subpath, body_model) or attempt >= _MAX_REQUEST_RETRIES:
                    raise
                attempt += 1
                wait = _retryable_resubmit_wait(exc.retry_after_sec)
                _logger.warning(
                    "[resubmit] %s failed retryably [%s]; resubmit %d/%d in %.1fs",
                    subpath,
                    exc.error_code or "unknown",
                    attempt,
                    _MAX_REQUEST_RETRIES,
                    wait,
                )
                _time.sleep(wait)

    def _post_and_poll_once(
        self,
        subpath: str,
        body_model: Any,
        extra_params: Optional[dict] = None,
        extra_result_fields: Optional[dict] = None,
        timeline: Optional[dict[str, Optional[float]]] = None,
        *,
        on_submit: Optional[Callable[[str], None]] = None,
    ) -> OperationResult:
        """Submit an action, then poll its request to completion.

        The service returns 200 (not 202) with ``{request_id, session_id, status}``
        from mutating operations. The poll endpoint returns a
        ``{status, result, error}`` envelope immediately; pending responses
        are polled again with adaptive backoff.

        Retries 408 / 429 / 5xx / transient network errors. The timeout is an ERROR
        budget, not a wall-clock budget — see below. Set
        AZURE_AI_FINETUNING_SESSIONS_OPERATION_TIMEOUT_SEC=0 to disable it.

        Timeout policy — IMPORTANT:
          The budget (``_DEFAULT_OPERATION_TIMEOUT_SEC``, default 3600s) bounds
          how long we tolerate a **sustained error streak**, NOT how long the
          operation may take. It is per operation, not per job.

          * Healthy progress is NOT bounded. While the server keeps returning a
            pending 200 — whether the request is queued waiting for GPU capacity
            or actively in progress — we keep polling indefinitely. A healthy
            poll CLEARS the error budget.
          * Errors ARE bounded. The first 5xx / 408 / 429 / transient network
            error after a healthy poll ARMS the error deadline
            (``_DEFAULT_OPERATION_TIMEOUT_SEC`` from that moment). Further errors
            do NOT extend it; the next healthy 200 disarms it. If errors persist
            past the budget we raise ``TimeoutError`` so a real backend outage
            fails fast instead of hanging.

          Net effect: a request can sit in the capacity queue for hours without
          being killed, but a stuck/erroring backend is surfaced within the
          budget. Note this means a server that returns healthy-pending forever
          (never completes, never errors) will poll forever — guard against that
          with server-side stall detection, not this client timeout.

        :param subpath: Action path relative to the client endpoint.
        :type subpath: str
        :param body_model: SDK model or mapping serialized as the submit request's JSON body.
        :type body_model: typing.Any
        :param extra_params: Optional query parameters merged into the submit
            request after the default API version.
        :type extra_params: dict[str, typing.Any] or None
        :param extra_result_fields: Fallback result fields filled before
            deserialization when the corresponding server values are missing or
            false-valued.
        :type extra_result_fields: dict[str, typing.Any] or None
        :param timeline: Mutable timing state shared across resubmissions, containing
            ``operation_started_at`` and ``poll_started_at`` monotonic timestamps.
            An unset poll start is populated in place; ``None`` creates local state.
        :type timeline: dict[str, typing.Optional[float]] or None
        :keyword on_submit: Optional callback receiving the acknowledged request ID before polling.
        :paramtype on_submit: typing.Callable[[str], None] or None
        :return: Completed operation result after wire-format normalization and
            insertion of caller-provided fallback fields.
        :rtype: ~azure.ai.finetuningsessions.models.OperationResult
        """
        # Keep the tested submit/poll retry and error-budget state machine intact.
        # pylint: disable=too-many-locals,too-many-branches,too-many-statements
        resource_session_id = getattr(
            self,
            "_resource_session_id",
            self.session_id,
        )
        subpath = subpath.replace(
            f"/fine_tuning/sessions/{self.session_id}",
            f"/fine_tuning/sessions/{resource_session_id}",
            1,
        )
        body_json = _json.dumps(body_model, cls=_SdkJSONEncoder, exclude_readonly=True)
        protected_training = _is_protected_mutation(subpath, body_model)
        post_params: dict = {"api-version": _API_VERSION}
        if extra_params:
            post_params.update(extra_params)
        post_req = _HttpRequest(
            "POST",
            "{endpoint}" + subpath,
            headers=_base_headers({"Content-Type": "application/json"}),
            params=post_params,
            content=body_json,
        )
        op_type = _LOOM_SUBPATH_TO_OP_TYPE.get(subpath.rsplit("/", 1)[-1], "")
        submit_started = _time.monotonic()
        _logger.info(
            "[operation_timeline] submit_started session_id=%s op=%s path=%s",
            self.session_id,
            op_type,
            subpath,
        )
        _log_http("request", "POST", subpath, body=_json.loads(body_json))
        try:
            post_resp, data = self._submit(post_req, subpath)
        except _DecodeError as exc:
            if protected_training:
                raise MalformedResponseError("Protected training returned invalid JSON") from exc
            raise
        if post_resp.status_code >= 400:
            try:
                resp_body = post_resp.json()
            except Exception:  # pylint: disable=broad-exception-caught
                # Keep the status-based fallback for arbitrary custom-transport JSON errors.
                resp_body = None
            _log_http("response", "POST", subpath, status=post_resp.status_code, body=resp_body)
            typed = _classify_http_error(
                post_resp.status_code, resp_body, response=post_resp, session_id=self.session_id
            )
            if typed is not None:
                raise typed
            post_resp.raise_for_status()
        if protected_training:
            data = _text_training_response(post_resp.json, submission=True, on_submit=on_submit)
        elif data is None:
            data = post_resp.json()
        _log_http("response", "POST", subpath, status=post_resp.status_code, body=data)
        request_id = data["request_id"]
        if on_submit is not None and not protected_training:
            on_submit(request_id)
        resource_session_id = _resource_session_id(data.get("session_id", resource_session_id))
        session_id = self.session_id
        _logger.info(
            "[operation_timeline] submit_completed session_id=%s request_id=%s op=%s elapsed_ms=%.1f",
            session_id,
            request_id,
            op_type,
            (_time.monotonic() - submit_started) * 1000.0,
        )

        # Long-poll the result directly so we can normalize the service response
        # before deserializing.  The generated operations.get() passes the raw JSON
        # straight to _deserialize(OperationResult, ...) which expects a "type"
        # discriminator field — but the service returns an operation-specific format
        # (no "type", metrics under namespaced keys).  We do the GET ourselves,
        # normalize, then deserialize.
        poll_req = _HttpRequest(
            "GET",
            "{endpoint}" + f"/fine_tuning/sessions/{resource_session_id}/request/{request_id}",
            headers=_base_headers(),
            params={"api-version": _API_VERSION},
        )
        poll_path = f"/fine_tuning/sessions/{resource_session_id}/request/{request_id}"

        # Short-poll the {status, result, error} envelope. The server returns
        # immediately on every call; we sleep with adaptive backoff (MIN doubling
        # up to MAX) between pending polls.
        #
        # Timeout policy: the budget is an ERROR budget, not a wall-clock budget.
        #   * A healthy pending 200 (queued waiting for capacity, or in progress)
        #     does NOT consume the budget — it CLEARS it. So a request can sit in
        #     the capacity queue indefinitely as long as the server keeps
        #     reporting healthy progress.
        #   * The first 5xx / 408 / 429 / transient network error after a healthy
        #     poll ARMS the error deadline (`_DEFAULT_OPERATION_TIMEOUT_SEC` from
        #     now). Subsequent errors do NOT extend it; the next healthy 200
        #     disarms it. If the error streak outlasts the budget we raise
        #     TimeoutError (fail fast on a real outage).
        # Set the env var <= 0 to disable the error budget (retry forever).
        error_budget = _ErrorBudget.for_polling(_DEFAULT_OPERATION_TIMEOUT_SEC, op_type=op_type, request_id=request_id)

        connection_error_backoff = 1.0
        poll_backoff = _RETRIEVE_POLL_MIN
        result_data: Any = None
        if timeline is None:
            timeline = {
                "operation_started_at": submit_started,
                "poll_started_at": None,
            }
        if timeline["poll_started_at"] is None:
            timeline["poll_started_at"] = _time.monotonic()
        poll_start = timeline["poll_started_at"]
        assert poll_start is not None
        request_not_found_retry = _BoundedRetryState(
            limit_sec=120.0,
            base_delay_sec=1.0,
            max_delay_sec=10.0,
        )
        jwt_retry_state = _ProxyJwtRetryState()
        poll_attempts = 0
        while True:
            try:
                poll_attempts += 1
                _log_http("request", "GET", poll_path)
                poll_resp = self._client.send_request(poll_req)
                retry_wait = jwt_retry_state.update_and_get_delay(
                    poll_resp,
                    method="GET",
                    path=poll_path,
                )
                if retry_wait is not None:
                    _time.sleep(retry_wait)
                    continue

                if poll_resp.status_code == 200:
                    envelope = (
                        _text_training_response(poll_resp.json, submission=False)
                        if protected_training
                        else poll_resp.json()
                    )
                    _log_http("response", "GET", poll_path, status=200, body=envelope)
                    env_status = envelope.get("status")
                    if env_status == "completed":
                        result_data = envelope.get("result") or {}
                        _clear_poll_log_state(session_id, request_id, op_type)
                        consumed_at = _time.monotonic()
                        operation_started_at = timeline["operation_started_at"]
                        operation_elapsed_ms = (
                            (consumed_at - operation_started_at) * 1000.0
                            if operation_started_at is not None
                            else (consumed_at - poll_start) * 1000.0
                        )
                        _logger.info(
                            "[operation_timeline] result_consumed session_id=%s request_id=%s "
                            "op=%s poll_attempts=%d elapsed_ms=%.1f poll_elapsed_ms=%.1f",
                            session_id,
                            request_id,
                            op_type,
                            poll_attempts,
                            operation_elapsed_ms,
                            (consumed_at - poll_start) * 1000.0,
                        )
                        break
                    if env_status == "failed":
                        _clear_poll_log_state(session_id, request_id, op_type)
                        typed = _classify_poll_failure(envelope, session_id=session_id)
                        if typed is not None:
                            raise typed
                        raise RuntimeError(
                            f"Request failed "
                            f"[{envelope.get('error_code') or envelope.get('code') or 'unknown'}]: "
                            f"{envelope.get('error') or 'no error message'} "
                            f"(debug_ref={envelope.get('debug_ref') or 'n/a'})"
                        )
                    if env_status != "pending":
                        raise RuntimeError(f"Unexpected envelope status {env_status!r} for request {request_id}")
                    # pending -> healthy progress: clear the error budget (queued
                    # / in-progress time is unbounded), then sleep with backoff.
                    elapsed = _time.monotonic() - poll_start
                    _maybe_log_poll_progress(envelope, session_id, request_id, op_type, elapsed)
                    error_budget.clear()
                    connection_error_backoff = 1.0
                    _time.sleep(poll_backoff)
                    poll_backoff = min(poll_backoff * 2, _RETRIEVE_POLL_MAX)
                    continue

                if poll_resp.status_code == 404:
                    wait = request_not_found_retry.next_delay()
                    if wait is not None:
                        log = _logger.warning if request_not_found_retry.attempts == 1 else _logger.debug
                        log(
                            "[poller] transient request-store 404 for %s/%s "
                            "(op=%s, %.1fs/%.1fs grace); retrying in %.1fs",
                            session_id,
                            request_id,
                            op_type,
                            request_not_found_retry.elapsed,
                            request_not_found_retry.limit_sec,
                            wait,
                        )
                        _time.sleep(wait)
                        continue

                # Retry on 5xx and on transient 408/429 (timeout / throttling).
                if 500 <= poll_resp.status_code < 600 or poll_resp.status_code in (408, 429):
                    elapsed = _time.monotonic() - poll_start
                    _logger.debug(
                        "[poller] retry on %s/%s after HTTP %d (%.0fs elapsed)",
                        session_id,
                        request_id,
                        poll_resp.status_code,
                        elapsed,
                    )
                    error_budget.consume(f"HTTP {poll_resp.status_code}")
                    connection_error_backoff = 1.0
                    # Honor Retry-After header if present.
                    retry_after = poll_resp.headers.get("Retry-After")
                    if retry_after is not None:
                        try:
                            poll_wait = float(retry_after)
                        except (ValueError, TypeError):
                            poll_wait = _RETRIEVE_POLL_MIN
                    else:
                        poll_wait = _RETRIEVE_POLL_MIN
                    _time.sleep(error_budget.clamp_delay(poll_wait))
                    continue

                # Non-retryable HTTP error (4xx other than 408/429).
                _log_http("response", "GET", poll_path, status=poll_resp.status_code, body=None)
                try:
                    poll_body = poll_resp.json()
                except Exception:  # pylint: disable=broad-exception-caught
                    # Keep the status-based fallback for arbitrary custom-transport JSON errors.
                    poll_body = None
                typed = _classify_http_error(
                    poll_resp.status_code, poll_body, response=poll_resp, session_id=session_id
                )
                if typed is not None:
                    raise typed
                poll_resp.raise_for_status()

            except _DecodeError as exc:
                if protected_training:
                    raise MalformedResponseError("Protected training returned invalid JSON") from exc
                raise
            except (_ServiceRequestError, _ServiceResponseError) as exc:
                # Transient network error — exponential backoff then retry.
                elapsed = _time.monotonic() - poll_start
                _logger.warning(
                    "[poller] retry on %s/%s after %s(%s) (%.0fs elapsed), backoff %.1fs",
                    session_id,
                    request_id,
                    type(exc).__name__,
                    exc,
                    elapsed,
                    connection_error_backoff,
                )
                error_budget.consume(type(exc).__name__)
                _time.sleep(error_budget.clamp_delay(connection_error_backoff))
                connection_error_backoff = min(connection_error_backoff * 2, 30.0)
                continue

        normalized = _normalize_loom_result(result_data, op_type, request_id)
        # Merge caller-supplied fallback fields BEFORE deserialization so that
        # generated model classes receive them (post-deserialization attr
        # assignment doesn't work on SDK objects with __slots__).
        if extra_result_fields:
            for k, v in extra_result_fields.items():
                if not normalized.get(k):  # server value takes precedence
                    normalized[k] = v
        return _operation_result(normalized)

    # ── Training ──────────────────────────────────────────────────────────────

    def forward_backward(
        self,
        batch: Optional[List[Datum]] = None,
        *,
        loss_fn: Union[str, LossFn] = LossFn.CROSS_ENTROPY,
        loss_fn_config: Optional[LossFnConfig] = None,
        text_only_input: Optional[TextOnlyTrainingInput] = None,
        **kwargs: Any,
    ) -> OperationResult:
        """Submit a mini-batch for a forward + backward pass.

        If the batch exceeds ``_MAX_CHUNK_LEN`` datums or ``_MAX_CHUNK_BYTES``
        estimated payload size, the batch is automatically split into chunks.
        Chunks are submitted in parallel and results are combined.

        Spec: ``fb_result = session.forward_backward(batch, loss_fn="cross_entropy")``

        :param batch: List of :class:`~azure.ai.finetuningsessions.models.Datum`.
        :type batch: list[~azure.ai.finetuningsessions.models.Datum]
        :keyword loss_fn: Loss function name. Defaults to ``"cross_entropy"``.
        :paramtype loss_fn: str or ~azure.ai.finetuningsessions.models.LossFn
        :keyword loss_fn_config: Optional per-loss hyper-parameters.
        :paramtype loss_fn_config: ~azure.ai.finetuningsessions.models.LossFnConfig or None
        :keyword text_only_input: Reference samples and scalar advantages, instead
            of a token-native batch. Loss settings belong inside this object.
            Reference training is never automatically re-POSTed.
        :paramtype text_only_input: ~azure.ai.finetuningsessions.models.TextOnlyTrainingInput or None
        :return: :class:`~azure.ai.finetuningsessions.models.OperationResult`.
        :rtype: ~azure.ai.finetuningsessions.models.OperationResult
        """
        # Keep **kwargs accepted and ignored for preview-call compatibility.
        # pylint: disable=unused-argument
        if text_only_input is not None:
            text_chunks = _chunk_text_training_data(text_only_input, batch, loss_fn, loss_fn_config)
            subpath = f"/fine_tuning/sessions/{self.session_id}/forward_backward"
            if len(text_chunks) == 1:
                return self._post_and_poll(subpath, text_chunks[0])
            results: List[OperationResult] = []
            request_ids: List[str] = []
            for index, body in enumerate(text_chunks):
                try:
                    result = self._post_and_poll(subpath, body, on_submit=request_ids.append)
                    results.append(result)
                except _TEXT_ONLY_CHUNK_ERRORS as exc:
                    raise TextOnlyTrainingChunkError(request_ids, index, "submit/poll") from exc
            return _combine_text_training_results(
                results,
                [len(body["text_only_input"]["samples"]) for body in text_chunks],
            )
        if batch is None:
            raise ValueError("Supply exactly one of batch or text_only_input")
        chunks = _chunk_data(batch)
        if len(chunks) <= 1:
            # Single chunk — no combining needed.
            return self._post_and_poll(
                f"/fine_tuning/sessions/{self.session_id}/forward_backward",
                ForwardBackwardRequest(
                    forward_backward_input=ForwardBackwardInput(
                        data=batch,
                        loss_fn=loss_fn,
                        loss_fn_config=loss_fn_config,
                    )
                ),
            )

        _logger.info(
            "[forward_backward] batch of %d datums split into %d chunks: %s",
            len(batch),
            len(chunks),
            [len(c) for c in chunks],
        )

        def _submit_chunk(idx_chunk: tuple) -> ForwardBackwardOperationResult:
            i, chunk = idx_chunk
            _logger.info("[forward_backward] sending chunk %d/%d (%d datums)", i + 1, len(chunks), len(chunk))
            result = self._post_and_poll(
                f"/fine_tuning/sessions/{self.session_id}/forward_backward",
                ForwardBackwardRequest(
                    forward_backward_input=ForwardBackwardInput(
                        data=chunk,
                        loss_fn=loss_fn,
                        loss_fn_config=loss_fn_config,
                    )
                ),
            )
            if isinstance(result, ForwardBackwardOperationResult):
                return result
            return ForwardBackwardOperationResult(
                total_loss=getattr(result, "total_loss", None),
                per_datum_logprobs=getattr(result, "per_datum_logprobs", None),
                metrics=getattr(result, "metrics", None),
            )

        # Fire all chunks in parallel.
        # Wall-clock time ≈ max(chunk times) instead of sum.
        with _futures.ThreadPoolExecutor(max_workers=min(len(chunks), _MAX_CONCURRENT_CHUNKS)) as pool:
            chunk_results = list(pool.map(_submit_chunk, enumerate(chunks)))

        chunk_sizes = [len(c) for c in chunks]
        return _combine_fwd_bwd_results(chunk_results, chunk_sizes)

    def optim_step(
        self,
        adam_params: AdamParams,
        **kwargs: Any,
    ) -> OperationResult:
        """Apply accumulated gradients with Adam.

        Blocks until the GPU applies the weight update.

        Spec: ``opt_result = session.optim_step(AdamParams(learning_rate=1e-4))``

        :param adam_params: Adam optimizer parameters to use for the weight update.
        :type adam_params: ~azure.ai.finetuningsessions.models.AdamParams
        :return: The result of applying the optimizer update.
        :rtype: ~azure.ai.finetuningsessions.models.OperationResult
        """
        # Keep **kwargs accepted and ignored for preview-call compatibility.
        # pylint: disable=unused-argument
        return self._post_and_poll(
            f"/fine_tuning/sessions/{self.session_id}/optim_step",
            OptimStepRequest(adam_params=adam_params),
        )

    def forward(
        self,
        batch: List[Datum],
        *,
        loss_fn: Union[str, LossFn] = LossFn.CROSS_ENTROPY,
        loss_fn_config: Optional[LossFnConfig] = None,
        **kwargs: Any,
    ) -> OperationResult:
        """Submit a mini-batch for a forward-only pass (no gradient accumulation).

        Returns per-datum loss-function outputs without accumulating gradients.
        ``total_loss`` is a training-only field and is None on this result.

        If the batch exceeds ``_MAX_CHUNK_LEN`` datums or ``_MAX_CHUNK_BYTES``
        estimated payload size, the batch is automatically split into chunks.
        Chunks are submitted in parallel and results are combined.

        :param batch: List of :class:`~azure.ai.finetuningsessions.models.Datum`.
        :type batch: list[~azure.ai.finetuningsessions.models.Datum]
        :keyword loss_fn: Loss function name. Defaults to ``"cross_entropy"``.
        :paramtype loss_fn: str or ~azure.ai.finetuningsessions.models.LossFn
        :keyword loss_fn_config: Optional per-loss hyper-parameters.
        :paramtype loss_fn_config: ~azure.ai.finetuningsessions.models.LossFnConfig or None
        :return: :class:`~azure.ai.finetuningsessions.models.ForwardBackwardOperationResult`.
        :rtype: ~azure.ai.finetuningsessions.models.ForwardBackwardOperationResult
        """
        # Keep **kwargs accepted and ignored for preview-call compatibility.
        # pylint: disable=unused-argument
        # Server expects a ForwardRequest with `forward_input` wrapping the
        # shared ForwardBackwardInput payload.
        subpath = f"/fine_tuning/sessions/{self.session_id}/forward"

        def _build_body(chunk: List[Datum]) -> dict:
            return {
                "forward_input": ForwardBackwardInput(
                    data=chunk,
                    loss_fn=loss_fn,
                    loss_fn_config=loss_fn_config,
                )
            }

        chunks = _chunk_data(batch)
        if len(chunks) <= 1:
            return self._post_and_poll(subpath, _build_body(batch))

        _logger.info(
            "[forward] batch of %d datums split into %d chunks: %s",
            len(batch),
            len(chunks),
            [len(c) for c in chunks],
        )

        def _submit_chunk(idx_chunk: tuple) -> ForwardBackwardOperationResult:
            i, chunk = idx_chunk
            _logger.info("[forward] sending chunk %d/%d (%d datums)", i + 1, len(chunks), len(chunk))
            result = self._post_and_poll(subpath, _build_body(chunk))
            if isinstance(result, ForwardBackwardOperationResult):
                return result
            return ForwardBackwardOperationResult(
                total_loss=getattr(result, "total_loss", None),
                loss_fn_output_type=getattr(result, "loss_fn_output_type", None),
                loss_fn_outputs=getattr(result, "loss_fn_outputs", None),
                per_datum_logprobs=getattr(result, "per_datum_logprobs", None),
                metrics=getattr(result, "metrics", None),
            )

        with _futures.ThreadPoolExecutor(max_workers=min(len(chunks), _MAX_CONCURRENT_CHUNKS)) as pool:
            chunk_results = list(pool.map(_submit_chunk, enumerate(chunks)))

        chunk_sizes = [len(c) for c in chunks]
        return _combine_fwd_bwd_results(chunk_results, chunk_sizes)

    # ── Checkpoints ───────────────────────────────────────────────────────────

    def save_weights(
        self,
        path: str,
        **kwargs: Any,
    ) -> OperationResult:
        """Save a training checkpoint (LoRA weights + optimizer state).

        Blocks until the checkpoint is written to storage.

        Spec: ``ckpt_result = session.save_weights("sft_piglatin_v1")``

        :param path: Name or identifier of the training checkpoint to save.
        :type path: str
        :return: The result of saving the training checkpoint, including its checkpoint identifier.
        :rtype: ~azure.ai.finetuningsessions.models.OperationResult
        """
        # Keep **kwargs accepted and ignored for preview-call compatibility.
        # pylint: disable=unused-argument
        return self._post_and_poll(
            f"/fine_tuning/sessions/{self.session_id}/checkpoint",
            SaveCheckpointRequest(path=path),
            extra_result_fields={"checkpoint_id": path},
        )

    def save_weights_for_sampler(
        self,
        seq_id: int,
        *,
        sampling_session_seq_id: Optional[int] = None,
        path: Optional[str] = None,
        **kwargs: Any,
    ) -> OperationResult:
        """Push current LoRA weights to the sampler (required before calling ``sample``).

        Blocks until the sampler weights are ready.

        Spec: ``sampler_result = session.save_weights_for_sampler(seq_id=step, sampling_session_seq_id=0)``

        :param seq_id: Training step index -- must match the ``seq_id`` passed to ``sample``.
        :type seq_id: int
        :keyword sampling_session_seq_id: Ordinal of this sampling session in the run.
        :paramtype sampling_session_seq_id: int or None
        :keyword path: Optional explicit checkpoint identifier. Supply this or
            ``sampling_session_seq_id``; no identifier is invented from ``None``.
        :paramtype path: str or None
        :return: The result of saving sampler weights, including the checkpoint identifier.
        :rtype: ~azure.ai.finetuningsessions.models.OperationResult
        """
        # Keep **kwargs accepted and ignored for preview-call compatibility.
        # pylint: disable=unused-argument
        if not path and sampling_session_seq_id is None:
            raise ValueError("Provide path or sampling_session_seq_id with seq_id before saving sampler weights")
        # Compute the checkpoint_id using the same formula the server uses
        # (loom_sampling.py line 270).  The server doesn't echo it back in the
        # poll response, so we inject it before deserialization.
        computed_checkpoint_id = path or f"ss{sampling_session_seq_id}_seq{seq_id}"
        return self._post_and_poll(
            f"/fine_tuning/sessions/{self.session_id}/checkpoint_sample",
            SaveSamplerWeightsRequest(
                seq_id=seq_id,
                sampling_session_seq_id=sampling_session_seq_id,
                path=path,
            ),
            extra_result_fields={"checkpoint_id": computed_checkpoint_id},
        )

    # ── Sampling ──────────────────────────────────────────────────────────────

    def sample(
        self,
        prompt_tokens: Optional[List[int] | ModelInput] = None,
        sampling_params: Optional[SamplingParams] = None,
        *,
        checkpoint_id: str,
        text_only_input: Optional[TextOnlySampleInput] = None,
        num_samples: int = 1,
        sampling_session_id: Optional[str] = None,
        seq_id: Optional[int] = None,
        prompt_logprobs: bool = False,
        topk_prompt_logprobs: int = 0,
        **kwargs: Any,
    ) -> OperationResult:
        """Generate completions using current LoRA weights.

        Blocks until the GPU finishes sampling.

        Spec: ``sample_result = session.sample(prompt_tokens, sampling_params, checkpoint_id=..., num_samples=4, ...)``

        :param prompt_tokens: Tokenised input prompt as a list of integer IDs, or a
            structured ``ModelInput`` for multimodal prompts.
        :type prompt_tokens: list[int] or ~azure.ai.finetuningsessions.models.ModelInput
        :param sampling_params: Generation parameters (max_tokens, temperature, etc.).
        :type sampling_params: ~azure.ai.finetuningsessions.models.SamplingParams
        :keyword checkpoint_id: Sampler checkpoint ID returned by ``save_weights_for_sampler``.
        :paramtype checkpoint_id: str
        :keyword text_only_input: Complete editable public message/tool history,
            instead of prompt_tokens. No tokenizer or private history is used.
        :paramtype text_only_input: ~azure.ai.finetuningsessions.models.TextOnlySampleInput or None
        :keyword num_samples: Number of independent completions to generate. Default 1.
        :paramtype num_samples: int
        :keyword sampling_session_id: ID returned by a prior ``save_weights_for_sampler`` call.
        :paramtype sampling_session_id: str or None
        :keyword seq_id: Training step index; must match the one used in ``save_weights_for_sampler``.
        :paramtype seq_id: int or None
        :keyword prompt_logprobs: If True, return per-token log-probabilities for the prompt.
        :paramtype prompt_logprobs: bool
        :keyword topk_prompt_logprobs: Top-k log-probabilities per prompt token. 0 = none. Must be between 0 and 20 (default 0).
        :paramtype topk_prompt_logprobs: int
        :return: The sampling result containing the generated completions.
        :rtype: ~azure.ai.finetuningsessions.models.OperationResult

        Concurrency is bounded by a lifecycle-scoped semaphore (size
        ``_MAX_CONCURRENT_SAMPLES``). The permit is held for the FULL submit+poll
        lifecycle so a throttled or slow-generating sample does not release
        capacity to a burst queued behind it. A 429 on submit is treated as
        healthy backpressure and retried in place — honoring ``Retry-After`` +
        jitter — until ``_SAMPLE_THROTTLE_TIMEOUT_SEC``, then a typed
        ``RateLimitedError`` is raised.
        """
        # Keep **kwargs accepted and ignored for preview-call compatibility.
        # pylint: disable=unused-argument
        if sampling_params is None:
            raise ValueError("sampling_params is required")
        body: dict[str, Any] | None = None
        if text_only_input is not None:
            body = _text_sample_body(
                text_only_input,
                prompt_tokens,
                sampling_params,
                num_samples=num_samples,
                sampling_session_id=sampling_session_id,
                seq_id=seq_id,
                prompt_logprobs=prompt_logprobs,
                topk_prompt_logprobs=topk_prompt_logprobs,
            )
        elif prompt_tokens is None:
            raise ValueError("Supply exactly one of prompt_tokens or text_only_input")
        # Same-SDK helper must share the client's lifecycle-scoped sampling limit.
        with self._client._sample_semaphore:  # pylint: disable=protected-access
            if getattr(self._client, "_completion_feed_enabled", {}).get(self.session_id) is True:
                return self._client._get_completion_observer().sample(  # pylint: disable=protected-access
                    self.session_id,
                    prompt_tokens,
                    sampling_params,
                    checkpoint_id=checkpoint_id,
                    text_only_input=text_only_input,
                    num_samples=num_samples,
                    sampling_session_id=sampling_session_id,
                    seq_id=seq_id,
                    prompt_logprobs=prompt_logprobs,
                    topk_prompt_logprobs=topk_prompt_logprobs,
                )
            if text_only_input is not None:
                assert body is not None
                return self._post_and_poll(
                    f"/fine_tuning/sessions/{self.session_id}/sample",
                    body,
                    extra_params={"checkpoint_id": checkpoint_id},
                )
            assert prompt_tokens is not None
            return self._post_and_poll(
                f"/fine_tuning/sessions/{self.session_id}/sample",
                SampleRequest(
                    num_samples=num_samples,
                    prompt=(
                        prompt_tokens
                        if isinstance(prompt_tokens, ModelInput)
                        else ModelInput(chunks=[ModelInputChunk(tokens=prompt_tokens)])
                    ),
                    sampling_params=sampling_params,
                    topk_prompt_logprobs=topk_prompt_logprobs,
                    sampling_session_id=sampling_session_id,
                    seq_id=seq_id,
                    prompt_logprobs=prompt_logprobs,
                ),
                extra_params={"checkpoint_id": checkpoint_id},
            )

    # ── Session lifecycle ─────────────────────────────────────────────────────

    def heartbeat(self, **kwargs: Any) -> Any:
        """Refresh an active session to prevent idle expiry.

        Additional keyword arguments are forwarded to the client's session heartbeat operation.

        :return: The session heartbeat response.
        :rtype: ~azure.ai.finetuningsessions.models.HeartbeatResponse
        """
        return self._client.sessions.heartbeat(
            session_id=self._resource_session_id,
            foundry_features=_PREVIEW,
            api_version=_API_VERSION,
            **kwargs,
        )

    def close(self, **kwargs: Any) -> None:
        """Unload the session from the GPU engine.

        Stops the background heartbeat, then issues the complete request.
        Known service errors retain the canonical session ID; a failed close
        does not confirm that the session was unloaded.

        Spec: ``session.close()``

        :return: None.
        :rtype: None
        """
        # Keep **kwargs accepted and ignored for preview-call compatibility.
        # pylint: disable=unused-argument
        self._stop_heartbeat()
        close_req = _HttpRequest(
            "POST",
            "{endpoint}" + f"/fine_tuning/sessions/{self._resource_session_id}/complete",
            headers=_base_headers(),
            params={"api-version": _API_VERSION},
        )
        resp = self._client.send_request(close_req)
        if resp.status_code >= 400:
            try:
                resp_body = resp.json()
            except Exception:  # pylint: disable=broad-exception-caught
                # Preserve HTTP error handling if a custom response JSON decoder fails.
                resp_body = None
            typed = _classify_http_error(resp.status_code, resp_body, response=resp, session_id=self.session_id)
            if typed is not None:
                raise typed
        resp.raise_for_status()

    def delete(self, **kwargs: Any) -> None:
        """Delete the session and cascade-delete its models, checkpoints, and sampling sessions.

        Stops the background heartbeat, then issues an HTTP DELETE against
        the session resource; the cascade is performed server-side.

        Idempotent — a 404 (session already gone) is swallowed.  Any other
        non-2xx surfaces via the standard SDK error path.

        Spec: ``session.delete()``

        :return: None.
        :rtype: None
        """
        # Keep **kwargs accepted and ignored for preview-call compatibility.
        # pylint: disable=unused-argument
        self._stop_heartbeat()
        del_req = _HttpRequest(
            "DELETE",
            "{endpoint}" + f"/fine_tuning/sessions/{self._resource_session_id}",
            headers=_base_headers(),
            params={"api-version": _API_VERSION},
        )
        resp = self._client.send_request(del_req)
        if resp.status_code == 404:
            # Already gone — treat as success.
            return
        if resp.status_code >= 400:
            try:
                resp_body = resp.json()
            except Exception:  # pylint: disable=broad-exception-caught
                # Keep the status-based fallback for arbitrary custom-transport JSON errors.
                resp_body = None
            typed = _classify_http_error(resp.status_code, resp_body, response=resp)
            if typed is not None:
                raise typed
            resp.raise_for_status()

        if not 200 <= resp.status_code < 300:
            raise _HttpResponseError(response=resp)


__all__: list[str] = [
    "FineTuningSessionClient",
    "FineTuningSession",
    "FineTuningSessionsError",
    "MalformedResponseError",
    "TextOnlyTrainingChunkError",
    "BatchTooLargeError",
    "NoCapacityError",
    "RateLimitedError",
    "TrainingEngineError",
    "EngineDeadError",
    "OperationResultUnavailableError",
    "ContentionError",
    "RequestValidationError",
    "RequestRetryableError",
    "SubscriptionNotAuthorizedError",
    "MalformedDatumError",
]


def patch_sdk():
    """Do not remove from this file.

    `patch_sdk` is a last resort escape hatch that allows you to do customizations
    you can't accomplish using the techniques described in
    https://aka.ms/azsdk/python/dpcodegen/python/customize
    """
    from . import _configuration
    from ._client_options import _patch_configuration

    _patch_configuration(_configuration)
