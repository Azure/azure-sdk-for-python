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
import shlex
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
CONTAINER_ID = re.compile(r"[a-fA-F0-9]{12,64}\Z")
CONTAINER_OWNER_LABEL = "com.azure-sdk.python.cibuildwheel.owner"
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


def _linux_build_steps(package_dir):
    from cibuildwheel.options import CommandLineArguments, Options

    # cibuildwheel 3+ moved its platform modules; Python 3.10 hosts still resolve 2.x.
    module = "cibuildwheel.platforms.linux" if find_spec("cibuildwheel.platforms") else "cibuildwheel.linux"
    linux = import_module(module)
    arguments = CommandLineArguments.defaults()
    arguments.package_dir = Path(package_dir)
    options = Options(platform="linux", command_line_arguments=arguments, env=os.environ)
    configurations = linux.get_python_configurations(options.globals.build_selector, options.globals.architectures)
    return list(linux.get_build_steps(options, configurations))


def _container_images(package_dir):
    return {(step.container_engine.name, step.container_image) for step in _linux_build_steps(package_dir)}


def cleanup_enabled():
    return sys.platform == "linux" and str_to_bool(os.environ.get(CLEANUP_VARIABLE, "false"))


def plan_image_retention(
    package_dirs: list,
) -> Optional[Dict[str, Optional[FrozenSet[Tuple[str, str]]]]]:
    """Map each package to images that must survive its build for later packages."""
    retained = {}
    images_needed_later = set()
    for package_dir in reversed(package_dirs):
        try:
            build_steps = _linux_build_steps(package_dir)
        except Exception as error:  # pylint: disable=broad-exception-caught
            logger.warning(f"Could not resolve container images for {package_dir}: {error}")
            return None
        engines = {step.container_engine for step in build_steps}
        if len(engines) > 1:
            logger.warning(
                f"Skipping container image cleanup for {package_dir}; cibuildwheel has per-target "
                "container-engine options that cleanup cannot safely override"
            )
            retained[package_dir] = None
            images_needed_later.update((step.container_engine.name, step.container_image) for step in build_steps)
            continue
        images = {(step.container_engine.name, step.container_image) for step in build_steps}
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


def container_engine_config_with_owner(owner=None, package_dir=None) -> Optional[str]:
    """Return cibuildwheel's Linux engine config with a label identifying this build's containers."""
    from cibuildwheel.oci_container import OCIContainerEngineConfig

    if owner is None:
        owner = _process_owner()
    if package_dir is None:
        config = os.environ.get("CIBW_CONTAINER_ENGINE_LINUX", os.environ.get("CIBW_CONTAINER_ENGINE", "docker"))
        engine = OCIContainerEngineConfig.from_config_string(config)
    else:
        build_steps = _linux_build_steps(package_dir)
        if not build_steps:
            return None
        engine = build_steps[0].container_engine
        if any(step.container_engine != engine for step in build_steps[1:]):
            return None
    create_args = (*engine.create_args, f"--label={CONTAINER_OWNER_LABEL}={owner}")
    result = f"{engine.name}; create_args: {shlex.join(create_args)}"
    if engine.disable_host_mount:
        result += "; disable_host_mount: true"
    return result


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
    for owner, state in data.items():
        if not isinstance(owner, str):
            raise ValueError(error)
        # Accept the previous list-only format so an agent can recover cache state
        # written by an older version of the build tools.
        if isinstance(state, list):
            state = {"images": state, "engines": []}
        if (
            not isinstance(state, dict)
            or set(state) != {"engines", "images"}
            or not isinstance(state["engines"], list)
            or not isinstance(state["images"], list)
        ):
            raise ValueError(error)
        engines = set(state["engines"])
        if any(engine not in ALLOWED_ENGINES for engine in engines):
            raise ValueError(error)
        images = set()
        for image in state["images"]:
            if not isinstance(image, list) or len(image) != 2 or not _is_valid_image(*image):
                raise ValueError(error)
            images.add((image[0], image[1]))
            engines.add(image[0])
        owners[owner] = {"engines": engines, "images": images}
    return owners


def _write_manifest(owners):
    manifest_path = Path(STATE_PATH)
    owners = {owner: state for owner, state in owners.items() if state["engines"] or state["images"]}
    if not owners:
        manifest_path.unlink(missing_ok=True)
        return
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=manifest_path.parent, prefix=manifest_path.name, delete=False
    ) as temporary:
        temporary_path = Path(temporary.name)
        json.dump(
            {
                owner: {"engines": sorted(state["engines"]), "images": sorted(state["images"])}
                for owner, state in owners.items()
            },
            temporary,
        )
    try:
        os.replace(temporary_path, manifest_path)
    finally:
        temporary_path.unlink(missing_ok=True)


