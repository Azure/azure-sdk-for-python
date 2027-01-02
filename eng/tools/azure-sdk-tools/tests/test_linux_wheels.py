# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------

from collections import namedtuple
from contextlib import contextmanager
import json
from pathlib import Path
import stat
import subprocess
import types

import pytest

from ci_tools import linux_wheels

REPO_ROOT = Path(__file__).resolve().parents[4]
FakeEngineConfig = namedtuple("FakeEngineConfig", ["name", "create_args", "disable_host_mount"])


def build_steps(images, engine="docker", create_args=()):
    engine_config = FakeEngineConfig(engine, create_args, False)
    return [types.SimpleNamespace(container_engine=engine_config, container_image=image) for image in images]


@pytest.fixture
def engine(monkeypatch, tmp_path):
    """Fake container engine that tracks present images and removal commands."""
    state = {"present": set(), "removed": [], "containers": {}, "removed_containers": [], "operations": []}

    def run(command, **_):
        state["operations"].append(command)
        if command[1:3] == ["container", "ls"]:
            label = command[-1].split("=", 2)[-1]
            container_ids = [container_id for container_id, value in state["containers"].items() if value[0] == label]
            return subprocess.CompletedProcess(command, 0, stdout="\n".join(container_ids))
        if command[1:3] == ["container", "rm"]:
            for container_id in command[4:]:
                state["containers"].pop(container_id, None)
                state["removed_containers"].append(container_id)
            return subprocess.CompletedProcess(command, 0, stdout="", stderr="")
        _, _, action, image = command
        if command[1:3] == ["image", "inspect"]:
            present = image in state["present"]
            return subprocess.CompletedProcess(
                command, 0 if present else 1, stderr="" if present else f"No such image: {image}"
            )
        if any(value[1] == image for value in state["containers"].values()):
            return subprocess.CompletedProcess(command, 1, stdout="", stderr="image is in use")
        state["present"].discard(image)
        state["removed"].append(image)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(linux_wheels.sys, "platform", "linux")
    monkeypatch.setenv(linux_wheels.CLEANUP_VARIABLE, "true")
    monkeypatch.delenv("TF_BUILD", raising=False)
    monkeypatch.setattr(linux_wheels, "STATE_PATH", str(tmp_path / "manifest.json"))
    monkeypatch.setattr(linux_wheels, "_process_owner", lambda: "current:1")
    monkeypatch.setattr(linux_wheels, "_owner_is_alive", lambda owner: owner == "current:1")
    monkeypatch.setattr(linux_wheels.subprocess, "run", run)
    monkeypatch.setattr(
        linux_wheels,
        "_linux_build_steps",
        lambda _: build_steps({"cached-image", "pulled-image", "unused-image"}),
    )

    @contextmanager
    def lock():
        state["locked"] = True
        yield
        state["locked"] = False

    monkeypatch.setattr(linux_wheels, "_host_lock", lock)
    return state


def test_removes_only_images_pulled_by_the_build(engine):
    engine["present"].add("cached-image")
    with linux_wheels.linux_image_cleanup("package"):
        assert engine["locked"]
        engine["present"].add("pulled-image")

    assert engine["removed"] == ["pulled-image"]
    assert engine["present"] == {"cached-image"}
    assert not engine["locked"]


def test_skips_cleanup_without_host_lock(engine, monkeypatch):
    @contextmanager
    def unavailable():
        raise PermissionError("lock denied")
        yield  # pylint: disable=unreachable

    monkeypatch.setattr(linux_wheels, "_host_lock", unavailable)
    with linux_wheels.linux_image_cleanup("package"):
        engine["present"].add("pulled-image")

    assert engine["removed"] == []


def test_pipeline_build_fails_if_host_lock_is_unavailable(engine, monkeypatch):
    @contextmanager
    def unavailable():
        raise PermissionError("lock denied")
        yield  # pylint: disable=unreachable

    monkeypatch.setattr(linux_wheels, "_host_lock", unavailable)
    monkeypatch.setenv("TF_BUILD", "True")

    with pytest.raises(RuntimeError, match="host lock unavailable"):
        with linux_wheels.linux_image_cleanup("package"):
            pass

    assert engine["removed"] == []


