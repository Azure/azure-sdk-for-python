# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Collect and run the session-token fixtures without legacy configuration."""

import os
from pathlib import Path
import subprocess

import pytest

from common.sdk_subprocess import sdk_python_command


PACKAGE = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("mode", ["collection", "units"])
def test_retained_suite_collects_and_runs_units_without_original_sources_rust(mode, request):
    """Block original imports AND dynamic reads, without touching shared files."""
    script = r'''
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True
blocked = {
    "test_session_token_helpers", "test_partition_split_scenarios",
    "test_partition_split_scenarios_async", "_split_test_utils", "test_config",
}
def guard(event, args):
    if event == "import" and args[0].rsplit(".", 1)[-1] in blocked:
        raise AssertionError("Retained suite imported a legacy test: " + args[0])
    if event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
        name = Path(os.fsdecode(args[0])).name.split(".", 1)[0]
        if name in blocked:
            raise AssertionError("Retained suite read a legacy test: " + name)
sys.addaudithook(guard)
import pytest

if sys.argv[1] == "collection":
    import azure.cosmos.aio
    vars(azure.cosmos).pop("_base", None)
    sys.modules["azure.cosmos._base"] = None

class Counts:
    def pytest_collection_finish(self, session):
        if sys.argv[1] == "collection":
            assert len(session.items) == 25, len(session.items)
            skipped = [item.originalname for item in session.items if item.get_closest_marker("skip")]
            assert sorted(skipped) == [
                "test_change_feed_resumes_after_split_async_rust", "test_change_feed_resumes_after_split_rust",
            ], skipped
            print("OWNERSHIP: 25 cases; legacy reads/imports blocked")

options = ["--noconftest", "--import-mode=importlib", "-p", "no:cacheprovider", "-q"]
root = Path("tests") / "get_latest_session_token"
if sys.argv[1] == "collection":
    options += ["--collect-only", str(root / "sync"), str(root / "aio")]
else:
    options += [
        "-k", "not " + sys.argv[2],
        str(root / "test_get_latest_session_token_unit.py"),
        str(root / "test_session_token_fixture_unit.py"),
        str(root / "test_session_token_split_fixture_unit.py"),
    ]
code = pytest.main(options, plugins=[Counts()])
assert not blocked.intersection(sys.modules)
raise SystemExit(code)
'''
    env = dict(os.environ)
    env.pop("COSMOS_SESSION_TOKEN_REAL_SPLIT", None)
    env.pop("PYTEST_ADDOPTS", None)
    result = subprocess.run(
        sdk_python_command(script, mode, request.node.originalname),
        cwd=PACKAGE, env=env, capture_output=True, text=True, timeout=120, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
