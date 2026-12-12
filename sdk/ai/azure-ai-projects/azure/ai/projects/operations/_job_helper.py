# pylint: disable=protected-access
# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
import hashlib
import json
import math
import os
import re
import urllib.error
import urllib.request
import warnings
from fnmatch import fnmatch
from pathlib import Path
from typing import (
    Any,
    Callable,
    Dict,
    Iterable,
    Iterator,
    List,
    Mapping,
    Optional,
    Set,
    TextIO,
    Tuple,
    Union,
)
from os import PathLike
from urllib.parse import urlparse

from azure.storage.blob import BlobClient

from ..models._enums import AssetTypes
from ..models._models import Output as _Output
from ..models._patch_jobs import CommandJob, ValidationResult

_TERMINAL_JOB_STATUSES = frozenset({"completed", "failed", "canceled", "notresponding", "paused", "unknown"})

_IN_PROGRESS_JOB_STATUSES = frozenset(
    {
        "notstarted",
        "queued",
        "preparing",
        "provisioning",
        "starting",
        "running",
        "cancelrequested",
    }
)

_FINALIZING_JOB_STATUS = "finalizing"

_FAILED_JOB_STATUS = "failed"

_FINALIZING_RUN_MARKER = "The activity completed successfully. Finalizing run..."

_DEFAULT_GET_CONTENT_TIMEOUT = (5, 120)

_POLLING_INTERVAL_MIN = int(os.environ.get("AZUREML_RUN_POLLING_INTERVAL_MIN", 2))

_POLLING_INTERVAL_MAX = int(os.environ.get("AZUREML_RUN_POLLING_INTERVAL_MAX", 60))

_COMMON_RUNTIME_STREAM_LOG_PATTERN = re.compile(r"user_logs/std_log[\D]*[0]*(?:_ps)?\.txt")

_COMMAND_JOB_LOG_PATTERN = re.compile(r"azureml-logs/[\d]{2}.+\.txt")

_MAX_CONCURRENCY = 16
# Use the machine's CPU count for parallel file uploads (works on Windows, macOS, and Linux).
# Falls back to 1 (sequential) if os.cpu_count() returns None (undetermined). Capped at 16
# because each worker uses _MAX_CONCURRENCY parallel connections, so 16 workers × 16 connections
# = 256 max concurrent connections - preventing Azure Storage throttling and excessive memory usage.
_MAX_WORKER = min(os.cpu_count() or 1, 16)

_NAMED_OUTPUTS_DIR = "named-outputs"
# Pipeline component code is versioned by content under one name, so identical code keeps one URI.
_PIPELINE_COMPONENT_CODE_ASSET = "pipeline-component-code"

_ARTIFACTS_DIR = "artifacts"

# Special output name that refers to the job's default artifact store.
_DEFAULT_ARTIFACT_STORE_OUTPUT_NAME = "default"

_TMP_SUFFIX = ".tmp"

_GIT_PATH_PREFIXES: Tuple[str, ...] = ("git://", "git+")

# JobResourceConfiguration fields the service infers from the target compute and
# ignores on submission. Mirrors the @visibility(Lifecycle.Read) fields in the spec.
_READ_ONLY_RESOURCE_FIELDS: Tuple[str, ...] = ("instance_type", "shm_size", "docker_args", "properties")


def _resolve_symlink(path: Path) -> Path:
    """Follow symlink chains until the real target is reached.

    :param path: The path to resolve.
    :type path: ~pathlib.Path
    :returns: The resolved path.
    :rtype: ~pathlib.Path
    """
    while path.is_symlink():
        link_path = path.resolve()
        if not link_path.is_absolute():
            link_path = path.parent.joinpath(link_path).resolve()
        path = link_path
    return path


def _load_gitignore_patterns(directory: Path) -> List[str]:
    """Load patterns from a .gitignore file in the given directory.

    :param directory: The directory containing the .gitignore file.
    :type directory: ~pathlib.Path
    :returns: A list of gitignore patterns.
    :rtype: list[str]
    """
    gitignore_file = ".gitignore"
    gitignore = directory / gitignore_file
    if not gitignore.is_file():
        return []
    patterns = []
    with open(gitignore, "r", encoding="utf-8") as f:
        for line in f:
            line = line.rstrip()
            if line and not line.startswith("#"):
                patterns.append(line)
    return patterns


