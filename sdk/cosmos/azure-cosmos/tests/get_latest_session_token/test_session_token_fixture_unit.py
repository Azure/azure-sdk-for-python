# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Freeze retained coverage without importing or reading legacy test sources."""

import ast
import hashlib
import os
from pathlib import Path
import subprocess

import pytest

from common.sdk_subprocess import sdk_python_command
from common.source_fingerprints import stable_ast_dump
from get_latest_session_token._fixtures import create_split_ranges


ROOT = Path(__file__).resolve().parent
PACKAGE = ROOT.parents[1]

# These AST-body fingerprints freeze all inputs, loops, assertions and calls,
# not whitespace or source comments. The first nine methods and six helpers
# are unchanged copies. The split tests use pager bookmarks and keep the
# post-split change-feed assertion in its own test. Do not regenerate these hashes
# merely to make a weakened or missing assertion pass.
METHOD_BODIES = {
    "sync/test_session_token_helpers_owned.py": {
        "test_get_session_token_update": "963c27bf13dfa1bf7f40fc7ac02b490c60ff6b9c49f685ad349ec62aabeb5f73",
        "test_many_session_tokens_update_same_range": "6f89f0f71c95b5e704b4d72c3eabbac5c4c160da4fd5209669a9d13470e170b2",
        "test_many_session_tokens_update": "d10b48f5ed8619092260b61abe6b49277ac5939da76a8a6f839b3f84e7b2b193",
        "test_simulated_splits_merges": "f8465ca99fa0ac65267839a29283542ce8dfdffa0d382de302d04a2adbd226f3",
        "test_invalid_feed_range": "db20272a219e78701cacf3b62cf178d619565bb8ceecc048a826002e96da99b7",
    },
    "sync/test_latest_session_token.py": {
        "test_latest_session_token_hpk": "2f935a84eac50b39bc95ae68f88f628567f1d95fa29f9c1d80e2f15e63de1519",
        "test_latest_session_token_logical_hpk": "66162d59cd92f847d3e7b0ba9c6d5ae0c40d7708eab08d9075f4166e7908aec3",
    },
    "aio/test_latest_session_token_async.py": {
        "test_latest_session_token_hpk": "5dc721307d493ac3f9352feb1957ab11c8beffba4b43d3dff0bf1750ef568720",
        "test_latest_session_token_logical_hpk": "ebf0804f3484d0f7e5b5ac05dcdfff80209dbb32e63e21937589871dbd1ecc8a",
    },
    "sync/test_latest_session_token_real_split.py": {
        "test_change_feed_session_token_and_read_items_after_split":
            "bdf37f636bc329f52925cb7f5f74bfd56b7f10d1a72401d455a2c19290f62a57",
        "test_change_feed_resumes_after_split":
            "ac56a8354a98bfce842e369019b6d7a7b98c1a02853bd1a8800800a38d493db5",
    },
    "aio/test_latest_session_token_real_split_async.py": {
        "test_change_feed_session_token_and_read_items_after_split_async":
            "cf37c41bdacfaa25b6e3d97f4e0a2c70aabce7fd279c49bc6de02627a206a8ee",
        "test_change_feed_resumes_after_split_async":
            "e09c84ae3648cf43e53a17db364e86821cb37fdf3f9cd094a77ca05dc24138a0",
    },
}
HELPER_BODIES = {
    "create_split_ranges": "d3ca3a11bfd3227c6e043cd1a5193d82234393b066da83551eb5e12c8f3a3cee",
    "create_item": "f0a7b8d927e74233eabe2398aab96266102d81c3a209768003dd6fe01a1a27d1",
    "create_items_logical_pk": "7d1e0b4f8b4b799afb75b7d6c425746d31f4cc9cbf1b78e58af0018010fa25ae",
    "create_items_physical_pk": "d4119d3caf8ad413c461005cc8fdfffee11e508298721f4279dfc44a7abc0508",
    "create_items_logical_pk_async": "2121dbf8187693d9bab5e9c51de92aa5a1d2344f7926e0a81c74d403390e8888",
    "create_items_physical_pk_async": "7bf7ec32574c56aa7fd3e3faecc91bc3b0503a58060875dafe3d586ae3e7a808",
}


