# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

function Get-RerecordTestPaths {
    param([string]$TestScriptRoot)

    $skillRoot = (Resolve-Path (Join-Path $TestScriptRoot "..")).Path
    $repositoryPackageRoot = (Resolve-Path (Join-Path $TestScriptRoot "..\..\..\..")).Path
    $venvPython = Join-Path $repositoryPackageRoot ".venv\Scripts\python.exe"
    [pscustomobject]@{
        Resolver = Join-Path $skillRoot "scripts\ResolveTestRecordings.ps1"
        SecretScanner = Join-Path $skillRoot "scripts\FindRecordingSecrets.ps1"
        Runner = Join-Path $skillRoot "scripts\InvokeTestRecording.ps1"
        Publisher = Join-Path $skillRoot "scripts\OpenRecordingsPullRequest.ps1"
        PythonExecutable = if (Test-Path -LiteralPath $venvPython) { $venvPython } else { "python" }
    }
}

function Invoke-TestGit {
    param([string]$Root, [Parameter(ValueFromRemainingArguments = $true)][string[]]$Arguments)
    $output = @(& git -C $Root @Arguments 2>&1)
    if ($LASTEXITCODE -ne 0) {
        throw "git $($Arguments -join ' ') failed: $($output -join [Environment]::NewLine)"
    }
    ($output -join [Environment]::NewLine).Trim()
}

function Initialize-TestRepository {
    param([string]$Root)
    New-Item -ItemType Directory -Path $Root -Force | Out-Null
    Invoke-TestGit $Root init --initial-branch=main | Out-Null
    Invoke-TestGit $Root config user.email test@example.com | Out-Null
    Invoke-TestGit $Root config user.name "Recording Tests" | Out-Null
}

function Write-TestFile {
    param([string]$Path, [string]$Content)
    New-Item -ItemType Directory -Path (Split-Path -Parent $Path) -Force | Out-Null
    [System.IO.File]::WriteAllText($Path, $Content, [System.Text.UTF8Encoding]::new($false))
}

function Write-TestAssetsFile {
    param([string]$Path, [string]$Tag)
    $content = [ordered]@{
        AssetsRepo = "Azure/azure-sdk-assets"
        AssetsRepoPrefixPath = "python"
        TagPrefix = "python/ai/azure-ai-projects"
        Tag = $Tag
    } | ConvertTo-Json
    Write-TestFile $Path $content
}

# A JWT-shaped value, assembled at runtime so that no secret-shaped literal is committed.
function Get-FakeJwt {
    # cspell:disable-next-line
    ("ey" + "JhbGciOiJub25lIn0"), ("ey" + "JzdWIiOiJyZWFsLXVzZXIifQ"), "c2lnbmF0dXJlLXZhbHVl" -join "."
}

