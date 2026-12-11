# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------
"""Helpers that keep local paths referenced from a spec (YAML) file inside the spec root directory.

The spec root directory is the nearest ancestor directory of the top-level spec file that contains a ``.git`` entry
(i.e. the root of the git repository containing the spec file), or the directory of the spec file if it is not inside
a git repository. A single spec root is used for the whole load, including nested component files.

Symbolic links found when walking, hashing, copying or uploading local folders must resolve inside the folder being
uploaded or copied, or inside the spec root captured on the entity (and propagated to code assets generated for it).
This also applies to entities constructed in Python, which have no spec root.
"""
# cspell:ignore abfs fspath

import os
import re
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any, Iterator, Optional, Sequence, Tuple, Union
from urllib.parse import urlparse

from azure.ai.ml.exceptions import ErrorCategory, ErrorTarget, ValidationErrorType, ValidationException

ALLOW_EXTERNAL_ARTIFACT_PATHS_ENV_VAR = "AZUREML_ALLOW_EXTERNAL_ARTIFACT_PATHS"

# Spec root of the top-level spec file currently being loaded. ``None`` means no spec file is being loaded (e.g.
# entities constructed directly in Python), in which case paths assigned to entities aren't checked. Symbolic links
# found when walking or copying local folders are checked for all entities, see validate_symlink_in_upload_root.
_SPEC_ROOT: ContextVar[Optional[Path]] = ContextVar("_azureml_spec_root", default=None)

# Spec root of the entity whose local files are currently being walked, hashed, copied or uploaded. Symbolic links
# found while doing so may resolve inside it in addition to the upload root. Kept separate from _SPEC_ROOT, which
# also enables validation of paths assigned to entities (e.g. temporary folders assigned to generated code assets).
_UPLOAD_SPEC_ROOT: ContextVar[Optional[Path]] = ContextVar("_azureml_upload_spec_root", default=None)

_FILE_PREFIX = "file:"
# URL schemes (with a network location) that the SDK passes through as remote references instead of reading locally.
_REMOTE_URL_SCHEMES = frozenset(
    ["http", "https", "wasb", "wasbs", "abfs", "abfss", "adl", "azureml", "git+http", "git+https"]
)


class LocalPathContainmentError(ValidationException):
    """Raised when a local path escapes the directory it is required to stay within."""

    def __init__(self, message: str, no_personal_data_message: str) -> None:
        super().__init__(
            message=message,
            no_personal_data_message=no_personal_data_message,
            target=ErrorTarget.ARTIFACT,
            error_category=ErrorCategory.USER_ERROR,
            error_type=ValidationErrorType.INVALID_VALUE,
        )


def is_external_path_allowed() -> bool:
    """Whether the user explicitly opted in to local paths outside the spec root / upload root.

    :return: True if the opt-in environment variable is set to a truthy value.
    :rtype: bool
    """
    return os.environ.get(ALLOW_EXTERNAL_ARTIFACT_PATHS_ENV_VAR, "").strip().lower() in ("1", "true", "yes")


def _resolve(path: Path) -> Path:
    try:
        return path.resolve()
    except (OSError, RuntimeError):
        return Path(os.path.abspath(path))


def _is_within(path: Path, root: Path) -> bool:
    try:
        norm_root = os.path.normcase(str(root))
        return os.path.commonpath([norm_root, os.path.normcase(str(path))]) == norm_root
    except ValueError:
        # different drives on Windows
        return False


def find_spec_root(spec_dir: Union[str, os.PathLike]) -> Path:
    """Get the spec root for a spec file in ``spec_dir``.

    :param spec_dir: The directory of the top-level spec file.
    :type spec_dir: Union[str, os.PathLike]
    :return: The nearest ancestor of ``spec_dir`` (inclusive) containing a ``.git`` entry, or ``spec_dir`` itself.
    :rtype: Path
    """
    resolved = _resolve(Path(spec_dir))
    for candidate in (resolved, *resolved.parents):
        if os.path.lexists(candidate / ".git"):
            return candidate
    return resolved


def get_spec_root() -> Optional[Path]:
    """Get the spec root of the spec file currently being loaded.

    :return: The spec root, or None if no spec file is being loaded or external paths are allowed.
    :rtype: Optional[Path]
    """
    if is_external_path_allowed():
        return None
    return _SPEC_ROOT.get()


def get_captured_spec_root() -> Optional[Path]:
    """Get the spec root of the spec file currently being loaded, to be captured on loaded entities.

    Unlike :func:`get_spec_root`, the spec root is returned even if external paths are allowed, so an entity loaded
    while the opt-in is set keeps its provenance. All checks against a captured spec root are skipped while the opt-in
    is set.

    :return: The spec root, or None if no spec file is being loaded.
    :rtype: Optional[Path]
    """
    return _SPEC_ROOT.get()


