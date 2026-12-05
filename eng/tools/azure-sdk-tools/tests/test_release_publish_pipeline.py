# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------

"""Checks which files each publishing step would send, with and without skipPublishSdist.

The steps run with a stand-in for twine that records its arguments, so the tests see the
files that would be uploaded without contacting any feed.
"""

import glob
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[4]
TEMPLATES = REPO_ROOT / "eng" / "pipelines" / "templates"
PACKAGE = "azure-cosmos"
RELEASE_FILES = ("azure_cosmos-4.15.0-cp310-abi3-win_amd64.whl", "azure_cosmos-4.15.0.tar.gz")
ALPHA_FILES = ("azure_cosmos-4.15.0a20261204001-cp310-abi3-win_amd64.whl", "azure_cosmos-4.15.0a20261204001.tar.gz")
CONDITION = re.compile(r"^\$\{\{\s*if\s+(eq|ne)\(parameters\.([\w.]+),\s*'([^']*)'\)\s*\}\}$")
EXPRESSION = re.compile(r"\$\{\{\s*parameters\.([\w.]+)\s*\}\}")
FAKE_TWINE = """
function twine {
    $flat = @($args | ForEach-Object { $_ })
    Add-Content -LiteralPath $env:TWINE_LOG -Value ($flat | ConvertTo-Json -Compress)
    $global:LASTEXITCODE = 0
}
"""

# The flag values a package can have: set, set to false, and not set.
WHEELS_ONLY = {"Artifact.skipPublishSdist": "true"}
PUBLISH_BOTH = [{"Artifact.skipPublishSdist": "false"}, {}]


def expand(steps, values):
    """Keep the steps whose template `if`/`else` conditions hold for these parameter values."""
    selected = []
    previous = None
    for step in steps:
        key = next(iter(step)) if isinstance(step, dict) and len(step) == 1 else None
        match = CONDITION.match(key) if key else None
        if match:
            operator, name, expected = match.groups()
            equal = values.get(name, "").lower() == expected.lower()
            previous = equal if operator == "eq" else not equal
            if previous:
                selected.extend(expand(step[key], values))
        elif key and re.match(r"^\$\{\{\s*else\s*\}\}$", key):
            assert previous is not None, "else without if"
            if not previous:
                selected.extend(expand(step[key], values))
            previous = None
        else:
            assert not (key and key.startswith("${{")), f"unsupported template condition: {key}"
            selected.append(step)
            previous = None
    return selected


def render(text, values, macros):
    text = EXPRESSION.sub(lambda match: values.get(match.group(1), ""), text)
    for name, value in macros.items():
        text = text.replace(f"$({name})", value)
    return text


def find_deployment(node, name):
    if isinstance(node, dict):
        if node.get("deployment") == name:
            return node
        node = list(node.values())
    if isinstance(node, list):
        for child in node:
            found = find_deployment(child, name)
            if found:
                return found
    return None