def _is_excluded(rel_path: str, patterns: List[str]) -> bool:
    """Check if a relative path matches any gitignore-style pattern.

    :param rel_path: The relative path to check.
    :type rel_path: str
    :param patterns: The list of gitignore patterns.
    :type patterns: list[str]
    :returns: True if the path matches any pattern.
    :rtype: bool
    """
    rel_path = rel_path.replace("\\", "/")
    parts = rel_path.split("/")
    for pattern in patterns:
        stripped = pattern.rstrip("/")
        for part in parts:
            if fnmatch(part, stripped):
                return True
        if fnmatch(rel_path, pattern):
            return True
    return False


def _update_hash(path: Path, sha: "hashlib._Hash") -> None:
    """Read file at *path* in chunks and feed each chunk into *sha*.

    :param path: The file path to read.
    :type path: ~pathlib.Path
    :param sha: The hash object to update.
    :type sha: hashlib._Hash
    """
    chunk_size = 1024
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(chunk_size), b""):
            sha.update(chunk)


def _collect_files(directory: Path, ignore_patterns: List[str]) -> List[Tuple[Path, str]]:
    """Collect all files in a directory, respecting gitignore patterns and resolving symlinks.

    :param directory: The directory to collect files from.
    :type directory: ~pathlib.Path
    :param ignore_patterns: Patterns to exclude.
    :type ignore_patterns: list[str]
    :returns: A sorted list of (resolved_path, relative_posix_path) tuples.
    :rtype: list[tuple[~pathlib.Path, str]]
    """
    files: List[Tuple[Path, str]] = []
    for root, _, filenames in os.walk(directory, followlinks=True):
        for filename in filenames:
            abs_path = Path(root, filename)
            rel_path = abs_path.relative_to(directory).as_posix()
            if not _is_excluded(rel_path, ignore_patterns):
                files.append((_resolve_symlink(abs_path), rel_path))
    return sorted(files, key=lambda x: x[1].lower())


def _iter_pipeline_command_components(jobs: Dict[str, Any], prefix: str = "") -> Iterator[Tuple[str, Dict[str, Any]]]:
    """Yield inline command and parallel components, including nested Pipeline components.

    :param jobs: Graph nodes to traverse.
    :type jobs: dict[str, Any]
    :param prefix: Ancestor node names used to qualify nested nodes.
    :type prefix: str
    :returns: Qualified node names and their inline component dictionaries.
    :rtype: Iterator[tuple[str, dict[str, Any]]]
    """
    for name, node in jobs.items():
        if not isinstance(node, dict):
            continue
        component = node.get("component")
        if not isinstance(component, dict):
            continue
        node_name = f"{prefix}-{name}" if prefix else name
        if node.get("type") in ("command", "parallel"):
            yield node_name, component
        elif node.get("type") == "pipeline" and isinstance(component.get("jobs"), dict):
            yield from _iter_pipeline_command_components(component["jobs"], node_name)


def _iter_pipeline_registration_nodes(jobs: Dict[str, Any], prefix: str = "") -> Iterator[Tuple[str, Dict[str, Any]]]:
    """Yield top-level Commands and all Parallels, which cannot be submitted anonymously."""
    for name, node in jobs.items():
        if not isinstance(node, dict) or "componentId" in node:
            continue
        component = node.get("component")
        if not isinstance(component, dict):
            continue
        node_name = f"{prefix}-{name}" if prefix else name
        if node.get("type") == "parallel" or (node.get("type") == "command" and not prefix):
            yield node_name, node
        elif node.get("type") == "pipeline" and isinstance(component.get("jobs"), dict):
            yield from _iter_pipeline_registration_nodes(component["jobs"], node_name)


