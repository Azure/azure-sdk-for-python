# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

"""Validate untrusted generator output before publishing an emitter update PR."""

import argparse
import base64
import json
import os
from pathlib import Path, PurePosixPath
import re
from urllib.parse import unquote, urlsplit

FILES = ("emitter-package.json", "emitter-package-lock.json")
SECTIONS = ("dependencies", "devDependencies", "optionalDependencies")
CFS_REGISTRY = "https://pkgs.dev.azure.com/azure-sdk/public/_packaging/azure-sdk-for-js/npm/registry/"
VERSION = re.compile(
    r"[~^]?[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?"
)
MAX_JSON_BYTES = 20 * 1024 * 1024
MAX_HANDOFF_BYTES = 200 * 1024
MAX_HANDOFF_ENCODED_BYTES = 300 * 1024
MAX_HANDOFF_OUTPUT_BYTES = 700 * 1024
HANDOFF_ENV_VARS = ("UPDATE_MANIFEST_B64", "UPDATE_LOCK_B64")


def read_json(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_JSON_BYTES:
        raise ValueError("Update inputs must be bounded, regular JSON files")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    return value


def decode_handoff_payload(value):
    if not isinstance(value, str) or not value:
        raise ValueError("Update payload is missing")
    try:
        raw = base64.b64decode(value.encode("ascii"), validate=True)
    except (UnicodeEncodeError, ValueError) as error:
        raise ValueError("Update payload is malformed") from error
    if len(raw) > MAX_HANDOFF_BYTES:
        raise ValueError("Update payload exceeds workflow handoff limits")
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("Update payload is malformed") from error
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    return value


def metadata(value):
    return {key: item for key, item in value.items() if key not in SECTIONS}


def parse_artifact(artifact):
    if (
        artifact.is_symlink()
        or not artifact.is_dir()
        or {entry.name for entry in artifact.iterdir()} != set(FILES)
    ):
        raise ValueError("Artifact must contain exactly the two emitter JSON files")
    return [read_json(artifact / name) for name in FILES]


def parse_handoff_env():
    return [decode_handoff_payload(os.environ.get(name, "")) for name in HANDOFF_ENV_VARS]


def emit_handoff_env(repository):
    values = []
    total = 0
    for name in FILES:
        raw = (repository / "eng" / name).read_bytes()
        if len(raw) > MAX_HANDOFF_BYTES:
            raise ValueError("Update payload exceeds workflow handoff limits")
        encoded = base64.b64encode(raw).decode("ascii")
        if len(encoded) > MAX_HANDOFF_ENCODED_BYTES:
            raise ValueError("Update payload exceeds workflow handoff limits")
        total += len(encoded)
        values.append(encoded)
    if total > MAX_HANDOFF_OUTPUT_BYTES:
        raise ValueError("Update payload exceeds workflow handoff limits")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"manifest_b64={values[0]}\n")
        output.write(f"lock_b64={values[1]}\n")


def prepare_update(manifest, lock, repository):
    original, original_lock = [read_json(repository / "eng" / name) for name in FILES]

    if manifest.keys() != original.keys() or metadata(manifest) != metadata(original):
        raise ValueError("Only dependency versions may change in the manifest")
    changed = False
    for section in SECTIONS:
        before, after = original.get(section, {}), manifest.get(section, {})
        if not isinstance(after, dict) or before.keys() != after.keys():
            raise ValueError("Dependency names and sections must remain unchanged")
        for name, version in after.items():
            if not isinstance(version, str) or VERSION.fullmatch(version) is None:
                raise ValueError(
                    "Dependency versions must be npm semantic versions, not URLs or paths"
                )
            changed |= version != before[name]

    if {key: value for key, value in lock.items() if key != "packages"} != {
        key: value for key, value in original_lock.items() if key != "packages"
    }:
        raise ValueError("Unexpected lockfile metadata changes")
    packages = lock.get("packages")
    if not isinstance(packages, dict) or not isinstance(packages.get(""), dict):
        raise ValueError("Lockfile must contain a root package")
    root = packages[""]
    if metadata(root) != metadata(original_lock["packages"][""]):
        raise ValueError("Unexpected root package metadata changes")
    if any(root.get(section, {}) != manifest.get(section, {}) for section in SECTIONS):
        raise ValueError("Lockfile root dependencies must match the manifest")
    for name, package in packages.items():
        if not isinstance(package, dict):
            raise ValueError("Lockfile package entries must be objects")
        if name == "":
            continue
        if (
            not name.startswith("node_modules/")
            or "\\" in name
            or ":" in name
            or ".." in PurePosixPath(name).parts
            or str(PurePosixPath(name)) != name
            or package.get("link")
        ):
            raise ValueError(
                "Lockfile packages must not reference local paths or links"
            )
        version = package.get("version")
        if (
            not isinstance(version, str)
            or VERSION.fullmatch(version) is None
            or version.startswith(("^", "~"))
        ):
            raise ValueError("Locked package versions must be exact semantic versions")
        resolved = package.get("resolved")
        if not isinstance(resolved, str) or not resolved.startswith(CFS_REGISTRY):
            raise ValueError("Lockfile packages must resolve through the CFS npm feed")
        url = urlsplit(resolved)
        decoded_path = unquote(url.path)
        if (
            url.query
            or url.fragment
            or "\\" in decoded_path
            or any(part in (".", "..") for part in decoded_path.split("/"))
        ):
            raise ValueError("Invalid CFS package URL")

    if changed:
        # Re-serialize data, never copy executable files or generator-controlled paths.
        for name, value in zip(FILES, (manifest, lock)):
            (repository / "eng" / name).write_text(
                json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8"
            )
    return changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path, nargs="?")
    parser.add_argument("--from-env", action="store_true")
    parser.add_argument("--emit-handoff", action="store_true")
    args = parser.parse_args()
    repository = Path.cwd()
    if args.emit_handoff:
        emit_handoff_env(repository)
        return
    if args.from_env:
        manifest, lock = parse_handoff_env()
    else:
        if args.artifact is None:
            raise ValueError("Artifact path is required unless --from-env is set")
        manifest, lock = parse_artifact(args.artifact)
    available = prepare_update(manifest, lock, repository)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"available={str(available).lower()}\n")


if __name__ == "__main__":
    main()
