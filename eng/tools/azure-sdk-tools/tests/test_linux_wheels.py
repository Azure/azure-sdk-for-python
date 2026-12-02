# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------

from contextlib import contextmanager
from pathlib import Path
import subprocess

import pytest

from ci_tools import linux_wheels

REPO_ROOT = Path(__file__).resolve().parents[4]


@pytest.fixture
def engine(monkeypatch):
    """Fake container engine that tracks present images and removal commands."""
    state = {"present": set(), "removed": []}

    def run(command, **_):
        _, _, action, image = command
        if action == "inspect":
            return subprocess.CompletedProcess(command, 0 if image in state["present"] else 1)
        state["present"].discard(image)
        state["removed"].append(image)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(linux_wheels.sys, "platform", "linux")
    monkeypatch.setenv(linux_wheels.CLEANUP_VARIABLE, "true")
    monkeypatch.setattr(linux_wheels.subprocess, "run", run)
    monkeypatch.setattr(
        linux_wheels,
        "_container_images",
        lambda _: {("docker", "cached-image"), ("docker", "pulled-image"), ("docker", "unused-image")},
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


def test_skips_cleanup_when_package_image_plan_failed(engine):
    with linux_wheels.linux_image_cleanup("package", keep=None):
        engine["present"].add("pulled-image")

    assert engine["removed"] == []


def test_plan_retains_later_images_and_everything_for_last_package(monkeypatch):
    images = {"first": {("docker", "a"), ("docker", "b")}, "second": {("docker", "b"), ("docker", "c")}}
    monkeypatch.setattr(linux_wheels, "_container_images", images.__getitem__)

    assert linux_wheels.plan_image_retention(["first", "second"]) == {
        "first": {("docker", "b"), ("docker", "c")},
        "second": {("docker", "b"), ("docker", "c")},
    }


def test_plan_failure_disables_cleanup_for_all_packages(monkeypatch):
    def resolve(package):
        if package == "second":
            raise ValueError("invalid cibuildwheel config")
        return {("docker", "a")}

    monkeypatch.setattr(linux_wheels, "_container_images", resolve)

    assert linux_wheels.plan_image_retention(["first", "second"]) is None


def test_storage_build_removes_only_musllinux_images(monkeypatch):
    pytest.importorskip("cibuildwheel")
    for name in list(linux_wheels.os.environ):
        if name.startswith("CIBW_"):
            monkeypatch.delenv(name)
    storage = REPO_ROOT / "sdk" / "storage"
    extensions, transfer = storage / "azure-storage-extensions", storage / "azure-storage-extensionstransfer"

    retained = linux_wheels.plan_image_retention([extensions, transfer])

    removable = linux_wheels._container_images(extensions) - retained[extensions]
    assert sorted(image.split(":")[0].split("@")[0] for _, image in removable) == [
        "quay.io/pypa/musllinux_1_2_aarch64",
        "quay.io/pypa/musllinux_1_2_x86_64",
    ]
    assert retained[transfer] == linux_wheels._container_images(transfer)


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

    monkeypatch.setattr(linux_wheels, "_container_images", fail)
    with linux_wheels.linux_image_cleanup("package"):
        engine["present"].add("pulled-image")

    assert engine["removed"] == []


def test_resolves_each_linux_build_image(monkeypatch):
    pytest.importorskip("cibuildwheel")
    for name in list(linux_wheels.os.environ):
        if name.startswith("CIBW_"):
            monkeypatch.delenv(name)
    package = REPO_ROOT / "sdk" / "storage" / "azure-storage-extensions"
    monkeypatch.chdir(package)

    images = linux_wheels._container_images(package)

    assert {engine for engine, _ in images} == {"docker"}
    image_names = sorted(image.split("@")[0].split(":")[0] for _, image in images)
    assert image_names == [
        "quay.io/pypa/manylinux_2_28_aarch64",
        "quay.io/pypa/manylinux_2_28_x86_64",
        "quay.io/pypa/musllinux_1_2_aarch64",
        "quay.io/pypa/musllinux_1_2_x86_64",
    ]