def _command_component_versions(jobs: Dict[str, Any], code_digests: Dict[str, str]) -> Dict[str, str]:
    """Derive versions for registered Command and Parallel components without an explicit version.

    Components that already declare a ``version`` keep it and are skipped. Otherwise, the version is a SHA-256 prefix over the component spec, excluding ``version`` and ``code``,
    plus the content digest of ``code``: the content hash of a local path, the digest already known
    for a code URI uploaded from local content, or otherwise the ``code`` string itself.
    Re-submitting identical content reuses a registered version; changed content gets a new one.

    :param jobs: Top-level graph nodes of a Pipeline job.
    :type jobs: dict[str, Any]
    :param code_digests: Known content digests keyed by ``code`` value. Updated in place with the
        digests computed for local paths.
    :type code_digests: dict[str, str]
    :returns: Derived component versions keyed by node name.
    :rtype: dict[str, str]
    """
    versions: Dict[str, str] = {}
    for node_name, node in _iter_pipeline_registration_nodes(jobs):
        component = node["component"]
        if component.get("version") is not None:
            continue
        code_container = component["task"] if node["type"] == "parallel" else component
        code = code_container.get("code")
        code_digest = ""
        if isinstance(code, str):
            if code not in code_digests:
                code_digests[code] = _content_hash(Path(code)) if Path(code).exists() else code
            code_digest = code_digests[code]
        spec = {key: value for key, value in component.items() if key not in ("version", "code")}
        if node["type"] == "parallel":
            spec["task"] = {key: value for key, value in code_container.items() if key != "code"}
        sha = hashlib.sha256(json.dumps(spec, sort_keys=True, default=str).encode("utf-8"))
        sha.update(("#code#" + code_digest).encode("utf-8"))
        versions[node_name] = sha.hexdigest()[:16]
    return versions


def _version_submission_components(jobs: Dict[str, Any], derived_versions: Dict[str, str]) -> None:
    """Set the version of each inline Command or Parallel component in a submission copy.

    Registered components without an explicit version take their derived version. Nested inline
    Commands, which are not registered, keep the default version ``"1"`` when none is set.

    :param jobs: Top-level graph nodes of the submission copy.
    :type jobs: dict[str, Any]
    :param derived_versions: Versions from :func:`_command_component_versions`, keyed by node name.
    :type derived_versions: dict[str, str]
    """
    for node_name, component in _iter_pipeline_command_components(jobs):
        if component.get("version") is None:
            component["version"] = derived_versions.get(node_name, "1")
        else:
            component["version"] = str(component["version"])


def _content_hash(path: Path) -> str:
    """Compute a truncated SHA-256 content hash for a file or directory.

    Respects ``.gitignore`` when hashing directories.

    :param path: The file or directory path to hash.
    :type path: ~pathlib.Path
    :returns: The truncated hex digest.
    :rtype: str
    """
    path = _resolve_symlink(path)
    sha = hashlib.sha256()
    if path.is_file():
        file_list = [(path, path.name)]
    else:
        ignore_patterns = _load_gitignore_patterns(path)
        file_list = _collect_files(path, ignore_patterns)
    sha.update(str(len(file_list)).encode())
    for abs_path, rel_path in file_list:
        sha.update(("#" + rel_path + "#").encode())
        sha.update(str(os.path.getsize(abs_path)).encode())
    for abs_path, _ in file_list:
        _update_hash(abs_path, sha)
    return sha.hexdigest()[:8]


def _blob_uri_to_prefix(blob_uri: str) -> str:
    parsed = urlparse(blob_uri)
    path = parsed.path.lstrip("/")
    if not path:
        raise ValueError(f"Blob URI '{blob_uri}' is missing a container segment.")
    parts = path.split("/", 1)
    prefix = parts[1] if len(parts) > 1 else ""
    return prefix.rstrip("/")


def _is_folder_marker(blob: Any, all_names: Set[str]) -> bool:
    if blob.metadata and blob.metadata.get("hdi_isfolder", "").lower() == "true":
        return True
    prefix_token = blob.name + "/"
    return any(other != blob.name and other.startswith(prefix_token) for other in all_names)


def _ensure_dir(p: Path) -> None:
    if p.exists() and not p.is_dir():
        p.unlink()
    p.mkdir(parents=True, exist_ok=True)


