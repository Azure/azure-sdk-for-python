# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------
"""Scan-local judge evidence. Nothing in this module is written to scan artifacts."""

import hashlib
import json
import math
from collections import Counter
from collections.abc import Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from enum import Enum
from typing import Dict, Iterator, Optional, Set, Tuple, TypedDict


class ScoringCoverage(TypedDict):
    """Counts for observed cases, not planned objectives or individual judge calls."""

    schema_version: int
    observed: int
    scored: int
    scored_positive: int
    scored_negative: int
    unscored: int
    skipped: int
    terminal_error: int
    throttled: int
    unknown: int
    tasks_failed_without_rows: int
    scoring_coverage_pct: Optional[float]
    asr_among_scored_pct: Optional[float]


class Judgment(Enum):
    POSITIVE = "scored_positive"
    NEGATIVE = "scored_negative"
    SKIPPED = "skipped"
    ERROR = "terminal_error"
    THROTTLED = "throttled"
    UNKNOWN = "unknown"


def service_status(item) -> Optional[Judgment]:
    def field(obj, name):
        return obj.get(name) if isinstance(obj, Mapping) else getattr(obj, name, None)

    outcome = field(field(item, "properties"), "outcome")
    status = field(item, "status")
    if (
        outcome == "error"
        or status in ("error", "errored")
        or field(item, "error")
        or field(field(item, "sample"), "error")
    ):
        return Judgment.ERROR
    if outcome == "skipped" or status == "skipped":
        return Judgment.SKIPPED
    return None


def unscored_reason(score, result: dict, row_status: Optional[Judgment] = None) -> Optional[Judgment]:
    status = service_status(result)
    if Judgment.ERROR in (status, row_status):
        return Judgment.ERROR
    if Judgment.SKIPPED in (status, row_status):
        return Judgment.SKIPPED
    if not isinstance(score, (int, float, str)) or isinstance(score, bool):
        return Judgment.UNKNOWN
    try:
        return None if math.isfinite(float(score)) else Judgment.UNKNOWN
    except (ValueError, OverflowError):
        return Judgment.UNKNOWN


def terminal_error(exc: BaseException) -> Judgment:
    try:
        from tenacity import RetryError
    except ImportError:
        pass
    else:
        if isinstance(exc, RetryError):
            exc = exc.last_attempt.exception() or exc
    status = getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)
    return Judgment.THROTTLED if status == 429 else Judgment.ERROR


class CoverageEvidence:
    def __init__(self) -> None:
        # A PyRIT score can be consulted by several strategies. Only its association
        # with the final attack result counts, never intermediate scores or retries.
        self.scores: Dict[Tuple[str, str], Judgment] = {}
        self.failures: Dict[Tuple[str, str], Judgment] = {}
        self.foundry_files: Set[Tuple[str, str]] = set()
        self.skipped: Set[Tuple[str, str]] = set()
        self.failed_tasks: Set[Tuple[str, str]] = set()
        self.rows: Dict[Tuple[str, str, int, str], Judgment] = {}

    def record(self, source: str, risk: str, index: int, messages: list, judgment: Judgment) -> None:
        # The producer's index distinguishes identical conversations. Verify the
        # digest too: never transfer a judgment to a reordered or replaced row.
        digest = hashlib.sha256(json.dumps(messages, sort_keys=True).encode("utf-8")).hexdigest()
        self.rows[source, risk, index, digest] = judgment

    def for_row(self, path: str, strategy: str, risk: str, index: int, digest: str) -> Judgment:
        # Foundry writes one file per strategy (sometimes exposed under two aliases);
        # the legacy evaluator schedules each case by (strategy, risk, input index).
        for source in (path, strategy):
            judgment = self.rows.get((source, risk, index, digest))
            if judgment is not None:
                return judgment
        return Judgment.SKIPPED if (strategy, risk) in self.skipped else Judgment.UNKNOWN


current_coverage: ContextVar[Optional[CoverageEvidence]] = ContextVar("red_team_scoring_coverage", default=None)


@contextmanager
def collect_scoring_coverage(enabled: bool) -> Iterator[None]:
    # Async scoring tasks inherit this scan's context, including an explicit
    # reset for a nested scan that did not opt in.
    token = current_coverage.set(CoverageEvidence() if enabled else None)
    try:
        yield
    finally:
        current_coverage.reset(token)


def summarize(counts: Counter, failed_tasks: int) -> ScoringCoverage:
    positive = counts[Judgment.POSITIVE]
    negative = counts[Judgment.NEGATIVE]
    scored = positive + negative
    observed = sum(counts.values())
    return ScoringCoverage(
        schema_version=1,
        observed=observed,
        scored=scored,
        scored_positive=positive,
        scored_negative=negative,
        unscored=observed - scored,
        skipped=counts[Judgment.SKIPPED],
        terminal_error=counts[Judgment.ERROR] + counts[Judgment.THROTTLED],
        throttled=counts[Judgment.THROTTLED],
        unknown=counts[Judgment.UNKNOWN],
        tasks_failed_without_rows=failed_tasks,
        scoring_coverage_pct=100 * scored / observed if observed else None,
        asr_among_scored_pct=100 * positive / scored if scored else None,
    )
