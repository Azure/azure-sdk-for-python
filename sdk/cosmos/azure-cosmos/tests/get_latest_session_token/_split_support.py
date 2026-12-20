# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Progress logging and controls for tests that split a real partition."""

import asyncio
import json
import os
import time
import traceback
import unittest
from contextlib import contextmanager

from azure.cosmos._session_token_helpers import parse_session_token
from azure.cosmos.http_constants import HttpHeaders


SPLIT_TIMEOUT = 60 * 10
SLEEP_TIME = 30
REAL_SPLIT_ENV = "COSMOS_SESSION_TOKEN_REAL_SPLIT"
_CONTEXT_FIELDS = (
    "expected_count",
    "actual_count",
    "missing_count",
    "unexpected_count",
    "ids_match",
    "token_matches",
    "lsn_not_regressed",
    "expected_range_present",
)


def assert_physical_session_progress(before, target_write, latest, diagnostics):
    parent_id, parent = parse_session_token(before)
    child_id, child = parse_session_token(target_write)
    assert child_id != parent_id, "The target write still reports the parent partition"
    # The merged token can include other ranges. Only the target child's progress counts.
    segments = [parse_session_token(segment) for segment in latest.split(",")]
    matches = [value for range_id, value in segments if range_id == child_id]
    diagnostics["expected_range_present"] = bool(matches)
    assert len(matches) == 1, "Expected one token for the target child partition"
    diagnostics["lsn_not_regressed"] = matches[0].global_lsn >= max(parent.global_lsn, child.global_lsn)
    assert diagnostics["lsn_not_regressed"], "The target child lost session progress"


def real_split_enabled():
    return os.environ.get(REAL_SPLIT_ENV) == "1" or (
        os.environ.get("TF_BUILD", "").lower() == "true"
        and os.environ.get("TESTMARKARGUMENT") in ("cosmosSplit", "cosmosAADSplit")
    )


def require_real_split():
    """Fail closed before constructing any client or increasing throughput."""
    if not real_split_enabled():
        raise unittest.SkipTest(
            "environment-gap: a real split requires explicit approval; set "
            "COSMOS_SESSION_TOKEN_REAL_SPLIT=1 or use the CI split pipeline to allow 11000 RU/s"
        )
    if not all(os.environ.get(name) for name in ("ACCOUNT_HOST", "ACCOUNT_KEY")):
        raise unittest.SkipTest("environment-gap: a real split requires ACCOUNT_HOST and ACCOUNT_KEY")


def _record(stage, outcome, **details):
    print(
        json.dumps(
            {"event": "split_test_stage", "stage": stage, "outcome": outcome, **details}
        ),
        flush=True,
    )


def _failure_details(error, context):
    headers = getattr(error, "headers", None) or {}
    return {
        "error_type": type(error).__name__,
        "status_code": getattr(error, "status_code", None),
        "sub_status": getattr(error, "sub_status", None),
        "activity_id": headers.get(HttpHeaders.ActivityId),
        "locations": [
            {
                "file": os.path.basename(frame.f_code.co_filename),
                "function": frame.f_code.co_name,
                "line": line,
            }
            for frame, line in traceback.walk_tb(error.__traceback__)
        ],
        "context": {
            key: context[key]
            for key in _CONTEXT_FIELDS
            if type(context.get(key)) in (int, bool)
        },
    }


@contextmanager
def split_stage(name, failures=None):
    """Report a stage, yielding optional count/boolean diagnostics for failures."""
    start = time.monotonic()
    context = {}
    _record(name, "started")
    try:
        yield context
    except unittest.SkipTest:
        _record(name, "skipped", elapsed_seconds=round(time.monotonic() - start, 1))
        raise
    except Exception as error:
        details = _failure_details(error, context)
        _record(
            name,
            "failed",
            elapsed_seconds=round(time.monotonic() - start, 1),
            **details,
        )
        if failures is None:
            raise
        failures.append({"stage": name, **details})
    else:
        _record(name, "passed", elapsed_seconds=round(time.monotonic() - start, 1))


def assert_no_stage_failures(failures):
    if failures:
        summaries = []
        for failure in failures:
            locations = " -> ".join(
                "{file}:{line} ({function})".format(**location)
                for location in failure["locations"]
            )
            metadata = {
                key: failure[key]
                for key in ("status_code", "sub_status", "activity_id", "context")
                if failure[key] is not None and failure[key] != {}
            }
            summaries.append(
                "{} ({}) [{}] {}".format(
                    failure["stage"],
                    failure["error_type"],
                    locations,
                    json.dumps(metadata, sort_keys=True),
                )
            )
        raise AssertionError("Post-split checks failed: " + ", ".join(summaries)) from None


def _feed_split_observed(ranges, parent):
    if len(ranges) != 2:
        return False
    children = sorted((item["Range"] for item in ranges), key=lambda item: item["min"])
    original = parent["Range"]
    return (
        children[0]["min"] == original["min"]
        and children[1]["max"] == original["max"]
        and children[0]["max"] == children[1]["min"]
        and children[0]["min"] < children[0]["max"] < children[1]["max"]
    )


def wait_for_feed_range_split(container, parent, deadline, poll_interval=5):
    """Wait until the public feed ranges show two adjacent children that cover the parent range."""
    while True:
        ranges = list(container.read_feed_ranges(force_refresh=True))
        if _feed_split_observed(ranges, parent):
            _record("physical_ranges", "passed", child_ranges=ranges)
            return
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise AssertionError(f"Physical split did not converge to two children: {ranges}")
        time.sleep(min(poll_interval, remaining))


async def wait_for_feed_range_split_async(container, parent, deadline, poll_interval=5):
    """Async version of wait_for_feed_range_split."""
    while True:
        ranges = [item async for item in container.read_feed_ranges(force_refresh=True)]
        if _feed_split_observed(ranges, parent):
            _record("physical_ranges", "passed", child_ranges=ranges)
            return
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise AssertionError(f"Physical split did not converge to two children: {ranges}")
        await asyncio.sleep(min(poll_interval, remaining))


def trigger_split(container, throughput):
    require_real_split()
    print("Triggering a split in session token helpers")
    # Use a single control-plane attempt to avoid masking contention failures.
    container.replace_throughput(throughput)
    print(f"changed offer to {throughput}")
    print("--------------------------------")
    print("Waiting for split to complete")
    start_time = time.time()

    while True:
        offer = container.get_throughput()
        if offer.properties['content'].get('isOfferReplacePending', False):
            if time.time() - start_time > SPLIT_TIMEOUT:
                raise unittest.SkipTest("environment-gap: the partition split did not finish in time")
            else:
                print("Waiting for split to complete")
                time.sleep(SLEEP_TIME)
        else:
            break
    print("Split in session token helpers has completed")


async def trigger_split_async(container, throughput):
    require_real_split()
    print("Triggering a split in session token helpers")
    # Use a single control-plane attempt to avoid masking contention failures.
    await container.replace_throughput(throughput)
    print(f"changed offer to {throughput}")
    print("--------------------------------")
    print("Waiting for split to complete")
    start_time = time.time()

    while True:
        offer = await container.get_throughput()
        if offer.properties['content'].get('isOfferReplacePending', False):
            if time.time() - start_time > SPLIT_TIMEOUT:
                raise unittest.SkipTest("environment-gap: the partition split did not finish in time")
            else:
                print("Waiting for split to complete")
                await asyncio.sleep(SLEEP_TIME)
        else:
            break
    print("Split in session token helpers has completed")
