#!/usr/bin/env python
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.

"""Verify Rust packages were built with Microsoft Rust and their sdists don't pin an internal channel."""

import argparse
from pathlib import Path, PurePosixPath
import re
import sys
import tarfile
import zipfile

try:
    import tomllib
except ImportError:
    import tomli as tomllib

# Microsoft rustc builds embed versions like 1.97.1-ms-20261116.4 (in .comment and std source paths).
MS_RUST_FINGERPRINT = re.compile(rb"-ms-\d{8}")
BINARY_SUFFIXES = (".so", ".pyd", ".dylib")
TOOLCHAIN_FILES = ("rust-toolchain", "rust-toolchain.toml")


def normalize(name):
    return re.sub(r"[-_.]+", "_", name).lower()


def rust_packages(repo_root):
    names = set()
    for pin in (repo_root / "sdk").glob("*/*/rust-toolchain.toml"):
        pyproject = pin.parent / "pyproject.toml"
        project = tomllib.loads(pyproject.read_text(encoding="utf-8")).get("project", {}) if pyproject.exists() else {}
        names.add(normalize(project.get("name", pin.parent.name)))
    return names


def check_wheel(path):
    with zipfile.ZipFile(path) as wheel:
        binaries = [name for name in wheel.namelist() if name.endswith(BINARY_SUFFIXES)]
        if not binaries:
            return [f"{path.name}: no native binaries found"]
        return [
            f"{path.name}: {name} was not built with Microsoft Rust"
            for name in binaries
            if not MS_RUST_FINGERPRINT.search(wheel.read(name))
        ]


def check_sdist(path):
    errors = []
    with tarfile.open(path, "r:gz") as archive:
        for member in archive:
            if member.isfile() and PurePosixPath(member.name).name in TOOLCHAIN_FILES:
                content = archive.extractfile(member).read().decode("utf-8")
                if re.search(r"""(?m)^\s*(channel\s*=\s*["'])?ms-""", content):
                    errors.append(f"{path.name}: {member.name} pins an internal Rust channel")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    if not args.directory.is_dir():
        sys.exit(f"Artifact directory does not exist: {args.directory}")
    packages = rust_packages(args.repo_root)
    errors = []
    for path in sorted(args.directory.rglob("*.whl")):
        if normalize(path.name.split("-")[0]) in packages:
            wheel_errors = check_wheel(path)
            errors += wheel_errors
            if not wheel_errors:
                print(f"{path.name}: built with Microsoft Rust")
    for path in sorted(args.directory.rglob("*.tar.gz")):
        errors += check_sdist(path)
    if errors:
        sys.exit("\n".join(errors))


if __name__ == "__main__":
    main()
