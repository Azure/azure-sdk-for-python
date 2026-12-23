# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Temporary protocol coverage for CI test-probe builds."""

import json
import os
import tempfile
from pathlib import Path

from azure.cosmos import _rust


take_versions = getattr(_rust, "_debug_take_http_versions", None)
_children = []
_observations = set()


def record_gateway_fallback():
    _observations.add("fake-gateway:http2-rejected-then-http11")


def child_setup():
    if not take_versions or not os.environ.get("PYTEST_CURRENT_TEST"):
        return ""
    directory = tempfile.TemporaryDirectory()
    _children.append(directory)
    path = str(Path(directory.name) / "versions.json")
    return (
        "import atexit\n"
        "from common.http_coverage import save_child_versions\n"
        f"atexit.register(save_child_versions, {path!r})\n"
    )


def save_child_versions(path):
    Path(path).write_text(json.dumps(collect()), encoding="utf-8")


def collect():
    versions = _observations.copy()
    _observations.clear()
    if take_versions:
        versions.update(f"{target}:{version}" for target, version in take_versions())
    while _children:
        with _children.pop() as directory:
            path = Path(directory) / "versions.json"
            if path.exists():
                versions.update(json.loads(path.read_text(encoding="utf-8")))
    return sorted(versions)
