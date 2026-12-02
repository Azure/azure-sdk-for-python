# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------

"""Remove container images pulled by a Linux cibuildwheel run to reclaim agent disk space."""

from contextlib import ExitStack, contextmanager
from importlib import import_module
from importlib.util import find_spec
import os
from pathlib import Path
import subprocess
import sys
from typing import Dict, FrozenSet, Optional, Tuple

from ci_tools.logging import logger
from ci_tools.variables import str_to_bool

CLEANUP_VARIABLE = "AZURESDK_REMOVE_CIBW_IMAGES"
# Host-wide, not TMPDIR: every agent sharing a Docker daemon must contend for the same lock.
LOCK_PATH = "/tmp/azsdk-cibuildwheel-images.lock"


@contextmanager
def _host_lock():
    """Serialize pipeline cibuildwheel runs that share this host's container engine."""
    import fcntl  # pylint: disable=import-outside-toplevel

    # flock works on a read-only descriptor, so a lock file created by another user is still usable.
    # Open without O_CREAT first: fs.protected_regular rejects O_CREAT on other users' files in /tmp.
    try:
        descriptor = os.open(LOCK_PATH, os.O_RDONLY)
    except FileNotFoundError:
        descriptor = os.open(LOCK_PATH, os.O_RDONLY | os.O_CREAT, 0o644)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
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


def plan_image_retention(
    package_dirs: list,
) -> Optional[Dict[str, FrozenSet[Tuple[str, str]]]]:
    """Map each package to images that must survive its build because a later package reuses them.

    The last package keeps its own images: removing them only costs time when the agent is discarded.
    """
    retained = {}
    later = None
    for package_dir in reversed(package_dirs):
        try:
            images = _container_images(package_dir)
        except Exception as error:  # pylint: disable=broad-exception-caught
            logger.warning(f"Could not resolve container images for {package_dir}: {error}")
            return None
        retained[package_dir] = frozenset(images if later is None else later)
        later = (later or set()) | images
    return retained


def _image_exists(engine, image):
    return subprocess.run([engine, "image", "inspect", image], capture_output=True, check=False).returncode == 0


@contextmanager
def linux_image_cleanup(package_dir: str, keep: Optional[FrozenSet[Tuple[str, str]]] = frozenset()):
    """Remove images that the wrapped cibuildwheel run pulled, keeping images already on the agent.

    Images in ``keep`` are never removed, so later packages in the same build don't pull them again.

    Pipeline builds hold a host-wide lock from the pre-build image check through removal, so a
    concurrent build on a shared container engine cannot pull an image this run then deletes.
    Without the lock, no images are removed.
    """
    cleanup = cleanup_enabled() and keep is not None
    # Pipeline builds that don't clean up still take the lock so they never race a build that does.
    if sys.platform != "linux" or not (cleanup or str_to_bool(os.environ.get("TF_BUILD", "false"))):
        yield
        return

    with ExitStack() as stack:
        try:
            stack.enter_context(_host_lock())
        except OSError as error:
            logger.warning(f"Skipping container image cleanup for {package_dir}; host lock unavailable: {error}")
            cleanup = False

        pulled = set()
        if cleanup:
            try:
                images = _container_images(package_dir)
                pulled = {image for image in images - set(keep or ()) if not _image_exists(*image)}
            except Exception as error:  # pylint: disable=broad-exception-caught
                # Cleanup is best effort and must never block the build.
                logger.warning(f"Skipping container image cleanup for {package_dir}: {error}")

        try:
            yield
        finally:
            _remove_images(pulled)


def _remove_images(pulled):
    for engine, image in sorted(pulled):
        if not _image_exists(engine, image):
            continue
        # Without --force, the engine refuses to remove an image that any container still uses.
        result = subprocess.run([engine, "image", "rm", image], capture_output=True, text=True, check=False)
        if result.returncode:
            logger.warning(f"Failed to remove container image {image}: {result.stderr.strip()}")
        else:
            logger.info(f"Removed container image {image}")
