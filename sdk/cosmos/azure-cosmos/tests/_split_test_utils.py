# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.

"""Shared data and diagnostics for grouped live split tests."""

import asyncio
import json
import os
import random
import time
import traceback
import unittest
import uuid
from collections import Counter
from contextlib import contextmanager

from azure.cosmos.http_constants import HttpHeaders


_CONTEXT_FIELDS = (
    "expected_count",
    "actual_count",
    "missing_count",
    "unexpected_count",
    "duplicate_count",
    "order_matches",
    "ids_match",
    "token_matches",
    "lsn_not_regressed",
    "expected_range_present",
)


def assert_change_feed_ids(actual_ids, expected_ids, diagnostics):
    """Check all expected changes exactly once, without cross-partition ordering."""
    actual = Counter(actual_ids)
    expected = Counter(expected_ids)
    diagnostics.update(
        expected_count=len(expected_ids),
        actual_count=len(actual_ids),
        missing_count=sum((expected - actual).values()),
        unexpected_count=sum((actual - expected).values()),
        duplicate_count=sum(count - 1 for count in actual.values() if count > 1),
        ids_match=actual == expected,
        order_matches=actual_ids == expected_ids,
    )
    if actual != expected:
        raise AssertionError("Change feed IDs differ from the expected multiset")


def create_item(hpk):
    if hpk:
        item = {
            'id': 'item' + str(uuid.uuid4()),
            'name': 'sample',
            'state': 'CA',
            'city': 'LA' + str(random.randint(1, 10)),
            'zipcode': '90001'
        }
    else:
        item = {
            'id': 'item' + str(uuid.uuid4()),
            'name': 'sample',
            'pk': 'A' + str(random.randint(1, 10))
        }
    return item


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


def _split_observed(ranges, parent):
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


def _timeout(ranges):
    return unittest.SkipTest(
        "Physical split did not converge to two child ranges; last ranges: {}".format(ranges)
    )


def wait_for_split_ranges(container, parent, deadline, poll_interval=5):
    """Wait until two child feed ranges together cover the parent feed range."""
    while True:
        ranges = list(container.read_feed_ranges(force_refresh=True))
        if _split_observed(ranges, parent):
            _record("physical_ranges", "passed", child_ranges=ranges)
            return
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise _timeout(ranges)
        time.sleep(min(poll_interval, remaining))


async def wait_for_split_ranges_async(container, parent, deadline, poll_interval=5):
    """Async counterpart of wait_for_split_ranges."""
    while True:
        ranges = [item async for item in container.read_feed_ranges(force_refresh=True)]
        if _split_observed(ranges, parent):
            _record("physical_ranges", "passed", child_ranges=ranges)
            return
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise _timeout(ranges)
        await asyncio.sleep(min(poll_interval, remaining))

