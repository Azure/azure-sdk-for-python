import argparse
from functools import partial
import json
import logging
import multiprocessing
import os
from pathlib import Path
import re
import sys
import tempfile
import time

from packaging.version import Version
from typing import Any, Optional
from .package_utils import (
    change_log_generate,
    extract_breaking_change,
    get_version_info,
    modify_file,
)
from .generate_utils import (
    judge_tag_preview,
)

logging.basicConfig(stream=sys.stdout, format="[%(levelname)s] %(message)s")
_LOGGER = logging.getLogger(__name__)


def is_first_release(last_version: str) -> bool:
    # if last_version is empty, it means this is the first release
    return not bool(last_version)


def is_valid_changelog_content(content: str) -> bool:
    for changelog_kind in ["Features Added", "Breaking Changes", "Bugs Fixed", "Other Changes"]:
        if f"### {changelog_kind}" in content:
            return True
    return False


def is_arm_sdk(package_name: str) -> bool:
    return package_name.startswith("azure-mgmt-")


def update_api_versions_in_changelog(package_path: Path, version: str) -> None:
    """Put the generated service API versions first in the current release's features."""
    metadata_path = package_path / "_metadata.json"
    changelog_path = package_path / "CHANGELOG.md"
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        api_versions = metadata.get("apiVersions") if isinstance(metadata, dict) else None
        if not isinstance(api_versions, dict) or not api_versions:
            _LOGGER.warning(f"Skip API-version disclosure: {metadata_path} has no valid apiVersions map.")
            return
        if any(
            not isinstance(value, str) or not value.strip() or "\n" in value or "\r" in value
            for pair in api_versions.items()
            for value in pair
        ):
            _LOGGER.warning(f"Skip API-version disclosure: {metadata_path} has invalid service names or versions.")
            return

        original = changelog_path.read_text(encoding="utf-8")
        lines = original.splitlines(keepends=True)
        releases = [(i, match.group(1)) for i, line in enumerate(lines) if (match := re.match(r"^##\s+(\S+)", line))]
        if not releases or releases[0][1] != version:
            _LOGGER.warning(f"Skip API-version disclosure: {changelog_path} has no current release matching {version}.")
            return

        start = releases[0][0] + 1
        end = releases[1][0] if len(releases) > 1 else len(lines)
        release = [line for line in lines[start:end] if not re.match(r"^\s*[-*+]\s+Package API versions:", line)]
        versions = ", ".join(f"{service}: `{api_versions[service]}`" for service in sorted(api_versions))
        features = next((i for i, line in enumerate(release) if line.strip() == "### Features Added"), None)
        feature_lines = []
        if features is not None:
            feature_end = next(
                (i for i in range(features + 1, len(release)) if re.match(r"^###\s+", release[i])), len(release)
            )
            feature_lines = release[features + 1 : feature_end]
        indents = [match.group(1) for line in feature_lines if (match := re.match(r"^([ \t]*)[-*+]\s+", line))] or [
            match.group(1) for line in release if (match := re.match(r"^([ \t]*)[-*+]\s+", line))
        ]
        indent = min(indents, key=len) if indents else "  "
        note = f"{indent}- Package API versions: {versions}.\n"
        if features is None:
            insert_at = next((i for i, line in enumerate(release) if re.match(r"^###\s+", line)), len(release))
            if insert_at and release[insert_at - 1].strip():
                if not release[insert_at - 1].endswith("\n"):
                    release[insert_at - 1] += "\n"
                release.insert(insert_at, "\n")
                insert_at += 1
            release[insert_at:insert_at] = ["### Features Added\n", "\n", note, "\n"]
        else:
            insert_at = features + 1
            if not release[features].endswith("\n"):
                release[features] += "\n"
            while insert_at < len(release) and not release[insert_at].strip():
                insert_at += 1
            release.insert(insert_at, note)

        lines[start:end] = release
        updated = "".join(lines)
        if updated != original:
            changelog_path.write_text(updated, encoding="utf-8")
    except (OSError, ValueError) as e:
        _LOGGER.warning(f"Skip API-version disclosure for {package_path.name}: {e}")