def _validate_output_for_download(output_name: str, output: Union[_Output, Mapping[str, Any]]) -> _Output:
    if not isinstance(output, _Output):
        output = _Output(output)

    if not output.asset_name or not output.asset_version:
        raise ValueError(
            f"Output '{output_name}' has no registered asset (assetName / assetVersion is missing). "
            "Downloading the default job artifact store is not yet supported. "
        )

    out_type = output.type
    if out_type in (
        AssetTypes.URI_FILE,
        AssetTypes.URI_FOLDER,
        AssetTypes.SAFETENSORS_MODEL,
    ):
        return output

    raise ValueError(
        f"Output '{output_name}' has unsupported jobOutputType '{out_type}'. "
        "Supported types: uri_file, uri_folder, safetensors_model."
    )


def _path_looks_local(value: Any) -> bool:
    """Return True if *value* looks like a local filesystem path (vs. a remote URI or asset reference).

    :param value: The value to check.
    :type value: Any
    :returns: True if the value looks like a local path.
    :rtype: bool
    """
    if not isinstance(value, str) or not value:
        return False
    if "://" in value:
        return False
    if value.startswith("azureai:"):
        return False
    # name:version pattern (skip Windows drive letters where the part before ':' is a single letter).
    if ":" in value:
        head = value.split(":", 1)[0]
        if len(head) > 1:
            return False
    return True


def _check_local_path(
    result: ValidationResult,
    path_value: str,
    yaml_path: str,
    base_path: Optional[Union[str, "PathLike[str]"]] = None,
) -> None:
    """Verify a local path exists; record missing paths as errors and IO failures as warnings.

    :param result: The validation result to append findings to.
    :type result: ~azure.ai.projects.models.ValidationResult
    :param path_value: The path string to verify.
    :type path_value: str
    :param yaml_path: The YAML key path for error reporting.
    :type yaml_path: str
    :param base_path: Optional base path to resolve relative paths against.
    :type base_path: str or ~os.PathLike[str] or None
    """
    candidate = Path(path_value)
    if not candidate.is_absolute() and base_path is not None:
        candidate = (Path(base_path) / candidate).resolve()
    try:
        exists = candidate.exists()
    except OSError as exc:
        result.append_warning(
            yaml_path,
            f"Could not verify local path '{path_value}': {exc}",
            error_code="PATH_CHECK_FAILED",
            value=path_value,
        )
        return
    if not exists:
        result.append_error(
            yaml_path,
            f"Local path '{path_value}' does not exist.",
            error_code="PATH_NOT_FOUND",
            value=path_value,
        )


def _validate_command_job(job: CommandJob) -> ValidationResult:
    """Run local validation checks on a CommandJob, collecting every finding into a ValidationResult.

    :param job: The command job to validate.
    :type job: ~azure.ai.projects.models.CommandJob
    :returns: The validation result.
    :rtype: ~azure.ai.projects.models.ValidationResult
    """
    result = ValidationResult()

    # Required-field checks.
    if not job.command or not job.command.strip():
        result.append_error(
            "command",
            "'command' is required and cannot be empty for a CommandJob.",
            error_code="MISSING_FIELD",
        )
    if not job.environment_image_reference or not job.environment_image_reference.strip():
        result.append_error(
            "environment_image_reference",
            "'environment_image_reference' is required and cannot be empty for a CommandJob.",
            error_code="MISSING_FIELD",
        )
    if not job.compute or not job.compute.strip():
        result.append_error(
            "compute",
            "'compute' is required and cannot be empty for a CommandJob.",
            error_code="MISSING_FIELD",
        )

    # Code-field checks.
    if isinstance(job.code, str):
        if not job.code.strip():
            result.append_error(
                "code",
                "'code' cannot be an empty string. Omit it or provide a valid local path or datastore URI.",
                error_code="INVALID_VALUE",
                value=job.code,
            )
        elif job.code.startswith(_GIT_PATH_PREFIXES):
            result.append_error(
                "code",
                f"Invalid code value: {job.code}. Git paths are not supported.",
                error_code="INVALID_VALUE",
                value=job.code,
            )
        elif _path_looks_local(job.code):
            _check_local_path(result, job.code, "code", base_path=job._base_path)

    # Inputs: verify any local-looking paths exist.
    if job.inputs:
        for key, job_input in job.inputs.items():
            path_value = getattr(job_input, "path", None)
            if isinstance(path_value, str) and _path_looks_local(path_value):
                _check_local_path(result, path_value, f"inputs.{key}.path", base_path=job._base_path)

    # Outputs: verify any local-looking paths exist.
    if job.outputs:
        for key, job_output in job.outputs.items():
            path_value = getattr(job_output, "path", None)
            if isinstance(path_value, str) and _path_looks_local(path_value):
                _check_local_path(result, path_value, f"outputs.{key}.path", base_path=job._base_path)

    _warn_on_read_only_resources(result, job)
    _check_output_asset_names(result, job)

    return result