function New-SyntheticRecordingRepository {
    param([string]$Root, [switch]$WithoutCustomVariable)

    $repositoryRoot = Join-Path $Root "repo"
    $packageRoot = Join-Path $repositoryRoot "sdk\ai\azure-ai-projects"
    Initialize-TestRepository $repositoryRoot
    Write-TestFile (Join-Path $repositoryRoot ".gitignore") ".assets/`n__pycache__/`n.pytest_cache/`n"
    Write-TestAssetsFile (Join-Path $packageRoot "assets.json") "python/ai/azure-ai-projects_root0"
    Write-TestAssetsFile (Join-Path $packageRoot "tests\recordings\agents\assets.json") "python/ai/azure-ai-projects_agents0"

    Write-TestFile (Join-Path $packageRoot "tests\conftest.py") @'
import os

SERVICE_DEFAULTS = {
    "foundry_project_endpoint": "https://sanitized.example.test",
    "foundry_model_name": "sanitized-model",
    "unused_connection_id": "sanitized-unused",
}
OPTIONS = ["azure_test_run_live", "azure_skip_live_recording", *SERVICE_DEFAULTS]


def pytest_addoption(parser):
    for name in OPTIONS:
        parser.addoption(f"--{name}", dest=name)


def pytest_configure(config):
    for name in OPTIONS:
        value = config.getoption(name)
        if value is None:
            value = SERVICE_DEFAULTS.get(name)
        if value is not None:
            os.environ[name.upper()] = value
'@

    Write-TestFile (Join-Path $packageRoot "tests\test_base.py") @'
import functools
import json
import os
from enum import Enum, auto
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = PACKAGE_ROOT.parents[2]
CLONES = {"agents": "agentsclone", "other": "rootclone"}


def EnvironmentVariableLoader(directory, **defaults):
    def decorator(function):
        @functools.wraps(function)
        def wrapper(*args, **kwargs):
            live = os.environ.get("AZURE_TEST_RUN_LIVE") == "true"
            for key, default in defaults.items():
                kwargs[key] = os.environ[key.upper()] if live else default
            return function(*args, **kwargs)

        return wrapper

    return decorator


class EnvVar(str, Enum):
    @staticmethod
    def _generate_next_value_(name, start, count, last_values):
        return name

    foundry_project_endpoint = auto()
    foundry_model_name = auto()
    unused_connection_id = auto()


envVars = {
    EnvVar.foundry_project_endpoint: "https://sanitized.example.test",
    EnvVar.foundry_model_name: "sanitized-model",
    EnvVar.unused_connection_id: "sanitized-unused",
}


def _preparer_kwargs(keys):
    return {EnvVar(key).value: envVars[EnvVar(key)] for key in keys}


def queryServicePreparer(*keys):
    return EnvironmentVariableLoader("", **_preparer_kwargs(keys))


customPreparer = functools.partial(
    EnvironmentVariableLoader,
    "",
    foundry_project_endpoint="https://sanitized.example.test",
    oauth_connection_id="sanitized-oauth",
)


def is_recording():
    return os.environ.get("AZURE_TEST_RUN_LIVE") == "true" and os.environ.get("AZURE_SKIP_LIVE_RECORDING") != "true"


def record_or_play(area, file_name, class_name, test_name, entries):
    """Stand in for the Test Proxy: write the recording when recording, and require it in playback."""
    recording = (
        REPOSITORY_ROOT / ".assets" / CLONES[area] / "python" / "sdk" / "ai" / "azure-ai-projects" / "tests"
        / "recordings" / area / f"{file_name}{class_name}{test_name}.json"
    )
    if is_recording():
        recording.parent.mkdir(parents=True, exist_ok=True)
        recording.write_text(json.dumps({"Entries": entries, "Variables": {}}, indent=2), encoding="utf-8")
    elif not recording.is_file():
        raise RuntimeError(f"No recording: {recording}")


class TestBase:
    def create_client(self, **kwargs):
        return kwargs.pop("foundry_project_endpoint")
'@

    Write-TestFile (Join-Path $packageRoot "tests\agents\test_agents_synthetic.py") @'
import os

import pytest
from test_base import EnvVar, TestBase, customPreparer, is_recording, queryServicePreparer, record_or_play

FILE = "test_agents_synthetic.py"
CLASS = "TestAgentsSynthetic"


class TestAgentsSynthetic(TestBase):
    @queryServicePreparer(*EnvVar)
    def test_crud(self, **kwargs):
        model = kwargs.get("foundry_model_name")
        endpoint = self.create_client(**kwargs)
        if is_recording():
            assert (model, endpoint) == ("real-model", "https://real.example.test")
        elif os.environ.get("AZURE_TEST_RUN_LIVE") == "false":
            assert (model, endpoint) == ("sanitized-model", "https://sanitized.example.test")
        record_or_play("agents", FILE, CLASS, "test_crud", [{"ResponseBody": {"name": "agent"}}])

    @customPreparer()
    def test_custom(self, **kwargs):
        connection = kwargs["oauth_connection_id"]
        if is_recording():
            assert connection == "real-oauth"
        record_or_play("agents", FILE, CLASS, "test_custom", [{"ResponseBody": {"connection": "sanitized-oauth"}}])

    @queryServicePreparer(*EnvVar)
    def test_flaky(self, **kwargs):
        if not is_recording():
            pytest.fail("synthetic playback failure")
        record_or_play("agents", FILE, CLASS, "test_flaky", [{"ResponseBody": {}}])

    @queryServicePreparer(*EnvVar)
    def test_skipped(self, **kwargs):
        if not is_recording():
            pytest.skip("synthetic playback skip")
        record_or_play("agents", FILE, CLASS, "test_skipped", [{"ResponseBody": {}}])

    @queryServicePreparer(*EnvVar)
    def test_leaky(self, **kwargs):
        # cspell:disable-next-line
        token = ".".join(["ey" + "JhbGciOiJub25lIn0", "ey" + "JzdWIiOiJyZWFsLXVzZXIifQ", "c2lnbmF0dXJlLXZhbHVl"])
        record_or_play("agents", FILE, CLASS, "test_leaky", [{"ResponseBody": {"note": token}}])

    @pytest.mark.parametrize("variant", ["one", "two"])
    @queryServicePreparer(*EnvVar)
    def test_variant(self, variant, **kwargs):
        record_or_play("agents", FILE, CLASS, f"test_variant[{variant}]", [{"ResponseBody": {"variant": variant}}])
'@

    Write-TestFile (Join-Path $packageRoot "tests\other\test_other.py") @'
import os

from test_base import EnvVar, TestBase, queryServicePreparer, record_or_play


class TestOther(TestBase):
    @queryServicePreparer(*EnvVar)
    def test_other(self, **kwargs):
        os.environ.get("DIRECT_OPTIONAL")
        record_or_play("other", "test_other.py", "TestOther", "test_other", [{"ResponseBody": {}}])

    def test_direct(self):
        assert os.environ["DIRECT_REQUIRED"]
'@

    Write-TestFile (Join-Path $packageRoot "tests\samples\test_samples.py") @'
def test_sample():
    pass
'@

    $envLines = @(
        "FOUNDRY_PROJECT_ENDPOINT=https://real.example.test",
        "FOUNDRY_MODEL_NAME=real-model",
        "GIT_COMMIT_OWNER=Recording Tests",
        "GIT_COMMIT_EMAIL=recording@example.test"
    )
    if (-not $WithoutCustomVariable) {
        $envLines += "OAUTH_CONNECTION_ID=real-oauth"
    }
    Write-TestFile (Join-Path $packageRoot ".env") (($envLines -join "`n") + "`n")

    Write-TestFile (Join-Path $repositoryRoot "scripts\manage_recordings.py") @'
import json
import os
import sys
from pathlib import Path

verb = sys.argv[1]
assets_path = Path.cwd() / sys.argv[sys.argv.index("-p") + 1]
if verb == "push" and os.environ.get("SYNTHETIC_PUSH_NOOP") != "1":
    assets = json.loads(assets_path.read_text(encoding="utf-8"))
    assets["Tag"] = assets["Tag"] + "-pushed"
    assets_path.write_text(json.dumps(assets, indent=2), encoding="utf-8")
    Path(os.environ.get("SYNTHETIC_PUSH_LOG", os.devnull)).write_text(
        os.environ.get("GIT_COMMIT_OWNER", ""), encoding="utf-8"
    )
print(f"synthetic {verb} {assets_path.name}")
'@

    Write-TestFile (Join-Path $Root "conflict-check.ps1") @'
[CmdletBinding()]
param([string]$PackageRoot, [string]$AssetsJsonPath, [string]$BaseBranch)
[pscustomobject]@{ AssetsJson = $AssetsJsonPath; AssetRelationship = "synthetic"; SafeToRecord = $true }
'@
    Write-TestFile (Join-Path $Root "cleanup.ps1") @'
[CmdletBinding()]
param([string]$PackageRoot)
New-Item -ItemType File -Path (Join-Path $PackageRoot "cleanup-called.txt") -Force | Out-Null
'@

    Invoke-TestGit $repositoryRoot add . | Out-Null
    Invoke-TestGit $repositoryRoot commit -m "synthetic package" | Out-Null

    $assetsRoot = Join-Path $repositoryRoot ".assets"
    $recordingsRelative = "python\sdk\ai\azure-ai-projects\tests\recordings"
    foreach ($clone in @(
            @{ Name = "agentsclone"; Assets = "sdk/ai/azure-ai-projects/tests/recordings/agents/assets.json"; Tag = "python/ai/azure-ai-projects_agents0"; Area = "agents"; Seed = "test_agents_synthetic.pyTestAgentsSynthetictest_crud.json" },
            @{ Name = "rootclone"; Assets = "sdk/ai/azure-ai-projects/assets.json"; Tag = "python/ai/azure-ai-projects_root0"; Area = "other"; Seed = "test_other.pyTestOthertest_other.json" }
        )) {
        $clonePath = Join-Path $assetsRoot $clone.Name
        Initialize-TestRepository $clonePath
        Write-TestFile (Join-Path $clonePath (Join-Path $recordingsRelative "$($clone.Area)\$($clone.Seed)")) '{"Entries": [], "Variables": {}}'
        Invoke-TestGit $clonePath add . | Out-Null
        Invoke-TestGit $clonePath commit -m "recordings" | Out-Null
        Write-TestFile (Join-Path $assetsRoot "breadcrumb\$($clone.Name).breadcrumb") "$($clone.Assets);$($clone.Name);$($clone.Tag)"
    }

    [pscustomobject]@{
        Root = $Root
        RepositoryRoot = $repositoryRoot
        PackageRoot = $packageRoot
        AgentsClone = Join-Path $assetsRoot "agentsclone"
        RootClone = Join-Path $assetsRoot "rootclone"
        AgentsRecordings = Join-Path $assetsRoot "agentsclone\$recordingsRelative\agents"
        ConflictCheck = Join-Path $Root "conflict-check.ps1"
        Cleanup = Join-Path $Root "cleanup.ps1"
    }
}