def has_prior_ga_release(package_name: str) -> bool:
    """Determine review eligibility from published PyPI history, retaining review when history is unavailable."""
    from pypi_tools.pypi import PyPIClient

    try:
        releases = PyPIClient(force_pypi=True).project(package_name)["releases"]
        for release, files in releases.items():
            # Yanked files still count as published; empty release entries do not.
            if not isinstance(files, list):
                raise ValueError(f"Invalid release file list for {release!r}: expected a list")
            if not files:
                continue
            version = Version(release)
            if version.base_version != "0.0.0" and not version.is_prerelease:
                return True
        return False
    except Exception as e:
        _LOGGER.warning(
            f"Failed to determine prior GA releases for {package_name}: {e}; "
            "keeping breaking-change reporting enabled."
        )
        return True


# CHANGELOG.md is embedded into the package long_description (see setup.py template), so an
# unbounded changelog bloats the PyPI metadata. Trimming uses a high-water/low-water pattern:
# trimming is *triggered* when the file exceeds CHANGELOG_SIZE_LIMIT_BYTES, but when it runs the
# file is cut down toward CHANGELOG_TRIM_TARGET_BYTES (half the limit). Trimming to a lower
# target leaves headroom so the file does not immediately exceed the limit again on the next
# release, avoiding a churny re-trim of the CHANGELOG on almost every generation. At least
# CHANGELOG_MIN_KEEP_ENTRIES newest entries are always retained for usefulness (unless even that
# many entries would exceed the hard size limit, in which case as many as fit are kept).
CHANGELOG_SIZE_LIMIT_BYTES = 128 * 1024
CHANGELOG_TRIM_TARGET_BYTES = CHANGELOG_SIZE_LIMIT_BYTES // 2
CHANGELOG_MIN_KEEP_ENTRIES = 4
_TRIM_NOTE_PREFIX = "> Changelog entries prior to"
_VERSION_HEADER_RE = re.compile(r"^##\s+\d+\.\d+")


