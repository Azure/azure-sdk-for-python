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
RUST_GATE = "${{ if ne(parameters.RustToolchain, 'none') }}"
MS_GATE = "${{ if eq(parameters.RustToolchain, 'ms') }}"
PUBLIC_GATE = "${{ if eq(parameters.RustToolchain, 'public') }}"
PUBLIC_ELSEIF = "${{ elseif eq(parameters.RustToolchain, 'public') }}"
RUST_MODE = (
    "${{ iif(parameters.UseRust, " "iif(eq(variables['System.TeamProject'], 'internal'), 'ms', 'public')," " 'none') }}"
)
FORWARD_RUST_MODE = "${{ parameters.RustToolchain }}"
COMPILED_GATE = "${{ if eq('true', parameters.BuildCompiledPackages) }}"


def load_template(relative_path):
    return yaml.safe_load((TEMPLATES / relative_path).read_text())


def run_powershell(script, **environment):
    powershell = shutil.which("pwsh")
    if not powershell:
        pytest.skip("PowerShell is required to execute pipeline scripts")
    return subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
        env={**os.environ, **environment},
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def template_step(job, name):
    # Match by template rather than position; jobs may add steps around the build.
    return next(
        step for step in job["steps"] if isinstance(step, dict) and step.get("template", "").endswith("/" + name)
    )


def build_test_steps():
    """build-test.yml steps, with the live-test compiled-package and Rust blocks flattened in order."""
    steps = []
    for step in load_template("steps/build-test.yml")["steps"]:
        gate = next((g for g in (COMPILED_GATE, RUST_GATE) if isinstance(step, dict) and g in step), None)
        steps.extend(step[gate] if gate else [step])
    return steps


def named_step(steps, name):
    return next(step for step in steps if isinstance(step, dict) and step.get("displayName") == name)


CARGO_FEED_ENV = {
    "CARGO_REGISTRIES_AZURE_SDK_FOR_RUST_PUBLIC_TOKEN": "$(CARGO_REGISTRIES_AZURE_SDK_FOR_RUST_PUBLIC_TOKEN)",
    "CARGO_REGISTRIES_AZURE_SDK_FOR_RUST_PUBLIC_CREDENTIAL_PROVIDER": (
        "$(CARGO_REGISTRIES_AZURE_SDK_FOR_RUST_PUBLIC_CREDENTIAL_PROVIDER)"
    ),
}


def install_step(name, template="steps/install-msrust-toolchain.yml"):
    steps = load_template(template)["steps"]
    return next(step for step in steps if step.get("displayName") == name)["pwsh"]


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
    for template in (jobs, build):
        defaults = {parameter["name"]: parameter.get("default") for parameter in template["parameters"]}
        assert defaults["RustToolchain"] == "none"

    build_stage = next(stage for stage in archetype["extends"]["parameters"]["stages"] if stage.get("stage") == "Build")
    forwarded = build_stage["jobs"][0]["parameters"]
    assert forwarded["RustToolchain"] == RUST_MODE
    config = yaml.safe_load((REPO_ROOT / "sdk/cosmos/ci.yml").read_text())["extends"]["parameters"]
    assert config["UseRust"] is True
    assert next(p for p in archetype["parameters"] if p["name"] == "UseRust")["default"] is False

    job_defaults = {parameter["name"]: parameter.get("default") for parameter in jobs["parameters"]}
    assert job_defaults["BuildTimeoutInMinutes"] == 90
    assert config["BuildTimeoutInMinutes"] == 240
    for job in jobs["jobs"]:
        if job.get("job") not in ("Build_Linux", "Build_Windows", "Build_MacOS"):
            continue
        # Services set their own budget; shared templates must not override it for Rust.
        assert job["timeoutInMinutes"] == "${{ parameters.BuildTimeoutInMinutes }}"
        assert not any("RustToolchain" in key for key in job)
        forwarded = template_step(job, "build-package-artifacts.yml")["parameters"]
        assert forwarded["RustToolchain"] == FORWARD_RUST_MODE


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
        assert template_step(job, "build-extended-artifacts.yml")["parameters"]["SbomGenerationTimeoutInMinutes"] == (
            "${{ parameters.SbomGenerationTimeoutInMinutes }}"
        )