def _recover_abandoned_images(owners):
    remaining = {}
    for owner, state in owners.items():
        if _owner_is_alive(owner):
            remaining[owner] = state
            continue
        failed_engines, failed_images = _remove_owner_resources(owner, state["engines"], state["images"])
        if failed_engines or failed_images:
            logger.warning(f"Could not remove all abandoned cibuildwheel images for process {owner}")
            remaining[owner] = {"engines": failed_engines, "images": failed_images}
    return remaining


def _remove_owner_containers(engine, owner):
    """Remove only containers labeled as belonging to an abandoned build."""
    filter_value = f"label={CONTAINER_OWNER_LABEL}={owner}"
    try:
        result = subprocess.run(
            [engine, "container", "ls", "--all", "--quiet", "--filter", filter_value],
            capture_output=True,
            text=True,
            check=False,
            timeout=ENGINE_COMMAND_TIMEOUT_SECONDS,
        )
        if result.returncode:
            logger.warning(f"Could not list abandoned cibuildwheel containers for {owner}: {result.stderr.strip()}")
            return False
        container_ids = result.stdout.split()
        if not container_ids:
            return True
        if any(not CONTAINER_ID.fullmatch(container_id) for container_id in container_ids):
            logger.warning(f"Container engine returned an invalid container ID while recovering build {owner}")
            return False
        result = subprocess.run(
            [engine, "container", "rm", "--force", *container_ids],
            capture_output=True,
            text=True,
            check=False,
            timeout=ENGINE_COMMAND_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        logger.warning(f"Could not remove abandoned cibuildwheel containers for {owner}: {error}")
        return False
    if result.returncode:
        logger.warning(f"Could not remove abandoned cibuildwheel containers for {owner}: {result.stderr.strip()}")
        return False
    logger.info(f"Removed {len(container_ids)} abandoned cibuildwheel container(s) for {owner}")
    return True


def _remove_owner_resources(owner, engines, images):
    failed_engines = set()
    failed_images = set()
    for engine in sorted(engines | {image_engine for image_engine, _ in images}):
        engine_images = {(engine, image) for image_engine, image in images if image_engine == engine}
        if _remove_owner_containers(engine, owner):
            remaining_images = engine_images - _remove_images(engine_images)
            failed_images.update(remaining_images)
            if remaining_images:
                failed_engines.add(engine)
        else:
            failed_engines.add(engine)
            failed_images.update(engine_images)
    return failed_engines, failed_images


def cleanup_build_images(pulled_images):
    """Remove job-pulled images after all package builds finish or any package build fails."""
    try:
        with _host_lock():
            owner = _process_owner()
            owners = _recover_abandoned_images(_read_manifest())
            state = owners.get(owner, {"engines": set(), "images": set()})
            state["images"].update(pulled_images)
            failed_engines, failed_images = _remove_owner_resources(owner, state["engines"], state["images"])
            if failed_engines or failed_images:
                owners[owner] = {"engines": failed_engines, "images": failed_images}
            else:
                owners.pop(owner, None)
            _write_manifest(owners)
            pulled_images.difference_update(state["images"] - failed_images)
    except Exception as error:  # pylint: disable=broad-exception-caught
        logger.warning(f"Could not clean up container images after the package build loop: {error}")


@contextmanager
def _cleanup_pulled_images(package_dir, keep, pulled_images):
    if pulled_images is None:
        pulled_images = set()
    try:
        owner = _process_owner()
        owners = _recover_abandoned_images(_read_manifest())
        state = owners.setdefault(owner, {"engines": set(), "images": set()})
        pulled_images.update(state["images"])
        build_steps = _linux_build_steps(package_dir)
        state["engines"].update(step.container_engine.name for step in build_steps)
        state["images"] = pulled_images
        _write_manifest(owners)

        missing_images = {
            (step.container_engine.name, step.container_image)
            for step in build_steps
            if not _image_exists(step.container_engine.name, step.container_image)
        }
        pulled_images.update(missing_images)
        state["images"] = pulled_images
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
            if build_succeeded:
                images_to_remove = pulled_images - keep
                pulled_images.difference_update(_remove_images(images_to_remove))
                state["images"] = pulled_images
                if not state["images"]:
                    owners.pop(owner, None)
            else:
                failed_engines, failed_images = _remove_owner_resources(owner, state["engines"], pulled_images)
                pulled_images.intersection_update(failed_images)
                state["engines"] = failed_engines
                state["images"] = pulled_images
            if not build_succeeded and not state["engines"] and not state["images"]:
                owners.pop(owner, None)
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
