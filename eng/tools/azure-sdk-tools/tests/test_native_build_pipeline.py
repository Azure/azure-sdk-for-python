# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------

import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[4]
TEMPLATES = REPO_ROOT / "eng" / "pipelines" / "templates"
RUST_GATE = "${{ if parameters.InstallMsRustToolchain }}"
RUST_PARAMETERS = (
    "InstallMsRustToolchain",
    "MsRustWorkingDirectory",
    "MsRustToolchainFeed",
    "MsRustAdditionalTargets",
)


def load_template(relative_path):
    return yaml.safe_load((TEMPLATES / relative_path).read_text())


def run_powershell(script, **environment):
    powershell = shutil.which("pwsh")
    if not powershell:
        pytest.skip("PowerShell is required to execute pipeline scripts")
    return subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
        env={**os.environ, **environment},
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def write_rust_pins(directory, public="1.97.0", internal="ms-prod-1.97", settings=""):
    (directory / "rust-toolchain.toml").write_text(f'[toolchain]\nchannel = "{public}"\n{settings}')
    (directory / "ms-rust-toolchain.toml").write_text(f'[toolchain]\nchannel = "{internal}"\n{settings}')


def run_rust_script(name, *arguments):
    return subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "eng" / "scripts" / name),
            *map(str, arguments),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def test_analysis_checkout_has_history_for_api_comparison():
    jobs = load_template("jobs/ci.yml")
    analyze = next(job for job in jobs["jobs"] if job.get("job") == "Analyze")
    assert analyze["steps"][0] == {
        "checkout": "self",
        "${{ if eq(variables['Build.Reason'], 'PullRequest') }}": {"fetchDepth": 0, "fetchTags": False},
    }


def test_rust_support_is_disabled_by_default_and_forwarded():
    archetype = load_template("stages/archetype-sdk-client.yml")
    jobs = load_template("jobs/ci.yml")
    build = load_template("steps/build-package-artifacts.yml")
    for template in (archetype, jobs, build):
        defaults = {
            parameter["name"]: parameter["default"]
            for parameter in template["parameters"]
            if parameter["name"] in RUST_PARAMETERS
        }
        assert defaults["InstallMsRustToolchain"] is False
        assert all(defaults[name] == "" for name in RUST_PARAMETERS[1:])

    build_stage = next(stage for stage in archetype["extends"]["parameters"]["stages"] if stage.get("stage") == "Build")
    forwarded = build_stage["jobs"][0]["parameters"]
    assert all(forwarded[name] == "${{ parameters." + name + " }}" for name in RUST_PARAMETERS)

    job_defaults = {parameter["name"]: parameter.get("default") for parameter in jobs["parameters"]}
    assert job_defaults["BuildTimeoutInMinutes"] == 90
    timeout_gate = "${{ if and(parameters.InstallMsRustToolchain, lt(parameters.BuildTimeoutInMinutes, 240)) }}"
    for job in jobs["jobs"]:
        if job.get("job") not in ("Build_Linux", "Build_Windows", "Build_MacOS"):
            continue
        assert job[timeout_gate]["timeoutInMinutes"] == 240
        assert job["${{ else }}"]["timeoutInMinutes"] == "${{ parameters.BuildTimeoutInMinutes }}"
        forwarded = template_step(job, "build-package-artifacts.yml")["parameters"]
        assert all(forwarded[name] == "${{ parameters." + name + " }}" for name in RUST_PARAMETERS)


def template_step(job, name):
    # Match by template rather than position; jobs may add steps around the build.
    return next(
        step for step in job["steps"] if isinstance(step, dict) and step.get("template", "").endswith("/" + name)
    )


def extended_build_step(job):
    return template_step(job, "build-extended-artifacts.yml")


def test_sbom_timeout_is_preserved_with_rust_documentation_configuration():
    jobs = load_template("jobs/ci.yml")
    build = load_template("steps/build-extended-artifacts.yml")
    for template in (jobs, build):
        timeout = next(
            parameter for parameter in template["parameters"] if parameter["name"] == "SbomGenerationTimeoutInMinutes"
        )
        assert timeout == {"name": "SbomGenerationTimeoutInMinutes", "type": "number", "default": 30}

    for job in jobs["jobs"]:
        if job.get("job") not in ("Build_Extended", "Build_Documentation"):
            continue
        assert extended_build_step(job)["parameters"]["SbomGenerationTimeoutInMinutes"] == (
            "${{ parameters.SbomGenerationTimeoutInMinutes }}"
        )


