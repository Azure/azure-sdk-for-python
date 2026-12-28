import os, tempfile, shutil
from contextlib import nullcontext
from pathlib import Path
import subprocess
import sys
from subprocess import CalledProcessError
from types import SimpleNamespace

import pytest

import ci_tools.build as build_module
from ci_tools.build import discover_targeted_packages, build_packages, build, create_package
from ci_tools.parsing import ParsedSetup
from ci_tools.versioning.version_shared import path_excluded

repo_root = os.path.join(os.path.dirname(__file__), "..", "..", "..", "..")
integration_folder = os.path.join(os.path.dirname(__file__), "integration")
pyproject_folder = os.path.join(integration_folder, "scenarios", "pyproject_build_config")
pyproject_file = os.path.join(integration_folder, "scenarios", "pyproject_build_config", "pyproject.toml")


def test_build_core():
    pass


def test_discover_targeted_packages():
    pass


def test_build_packages():
    pass


@pytest.mark.parametrize("is_metapackage", [False, True])
def test_dev_build_static_project_version(tmp_path, monkeypatch, is_metapackage):
    pyproject = tmp_path / "pyproject.toml"
    original = b'[project]\nname = "demo"\ndependencies = []\nversion = "1.2.3"\n'
    pyproject.write_bytes(original)
    if not is_metapackage:
        package = tmp_path / "demo"
        package.mkdir()
        (package / "__init__.py").write_text('NAME = "demo"\n', encoding="utf-8")
    monkeypatch.setattr(build_module, "cleanup_enabled", lambda: False)
    built_versions = []
    monkeypatch.setattr(
        build_module,
        "create_package",
        lambda root, *args, **kwargs: built_versions.append(ParsedSetup.from_path(root).version),
    )

    assert path_excluded(str(tmp_path), []) is is_metapackage
    if is_metapackage:
        with pytest.raises(SystemExit) as exc:
            build_packages([str(tmp_path)], is_dev_build=True, build_id="20261208001")
        assert exc.value.code == 1
        assert pyproject.read_bytes() == original
        assert not built_versions
    else:
        build_packages([str(tmp_path)], is_dev_build=True, build_id="20261208001")
        assert built_versions == ["1.2.3a20261208001"]


def test_build_packages_tracks_images_across_package_builds(tmp_path, monkeypatch):
    package = SimpleNamespace(ext_modules=True, uses_cibuildwheel=True)
    monkeypatch.setattr(build_module.ParsedSetup, "from_path", lambda _: package)
    monkeypatch.setattr(build_module, "cleanup_enabled", lambda: True)
    cleanup_calls = []
    monkeypatch.setattr(build_module, "cleanup_build_images", lambda images: cleanup_calls.append(images))
    image = ("docker", "shared-image")
    plan = {"first": frozenset({image}), "second": frozenset()}
    monkeypatch.setattr(build_module, "plan_image_retention", lambda _: plan)
    calls = []

    def create_package_with_tracking(*args, **kwargs):
        calls.append((kwargs["retained_images"], kwargs["pulled_images"]))

    monkeypatch.setattr(build_module, "create_package", create_package_with_tracking)

    build_packages(["first", "second"], str(tmp_path))

    assert [retained for retained, _ in calls] == [plan["first"], plan["second"]]
    assert calls[0][1] is calls[1][1]
    assert cleanup_calls == [calls[0][1]]


def test_build_packages_skips_optional_cleanup_for_mixed_engine_matrix(tmp_path, monkeypatch):
    package = SimpleNamespace(ext_modules=True, uses_cibuildwheel=True)
    monkeypatch.setattr(build_module.ParsedSetup, "from_path", lambda _: package)
    monkeypatch.setattr(build_module, "cleanup_enabled", lambda: True)
    monkeypatch.setattr(build_module, "plan_image_retention", lambda _: {"package": None})
    monkeypatch.setattr(build_module, "cleanup_build_images", lambda _: None)
    retained_images = []
    monkeypatch.setattr(
        build_module,
        "create_package",
        lambda *args, **kwargs: retained_images.append(kwargs["retained_images"]),
    )

    build_packages(["package"], str(tmp_path))

    assert retained_images == [None]


