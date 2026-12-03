# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------

"""Remove container images pulled by a Linux cibuildwheel run to reclaim agent disk space."""

from contextlib import ExitStack, contextmanager
from importlib import import_module
from importlib.util import find_spec
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import threading
import time
from typing import Dict, FrozenSet, Optional, Set, Tuple

from ci_tools.logging import logger
from ci_tools.variables import str_to_bool

CLEANUP_VARIABLE = "AZURESDK_REMOVE_CIBW_IMAGES"
# State is private to the persistent agent identity. Agents sharing a container daemon must use a
# common AZURESDK_CIBW_LOCK_PATH; abandoned-image recovery is limited to the configured state dir.
STATE_DIR = Path(
    os.environ.get("AZURESDK_CIBW_STATE_DIR", Path.home() / ".cache" / "azure-sdk-python" / "cibuildwheel")
)
LOCK_PATH = os.environ.get("AZURESDK_CIBW_LOCK_PATH", str(STATE_DIR / "lock"))
STATE_PATH = str(STATE_DIR / "images.json")
# Match the longest Generate Packages step timeout in build-package-artifacts.yml.
LOCK_TIMEOUT_SECONDS = 210 * 60
LOCK_POLL_SECONDS = 1
ENGINE_COMMAND_TIMEOUT_SECONDS = 60
ALLOWED_ENGINES = frozenset({"docker", "podman"})
IMAGE_REFERENCE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@+-]*\Z")
_LOCK_STATE = threading.local()


def _ensure_state_directory():
    directory = Path(STATE_PATH).parent
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if directory.is_symlink():
        raise PermissionError(f"Cibuildwheel state directory must not be a symlink: {directory}")
    if os.name == "posix":
        info = directory.stat()
        if info.st_uid != os.getuid():
            raise PermissionError(f"Cibuildwheel state directory is not owned by this user: {directory}")
        if stat.S_IMODE(info.st_mode) & 0o077:
            os.chmod(directory, 0o700)


@contextmanager
def _host_lock():
    """Serialize cibuildwheel runs that share a container engine and lock filesystem."""
    import fcntl  # pylint: disable=import-outside-toplevel

    if getattr(_LOCK_STATE, "held", False):
        raise RuntimeError("The cibuildwheel host lock cannot be acquired recursively")

    _ensure_state_directory()
    # Open without O_CREAT first so an existing lock file can be opened read-only.
    try:
        descriptor = os.open(LOCK_PATH, os.O_RDONLY)
    except FileNotFoundError:
        descriptor = os.open(LOCK_PATH, os.O_RDONLY | os.O_CREAT, 0o644)
    try:
        deadline = time.monotonic() + LOCK_TIMEOUT_SECONDS
        waiting = False
        while True:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                if waiting:
                    logger.info(f"Acquired cibuildwheel host lock: {LOCK_PATH}")
                break
            except BlockingIOError:
                if not waiting:
                    logger.info(f"Waiting for cibuildwheel host lock: {LOCK_PATH}")
                    waiting = True
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(f"Timed out waiting for cibuildwheel host lock: {LOCK_PATH}")
                time.sleep(min(LOCK_POLL_SECONDS, remaining))
        _LOCK_STATE.held = True
        yield
    finally:
        _LOCK_STATE.held = False
        os.close(descriptor)


def _container_images(package_dir):
    from cibuildwheel.options import CommandLineArguments, Options

    # cibuildwheel 3+ moved its platform modules; Python 3.10 hosts still resolve 2.x.
    module = "cibuildwheel.platforms.linux" if find_spec("cibuildwheel.platforms") else "cibuildwheel.linux"
    linux = import_module(module)
    arguments = CommandLineArguments.defaults()
    arguments.package_dir = Path(package_dir)
    options = Options(platform="linux", command_line_arguments=arguments, env=os.environ)
    configurations = linux.get_python_configurations(options.globals.build_selector, options.globals.architectures)
    return {
        (step.container_engine.name, step.container_image) for step in linux.get_build_steps(options, configurations)
    }


def cleanup_enabled():
    return sys.platform == "linux" and str_to_bool(os.environ.get(CLEANUP_VARIABLE, "false"))


def plan_image_retention(package_dirs: list) -> Optional[Dict[str, FrozenSet[Tuple[str, str]]]]:
    """Map each package to images that must survive its build for later packages."""
    retained = {}
    images_needed_later = set()
    for package_dir in reversed(package_dirs):
        try:
            images = _container_images(package_dir)
        except Exception as error:  # pylint: disable=broad-exception-caught
            logger.warning(f"Could not resolve container images for {package_dir}: {error}")
            return None
        retained[package_dir] = frozenset(images_needed_later)
        images_needed_later.update(images)
    return retained


def _is_valid_image(engine, image):
    return (
        isinstance(engine, str)
        and engine in ALLOWED_ENGINES
        and isinstance(image, str)
        and IMAGE_REFERENCE.fullmatch(image) is not None
    )


def _image_exists(engine, image):
    if not _is_valid_image(engine, image):
        raise ValueError(f"Unsupported container engine or image reference: {engine} {image}")
    result = subprocess.run(
        [engine, "image", "inspect", image],
        capture_output=True,
        text=True,
        check=False,
        timeout=ENGINE_COMMAND_TIMEOUT_SECONDS,
    )
    if result.returncode == 0:
        return True
    error = f"{result.stderr or ''}\n{result.stdout or ''}".lower()
    if any(message in error for message in ("no such image", "image not known", "image not found")):
        return False
    raise RuntimeError(
        f"Could not inspect container image {image}: {result.stderr or result.stdout or result.returncode}"
    )


