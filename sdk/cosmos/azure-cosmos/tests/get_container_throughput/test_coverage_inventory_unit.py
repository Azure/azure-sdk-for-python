# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Keep the copied container-throughput tests on the original assertions."""

import ast
import os
from pathlib import Path
import re
import subprocess

import pytest

from common._retired_test_sources import RETIRED_THROUGHPUT_SOURCES
from common._throughput_copy_inventory import container_test_files, container_test_targets
from common.sdk_subprocess import sdk_python_command
from common.test_migration_enforcer_unit import _uses_shared_rust_setup


ROOT = Path(__file__).resolve().parents[2]

# These originals still exist, so they do not belong in the retired-source registry.
# The inventory checks their retained counterparts, not the legacy checkout.
READ_COPIES = {
    f"tests/{filename}{suffix}.py::{original_class}.{method}{suffix}": (
        f"tests/{family}/{surface}/{filename}.py::{copy_class}.{method}{suffix}_rust"
    )
    for surface, suffix, cls_suffix in (("sync", "", ""), ("aio", "_async", "Async"))
    for filename, family, original_class, copy_class, method in (
        ("test_crud_container", "read_container", f"TestCRUDContainerOperations{cls_suffix}",
         f"TestCRUDContainerOperations{cls_suffix}", "test_partitioned_collection"),
        ("test_crud_response_payload_on_write_disabled", "get_container_throughput",
         f"TestCRUDOperations{cls_suffix}ResponsePayloadOnWriteDisabled",
         f"TestCRUDOperations{cls_suffix}ResponsePayloadOnWriteDisabled", "test_partitioned_collection"),
        ("test_crud_subpartition", "get_container_throughput", f"TestSubpartitionCrud{cls_suffix}",
         f"TestCRUDOperationsSubPartition{cls_suffix}", "test_partitioned_collection_subpartition"),
        ("test_none_options", "get_container_throughput", f"TestNoneOptions{cls_suffix}",
         f"TestNoneOptions{cls_suffix}", "test_get_throughput_none_options"),
    )
}


def assertions(method, cls):
    nodes = list(ast.walk(method))
    names = {
        node.func.attr for node in nodes if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "self" and not node.func.attr.startswith("assert")
    }
    nodes.extend(
        child for helper in cls.body if getattr(helper, "name", None) in names for child in ast.walk(helper)
    )
    return {
        ast.dump(node) for node in nodes if isinstance(node, ast.Assert) or (
            isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and (node.func.attr.startswith("assert") or node.func.attr == "raises")
        )
    }


def replacement_checks(method):
    """Release expectations from main fc82f2781bad, with the reviewed ValueError change."""
    name = method.name.removesuffix("_rust").removesuffix("_async")
    asynchronous = isinstance(method, ast.AsyncFunctionDef)

    def equal(left, right):
        return f"assert {left} == {right}" if asynchronous else f"self.assertEqual({left}, {right})"

    if "container_recreate" in name:
        return [equal("offer.offer_throughput", "800"), equal("new_offer.offer_throughput", "new_throughput")]
    if name == "test_offer_replace":
        checks = [
            equal("expected_offer.properties.get('content').get('offerThroughput') + 100",
                  "replaced_offer.properties.get('content').get('offerThroughput')"),
            equal("expected_offer.offer_throughput + 100", "replaced_offer.offer_throughput"),
            equal("expected_coll_link.strip('/')", "offer.properties['resource'].strip('/')"),
            equal("expected_offer_type", "offer.properties.get('offerType')"),
        ]
        identity = "offer.properties['_self'].find(offer.properties['id']) != -1"
        checks.append(f"assert {identity}" if asynchronous else
                      f"self.assertTrue({identity}, 'Offer id not contained in offer self link.')")
        for field, label in (("id", "Id"), ("_rid", "Resource Id (Rid)"), ("_self", "Self Link"),
                             ("resource", "Resource Link")):
            value = f"offer.properties.get('{field}')"
            if asynchronous:
                checks.append(f"assert {value} is not None")
            else:
                value = "offer.properties['id']" if field == "id" else value
                checks.append(f"self.assertIsNotNone({value}, '{label} cannot be null.')")
        return checks
    if name in ("test_replace_throughput_offer_with_int", "test_replace_throughput_offer_with_object"):
        return ["assert getattr(retrieve_throughput, 'offer_throughput') == getattr(new_throughput, 'offer_throughput')"]
    if name == "test_negative_replace_throughput_with_all_configs_set":
        return ["pytest.raises(ValueError)"]
    if name in ("test_autoscale_replace_throughput", "test_replace_throughput"):
        return [
            f"assert {owner}.{field} == {value}" for owner in ("created_db_properties", "created_container_properties")
            for field, value in (("auto_scale_max_throughput", 7000), ("auto_scale_increment_percent", 20))
        ]
    assert name == "test_container_replace_throughput", name
    result = "new_throughput" if asynchronous else "container.get_throughput()"
    return ["assert len(first_response.get_response_headers()) > 0",
            f"assert replace_throughput_value == {result}.offer_throughput"]