def test_rust_credentials_and_target_setup_are_opt_in():
    build = load_template("steps/build-package-artifacts.yml")
    install = next(step[RUST_GATE][0] for step in build["steps"] if RUST_GATE in step)
    assert install["template"].endswith("install-msrust-toolchain.yml")
    assert install["parameters"]["Condition"] == "and(succeeded(), eq(variables['ENABLE_EXTENSION_BUILD'], 'true'))"
    assert install["parameters"]["ToolchainFeed"] == "${{ parameters.MsRustToolchainFeed }}"
    assert install["parameters"]["${{ if eq(parameters.ArtifactSuffix, 'windows') }}"] == {
        "AdditionalTargets": "${{ parameters.MsRustAdditionalTargets }}"
    }

    generate = next(step for step in build["steps"] if step.get("displayName") == "Generate Packages")
    assert generate[RUST_GATE]["timeoutInMinutes"] == 210
    assert generate["${{ else }}"]["timeoutInMinutes"] == 80
    assert generate["env"]["LOGLEVEL"] == "$(SDK_BUILD_LOGLEVEL)"
    assert generate["env"]["TMPDIR"] == "$(Agent.TempDirectory)"
    assert generate["env"]["AZURESDK_CIBW_STATE_DIR"] == "$(Agent.WorkFolder)/.azure-sdk-python-cibw"
    assert generate["env"]["AZURESDK_REMOVE_CIBW_IMAGES"] is True
    assert generate["env"][RUST_GATE]["MSRUSTUP_ACCESS_TOKEN"] == "$(System.AccessToken)"
    assert generate["env"][RUST_GATE]["MSRUSTUP_TOOLCHAIN"] == "$(MSRUSTUP_TOOLCHAIN)"
    assert "MSRUSTUP_ACCESS_TOKEN" not in generate["env"]

    installer = load_template("steps/install-msrust-toolchain.yml")
    assert all(step["condition"] == "${{ parameters.Condition }}" for step in installer["steps"])
    cargo_auth = next(step for step in installer["steps"] if step.get("task") == "CargoAuthenticate@0")
    assert cargo_auth["env"] == {"SYSTEM_ACCESSTOKEN": "$(VSS_NUGET_ACCESSTOKEN)"}
    rust_task = next(step for step in installer["steps"] if step.get("task") == "RustInstaller@1")
    # workingDirectory is omitted because it would read the public pin.
    assert rust_task["inputs"] == {
        "toolchainFeed": "${{ parameters.ToolchainFeed }}",
        "rustVersion": "$(MsRustChannel)",
        "components": "$(MsRustComponents)",
        "additionalTargets": "$(MsRustTargets)",
    }

    provision = next(
        step for step in build["steps"] if step.get("displayName") == "Pre-provision CPython for cibuildwheel"
    )
    assert provision["env"]["INSTALL_MS_RUST_TOOLCHAIN"] == "${{ format('{0}', parameters.InstallMsRustToolchain) }}"
    assert "variable=AZURESDK_PYTHON_NUGET_FEED]" in provision["pwsh"]
    assert "variable=AZURESDK_PYTHON_ARM64_LIBS]true" in provision["pwsh"]
    assert "variable=PYTHON_ARM64_LIB_DIR]" not in provision["pwsh"]


def test_linux_rust_builds_cache_cargo_target_directories(tmp_path):
    from cibuildwheel.oci_container import OCIContainerEngineConfig

    build = load_template("steps/build-package-artifacts.yml")
    cache_gate = "${{ if and(parameters.InstallMsRustToolchain, ne(variables['System.TeamProject'], 'internal')) }}"
    gated = [step[cache_gate] for step in build["steps"] if cache_gate in step]
    assert len(gated) == 2
    (mount, cache), (prepare,) = gated
    for step in (mount, cache, prepare):
        assert "eq(variables['Agent.OS'], 'Linux')" in step["condition"]
        assert "eq(variables['ENABLE_EXTENSION_BUILD'], 'true')" in step["condition"]
    assert prepare["condition"].startswith("and(always()")

    result = run_powershell(mount["pwsh"].replace("$(Pipeline.Workspace)", str(tmp_path)))
    assert result.returncode == 0, result.stderr
    cache_path = tmp_path / "cargo-target-cache"
    assert cache_path.is_dir()
    variables = dict(re.findall(r"##vso\[task\.setvariable variable=(\w+)\](.+)", result.stdout))
    assert variables["CARGO_TARGET_CACHE"] == str(cache_path)
    engine = OCIContainerEngineConfig.from_config_string(variables["CIBW_CONTAINER_ENGINE_LINUX"])
    assert engine.name == "docker"
    assert engine.create_args == (
        f"--volume={cache_path}:/cargo-cache",
        "--env=CARGO_TARGET_DIR=/cargo-cache/target",
    )

    assert cache["task"] == "Cache@2"
    assert cache["inputs"]["path"] == "$(CARGO_TARGET_CACHE)"
    assert "Cargo.lock" in cache["inputs"]["key"] and "rust-toolchain.toml" in cache["inputs"]["key"]
    assert prepare["env"] == {"CACHE": "$(CARGO_TARGET_CACHE)"}
    assert "set -eu" in prepare["script"]
    assert (
        'sudo -n find "$CACHE/target" -xdev ! -uid "$uid" -exec chown --no-dereference "$uid:$gid" {} +'
        in prepare["script"]
    )
    assert 'find "$CACHE/target" -type d -name incremental -prune -exec rm -rf -- {} +' in prepare["script"]
    assert "-name wheels" not in prepare["script"]


