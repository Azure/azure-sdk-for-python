# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Tests for the script that runs the required CI test suites.

The script finds the test files each suite needs, runs them with pytest, and fails
the run if a required test is missing, deselected, skipped without an approved
reason, or does not finish. Other tests here check the pipeline files that call the
script.
"""

import importlib.util
import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import yaml

pytest_plugins = ["pytester"]
PACKAGE = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("run_ci_tests", PACKAGE / "scripts" / "run_ci_tests.py")
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def run_guard(pytester, source, *args, extra_expected=(), skip_reasons=()):
    """Run the source as a test file under the coverage check and return pytest's
    outcome and the saved coverage report.
    """
    test = pytester.makepyfile(test_required=source)
    results = pytester.path / "results"
    guard = runner.RequiredCoverage([test, *extra_expected], results, {test.resolve(): set(skip_reasons)})
    outcome = pytester.runpytest_inprocess("--noconftest", "-p", "no:cacheprovider", *args, str(test), plugins=[guard])
    report = json.loads((results / "coverage.json").read_text(encoding="utf-8"))
    return outcome, report


def test_required_collection_and_execution(pytester):
    """A single test that is collected and passes gives a clean report."""
    outcome, report = run_guard(pytester, "def test_present(): pass")
    assert outcome.ret == 0
    assert report["collected"] == report["passed"] == 1
    assert report["errors"] == []


@pytest.mark.parametrize("selection", [("-k", "one"), ("-m", "cosmosEmulator")])
def test_partial_or_zero_selection_fails(pytester, selection):
    """Filtering tests with -k or -m fails the run, because required tests are left
    out.
    """
    outcome, report = run_guard(pytester, "def test_one(): pass\n\ndef test_two(): pass", *selection)
    assert outcome.ret != 0
    assert any("deselected" in error for error in report["errors"])


def test_missing_module_fails(pytester):
    """A required file that pytest never collects fails the run."""
    absent = pytester.makepyfile(test_absent="def test_lost(): pass")
    outcome, report = run_guard(pytester, "def test_present(): pass", extra_expected=[absent])
    assert outcome.ret != 0
    assert any("No tests collected" in error for error in report["errors"])


def test_missing_method_fails_even_with_other_tests(pytester):
    """A required test that is not collected fails the run, even when other tests in
    the same file run.
    """
    outcome, report = run_guard(
        pytester,
        "def test_one(): pass\n\ndef test_two(): pass",
        "-o",
        "python_functions=test_one",
    )
    assert outcome.ret != 0
    assert any("Missing tests" in error for error in report["errors"])


@pytest.mark.parametrize(
    "source",
    [
        "import pytest\n@pytest.mark.skipif(True, reason='missing dependency')\ndef test_missing(): pass",
        "import pytest\ndef test_missing(): pytest.skip('no emulator')",
        "import pytest\n@pytest.mark.xfail(reason='hidden regression')\ndef test_missing(): assert False",
        "import pytest\npytest.importorskip('deliberately_absent_cosmos_dependency')",
    ],
)
def test_environment_skips_and_xfails_fail(pytester, source):
    """Conditional skips, skips inside the test body, expected failures and skipped
    imports all fail the run.
    """
    outcome, report = run_guard(pytester, source)
    assert outcome.ret != 0
    assert report["errors"]


def test_documented_skip_is_reported_but_not_a_pass(pytester):
    """A test with a fixed skip marker is allowed. It is listed as an explicit skip and
    is not counted as passed.
    """
    outcome, report = run_guard(
        pytester,
        "import pytest\n"
        "@pytest.mark.skip(reason='API deliberately excludes this option')\n"
        "def test_excluded(): pass\n"
        "def test_supported(): pass",
    )
    assert outcome.ret == 0
    assert report["passed"] == 1
    assert len(report["allowed_skips"]) == 1


def test_all_explicitly_skipped_is_not_green(pytester):
    """A run where every test is skipped fails, because no test actually passed."""
    outcome, report = run_guard(
        pytester,
        "import pytest\n@pytest.mark.skip(reason='disabled')\ndef test_disabled(): pass",
    )
    assert outcome.ret != 0
    assert report["passed"] == 0


@pytest.mark.parametrize("reason,expected_exit", [("Async cancellation", 0), ("missing dependency", 1)])
def test_runtime_skip_requires_exact_reviewed_reason(pytester, reason, expected_exit):
    """A skip inside the test body is allowed only when its reason exactly matches an
    approved reason for that file.
    """
    outcome, report = run_guard(
        pytester,
        f"import pytest\ndef test_case(): pytest.skip({reason!r})\ndef test_other(): pass",
        skip_reasons=("Async cancellation",),
    )
    assert bool(outcome.ret) == bool(expected_exit)
    assert bool(report["errors"]) == bool(expected_exit)


def test_interrupted_execution_fails(pytester):
    """Stopping early with -x fails the run, because some tests did not finish."""
    outcome, report = run_guard(pytester, "def test_first(): assert False\n\ndef test_second(): pass", "-x")
    assert outcome.ret != 0
    assert any("did not complete" in error for error in report["errors"])


def test_parameterized_cases_are_all_required(pytester):
    """Every parameter case of a test must run and pass."""
    outcome, report = run_guard(
        pytester,
        "import pytest\n@pytest.mark.parametrize('number', [1, 2, 3])\ndef test_cases(number): assert number > 0",
    )
    assert outcome.ret == 0
    assert report["passed"] == 3


@pytest.mark.parametrize(
    "missing",
    [
        "opentelemetry.sdk.trace",
        "azure.core.tracing.ext.opentelemetry_span",
    ],
)
def test_tracing_dependencies_are_required_before_collection(tmp_path, monkeypatch, missing):
    """The unit suite stops with an import error if any tracing package it needs
    is not installed.
    """
    monkeypatch.setattr(
        runner.sys,
        "argv",
        [
            "run_ci_tests.py",
            "unit",
            "--require-installed-wheel",
            "--results",
            str(tmp_path),
        ],
    )

    def import_module(name):
        if name == "azure.cosmos._rust":
            return SimpleNamespace(
                __file__=str(tmp_path / "installed" / "_rust.pyd"),
                **{probe: Mock() for probe in runner.PROBE_FUNCTIONS},
            )
        if name == missing:
            raise ModuleNotFoundError(f"No module named {name}")
        return SimpleNamespace()

    monkeypatch.setattr(runner.importlib, "import_module", import_module)
    with pytest.raises(ModuleNotFoundError, match=missing):
        runner.main()


@pytest.mark.parametrize("declared", [False, True])
def test_unit_lane_accepts_approved_skip_allowances(tmp_path, monkeypatch, declared):
    """A skip whose reason is approved for its file passes in the unit suite, whether
    it comes from a skip marker or from the test body.
    """
    module = "common/test_skip_unit.py"
    test = tmp_path / "tests" / module
    test.parent.mkdir(parents=True)
    test.write_text(
        "import pytest\n"
        + (
            "@pytest.mark.skip(reason='Async cancellation')\ndef test_skipped(): pass\n"
            if declared
            else "def test_skipped(): pytest.skip('Async cancellation')\n"
        )
        + "def test_control(): pass\n",
        encoding="utf-8",
    )
    results = tmp_path / "results"
    extension_module = SimpleNamespace(
        __file__=str(tmp_path / "_rust.pyd"),
        **{probe: Mock() for probe in runner.PROBE_FUNCTIONS},
    )
    monkeypatch.setattr(runner, "PACKAGE", tmp_path)
    monkeypatch.setattr(runner, "UNIT_SKIPS", {module: {"Async cancellation"}})
    monkeypatch.setattr(runner, "discover_unit_tests", lambda root: [test])
    monkeypatch.setattr(runner, "importlib", SimpleNamespace(import_module=Mock(return_value=extension_module)))
    monkeypatch.setattr(runner.sys, "argv", ["run_ci_tests.py", "unit", "--results", str(results)])
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.chdir(tmp_path)
    pytest_main = pytest.main
    monkeypatch.setattr(
        runner.pytest,
        "main",
        lambda args, plugins: pytest_main([*args, "--noconftest", "-q"], plugins=plugins),
    )

    status = runner.main()
    report = json.loads((results / "coverage.json").read_text(encoding="utf-8"))
    assert status == pytest.ExitCode.OK
    assert report["passed"] == 1
    assert not any("Unexpected skip" in error for error in report["errors"])


@pytest.mark.parametrize(
    "platform,module,reason,accepted",
    [
        ("linux", "toxiproxy/test_toxiproxy_local_unit.py", "Windows process-tree ownership", True),
        ("darwin", "toxiproxy/test_toxiproxy_local_unit.py", "Windows process-tree ownership", True),
        ("win32", "toxiproxy/test_toxiproxy_local_unit.py", "Windows process-tree ownership", False),
        ("freebsd", "toxiproxy/test_toxiproxy_local_unit.py", "Windows process-tree ownership", False),
        ("linux", "toxiproxy/test_toxiproxy_local_unit.py", "missing dependency", False),
        ("linux", "common/test_other_unit.py", "Windows process-tree ownership", False),
    ],
)
def test_unit_windows_skip_allowance_is_platform_file_and_reason_scoped(
    tmp_path, monkeypatch, platform, module, reason, accepted
):
    """The Windows-only skip is allowed only on Linux or macOS, only for the network
    helper test file, and only with its exact reason.
    """
    test = tmp_path / "tests" / module
    test.parent.mkdir(parents=True)
    test.write_text(
        "import pytest\n"
        f"@pytest.mark.skipif(True, reason={reason!r})\ndef test_platform_case(): pass\n"
        "def test_control(): pass\n",
        encoding="utf-8",
    )
    results = tmp_path / "results"
    extension_module = SimpleNamespace(
        __file__=str(tmp_path / "_rust.pyd"),
        **{probe: Mock() for probe in runner.PROBE_FUNCTIONS},
    )
    monkeypatch.setattr(runner, "PACKAGE", tmp_path)
    monkeypatch.setattr(runner, "discover_unit_tests", lambda root: [test])
    monkeypatch.setattr(runner, "importlib", SimpleNamespace(import_module=Mock(return_value=extension_module)))
    # Model the runner's OS without changing pytest's host-platform behavior.
    monkeypatch.setattr(runner.sys, "argv", ["run_ci_tests.py", "unit", "--results", str(results)])
    monkeypatch.setattr(
        runner, "sys",
        SimpleNamespace(platform=platform, path=list(runner.sys.path)),
    )
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    monkeypatch.chdir(tmp_path)
    pytest_main = pytest.main
    # Distinct import names prevent earlier nested runs from supplying cached test bodies.
    monkeypatch.setattr(
        runner.pytest, "main",
        lambda args, plugins: pytest_main(
            [*args, "--noconftest", "-q", f"--rootdir={tmp_path.parent}"], plugins=plugins
        ),
    )

    status = runner.main()
    report = json.loads((results / "coverage.json").read_text(encoding="utf-8"))
    assert status == (pytest.ExitCode.OK if accepted else pytest.ExitCode.TESTS_FAILED)
    assert report["passed"] == 1
    if accepted:
        assert len(report["allowed_skips"]) == 1
    assert any("Unexpected skip" in error for error in report["errors"]) == (not accepted)


def test_collection_only_is_explicit_not_execution(pytester):
    """A collect-only run is marked as such in the report and counts no tests as
    passed.
    """
    outcome, report = run_guard(pytester, "def test_present(): pass", "--collect-only")
    assert outcome.ret == 0
    assert report["collection_only"] is True
    assert report["passed"] == 0


def test_required_guard_rejects_deselected_parameter_cases(tmp_path):
    path = Path(__file__).resolve()
    guard = runner.RequiredCoverage([path], tmp_path)
    current_case = SimpleNamespace(path=path, callspec=SimpleNamespace(params={"read_case": False}))
    guard.pytest_deselected([current_case])
    assert guard.errors == ["1 required tests were deselected."]


def test_empty_discovery_fails(tmp_path):
    """Finding no unit test files raises an error."""
    with pytest.raises(RuntimeError, match="No unit test files"):
        runner.discover_unit_tests(tmp_path)


@pytest.mark.parametrize("passed,filtered,exitcode", [(2, 0, 0), (0, 0, 0), (2, 1, 0), (2, 0, 1)])
def test_cargo_runner_requires_unfiltered_nonempty_tests(tmp_path, monkeypatch, passed, filtered, exitcode):
    """The Cargo step fails unless Cargo reports at least one passed test and no
    filtered-out tests. A failing command stops the run at once. A full success runs
    clippy and both test runs and keeps a log for each.
    """
    commands = []

    def execute(command, **kwargs):
        commands.append(command)
        assert kwargs["cwd"] == PACKAGE
        kwargs["stdout"].write(
            f"test result: ok. {passed} passed; 0 failed; 2 ignored; 0 measured; {filtered} filtered out;\n"
        )
        return SimpleNamespace(returncode=exitcode)

    monkeypatch.setattr(runner.subprocess, "run", execute)
    if not exitcode and (not passed or filtered):
        with pytest.raises(RuntimeError, match="ran every test"):
            runner.run_native(tmp_path)
    else:
        assert runner.run_native(tmp_path) == exitcode
    if exitcode:
        assert len(commands) == 1
    elif passed and not filtered:
        assert commands[1:] == [
            ["cargo", "test", "--workspace", "--locked", "--no-default-features", "--", "--test-threads=1"],
            [
                "cargo", "test", "--workspace", "--locked", "--no-default-features",
                "--features", "azure_cosmos_rust/test-probes",
                "--", "--test-threads=1",
            ],
        ]
        assert {path.name for path in tmp_path.iterdir()} == {
            "cargo-clippy.log", "cargo-test.log", "cargo-test-probes.log"
        }


def test_cargo_runner_exposes_interpreter_import_paths(tmp_path, monkeypatch):
    """The Cargo commands can import packages from the current Python environment.
    Empty path entries are dropped, other environment variables are kept, and the
    caller's environment is not changed.
    """
    dependencies = tmp_path / "venv dependencies"
    dependencies.mkdir()
    (dependencies / "helper_dependency.py").write_text("VALUE = 42\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(runner.sys, "path", ["", dependencies.name, *runner.sys.path])
    monkeypatch.setenv("PYTHONPATH", str(tmp_path / "unrelated"))
    monkeypatch.setenv("COSMOS_UNRELATED_TEST_SETTING", "preserved")
    original_environment = os.environ.copy()
    run = subprocess.run
    commands = []

    def execute(command, **kwargs):
        commands.append(command)
        environment = kwargs.get("env", os.environ)
        result = run(
            [
                runner.sys.executable,
                "-S",
                "-c",
                "import helper_dependency; assert helper_dependency.VALUE == 42",
            ],
            cwd=kwargs["cwd"],
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert "" not in environment["PYTHONPATH"].split(os.pathsep)
        assert environment["COSMOS_UNRELATED_TEST_SETTING"] == "preserved"
        kwargs["stdout"].write("test result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out;\n")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(runner.subprocess, "run", execute)
    assert runner.run_native(tmp_path / "results") == 0
    assert [command[1] for command in commands] == ["clippy", "test", "test"]
    assert os.environ == original_environment


@pytest.mark.parametrize("platform,existing,expected", [
    ("linux", None, "/tool/python/lib"),
    ("linux", "/existing", os.pathsep.join(["/tool/python/lib", "/existing"])),
    ("darwin", None, None),
    ("win32", "/existing", "/existing"),
])
def test_cargo_runner_lets_linux_tests_load_libpython(tmp_path, monkeypatch, platform, existing, expected):
    """On Linux the Cargo test programs can load libpython from this interpreter's
    library folder, even when that folder is outside the system folders. Other
    platforms keep the caller's LD_LIBRARY_PATH unchanged.
    """
    environments = []

    def execute(command, **kwargs):
        environments.append(kwargs["env"])
        kwargs["stdout"].write("test result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out;\n")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(runner.sys, "platform", platform)
    monkeypatch.setattr(runner.sysconfig, "get_config_var", {"LIBDIR": "/tool/python/lib"}.get)
    if existing is None:
        monkeypatch.delenv("LD_LIBRARY_PATH", raising=False)
    else:
        monkeypatch.setenv("LD_LIBRARY_PATH", existing)
    monkeypatch.setattr(runner.subprocess, "run", execute)
    assert runner.run_native(tmp_path) == 0
    assert [environment.get("LD_LIBRARY_PATH") for environment in environments] == [expected] * 3


@pytest.mark.parametrize("variant,expected_commands", [
    ("default", ["clippy", "test"]),
    ("probes", ["test"]),
])
@pytest.mark.parametrize("exitcode", [0, 1])
def test_cargo_variants_run_only_their_feature_set(tmp_path, monkeypatch, variant, expected_commands, exitcode):
    """The "default" variant runs clippy and the plain tests. The "probes" variant runs
    only the tests built with the test-probes feature. The test run's exit code is
    returned.
    """
    commands = []

    def execute(command, **kwargs):
        commands.append(command)
        kwargs["stdout"].write("test result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out;\n")
        return SimpleNamespace(returncode=exitcode if command[1] == "test" else 0)

    monkeypatch.setattr(runner.subprocess, "run", execute)
    assert runner.run_native(tmp_path, variant) == exitcode
    assert [command[1] for command in commands] == expected_commands
    assert "--no-default-features" in commands[-1]
    assert ("--features" in commands[-1]) == (variant == "probes")
    if variant == "probes":
        assert "azure_cosmos_rust/test-probes" in commands[-1]


@pytest.mark.parametrize("variant", ["default", "probes"])
def test_cargo_variant_option_reaches_runner(tmp_path, monkeypatch, variant):
    """The variant chosen on the command line is passed to the Cargo runner, and its
    exit code is returned.
    """
    execute = Mock(return_value=7)
    monkeypatch.setattr(runner, "run_native", execute)
    monkeypatch.setattr(runner.sys, "argv", [
        "run_ci_tests.py", "native", "--native-variant", variant, "--results", str(tmp_path),
    ])
    assert runner.main() == 7
    execute.assert_called_once_with(tmp_path.resolve(), variant)


@pytest.mark.parametrize("pipeline", ["ci.yml", "tests.yml", "templates/emulator-probe-tests.yml"])
def test_pipeline_preserves_unicode_failure_output(pipeline):
    """Each pipeline step that runs the checks can print non-ASCII error text, even
    when output is redirected on Windows.
    """
    repository = PACKAGE.parents[2]
    config = yaml.safe_load((repository / "sdk" / "cosmos" / pipeline).read_text())
    if "extends" in config:
        environment = config["extends"]["parameters"].get("EnvVars", {})
    else:
        step = next(step for step in config["steps"] if "dispatch_checks.py" in step.get("pwsh", ""))
        environment = step["env"]
    # Model Windows redirected output even when this test runs on another OS.
    env = {**os.environ, "PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252"}
    if "PYTHONIOENCODING" in environment:
        env["PYTHONIOENCODING"] = environment["PYTHONIOENCODING"]
    result = subprocess.run(
        [runner.sys.executable, "-c", r"print('\U0001f4a5 source build failed')"],
        env=env, capture_output=True, check=True,
    )
    assert result.stdout.decode("utf-8").strip() == "\U0001f4a5 source build failed"


@pytest.mark.parametrize("checks", ["whl,sdist", "import_all,whl_no_aio", "latestdependency"])
def test_internal_emulator_matrix_covers_public_python_versions(checks):
    """The internal emulator matrix runs each check set on the same Python versions as
    the public matrix.
    """
    public = yaml.safe_load(
        (PACKAGE.parent / "cosmos-emulator-public-matrix.json").read_text()
    )["matrix"]["EmulatorConfig"]
    internal = yaml.safe_load(
        (PACKAGE.parent / "cosmos-emulator-internal-matrix.json").read_text()
    )["matrix"]["EmulatorConfig"]
    expected_versions = sorted({job["PythonVersion"] for job in public.values()})
    actual_versions = sorted(
        job["PythonVersion"] for job in internal.values() if job["ChecksOverride"] == checks
    )
    assert actual_versions == expected_versions


@pytest.mark.parametrize("matrix", ["public", "internal"])
def test_http11_runs_once_alongside_the_default_emulator_job(matrix):
    jobs = yaml.safe_load(
        (PACKAGE.parent / f"cosmos-emulator-{matrix}-matrix.json").read_text()
    )["matrix"]["EmulatorConfig"].values()
    [forced] = [job for job in jobs if job.get("CosmosForceHttp11") == "true"]
    assert forced["ChecksOverride"] == "whl"
    assert any(job["PythonVersion"] == forced["PythonVersion"] and job["ChecksOverride"] == "whl,sdist"
               for job in jobs)
    steps = yaml.safe_load((PACKAGE.parent / "templates" / "emulator-probe-tests.yml").read_text())["steps"]
    functional = next(step["pwsh"] for step in steps if "--mark_arg=\"cosmosEmulator and not" in step.get("pwsh", ""))
    assert functional.index("$env:COSMOSFORCEHTTP11") < functional.index(
        "$env:AZURE_COSMOS_CONNECTION_POOL_IS_HTTP2_ALLOWED = 'false'"
    ) < functional.index("dispatch_checks.py")
    assert "not(skipped or error or failure)" in functional
    assert "property[@name='partition_delete_http' and @value='http11']" in functional
    assert "'test_delete_all_items_by_partition_key_none_options'" in functional
    assert "'test_delete_all_items_by_partition_key_none_options_async'" in functional


def test_linux_build_runs_native_queue_and_installed_wheel_checks():
    ci = yaml.safe_load((PACKAGE.parent / "ci.yml").read_text())
    template = "/sdk/cosmos/templates/linux-completion-tests.yml"
    assert {"template": template} in ci["extends"]["parameters"]["BeforePublishSteps"]
    step, = yaml.safe_load((PACKAGE.parents[2] / template.lstrip("/")).read_text())["steps"]
    assert "eq(variables['System.JobName'], 'Build_Linux')" in step["condition"]
    assert "eq(variables['ENABLE_EXTENSION_BUILD'], 'true')" in step["condition"]
    script = step["bash"]
    assert "run_ci_tests.py native --native-variant default" in script
    assert "unset AZURE_COSMOS_ASYNC_COMPLETION_QUEUE_ENABLED" in script
    assert "python -I tests/common/check_async_completion.py queue" in script
    assert (
        "AZURE_COSMOS_ASYNC_COMPLETION_QUEUE_ENABLED=0 "
        "python -I tests/common/check_async_completion.py bridge"
    ) in script


def test_pipeline_wires_toxiproxy_through_existing_central_hook():
    """The CI pipeline runs the extra test templates, including the network tests,
    through the shared after-test hook. The network template fails on errors and
    saves its results.
    """
    repository = PACKAGE.parents[2]
    ci = yaml.safe_load((repository / "sdk" / "cosmos" / "ci.yml").read_text())
    assert ci["extends"]["template"] == "/eng/pipelines/templates/stages/archetype-sdk-client.yml"
    parameters = ci["extends"]["parameters"]
    assert parameters["TestMarkArgument"] == "cosmosCustomerWheel"
    assert parameters["BeforeTestSteps"][0]["template"].endswith("/prepare-test-probes.yml")
    assert parameters["BeforeTestSteps"][1]["template"].endswith("/cosmos-emulator.yml")
    assert parameters["AfterTestSteps"] == [
        {"template": "/sdk/cosmos/templates/emulator-probe-tests.yml"},
        {"template": "/sdk/cosmos/templates/native-tests.yml"},
        {"template": "/sdk/cosmos/templates/unit-tests.yml"},
        {"template": "/sdk/cosmos/templates/toxiproxy-tests.yml"},
        {
            "${{ if eq(parameters.RunPublicRustBuild, true) }}": [
                {"template": "/sdk/cosmos/templates/public-rust-build.yml"},
            ],
        },
    ]
    # The public toolchain build is off unless someone turns it on when queuing a run.
    assert ci["parameters"] == [{
        "name": "RunPublicRustBuild",
        "displayName": "Build the source archive with public Rust and public packages",
        "type": "boolean",
        "default": False,
    }]
    archetype = (repository / "eng/pipelines/templates/stages/archetype-sdk-client.yml").read_text()
    assert "AfterTestSteps: ${{ parameters.AfterTestSteps }}" in archetype
    template = (repository / "sdk/cosmos/templates/toxiproxy-tests.yml").read_text()
    assert "continueOnError" not in template
    assert "--collect-only" not in template
    assert "failTaskOnMissingResultsFile: true" in template
    assert '_toxiproxy_config.py" --install' in template
    assert 'run_toxiproxy.py" --server' in template
    assert "cosmos-toxiproxy-$(System.JobAttempt)/pytest.xml" in template


@pytest.mark.parametrize(
    "template",
    ["native-tests.yml", "unit-tests.yml", "toxiproxy-tests.yml"],
)
def test_supplemental_checks_run_on_every_standard_python_job(template):
    """Each extra test template runs only on the Windows job for the wheel and source
    checks, or under the condition passed in.
    """
    config = yaml.safe_load((PACKAGE.parent / "templates" / template).read_text())
    condition = (
        "and(succeededOrFailed(), eq(variables['Agent.OS'], 'Windows_NT'), "
        "eq(variables['ChecksOverride'], 'whl,sdist'))"
    )
    assert config["parameters"] == [{"name": "Condition", "type": "string", "default": condition}]
    for step in config["steps"]:
        assert step["condition"] == "${{ parameters.Condition }}", step["displayName"]


@pytest.mark.parametrize("template_name", ["native-tests.yml", "unit-tests.yml"])
def test_supplemental_checks_reuse_existing_standard_test_jobs(template_name):
    """Each extra test template only adds steps to the existing test job. It does not
    set up its own checkout, toolchain, Python or emulator.
    """
    repository = PACKAGE.parents[2]
    ci = yaml.safe_load((repository / "sdk" / "cosmos" / "ci.yml").read_text())
    parameters = ci["extends"]["parameters"]
    assert parameters["TestMarkArgument"] == "cosmosCustomerWheel"
    assert parameters["TestTimeoutInMinutes"] == 240
    template = (repository / "sdk/cosmos/templates" / template_name).read_text()
    parsed = yaml.safe_load(template)
    assert set(parsed) == {"parameters", "steps"}
    assert "install-msrust-toolchain.yml" not in template
    assert all("checkout" not in step for step in parsed["steps"])
    assert all(step.get("task") != "DownloadPipelineArtifact@2" for step in parsed["steps"])
    assert "use-python-version.yml" not in template
    assert "cosmos-emulator.yml" not in template
    assert "continueOnError" not in template
    assert "--collect-only" not in template


def test_supplemental_checks_require_built_wheel_and_save_results():
    """The extra test steps use the built wheel, stop on failure, and publish their
    results, failing if results are missing.
    """
    cargo_step, cargo_probes_step = yaml.safe_load(
        (PACKAGE.parent / "templates" / "native-tests.yml").read_text()
    )["steps"]
    unit, publish = yaml.safe_load(
        (PACKAGE.parent / "templates" / "unit-tests.yml").read_text()
    )["steps"]
    results = "$(Build.ArtifactStagingDirectory)/cosmos-test-results"
    assert "$env:PYO3_PYTHON = '$(CosmosProbePython)'" in cargo_step["pwsh"]
    assert "run_ci_tests.py native" in cargo_step["pwsh"]
    assert f"--results '{results}/native'" in cargo_step["pwsh"]
    assert "exit $LASTEXITCODE" in cargo_step["pwsh"]
    assert "--native-variant default" in cargo_step["pwsh"]
    assert "--native-variant probes" in cargo_probes_step["pwsh"]
    assert f"--results '{results}/native'" in cargo_probes_step["pwsh"]
    assert "$env:PYO3_PYTHON = '$(CosmosProbePython)'" in cargo_probes_step["pwsh"]
    assert "exit $LASTEXITCODE" in cargo_probes_step["pwsh"]
    build = yaml.safe_load(
        (PACKAGE.parent / "templates" / "prepare-test-probes.yml").read_text()
    )["steps"][-1]
    assert cargo_step["env"] == cargo_probes_step["env"] == build["env"]
    assert "$(CosmosProbePython)" in unit["pwsh"]
    assert "run_ci_tests.py unit" in unit["pwsh"]
    assert "--require-installed-wheel" in unit["pwsh"]
    assert f"--results '{results}/unit'" in unit["pwsh"]
    assert "exit $LASTEXITCODE" in unit["pwsh"]
    assert unit["env"]["COSMOSDBCONNECTIONSTRING"] == ""
    # The packaging tests also run from the source archive.
    archive_check = unit["pwsh"].partition("azure_cosmos-*.tar.gz")[2]
    for name in ("test_query_plan_packaging_unit.py", "test_wheel_attributions_unit.py"):
        assert f"$package/tests/common/{name}" in archive_check
    assert publish["task"] == "PublishTestResults@2"
    assert publish["inputs"]["testResultsFiles"] == f"{results}/unit/pytest.xml"
    assert publish["inputs"]["failTaskOnFailedTests"] is True
    assert publish["inputs"]["failTaskOnMissingResultsFile"] is True


def test_probe_wheels_stay_out_of_customer_artifacts_and_keep_emulator_coverage():
    """Test-probe wheels are built in a temporary folder, apart from the customer
    wheels. The emulator and fault-injection tests run against them and publish
    their results.
    """
    repository = PACKAGE.parents[2]
    template = yaml.safe_load(
        (repository / "sdk/cosmos/templates/prepare-test-probes.yml").read_text()
    )
    install, build = template["steps"]
    assert install["template"].endswith("/install-msrust-toolchain.yml")
    script = build["pwsh"]
    assert "$wheelDirectory = '$(Agent.TempDirectory)/cosmos-test-probes-wheels'" in script
    tool_path = '$env:PATH = "$(Split-Path -Parent $python)$([IO.Path]::PathSeparator)$env:PATH"'
    assert script.index("$python = ") < script.index(tool_path) < script.index("pip wheel")
    assert "pip wheel . --no-deps --no-build-isolation" in script
    assert "maturin.build-args=--features test-probes --locked" in script
    assert "AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR = $nativeAssets" in script
    assert "install --no-deps --force-reinstall $wheels[0].FullName" in script
    assert "task.setvariable variable=CosmosProbePython" in script
    assert "task.setvariable variable=CosmosProbeWheelDirectory" in script
    preserve, customer_publish, emulator, functional_publish, faults, faults_publish = yaml.safe_load(
        (repository / "sdk/cosmos/templates/emulator-probe-tests.yml").read_text()
    )["steps"]
    assert "customer-wheel" in preserve["pwsh"]
    assert customer_publish["inputs"]["failTaskOnMissingResultsFile"] is True
    assert 'dispatch_checks.py azure-cosmos' in emulator["pwsh"]
    assert '--wheel_dir="$(CosmosProbeWheelDirectory)"' in emulator["pwsh"]
    assert '--mark_arg="cosmosEmulator and not cosmosSdkFaultInjection and not cosmosToxiproxy"' in emulator["pwsh"]
    assert '--checks="$(ChecksOverride)"' in emulator["pwsh"]
    assert "--max-parallel=1" in emulator["pwsh"]
    assert emulator["env"]["COSMOS_REQUIRE_TEST_PROBES"] == "1"
    assert emulator["env"]["MATURIN_PEP517_ARGS"] == "--features test-probes"
    assert emulator["env"]["COSMOS_TEST_ALLOW_INSECURE_EMULATOR_TLS"] == "1"
    assert faults["env"] == emulator["env"]
    assert emulator["condition"] == "succeededOrFailed()"
    for step, publish, folder in (
        (emulator, functional_publish, "emulator-functional"),
        (faults, faults_publish, "sdk-fault-injection"),
    ):
        script = step["pwsh"]
        assert "$status = $LASTEXITCODE" in script and "exit $status" in script
        assert script.index("Remove-Item") < script.index("dispatch_checks.py") < script.index("Copy-Item")
        assert "$PSNativeCommandUseErrorActionPreference = $false" in script
        assert "--max-parallel=1" in script
        assert step["condition"] == publish["condition"]
        assert f"/{folder}/test-junit-*.xml" in publish["inputs"]["testResultsFiles"]
        assert publish["inputs"]["failTaskOnFailedTests"] is True
        assert publish["inputs"]["failTaskOnMissingResultsFile"] is True
    assert faults["condition"] == "and(succeededOrFailed(), ne(variables['CosmosForceHttp11'], 'true'))"
    assert "Where-Object { $_ -ne 'import_all' }" in faults["pwsh"]
    assert '--checks="$checks"' in faults["pwsh"]
    assert '--mark_arg="cosmosEmulator and cosmosSdkFaultInjection and not cosmosToxiproxy"' in faults["pwsh"]
    live = yaml.safe_load((repository / "sdk/cosmos/tests.yml").read_text())["extends"]["parameters"]
    # The existing live-job template actually invokes PreSteps, not BeforeTestSteps.
    assert live["PreSteps"][-1]["template"].endswith("/prepare-test-probes.yml")
    assert live["AdditionalTestArgs"] == '--wheel_dir="$(CosmosProbeWheelDirectory)"'


@pytest.mark.parametrize("missing", runner.PROBE_FUNCTIONS)
def test_probe_lanes_reject_missing_debug_exports_before_running_tests(tmp_path, monkeypatch, missing):
    """The unit suite stops before running pytest if the installed module lacks any
    test-probe function.
    """
    extension_module = SimpleNamespace(
        __file__=str(tmp_path / "_rust.pyd"),
        **{name: Mock() for name in runner.PROBE_FUNCTIONS if name != missing},
    )
    monkeypatch.setattr(runner.importlib, "import_module", Mock(return_value=extension_module))
    monkeypatch.setattr(runner.sys, "argv", ["run_ci_tests.py", "unit", "--results", str(tmp_path)])
    execute = Mock()
    monkeypatch.setattr(runner.pytest, "main", execute)
    with pytest.raises(RuntimeError, match=f"test-probes.*{missing}"):
        runner.main()
    execute.assert_not_called()


@pytest.mark.parametrize("required", [False, True])
@pytest.mark.parametrize("instrumented", [False, True])
def test_standard_pytest_lane_enforces_probe_build_only_when_requested(monkeypatch, required, instrumented):
    """When COSMOS_REQUIRE_TEST_PROBES is set, the test session refuses to start
    without the test-probe build. Otherwise it starts either way.
    """
    import azure.cosmos

    spec = importlib.util.spec_from_file_location("_probe_conftest_under_test", PACKAGE / "tests" / "conftest.py")
    plugin = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(plugin)
    extension_module = SimpleNamespace()
    if instrumented:
        for name in plugin._PROBE_FUNCTIONS:
            setattr(extension_module, name, Mock())
    monkeypatch.setattr(azure.cosmos, "_rust", extension_module, raising=False)
    if required:
        monkeypatch.setenv("COSMOS_REQUIRE_TEST_PROBES", "1")
    else:
        monkeypatch.delenv("COSMOS_REQUIRE_TEST_PROBES", raising=False)
    if required and not instrumented:
        with pytest.raises(pytest.UsageError, match="--features test-probes"):
            plugin.pytest_sessionstart(None)
    else:
        plugin.pytest_sessionstart(None)
