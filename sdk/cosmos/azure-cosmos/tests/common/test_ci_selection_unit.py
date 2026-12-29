# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check that every test in this package is run by at least one CI pipeline.

A pipeline chooses tests in one of two ways: by file (the suites in
scripts/run_ci_tests.py and the folder run by tests/toxiproxy/run_toxiproxy.py) or by pytest marker (the --mark_arg expressions in
ci.yml, tests.yml and the templates they use). We call the tests a pipeline
runs its "CI selection". A test that no pipeline runs is allowed only if it
is listed in CI_SELECTION_GAPS with a reason; we call such a test a "gap".
"""

import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import warnings

import pytest
from _pytest.mark import MarkMatcher
from _pytest.mark.expression import Expression
import yaml

from common.sdk_subprocess import sdk_python_command

pytest_plugins = ["pytester"]
PACKAGE = Path(__file__).resolve().parents[2]

# Tests that no CI pipeline runs yet, each with the reason. These tests are not
# skipped; they are simply not run in CI.
CI_SELECTION_GAPS = {}

# Staging runs the wheel customers install against one ordinary account. A test
# belongs there if it has one of the first markers and no other cosmos marker
# outside the second group. The cosmosAAD markers only mean that a test also runs
# in a Microsoft Entra ID job. Real partition splits use cosmosSplit.
STAGING_MARKERS = {"cosmosLong", "cosmosQuery", "cosmosSearchQuery"}
STAGING_ALLOWED_MARKERS = STAGING_MARKERS | {"cosmosAADLong", "cosmosAADQuery", "cosmosAADSplit"}


def _config_nodes(value):
    """Yield every dict inside a loaded YAML file, at any depth."""
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _config_nodes(child)
    elif isinstance(value, list):
        for child in value:
            yield from _config_nodes(child)


def _pipeline_selections():
    """Read ci.yml and tests.yml, follow the Cosmos templates they use, and return
    the test files and marker expressions that CI runs.

    The ``native`` suite is left out because it runs compiled-module tests, not
    pytest. The network-fault job runs every test in tests/toxiproxy.
    """
    repository = PACKAGE.parents[2]
    pending = [PACKAGE.parent / "ci.yml", PACKAGE.parent / "tests.yml"]
    visited, expressions, suites = set(), set(), set()
    runs_toxiproxy = False
    while pending:
        path = pending.pop()
        if path in visited:
            continue
        visited.add(path)
        for node in _config_nodes(yaml.safe_load(path.read_text(encoding="utf-8"))):
            if "TestMarkArgument" in node:
                expressions.add(node["TestMarkArgument"])
            for key in ("template", "Path"):
                reference = node.get(key, "").lstrip("/")
                if reference.startswith("sdk/cosmos/"):
                    pending.append(repository / reference)
            script = node.get("pwsh", "")
            expressions.update(re.findall(r"""--mark_arg=["']([^"']+)["']""", script))
            suites.update(re.findall(r"\brun_ci_tests\.py\s+(\w+)", script))
            runs_toxiproxy = runs_toxiproxy or "run_toxiproxy.py" in script
    spec = importlib.util.spec_from_file_location("selection_runner", PACKAGE / "scripts" / "run_ci_tests.py")
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    assert suites - {"native"} == {"unit"}, f"Unexpected CI suites: {sorted(suites)}"
    files = {path.resolve() for path in runner.discover_unit_tests(PACKAGE)}
    if runs_toxiproxy:
        files.update(path.resolve() for path in (PACKAGE / "tests" / "toxiproxy").rglob("test_*.py"))
    assert files and expressions, "No configured CI selections found"
    return files, expressions


class SelectionAudit:
    """A pytest plugin that, after tests are collected, sorts each test into: run
    by CI, listed as a gap, or not run at all.

    If emulator job expressions are given, it also checks that each emulator test
    is in exactly one emulator job. If a staging expression is given, it also checks
    that staging selects every test it can run and no others.
    """

    def __init__(self, root, files, expressions, gaps, emulator_expressions=(), staging_expression=None):
        self.root = root
        self.files = files
        self.expressions = [Expression.compile(expression) for expression in expressions]
        self.gaps = gaps
        self.emulator_expressions = [Expression.compile(expression) for expression in emulator_expressions]
        self.staging = Expression.compile(staging_expression) if staging_expression else None
        self.report = {}

    def pytest_collection_finish(self, session):
        selected, unselected, gaps = [], [], {}
        partition_errors = []
        partition_counts = [0] * len(self.emulator_expressions)
        staging_errors = []
        staging_count = 0
        for item in session.items:
            nodeid = item.path.relative_to(self.root).as_posix() + "::" + item.nodeid.split("::", 1)[1]
            nodeid_without_params = nodeid.split("[", 1)[0]
            matcher = MarkMatcher.from_markers(item.iter_markers())
            if self.staging is not None:
                marks = {mark.name for mark in item.iter_markers() if mark.name.startswith("cosmos")}
                compatible = (
                    not item.path.name.endswith("_unit.py")
                    and bool(marks & STAGING_MARKERS)
                    and marks <= STAGING_ALLOWED_MARKERS
                )
                staged = self.staging.evaluate(matcher)
                staging_count += int(staged)
                if staged != compatible:
                    staging_errors.append(f"{nodeid}: expected staging={compatible}, got {staged}")
            if self.emulator_expressions:
                matches = [expression.evaluate(matcher) for expression in self.emulator_expressions]
                expected = int(matcher("cosmosEmulator") and not matcher("cosmosToxiproxy"))
                if sum(matches) != expected:
                    partition_errors.append(f"{nodeid}: expected {expected} emulator category, got {sum(matches)}")
                partition_counts = [count + int(match) for count, match in zip(partition_counts, matches)]
            if item.path.resolve() in self.files or any(expression.evaluate(matcher) for expression in self.expressions):
                selected.append(nodeid)
            elif nodeid_without_params in self.gaps:
                gaps[nodeid] = self.gaps[nodeid_without_params]
            else:
                unselected.append(nodeid)
        observed_gaps = {nodeid.split("[", 1)[0] for nodeid in gaps}
        self.report = {
            "collected": len(session.items),
            "selected": len(selected),
            "unselected": sorted(unselected),
            "explicit_gaps": gaps,
            "stale_gaps": sorted(self.gaps.keys() - observed_gaps),
            "emulator_partition_errors": partition_errors,
            "emulator_partition_counts": partition_counts,
            "staging_errors": staging_errors,
            "staging_count": staging_count,
        }


def collect_ci_selection(report_path):
    """Collect every test in the package without running it, audit it against the
    CI selections, and write the result to ``report_path`` as JSON."""
    files, expressions = _pipeline_selections()
    template = yaml.safe_load((PACKAGE.parent / "templates" / "emulator-probe-tests.yml").read_text())
    emulator_expressions = [
        expression for step in template["steps"]
        for expression in re.findall(r'--mark_arg="([^"]+)"', step.get("pwsh", ""))
    ]
    assert len(emulator_expressions) == 2, "Functional and SDK fault-injection selections are required"
    staging = yaml.safe_load((PACKAGE.parent / "cosmos-staging.yml").read_text(encoding="utf-8"))
    staging_commands = [
        line.strip() for node in _config_nodes(staging)
        for line in node.get("script", "").splitlines() if "azpysdk whl" in line
    ]
    assert len(staging_commands) == 1, "Expected one staging wheel test command"
    command = shlex.split(staging_commands[0])
    assert command[:2] == ["azpysdk", "whl"] and command[2].startswith("--mark_arg=")
    assert command[3:] == ["--pytest-args", "--ignore=target"], "Unexpected staging pytest arguments"
    audit = SelectionAudit(
        PACKAGE / "tests", files, expressions, CI_SELECTION_GAPS, emulator_expressions, command[2].split("=", 1)[1]
    )
    exit_code = pytest.main([
        str(PACKAGE / "tests"), "--collect-only", "--import-mode=importlib",
        "-o", "addopts=", "-m", "", "-k", "", "-q", "-p", "no:cacheprovider",
    ], plugins=[audit])
    Path(report_path).write_text(json.dumps(audit.report, indent=2), encoding="utf-8")
    return int(exit_code)


def test_every_test_is_run_by_ci_or_listed_as_gap(tmp_path):
    """Every test is run by a CI pipeline or listed as a gap.

    Gap entries for tests that now run or no longer exist must be removed. Each
    emulator test must be in exactly one of the two emulator jobs, and both jobs
    must run at least one test. Remaining gaps are shown as a warning.
    """
    report_path = tmp_path / "ci-selection.json"
    env = dict(os.environ)
    # Collect in a separate process with no extra pytest options, so this run's
    # settings do not change the result.
    env.pop("PYTEST_ADDOPTS", None)
    result = subprocess.run(
        sdk_python_command(
            "from common.test_ci_selection_unit import collect_ci_selection; "
            "raise SystemExit(collect_ci_selection(sys.argv[1]))",
            str(report_path),
        ),
        cwd=PACKAGE, env=env, capture_output=True, text=True, timeout=300, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["collected"] and report["selected"], report
    assert not report["unselected"], "No CI selection for:\n" + "\n".join(report["unselected"])
    assert not report["stale_gaps"], "Remove obsolete CI gap entries:\n" + "\n".join(report["stale_gaps"])
    assert not report["emulator_partition_errors"], "\n".join(report["emulator_partition_errors"])
    assert all(report["emulator_partition_counts"]), "Both emulator categories must select tests"
    assert report["staging_count"], "Staging must select live tests"
    assert not report["staging_errors"], "\n".join(report["staging_errors"])
    if report["explicit_gaps"]:
        warnings.warn(
            pytest.PytestWarning("Uncovered CI cases:\n" + "\n".join(
                f"{nodeid}: {reason}" for nodeid, reason in report["explicit_gaps"].items()
            )),
            stacklevel=2,
        )


def test_audit_checks_each_test_not_just_each_file(pytester):
    """A marker on a class applies to all its tests; a marker on one parameter
    applies to that case only.

    Here ``test_partial[2]`` has no marker, so it is reported as not run, even
    though ``test_partial[1]`` in the same function is run.
    """
    offline_file = pytester.makepyfile(test_offline="def test_without_marker(): pass")
    pytester.makepyfile(test_cases="""
        import pytest

        @pytest.mark.service
        class TestInherited:
            @pytest.mark.parametrize("value", [1, 2])
            def test_selected(self, value): pass

        @pytest.mark.parametrize("value", [pytest.param(1, marks=pytest.mark.service), 2])
        def test_partial(value): pass

        @pytest.mark.service
        @pytest.mark.excluded
        def test_excluded(): pass

        def test_gap(): pass
        def test_unowned(): pass
    """)
    gaps = {"test_cases.py::test_gap": "environment-gap: test environment unavailable"}
    audit = SelectionAudit(pytester.path, {offline_file.resolve()}, {"service and not excluded"}, gaps)
    result = pytester.runpytest_inprocess(
        "--collect-only", "--noconftest", "-q", plugins=[audit],
    )
    assert result.ret == 0
    assert audit.report["selected"] == 4
    assert audit.report["unselected"] == [
        "test_cases.py::test_excluded", "test_cases.py::test_partial[2]", "test_cases.py::test_unowned",
    ]
    assert audit.report["explicit_gaps"] == gaps
    assert audit.report["stale_gaps"] == []


@pytest.mark.parametrize("staging,errors", [
    ("cosmosQuery and not (cosmosGatewayV2 or cosmosSplit)", []),
    ("cosmosQuery and not (cosmosGatewayV2 or cosmosSplit or cosmosAADSplit)", ["test_live.py::test_read[entra]"]),
    ("not cosmosEmulator", [
        "test_live.py::test_read[gateway]", "test_live.py::test_read[split]", "test_routing_unit.py::test_needs_probes",
    ]),
], ids=["correct", "too-narrow", "too-broad"])
def test_staging_selects_every_test_it_can_run_and_no_others(pytester, staging, errors):
    """The audit reports tests that staging can't run but selects, and tests it can run but leaves out.

    It does so even when another job runs those tests.
    """
    offline = pytester.makepyfile(test_routing_unit="def test_needs_probes(): pass")
    pytester.makepyfile(test_live="""
        import pytest
        @pytest.mark.cosmosQuery
        @pytest.mark.parametrize("value", [
            pytest.param(1, id="plain"),
            pytest.param(2, id="entra", marks=pytest.mark.cosmosAADSplit),
            pytest.param(3, id="split", marks=[pytest.mark.cosmosAADSplit, pytest.mark.cosmosSplit]),
            pytest.param(4, id="gateway", marks=pytest.mark.cosmosGatewayV2),
        ])
        def test_read(value): pass
    """)
    audit = SelectionAudit(pytester.path, {offline.resolve()}, {"cosmosQuery"}, {}, staging_expression=staging)
    result = pytester.runpytest_inprocess("--collect-only", "--noconftest", "-q", plugins=[audit])
    assert result.ret == 0
    assert not audit.report["unselected"]
    assert sorted(error.split(": expected")[0] for error in audit.report["staging_errors"]) == errors


def test_audit_reports_outdated_gap_entries(pytester):
    """A gap entry is outdated if its test is now run by CI or no longer exists.
    Both kinds are reported."""
    offline_file = pytester.makepyfile(test_offline="def test_now_selected(): pass")
    gaps = {
        "test_offline.py::test_now_selected": "environment-gap: previously unavailable",
        "test_removed.py::test_deleted": "environment-gap: previously unavailable",
    }
    audit = SelectionAudit(pytester.path, {offline_file.resolve()}, set(), gaps)
    result = pytester.runpytest_inprocess("--collect-only", "--noconftest", "-q", plugins=[audit])
    assert result.ret == 0
    assert audit.report["selected"] == 1
    assert audit.report["stale_gaps"] == sorted(gaps)


@pytest.mark.parametrize("fault_expression,errors", [
    ("cosmosEmulator and cosmosSdkFaultInjection", 0),
    ("cosmosEmulator", 2),
    ("never_selected", 1),
])
def test_each_emulator_test_is_in_exactly_one_emulator_job(pytester, fault_expression, errors):
    """Each emulator test must be in exactly one emulator job.

    Network-fault (``cosmosToxiproxy``) tests are in neither. A fault-injection expression that also picks functional
    and network-fault tests gives 2 errors; one that picks nothing gives 1 error.
    """
    pytester.makepyfile(test_cases="""
        import pytest
        @pytest.mark.cosmosEmulator
        def test_functional(): pass
        @pytest.mark.cosmosEmulator
        @pytest.mark.cosmosSdkFaultInjection
        def test_fault(): pass
        @pytest.mark.cosmosEmulator
        @pytest.mark.cosmosToxiproxy
        def test_network(): pass
    """)
    audit = SelectionAudit(pytester.path, set(), set(), {}, [
        "cosmosEmulator and not cosmosSdkFaultInjection and not cosmosToxiproxy",
        fault_expression,
    ])
    result = pytester.runpytest_inprocess("--collect-only", "--noconftest", "-q", plugins=[audit])
    assert result.ret == 0
    assert len(audit.report["emulator_partition_errors"]) == errors
    if not errors:
        assert audit.report["emulator_partition_counts"] == [1, 1]
