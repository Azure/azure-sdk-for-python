"""Write the API Review Hub PR API evidence manifest (schema version 1)."""

import argparse
import json
import pathlib
import re
import subprocess
from typing import Any, Dict, List, Optional

import yaml

SCHEMA_VERSION = 1
MANIFEST_FILE_NAME = "manifest.json"
_SHA_PATTERN = re.compile(r"^[0-9a-f]{40}$")
_API_HASH_PATTERN = re.compile(r"^[0-9a-f]{64}$")
_PACKAGE_NAME_SEPARATORS = re.compile(r"[-_.]+")
_PACKAGE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9._-]*[A-Za-z0-9])?$")


def _required_string(value: Any, field: str, source: pathlib.Path) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{source}: required field '{field}' is missing or empty")
    if value != value.strip():
        raise ValueError(f"{source}: field '{field}' has leading or trailing whitespace")
    return value


def _validate_relative_path(path: str, source: pathlib.Path) -> str:
    segments = path.split("/")
    if (
        "\\" in path
        or path.startswith("/")
        or re.match(r"^[A-Za-z]:", path)
        or any(segment in ("", ".", "..") for segment in segments)
    ):
        raise ValueError(f"{source}: DirectoryPath '{path}' is not a normalized repository-relative path")
    return path


def _validate_package_name(name: str, source: pathlib.Path) -> str:
    # Name is used as a staging directory component, so it must be a valid distribution name.
    if not _PACKAGE_NAME_PATTERN.match(name):
        raise ValueError(f"{source}: Name '{name}' is not a valid Python distribution name")
    return name


def _source_matches_head(source_root: pathlib.Path, head_sha: str, relative_path: str) -> bool:
    # PR builds compile the merge commit (HEAD), so the hash describes the PR head only when the package is unchanged.
    result = subprocess.run(
        ["git", "-C", str(source_root), "diff", "--quiet", head_sha, "HEAD", "--", relative_path],
        check=False,
    )
    if result.returncode not in (0, 1):
        raise RuntimeError(f"git diff between {head_sha} and HEAD failed for {relative_path}")
    return result.returncode == 0


def _read_api_hash(package_info: Dict[str, Any], source: pathlib.Path) -> Optional[str]:
    # save_package_api_hash.py leaves ApiHash unset for packages without an API stub.
    api_hash = package_info.get("ApiHash")
    if api_hash is None or (isinstance(api_hash, str) and not api_hash.strip()):
        return None
    return _required_string(api_hash, "ApiHash", source)


def _read_metadata(metadata_path: pathlib.Path) -> Dict[str, str]:
    # BaseLoader keeps every scalar as a string, so versions such as 1.10 are not parsed as floats.
    metadata = yaml.load(metadata_path.read_text(encoding="utf-8-sig"), Loader=yaml.BaseLoader)
    if not isinstance(metadata, dict):
        raise ValueError(f"{metadata_path}: expected a mapping")
    return metadata