def test_build_packages_cleans_retained_images_when_any_package_step_fails(tmp_path, monkeypatch):
    package = SimpleNamespace(ext_modules=True, uses_cibuildwheel=True)
    monkeypatch.setattr(build_module.ParsedSetup, "from_path", lambda _: package)
    monkeypatch.setattr(build_module, "cleanup_enabled", lambda: True)
    image = ("docker", "retained-image")
    monkeypatch.setattr(build_module, "plan_image_retention", lambda _: {"first": frozenset({image})})
    cleanup_calls = []
    monkeypatch.setattr(
        build_module,
        "cleanup_build_images",
        lambda images: cleanup_calls.append(set(images)),
    )

    def fail_package(*args, **kwargs):
        kwargs["pulled_images"].add(image)
        raise CalledProcessError(1, ["sdist"])

    monkeypatch.setattr(build_module, "create_package", fail_package)

    with pytest.raises(CalledProcessError):
        build_packages(["first"], str(tmp_path))

    assert cleanup_calls == [{image}]


def test_venv_helpers_importable():
    from ci_tools.venv import (
        get_venv_call,
        get_pip_command,
        get_venv_python,
        install_into_venv,
        uninstall_from_venv,
        pip_install,
        pip_uninstall,
        pip_install_requirements_file,
        run_pip_freeze,
        get_pip_list_output,
    )

    # Verify re-exports from ci_tools.functions still work
    from ci_tools.functions import get_venv_call as f_get_venv_call

    assert f_get_venv_call is get_venv_call


@pytest.fixture
def inherited_trust(tmp_path, monkeypatch):
    monkeypatch.setenv("SSL_CERT_FILE", str(tmp_path / "pipeline-ca-bundle.pem"))
    monkeypatch.setenv("NODE_EXTRA_CA_CERTS", str(tmp_path / "unused-node-ca.pem"))


@pytest.mark.parametrize("is_pyproject", [False, True])
@pytest.mark.parametrize("ext_modules,uses_cibuildwheel", [(True, False), (False, True)])
@pytest.mark.parametrize("fail", [False, True])
@pytest.mark.parametrize("enable_sdist", [False, True])
def test_create_compiled_package_inherits_environment(
    inherited_trust, is_pyproject, ext_modules, uses_cibuildwheel, fail, enable_sdist, tmp_path, monkeypatch
):
    monkeypatch.delenv("TF_BUILD", raising=False)
    monkeypatch.delenv("AZURESDK_REMOVE_CIBW_IMAGES", raising=False)
    package = SimpleNamespace(
        is_pyproject=is_pyproject,
        ext_modules=ext_modules,
        uses_cibuildwheel=uses_cibuildwheel,
        folder=str(tmp_path),
    )
    monkeypatch.setattr(build_module.ParsedSetup, "from_path", lambda _: package)
    dist = str(tmp_path / "dist")
    monkeypatch.setattr(build_module, "get_artifact_directory", lambda _: dist)
    before = os.environ.copy()
    calls = []

    def run_build(command, **kwargs):
        calls.append(command)
        assert kwargs["cwd"] == package.folder
        assert kwargs["check"] is True
        assert "env" not in kwargs
        assert os.environ == before
        if command[2] == "cibuildwheel" and fail:
            raise CalledProcessError(1, command)

    monkeypatch.setattr(build_module, "run_logged", run_build)
    if fail:
        with pytest.raises(CalledProcessError):
            build_module.create_package(package.folder, dist, enable_sdist=enable_sdist)
    else:
        build_module.create_package(package.folder, dist, enable_sdist=enable_sdist)

    assert calls[0] == [sys.executable, "-m", "cibuildwheel", "--output-dir", dist]
    assert len(calls) == (1 if fail or not enable_sdist else 2)
    if not fail and enable_sdist:
        assert calls[1] == (
            [sys.executable, "-m", "build", "-s", "-o", dist]
            if is_pyproject
            else [sys.executable, "setup.py", "sdist", "-d", dist]
        )
    assert os.environ == before