@pytest.mark.parametrize("operation,expected", [("get", 27), ("replace", 18)])
def test_same_original_selection_and_source_pins_rust(operation, expected):
    references = []
    retained = {**RETIRED_THROUGHPUT_SOURCES, **READ_COPIES}
    targets = [target for path in container_test_files(operation) for target in container_test_targets(path, operation)]
    assert len(targets) == len(set(targets)) == expected
    for target in targets:
        filename, class_name, method_name = target.split("::")
        text = Path(filename).read_text(encoding="utf-8")
        tree = ast.parse(text)
        pins = [
            node.value.value for node in ast.walk(tree)
            if isinstance(node, ast.keyword) and node.arg == "_backend" and isinstance(node.value, ast.Constant)
        ]
        assert pins == ["rust"] or (not pins and _uses_shared_rust_setup(tree)), filename
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
        method = next(node for node in cls.body if getattr(node, "name", None) == method_name)
        reference, = re.findall(r"# Source: (tests/\S+)", ast.get_source_segment(text, method))
        assert retained[reference] == f"{Path(filename).relative_to(ROOT).as_posix()}::{class_name}.{method_name}"
        checks = assertions(method, cls)
        assert checks, target
        expected_checks = []
        if operation == "replace":
            expected_checks = replacement_checks(method)
        elif reference in READ_COPIES:
            if "test_none_options" in reference:
                expected_checks = ["assert tp.offer_throughput > 0"]
            elif isinstance(method, ast.AsyncFunctionDef):
                expected_checks = ["assert expected_offer.offer_throughput == offer_throughput"]
            else:
                expected_checks = ["self.assertEqual(expected_offer.offer_throughput, offer_throughput)"]
        for check in expected_checks:
            statement = ast.parse(check).body[0]
            assert ast.dump(statement.value if isinstance(statement, ast.Expr) else statement) in checks, (target, check)
        references.append(reference)

    assert len(set(references)) == expected
    assert sum("container_recreate" in ref for ref in references) == 4
    assert sum("responses" in ref for ref in references) == 2
    assert sum("test_none_options" in ref for ref in references) == (2 if operation == "get" else 0)


def test_explicit_none_original_calls_and_assertions_are_preserved_rust():
    for surface in ("sync", "aio"):
        copied = ROOT / "tests" / "get_container_throughput" / surface / "test_none_options.py"
        tree = ast.parse(copied.read_text(encoding="utf-8"))
        call, = [
            node for node in ast.walk(tree) if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute) and node.func.attr == "get_throughput"
        ]
        assert not call.args
        hook, = call.keywords
        assert hook.arg == "response_hook" and isinstance(hook.value, ast.Constant) and hook.value.value is None


@pytest.mark.parametrize("selection,expected", [("get", 27), ("replace", 18)])
def test_copies_collect_without_original_test_sources_rust(selection, expected):
    script = r'''
import importlib.util
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True
root = Path.cwd()
blocked = {path.stem for path in (root / "tests").glob("test_*.py")}
paths = {os.path.normcase(str(root / "tests" / (name + ".py"))) for name in blocked}
def guard(event, args):
    if event == "import" and args[0] in blocked:
        raise AssertionError("Imported original test source: " + args[0])
    if event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
        if os.path.normcase(os.path.abspath(os.fsdecode(args[0]))) in paths:
            raise AssertionError("Read original test source")
sys.addaudithook(guard)
selection, expected = sys.argv[1], int(sys.argv[2])
from common._throughput_copy_inventory import container_test_files, container_test_targets
targets = [
    target for path in container_test_files(selection) for target in container_test_targets(path, selection)
]
class Counts:
    def pytest_collection_finish(self, session):
        assert len(session.items) == expected
        # Each copy keeps its original lane markers; the migration enforcer compares them with the original.
        assert all(any(mark.name.startswith("cosmos") for mark in item.iter_markers()) for item in session.items)
import pytest
from get_container_throughput import test_coverage_inventory_unit as inventory
inventory.test_same_original_selection_and_source_pins_rust(selection, expected)
if selection == "get":
    inventory.test_explicit_none_original_calls_and_assertions_are_preserved_rust()
raise SystemExit(pytest.main([
    "--noconftest", "--import-mode=importlib", "--collect-only", "-q",
    "-p", "no:cacheprovider", *targets,
], plugins=[Counts()]))
'''
    env = dict(os.environ)
    env.pop("PYTEST_ADDOPTS", None)
    result = subprocess.run(
        sdk_python_command(script, selection, str(expected)), cwd=ROOT, env=env,
        capture_output=True, text=True, timeout=60, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