def test_pipeline_build_without_cleanup_still_takes_lock(engine, monkeypatch):
    monkeypatch.delenv(linux_wheels.CLEANUP_VARIABLE)
    monkeypatch.setenv("TF_BUILD", "True")
    with linux_wheels.linux_image_cleanup("package"):
        assert engine["locked"]
        engine["present"].add("pulled-image")

    assert engine["removed"] == []


def test_removes_pulled_images_when_build_fails(engine):
    with pytest.raises(RuntimeError):
        with linux_wheels.linux_image_cleanup("package"):
            engine["present"].add("pulled-image")
            raise RuntimeError("build failed")

    assert engine["removed"] == ["pulled-image"]


def test_keeps_images_needed_by_later_packages(engine):
    with linux_wheels.linux_image_cleanup("package", keep={("docker", "pulled-image")}):
        engine["present"].update({"pulled-image", "unused-image"})

    assert engine["removed"] == ["unused-image"]


def test_removes_job_pulled_images_after_their_last_package_use(engine):
    pulled_images = set()
    engine["present"].add("cached-image")
    with linux_wheels.linux_image_cleanup("first", keep={("docker", "pulled-image")}, pulled_images=pulled_images):
        engine["present"].update({"pulled-image", "unused-image"})

    assert engine["removed"] == ["unused-image"]
    assert pulled_images == {("docker", "pulled-image")}

    with linux_wheels.linux_image_cleanup("last", pulled_images=pulled_images):
        engine["present"].add("unused-image")

    assert engine["removed"] == ["unused-image", "pulled-image", "unused-image"]
    assert engine["present"] == {"cached-image"}
    assert pulled_images == set()


@pytest.mark.parametrize("error", ["exit_status", "os_error"])
def test_retries_failed_image_removal_on_later_package(engine, monkeypatch, error):
    pulled_images = set()
    run = linux_wheels.subprocess.run
    warnings = []
    monkeypatch.setattr(linux_wheels.logger, "warning", warnings.append)

    def fail_remove(command, **kwargs):
        if command[2:] == ["rm", "pulled-image"]:
            if error == "os_error":
                raise OSError("engine unavailable")
            return subprocess.CompletedProcess(command, 1, stdout="", stderr="image in use")
        return run(command, **kwargs)

    monkeypatch.setattr(linux_wheels.subprocess, "run", fail_remove)
    with linux_wheels.linux_image_cleanup("first", pulled_images=pulled_images):
        engine["present"].add("pulled-image")

    assert pulled_images == {("docker", "pulled-image")}
    assert any(("engine unavailable" if error == "os_error" else "image in use") in warning for warning in warnings)

    monkeypatch.setattr(linux_wheels.subprocess, "run", run)
    with linux_wheels.linux_image_cleanup("second", pulled_images=pulled_images):
        pass

    assert "pulled-image" in engine["removed"]
    assert not pulled_images


def test_container_engine_config_labels_containers_for_build_recovery(monkeypatch):
    from cibuildwheel.oci_container import OCIContainerEngineConfig

    monkeypatch.setenv(
        "CIBW_CONTAINER_ENGINE_LINUX",
        "podman; create_args: --network=host '--volume=/tmp/a path:/mount'; disable_host_mount: true",
    )
    owner = "boot-id:123:456"

    config = OCIContainerEngineConfig.from_config_string(linux_wheels.container_engine_config_with_owner(owner))

    assert config.name == "podman"
    assert config.disable_host_mount
    assert config.create_args == (
        "--network=host",
        "--volume=/tmp/a path:/mount",
        f"--label={linux_wheels.CONTAINER_OWNER_LABEL}={owner}",
    )


def test_container_engine_config_preserves_package_options(tmp_path, monkeypatch):
    from cibuildwheel.oci_container import OCIContainerEngineConfig

    monkeypatch.delenv("CIBW_CONTAINER_ENGINE_LINUX", raising=False)
    monkeypatch.delenv("CIBW_CONTAINER_ENGINE", raising=False)
    (tmp_path / "pyproject.toml").write_text(
        """
[project]
name = "demo"
version = "1.0"
[tool.cibuildwheel]
build = "cp313-*"
[tool.cibuildwheel.linux]
container-engine = "podman; create_args: --network=host"
""",
        encoding="utf-8",
    )

    config = OCIContainerEngineConfig.from_config_string(
        linux_wheels.container_engine_config_with_owner("boot-id:123:456", str(tmp_path))
    )

    assert config.name == "podman"
    assert config.create_args == (
        "--network=host",
        f"--label={linux_wheels.CONTAINER_OWNER_LABEL}=boot-id:123:456",
    )