def trim_changelog_if_needed(
    package_path: Path,
    size_limit: int = CHANGELOG_SIZE_LIMIT_BYTES,
    trim_target: Optional[int] = None,
) -> bool:
    """Drop the oldest CHANGELOG.md entries when the file grows too large.

    The CHANGELOG is concatenated into the package ``long_description`` uploaded to PyPI, so it
    must not grow without bound. Trimming is triggered when ``CHANGELOG.md`` exceeds
    ``size_limit`` bytes; when it runs, the file is cut down toward ``trim_target`` bytes
    (defaults to half of ``size_limit``) by keeping the ``# Release History`` header plus the
    newest version entries, removing older entries completely, and appending a note pointing to
    PyPI for the full history. Cutting toward the lower target (rather than just under the limit)
    leaves headroom so the file does not immediately exceed the limit again on the next release.

    At least ``CHANGELOG_MIN_KEEP_ENTRIES`` newest entries are always kept for usefulness, even if
    that exceeds ``trim_target`` -- unless keeping that many would exceed the hard ``size_limit``,
    in which case only as many newest entries as fit under ``size_limit`` are kept (at least one).

    Returns True if the file was trimmed, False otherwise.
    """
    changelog_path = package_path / "CHANGELOG.md"
    if not changelog_path.exists():
        return False
    # Use the normalized (LF) UTF-8 byte length rather than stat().st_size: on Windows the file
    # is stored with CRLF line endings, so st_size would over-count relative to the LF content the
    # pipeline (Linux) actually ships, causing inconsistent trigger behavior across platforms.
    if len(changelog_path.read_text(encoding="utf-8").encode("utf-8")) <= size_limit:
        return False

    if trim_target is None:
        trim_target = size_limit // 2

    package_name = package_path.name
    trimmed = False

    def byte_len(lines: list[str]) -> int:
        return sum(len(line.encode("utf-8")) for line in lines)

    def trim_proc(content: list[str]):
        nonlocal trimmed
        version_indices = [i for i, line in enumerate(content) if _VERSION_HEADER_RE.match(line)]
        # main() inserts 0.0.0 as an unreleased placeholder; keep it, but don't use it as the
        # cutoff version in the trim note.
        trimmable_version_indices = [i for i in version_indices if content[i].split()[1] != "0.0.0"]
        # Nothing to trim if there is at most one entry. Return before mutating content so an
        # existing trim note is preserved on this no-op path (modify_file always writes content
        # back). The note is appended after all version headers and never matches the version
        # header regex, so its presence does not affect version_indices.
        if len(trimmable_version_indices) < 2:
            return

        # Remove any previous trim note so repeated runs don't accumulate duplicates. It lives
        # after all version headers, so version_indices computed above stay valid.
        content[:] = [line for line in content if not line.startswith(_TRIM_NOTE_PREFIX)]

        # Boundaries of each version section; the header (before the first entry) is always kept.
        n = len(trimmable_version_indices)
        bounds = trimmable_version_indices + [len(content)]
        header_bytes = byte_len(content[: trimmable_version_indices[0]])
        seg_bytes = [byte_len(content[bounds[j] : bounds[j + 1]]) for j in range(n)]
        # Reserve room for the note line so the trimmed file stays under the target/limit.
        note_reserve = 256

        # Keep the newest entries whose cumulative size fits under the target (always keep >= 1).
        keep_count = 1
        total = header_bytes + seg_bytes[0]
        for j in range(1, n):
            if total + seg_bytes[j] + note_reserve > trim_target:
                break
            total += seg_bytes[j]
            keep_count = j + 1

        # Always keep at least CHANGELOG_MIN_KEEP_ENTRIES for usefulness, even past the target...
        keep_count = min(n, max(keep_count, CHANGELOG_MIN_KEEP_ENTRIES))
        # ...but never exceed the hard size limit: drop the oldest kept entries until it fits.
        while keep_count > 1 and header_bytes + sum(seg_bytes[:keep_count]) + note_reserve > size_limit:
            keep_count -= 1

        # Everything already fits (should not happen once the file is over the limit, but guard).
        if keep_count >= n:
            return

        oldest_kept = content[trimmable_version_indices[keep_count - 1]].split()[1]
        note = (
            f"{_TRIM_NOTE_PREFIX} {oldest_kept} were removed to reduce file size. "
            f"See https://pypi.org/project/{package_name}/{oldest_kept}/ for the older history.\n"
        )
        del content[trimmable_version_indices[keep_count] :]
        # Ensure a blank line separates the last kept entry from the note.
        if content and content[-1].strip():
            content.append("\n")
        content.append(note)
        trimmed = True

    modify_file(str(changelog_path), trim_proc)
    if trimmed:
        _LOGGER.info(f"Trimmed CHANGELOG.md for {package_name} down to under {trim_target} bytes.")
    return trimmed


def execute_func_with_timeout(func, timeout: int = 900) -> Any:
    """Execute function with timeout.

    On timeout, the worker pool is forcefully terminated to prevent orphaned
    child processes from continuing to run.
    """
    pool = multiprocessing.Pool(processes=1)
    try:
        result = pool.apply_async(func)
        return result.get(timeout)
    except multiprocessing.TimeoutError:
        pool.terminate()
        pool.join()
        raise
    finally:
        pool.terminate()
        pool.join()


def _run_detector_changelog(func, log_level):
    """Configure the spawned detector worker without changing generation logging."""
    logging.getLogger().setLevel(log_level)
    return func()


