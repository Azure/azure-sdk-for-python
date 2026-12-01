# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Run one group of required Cosmos SDK tests in CI.

The run fails if a required test is not collected, is skipped without an
allowed reason, or does not pass. Groups: offline (unit tests), telemetry,
toxiproxy (network faults), cancellation, native (Cargo tests and Clippy), and
parity (service tests; CI does not run this group).
"""

from __future__ import annotations

import argparse
import ast
import importlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

import pytest

PACKAGE = Path(__file__).resolve().parents[1]
# Header line that opts a standalone sync/aio Rust test module into the service lane.
RUST_BEHAVIOR_TEST_MARKER = "# Rust behavior test"
TOXIPROXY_CASE_COUNTS = {
    "test_toxiproxy_read.py": 32,
    "test_toxiproxy_write.py": 8,
    "test_toxiproxy_reset_socket.py": 6,
}
# Both runs turn off extension-module so cargo test can link Python. The first run has
# no test probes, as in customer builds; the second adds the test-probes feature.
CARGO_TEST_RUNS = (
    ("cargo-test.log", ()),
    ("cargo-test-probes.log", ("--features", "azure_cosmos_rust/test-probes")),
)
# Needs a compiled module built with the test-probes feature.
CANCELLATION_CASE_COUNTS = {"fault_injection/aio/test_async_cancellation_fault.py": 2}
DEBUG_PROBE_EXPORTS = (
    "_debug_operation_count",
    "_debug_attempt_count",
    "_debug_retry_count",
    "_debug_fault_injection_rule_hit_count",
    "_debug_set_fault_injection_rule_enabled",
    "_debug_cached_account_regions",
)
TELEMETRY_MODULES = (
    "telemetry/test_rust_telemetry_unit.py",
    "telemetry/test_tracing_settings_unit.py",
    "telemetry/test_rust_azure_export_unit.py",
    "telemetry/test_rust_failure_proof_unit.py",
    "common/test_list_databases_telemetry_unit.py",
    "common/test_list_containers_telemetry_unit.py",
    "execute_item_batch/test_batch_telemetry_unit.py",
    "read_all_items/test_read_all_items_telemetry_unit.py",
    "query_items/test_query_items_telemetry_unit.py",
    "test_change_feed_telemetry_unit.py",
)
_COLLECTION_SPEC = importlib.util.spec_from_file_location(
    "_cosmos_test_collection",
    PACKAGE / "tests" / "config" / "collection.py",
)
test_collection = importlib.util.module_from_spec(_COLLECTION_SPEC)
_COLLECTION_SPEC.loader.exec_module(test_collection)

# Some tests run every combination of parameters, and a few combinations do not
# apply. These are the exact skip reasons allowed for them, per file.
OFFLINE_SKIPS = {
    "common/test_container_metadata_unit.py": {"Async cancellation contract"},
    "common/test_metadata_feed_paging_unit.py": {
        "Synchronous nested operation inside a synchronous response hook",
        "The explicitly selected legacy backend retains its HTTP retry policy",
        "Scalar rows are a query projection, not a resource listing",
        "Async Rust cancellation",
    },
    "common/test_list_containers_backend_unit.py": {
        "Rust-specific option rejection",
        "Rust-specific binding failure",
        "Legacy transport timeout checks are bypassed by the fake HTTP response",
    },
    "common/test_query_containers_backend_unit.py": {
        "Rust-specific option rejection",
        "Rust-specific binding failures",
        "Fake legacy transport does not enforce socket timeouts",
    },
    "common/test_replace_container_backend_unit.py": {
        "Rust-specific eligibility",
        "Rust response mapping",
        "Rust binding failures",
    },
    "read_item/test_read_item_contract_unit.py": {"Legacy validates the address in its transport preparation."},
    "test_change_feed_contract_unit.py": {"async cancellation"},
    "patch_item/test_patch_item_contract_unit.py": {"Async cancellation contract."},
}


def offline_skip_reasons(platform: str) -> dict[str, set[str]]:
    """Return reviewed offline skip reasons for the runner's operating system.

    :param platform: The value of sys.platform.
    :type platform: str
    :return: Test module paths relative to tests, with their allowed skip reasons.
    :rtype: dict[str, set[str]]
    """
    reasons = OFFLINE_SKIPS.copy()
    if platform in ("linux", "darwin"):
        # These helpers exercise Windows Job Objects; Windows still requires execution.
        reasons["toxiproxy/test_toxiproxy_local_unit.py"] = {"Windows process-tree ownership"}
    return reasons


def discover_tests(root: Path, suite: str) -> list[Path]:
    """Return the test files for one group.

    - offline: every ``test_*_unit.py`` file except telemetry files and excluded files.
    - telemetry: the files in TELEMETRY_MODULES plus ``tests/telemetry/test_*_unit.py``.
    - toxiproxy and cancellation: the fixed file lists above.
    - parity: service test files (not ``*_unit.py``, not in ``auth`` or ``common``)
      that have "parity" in the name, or sit in a ``sync`` or ``aio`` folder and
      contain a ``# Source:`` or ``# Rust behavior test`` line.

    :param root: Package source directory.
    :type root: pathlib.Path
    :param suite: The group name.
    :type suite: str
    :return: Required test file paths.
    :rtype: list[pathlib.Path]
    :raises RuntimeError: If a required file is missing or no files are found.
    """
    tests = root / "tests"
    if suite in ("toxiproxy", "cancellation"):
        folder, names, label = (
            ("toxiproxy", TOXIPROXY_CASE_COUNTS, "Toxiproxy")
            if suite == "toxiproxy"
            else (".", CANCELLATION_CASE_COUNTS, "cancellation")
        )
        files = [tests / folder / name for name in names]
        for path in files:
            if not path.is_file():
                raise RuntimeError(f"Required {label} module is missing: {path}")
    elif suite == "telemetry":
        files = [tests / name for name in TELEMETRY_MODULES]
        for path in files:
            if not path.is_file():
                raise RuntimeError(f"Required telemetry module is missing: {path}")
        files = sorted(set(files) | set((tests / "telemetry").rglob("test_*_unit.py")))
    elif suite == "offline":
        telemetry_paths = {tests / name for name in TELEMETRY_MODULES}
        files = sorted(
            path
            for path in tests.rglob("test_*_unit.py")
            if path not in telemetry_paths
            and not path.is_relative_to(tests / "telemetry")
            and not test_collection.exclude_module(path, tests_root=tests)
        )
    else:
        files = sorted(
            path
            for path in tests.rglob("test_*.py")
            if not path.name.endswith("_unit.py")
            and not test_collection.exclude_module(path, tests_root=tests)
            and path.relative_to(tests).parts[0] not in ("auth", "common")
            and (
                "parity" in path.stem
                or (
                    path.parent.name in ("sync", "aio")
                    and any(
                        line.lstrip().startswith(("# Source:", RUST_BEHAVIOR_TEST_MARKER))
                        for line in path.read_text(encoding="utf-8").splitlines()
                    )
                )
            )
        )
        for surface in ("sync", "aio"):
            if not any(surface in path.relative_to(tests).parts for path in files):
                raise RuntimeError(f"Required {surface} parity suite is missing.")
    if not files:
        raise RuntimeError(f"No {suite} test modules found.")
    return files


def declared_tests(path: Path) -> set[str]:
    """Return the test names the file declares, minus excluded tests.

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
            if not test_collection.exclude_test(path, node.name):
                names.add(node.name)
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            for method in node.body:
                if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)) and method.name.startswith("test_"):
                    if not test_collection.exclude_test(path, method.name):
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
    :keyword required_case_counts: Exact number of test cases each file must collect.
    :paramtype required_case_counts: dict[pathlib.Path, int] or None
    :keyword allow_declared_skips: If True, the reason of a test's own skip mark is also allowed.
    :paramtype allow_declared_skips: bool
    """

    def __init__(
        self,
        files: list[Path],
        results: Path,
        expected_skips: dict[Path, set[str]] | None = None,
        *,
        required_case_counts: dict[Path, int] | None = None,
        allow_declared_skips: bool = True,
    ):
        self.expected = {path.resolve(): declared_tests(path) for path in files}
        self.results = results
        self.selected: set[str] = set()
        self.file_ids: dict[Path, set[str]] = {}
        self.allowed_skips: dict[str, set[str]] = {}
        self.expected_skips = expected_skips or {}
        self.passed: set[str] = set()
        self.skipped: set[str] = set()
        self.errors: list[str] = []
        self.required_case_counts = {path.resolve(): count for path, count in (required_case_counts or {}).items()}
        self.allow_declared_skips = allow_declared_skips

    def pytest_deselected(self, items):
        unexpected = [
            item
            for item in items
            if not test_collection.exclude_parameters(
                item.path,
                getattr(getattr(item, "callspec", None), "params", {}),
            )
        ]
        if unexpected:
            self.errors.append(f"{len(unexpected)} required tests were deselected.")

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
            # Existing unconditional skips document intentionally unsupported contracts.
            # Environment-dependent skips require an explicit file-scoped allowance.
            reasons = (
                {mark.kwargs["reason"] for mark in item.iter_markers("skip") if mark.kwargs.get("reason")}
                if self.allow_declared_skips
                else set()
            ) | self.expected_skips.get(path, set())
            if reasons:
                self.allowed_skips[item.nodeid] = reasons
        for path, names in self.expected.items():
            if path not in observed:
                self.errors.append(f"No tests collected from {path}.")
            elif names - observed[path]:
                self.errors.append(f"Missing tests in {path}: {sorted(names - observed[path])}")
        if not self.selected:
            self.errors.append("No required tests collected.")
        for path, count in self.required_case_counts.items():
            observed_count = len(self.file_ids.get(path, set()))
            if observed_count != count:
                self.errors.append(f"Expected {count} cases in {path}, collected {observed_count}.")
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
            "explicit_skips": sorted(self.skipped & self.allowed_skips.keys()),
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
                reporter.write_sep("=", "Required Rust coverage failed", red=True)
                for error in self.errors:
                    reporter.write_line(error, red=True)


def run_native(results: Path, variant: str = "all") -> int:
    """Run the Cargo tests, and Clippy unless the variant is "probes".

    Clippy fails the run only on errors, such as the ``large_futures`` lint the
    workspace denies. Clippy warnings are printed but do not fail the run.

    :param results: Directory for the Cargo transcripts.
    :type results: pathlib.Path
    :param variant: "all" (both test runs), "default" (without test probes),
        or "probes" (with test probes only).
    :type variant: str
    :return: Cargo's exit code, after checking successful runs for missing execution.
    :rtype: int
    """
    results.mkdir(parents=True, exist_ok=True)
    environment = os.environ.copy()
    # Cargo embeds Python without activating this interpreter's virtual environment.
    # Include resolved .pth entries too, and resolve paths before changing cwd.
    environment["PYTHONPATH"] = os.pathsep.join(str(Path(path).resolve()) for path in sys.path if path)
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
            raise RuntimeError("Cargo did not report an unfiltered, nonempty successful test run.")
    return 0


def run_toxiproxy_worker(results, native):
    """Rerun this script as a worker process that owns all network-test processes.

    Proxy servers that time out are stopped with the worker. The run details are
    written to ``run.json`` in the results folder.

    :param results: Folder for the log and run details.
    :type results: pathlib.Path
    :param native: The imported azure.cosmos._rust module.
    :type native: module
    :return: The worker's exit code.
    :rtype: int
    """
    from toxiproxy._process_tree import run_owned_worker
    from toxiproxy._toxiproxy_config import digest

    state = {}
    results.mkdir(parents=True, exist_ok=True)
    record = {
        "native_extension": str(native.__file__),
        "native_sha256": digest(Path(native.__file__)),
        "driver_commit": native.__rust_driver_commit__,
    }
    try:
        with (results / "live.txt").open("w", encoding="utf-8") as log:
            status = run_owned_worker(
                [sys.executable, "-I", str(Path(__file__).resolve()), *sys.argv[1:], "--toxiproxy-worker"],
                cwd=PACKAGE,
                env=os.environ.copy(),
                log=log,
                state=state,
            )
        record["exit_code"] = status
        print((results / "live.txt").read_text(encoding="utf-8"))
        return status
    except subprocess.TimeoutExpired:
        record["outer_timeout"] = True
        raise
    finally:
        (results / "run.json").write_text(json.dumps({**record, **state}, indent=2), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=("offline", "parity", "native", "toxiproxy", "telemetry", "cancellation"))
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--collect-only", action="store_true")
    parser.add_argument("--require-installed-wheel", action="store_true")
    parser.add_argument(
        "--native-variant",
        choices=("all", "default", "probes"),
        default="all",
        help="Feature set for the native suite (default: both).",
    )
    parser.add_argument("--toxiproxy-worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    results = args.results.resolve()
    if args.suite == "native":
        if args.collect_only:
            parser.error("native coverage requires execution")
        return run_native(results, args.native_variant)
    # Import before exposing the checkout for packaging-helper unit tests.
    native = importlib.import_module("azure.cosmos._rust")
    if args.require_installed_wheel and Path(native.__file__).resolve().is_relative_to(PACKAGE):
        raise RuntimeError("CI must load the installed wheel, not a checkout extension.")
    print(f"Native extension: {native.__file__}")
    missing_probes = [name for name in DEBUG_PROBE_EXPORTS if not callable(getattr(native, name, None))]
    if missing_probes:
        raise RuntimeError(
            f"The {args.suite} lane requires a wheel built with --features test-probes; "
            f"missing exports: {', '.join(missing_probes)}"
        )
    if args.suite in ("offline", "telemetry"):
        importlib.import_module("opentelemetry.sdk.trace")
        importlib.import_module("azure.core.tracing.ext.opentelemetry_span")
    if args.suite == "telemetry":
        importlib.import_module("azure.monitor.opentelemetry.exporter")
    if os.environ.get("PYTEST_ADDOPTS"):
        raise RuntimeError("Unset PYTEST_ADDOPTS; required coverage cannot accept selection overrides.")
    if args.toxiproxy_worker:
        if args.suite != "toxiproxy" or sys.stdin.buffer.read(1) != b"1":
            raise RuntimeError("Runner did not establish Toxiproxy process-tree ownership.")
    if args.suite in ("parity", "toxiproxy", "cancellation"):
        if os.environ.get("COSMOS_BACKEND") != "rust":
            raise RuntimeError("The service lane requires COSMOS_BACKEND=rust.")
        if not os.environ.get("ACCOUNT_HOST") or not os.environ.get("ACCOUNT_KEY"):
            raise RuntimeError("The service lane requires emulator endpoint and key.")
    if args.suite == "cancellation" and not hasattr(native, "_AsyncOperationProbe"):
        raise RuntimeError("The cancellation lane requires an extension built with --features test-probes.")
    files = discover_tests(PACKAGE, args.suite)
    sys.path[:0] = [str(PACKAGE), str(PACKAGE / "tests")]
    if args.suite == "toxiproxy":
        from toxiproxy._toxiproxy_config import validate_endpoint, verify_server

        if sys.platform != "win32":
            raise RuntimeError("The required Toxiproxy lane uses the Windows emulator.")
        validate_endpoint(os.environ["ACCOUNT_HOST"])
        verify_server(os.environ.get("TOXIPROXY_SERVER", ""))
        if not args.toxiproxy_worker:
            if args.collect_only:
                parser.error("required Toxiproxy coverage requires execution")
            return run_toxiproxy_worker(results, native)
    os.chdir(PACKAGE)
    options = [
        *map(str, files),
        "--import-mode=importlib",
        "-o",
        "addopts=",
        "-m",
        "",
        "-k",
        "",
        "-p",
        "no:cacheprovider",
        f"--junitxml={results / 'pytest.xml'}",
    ]
    if args.collect_only:
        options.append("--collect-only")
    if args.suite == "toxiproxy":
        options.extend(
            [
                "--confcutdir=" + str(PACKAGE / "tests" / "toxiproxy"),
                "-o",
                "junit_logging=all",
                "-o",
                "junit_log_passing_tests=true",
            ]
        )
    if args.suite == "cancellation":
        options.append("--confcutdir=" + str(PACKAGE / "tests" / "fault_injection"))
    expected_skips = (
        {(PACKAGE / "tests" / name).resolve(): reasons for name, reasons in offline_skip_reasons(sys.platform).items()}
        if args.suite == "offline"
        else {}
    )
    results.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="pytest-", dir=results) as temporary:
        options.append(f"--basetemp={temporary}")
        counts = (
            {PACKAGE / "tests" / "toxiproxy" / name: count for name, count in TOXIPROXY_CASE_COUNTS.items()}
            if args.suite == "toxiproxy"
            else {PACKAGE / "tests" / name: count for name, count in CANCELLATION_CASE_COUNTS.items()}
            if args.suite == "cancellation"
            else {}
        )
        return int(
            pytest.main(
                options,
                plugins=[
                    RequiredCoverage(
                        files,
                        results,
                        expected_skips,
                        required_case_counts=counts,
                        allow_declared_skips=args.suite not in ("toxiproxy", "telemetry", "cancellation"),
                    )
                ],
            )
        )


if __name__ == "__main__":
    sys.exit(main())