def test_skips_cleanup_when_package_image_plan_failed(engine):
    with linux_wheels.linux_image_cleanup("package", keep=None):
        engine["present"].add("pulled-image")

    assert engine["removed"] == []


def test_plan_retains_images_needed_by_later_packages(monkeypatch):
    images = {"first": {("docker", "a"), ("docker", "b")}, "second": {("docker", "b"), ("docker", "c")}}
    monkeypatch.setattr(
        linux_wheels,
        "_linux_build_steps",
        lambda package: build_steps({image for _, image in images[package]}),
    )

    assert linux_wheels.plan_image_retention(["first", "second"]) == {
        "first": {("docker", "b"), ("docker", "c")},
        "second": set(),
    }


def test_plan_failure_disables_cleanup_for_all_packages(monkeypatch):
    def resolve(package):
        if package == "second":
            raise ValueError("invalid cibuildwheel config")
        return build_steps({"a"})

    monkeypatch.setattr(linux_wheels, "_linux_build_steps", resolve)

    assert linux_wheels.plan_image_retention(["first", "second"]) is None


def test_plan_disables_optional_cleanup_for_per_target_engine_options(tmp_path, monkeypatch):
    pytest.importorskip("cibuildwheel")
    for name in list(linux_wheels.os.environ):
        if name.startswith("CIBW_"):
            monkeypatch.delenv(name)
    (tmp_path / "pyproject.toml").write_text(
        """
[project]
name = "demo"
version = "1.0"
[tool.cibuildwheel]
build = "cp312-* cp313-*"
[tool.cibuildwheel.linux]
archs = "x86_64"
[[tool.cibuildwheel.overrides]]
select = "cp313-*"
container-engine = "docker; create_args: --privileged"
""",
        encoding="utf-8",
    )

    assert linux_wheels.plan_image_retention([str(tmp_path)]) == {str(tmp_path): None}


def test_build_removes_only_images_not_needed_by_later_package(tmp_path, monkeypatch):
    pytest.importorskip("cibuildwheel")
    for name in list(linux_wheels.os.environ):
        if name.startswith("CIBW_"):
            monkeypatch.delenv(name)
    first, second = tmp_path / "first", tmp_path / "second"
    for package, skip in ((first, ""), (second, "*-musllinux_*")):
        package.mkdir()
        (package / "pyproject.toml").write_text(
            f"""
[project]
name = "{package.name}"
version = "1.0"
requires-python = ">=3.11"
[tool.cibuildwheel]
build = "cp311-*"
skip = "{skip}"
[tool.cibuildwheel.linux]
archs = "x86_64 aarch64"
manylinux-x86_64-image = "manylinux_2_28"
manylinux-aarch64-image = "manylinux_2_28"
musllinux-x86_64-image = "musllinux_1_2"
musllinux-aarch64-image = "musllinux_1_2"
""",
            encoding="utf-8",
        )

    retained = linux_wheels.plan_image_retention([first, second])

    images = {(step.container_engine.name, step.container_image) for step in linux_wheels._linux_build_steps(first)}
    removable = images - retained[first]
    assert sorted(image.split(":")[0].split("@")[0] for _, image in removable) == [
        "quay.io/pypa/musllinux_1_2_aarch64",
        "quay.io/pypa/musllinux_1_2_x86_64",
    ]
    assert retained[second] == set()


def test_cleanup_requires_opt_in(engine, monkeypatch):
    monkeypatch.delenv(linux_wheels.CLEANUP_VARIABLE)
    monkeypatch.delenv("TF_BUILD", raising=False)
    with linux_wheels.linux_image_cleanup("package"):
        assert "locked" not in engine
        engine["present"].add("pulled-image")

    assert engine["removed"] == []