@contextmanager
def upload_spec_root(root: Optional[Union[str, os.PathLike]]) -> Iterator[None]:
    """Mark the spec root of the entity whose local files are walked, hashed, copied or uploaded in this context.

    Symbolic links found while doing so may then resolve inside ``root`` in addition to the folder being uploaded or
    copied. ``None`` (e.g. for entities constructed in Python) only allows the folder being uploaded or copied.

    :param root: The spec root captured on the entity, see :func:`get_captured_spec_root`.
    :type root: Optional[Union[str, os.PathLike]]
    :return: A context manager.
    :rtype: Iterator[None]
    """
    token = _UPLOAD_SPEC_ROOT.set(Path(root) if root is not None else None)
    try:
        yield
    finally:
        _UPLOAD_SPEC_ROOT.reset(token)


def propagate_spec_root(entity: Any, spec_root: Optional[Union[str, os.PathLike]]) -> Any:
    """Record ``spec_root`` on an entity generated for another entity (e.g. a code asset for a component's code).

    :param entity: The generated entity.
    :type entity: Any
    :param spec_root: The spec root captured on the owning entity, if any.
    :type spec_root: Optional[Union[str, os.PathLike]]
    :return: ``entity``
    :rtype: Any
    """
    if entity is not None and spec_root is not None:
        entity._spec_root = Path(spec_root)  # pylint: disable=protected-access
    return entity


@contextmanager
def spec_file_root(spec_dir: Union[str, os.PathLike]) -> Iterator[None]:
    """Mark that a spec file in ``spec_dir`` is being loaded.

    Nested loads (e.g. a component file referenced from a pipeline job) keep the spec root of the outermost spec file.

    :param spec_dir: The directory of the spec file being loaded.
    :type spec_dir: Union[str, os.PathLike]
    :return: A context manager.
    :rtype: Iterator[None]
    """
    if _SPEC_ROOT.get() is not None:
        yield
        return
    token = _SPEC_ROOT.set(find_spec_root(spec_dir))
    try:
        yield
    finally:
        _SPEC_ROOT.reset(token)


def is_remote_reference(value: str) -> bool:
    """Whether ``value`` is a reference that the SDK resolves remotely rather than reading from the local disk.

    :param value: The value to check.
    :type value: str
    :return: True for AzureML ARM ids, mlflow ``runs:`` URIs and remote storage URLs. Other values, including
        ``azureml:<name>`` references, are not exempted, as they can't escape the spec root without ``..`` segments.
    :rtype: bool
    """
    from azure.ai.ml._utils._arm_id_utils import is_ARM_id_for_resource
    from azure.ai.ml._utils.utils import is_mlflow_uri

    if is_mlflow_uri(value):
        return True
    try:
        parsed = urlparse(value)
    except ValueError:
        return False
    if parsed.scheme.lower() in _REMOTE_URL_SCHEMES and parsed.netloc:
        return True
    # ARM ids look like absolute paths, so only skip them if they can't traverse to another local path
    return is_ARM_id_for_resource(value) and ".." not in re.split(r"[\\/]", value)


def _raise_outside_root(field_name: str, resolved: Path, root: Path) -> None:
    raise LocalPathContainmentError(
        message=(
            f"Local path for '{field_name}' resolves to '{resolved.as_posix()}', which is outside of the spec root "
            f"directory '{root.as_posix()}'. Local paths referenced from a spec file must stay within the git "
            f"repository containing the spec file, or within the spec file directory if it is not in a git "
            f"repository. To allow external paths, set the environment variable "
            f"{ALLOW_EXTERNAL_ARTIFACT_PATHS_ENV_VAR}=true."
        ),
        no_personal_data_message=(
            f"Local path for '{field_name}' resolves outside of the spec root directory. Set "
            f"{ALLOW_EXTERNAL_ARTIFACT_PATHS_ENV_VAR}=true to allow external paths."
        ),
    )


def _check_in_root(value: str, base_path: Optional[Union[str, os.PathLike]], root: Path, field_name: str) -> None:
    path = Path(value)
    if not path.is_absolute():
        if base_path is None:
            # the base path that will be used for the relative path is unknown here, so it is checked later against
            # the root captured on the entity (see validate_resolved_path_in_spec_root)
            return
        path = Path(base_path, path)
    resolved = _resolve(path)
    if not _is_within(resolved, root):
        _raise_outside_root(field_name, resolved, root)


SPEC_ROOT_DESCRIPTION = "spec root directory"