# Markers on the original legacy tests. Copies must keep them as they are, so
# each copy runs in the same pipeline lane as its original. Hard-coded because
# this check must not read legacy sources.
LEGACY_MARKERS = {
    "sync/test_session_token_helpers_owned.py": {"cosmosEmulator", "unittest"},
    "sync/test_latest_session_token.py": {"cosmosSplit", "cosmosAADSplit"},
    "aio/test_latest_session_token_async.py": {"cosmosSplit", "cosmosAADSplit"},
    "sync/test_latest_session_token_real_split.py": {"cosmosSplit", "cosmosAADSplit", "timeout"},
    "aio/test_latest_session_token_real_split_async.py": {"cosmosSplit", "cosmosAADSplit", "timeout"},
}
# These only shape how a test runs, not which lane picks it up.
_NON_LANE_MARKERS = {"parametrize", "skip", "skipif", "usefixtures"}


def _body_hash(node):
    return hashlib.sha256(stable_ast_dump(ast.Module(body=node.body, type_ignores=[])).encode()).hexdigest()


def _lane_markers(tree):
    """Return names used as @pytest.mark.<name> or @pytest.mark.<name>(...)."""
    names = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            target = decorator.func if isinstance(decorator, ast.Call) else decorator
            if (
                isinstance(target, ast.Attribute)
                and isinstance(target.value, ast.Attribute)
                and target.value.attr == "mark"
            ):
                names.add(target.attr)
    return names - _NON_LANE_MARKERS


def test_retained_manifest_covers_every_copied_file_and_case_rust():
    paths = {path.relative_to(ROOT).as_posix() for path in ROOT.glob("*/test_*.py")}
    assert paths == set(METHOD_BODIES) == set(LEGACY_MARKERS)
    assert sum(len(methods) for methods in METHOD_BODIES.values()) == 13
    assert len(create_split_ranges()) == 13
    assert 13 - 1 + len(create_split_ranges()) == 25
    for surface in ("sync", "aio"):
        assert (ROOT / surface / "__init__.py").is_file()


@pytest.mark.parametrize("name", METHOD_BODIES)
def test_copied_method_bodies_match_retained_manifest_rust(name):
    source = (ROOT / name).read_text(encoding="utf-8")
    copied = ast.parse(source)
    methods = {
        node.name: node for node in ast.walk(copied)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_")
    }
    assert {
        method_name.removesuffix("_rust"): _body_hash(method)
        for method_name, method in methods.items()
    } == METHOD_BODIES[name]
    for method in methods.values():
        assert any(
            line.strip().startswith("# Source: tests/")
            for line in source.splitlines()[method.lineno:method.end_lineno]
        )
    assert all(method_name.endswith("_rust") for method_name in methods)
    expected_backend_pins = 2 if name in {
        "sync/test_latest_session_token.py",
        "aio/test_latest_session_token_async.py",
    } else 1
    assert source.count('_backend="rust"') == expected_backend_pins
    assert _lane_markers(copied) == LEGACY_MARKERS[name]
    if "real_split" not in name:
        assert not any(
            isinstance(node, ast.Name) and node.id in ("trigger_split", "trigger_split_async")
            for node in ast.walk(copied)
        )
        assert not any(
            isinstance(node, ast.Attribute) and node.attr in ("trigger_split", "trigger_split_async")
            for node in ast.walk(copied)
        )


def test_retained_write_helpers_and_split_inputs_are_unchanged_rust():
    tree = ast.parse((ROOT / "_fixtures.py").read_text(encoding="utf-8"))
    assert {
        node.name: _body_hash(node) for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    } == HELPER_BODIES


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