def test_image_resolution_failure_does_not_block_build(engine, monkeypatch):
    def fail(_):
        raise ValueError("bad config")

    monkeypatch.setattr(linux_wheels, "_linux_build_steps", fail)
    with linux_wheels.linux_image_cleanup("package"):
        engine["present"].add("pulled-image")

    assert engine["removed"] == []


def test_build_failure_is_not_chained_to_cleanup_preparation_error(engine, monkeypatch):
    def fail(_):
        raise ValueError("bad config")

    monkeypatch.setattr(linux_wheels, "_linux_build_steps", fail)
    with pytest.raises(RuntimeError, match="build failed") as error:
        with linux_wheels.linux_image_cleanup("package"):
            raise RuntimeError("build failed")

    assert error.value.__context__ is None


def test_failed_image_inspection_does_not_track_partial_results(engine, monkeypatch):
    monkeypatch.setattr(linux_wheels, "_linux_build_steps", lambda _: build_steps({"first", "second"}))

    def inspect(_engine, image):
        if image == "second":
            raise OSError("engine unavailable")
        return False

    monkeypatch.setattr(linux_wheels, "_image_exists", inspect)
    pulled_images = set()
    with linux_wheels.linux_image_cleanup("package", pulled_images=pulled_images):
        engine["present"].add("first")

    assert not pulled_images
    assert engine["removed"] == []


def test_docker_daemon_inspection_error_does_not_remove_existing_image(engine, monkeypatch):
    engine["present"].add("cached-image")
    run = linux_wheels.subprocess.run

    def daemon_unavailable(command, **kwargs):
        if command[1:3] == ["image", "inspect"]:
            return subprocess.CompletedProcess(command, 1, stderr="Cannot connect to the Docker daemon")
        return run(command, **kwargs)

    monkeypatch.setattr(linux_wheels.subprocess, "run", daemon_unavailable)
    with linux_wheels.linux_image_cleanup("package"):
        pass

    assert engine["removed"] == []
    assert "cached-image" in engine["present"]


@pytest.mark.parametrize(
    "image",
    [
        ["/tmp/untrusted-engine", "cached-image"],
        ["docker", "--force"],
        ["docker", 123],
        ["docker"],
    ],
)
def test_manifest_rejects_invalid_images(engine, monkeypatch, image):
    manifest = Path(linux_wheels.STATE_PATH)
    manifest.write_text(json.dumps({"abandoned:2": [image]}), encoding="utf-8")
    commands = []
    monkeypatch.setattr(linux_wheels.subprocess, "run", lambda command, **_: commands.append(command))

    with linux_wheels.linux_image_cleanup("package"):
        pass

    assert commands == []


def test_process_owner_detects_reused_pid_with_complex_process_name(monkeypatch):
    pid = linux_wheels.os.getpid()
    fields = ["S"] + ["0"] * 18 + ["12345"]
    process_stat = f"{pid} (cibw (package) name) " + " ".join(fields)

    def proc_path(path):
        if path == "/proc/sys/kernel/random/boot_id":
            contents = "boot-id\n"
        elif path == f"/proc/{pid}/stat":
            contents = process_stat
        else:
            raise AssertionError(f"Unexpected path: {path}")
        return types.SimpleNamespace(read_text=lambda **_: contents)

    monkeypatch.setattr(linux_wheels, "Path", proc_path)
    owner = linux_wheels._process_owner()

    assert owner == f"boot-id:{pid}:12345"
    assert linux_wheels._owner_is_alive(owner)
    assert not linux_wheels._owner_is_alive(f"boot-id:{pid}:67890")


def test_state_directory_is_private(monkeypatch, tmp_path):
    state_dir = tmp_path / "state"
    monkeypatch.setattr(linux_wheels, "STATE_PATH", str(state_dir / "images.json"))

    linux_wheels._ensure_state_directory()

    assert state_dir.is_dir()
    if linux_wheels.os.name == "posix":
        assert stat.S_IMODE(state_dir.stat().st_mode) == 0o700