def _process_start_time(pid):
    contents = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
    # The process name can contain spaces and parentheses.
    return contents[contents.rfind(")") + 2 :].split()[19]


def _process_owner():
    """Identify a build process across PID reuse and host restarts."""
    pid = os.getpid()
    boot_id = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
    return f"{boot_id}:{pid}:{_process_start_time(pid)}"


def _owner_is_alive(owner):
    try:
        boot_id, pid_text, start_time = owner.split(":", 2)
    except ValueError:
        return False
    if not pid_text.isdecimal():
        return False
    try:
        current_boot_id = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
    except OSError:
        return True
    if current_boot_id != boot_id:
        return False
    try:
        return _process_start_time(pid_text) == start_time
    except FileNotFoundError:
        return False
    except OSError:
        return True


def _read_manifest():
    try:
        data = json.loads(Path(STATE_PATH).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    error = f"Invalid cibuildwheel image manifest: {STATE_PATH}"
    if not isinstance(data, dict):
        raise ValueError(error)
    owners = {}
    for owner, images in data.items():
        if not isinstance(owner, str) or not isinstance(images, list):
            raise ValueError(error)
        owners[owner] = set()
        for image in images:
            if not isinstance(image, list) or len(image) != 2 or not _is_valid_image(*image):
                raise ValueError(error)
            owners[owner].add((image[0], image[1]))
    return owners


def _write_manifest(owners):
    manifest_path = Path(STATE_PATH)
    owners = {owner: images for owner, images in owners.items() if images}
    if not owners:
        manifest_path.unlink(missing_ok=True)
        return
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=manifest_path.parent, prefix=manifest_path.name, delete=False
    ) as temporary:
        temporary_path = Path(temporary.name)
        json.dump({owner: sorted(images) for owner, images in owners.items()}, temporary)
    try:
        os.replace(temporary_path, manifest_path)
    finally:
        temporary_path.unlink(missing_ok=True)


def _recover_abandoned_images(owners):
    remaining = {}
    for owner, images in owners.items():
        if _owner_is_alive(owner):
            remaining[owner] = images
            continue
        failed = images - _remove_images(images)
        if failed:
            logger.warning(f"Could not remove all abandoned cibuildwheel images for process {owner}")
            remaining[owner] = failed
    return remaining


@contextmanager
def _cleanup_pulled_images(package_dir, keep, pulled_images):
    if pulled_images is None:
        pulled_images = set()
    try:
        owner = _process_owner()
        owners = _recover_abandoned_images(_read_manifest())
        pulled_images.update(owners.get(owner, set()))
        owners[owner] = pulled_images
        _write_manifest(owners)

        missing_images = {image for image in _container_images(package_dir) if not _image_exists(*image)}
        pulled_images.update(missing_images)
        _write_manifest(owners)
    except Exception as error:  # pylint: disable=broad-exception-caught
        # Image cleanup is best effort; never remove images when inspection fails.
        logger.warning(f"Skipping container image cleanup for {package_dir}: {error}")
    else:
        build_succeeded = False
        try:
            yield
            build_succeeded = True
        finally:
            images_to_remove = pulled_images - keep if build_succeeded else pulled_images
            pulled_images.difference_update(_remove_images(images_to_remove))
            try:
                _write_manifest(owners)
            except OSError as error:
                logger.warning(f"Could not update cibuildwheel image manifest {STATE_PATH}: {error}")
        return
    yield


@contextmanager
def linux_image_cleanup(
    package_dir: str,
    keep: Optional[FrozenSet[Tuple[str, str]]] = frozenset(),
    pulled_images: Optional[Set[Tuple[str, str]]] = None,
):
    """Remove images that the wrapped cibuildwheel run pulled, keeping images already on the agent.

    Images in ``keep`` are retained for later packages. Images pulled by this job are removed
    after their final package use, or all at once if a package build fails.

    Builds using the same lock file serialize image inspection, wheel building, and removal.
    Without the lock, no images are removed.
    """
    cleanup = cleanup_enabled() and keep is not None
    pipeline_build = str_to_bool(os.environ.get("TF_BUILD", "false"))
    # Pipeline builds that don't clean up still take the lock so they never race a build that does.
    if sys.platform != "linux" or not (cleanup or pipeline_build):
        yield None
        return

    with ExitStack() as stack:
        try:
            stack.enter_context(_host_lock())
        except (OSError, RuntimeError) as error:
            if pipeline_build:
                raise RuntimeError(
                    f"Cannot safely build {package_dir}; cibuildwheel host lock unavailable: {error}"
                ) from error
            logger.warning(f"Skipping container image cleanup for {package_dir}; host lock unavailable: {error}")
            cleanup = False

        temp_directory = stack.enter_context(
            tempfile.TemporaryDirectory(prefix="azsdk-cibw-", dir=os.environ.get("TMPDIR") or None)
        )
        if cleanup and keep is not None:
            stack.enter_context(_cleanup_pulled_images(package_dir, keep, pulled_images))
        yield temp_directory


def _remove_images(pulled):
    removed = set()
    for engine, image in sorted(pulled):
        try:
            if not _image_exists(engine, image):
                removed.add((engine, image))
                continue
            # Without --force, the engine refuses to remove an image that any container still uses.
            result = subprocess.run(
                [engine, "image", "rm", image],
                capture_output=True,
                text=True,
                check=False,
                timeout=ENGINE_COMMAND_TIMEOUT_SECONDS,
            )
        except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
            logger.warning(f"Failed to remove container image {image}: {error}")
            continue
        if result.returncode:
            logger.warning(f"Failed to remove container image {image}: {result.stderr.strip()}")
        else:
            logger.info(f"Removed container image {image}")
            removed.add((engine, image))
    return removed