def _check_output_asset_names(result: ValidationResult, job: CommandJob) -> None:
    """Reject a newly authored job whose outputs are missing ``asset_name``.

    ``asset_name`` is required by the service, but the requirement is only enforced
    at job startup: the submit returns success, the job is created, and it then
    fails within a second with no error message retrievable through the SDK.
    Failing here turns that into an immediate, actionable error.

    Only applied to newly authored jobs. The service auto-creates an output named
    ``default`` with a null ``assetName`` and returns it from ``get``, so validating
    a job that came back from the service would reject its own response. ``status``
    is response-only and is the discriminator: it is ``None`` on a job the caller
    built.

    :param result: The validation result to append errors to.
    :type result: ~azure.ai.projects.models.ValidationResult
    :param job: The command job being validated.
    :type job: ~azure.ai.projects.models.CommandJob
    """
    if not job.outputs or job.status is not None:
        return

    for key, job_output in job.outputs.items():
        asset_name = getattr(job_output, "asset_name", None)
        if isinstance(asset_name, str) and asset_name.strip():
            continue
        result.append_error(
            f"outputs.{key}.asset_name",
            f"'outputs.{key}.asset_name' is required. Without it the job is created but "
            f"fails immediately at startup, and the service reports no error.",
            error_code="MISSING_FIELD",
            value=asset_name,
        )


def _warn_on_read_only_resources(result: ValidationResult, job: CommandJob) -> None:
    """Warn when read-only ``resources`` fields are set on a newly authored job.

    The service infers these from the target compute and silently ignores whatever
    the caller sends, so passing them is a no-op the caller would otherwise never
    learn about. This is a warning rather than an error: it must not fail the call.

    Only applied to newly authored jobs. A job returned by ``get`` has these fields
    populated by the service, so warning on a get-modify-update round trip would
    flag values the caller never set. ``status`` is response-only and is the
    discriminator: it is ``None`` on a job the caller built.

    :param result: The validation result to append warnings to.
    :type result: ~azure.ai.projects.models.ValidationResult
    :param job: The command job being validated.
    :type job: ~azure.ai.projects.models.CommandJob
    """
    if job.resources is None or job.status is not None:
        return

    for field in _READ_ONLY_RESOURCE_FIELDS:
        value = getattr(job.resources, field, None)
        if value is None:
            continue
        result.append_warning(
            f"resources.{field}",
            f"'resources.{field}' is read-only and is ignored on job submission. "
            f"The service infers it from the target compute.",
            error_code="READ_ONLY_FIELD",
            value=value,
        )


def _emit_validation_warnings(result: ValidationResult) -> ValidationResult:
    """Surface validation warnings to the caller.

    ``create_or_update`` otherwise discards the validation result, so warnings
    recorded during validation would never reach the caller. Emitted as
    ``UserWarning`` so they are visible without configuring logging, since they
    report caller input that will not take effect.

    :param result: The validation result whose warnings should be surfaced.
    :type result: ~azure.ai.projects.models.ValidationResult
    :return: The same validation result, to allow chaining.
    :rtype: ~azure.ai.projects.models.ValidationResult
    """
    for warning in result.warnings:
        # stacklevel=4: _emit_validation_warnings -> create_or_update -> caller.
        warnings.warn(f"{warning.yaml_path}: {warning.message}", UserWarning, stacklevel=4)
    return result