def test_rust_credentials_and_target_setup_are_opt_in():
    build = load_template("steps/build-package-artifacts.yml")
    install = next(step[RUST_GATE][0] for step in build["steps"] if RUST_GATE in step)
    assert install["template"].endswith("install-rust-toolchain.yml")
    assert install["parameters"]["RustToolchain"] == FORWARD_RUST_MODE
    assert install["parameters"]["Condition"] == "and(succeeded(), eq(variables['ENABLE_EXTENSION_BUILD'], 'true'))"

    generate = next(step for step in build["steps"] if step.get("displayName") == "Generate Packages")
    assert "timeoutInMinutes" not in generate and RUST_GATE not in generate
    assert generate["env"]["LOGLEVEL"] == "$(SDK_BUILD_LOGLEVEL)"
    assert generate["env"]["TMPDIR"] == "$(Agent.TempDirectory)"
    assert generate["env"]["AZURESDK_CIBW_STATE_DIR"] == "$(Agent.WorkFolder)/.azure-sdk-python-cibw"
    assert generate["env"]["AZURESDK_REMOVE_CIBW_IMAGES"] is True
    assert generate["env"][MS_GATE]["MSRUSTUP_ACCESS_TOKEN"] == "$(System.AccessToken)"
    assert "MSRUSTUP_ACCESS_TOKEN" not in generate["env"]
    # Both toolchains fetch crates through the authenticated mirror.
    assert generate["env"][RUST_GATE] == CARGO_FEED_ENV

    setup = load_template("steps/install-rust-toolchain.yml")["steps"]
    assert setup[1][MS_GATE][0]["template"] == "install-msrust-toolchain.yml"
    public_install = setup[2][PUBLIC_GATE][0]
    assert public_install["workingDirectory"] == "$(RustWorkingDirectory)"
    assert "rustup') target add $env:RUSTADDITIONALTARGETS" in public_install["pwsh"]
    assert "MSRUSTUP_" not in public_install["pwsh"]
    assert "Join-Path $env:AGENT_TEMPDIRECTORY 'rust'" in public_install["pwsh"]
    # Windows fixes run before either toolchain installs so both modes get them.
    assert "git config --global core.longpaths true" in setup[0]["pwsh"]
    assert "variable=CARGO_NET_GIT_FETCH_WITH_CLI]true" in setup[0]["pwsh"]
    installer = load_template("steps/install-msrust-toolchain.yml")
    assert all(step["condition"] == "${{ parameters.Condition }}" for step in installer["steps"])
    assert (
        next(step for step in installer["steps"] if step.get("task") == "RustInstaller@1")["inputs"][
            "additionalTargets"
        ]
        == "$(RustAdditionalTargets)"
    )
    assert not any(step.get("task") == "CargoAuthenticate@0" for step in installer["steps"])
    feeds = setup[3]
    assert feeds["template"] == "configure-cargo-feed.yml"
    assert feeds["parameters"]["Condition"] == (
        "and(succeeded(), in(variables['AZSDK_RUST_TOOLCHAIN'], 'ms', 'public'))"
    )
    feed_steps = load_template("steps/configure-cargo-feed.yml")["steps"]
    assert all(step["condition"] == "${{ parameters.Condition }}" for step in feed_steps)
    cargo_auth = next(step for step in feed_steps if step.get("task") == "CargoAuthenticate@0")
    assert cargo_auth["env"] == {"SYSTEM_ACCESSTOKEN": "$(VSS_NUGET_ACCESSTOKEN)"}

    provision = next(
        step for step in build["steps"] if step.get("displayName") == "Pre-provision CPython for cibuildwheel"
    )
    assert "variable=AZURESDK_PYTHON_NUGET_FEED]" in provision["pwsh"]
    assert "variable=AZURESDK_PYTHON_ARM64_LIBS]true" in provision["pwsh"]
    assert "variable=PYTHON_ARM64_LIB_DIR]" not in provision["pwsh"]


def test_rust_package_is_the_services_single_toolchain_pin(tmp_path):
    locate = load_template("steps/install-rust-toolchain.yml")["steps"][0]["pwsh"]
    environment = {"BUILD_SOURCESDIRECTORY": str(tmp_path), "SERVICE_DIRECTORY": "storage", "RUST_BUILD_MODE": "ms"}
    result = run_powershell(locate, **environment)
    assert result.returncode != 0
    assert "found 0" in result.stderr

    package = tmp_path / "sdk/storage/azure-storage-extensionstransfer"
    package.mkdir(parents=True)
    (package / "rust-toolchain.toml").write_text('channel = "1.97.0"\n')
    result = run_powershell(locate, **environment)
    assert result.returncode == 0, result.stderr
    assert f"variable=RustWorkingDirectory]{package}" in result.stdout
    assert "variable=AZSDK_RUST_TOOLCHAIN]ms" in result.stdout

    other = tmp_path / "sdk/storage/other"
    other.mkdir()
    (other / "rust-toolchain.toml").write_text('channel = "1.97.0"\n')
    result = run_powershell(locate, **environment)
    assert result.returncode != 0
    assert "found 2" in result.stderr
    assert "variable=AZSDK_RUST_TOOLCHAIN" not in result.stdout