def test_recovers_images_from_abandoned_builds(engine, monkeypatch):
    monkeypatch.setattr(linux_wheels, "_owner_is_alive", lambda owner: False)
    engine["present"].update({"cached-image", "pulled-image", "unused-image", "orphaned-image"})
    owner = "boot-id:2:1"
    engine["containers"]["0123456789ab"] = (owner, "orphaned-image")
    engine["containers"]["abcdef012345"] = ("unrelated:owner", "unrelated-image")
    manifest = Path(linux_wheels.STATE_PATH)
    manifest.write_text(
        json.dumps({owner: {"engines": ["docker"], "images": [["docker", "orphaned-image"]]}}),
        encoding="utf-8",
    )

    with linux_wheels.linux_image_cleanup("package"):
        pass

    assert engine["removed_containers"] == ["0123456789ab"]
    assert "abcdef012345" in engine["containers"]
    assert engine["removed"] == ["orphaned-image"]
    assert not manifest.exists()
    assert engine["operations"].index(["docker", "container", "rm", "--force", "0123456789ab"]) < engine[
        "operations"
    ].index(["docker", "image", "rm", "orphaned-image"])


def test_preserves_manifest_entries_when_orphan_removal_fails(engine, monkeypatch):
    monkeypatch.setattr(linux_wheels, "_owner_is_alive", lambda owner: False)
    engine["present"].update({"cached-image", "pulled-image", "unused-image", "orphaned-image"})
    manifest = Path(linux_wheels.STATE_PATH)
    manifest.write_text(
        '{"abandoned:2": [["docker", "orphaned-image"]]}',
        encoding="utf-8",
    )
    run = linux_wheels.subprocess.run

    def fail_remove(command, **kwargs):
        if command[2:] == ["rm", "orphaned-image"]:
            return subprocess.CompletedProcess(command, 1, stdout="", stderr="image in use")
        return run(command, **kwargs)

    monkeypatch.setattr(linux_wheels.subprocess, "run", fail_remove)
    with linux_wheels.linux_image_cleanup("package"):
        pass

    assert json.loads(manifest.read_text(encoding="utf-8")) == {
        "abandoned:2": {"engines": ["docker"], "images": [["docker", "orphaned-image"]]}
    }


@pytest.mark.parametrize(
    "failure, message",
    [
        ("ls", "permission denied"),
        ("rm", "permission denied"),
        ("invalid_id", "invalid container ID"),
        ("timeout", "timed out"),
    ],
)
def test_preserves_manifest_when_abandoned_container_cannot_be_removed(engine, monkeypatch, failure, message):
    monkeypatch.setattr(linux_wheels, "_owner_is_alive", lambda owner: False)
    owner = "abandoned:2"
    engine["present"].add("orphaned-image")
    engine["containers"]["0123456789ab"] = (owner, "orphaned-image")
    manifest = Path(linux_wheels.STATE_PATH)
    manifest.write_text(
        json.dumps({owner: {"engines": ["docker"], "images": [["docker", "orphaned-image"]]}}),
        encoding="utf-8",
    )
    run = linux_wheels.subprocess.run
    warnings = []
    monkeypatch.setattr(linux_wheels.logger, "warning", warnings.append)

    def fail_container_removal(command, **kwargs):
        if command[1:3] == ["container", "ls"]:
            if failure == "timeout":
                raise subprocess.TimeoutExpired(command, linux_wheels.ENGINE_COMMAND_TIMEOUT_SECONDS)
            if failure == "invalid_id":
                return subprocess.CompletedProcess(command, 0, stdout="not-a-container-id")
        if command[1:3] == ["container", failure]:
            return subprocess.CompletedProcess(command, 1, stderr="permission denied")
        return run(command, **kwargs)

    monkeypatch.setattr(linux_wheels.subprocess, "run", fail_container_removal)

    with linux_wheels.linux_image_cleanup("package"):
        pass

    assert engine["removed"] == []
    assert engine["removed_containers"] == []
    assert any(message in warning for warning in warnings)
    assert json.loads(manifest.read_text(encoding="utf-8")) == {
        owner: {"engines": ["docker"], "images": [["docker", "orphaned-image"]]}
    }


def test_cleans_retained_images_after_package_loop_finishes_or_fails(engine):
    image = ("docker", "pulled-image")
    owner = "current:1"
    engine["present"].add("pulled-image")
    manifest = Path(linux_wheels.STATE_PATH)
    manifest.write_text(json.dumps({owner: [list(image)]}), encoding="utf-8")

    linux_wheels.cleanup_build_images({image})

    assert engine["removed"] == ["pulled-image"]
    assert not manifest.exists()