def validate_resolved_path_in_roots(
    path: Union[str, os.PathLike],
    allowed_roots: Sequence[Tuple[str, Optional[Union[str, os.PathLike]]]],
    field_name: str,
) -> None:
    """Ensure a local path that is about to be read or uploaded resolves inside at least one of the allowed roots.

    Roots that are None are ignored rather than treated as allowing everything. No-op when all roots are None (e.g.
    the entity wasn't loaded from a spec file) or the opt-in environment variable is set.

    :param path: The local path, relative paths are resolved against the current working directory.
    :type path: Union[str, os.PathLike]
    :param allowed_roots: Pairs of (description used in the error message, root directory).
    :type allowed_roots: Sequence[Tuple[str, Optional[Union[str, os.PathLike]]]]
    :param field_name: The name of the field, used in the error message.
    :type field_name: str
    :raises LocalPathContainmentError: If the resolved path is outside of all allowed roots.
    """
    if is_external_path_allowed():
        return
    roots = [(description, _resolve(Path(root))) for description, root in allowed_roots if root is not None]
    if not roots:
        return
    resolved = _resolve(Path(path))
    if any(_is_within(resolved, root) for _, root in roots):
        return
    if len(roots) == 1 and roots[0][0] == SPEC_ROOT_DESCRIPTION:
        _raise_outside_root(field_name, resolved, roots[0][1])
    allowed = ", ".join(f"the {description} '{root.as_posix()}'" for description, root in roots)
    raise LocalPathContainmentError(
        message=(
            f"Local path for '{field_name}' resolves to '{resolved.as_posix()}', which is not within any of the "
            f"allowed directories: {allowed}. To allow external paths, set the environment variable "
            f"{ALLOW_EXTERNAL_ARTIFACT_PATHS_ENV_VAR}=true."
        ),
        no_personal_data_message=(
            f"Local path for '{field_name}' resolves outside of the allowed directories. Set "
            f"{ALLOW_EXTERNAL_ARTIFACT_PATHS_ENV_VAR}=true to allow external paths."
        ),
    )


def validate_resolved_path_in_spec_root(
    path: Union[str, os.PathLike], spec_root: Optional[Union[str, os.PathLike]], field_name: str
) -> None:
    """Ensure a local path that is about to be read or uploaded resolves inside the spec root captured on an entity.

    No-op when ``spec_root`` is None (the entity wasn't loaded from a spec file) or the opt-in environment variable
    is set.

    :param path: The local path, relative paths are resolved against the current working directory.
    :type path: Union[str, os.PathLike]
    :param spec_root: The spec root captured when the entity was loaded, see :func:`get_spec_root`.
    :type spec_root: Optional[Union[str, os.PathLike]]
    :param field_name: The name of the field, used in the error message.
    :type field_name: str
    :raises LocalPathContainmentError: If the resolved path is outside of ``spec_root``.
    """
    validate_resolved_path_in_roots(path, [(SPEC_ROOT_DESCRIPTION, spec_root)], field_name)


def validate_local_path_in_spec_dir(
    value: Any,
    base_path: Optional[Union[str, os.PathLike]],
    field_name: str,
    *,
    allow_remote: bool = True,
) -> None:
    """Ensure a local path referenced from a spec file resolves inside the spec root directory.

    No-op when no spec file is being loaded, when the opt-in environment variable is set, or when ``value`` is not a
    string path (e.g. inline dicts).

    :param value: The path value from the spec.
    :type value: Any
    :param base_path: The base path that relative ``value`` is resolved against.
    :type base_path: Optional[Union[str, os.PathLike]]
    :param field_name: The name of the field, used in the error message.
    :type field_name: str
    :keyword allow_remote: Whether remote references (see :func:`is_remote_reference`) are skipped. Set to False for
        fields that are always read from the local disk.
    :paramtype allow_remote: bool
    :raises LocalPathContainmentError: If the resolved path is outside of the spec root directory.
    """
    root = get_spec_root()
    if root is None or not value or not isinstance(value, (str, os.PathLike)):
        return
    value_str = os.fspath(value)
    if not isinstance(value_str, str):
        return
    if allow_remote and is_remote_reference(value_str):
        return
    _check_in_root(value_str, base_path, root, field_name)
    if value_str.lower().startswith(_FILE_PREFIX):
        # consumers may or may not strip the "file:" prefix, so check both forms
        _check_in_root(value_str[len(_FILE_PREFIX) :], base_path, root, field_name)


def validate_additional_include_in_spec_dir(
    value: Any, base_path: Optional[Union[str, os.PathLike]], field_name: str = "additional_includes"
) -> None:
    """Ensure a local additional include resolves inside the spec root directory.

    For a missing ``<name>.zip`` include, the ``<name>`` folder that will be compressed instead is checked too.

    :param value: The additional include config.
    :type value: Any
    :param base_path: The base path that relative ``value`` is resolved against.
    :type base_path: Optional[Union[str, os.PathLike]]
    :param field_name: The name of the field, used in the error message.
    :type field_name: str
    :raises LocalPathContainmentError: If the include (or the folder to compress) is outside of the spec root.
    """
    if get_spec_root() is None or not isinstance(value, str) or not value:
        return
    validate_local_path_in_spec_dir(value, base_path, field_name, allow_remote=False)
    path = Path(value)
    if not path.is_absolute() and base_path is not None:
        path = Path(base_path, path)
    resolved = _resolve(path)
    if resolved.suffix == ".zip" and not resolved.exists():
        stem_path = resolved.parent / resolved.stem
        if stem_path.is_dir():
            validate_local_path_in_spec_dir(str(stem_path), base_path, field_name, allow_remote=False)