def test_linux_rust_builds_cache_cargo_target_directories(tmp_path):
    from cibuildwheel.oci_container import OCIContainerEngineConfig

    build = load_template("steps/build-package-artifacts.yml")
    public_steps = {
        step["displayName"]: step
        for group in build["steps"]
        if isinstance(group, dict)
        for step in group.get(PUBLIC_GATE, [])
    }
    mount = public_steps["Mount Cargo target cache into build containers"]
    cache = public_steps["Cache Cargo target directories"]
    prepare = public_steps["Prepare Cargo target cache"]
    for step in (mount, cache, prepare):
        assert "eq(variables['Agent.OS'], 'Linux')" in step["condition"]
    for step in (mount, cache):
        assert "eq(variables['AZSDK_RUST_TOOLCHAIN'], 'public')" in step["condition"]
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
    assert "| public |" in cache["inputs"]["key"] and "rust-toolchain.toml" in cache["inputs"]["key"]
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
    prepare = next(
        nested_step
        for step in build["steps"]
        if isinstance(step, dict)
        for nested_step in step.get(PUBLIC_GATE, [])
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


@pytest.mark.parametrize("rust", ["ms", "public", "none"])
def test_windows_provisioning_configuration(tmp_path, rust):
    build = load_template("steps/build-package-artifacts.yml")
    provision = next(
        step for step in build["steps"] if step.get("displayName") == "Pre-provision CPython for cibuildwheel"
    )
    assert provision["condition"] == (
        "and(succeeded(), eq(variables['Agent.OS'], 'Windows_NT'), eq(variables['ENABLE_EXTENSION_BUILD'], 'true'))"
    )
    script = provision["pwsh"].replace("$(Agent.TempDirectory)", str(tmp_path))
    result = run_powershell(script, AZSDK_RUST_TOOLCHAIN="" if rust == "none" else rust)
    assert result.returncode == 0, result.stderr
    assert "variable=CIBW_CACHE_PATH]" in result.stdout
    assert (
        "variable=AZURESDK_PYTHON_NUGET_FEED]"
        "https://pkgs.dev.azure.com/azure-sdk/public/_packaging/azure-sdk-for-net/nuget/v3/index.json"
    ) in result.stdout
    assert ("variable=AZURESDK_PYTHON_ARM64_LIBS]true" in result.stdout) is (rust != "none")
    assert "variable=PYTHON_ARM64_LIB_DIR]" not in result.stdout


def test_dev_requirements_share_selected_target_provisioning(tmp_path):
    steps = [step for step in build_test_steps() if isinstance(step, dict)]
    provision = named_step(steps, "Pre-provision CPython for cibuildwheel")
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
    assert next(p for p in archetype["parameters"] if p["name"] == "UseRust")["default"] is False
    defaults = {parameter["name"]: parameter.get("default") for parameter in live["parameters"]}
    assert defaults["RustToolchain"] == "none"
    config = yaml.safe_load((REPO_ROOT / "sdk/cosmos/tests.yml").read_text())["extends"]["parameters"]
    assert config["UseRust"] is True

    stages = archetype["extends"]["parameters"]["stages"][0]
    clouds = next(iter(stages.values()))[0]
    cloud_gate = next(iter(clouds.values()))[0]
    supported_gate = next(iter(cloud_gate.values()))[0]
    stage = next(iter(supported_gate.values()))[0]
    matrix_types = stage["jobs"][0]
    matrix_gate = next(iter(matrix_types.values()))[0]
    matrix = next(iter(matrix_gate.values()))[0]
    forwarded = matrix["parameters"]["AdditionalParameters"]
    assert forwarded["RustToolchain"] == RUST_MODE

    test = template_step(live["jobs"][0], "build-test.yml")["parameters"]
    assert test["RustToolchain"] == FORWARD_RUST_MODE
    assert test["BuildCompiledPackages"] is True
    assert test["BuildPythonVersion"] == "$(LiveTestBuildPythonVersion)"
    assert {"name": "LiveTestWheelDirArg", "value": ""} in live["jobs"][0]["variables"]
    assert test["AdditionalTestArgs"].endswith(" $(LiveTestWheelDirArg)")
    assert "BeforeTestSteps" not in test
    build = load_template("steps/build-package-artifacts.yml")
    generate = next(step for step in build["steps"] if step.get("displayName") == "Generate Packages")
    credentials = test["EnvVars"][MS_GATE]
    assert credentials == generate["env"][MS_GATE]
    assert "${{ insert }}" in test["EnvVars"]
    # Compiled-package and Rust setup live in build-test.yml, not before it.
    assert not any(
        isinstance(step, dict) and step.get("displayName") == "Check for compiled dev requirements"
        for step in live["jobs"][0]["steps"]
    )
    assert not any(isinstance(step, dict) and RUST_GATE in step for step in live["jobs"][0]["steps"])

    raw = load_template("steps/build-test.yml")["steps"]
    defaults = load_template("steps/build-test.yml")["parameters"]
    assert defaults["RustToolchain"] == "none" and defaults["BuildCompiledPackages"] is False
    steps = build_test_steps()
    python_steps = [
        i
        for i, step in enumerate(steps)
        if isinstance(step, dict) and step.get("template", "").endswith("use-python-version.yml")
    ]
    build_python, lane_python = (steps[i] for i in python_steps)
    assert build_python["parameters"]["versionSpec"] == "${{ parameters.BuildPythonVersion }}"
    assert lane_python["parameters"]["versionSpec"] == "${{ parameters.PythonVersion }}"
    record = named_step(steps, "Record live-test build Python")
    assert "variable=LiveTestBuildPython]" in record["pwsh"]
    # Only lanes that set the matrix variable select a separate build Python.
    opted_in = "and(succeeded(), ne(variables['LiveTestBuildPythonVersion'], ''))"
    assert build_python["parameters"]["Condition"] == record["condition"] == opted_in
    assert "Condition" not in lane_python["parameters"]
    use_python = load_template("steps/use-python-version.yml")
    assert use_python["parameters"]["Condition"] == "succeeded()"
    assert next(step for step in use_python["steps"] if step.get("task") == "UsePythonVersion@0")["condition"] == (
        "${{ parameters.Condition }}"
    )
    venv = next(
        i
        for i, step in enumerate(steps)
        if isinstance(step, dict) and step.get("template", "").endswith("use-venv.yml")
    )
    # The build Python is selected before the lane's Python, so the lane venv stays first on PATH.
    assert python_steps[0] < steps.index(record) < python_steps[1] < venv
    assert raw.index(next(step for step in raw if COMPILED_GATE in step)) == 0

    prep = steps.index(named_step(steps, "Prep Environment"))
    detect = named_step(steps, "Check for compiled dev requirements")
    (install,) = next(step for step in raw if RUST_GATE in step)[RUST_GATE]
    assert install["template"].endswith("install-rust-toolchain.yml")
    assert install["parameters"] == {
        "RustToolchain": FORWARD_RUST_MODE,
        "ServiceDirectory": "${{ parameters.ServiceDirectory }}",
        COMPILED_GATE: {"Condition": "and(succeeded(), eq(variables['CIBUILDWHEEL_DEV_REQ'], 'true'))"},
    }
    configure = named_step(steps, "Configure cibuildwheel for dev requirement builds")
    prebuild = named_step(steps, "Build compiled packages for live tests")
    custom = steps.index("${{ parameters.BeforeTestSteps }}")
    # Detection reads TOML after Prep Environment installs tomli; everything runs before user steps and tests.
    assert prep < steps.index(detect) < steps.index(install) < steps.index(configure) < steps.index(prebuild) < custom
    assert "LiveTestBuildPython" not in detect["pwsh"]

    # Lanes that set LiveTestBuildPythonVersion build compiled packages with it and install prebuilt wheels.
    assert prebuild["condition"] == (
        "and(succeeded(), eq(variables['CIBUILDWHEEL_DEV_REQ'], 'true'), ne(variables['LiveTestBuildPythonVersion'], ''))"
    )
    assert '& "$(LiveTestBuildPython)" -m venv' in prebuild["pwsh"]
    assert 'sdk_build -d $wheels "$(TargetingString)" --inactive --service="$($dir.Trim())"' in prebuild["pwsh"]
    assert "variable=LiveTestWheelDirArg]--wheel_dir=" in prebuild["pwsh"]
    assert prebuild["env"]["${{ insert }}"] == "${{ parameters.EnvVars }}"

    federated = next(step for step in raw if "${{ if eq('true', parameters.UseFederatedAuth) }}" in step)
    non_federated = next(step for step in raw if "${{ else }}" in step)
    for step in federated["${{ if eq('true', parameters.UseFederatedAuth) }}"] + non_federated["${{ else }}"]:
        environment = step["env"]
        assert (
            environment.get("${{ insert }}") if isinstance(environment, dict) else environment
        ) == "${{ parameters.EnvVars }}"


@pytest.mark.parametrize("mode", ["none", "public", "ms"])
def test_container_forwarding_is_shared_by_wheel_builds_and_live_tests(mode):
    configure = named_step(build_test_steps(), "Configure cibuildwheel for dev requirement builds")
    build_steps = load_template("steps/build-package-artifacts.yml")["steps"]
    build_forwarding = next(
        step for step in build_steps if step.get("displayName") == "Forward build environment to cibuildwheel"
    )
    assert configure["env"] == build_forwarding["env"]
    gate = {"public": PUBLIC_ELSEIF, "ms": MS_GATE}.get(mode)
    extra = configure["env"][gate]["RUST_ENVIRONMENT_PASS"] if gate else ""
    for step in (configure, build_forwarding):
        result = run_powershell(step["pwsh"], RUST_ENVIRONMENT_PASS=extra, AZSDK_RUST_TOOLCHAIN=mode if gate else "")
        assert result.returncode == 0, result.stderr
        names = result.stdout.split("variable=CIBW_ENVIRONMENT_PASS_LINUX]", 1)[1].splitlines()[0].split()
        if mode == "ms":
            assert "MSRUSTUP_TOOLCHAIN" in names and "MSRUSTUP_ACCESS_TOKEN" in names
            assert "CARGO_REGISTRIES_AZURE_SDK_FOR_RUST_PUBLIC_TOKEN" in names
            assert "AZSDK_RUST_TOOLCHAIN" in names and "BUILD_SOURCEVERSION" in names
        else:
            cargo = [
                "CARGO_REGISTRIES_AZURE_SDK_FOR_RUST_PUBLIC_INDEX",
                "CARGO_REGISTRIES_AZURE_SDK_FOR_RUST_PUBLIC_TOKEN",
                "CARGO_REGISTRIES_AZURE_SDK_FOR_RUST_PUBLIC_CREDENTIAL_PROVIDER",
            ]
            assert names == (
                ["PIP_INDEX_URL", "AZSDK_RUST_TOOLCHAIN", "BUILD_SOURCEVERSION", *cargo]
                if mode == "public"
                else ["PIP_INDEX_URL"]
            )
        if step is configure:
            assert "variable=CIBW_ARCHS]native" in result.stdout
            assert "variable=CIBW_SKIP]pp* *musllinux*" in result.stdout
            assert "variable=CIBW_TEST_SKIP]*" in result.stdout


def test_documentation_forwards_host_rust_configuration():
    jobs = load_template("jobs/ci.yml")
    for job in (job for job in jobs["jobs"] if job.get("job") in ("Build_Extended", "Build_Documentation")):
        forwarded = template_step(job, "build-extended-artifacts.yml")["parameters"]
        assert forwarded["RustToolchain"] == FORWARD_RUST_MODE

    build = load_template("steps/build-extended-artifacts.yml")
    defaults = {parameter["name"]: parameter["default"] for parameter in build["parameters"]}
    assert defaults["RustToolchain"] == "none"

    docs_gate = "${{ if eq(parameters.BuildDocs, 'true') }}"
    docs_group = next(step for step in build["steps"] if docs_gate in step)[docs_gate]
    # Only sphinx builds from source, so Rust is installed inside the docs block and before Generate Docs.
    install = docs_group[0][RUST_GATE][0]
    assert install["template"].endswith("install-rust-toolchain.yml")
    assert install["parameters"] == {
        "RustToolchain": FORWARD_RUST_MODE,
        "ServiceDirectory": "${{ parameters.ServiceDirectory }}",
    }
    assert not any(RUST_GATE in step for step in build["steps"])
    docs = docs_group[1]
    assert docs["displayName"] == "Generate Docs"
    assert set(docs["env"]) == {MS_GATE, RUST_GATE}
    assert docs["env"][MS_GATE] == {
        "MSRUSTUP_ACCESS_TOKEN": "$(System.AccessToken)",
        "MSRUSTUP_FEED_URL": "$(MSRUSTUP_FEED_URL)",
    }
    assert docs["env"][RUST_GATE] == CARGO_FEED_ENV


def test_ci_test_matrix_installs_rust_before_tests():
    jobs = load_template("jobs/ci.yml")
    matrix = next(
        job
        for job in jobs["jobs"]
        if job.get("parameters", {}).get("JobTemplatePath") == "/eng/pipelines/templates/jobs/ci.tests.yml"
    )
    assert matrix["parameters"]["AdditionalParameters"]["RustToolchain"] == FORWARD_RUST_MODE

    tests = load_template("jobs/ci.tests.yml")
    defaults = {parameter["name"]: parameter.get("default") for parameter in tests["parameters"]}
    assert defaults["RustToolchain"] == "none"
    build_test = template_step(tests["jobs"][0], "build-test.yml")["parameters"]
    # build-test.yml installs Rust after Prep Environment; BeforeTestSteps carries only the caller's steps.
    assert build_test["RustToolchain"] == FORWARD_RUST_MODE
    assert build_test["BeforeTestSteps"] == [{"${{ each step in parameters.BeforeTestSteps }}": ["${{ step }}"]}]
    assert "BuildCompiledPackages" not in build_test
    assert build_test["EnvVars"] == {
        "${{ insert }}": "${{ parameters.EnvVars }}",
        MS_GATE: {"MSRUSTUP_ACCESS_TOKEN": "$(System.AccessToken)", "MSRUSTUP_FEED_URL": "$(MSRUSTUP_FEED_URL)"},
        RUST_GATE: CARGO_FEED_ENV,
    }
    steps = build_test_steps()
    install = next(
        step
        for step in steps
        if isinstance(step, dict) and step.get("template", "").endswith("install-rust-toolchain.yml")
    )
    # Outside live tests, Rust is installed unconditionally (the template's default Condition).
    assert install["parameters"]["RustToolchain"] == FORWARD_RUST_MODE
    assert steps.index(named_step(steps, "Prep Environment")) < steps.index(install)
    assert steps.index(install) < steps.index("${{ parameters.BeforeTestSteps }}")


@pytest.mark.parametrize("mode", ["none", "public", "ms"])
def test_analyze_rust_setup_and_source_check_credentials_are_opt_in(mode):
    jobs = load_template("jobs/ci.yml")
    analyze_job = next(job for job in jobs["jobs"] if job.get("job") == "Analyze")
    steps = []
    for step in analyze_job["steps"]:
        if RUST_GATE in step:
            if mode != "none":
                steps.extend(step[RUST_GATE])
        else:
            steps.append(step)

    installs = [step for step in steps if step.get("template", "").endswith("install-rust-toolchain.yml")]
    assert len(installs) == int(mode != "none")
    analyze_call = next(step for step in steps if step.get("template", "").endswith("/analyze.yml"))
    env_groups = analyze_call["parameters"]["EnvVars"]
    assert set(env_groups) == {MS_GATE, RUST_GATE}
    assert env_groups[RUST_GATE] == CARGO_FEED_ENV
    if mode != "none":
        assert installs[0]["parameters"] == {
            "RustToolchain": FORWARD_RUST_MODE,
            "ServiceDirectory": "${{ parameters.ServiceDirectory }}",
        }
        targeting = template_step({"steps": steps}, "resolve-package-targeting.yml")
        assert steps.index(targeting) < steps.index(installs[0]) < steps.index(analyze_call)
    if mode == "ms":
        assert env_groups[MS_GATE] == {
            "MSRUSTUP_ACCESS_TOKEN": "$(System.AccessToken)",
            "MSRUSTUP_FEED_URL": "$(MSRUSTUP_FEED_URL)",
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


def test_rust_artifact_checks_cover_every_wheel_job_and_public_sdists():
    build = load_template("steps/build-package-artifacts.yml")
    verify = next(
        step
        for group in build["steps"]
        if isinstance(group, dict)
        for step in group.get(RUST_GATE, [])
        if isinstance(step, dict) and step.get("displayName") == "Verify Rust toolchain in built artifacts"
    )
    assert verify["condition"] == "and(succeeded(), ne(variables['AZSDK_RUST_TOOLCHAIN'], ''))"
    assert "--toolchain ${{ parameters.RustToolchain }}" in verify["pwsh"]
    public_sdist = next(
        step
        for group in build["steps"]
        if isinstance(group, dict)
        for step in group.get(PUBLIC_GATE, [])
        if step.get("displayName") == "Rebuild Rust sdist with public sources"
    )
    assert "verify_public_rust_sdist.py" in public_sdist["pwsh"]
    release = load_template("stages/archetype-python-release.yml")
    # Public builds can publish CI artifacts, but must not emit signing, release, or integration stages.
    assert all("eq(variables['System.TeamProject'], 'internal')" in next(iter(group)) for group in release["stages"])


@pytest.mark.parametrize(
    "feed,directory,pin",
    [
        ("", "configured", 'channel = "ms-prod-1.97"\n'),
        ("nuget-feed", "", 'channel = "ms-prod-1.97"\n'),
        ("nuget-feed", "configured", None),
        ("nuget-feed", "configured", 'profile = "minimal"\n'),
        ("nuget-feed", "configured", 'channel = "1.97.0"\n'),
        ("nuget-feed", "configured", 'channel = "ms-prod-1.97"\nchannel = "ms-prod-1.98"\n'),
    ],
)
def test_rust_installation_requires_explicit_configuration(tmp_path, feed, directory, pin):
    validation = install_step("Validate Rust build configuration")
    (tmp_path / "rust-toolchain.toml").write_text('[toolchain]\nchannel = "1.97.0"\n')
    if pin is not None:
        (tmp_path / "ms-rust-toolchain.toml").write_text("[toolchain]\n" + pin)
    result = run_powershell(
        validation,
        RUST_TOOLCHAIN_FEED=feed,
        RUST_WORKING_DIRECTORY=str(tmp_path) if directory else "",
        BUILD_SOURCESDIRECTORY=str(REPO_ROOT),
    )
    assert result.returncode != 0
    assert "variable=MsRustChannel" not in result.stdout


@pytest.mark.parametrize(
    "pin,channel,components",
    [
        ('channel = "ms-prod-1.97"\nprofile = "minimal"\n', "ms-prod-1.97", ""),
        ('channel = "ms-prod-1.98"\ncomponents = ["rustfmt", "clippy"]\n', "ms-prod-1.98", "rustfmt clippy"),
    ],
)
def test_rust_installation_uses_microsoft_pin_without_rewriting_public_pin(tmp_path, pin, channel, components):
    validation = install_step("Validate Rust build configuration")
    public = tmp_path / "rust-toolchain.toml"
    public.write_text('[toolchain]\nchannel = "1.97.0"\n')
    (tmp_path / "ms-rust-toolchain.toml").write_text("[toolchain]\n" + pin)
    result = run_powershell(
        validation,
        RUST_TOOLCHAIN_FEED="https://pkgs.dev.azure.com/azure-sdk/_packaging/example/nuget/v3/index.json",
        RUST_WORKING_DIRECTORY=str(tmp_path),
        BUILD_SOURCESDIRECTORY=str(REPO_ROOT),
    )
    assert result.returncode == 0, result.stderr
    assert f"variable=MsRustChannel]{channel}\n" in result.stdout
    assert f"variable=MsRustComponents]{components}\n" in result.stdout
    assert public.read_text() == '[toolchain]\nchannel = "1.97.0"\n'


def test_toml_to_json_prints_document_and_fails_clearly(tmp_path):
    script = REPO_ROOT / "eng" / "scripts" / "toml_to_json.py"
    pin = tmp_path / "ms-rust-toolchain.toml"
    pin.write_text('[toolchain]\nchannel = "ms-prod-1.97"\ncomponents = ["rustfmt"]\n')
    result = subprocess.run([sys.executable, str(script), str(pin)], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {"toolchain": {"channel": "ms-prod-1.97", "components": ["rustfmt"]}}

    for content, message in ((None, "file not found"), ('channel = "a"\nchannel = "b"\n', "invalid TOML")):
        if content is not None:
            pin.write_text(content)
        else:
            pin.unlink()
        result = subprocess.run([sys.executable, str(script), str(pin)], capture_output=True, text=True, check=False)
        assert result.returncode != 0
        assert message in result.stderr


def run_artifact_check(directory, *arguments):
    script = REPO_ROOT / "eng" / "scripts" / "check_rust_artifacts.py"
    return subprocess.run(
        [sys.executable, str(script), str(directory), *arguments],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


RUSTC_SOURCE = b"/rustc/" + b"0123456789abcdef" * 2 + b"01234567/library/core/src/panicking.rs"


@pytest.mark.parametrize(
    "tag,extension,source",
    [
        ("manylinux_2_28_x86_64", "so", RUSTC_SOURCE),
        ("macosx_11_0_arm64", "dylib", RUSTC_SOURCE),
        ("win_arm64", "pyd", RUSTC_SOURCE.replace(b"/library", b"\\library", 1)),
    ],
)
@pytest.mark.parametrize("actual,version", [("ms", b"1.97.1-ms-20261116.4"), ("public", b"rustc 1.97.0")])
def test_artifact_check_compares_rust_wheel_provenance(tmp_path, tag, extension, source, actual, version):
    with zipfile.ZipFile(tmp_path / f"pkg-0.1.0-cp311-abi3-{tag}.whl", "w") as wheel:
        wheel.writestr(f"pkg/_native.{extension}", source + b" " + version)
        wheel.writestr(f"pkg/_c_helper.{extension}", b"GCC: (GNU) 14.2.1")
    assert run_artifact_check(tmp_path, "--toolchain", actual).returncode == 0
    wrong_mode = "ms" if actual == "public" else "public"
    result = run_artifact_check(tmp_path, "--toolchain", wrong_mode)
    assert result.returncode != 0
    compiler = "Microsoft Rust" if actual == "ms" else "public Rust"
    assert f"pkg/_native.{extension} was built with {compiler}" in result.stderr


def test_known_rust_wheel_fails_without_provenance_marker(tmp_path):
    package = tmp_path / "pkg"
    package.mkdir()
    with zipfile.ZipFile(package / "pkg-0.1.0-cp311-abi3-win_arm64.whl", "w") as wheel:
        wheel.writestr("pkg/_native.pyd", b"MZ missing compiler markers")
    assert run_artifact_check(tmp_path).returncode == 0
    result = run_artifact_check(tmp_path, "--toolchain", "public", "--rust-package", package.name)
    assert result.returncode != 0
    assert "no identifiable Rust binary" in result.stderr


@pytest.mark.parametrize(
    "targeted,artifact_folder,passes",
    [(False, False, True), (False, True, True), (True, False, False), (True, True, False)],
)
def test_artifact_check_requires_rust_wheels_when_the_package_is_targeted(tmp_path, targeted, artifact_folder, passes):
    if targeted:
        (tmp_path / "PackageInfo").mkdir()
        (tmp_path / "PackageInfo" / "pkg.json").write_text('{"Name": "pkg"}')
    if artifact_folder:
        (tmp_path / "pkg").mkdir()
    result = run_artifact_check(tmp_path, "--toolchain", "public", "--rust-package", "pkg")
    assert (result.returncode == 0) is passes, result.stderr
    if not passes:
        assert "No Rust wheels built for pkg" in result.stderr


@pytest.mark.parametrize("mode", ["ms", "public"])
@pytest.mark.parametrize(
    "pin_file,channel,passes",
    [
        ("rust-toolchain.toml", "1.97.0", True),
        ("rust-toolchain.toml", "ms-prod-1.97", False),
        ("ms-rust-toolchain.toml", "ms-prod-1.97", False),
        ("rust-toolchain.toml", '[toolchain]\n"channel" = "ms-prod-1.97"\n', False),
        ("rust-toolchain.toml", 'channel = "ms-prod-1.97"\nchannel = "1.97.0"\n', False),
        ("rust-toolchain", "# public pin\n1.97.0\n", True),
        ("rust-toolchain", "\n# internal pin\nms-prod-1.97\n", False),
        ("rust-toolchain", "ms-prod-1.97", False),
    ],
)
def test_artifact_check_rejects_internal_pins_in_sdists(tmp_path, mode, pin_file, channel, passes):
    # Bare channels get a [toolchain] table; raw TOML covers quoted keys, invalid pins, and legacy files.
    content = (channel if "\n" in channel else f'[toolchain]\nchannel = "{channel}"\n').encode()
    with tarfile.open(tmp_path / "example-1.0.tar.gz", "w:gz") as archive:
        member = tarfile.TarInfo(f"example-1.0/{pin_file}")
        member.size = len(content)
        archive.addfile(member, io.BytesIO(content))
    result = run_artifact_check(tmp_path, "--toolchain", mode)
    assert (result.returncode == 0) is passes, result.stderr


@pytest.mark.parametrize(
    "pyproject,compiled",
    [
        ('[project]\nname = "pure"\n', False),
        ('[project]\nname = "native"\n\n[tool.cibuildwheel]\nbuild = "cp3*"\n', True),
        ('[tool]\n"cibuildwheel" = { build = "cp3*" }\n', True),
    ],
)
def test_live_tests_detect_compiled_requirements_from_parsed_toml(tmp_path, pyproject, compiled):
    detect = named_step(build_test_steps(), "Check for compiled dev requirements")["pwsh"]
    script = detect.replace("$(Build.SourcesDirectory)", str(tmp_path)).replace(
        "${{ parameters.ServiceDirectory }}", "storage"
    )
    (tmp_path / "eng" / "scripts").mkdir(parents=True)
    shutil.copy(REPO_ROOT / "eng" / "scripts" / "toml_to_json.py", tmp_path / "eng" / "scripts")
    package = tmp_path / "sdk" / "storage" / "pkg"
    package.mkdir(parents=True)
    (package / "pyproject.toml").write_text(pyproject)
    result = run_powershell(script, PATH=os.pathsep.join((str(Path(sys.executable).parent), os.environ["PATH"])))
    assert result.returncode == 0, result.stderr
    assert ("variable=CIBUILDWHEEL_DEV_REQ]true" in result.stdout) is compiled


def test_public_sdist_rebuild_uses_the_archive_and_public_sources(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(REPO_ROOT / "eng" / "scripts"))
    from verify_public_rust_sdist import verify_sdist

    archive = tmp_path / "pkg-0.1.0.tar.gz"
    pin = b'[toolchain]\nchannel = "1.97.0"\n'
    with tarfile.open(archive, "w:gz") as source:
        member = tarfile.TarInfo("pkg-0.1.0/rust-toolchain.toml")
        member.size = len(pin)
        source.addfile(member, io.BytesIO(pin))

    workdir = tmp_path / "outside-checkout"
    workdir.mkdir()
    cargo_home = tmp_path / "agent-cargo"
    rustup_home = tmp_path / "agent-rustup"
    monkeypatch.setenv("CARGO_HOME", str(cargo_home))
    monkeypatch.setenv("RUSTUP_HOME", str(rustup_home))
    monkeypatch.setenv("MSRUSTUP_TOOLCHAIN", "ms-prod-1.97")
    monkeypatch.setenv("RUSTUP_TOOLCHAIN", "stable")
    monkeypatch.setenv("CARGO_REGISTRIES_AZURE_SDK_FOR_RUST_PUBLIC_INDEX", "crates-mirror")
    monkeypatch.setenv("CARGO_REGISTRIES_AZURE_SDK_FOR_RUST_PUBLIC_TOKEN", "crates-token")
    monkeypatch.setenv("CARGO_TARGET_DIR", "shared-target")
    monkeypatch.setenv("PIP_INDEX_URL", "pypi-mirror")
    monkeypatch.setenv("PIP_EXTRA_INDEX_URL", "private-python-feed")

    def build_wheel(command, *, cwd, env, check):
        assert cwd == workdir
        if command[3] == "venv":
            assert Path(command[-1]).parent == workdir
            return
        assert workdir / "venv" in Path(command[0]).parents
        assert Path(command[-1]).read_bytes() == archive.read_bytes()
        assert Path(env["CARGO_HOME"]).parent == workdir
        # Only the crates.io mirror is configured in the fresh Cargo home.
        config = (Path(env["CARGO_HOME"]) / "config.toml").read_text()
        assert 'index = "crates-mirror"' in config and 'replace-with = "azure-sdk-for-rust-public"' in config
        assert Path(env["RUSTUP_HOME"]) == rustup_home
        assert Path(env["PATH"].split(os.pathsep)[0]) == cargo_home / "bin"
        assert env["PIP_CONFIG_FILE"] == os.devnull
        assert env["PIP_INDEX_URL"] == "pypi-mirror"
        assert not {"MSRUSTUP_TOOLCHAIN", "RUSTUP_TOOLCHAIN", "PIP_EXTRA_INDEX_URL", "CARGO_TARGET_DIR"} & env.keys()
        assert env["CARGO_REGISTRIES_AZURE_SDK_FOR_RUST_PUBLIC_TOKEN"] == "crates-token"
        assert check
        output = Path(command[command.index("--wheel-dir") + 1])
        output.mkdir()
        with zipfile.ZipFile(output / "pkg-0.1.0-cp311-abi3-win_amd64.whl", "w") as wheel:
            wheel.writestr("pkg/_native.pyd", RUSTC_SOURCE)

    monkeypatch.setattr(subprocess, "run", build_wheel)
    verify_sdist(archive, workdir)


@pytest.mark.parametrize("mode,diagnostic", [("", "Expected AZSDK_RUST_TOOLCHAIN"), ("ms", "explicitly selected")])
def test_linux_rust_hook_cannot_fall_back_to_public(tmp_path, mode, diagnostic):
    sh = shutil.which("sh")
    if not sh:
        pytest.skip("sh is required to exercise the container hook")
    hook = REPO_ROOT / "sdk" / "cosmos" / "azure-cosmos" / "scripts" / "install-rust-toolchain.sh"
    result = subprocess.run(
        [sh, str(hook)],
        cwd=tmp_path,
        env={**os.environ, "AZSDK_RUST_TOOLCHAIN": mode, "MSRUSTUP_TOOLCHAIN": ""},
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode != 0
    assert diagnostic in result.stderr


def test_cargo_feed_configuration_does_not_overwrite_existing_config(tmp_path):
    configure = install_step("Configure Rust build feeds", "steps/configure-cargo-feed.yml")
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
    configure = install_step("Configure Rust build feeds", "steps/configure-cargo-feed.yml")
    feed = "sparse+https://pkgs.dev.azure.com/azure-sdk/public/_packaging/example/Cargo/index/"

    result = run_powershell(
        configure,
        CARGO_HOME="",
        CARGO_FEED_URL=feed,
        HOME=str(tmp_path),
        USERPROFILE=str(tmp_path),
        RUST_TOOLCHAIN_FEED="example-feed",
    )

    assert result.returncode == 0, result.stderr
    config = tmp_path / ".cargo" / "config.toml"
    assert config.is_file()
    assert feed in config.read_text()


def test_build_powershell_scripts_parse():
    for template_path in (
        "steps/install-msrust-toolchain.yml",
        "steps/configure-cargo-feed.yml",
        "steps/install-rust-toolchain.yml",
        "steps/build-package-artifacts.yml",
        "steps/resolve-build-platforms.yml",
        "jobs/live.tests.yml",
    ):
        template = load_template(template_path)
        pending = list(template["jobs"][0]["steps"] if "jobs" in template else template["steps"])
        steps = []
        while pending:
            step = pending.pop()
            if isinstance(step, dict):
                steps.append(step)
                pending.extend(nested for value in step.values() if isinstance(value, list) for nested in value)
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
