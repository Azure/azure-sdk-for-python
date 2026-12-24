import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "automation_sdk_get_changes.ps1"


@pytest.fixture(params=["pwsh", "powershell"])
def shell(request):
    executable = shutil.which(request.param)
    if not executable:
        pytest.skip(f"{request.param} is not installed")
    return executable


@pytest.fixture
def detector_script(tmp_path):
    repo = tmp_path / "SDK repo with spaces"
    package = repo / "azure-mgmt-example"
    package.mkdir(parents=True)
    changelog = package / "CHANGELOG.md"
    changelog.write_text("# Release History\n", encoding="utf-8")
    modules = tmp_path / "modules"
    module = modules / "packaging_tools"
    module.mkdir(parents=True)
    (module / "__init__.py").write_text("", encoding="utf-8")
    (module / "sdk_changelog.py").write_text(
        """
import argparse
import json
import os
from pathlib import Path
import sys

parser = argparse.ArgumentParser()
parser.add_argument("--package-path")
parser.add_argument("--output-json")
args = parser.parse_args()
assert Path(args.package_path).is_dir()
output = Path(args.output_json)
mode = os.environ["DETECTOR_TEST_MODE"]
print("detector started", flush=True)
if mode == "traceback":
    raise RuntimeError("comparison failed without a logging marker")
if mode == "exit":
    print("native failure without a logging marker", file=sys.stderr)
    sys.exit(17)
if mode == "missing":
    sys.exit(0)
if mode == "stderr":
    print("informational stderr", file=sys.stderr, flush=True)
if mode == "error-text":
    print("[ERROR] is text, not an exit status", flush=True)
if mode == "unicode":
    print("non-ASCII diagnostic: \\u4e2d\\u6587", flush=True)
output.parent.mkdir(parents=True, exist_ok=True)
if mode == "malformed":
    output.write_text("{", encoding="utf-8")
elif mode == "invalid-type":
    output.write_text(json.dumps({"changes": "", "hasBreakingChange": "false"}), encoding="utf-8")
elif mode == "array":
    output.write_text(json.dumps([{"changes": "", "hasBreakingChange": False}]), encoding="utf-8")
else:
    output.write_text(json.dumps({"changes": "", "hasBreakingChange": False}), encoding="utf-8")
""",
        encoding="utf-8",
    )
    env = os.environ.copy()
    env["PYTHONPATH"] = str(modules)
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
    env["PYTHONIOENCODING"] = "utf-8"
    return repo, package, env


def _run(shell, repo, package, env, output, *extra):
    return subprocess.run(
        [
            shell,
            "-NoLogo",
            "-NoProfile",
            "-NonInteractive",
            "-File",
            str(SCRIPT),
            "-SdkRepoPath",
            str(repo),
            "-PackagePath",
            str(package),
            "-OutputJsonFile",
            str(output),
            *extra,
        ],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )


@pytest.mark.parametrize("mode", ["exit", "traceback", "missing", "malformed", "invalid-type", "array"])
def test_wrapper_fails_and_removes_stale_or_invalid_output(shell, detector_script, mode):
    repo, package, env = detector_script
    env["DETECTOR_TEST_MODE"] = mode
    output = repo / "changes.json"
    output.write_text('{"changes": "", "hasBreakingChange": false}', encoding="utf-8")

    result = _run(shell, repo, package, env, output)

    assert result.returncode != 0, result.stdout + result.stderr
    assert not output.exists()
    log = Path(str(output) + ".log").read_text(encoding="utf-8")
    assert "detector started" in log
    assert "Python exit code:" in log
    assert "[ERROR]" in log
    if mode == "traceback":
        assert "Traceback" in log
        assert "RuntimeError: comparison failed" in log
    if mode == "exit":
        assert result.returncode == 17
        assert "native failure without a logging marker" in log
    assert (package / "CHANGELOG.md").read_text() == "# Release History\n"


@pytest.mark.parametrize("mode", ["success", "stderr", "error-text", "unicode"])
def test_wrapper_success_depends_on_exit_status_and_valid_report(shell, detector_script, mode):
    repo, package, env = detector_script
    env["DETECTOR_TEST_MODE"] = mode
    output = Path("output folder") / "changes.json"
    log = repo / "logs" / "detector.log"

    result = _run(shell, repo, package, env, output, "-LogFile", str(log))

    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads((repo / output).read_text()) == {"changes": "", "hasBreakingChange": False}
    content = log.read_text(encoding="utf-8")
    assert "Running command:" in content
    assert "SDK change detection succeeded" in content
    if mode == "stderr":
        assert "informational stderr" in content
    if mode == "error-text":
        assert "[ERROR] is text, not an exit status" in content
    if mode == "unicode":
        assert "non-ASCII diagnostic: \u4e2d\u6587" in content


def test_wrapper_rejects_input_output_collision(shell, detector_script):
    repo, package, env = detector_script
    env["DETECTOR_TEST_MODE"] = "success"
    changelog = package / "CHANGELOG.md"
    result = _run(shell, repo, package, env, changelog)
    assert result.returncode != 0
    assert changelog.read_text() == "# Release History\n"


def test_wrapper_logs_missing_python(shell, detector_script, tmp_path):
    repo, package, env = detector_script
    env["PATH"] = str(tmp_path / "empty-path")
    output = repo / "changes.json"
    result = _run(shell, repo, package, env, output)
    assert result.returncode != 0
    assert not output.exists()
    assert "[ERROR]" in Path(str(output) + ".log").read_text(encoding="utf-8")


def test_wrapper_log_failure_is_visible_on_console(shell, detector_script):
    repo, package, env = detector_script
    output = repo / "changes.json"
    result = _run(shell, repo, package, env, output, "-LogFile", str(package))
    assert result.returncode != 0
    assert "[ERROR]" in result.stdout + result.stderr
    assert not output.exists()