def _get_sorted_streamable_logs(
    logs_iterable: Iterable[str],
    processed_logs: Optional[Dict[str, int]] = None,
) -> List[str]:
    """Return streamable CommandJob log file names, sorted, starting from the last processed entry.

    :param logs_iterable: An iterable of log file names.
    :type logs_iterable: ~typing.Iterable[str]
    :param processed_logs: A mapping of previously processed log names to line counts.
    :type processed_logs: dict[str, int] or None
    :returns: Sorted list of streamable log names.
    :rtype: list[str]
    """
    processed_logs = processed_logs if processed_logs else {}
    logs = list(logs_iterable)
    filtered_logs = [x for x in logs if _COMMON_RUNTIME_STREAM_LOG_PATTERN.search(x)]
    if not filtered_logs:
        filtered_logs = [x for x in logs if _COMMAND_JOB_LOG_PATTERN.search(x)]
    filtered_logs.sort()
    previously_printed_index = 0
    for i, name in enumerate(filtered_logs):
        if processed_logs.get(name):
            previously_printed_index = i
        else:
            break
    return filtered_logs[previously_printed_index:]


def _incremental_print(
    log: str,
    processed_logs: Dict[str, int],
    current_log_name: str,
    fileout: TextIO,
) -> None:
    """Print only the new lines of *log* that have not yet been written for *current_log_name*.

    :param log: The full log text.
    :type log: str
    :param processed_logs: A mapping of log names to previously printed line counts.
    :type processed_logs: dict[str, int]
    :param current_log_name: The name of the log being printed.
    :type current_log_name: str
    :param fileout: The output stream.
    :type fileout: ~typing.TextIO
    """
    lines = log.splitlines()
    doc_length = len(lines)
    if doc_length == 0:
        return
    previous_printed_lines = processed_logs.get(current_log_name, 0)
    if previous_printed_lines == 0:
        fileout.write("\n")
        fileout.write("Streaming " + current_log_name + "\n")
        fileout.write("=" * (len(current_log_name) + 10) + "\n")
        fileout.write("\n")
    for line in lines[previous_printed_lines:]:
        fileout.write(line + "\n")
    processed_logs[current_log_name] = doc_length


def _wait_before_polling(current_seconds: float) -> int:
    """Sigmoid backoff bounded by ``_POLLING_INTERVAL_MIN`` and ``_POLLING_INTERVAL_MAX``.

    :param current_seconds: Elapsed time in seconds.
    :type current_seconds: float
    :returns: The polling interval in seconds.
    :rtype: int
    """
    if current_seconds < 0:
        raise ValueError("current_seconds must be positive")
    duration = int(_POLLING_INTERVAL_MAX / (1.0 + 100 * math.exp(-current_seconds / 20.0)))
    return max(_POLLING_INTERVAL_MIN, duration)


def _download_log_text(
    url: str,
    timeout: Tuple[float, float] = _DEFAULT_GET_CONTENT_TIMEOUT,
) -> str:
    """Fetch the body of a log file URL as text, returning ``""`` on 404.

    :param url: The URL to fetch.
    :type url: str
    :param timeout: A (connect, read) timeout tuple.
    :type timeout: tuple[float, float]
    :returns: The log text content.
    :rtype: str
    """
    _, read_timeout = timeout
    try:
        with urllib.request.urlopen(url, timeout=read_timeout) as response:  # nosec B310
            charset = response.headers.get_content_charset() or "utf-8"
            return response.read().decode(charset, errors="replace")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return ""
        raise


def _safe_join(dest: Path, rel: str) -> Path:
    """Join *rel* under *dest*, rejecting traversal escapes and OS-absolute relpaths.

    :param dest: The destination root directory.
    :type dest: ~pathlib.Path
    :param rel: The relative path to join.
    :type rel: str
    :returns: The safely joined path.
    :rtype: ~pathlib.Path
    """
    if not rel:
        raise ValueError("Empty artifact path.")
    rel_path = Path(rel)
    if rel_path.is_absolute() or rel_path.drive:
        raise ValueError(f"Artifact path '{rel}' must be relative.")
    dest_root = dest.resolve()
    candidate = (dest_root / rel_path).resolve()
    try:
        candidate.relative_to(dest_root)
    except ValueError as exc:
        raise ValueError(f"Artifact path '{rel}' escapes the destination directory.") from exc
    return candidate