def get_changelog_content(
    package_path: Path,
    package_result: dict,
    enable_changelog: bool,
    timeout: int = 900,
    *,
    raise_on_error: bool = False,
) -> tuple[str, str]:
    """Generate changelog content for the given package path.
    Args:
        package_path (Path): The path to the package directory.
        package_result (dict): The package result dictionary to store changelog info.
        enable_changelog (bool): Flag to enable or disable changelog generation.
        timeout (int): Timeout in seconds for changelog generation. Defaults to 900.
        raise_on_error (bool): Fail incomplete checks instead of returning generation placeholders.
    Returns:
        tuple[str, str]: A tuple containing the generated markdown content and the last version.
    NOTE:
    1. for data-plane packages, changelog generation is skipped and a placeholder message is returned.
    2. for management-plane packages, changelog is always "### Other Changes\n\n  - Initial version" if it's the first release.
    """

    package_name = package_path.name

    if raise_on_error and not enable_changelog:
        raise ValueError("SDK change detection cannot run with changelog generation disabled")
    if not is_arm_sdk(package_name):
        if raise_on_error:
            raise ValueError(f"SDK change detection is not supported for data-plane package: {package_name}")
        _LOGGER.info(f"Skip changelog generation for data-plane package: {package_name}")
        md_output = "skip changelog generation for data-plane package and please add changelog manually."
        last_version, _ = get_version_info(package_name)
    else:
        tag_is_stable = package_result.get("tagIsStable")
        if tag_is_stable is None:
            tag_is_stable = not judge_tag_preview(str(package_path), package_name)
        options = {"raise_on_error": True} if raise_on_error else {}
        last_version, last_stable_release = get_version_info(package_name, tag_is_stable, **options)
        if raise_on_error:
            _LOGGER.info(
                f"SDK change detection baseline for {package_name}: "
                f"{last_version or 'initial release'}, stable baseline: {last_stable_release or 'none'}"
            )

        change_log_func = partial(
            change_log_generate,
            package_name,
            last_version,
            tag_is_stable,
            last_stable_release=last_stable_release,
            prefolder=str(package_path.parent),
            **options,
        )
        if raise_on_error:
            change_log_func = partial(
                _run_detector_changelog, change_log_func, min(logging.getLogger().getEffectiveLevel(), logging.INFO)
            )

        try:
            if enable_changelog:
                md_output = execute_func_with_timeout(change_log_func, timeout)
            else:
                md_output = "skip changelog generation"
        except multiprocessing.TimeoutError:
            if raise_on_error:
                raise
            md_output = "change log generation was timeout!!! You need to write it manually!!!"
        except Exception as e:
            if raise_on_error:
                raise
            md_output = "change log generation failed!!! You need to write it manually!!!"
            _LOGGER.warning(f"Exception occurred during changelog generation for {package_name}: {str(e)}")
        finally:
            for file in ["stable.json", "current.json"]:
                file_path = package_path / file
                if file_path.exists():
                    try:
                        os.remove(file_path)
                        _LOGGER.info(f"Remove {file_path} which is temp file to generate changelog.")
                    except OSError:
                        if not raise_on_error:
                            raise
                        _LOGGER.warning(f"Failed to remove temporary changelog file {file_path}", exc_info=True)

    return md_output, last_version


def log_failed_message(message: str, enable_log_error: bool):
    if enable_log_error:
        _LOGGER.error(message)
    else:
        _LOGGER.warning(message)