@pytest.mark.skipif(
    os.name == "nt" or not shutil.which("bash"), reason="Bash is required to exercise the cleanup script"
)
def test_cargo_cache_cleanup_fails_when_ownership_change_fails(tmp_path):
    build = load_template("steps/build-package-artifacts.yml")
    cache_gate = "${{ if and(parameters.InstallMsRustToolchain, ne(variables['System.TeamProject'], 'internal')) }}"
    prepare = next(
        nested_step
        for step in build["steps"]
        if cache_gate in step
        for nested_step in step[cache_gate]
        if nested_step.get("displayName") == "Prepare Cargo target cache"
    )
    cache_path = tmp_path / "cargo-target-cache"
    (cache_path / "target").mkdir(parents=True)

    script = "sudo() { return 1; }\n" + prepare["script"]
    result = subprocess.run(
        ["bash", "-c", script],
        env={**os.environ, "CACHE": str(cache_path)},
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert result.returncode != 0


@pytest.mark.parametrize("rust", ["true", "false"])
def test_windows_provisioning_configuration(tmp_path, rust):
    build = load_template("steps/build-package-artifacts.yml")
    provision = next(
        step for step in build["steps"] if step.get("displayName") == "Pre-provision CPython for cibuildwheel"
    )
    assert provision["condition"] == (
        "and(succeeded(), eq(variables['Agent.OS'], 'Windows_NT'), eq(variables['ENABLE_EXTENSION_BUILD'], 'true'))"
    )
    script = provision["pwsh"].replace("$(Agent.TempDirectory)", str(tmp_path))
    result = run_powershell(script, INSTALL_MS_RUST_TOOLCHAIN=rust)
    assert result.returncode == 0, result.stderr
    assert "variable=CIBW_CACHE_PATH]" in result.stdout
    assert (
        "variable=AZURESDK_PYTHON_NUGET_FEED]"
        "https://pkgs.dev.azure.com/azure-sdk/public/_packaging/azure-sdk-for-net/nuget/v3/index.json"
    ) in result.stdout
    assert ("variable=AZURESDK_PYTHON_ARM64_LIBS]true" in result.stdout) is (rust == "true")
    assert "variable=PYTHON_ARM64_LIB_DIR]" not in result.stdout


def test_dev_requirements_share_selected_target_provisioning(tmp_path):
    steps = [step for step in load_template("jobs/live.tests.yml")["jobs"][0]["steps"] if isinstance(step, dict)]
    provision = next(step for step in steps if step.get("displayName") == "Pre-provision CPython for cibuildwheel")
    assert provision["condition"] == (
        "and(succeeded(), eq(variables['Agent.OS'], 'Windows_NT'), eq(variables['CIBUILDWHEEL_DEV_REQ'], 'true'))"
    )
    configure = next(
        step for step in steps if step.get("displayName") == "Configure cibuildwheel for dev requirement builds"
    )
    assert "variable=CIBW_ARCHS]native" in configure["pwsh"]
    assert "nuget install" not in provision["pwsh"]
    assert "3.10.11" not in provision["pwsh"]
    result = run_powershell(provision["pwsh"].replace("$(Agent.TempDirectory)", str(tmp_path)))
    assert result.returncode == 0, result.stderr
    assert "variable=CIBW_CACHE_PATH]" in result.stdout
    assert "variable=AZURESDK_PYTHON_NUGET_FEED]" in result.stdout
    assert "variable=AZURESDK_PYTHON_ARM64_LIBS]" not in result.stdout


def test_live_test_rust_support_is_opt_in_and_forwarded():
    archetype = load_template("stages/archetype-sdk-tests.yml")
    live = load_template("jobs/live.tests.yml")
    parameters = RUST_PARAMETERS[:3]
    for template in (archetype, live):
        defaults = {parameter["name"]: parameter.get("default") for parameter in template["parameters"]}
        assert defaults["InstallMsRustToolchain"] is False
        assert all(defaults[name] == "" for name in parameters[1:])

    stages = archetype["extends"]["parameters"]["stages"][0]
    clouds = next(iter(stages.values()))[0]
    cloud_gate = next(iter(clouds.values()))[0]
    supported_gate = next(iter(cloud_gate.values()))[0]
    stage = next(iter(supported_gate.values()))[0]
    matrix_types = stage["jobs"][0]
    matrix_gate = next(iter(matrix_types.values()))[0]
    matrix = next(iter(matrix_gate.values()))[0]
    forwarded = matrix["parameters"]["AdditionalParameters"]
    assert all(forwarded[name] == "${{ parameters." + name + " }}" for name in parameters)

    steps = live["jobs"][0]["steps"]
    gated = next(step[RUST_GATE] for step in steps if isinstance(step, dict) and RUST_GATE in step)
    python, install = gated
    assert python == {
        "template": "/eng/pipelines/templates/steps/use-python-version.yml",
        "parameters": {"versionSpec": "$(PythonVersion)", "condition": install["parameters"]["Condition"]},
    }
    # Under network isolation, UsePythonVersion@0 needs the approved feed before installing an uncached version.
    feed, use_python = load_template("steps/use-python-version.yml")["steps"]
    assert "variable=PIP_INDEX_URL]" in feed["pwsh"]
    assert use_python["task"] == "UsePythonVersion@0"
    assert feed["condition"] == use_python["condition"] == "${{ parameters.condition }}"
    assert install["template"].endswith("install-msrust-toolchain.yml")
    assert install["parameters"] == {
        "ToolchainFeed": "${{ parameters.MsRustToolchainFeed }}",
        "WorkingDirectory": "${{ parameters.MsRustWorkingDirectory }}",
        "Condition": "and(succeeded(), eq(variables['CIBUILDWHEEL_DEV_REQ'], 'true'))",
    }
    test = next(
        step for step in steps if isinstance(step, dict) and step.get("template", "").endswith("build-test.yml")
    )
    credentials = test["parameters"]["EnvVars"][RUST_GATE]
    build = load_template("steps/build-package-artifacts.yml")
    generate = next(step for step in build["steps"] if step.get("displayName") == "Generate Packages")
    assert credentials == generate["env"][RUST_GATE]
    assert "${{ insert }}" in test["parameters"]["EnvVars"]
    assert steps.index(next(step for step in steps if isinstance(step, dict) and RUST_GATE in step)) < steps.index(test)

    run_tests = load_template("steps/build-test.yml")["steps"]
    federated = next(step for step in run_tests if "${{ if eq('true', parameters.UseFederatedAuth) }}" in step)
    non_federated = next(step for step in run_tests if "${{ else }}" in step)
    for step in federated["${{ if eq('true', parameters.UseFederatedAuth) }}"] + non_federated["${{ else }}"]:
        environment = step["env"]
        assert (
            environment.get("${{ insert }}") if isinstance(environment, dict) else environment
        ) == "${{ parameters.EnvVars }}"


@pytest.mark.parametrize("enabled", [False, True])
def test_live_test_container_forwarding_preserves_non_rust_builds(enabled):
    steps = load_template("jobs/live.tests.yml")["jobs"][0]["steps"]
    configure = next(
        step
        for step in steps
        if isinstance(step, dict) and step.get("displayName") == "Configure cibuildwheel for dev requirement builds"
    )
    build_steps = load_template("steps/build-package-artifacts.yml")["steps"]
    build_forwarding = next(
        step for step in build_steps if step.get("displayName") == "Forward build environment to cibuildwheel"
    )
    assert configure["env"] == build_forwarding["env"]
    extra = configure["env"][RUST_GATE]["RUST_ENVIRONMENT_PASS"] if enabled else ""
    result = run_powershell(configure["pwsh"], RUST_ENVIRONMENT_PASS=extra)
    assert result.returncode == 0, result.stderr
    expected = "PIP_INDEX_URL" + (" " + extra if enabled else "")
    assert f"variable=CIBW_ENVIRONMENT_PASS_LINUX]{expected}\n" in result.stdout
    assert "variable=CIBW_ARCHS]native" in result.stdout
    assert "variable=CIBW_SKIP]pp* *musllinux*" in result.stdout
    assert "variable=CIBW_TEST_SKIP]*" in result.stdout


def test_documentation_forwards_host_rust_configuration():
    jobs = load_template("jobs/ci.yml")
    documentation = next(job for job in jobs["jobs"] if job.get("job") == "Build_Documentation")
    forwarded = extended_build_step(documentation)["parameters"]
    assert all(forwarded[name] == "${{ parameters." + name + " }}" for name in RUST_PARAMETERS[:3])
    assert "MsRustAdditionalTargets" not in forwarded

    extended = next(job for job in jobs["jobs"] if job.get("job") == "Build_Extended")
    assert "InstallMsRustToolchain" not in extended_build_step(extended)["parameters"]

    build = load_template("steps/build-extended-artifacts.yml")
    defaults = {parameter["name"]: parameter["default"] for parameter in build["parameters"]}
    assert defaults["InstallMsRustToolchain"] is False
    assert defaults["MsRustWorkingDirectory"] == ""
    assert defaults["MsRustToolchainFeed"] == ""

    rust_gate = "${{ if and(parameters.InstallMsRustToolchain, parameters.BuildDocs) }}"
    install = next(step[rust_gate][0] for step in build["steps"] if rust_gate in step)
    assert install["template"].endswith("install-msrust-toolchain.yml")
    assert install["parameters"] == {
        "ToolchainFeed": "${{ parameters.MsRustToolchainFeed }}",
        "WorkingDirectory": "${{ parameters.MsRustWorkingDirectory }}",
    }

    docs_group = next(step for step in build["steps"] if "${{ if eq(parameters.BuildDocs, 'true') }}" in step)
    docs = docs_group["${{ if eq(parameters.BuildDocs, 'true') }}"][0]
    assert build["steps"].index(next(step for step in build["steps"] if rust_gate in step)) < build["steps"].index(
        docs_group
    )
    assert docs["displayName"] == "Generate Docs"
    assert set(docs["env"]) == {RUST_GATE}
    assert docs["env"][RUST_GATE] == {
        "MSRUSTUP_ACCESS_TOKEN": "$(System.AccessToken)",
        "MSRUSTUP_FEED_URL": "$(MSRUSTUP_FEED_URL)",
        "CARGO_REGISTRIES_AZURE_SDK_FOR_RUST_PUBLIC_TOKEN": "$(CARGO_REGISTRIES_AZURE_SDK_FOR_RUST_PUBLIC_TOKEN)",
        "CARGO_REGISTRIES_AZURE_SDK_FOR_RUST_PUBLIC_CREDENTIAL_PROVIDER": (
            "$(CARGO_REGISTRIES_AZURE_SDK_FOR_RUST_PUBLIC_CREDENTIAL_PROVIDER)"
        ),
    }


@pytest.mark.parametrize("enabled", [False, True])
def test_analyze_rust_setup_and_source_check_credentials_are_opt_in(enabled):
    jobs = load_template("jobs/ci.yml")
    analyze_job = next(job for job in jobs["jobs"] if job.get("job") == "Analyze")
    steps = []
    for step in analyze_job["steps"]:
        if RUST_GATE in step:
            if enabled:
                steps.extend(step[RUST_GATE])
        else:
            steps.append(step)

    installs = [step for step in steps if step.get("template", "").endswith("install-msrust-toolchain.yml")]
    assert len(installs) == int(enabled)
    analyze_call = next(step for step in steps if step.get("template", "").endswith("/analyze.yml"))
    environment = {}
    for key, value in analyze_call["parameters"]["EnvVars"].items():
        if key == RUST_GATE:
            if enabled:
                environment.update(value)
        else:
            environment[key] = value
    if enabled:
        assert installs[0]["parameters"] == {
            "ToolchainFeed": "${{ parameters.MsRustToolchainFeed }}",
            "WorkingDirectory": "${{ parameters.MsRustWorkingDirectory }}",
        }
        assert steps.index(installs[0]) < steps.index(analyze_call)
        assert environment == {
            "MSRUSTUP_ACCESS_TOKEN": "$(System.AccessToken)",
            "MSRUSTUP_FEED_URL": "$(MSRUSTUP_FEED_URL)",
            "CARGO_REGISTRIES_AZURE_SDK_FOR_RUST_PUBLIC_TOKEN": "$(CARGO_REGISTRIES_AZURE_SDK_FOR_RUST_PUBLIC_TOKEN)",
            "CARGO_REGISTRIES_AZURE_SDK_FOR_RUST_PUBLIC_CREDENTIAL_PROVIDER": (
                "$(CARGO_REGISTRIES_AZURE_SDK_FOR_RUST_PUBLIC_CREDENTIAL_PROVIDER)"
            ),
        }

    analyze = load_template("steps/analyze.yml")
    assert analyze["parameters"]["EnvVars"] == {}
    verify_sdist = next(step for step in analyze["steps"] if step.get("displayName") == "Verify sdist")
    assert verify_sdist["env"] == "${{ parameters.EnvVars }}"
    for template_name in ("run_pyright.yml", "run_pylint.yml", "run_breaking_changes.yml"):
        call = next(step for step in analyze["steps"] if step.get("template", "").endswith(template_name))
        assert call["parameters"]["EnvVars"] == "${{ parameters.EnvVars }}"
        template = load_template(f"steps/{template_name}")
        assert template["parameters"]["EnvVars"] == {}
        assert all(step["env"] == "${{ parameters.EnvVars }}" for step in template["steps"])
    if not enabled:
        assert environment == {}


@pytest.mark.parametrize("wheel_count", [0, 1, 5])
@pytest.mark.parametrize("existing_namespaces", [False, True])
def test_namespace_properties_accept_platform_wheels(tmp_path, wheel_count, existing_namespaces):
    package_name = "example-native-package"
    package_info = {"Name": package_name, "Version": "1.0.0", "ServiceDirectory": "example"}
    if existing_namespaces:
        package_info["Namespaces"] = ["outdated.namespace"]
    info_directory = tmp_path / "PackageInfo"
    info_directory.mkdir()
    info_path = info_directory / f"{package_name}.json"
    info_path.write_text(json.dumps(package_info))

    wheel_directory = tmp_path / package_name
    wheel_directory.mkdir()
    tags = (
        ["py3-none-any"]
        if wheel_count == 1
        else [
            "cp310-abi3-macosx_11_0_arm64",
            "cp310-abi3-manylinux_2_28_aarch64",
            "cp310-abi3-manylinux_2_28_x86_64",
            "cp310-abi3-win_amd64",
            "cp310-abi3-win_arm64",
        ][:wheel_count]
    )
    for tag in tags:
        with zipfile.ZipFile(wheel_directory / f"example_native_package-1.0.0-{tag}.whl", "w") as wheel:
            wheel.writestr("azure/example/__init__.py", "")
    with zipfile.ZipFile(wheel_directory / "example_native_package-0.9.0-py3-none-any.whl", "w") as wheel:
        wheel.writestr("azure/wrong_version/__init__.py", "")

    temp_directory = tmp_path / "temp"
    temp_directory.mkdir()
    result = run_powershell(
        """
        $ErrorActionPreference = 'Stop'
        . "$env:REPO_ROOT/eng/scripts/docs/Docs-ToC.ps1"
        function ShouldPublish { return $true }
        function LogError { param([string] $Message) Write-Host "ERROR: $Message" }
        $RepoRoot = $env:REPO_ROOT
        $ArtifactStagingDirectory = $env:ARTIFACT_DIRECTORY
        $artifacts = Get-ChildItem "$ArtifactStagingDirectory/PackageInfo" -File -Filter '*.json'
        $foundError = $false
        $ast = [System.Management.Automation.Language.Parser]::ParseFile(
            "$RepoRoot/eng/scripts/Save-Package-Namespaces-Property.ps1", [ref]$null, [ref]$null
        )
        $loop = $ast.Find({
            param($node)
            $node -is [System.Management.Automation.Language.ForEachStatementAst] -and
                $node.Variable.VariablePath.UserPath -eq 'packageInfoFile'
        }, $false)
        . ([scriptblock]::Create($loop.Extent.Text))
        if ($foundError) { exit 1 }
        """,
        REPO_ROOT=str(REPO_ROOT),
        ARTIFACT_DIRECTORY=str(tmp_path),
        TMPDIR=str(temp_directory),
        TMP=str(temp_directory),
        TEMP=str(temp_directory),
    )

    if wheel_count:
        assert result.returncode == 0, result.stderr
        assert json.loads(info_path.read_text())["Namespaces"] == ["azure.example"]
        assert "Cannot convert value to type System.String" not in result.stderr
    else:
        assert result.returncode == 1
        assert "Whl file for, example-native-package, was not found" in result.stdout
        assert json.loads(info_path.read_text()) == package_info


@pytest.mark.parametrize("sign_binaries", [False, True])
def test_platform_selection_uses_artifact_opt_in(tmp_path, sign_binaries):
    package_info = {"Name": "example-native-package", "ArtifactDetails": {"signBinaries": sign_binaries}}
    (tmp_path / "example-native-package.json").write_text(json.dumps(package_info))
    resolver = load_template("steps/resolve-build-platforms.yml")["steps"][0]["pwsh"]
    resolver = resolver.replace("${{ parameters.PackagePropertiesFolder }}", str(tmp_path))

    result = run_powershell(resolver)

    assert result.returncode == 0, result.stderr
    assert ("variable=ENABLE_EXTENSION_BUILD]true" in result.stdout) is sign_binaries
    assert f"variable=SDK_BUILD_LOGLEVEL]{'DEBUG' if sign_binaries else 'INFO'}" in result.stdout


@pytest.mark.parametrize("enabled", [False, True])
def test_container_forwarding_preserves_non_rust_builds(enabled):
    build = load_template("steps/build-package-artifacts.yml")
    forwarding = next(
        step for step in build["steps"] if step.get("displayName") == "Forward build environment to cibuildwheel"
    )
    extra = forwarding["env"][RUST_GATE]["RUST_ENVIRONMENT_PASS"] if enabled else ""

    result = run_powershell(forwarding["pwsh"], RUST_ENVIRONMENT_PASS=extra)

    assert result.returncode == 0, result.stderr
    assert "variable=CIBW_ENVIRONMENT_PASS_LINUX]PIP_INDEX_URL" in result.stdout
    assert ("MSRUSTUP_ACCESS_TOKEN" in result.stdout) is enabled
    assert ("MSRUSTUP_TOOLCHAIN" in result.stdout) is enabled
    assert ("CARGO_REGISTRIES_AZURE_SDK_FOR_RUST_PUBLIC_TOKEN" in result.stdout) is enabled


@pytest.mark.parametrize("missing", ["feed", "directory", "public", "internal"])
def test_rust_installation_requires_explicit_configuration(tmp_path, missing):
    validation = install_step("Validate Rust build configuration")
    write_rust_pins(tmp_path)
    if missing in ("public", "internal"):
        (tmp_path / ("rust-toolchain.toml" if missing == "public" else "ms-rust-toolchain.toml")).unlink()
    result = run_powershell(
        validation,
        RUST_TOOLCHAIN_FEED=(
            "" if missing == "feed" else "https://pkgs.dev.azure.com/azure-sdk/_packaging/example/nuget/v3/index.json"
        ),
        RUST_WORKING_DIRECTORY="" if missing == "directory" else str(tmp_path),
        RUST_ADDITIONAL_TARGETS="",
    )
    assert result.returncode != 0


@pytest.mark.parametrize("additional_targets", ["", "aarch64-pc-windows-msvc aarch64-apple-darwin"])
def test_rust_installation_accepts_explicit_configuration(tmp_path, additional_targets):
    validation = install_step("Validate Rust build configuration")
    write_rust_pins(
        tmp_path,
        settings='components = ["rustfmt"]\ntargets = ["aarch64-apple-darwin"]\n',
    )
    before = {path.name: path.read_bytes() for path in tmp_path.iterdir()}
    result = run_powershell(
        validation,
        RUST_TOOLCHAIN_FEED="https://pkgs.dev.azure.com/azure-sdk/_packaging/example/nuget/v3/index.json",
        RUST_WORKING_DIRECTORY=str(tmp_path),
        RUST_ADDITIONAL_TARGETS=additional_targets,
    )
    assert result.returncode == 0, result.stderr
    assert "variable=MsRustChannel]ms-prod-1.97" in result.stdout
    assert "variable=MsRustComponents]rustfmt" in result.stdout
    expected_targets = "aarch64-apple-darwin" + (" aarch64-pc-windows-msvc" if additional_targets else "")
    assert f"variable=MsRustTargets]{expected_targets}\n" in result.stdout
    assert {path.name: path.read_bytes() for path in tmp_path.iterdir()} == before

    local = run_rust_script("get_ms_rust_toolchain.py", tmp_path)
    assert local.returncode == 0, local.stderr
    assert local.stdout == "ms-prod-1.97\n"


@pytest.mark.parametrize(
    "public,internal,settings",
    [
        ("ms-prod-1.97", "ms-prod-1.97", ""),
        ("1.96.0", "ms-prod-1.97", ""),
        ("1.97.0", "stable", ""),
        ("1.97.0", "ms-prod-1.97", 'components = "rustfmt"\n'),
        ("1.97.0", "ms-prod-1.97", 'targets = ["invalid target"]\n'),
    ],
)
def test_rust_selection_rejects_invalid_pins(tmp_path, public, internal, settings):
    write_rust_pins(tmp_path, public=public, internal=internal, settings=settings)
    result = run_rust_script("get_ms_rust_toolchain.py", tmp_path, "--pipeline")
    assert result.returncode != 0
    assert "task.setvariable" not in result.stdout


@pytest.mark.parametrize(
    "setting",
    [
        'profile = "minimal"',
        'components = ["rustfmt"]',
        'targets = ["x86_64-pc-windows-msvc"]',
    ],
)
def test_rust_selection_rejects_settings_drift(tmp_path, setting):
    write_rust_pins(tmp_path)
    with (tmp_path / "ms-rust-toolchain.toml").open("a") as source:
        source.write(setting + "\n")
    result = run_rust_script("get_ms_rust_toolchain.py", tmp_path)
    assert result.returncode != 0
    assert "must match" in result.stderr


def test_rust_selection_does_not_require_a_toml_library(tmp_path):
    # Callers run the helper before selecting their build Python, which may predate tomllib.
    write_rust_pins(
        tmp_path,
        settings='profile = "minimal"  # comment\ncomponents = [ "rustfmt", \'clippy\', ]\ntargets = []\n',
    )
    blocker = "import sys; sys.modules['tomllib'] = sys.modules['tomli'] = None; import runpy; "
    script = REPO_ROOT / "eng" / "scripts" / "get_ms_rust_toolchain.py"
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            blocker + f"sys.argv = [{str(script)!r}, {str(tmp_path)!r}, '--pipeline']; "
            f"runpy.run_path({str(script)!r}, run_name='__main__')",
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "variable=MsRustChannel]ms-prod-1.97\n" in result.stdout
    assert "variable=MsRustComponents]rustfmt clippy\n" in result.stdout
    assert "variable=MsRustTargets]\n" in result.stdout


@pytest.mark.parametrize(
    "content",
    [
        'channel = "ms-prod-1.97"\n',
        '[toolchain]\nchannel = "ms-prod-1.97"\nchannel = "ms-prod-1.96"\n',
        '[toolchain]\nchannel = "ms-prod-1.97"\ncomponents = [\n  "rustfmt",\n]\n',
        '[toolchain]\nchannel = "ms-prod-1.97"\n[other]\nchannel = "1.97.0"\n',
        '[toolchain]\nchannel = """ms-prod-1.97"""\n',
        "",
    ],
)
def test_rust_selection_rejects_unsupported_pin_syntax(tmp_path, content):
    write_rust_pins(tmp_path)
    (tmp_path / "ms-rust-toolchain.toml").write_text(content)
    result = run_rust_script("get_ms_rust_toolchain.py", tmp_path, "--pipeline")
    assert result.returncode != 0
    assert "task.setvariable" not in result.stdout


def flatten_steps(steps):
    for step in steps:
        if isinstance(step, dict) and len(step) == 1 and next(iter(step)).startswith("${{"):
            nested = next(iter(step.values()))
            if isinstance(nested, list):
                yield from flatten_steps(nested)
            continue
        if isinstance(step, dict):
            yield step


def step_lists(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "steps" and isinstance(value, list):
                yield list(flatten_steps(value))
            yield from step_lists(value)
    elif isinstance(node, list):
        for item in node:
            yield from step_lists(item)


def test_every_rust_installation_caller_selects_python_first():
    template = "/eng/pipelines/templates/steps/install-msrust-toolchain.yml"
    callers = sorted(path for path in (REPO_ROOT / "eng" / "pipelines").rglob("*.yml") if template in path.read_text())
    assert len(callers) >= 4
    for path in callers:
        steps = next(
            steps
            for steps in step_lists(yaml.safe_load(path.read_text()))
            if any(step.get("template") == template for step in steps if isinstance(step, dict))
        )
        install = next(i for i, step in enumerate(steps) if step.get("template") == template)
        python = [
            i
            for i, step in enumerate(steps)
            if step.get("task") == "UsePythonVersion@0"
            or step.get("template") == "/eng/pipelines/templates/steps/use-python-version.yml"
        ]
        assert python and python[0] < install, f"{path.relative_to(REPO_ROOT)} must select Python first"


def install_step(name):
    steps = load_template("steps/install-msrust-toolchain.yml")["steps"]
    return next(step for step in steps if step.get("displayName") == name)["pwsh"]


RUST_STUBS = """
function msrustup { "$env:TEST_ACTIVE_TOOLCHAIN (environment override by MSRUSTUP_TOOLCHAIN)" }
function cargo { Write-Host 'cargo 1.97.1' }
function rustc { "rustc $env:TEST_RUSTC_VERSION in $(Split-Path -Leaf (Get-Location))" }
"""
MS_RUSTC = "1.97.1-ms-20261116.4 (abc 2026-11-16)"


def test_rust_selection_accepts_installer_channel(tmp_path):
    result = run_powershell(
        RUST_STUBS + install_step("Select Microsoft Rust"),
        MS_RUST_CHANNEL="ms-prod-1.97",
        MSRUSTUP_TOOLCHAIN="ms-prod-1.97",
        RUST_WORKING_DIRECTORY=str(tmp_path),
        TEST_ACTIVE_TOOLCHAIN="ms-prod-1.97-x86_64-pc-windows-msvc",
        TEST_RUSTC_VERSION=MS_RUSTC,
    )
    assert result.returncode == 0, result.stderr
    assert "##vso[task.setvariable variable=MSRUSTUP_TOOLCHAIN]ms-prod-1.97" in result.stdout
    assert f"rustc {MS_RUSTC} in {tmp_path.name}" in result.stdout
    assert "cargo 1.97.1" in result.stdout


@pytest.mark.parametrize(
    "channel,installer_channel,active,rustc",
    [
        ("", "", "ms-prod-1.97", MS_RUSTC),
        ("$(MsRustChannel)", "ms-prod-1.97", "ms-prod-1.97", MS_RUSTC),
        ("1.97.0", "1.97.0", "1.97.0-x86_64-pc-windows-msvc", MS_RUSTC),
        ("ms-prod-1.97", "", "ms-prod-1.97", MS_RUSTC),
        ("ms-prod-1.97", "ms-prod-1.96", "ms-prod-1.97", MS_RUSTC),
        ("ms-prod-1.97", "ms-prod-1.97", "1.97.0-x86_64-pc-windows-msvc", MS_RUSTC),
        ("ms-prod-1.97", "ms-prod-1.97", "ms-prod-1.97.1-x86_64-pc-windows-msvc", MS_RUSTC),
        # The active toolchain name matches, but the compiler is a public build.
        ("ms-prod-1.97", "ms-prod-1.97", "ms-prod-1.97-x86_64-pc-windows-msvc", "1.97.0 (17067e9ac 2026-08-01)"),
    ],
)
def test_rust_selection_fails_without_selected_microsoft_toolchain(tmp_path, channel, installer_channel, active, rustc):
    result = run_powershell(
        RUST_STUBS + install_step("Select Microsoft Rust"),
        MS_RUST_CHANNEL=channel,
        MSRUSTUP_TOOLCHAIN=installer_channel,
        RUST_WORKING_DIRECTORY=str(tmp_path),
        TEST_ACTIVE_TOOLCHAIN=active,
        TEST_RUSTC_VERSION=rustc,
    )
    assert result.returncode != 0
    assert "cargo 1.97.1" not in result.stdout


def write_sdist(path, files):
    with tarfile.open(path, "w:gz") as archive:
        for name, text in files.items():
            content = text.encode()
            member = tarfile.TarInfo(name)
            member.size = len(content)
            archive.addfile(member, io.BytesIO(content))


@pytest.mark.parametrize("channel", ["1.97.0", "ms-prod-1.97", "ms-nightly"])
@pytest.mark.parametrize(
    "name,content",
    [
        ("example-1.0/rust-toolchain.toml", '[toolchain]\nchannel = "{}"\n'),
        ("example-1.0/rust-toolchain", '[toolchain]\nchannel = "{}"\n'),
        ("example-1.0/rust-toolchain", "{}\n"),
        ("example-1.0/native/rust-toolchain.toml", '[toolchain]\nchannel = "{}"\n'),
        ("example-1.0/vendor/crate/rust-toolchain", "{}\n"),
    ],
)
def test_sdist_guard_checks_real_archives_without_rewriting(tmp_path, channel, name, content):
    path = tmp_path / "example-1.0.tar.gz"
    files = {"example-1.0/PKG-INFO": "Name: example\n"}
    if name != "example-1.0/rust-toolchain.toml":
        files["example-1.0/rust-toolchain.toml"] = '[toolchain]\nchannel = "1.97.0"\n'
    files[name] = content.format(channel)
    write_sdist(path, files)
    before = path.read_bytes()
    result = run_rust_script("check_rust_sdists.py", tmp_path)
    assert (result.returncode == 0) is (not channel.startswith("ms-")), result.stderr
    assert path.read_bytes() == before


@pytest.mark.parametrize("content", ['[toolchain]\nprofile = "minimal"\n', "[package]\nname = 'example'\n", ""])
@pytest.mark.parametrize("name", ["rust-toolchain.toml", "rust-toolchain"])
def test_sdist_guard_accepts_toolchain_files_without_a_channel(tmp_path, content, name):
    write_sdist(tmp_path / "example-1.0.tar.gz", {f"example-1.0/{name}": content})
    result = run_rust_script("check_rust_sdists.py", tmp_path)
    assert result.returncode == 0, result.stderr
    assert "does not select a Rust channel" in result.stdout


def test_sdist_guard_is_scoped_to_opted_in_build_outputs(tmp_path):
    build = load_template("steps/build-package-artifacts.yml")
    guard = next(
        nested
        for step in build["steps"]
        if isinstance(step.get(RUST_GATE), list)
        for nested in step[RUST_GATE]
        if nested.get("displayName") == "Verify public Rust selection in source archives"
    )
    generate = next(step for step in build["steps"] if step.get("displayName") == "Generate Packages")
    assert build["steps"].index(generate) < build["steps"].index({RUST_GATE: [guard]})
    assert guard["condition"] == generate["condition"]
    result = run_rust_script("check_rust_sdists.py", tmp_path)
    assert result.returncode == 0, result.stderr  # Wheel-only builds produce no source archives.
    result = run_rust_script("check_rust_sdists.py", tmp_path / "missing")
    assert result.returncode != 0


def test_storage_pipeline_selects_migrated_pins():
    ci = yaml.safe_load((REPO_ROOT / "sdk" / "storage" / "ci.yml").read_text())
    directory = ci["extends"]["parameters"]["MsRustWorkingDirectory"]
    assert directory == "$(Build.SourcesDirectory)/sdk/storage/azure-storage-extensionstransfer"
    package = REPO_ROOT / directory.removeprefix("$(Build.SourcesDirectory)/")
    result = run_rust_script("get_ms_rust_toolchain.py", package)
    assert result.returncode == 0, result.stderr
    assert result.stdout == "ms-prod-1.97\n"


@pytest.mark.skipif(
    not shutil.which("bash"),
    reason="Bash is required to exercise the Linux container hook",
)
@pytest.mark.parametrize(
    "channel,rustc",
    [
        ("", "1.97.1-ms-20261116.4"),
        ("ms-prod-1.97", "1.97.1-ms-20261116.4"),
        ("ms-prod-1.97", "1.97.0"),
    ],
)
def test_storage_container_explicitly_installs_selected_channel(channel, rustc):
    try:
        import tomllib
    except ImportError:
        import tomli as tomllib
    package = REPO_ROOT / "sdk" / "storage" / "azure-storage-extensionstransfer"
    with (package / "pyproject.toml").open("rb") as source:
        config = tomllib.load(source)
    assert config["tool"]["azure-sdk-build"]["sdist"] is False
    script = config["tool"]["cibuildwheel"]["linux"]["before-all"]
    # Stub only external setup, leaving the hook's shell expansion and chaining intact.
    script = script.replace("$MSRUSTUP_HOME/bootstrap/msrustup", "msrustup")
    stubs = """
dnf() { :; }; mkdir() { :; }; cd() { :; }
sh() { echo "ran $1"; }
msrustup() { printf 'installed: %s %s %s\\n' "$1" "$2" "$3"; }
rustc() { echo "rustc $TEST_RUSTC"; }
"""
    result = subprocess.run(
        [
            shutil.which("bash"),
            "-c",
            'export MSRUSTUP_HOME=/msrustup MSRUSTUP_TOOLCHAIN="$1" TEST_RUSTC="$2";\n' + stubs + script,
            "hook",
            channel,
            rustc,
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    succeeds = bool(channel) and "-ms-" in rustc
    assert (result.returncode == 0) is succeeds, result.stderr
    assert ("ran /project/scripts/configure-cargo-feed.sh" in result.stdout) is succeeds
    if channel:
        assert f"installed: toolchain install {channel}" in result.stdout
        assert f"rustc {rustc}" in result.stdout
    else:
        assert "installed:" not in result.stdout
    if channel and not succeeds:
        assert "Expected a Microsoft rustc build" in result.stderr


def test_cargo_feed_configuration_does_not_overwrite_existing_config(tmp_path):
    configure = install_step("Configure Rust build feeds")
    feed = "sparse+https://pkgs.dev.azure.com/azure-sdk/public/_packaging/example/Cargo/index/"
    result = run_powershell(
        configure, CARGO_HOME=str(tmp_path), CARGO_FEED_URL=feed, RUST_TOOLCHAIN_FEED="example-feed"
    )
    assert result.returncode == 0, result.stderr
    config = (tmp_path / "config.toml").read_text()
    assert feed in config
    assert 'replace-with = "azure-sdk-for-rust-public"' in config
    assert "token" not in config
    assert "variable=CARGO_REGISTRIES_AZURE_SDK_FOR_RUST_PUBLIC_INDEX]" + feed in result.stdout

    result = run_powershell(
        configure, CARGO_HOME=str(tmp_path), CARGO_FEED_URL=feed, RUST_TOOLCHAIN_FEED="example-feed"
    )
    assert result.returncode != 0
    assert (tmp_path / "config.toml").read_text() == config


def test_cargo_feed_configuration_uses_default_cargo_home(tmp_path):
    configure = install_step("Configure Rust build feeds")
    feed = "sparse+https://pkgs.dev.azure.com/azure-sdk/public/_packaging/example/Cargo/index/"

    result = run_powershell(
        configure,
        CARGO_HOME="",
        CARGO_FEED_URL=feed,
        HOME=str(tmp_path),
        USERPROFILE=str(tmp_path),  # pwsh derives $HOME from USERPROFILE on Windows.
        RUST_TOOLCHAIN_FEED="example-feed",
    )

    assert result.returncode == 0, result.stderr
    config = tmp_path / ".cargo" / "config.toml"
    assert config.is_file()
    assert feed in config.read_text()


def test_build_powershell_scripts_parse():
    for template_path in (
        "steps/install-msrust-toolchain.yml",
        "steps/build-package-artifacts.yml",
        "steps/resolve-build-platforms.yml",
        "jobs/live.tests.yml",
    ):
        template = load_template(template_path)
        steps = template["jobs"][0]["steps"] if "jobs" in template else template["steps"]
        for step in steps:
            if not isinstance(step, dict) or "pwsh" not in step:
                continue
            # Azure expands template expressions and the command-valued PIP_EXE macro before parsing.
            script = re.sub(r"\$\{\{.*?\}\}", "example", step["pwsh"])
            script = script.replace("$(PIP_EXE)", "python -m pip")
            result = run_powershell(
                """
                $tokens = $null
                $errors = $null
                [System.Management.Automation.Language.Parser]::ParseInput(
                    $env:SCRIPT, [ref]$tokens, [ref]$errors
                ) | Out-Null
                if ($errors.Count) {
                    $errors | ForEach-Object { Write-Error $_.Message }
                    exit 1
                }
                """,
                SCRIPT=script,
            )
            assert result.returncode == 0, f"{template_path}: {step['displayName']}: {result.stderr}"
