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


@pytest.mark.parametrize(
    "mode",
    [
        "error",
        "timestamp-error",
        "exit",
        "traceback",
        "missing",
        "warning",
        "timestamp-warning",
        "success",
        "input-collision",
        "missing-package",
        "missing-package-output",
        "log-directory",
        "error-stop",
        "exit-stop",
    ],
)
def test_wrapper_uses_error_logs_and_native_exit_status(shell, tmp_path, mode):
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
import logging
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
print("informational stderr", file=sys.stderr, flush=True)
if mode == "traceback":
    raise RuntimeError("comparison failed without a logging marker")
if mode in ("exit", "exit-stop"):
    print("native failure without a logging marker", file=sys.stderr)
    sys.exit(17)
if mode == "missing":
    sys.exit(0)
if mode in ("error", "error-stop"):
    print("[ERROR] comparison failed despite native exit zero", flush=True)
if mode == "warning":
    print("[INFO] [ERROR] diagnostic from the recovered primary comparator", flush=True)
    print("[WARNING] primary failed, fallback succeeded", flush=True)
if mode.startswith("timestamp-"):
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s", datefmt="%Y-%m-%d %X"
    )
    if mode == "timestamp-error":
        logging.error("comparison failed despite native exit zero")
    else:
        logging.info("[ERROR] diagnostic from the recovered primary comparator")
        logging.warning("primary failed, fallback succeeded")
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(json.dumps({"changes": "", "hasBreakingChange": False}), encoding="utf-8")
""",
        encoding="utf-8",
    )
    env = os.environ.copy()
    env["PYTHONPATH"] = str(modules)
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
    env["DETECTOR_TEST_MODE"] = mode
    if mode == "missing-package-output":
        package = repo / "missing-package"
    output = changelog if mode == "input-collision" else repo / "output folder" / "changes.json"
    if mode == "missing-package-output":
        output = package / "changes.json"
    else:
        output.parent.mkdir(exist_ok=True)
    if mode not in ("input-collision", "missing-package-output"):
        output.write_text('{"changes": "stale report", "hasBreakingChange": false}', encoding="utf-8")
    if mode == "log-directory":
        Path(str(output) + ".log").mkdir()
    invocation = [
        "-File",
        str(SCRIPT),
        "-SdkRepoPath",
        str(repo),
        "-PackagePath",
        str((package / "missing").relative_to(repo)) if mode == "missing-package" else str(package),
        "-OutputJsonFile",
        str(output.relative_to(repo)) if mode == "warning" else str(output),
    ]
    if mode.endswith("-stop"):
        quoted = ["'" + str(path).replace("'", "''") + "'" for path in (SCRIPT, repo, package, output)]
        invocation = [
            "-Command",
            "$ErrorActionPreference = 'Stop'; "
            f"& {quoted[0]} -SdkRepoPath {quoted[1]} -PackagePath {quoted[2]} -OutputJsonFile {quoted[3]}; "
            "exit $LASTEXITCODE",
        ]
    result = subprocess.run(
        [
            shell,
            "-NoLogo",
            "-NoProfile",
            "-NonInteractive",
            *invocation,
        ],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    assert changelog.read_text() == "# Release History\n"
    if mode in ("log-directory", "input-collision"):
        assert result.returncode != 0, result.stdout + result.stderr
        if mode == "log-directory":
            assert not output.exists()
            assert "detector started" not in result.stdout + result.stderr
        else:
            assert "[ERROR]" in result.stdout + result.stderr
        return
    log = Path(str(output) + ".log").read_text(encoding="utf-8-sig")
    if mode in ("success", "warning", "timestamp-warning"):
        assert result.returncode == 0, result.stdout + result.stderr
        assert json.loads(output.read_text()) == {"changes": "", "hasBreakingChange": False}
    else:
        assert result.returncode != 0, result.stdout + result.stderr
        assert "[ERROR]" in log
        if mode != "input-collision":
            assert not output.exists()
    if mode not in ("input-collision", "missing-package", "missing-package-output"):
        assert "Running command:" in log
        assert "Python exit code:" in log
        assert "informational stderr" in log
        assert "detector started" in log
    if mode == "traceback":
        assert "Traceback" in log
        assert "RuntimeError: comparison failed" in log
    if mode in ("exit", "exit-stop"):
        assert result.returncode == 17
        assert "native failure without a logging marker" in log
    if mode in ("warning", "timestamp-warning"):
        assert "[WARNING] primary failed, fallback succeeded" in log
    if mode in ("missing-package", "missing-package-output"):
        assert "PackagePath is not a directory" in log
        assert "detector started" not in log