def _atomic_write(local_path: Path, downloader: Any) -> None:
    """Stream *downloader* to ``<local_path>.tmp`` then atomically rename to *local_path*.

    :param local_path: The final destination path.
    :type local_path: ~pathlib.Path
    :param downloader: The blob downloader object.
    :type downloader: Any
    """
    tmp_path = local_path.with_name(local_path.name + _TMP_SUFFIX)
    try:
        with open(tmp_path, "wb") as fh:
            downloader.readinto(fh)
        os.replace(tmp_path, local_path)
    except BaseException:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise


def _sweep_tmp_files(root: Path) -> None:
    """Best-effort removal of stale ``*.tmp`` files left by previous interrupted runs.

    :param root: The root directory to scan.
    :type root: ~pathlib.Path
    """
    if not root.exists():
        return
    for stale in root.rglob("*" + _TMP_SUFFIX):
        try:
            stale.unlink()
        except OSError:
            pass


def _collect_artifact_paths(
    list_artifacts: Callable[..., Any],
    name: str,
    experiment_id: str,
) -> List[str]:
    """Page through the list-artifacts API and return every artifact path.

    :param list_artifacts: The callable to list artifacts.
    :type list_artifacts: ~typing.Callable[..., Any]
    :param name: The job name.
    :type name: str
    :param experiment_id: The experiment ID.
    :type experiment_id: str
    :returns: A list of artifact paths.
    :rtype: list[str]
    """
    paths: List[str] = []
    continuation: Optional[str] = None
    while True:
        page = list_artifacts(
            name,
            experiment_id,
            name,
            continuation_token_parameter=continuation,
        )
        for artifact in page.value or []:
            if artifact.path:
                paths.append(artifact.path)
        continuation = page.continuation_token
        if not continuation:
            break
    return paths


def _group_paths_by_prefix(paths: Iterable[str]) -> Set[str]:
    """Return the unique top-level path segments (or full path if no ``/``).

    :param paths: An iterable of artifact paths.
    :type paths: ~typing.Iterable[str]
    :returns: The set of unique top-level prefixes.
    :rtype: set[str]
    """
    return {p.split("/", 1)[0] for p in paths if p}


def _resolve_artifact_uris(
    get_content_information: Callable[..., Any],
    name: str,
    experiment_id: str,
    prefixes: Iterable[str],
) -> Dict[str, Tuple[str, int]]:
    """Page API 3 once per prefix and return ``path -> (content_uri, content_length)``.

    :param get_content_information: The callable to get content information.
    :type get_content_information: ~typing.Callable[..., Any]
    :param name: The job name.
    :type name: str
    :param experiment_id: The experiment ID.
    :type experiment_id: str
    :param prefixes: The path prefixes to resolve.
    :type prefixes: ~typing.Iterable[str]
    :returns: A mapping of path to (content_uri, content_length).
    :rtype: dict[str, tuple[str, int]]
    """
    uri_map: Dict[str, Tuple[str, int]] = {}
    for prefix in prefixes:
        if not prefix:
            continue
        continuation: Optional[str] = None
        while True:
            page = get_content_information(
                name,
                experiment_id,
                name,
                path=prefix,
                continuation_token_parameter=continuation,
            )
            for item in page.value or []:
                if item.path and item.content_uri:
                    uri_map[item.path] = (item.content_uri, item.content_length or 0)
            continuation = page.continuation_token
            if not continuation:
                break
    return uri_map


def _download_artifact_to_path(
    content_uri: str,
    local_path: Path,
    max_chunks_per_file: int,
) -> int:
    """Download a single SAS-signed blob to *local_path* atomically; return bytes written.

    :param content_uri: The SAS-signed blob URL.
    :type content_uri: str
    :param local_path: The local file path to write to.
    :type local_path: ~pathlib.Path
    :param max_chunks_per_file: Maximum download concurrency.
    :type max_chunks_per_file: int
    :returns: Number of bytes written.
    :rtype: int
    """
    local_path.parent.mkdir(parents=True, exist_ok=True)
    with BlobClient.from_blob_url(blob_url=content_uri) as blob_client:
        downloader = blob_client.download_blob(max_concurrency=max_chunks_per_file)
        size = downloader.size or 0
        _atomic_write(local_path, downloader)
    return size