def build_manifest(artifact_dir: pathlib.Path, head_sha: str, source_root: pathlib.Path) -> Dict[str, Any]:
    if not _SHA_PATTERN.match(head_sha):
        raise ValueError(f"pullRequestHeadSha '{head_sha}' is not a 40-character lowercase hexadecimal commit SHA")

    package_info_dir = artifact_dir / "PackageInfo"
    if not package_info_dir.is_dir():
        raise ValueError(f"Package properties directory was not found: {package_info_dir}")

    packages: List[Dict[str, str]] = []
    names_with_metadata = set()
    seen_names: Dict[str, pathlib.Path] = {}
    seen_paths: Dict[str, pathlib.Path] = {}

    for package_info_path in sorted(package_info_dir.glob("*.json")):
        package_info = json.loads(package_info_path.read_text(encoding="utf-8-sig"))
        if not isinstance(package_info, dict):
            raise ValueError(f"{package_info_path}: expected a JSON object")

        package_name = _validate_package_name(
            _required_string(package_info.get("Name"), "Name", package_info_path), package_info_path
        )
        metadata_path = artifact_dir / package_name / "api.metadata.yml"
        package_api_hash = _read_api_hash(package_info, package_info_path)
        has_metadata = metadata_path.is_file()

        if package_api_hash is None and not has_metadata:
            print(f"{package_name}: no API metadata; omitting from manifest")
            continue
        if package_api_hash is None:
            raise ValueError(f"{metadata_path} exists but {package_info_path} has no ApiHash")
        if not has_metadata:
            raise ValueError(f"{package_info_path} has ApiHash but {metadata_path} was not found")

        names_with_metadata.add(package_name)
        metadata = _read_metadata(metadata_path)
        api_hash = _required_string(metadata.get("apiHash"), "apiHash", metadata_path)
        package_version = _required_string(metadata.get("packageVersion"), "packageVersion", metadata_path)
        info_version = _required_string(package_info.get("Version"), "Version", package_info_path)
        relative_path = _validate_relative_path(
            _required_string(package_info.get("DirectoryPath"), "DirectoryPath", package_info_path),
            package_info_path,
        )

        if not _API_HASH_PATTERN.match(api_hash):
            raise ValueError(f"{metadata_path}: apiHash is not a lowercase SHA-256 hex digest")
        if package_api_hash != api_hash:
            raise ValueError(f"{package_name}: PackageInfo ApiHash does not match {metadata_path} apiHash")
        if info_version != package_version:
            raise ValueError(f"{package_name}: PackageInfo Version does not match {metadata_path} packageVersion")

        normalized_name = _PACKAGE_NAME_SEPARATORS.sub("-", package_name).lower()
        if normalized_name in seen_names:
            raise ValueError(
                f"Duplicate package '{package_name}' in {package_info_path} and {seen_names[normalized_name]}"
            )
        if relative_path.lower() in seen_paths:
            raise ValueError(
                f"Duplicate package path '{relative_path}' in {package_info_path} and {seen_paths[relative_path.lower()]}"
            )
        seen_names[normalized_name] = package_info_path
        seen_paths[relative_path.lower()] = package_info_path

        if not _source_matches_head(source_root, head_sha, relative_path):
            print(
                f"{package_name}: {relative_path} differs between the PR head and the merge commit; omitting from manifest"
            )
            continue

        packages.append(
            {
                "packageName": package_name,
                "packageVersion": package_version,
                "packageRelativePath": relative_path,
                "apiHash": api_hash,
            }
        )

    for metadata_path in sorted(artifact_dir.glob("*/api.metadata.yml")):
        if metadata_path.parent.name not in names_with_metadata:
            raise ValueError(f"{metadata_path} has no corresponding PackageInfo with ApiHash")

    return {"schemaVersion": SCHEMA_VERSION, "pullRequestHeadSha": head_sha, "packages": packages}


def write_manifest(
    artifact_dir: pathlib.Path, head_sha: str, source_root: pathlib.Path, output_dir: pathlib.Path
) -> pathlib.Path:
    manifest = build_manifest(artifact_dir, head_sha, source_root)
    if output_dir.exists() and any(output_dir.iterdir()):
        raise ValueError(f"Output directory must be empty: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = output_dir / MANIFEST_FILE_NAME
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Wrote {manifest_path} with {len(manifest['packages'])} package(s)")
    return manifest_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact-staging-directory", required=True, type=pathlib.Path)
    parser.add_argument("--pull-request-head-sha", required=True)
    parser.add_argument("--source-root", required=True, type=pathlib.Path)
    parser.add_argument("--output-directory", required=True, type=pathlib.Path)
    args = parser.parse_args()
    write_manifest(args.artifact_staging_directory, args.pull_request_head_sha, args.source_root, args.output_directory)


if __name__ == "__main__":
    main()