def test_recovers_abandoned_containers_without_removing_preexisting_images(engine, monkeypatch):
    owner = "abandoned:2"
    engine["present"].add("cached-image")
    engine["containers"]["0123456789ab"] = (owner, "cached-image")
    monkeypatch.setattr(linux_wheels, "_owner_is_alive", lambda current_owner: current_owner != owner)
    manifest = Path(linux_wheels.STATE_PATH)
    manifest.write_text(json.dumps({owner: {"engines": ["docker"], "images": []}}), encoding="utf-8")

    with linux_wheels.linux_image_cleanup("package"):
        pass

    assert engine["removed_containers"] == ["0123456789ab"]
    assert engine["removed"] == []
    assert "cached-image" in engine["present"]
    assert not manifest.exists()


def test_persists_owner_engine_while_build_uses_preexisting_images(engine):
    engine["present"].update({"cached-image", "pulled-image", "unused-image"})
    manifest = Path(linux_wheels.STATE_PATH)

    with linux_wheels.linux_image_cleanup("package"):
        assert json.loads(manifest.read_text(encoding="utf-8")) == {"current:1": {"engines": ["docker"], "images": []}}

    assert not manifest.exists()


def test_docker_inspection_has_a_timeout(engine, monkeypatch):
    calls = []

    def inspect(command, **kwargs):
        calls.append(kwargs)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(linux_wheels.subprocess, "run", inspect)
    assert linux_wheels._image_exists("docker", "cached-image")
    assert calls == [
        {"capture_output": True, "text": True, "check": False, "timeout": linux_wheels.ENGINE_COMMAND_TIMEOUT_SECONDS}
    ]


def test_host_lock_times_out(monkeypatch, tmp_path):
    lock_path = tmp_path / "lock"
    lock_path.touch()
    monkeypatch.setattr(linux_wheels, "LOCK_PATH", str(lock_path))
    monkeypatch.setattr(linux_wheels, "STATE_PATH", str(tmp_path / "manifest.json"))
    monkeypatch.setattr(linux_wheels, "LOCK_TIMEOUT_SECONDS", 1)
    monkeypatch.setattr(linux_wheels.time, "monotonic", iter([0, 0, 2]).__next__)
    monkeypatch.setattr(linux_wheels.time, "sleep", lambda _: None)

    def busy(*_):
        raise BlockingIOError()

    fake_fcntl = types.ModuleType("fcntl")
    fake_fcntl.LOCK_EX = 1
    fake_fcntl.LOCK_NB = 2
    fake_fcntl.flock = busy
    monkeypatch.setitem(linux_wheels.sys.modules, "fcntl", fake_fcntl)
    with pytest.raises(TimeoutError, match="Timed out waiting"):
        with linux_wheels._host_lock():
            pass


def test_image_removal_timeout_keeps_image_tracked(engine, monkeypatch):
    def timeout(command, **_):
        if command[2:] == ["inspect", "pulled-image"]:
            return subprocess.CompletedProcess(command, 0)
        raise subprocess.TimeoutExpired(command, linux_wheels.ENGINE_COMMAND_TIMEOUT_SECONDS)

    monkeypatch.setattr(linux_wheels.subprocess, "run", timeout)
    assert linux_wheels._remove_images({("docker", "pulled-image")}) == set()


def test_resolves_each_linux_build_image(monkeypatch):
    pytest.importorskip("cibuildwheel")
    for name in list(linux_wheels.os.environ):
        if name.startswith("CIBW_"):
            monkeypatch.delenv(name)
    package = REPO_ROOT / "sdk" / "storage" / "azure-storage-extensions"
    monkeypatch.chdir(package)

    images = {(step.container_engine.name, step.container_image) for step in linux_wheels._linux_build_steps(package)}

    assert {engine for engine, _ in images} == {"docker"}
    image_names = sorted(image.split("@")[0].split(":")[0] for _, image in images)
    assert image_names == [
        "quay.io/pypa/manylinux_2_28_aarch64",
        "quay.io/pypa/manylinux_2_28_x86_64",
        "quay.io/pypa/musllinux_1_2_aarch64",
        "quay.io/pypa/musllinux_1_2_x86_64",
    ]