def run_steps(steps, values, macros, tmp_path):
    """Run the selected steps and return the twine uploads, as (repository, file names), and
    whether every step succeeded."""
    log = tmp_path / "twine.log"
    log.write_text("")
    uploads = []
    for step in steps:
        if "pwsh" in step:
            powershell = shutil.which("pwsh")
            if not powershell:
                pytest.skip("PowerShell is required to execute pipeline scripts")
            environment = {k: v for k, v in os.environ.items() if k != "BUILDTARGETINGSTRING"}
            result = subprocess.run(
                [powershell, "-NoProfile", "-NonInteractive", "-Command",
                 FAKE_TWINE + render(step["pwsh"], values, macros)],
                env={**environment, "TWINE_LOG": str(log)},
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            uploads += _twine_calls(log)
            if result.returncode:
                return uploads, False
        elif "script" in step:
            # The default upload steps are bash with `set -e`; twine expands each pattern and fails
            # when nothing matches. Reproduce that here so these tests do not need bash.
            for line in render(step["script"], values, macros).splitlines():
                tokens = line.split()
                if tokens[:2] != ["twine", "upload"]:
                    continue
                files = sorted(glob.glob(tokens[-1]))
                if not files:
                    return uploads, False
                uploads.append((tokens[3], [Path(file).name for file in files]))
    return uploads, True


def _twine_calls(log):
    calls = []
    for line in log.read_text().splitlines():
        arguments = json.loads(line)
        arguments = arguments if isinstance(arguments, list) else [arguments]
        assert arguments[:2] == ["upload", "--repository"]
        files = sorted(file for pattern in arguments[5:] for file in glob.glob(pattern))
        calls.append((arguments[2], [Path(file).name for file in files]))
    log.write_text("")
    return calls


def release(tmp_path, flag, public_feed, files, stale=()):
    """Run the release job's publishing steps and return what each destination received."""
    workspace = tmp_path / "workspace"
    package = workspace / "packages" / PACKAGE
    package.mkdir(parents=True)
    for name in files:
        (package / name).write_text(name)
    staging = workspace / "esrp-release" / "packages" / PACKAGE
    if stale:
        staging.mkdir(parents=True)
        for name in stale:
            (staging / name).write_text(name)
    values = {
        "Artifact.name": PACKAGE,
        "ArtifactName": "packages",
        "PublicFeed": public_feed,
        "DevFeedName": "dev-feed",
        **flag,
    }
    macros = {"Pipeline.Workspace": workspace.as_posix(), "PYPIRC_PATH": (tmp_path / "pypirc").as_posix()}
    template = yaml.safe_load((TEMPLATES / "stages" / "release-artifact.yml").read_text())
    deployment = find_deployment(template, "PublishPackage")
    steps = expand(deployment["strategy"]["runOnce"]["deploy"]["steps"], values)
    if public_feed == "PyPi":
        (esrp,) = [step for step in steps if step.get("template", "").endswith("/esrp-publish.yml")]
        assert render(esrp["parameters"]["targetFolder"], values, macros) == staging.as_posix()
    uploads, succeeded = run_steps(steps, values, macros, tmp_path)
    staged = sorted(path.name for path in staging.glob("*")) if staging.exists() else []
    return staged, uploads, succeeded


def alpha(tmp_path, flag, files):
    package = tmp_path / "signed" / PACKAGE
    package.mkdir(parents=True)
    for name in files:
        (package / name).write_text(name)
    values = {"Artifact.name": PACKAGE, "PackagePath": package.as_posix(), **flag}
    macros = {"DevFeedName": "dev-feed", "PYPIRC_PATH": (tmp_path / "pypirc").as_posix()}
    steps = yaml.safe_load((TEMPLATES / "steps" / "publish-alpha-package.yml").read_text())["steps"]
    return run_steps(steps, values, macros, tmp_path)


def test_release_to_pypi_stages_only_the_wheel(tmp_path):
    staged, uploads, succeeded = release(tmp_path, WHEELS_ONLY, "PyPi", RELEASE_FILES)
    assert succeeded
    assert staged == [RELEASE_FILES[0]]
    assert uploads == [("dev-feed", [RELEASE_FILES[0]])]


def test_release_to_other_feed_uploads_only_the_wheel(tmp_path):
    staged, uploads, succeeded = release(tmp_path, WHEELS_ONLY, "public-feed", RELEASE_FILES)
    assert succeeded
    assert staged == []
    assert uploads == [("public-feed", [RELEASE_FILES[0]]), ("dev-feed", [RELEASE_FILES[0]])]


@pytest.mark.parametrize("public_feed", ["PyPi", "public-feed"])
def test_release_fails_when_only_an_archive_was_built(tmp_path, public_feed):
    staged, uploads, succeeded = release(tmp_path, WHEELS_ONLY, public_feed, RELEASE_FILES[1:])
    assert not succeeded
    assert staged == []
    assert uploads == []


@pytest.mark.parametrize("stale", ["azure_cosmos-4.14.0.tar.gz", "azure_cosmos-4.14.0-cp310-abi3-win_amd64.whl"])
def test_release_to_pypi_drops_files_left_by_an_earlier_run(tmp_path, stale):
    staged, uploads, succeeded = release(tmp_path, WHEELS_ONLY, "PyPi", RELEASE_FILES, stale=[stale])
    assert succeeded
    assert staged == [RELEASE_FILES[0]]
    assert uploads == [("dev-feed", [RELEASE_FILES[0]])]


@pytest.mark.parametrize("flag", PUBLISH_BOTH)
@pytest.mark.parametrize("public_feed", ["PyPi", "public-feed"])
def test_release_without_the_flag_publishes_wheel_and_archive(tmp_path, flag, public_feed):
    staged, uploads, succeeded = release(tmp_path, flag, public_feed, RELEASE_FILES)
    assert succeeded
    both = sorted(RELEASE_FILES)
    if public_feed == "PyPi":
        assert staged == both
        feeds = ["dev-feed"]
    else:
        assert staged == []
        feeds = ["public-feed", "dev-feed"]
    assert uploads == [(feed, [name]) for feed in feeds for name in RELEASE_FILES]


def test_daily_build_uploads_only_the_wheel(tmp_path):
    uploads, succeeded = alpha(tmp_path, WHEELS_ONLY, ALPHA_FILES)
    assert succeeded
    assert uploads == [("dev-feed", [ALPHA_FILES[0]])]


def test_daily_build_with_only_an_archive_uploads_nothing(tmp_path):
    uploads, succeeded = alpha(tmp_path, WHEELS_ONLY, ALPHA_FILES[1:])
    assert succeeded
    assert uploads == []


@pytest.mark.parametrize("flag", PUBLISH_BOTH)
def test_daily_build_without_the_flag_uploads_wheel_and_archive(tmp_path, flag):
    uploads, succeeded = alpha(tmp_path, flag, ALPHA_FILES)
    assert succeeded
    assert uploads == [("dev-feed", [ALPHA_FILES[0]]), ("dev-feed", [ALPHA_FILES[1]])]