@pytest.mark.parametrize("is_pyproject", [False, True])
@pytest.mark.parametrize("fail", [False, True])
@pytest.mark.parametrize("enable_sdist", [False, True])
def test_compiled_build_uses_scoped_temp_environment(tmp_path, monkeypatch, is_pyproject, fail, enable_sdist):
    from ci_tools import linux_wheels

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("TF_BUILD", "true")
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    monkeypatch.delenv("AZURESDK_REMOVE_CIBW_IMAGES", raising=False)
    monkeypatch.setattr(linux_wheels, "_host_lock", nullcontext)
    package = SimpleNamespace(is_pyproject=is_pyproject, ext_modules=True, uses_cibuildwheel=True, folder=str(tmp_path))
    monkeypatch.setattr(build_module.ParsedSetup, "from_path", lambda _: package)
    monkeypatch.setattr(build_module, "get_artifact_directory", lambda _: str(tmp_path / "dist"))
    before = os.environ.copy()
    temp_paths = []

    def run_build(command, **kwargs):
        if "cibuildwheel" not in command:
            assert "env" not in kwargs
            assert os.environ == before
            assert not temp_paths[0].exists()
            return
        temp_dir = Path(kwargs["env"]["TMPDIR"])
        temp_paths.append(temp_dir)
        assert temp_dir.parent == tmp_path
        assert temp_dir.is_dir()
        assert kwargs["env"] == {**before, "TMPDIR": str(temp_dir)}
        assert os.environ == before
        (temp_dir / "intermediate").write_text("data")
        if fail:
            raise CalledProcessError(1, command)

    monkeypatch.setattr(build_module, "run_logged", run_build)
    with pytest.raises(CalledProcessError) if fail else nullcontext():
        create_package(package.folder, str(tmp_path / "dist"), enable_sdist=enable_sdist)

    assert len(temp_paths) == 1
    assert not temp_paths[0].exists()
    assert os.environ == before


def test_compiled_build_labels_container_for_cleanup_recovery(tmp_path, monkeypatch):
    from cibuildwheel.oci_container import OCIContainerEngineConfig
    from ci_tools import linux_wheels

    monkeypatch.setattr(build_module, "cleanup_enabled", lambda: True)
    monkeypatch.setattr(
        build_module,
        "container_engine_config_with_owner",
        lambda **_: "docker; create_args: --network=host --label=com.azure-sdk.python.cibuildwheel.owner=boot-id:123:456",
    )
    monkeypatch.setattr(build_module, "linux_image_cleanup", lambda *args: nullcontext(str(tmp_path)))
    monkeypatch.setattr(build_module, "windows_wheel_config", lambda _: nullcontext(([], {})))
    monkeypatch.setenv("CIBW_CONTAINER_ENGINE_LINUX", "docker; create_args: '--network=host'")
    calls = []
    monkeypatch.setattr(build_module, "run_logged", lambda *args, **kwargs: calls.append(kwargs))

    build_module._build_compiled_wheel("package", "dist", False, frozenset(), set())

    config = OCIContainerEngineConfig.from_config_string(calls[0]["env"]["CIBW_CONTAINER_ENGINE_LINUX"])
    assert config.create_args == (
        "--network=host",
        f"--label={linux_wheels.CONTAINER_OWNER_LABEL}=boot-id:123:456",
    )


@pytest.mark.parametrize("is_pyproject", [False, True])
@pytest.mark.parametrize("ext_modules,enable_wheel", [(False, True), (True, False)])
def test_non_cibuildwheel_builds_inherit_environment(
    inherited_trust, is_pyproject, ext_modules, enable_wheel, tmp_path, monkeypatch
):
    package = SimpleNamespace(
        is_pyproject=is_pyproject,
        ext_modules=ext_modules,
        uses_cibuildwheel=False,
        folder=str(tmp_path),
        requires=[],
    )
    monkeypatch.setattr(build_module.ParsedSetup, "from_path", lambda _: package)
    monkeypatch.setattr(build_module, "get_artifact_directory", lambda _: str(tmp_path / "dist"))
    monkeypatch.setattr(build_module, "get_pip_list_output", lambda _: {})
    before = os.environ.copy()
    calls = []

    def run_build(command, **kwargs):
        calls.append(command)
        assert "cibuildwheel" not in command
        assert "env" not in kwargs
        assert os.environ == before

    monkeypatch.setattr(build_module, "run_logged", run_build)
    build_module.create_package(package.folder, str(tmp_path / "dist"), enable_wheel=enable_wheel)
    assert len(calls) == (2 if enable_wheel or (is_pyproject and not ext_modules) else 1)
    assert os.environ == before


