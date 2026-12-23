# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Run one group of required Cosmos SDK tests in CI.

The run fails if a required test is not collected, is skipped without an
allowed reason, or does not pass. Groups:

- unit: every ``test_*_unit.py`` file under ``tests``.
- native: the Cargo tests, with and without test probes, and Clippy.
"""

from __future__ import annotations

import argparse
import ast
import importlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import sysconfig

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
# Both runs turn off extension-module so cargo test can link Python. The first run has
# no test probes, as in customer builds; the second adds the test-probes feature.
CARGO_TEST_RUNS = (
    ("cargo-test.log", ()),
    ("cargo-test-probes.log", ("--features", "azure_cosmos_rust/test-probes")),
)
PROBE_FUNCTIONS = (
    "_debug_operation_count",
    "_debug_attempt_count",
    "_debug_take_http_versions",
    "_debug_diagnostics_json_count",
    "_debug_retry_count",
    "_debug_fault_injection_rule_hit_count",
    "_debug_set_fault_injection_rule_enabled",
    "_debug_cached_account_regions",
    "_create_in_memory_emulator_runtime",
    "_AsyncOperationProbe",
)
# Skip reasons allowed for unit tests, per file, on top of each test's own skip mark.
UNIT_SKIPS: dict[str, set[str]] = {}


def unit_skip_reasons(platform: str) -> dict[str, set[str]]:
    """Return the allowed unit test skip reasons for the runner's operating system.

    :param platform: The value of sys.platform.
    :type platform: str
    :return: Test file paths relative to tests, with their allowed skip reasons.
    :rtype: dict[str, set[str]]
    """
    reasons = {path: set(names) for path, names in UNIT_SKIPS.items()}
    if platform in ("linux", "darwin"):
        # These helpers manage Windows process trees; Windows still runs them.
        reasons.setdefault("toxiproxy/test_toxiproxy_local_unit.py", set()).add("Windows process-tree ownership")
    return reasons


def discover_unit_tests(root: Path) -> list[Path]:
    """Return every unit test file in the package.

    :param root: Package source directory.
    :type root: pathlib.Path
    :return: Unit test file paths.
    :rtype: list[pathlib.Path]
    :raises RuntimeError: If no files are found.
    """
    files = sorted((root / "tests").rglob("test_*_unit.py"))
    if not files:
        raise RuntimeError("No unit test files found.")
    return files


def declared_tests(path: Path) -> set[str]:
    """Return the test names the file declares.

    Names are read from the source, so the result does not depend on pytest
    selection. Methods are named ``Class::method``.

    :param path: Test file.
    :type path: pathlib.Path
    :return: Declared test names.
    :rtype: set[str]
    """
    tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    names = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            names.add(node.name)
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            for method in node.body:
                if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)) and method.name.startswith("test_"):
                    names.add(f"{node.name}::{method.name}")
    return names


class RequiredCoverage:
    """pytest plugin that fails the run when required tests do not all pass.

    It fails if a declared test is not collected or is deselected, a test is
    skipped without an allowed reason, a test is marked xfail, or a test does
    not pass. It writes ``coverage.json`` to the results folder.

    :param files: Required test file paths.
    :type files: list[pathlib.Path]
    :param results: Folder for the coverage report.
    :type results: pathlib.Path
    :param expected_skips: Allowed skip reasons, per file.
    :type expected_skips: dict[pathlib.Path, set[str]] or None
    """

    def __init__(self, files: list[Path], results: Path, expected_skips: dict[Path, set[str]] | None = None):
        self.expected = {path.resolve(): declared_tests(path) for path in files}
        self.results = results
        self.selected: set[str] = set()
        self.file_ids: dict[Path, set[str]] = {}
        self.allowed_skips: dict[str, set[str]] = {}
        self.expected_skips = {path.resolve(): reasons for path, reasons in (expected_skips or {}).items()}
        self.passed: set[str] = set()
        self.skipped: set[str] = set()
        self.errors: list[str] = []

    def pytest_deselected(self, items):
        if items:
            self.errors.append(f"{len(items)} required tests were deselected.")

    @pytest.hookimpl(tryfirst=True)
    def pytest_collection_finish(self, session):
        observed: dict[Path, set[str]] = {}
        for item in session.items:
            path = Path(item.path).resolve()
            name = getattr(item, "originalname", None) or item.name.split("[", 1)[0]
            cls = getattr(item, "cls", None)
            if cls is not None:
                name = f"{cls.__name__}::{name}"
            observed.setdefault(path, set()).add(name)
            self.file_ids.setdefault(path, set()).add(item.nodeid)
            self.selected.add(item.nodeid)
            # A test's own skip mark documents a case it does not support. Skips that
            # depend on the machine need an allowance in UNIT_SKIPS.
            reasons = {
                mark.kwargs["reason"] for mark in item.iter_markers("skip") if mark.kwargs.get("reason")
            } | self.expected_skips.get(path, set())
            if reasons:
                self.allowed_skips[item.nodeid] = reasons
        for path, names in self.expected.items():
            if path not in observed:
                self.errors.append(f"No tests collected from {path}.")
            elif names - observed[path]:
                self.errors.append(f"Missing tests in {path}: {sorted(names - observed[path])}")
        if not self.selected:
            self.errors.append("No required tests collected.")
        if self.errors:
            raise pytest.UsageError("\n".join(self.errors))

    def pytest_runtest_logreport(self, report):
        if hasattr(report, "wasxfail"):
            self.errors.append(f"Unexpected xfail/xpass: {report.nodeid}")
        elif report.skipped:
            self.skipped.add(report.nodeid)
            reason = report.longrepr[2].removeprefix("Skipped: ") if isinstance(report.longrepr, tuple) else ""
            if reason not in self.allowed_skips.get(report.nodeid, set()):
                self.errors.append(f"Unexpected skip: {report.nodeid}: {report.longrepr}")
        elif report.when == "call" and report.passed:
            self.passed.add(report.nodeid)

    def pytest_sessionfinish(self, session, exitstatus):
        if not session.config.option.collectonly:
            missing = self.selected - self.passed - self.skipped
            if missing:
                self.errors.append(f"{len(missing)} tests did not complete successfully.")
            if not self.passed:
                self.errors.append("No required test bodies passed.")
            for path in self.expected:
                file_ids = self.file_ids.get(path, set())
                if file_ids and file_ids.isdisjoint(self.passed):
                    self.errors.append(f"No test bodies passed in {path}.")
        summary = {
            "files": len(self.expected),
            "collected": len(self.selected),
            "passed": len(self.passed),
            "allowed_skips": sorted(self.skipped & self.allowed_skips.keys()),
            "errors": self.errors,
            "collection_only": session.config.option.collectonly,
            "pytest_exitstatus": int(exitstatus),
        }
        self.results.mkdir(parents=True, exist_ok=True)
        (self.results / "coverage.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        if self.errors:
            session.exitstatus = pytest.ExitCode.TESTS_FAILED
            reporter = session.config.pluginmanager.get_plugin("terminalreporter")
            if reporter:
                reporter.write_sep("=", "Required test coverage failed", red=True)
                for error in self.errors:
                    reporter.write_line(error, red=True)


def run_native(results: Path, variant: str = "all") -> int:
    """Run the Cargo tests, and Clippy unless the variant is "probes".

    Clippy fails the run only on errors, such as lints the workspace denies.
    Clippy warnings are printed but do not fail the run.

    :param results: Folder for the Cargo logs.
    :type results: pathlib.Path
    :param variant: "all" (both test runs), "default" (without test probes),
        or "probes" (with test probes only).
    :type variant: str
    :return: Cargo's exit code.
    :rtype: int
    :raises RuntimeError: If Cargo passed but ran no tests or filtered some out.
    """
    results.mkdir(parents=True, exist_ok=True)
    environment = os.environ.copy()
    # The Cargo test programs start Python without this interpreter's virtual environment,
    # so pass its import paths. Resolve them before the working folder changes.
    environment["PYTHONPATH"] = os.pathsep.join(str(Path(path).resolve()) for path in sys.path if path)
    # On Linux the test programs link libpython, and the loader does not search the
    # folder of a Python that lives outside the system folders, such as a CI tool cache.
    library_dir = sysconfig.get_config_var("LIBDIR")
    if sys.platform.startswith("linux") and library_dir:
        environment["LD_LIBRARY_PATH"] = os.pathsep.join(
            path for path in (library_dir, environment.get("LD_LIBRARY_PATH")) if path
        )
    runs = {"all": CARGO_TEST_RUNS, "default": CARGO_TEST_RUNS[:1], "probes": CARGO_TEST_RUNS[1:]}[variant]
    if variant != "probes":
        clippy = ["cargo", "clippy", "--workspace", "--all-targets", "--all-features", "--locked"]
        with (results / "cargo-clippy.log").open("w", encoding="utf-8") as log:
            completed = subprocess.run(
                clippy, cwd=PACKAGE, env=environment, stdout=log, stderr=subprocess.STDOUT, check=False
            )
        print((results / "cargo-clippy.log").read_text(encoding="utf-8"))
        if completed.returncode:
            return completed.returncode
    for log_name, features in runs:
        command = [
            "cargo", "test", "--workspace", "--locked", "--no-default-features",
            *features, "--", "--test-threads=1",
        ]
        with (results / log_name).open("w", encoding="utf-8") as log:
            completed = subprocess.run(
                command, cwd=PACKAGE, env=environment, stdout=log, stderr=subprocess.STDOUT, check=False
            )
        output = (results / log_name).read_text(encoding="utf-8")
        print(output)
        if completed.returncode:
            return completed.returncode
        summaries = re.findall(
            r"test result: ok\. (\d+) passed; (\d+) failed; (\d+) ignored; \d+ measured; (\d+) filtered out", output
        )
        if (
            not summaries
            or sum(int(row[0]) for row in summaries) == 0
            or any(int(row[1]) or int(row[3]) for row in summaries)
        ):
            raise RuntimeError("Cargo did not report a successful run that ran every test.")
    return 0


def run_unit(results: Path, *, collect_only: bool, require_installed_wheel: bool, basetemp: Path | None = None) -> int:
    """Run every unit test file with the required coverage checks.

    :param results: Folder for the JUnit report and coverage summary.
    :type results: pathlib.Path
    :keyword bool collect_only: Only collect the tests.
    :keyword bool require_installed_wheel: Fail if the extension is loaded from this checkout.
    :keyword basetemp: Folder for pytest's temporary files, or None for pytest's default.
    :paramtype basetemp: pathlib.Path or None
    :return: pytest's exit code.
    :rtype: int
    """
    # Import before adding the checkout to sys.path, so the installed wheel is used.
    native = importlib.import_module("azure.cosmos._rust")
    if require_installed_wheel and Path(native.__file__).resolve().is_relative_to(PACKAGE):
        raise RuntimeError("CI must load the installed wheel, not an extension in this checkout.")
    print(f"Extension module: {native.__file__}")
    missing = [name for name in PROBE_FUNCTIONS if not callable(getattr(native, name, None))]
    if missing:
        raise RuntimeError(
            "The unit tests need a wheel built with --features test-probes; "
            f"missing functions: {', '.join(missing)}"
        )
    importlib.import_module("opentelemetry.sdk.trace")
    importlib.import_module("azure.core.tracing.ext.opentelemetry_span")
    if os.environ.get("PYTEST_ADDOPTS"):
        raise RuntimeError("Unset PYTEST_ADDOPTS; the required tests cannot be filtered.")
    files = discover_unit_tests(PACKAGE)
    tests = PACKAGE / "tests"
    expected_skips = {tests / name: reasons for name, reasons in unit_skip_reasons(sys.platform).items()}
    sys.path[:0] = [str(PACKAGE), str(tests)]
    os.chdir(PACKAGE)
    options = [
        *map(str, files),
        "--import-mode=importlib",
        "-o", "addopts=",
        "-m", "",
        "-k", "",
        "-p", "no:cacheprovider",
        f"--junitxml={results / 'pytest.xml'}",
    ]
    if collect_only:
        options.append("--collect-only")
    if basetemp is not None:
        options.append(f"--basetemp={basetemp}")
    return int(pytest.main(options, plugins=[RequiredCoverage(files, results, expected_skips)]))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=("unit", "native"))
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--collect-only", action="store_true")
    parser.add_argument("--require-installed-wheel", action="store_true")
    parser.add_argument("--basetemp", type=Path, help="Folder for pytest's temporary files.")
    parser.add_argument(
        "--native-variant",
        choices=("all", "default", "probes"),
        default="all",
        help="Feature set for the native group (default: both).",
    )
    args = parser.parse_args()
    results = args.results.resolve()
    if args.suite == "native":
        if args.collect_only:
            parser.error("the native group cannot only collect tests")
        return run_native(results, args.native_variant)
    return run_unit(
        results,
        collect_only=args.collect_only,
        require_installed_wheel=args.require_installed_wheel,
        basetemp=args.basetemp,
    )


if __name__ == "__main__":
    sys.exit(main())