def main(
    package_path: Path,
    *,
    enable_changelog: bool = True,
    package_result: dict = {},
    timeout: int = 900,
    output_json: Optional[Path] = None,
):
    """Generate SDK changes for a package.

    By default the generated changelog is written into ``CHANGELOG.md``. When
    ``output_json`` is provided, run in SDK change detector mode instead: write
    {"changes": ..., "hasBreakingChange": ...} to that
    file and do NOT modify ``CHANGELOG.md``.
    """

    package_name = package_path.name
    detector_mode = output_json is not None
    # When package_result is provided, it means this function is called in pipeline and we should not log error
    enable_log_error = not bool(package_result)

    # Changelog generation
    try:
        if detector_mode:
            output_json = Path(output_json).resolve()
            if output_json in {
                (package_path / name).resolve() for name in ("CHANGELOG.md", "stable.json", "current.json")
            }:
                raise ValueError("The SDK changes output must not overwrite package changelog inputs")
            output_json.unlink(missing_ok=True)
        changelog_generation_start_time = time.time()
        options = {"raise_on_error": True} if detector_mode else {}
        md_output, last_version = get_changelog_content(
            package_path, package_result, enable_changelog, timeout=timeout, **options
        )
        if detector_mode and not isinstance(md_output, str):
            raise ValueError("The SDK change comparator must return changelog text")
        _LOGGER.info(f"changelog generation cost time: {int(time.time() - changelog_generation_start_time)} seconds")
        has_breaking_change = "Breaking Changes" in md_output
        if has_breaking_change and (package_result or output_json is not None):
            has_breaking_change = has_prior_ga_release(package_name)
        if package_result:
            package_result["changelog"] = {
                "content": md_output,
                "hasBreakingChange": has_breaking_change,
                "breakingChangeItems": extract_breaking_change(md_output),
            }
            package_result["version"] = last_version

        _LOGGER.info(f"[PACKAGE]({package_name})[CHANGELOG]:{md_output}")

        # SDK change detector mode: write JSON result and skip editing CHANGELOG.md
        if output_json is not None:
            result = {
                "changes": md_output,
                "hasBreakingChange": has_breaking_change,
            }
            output_json = Path(output_json)
            output_json.parent.mkdir(parents=True, exist_ok=True)
            temporary_output = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="w", encoding="utf-8", dir=output_json.parent, prefix=f".{output_json.name}.", delete=False
                ) as f:
                    temporary_output = Path(f.name)
                    json.dump(result, f, indent=2)
                os.replace(temporary_output, output_json)
            finally:
                if temporary_output is not None:
                    temporary_output.unlink(missing_ok=True)
            _LOGGER.info(f"[PACKAGE]({package_name})[SDK CHANGES] written to {output_json}: {json.dumps(result)}")
            return

        # edit CHANGELOG.md with generated content
        version_line = "## 0.0.0 (UnReleased)\n\n"

        def edit_changelog_proc(content: list[str]):
            if last_version:
                if md_output:
                    content[1:1] = [
                        "\n",
                        version_line,
                        md_output,
                        "\n",
                    ]
                else:
                    content[1:1] = [
                        "\n",
                        version_line,
                        "tool can't generate changelog for this release, please update manually.",
                        "\n",
                    ]
            else:
                content.clear()
                content.extend(
                    [
                        "# Release History\n\n",
                        version_line,
                        "### Other Changes\n\n",
                        "  - Initial version",
                    ]
                )

        modify_file(str(package_path / "CHANGELOG.md"), edit_changelog_proc)

        # Keep CHANGELOG.md from growing unbounded, since it is embedded into the PyPI long_description.
        trim_changelog_if_needed(package_path)

    except Exception as e:
        if detector_mode:
            raise
        log_failed_message(f"Fail to generate changelog for {package_name}: {str(e)}", enable_log_error)
    else:
        if is_arm_sdk(package_name) and not is_valid_changelog_content(md_output):
            log_failed_message(
                f"Generated changelog content for {package_name} seems invalid. "
                f"And we still update CHANGELOG.md so that you could know where to update manually.",
                enable_log_error,
            )


def generate_main():
    """Entry point similar to sdk_generator but focused on changelog operations.

    Usage:
        sdk_changelog --package-path <ABSOLUTE_PATH>
    """
    parser = argparse.ArgumentParser(
        description="Generate or update changelog content for an existing Azure SDK package.",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument(
        "--package-path",
        required=True,
        help="Absolute path to the package directory (e.g. c:/azure-sdk-for-python/sdk/<service>/<package_name>).",
    )
    parser.add_argument(
        "--output-json",
        required=False,
        default=None,
        help=(
            "Path to a JSON output file. When provided, run in SDK change detector mode: "
            'generate the SDK changes, write {"changes": ..., "hasBreakingChange": ...} to this '
            "file and do NOT modify CHANGELOG.md. When omitted, update CHANGELOG.md as usual."
        ),
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=900,
        help="Timeout in seconds for changelog generation (default: 900).",
    )
    parser.add_argument("--debug", dest="debug", action="store_true", help="Enable DEBUG logging")

    args = parser.parse_args()
    main_logger = logging.getLogger()
    logging.basicConfig()
    main_logger.setLevel(logging.DEBUG if args.debug else logging.INFO)

    package_path = Path(args.package_path)
    if not package_path.exists():
        raise ValueError(f"Provided --package-path does not exist: {args.package_path}")
    if not package_path.is_dir():
        raise ValueError(f"Provided --package-path is not a directory: {args.package_path}")
    if not package_path.is_absolute():
        raise ValueError("--package-path must be an absolute path")

    output_json = Path(args.output_json) if args.output_json else None
    try:
        main(package_path, timeout=args.timeout, output_json=output_json)
    except Exception:
        if output_json is None:
            raise
        _LOGGER.exception(f"SDK change detection failed for {package_path}")
        raise SystemExit(1)


if __name__ == "__main__":
    generate_main()