@pytest.fixture
def build_commands(monkeypatch):
    calls = []
    monkeypatch.setattr("ci_tools.build.run_logged", lambda command, **kwargs: calls.append((command, kwargs)))
    monkeypatch.setattr("ci_tools.build.get_pip_list_output", lambda executable: {})
    return calls


@pytest.mark.parametrize(
    "scenario,cibuildwheel_config,compiled",
    [
        ("pyproject_project_def", "", False),
        ("pyproject_project_def_with_extension", "", True),
        ("setup_py_project_def", "", False),
        ("pyproject_project_def", '\n[tool.cibuildwheel]\nbuild = "cp310-*"\n', True),
        ("setup_py_project_def", '\n[tool.cibuildwheel]\nbuild = "cp310-*"\n', True),
    ],
)
@pytest.mark.parametrize("enable_wheel,enable_sdist", [(True, False), (True, True), (False, True)])
def test_create_package_build_routing(
    tmp_path, build_commands, scenario, cibuildwheel_config, compiled, enable_wheel, enable_sdist
):
    package = tmp_path / "package"
    shutil.copytree(os.path.join(integration_folder, "scenarios", scenario), package)
    if cibuildwheel_config:
        pyproject = package / "pyproject.toml"
        contents = pyproject.read_text() if pyproject.exists() else ""
        contents = contents.replace("setuptools.build_meta", "maturin")
        pyproject.write_text(contents + cibuildwheel_config)

    destination = tmp_path / "dist"
    create_package(str(package), str(destination), enable_wheel=enable_wheel, enable_sdist=enable_sdist)

    commands = [command for command, _ in build_commands]
    cibuildwheel_command = [sys.executable, "-m", "cibuildwheel", "--output-dir", str(destination)]
    assert (cibuildwheel_command in commands) is (compiled and enable_wheel)
    assert all(options["cwd"] == str(package) for _, options in build_commands)
    assert all(options["check"] for command, options in build_commands if "pip" not in command)
    if compiled and scenario.startswith("pyproject"):
        assert commands == ([cibuildwheel_command] if enable_wheel else []) + (
            [[sys.executable, "-m", "build", "-s", "-o", str(destination)]] if enable_sdist else []
        )
    elif not compiled and scenario.startswith("pyproject"):
        build_flags = "-nsw" if enable_wheel and enable_sdist else "-nw" if enable_wheel else "-ns"
        assert commands[-1] == [
            sys.executable,
            "-m",
            "build",
            build_flags,
            "-o",
            str(destination),
        ]
    else:
        expected_commands = []
        if enable_wheel:
            expected_commands.append(
                cibuildwheel_command
                if compiled
                else [sys.executable, "setup.py", "bdist_wheel", "-d", str(destination)]
            )
        if enable_sdist:
            expected_commands.append([sys.executable, "setup.py", "sdist", "-d", str(destination)])
        assert commands == expected_commands


def test_sdist_only_does_not_invoke_cibuildwheel(tmp_path, build_commands):
    package = tmp_path / "package"
    shutil.copytree(os.path.join(integration_folder, "scenarios", "pyproject_project_def"), package)
    pyproject = package / "pyproject.toml"
    contents = pyproject.read_text().replace("setuptools.build_meta", "maturin")
    contents = contents.replace('requires = ["setuptools>=61.0.0", "wheel"]', 'requires = ["maturin"]')
    pyproject.write_text(contents + '\n[tool.cibuildwheel]\nbuild = "cp310-*"\n')

    destination = tmp_path / "dist"
    create_package(str(package), str(destination), enable_wheel=False)

    assert [command for command, _ in build_commands] == [[sys.executable, "-m", "build", "-s", "-o", str(destination)]]
    assert build_commands[0][1]["check"] is True


def test_cibuildwheel_failure_propagates(tmp_path, monkeypatch):
    package = tmp_path / "package"
    shutil.copytree(os.path.join(integration_folder, "scenarios", "pyproject_project_def_with_extension"), package)

    def fail_build(command, **kwargs):
        raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr("ci_tools.build.run_logged", fail_build)
    with pytest.raises(subprocess.CalledProcessError):
        create_package(str(package), str(tmp_path / "dist"))