def is_uploadable_local_job_input_path(path: Any) -> bool:
    """Whether a job input path is treated as a local path to upload when the job is submitted.

    Mirrors how job input paths are resolved on submission: ARM ids, remote URLs and data binding expressions are
    passed through, relative paths containing ``:`` or ``@`` are treated as asset references.

    :param path: The job input path.
    :type path: Any
    :return: True if the path is a local path that will be uploaded.
    :rtype: bool
    """
    from azure.ai.ml._utils._arm_id_utils import is_ARM_id_for_resource
    from azure.ai.ml._utils.utils import is_data_binding_expression, is_url

    if not path or not isinstance(path, (str, os.PathLike)):
        return False
    path_str = os.fspath(path)
    if not isinstance(path_str, str):
        return False
    if is_ARM_id_for_resource(path_str) or is_url(path_str) or is_data_binding_expression(path_str):
        return False
    if os.path.isabs(path_str):
        return True
    return ":" not in path_str and "@" not in path_str


def validate_job_input_path_in_spec_dir(
    path: Any, base_path: Optional[Union[str, os.PathLike]], field_name: str = "inputs"
) -> None:
    """Ensure a local job input path from a spec file resolves inside the spec root directory.

    :param path: The job input path.
    :type path: Any
    :param base_path: The base path that relative ``path`` is resolved against.
    :type base_path: Optional[Union[str, os.PathLike]]
    :param field_name: The name of the field, used in the error message.
    :type field_name: str
    :raises LocalPathContainmentError: If the resolved path is outside of the spec root directory.
    """
    if get_spec_root() is None or not isinstance(path, (str, os.PathLike)):
        return
    path_str = os.fspath(path)
    if isinstance(path_str, str) and path_str.lower().startswith(_FILE_PREFIX):
        validate_local_path_in_spec_dir(path_str, base_path, field_name, allow_remote=False)
    elif is_uploadable_local_job_input_path(path_str):
        validate_local_path_in_spec_dir(path_str, base_path, field_name, allow_remote=False)


def validate_symlink_in_upload_root(
    path: Union[str, os.PathLike], root: Union[str, os.PathLike], *, allow_spec_root: bool = True
) -> None:
    """Ensure that ``path`` (possibly reached through symlinks) resolves inside the upload ``root``, or inside the
    spec root of the entity being uploaded (see :func:`upload_spec_root`).

    The check applies to all entities, including those constructed in Python, for which only ``root`` is allowed.

    :param path: The unresolved path found while walking the upload root. It is only resolved for the check, so the
        error message names the path inside the upload root.
    :type path: Union[str, os.PathLike]
    :param root: The resolved upload root.
    :type root: Union[str, os.PathLike]
    :keyword allow_spec_root: Whether the spec root of the entity being uploaded is allowed too. Set to False for
        content that doesn't come from the spec's repository, e.g. downloaded artifacts.
    :paramtype allow_spec_root: bool
    :raises LocalPathContainmentError: If the resolved path is outside of all allowed directories and no opt-in is set.
    """
    if is_external_path_allowed():
        return
    resolved = _resolve(Path(path))
    roots = [Path(root)]
    spec_root = _UPLOAD_SPEC_ROOT.get() if allow_spec_root else None
    if spec_root is not None:
        roots.append(_resolve(spec_root))
    if any(_is_within(resolved, allowed_root) for allowed_root in roots):
        return
    allowed = f"upload directory '{Path(root).as_posix()}'"
    if spec_root is not None:
        allowed += f" and {SPEC_ROOT_DESCRIPTION} '{roots[1].as_posix()}'"
    raise LocalPathContainmentError(
        message=(
            f"'{Path(path).as_posix()}' is, or is reached through, a symbolic link that resolves to "
            f"'{resolved.as_posix()}', outside of {allowed}. Remove the link or set the environment variable "
            f"{ALLOW_EXTERNAL_ARTIFACT_PATHS_ENV_VAR}=true to allow it."
        ),
        no_personal_data_message=(
            "A symbolic link in the upload directory resolves outside of the allowed directories. Set "
            f"{ALLOW_EXTERNAL_ARTIFACT_PATHS_ENV_VAR}=true to allow it."
        ),
    )
