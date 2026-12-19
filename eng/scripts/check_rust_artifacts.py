#!/usr/bin/env python
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.

"""Verify native Rust binaries were built with Microsoft Rust and sdists don't pin an internal channel."""

import argparse
from pathlib import Path, PurePosixPath
import re
import sys
import tarfile
import zipfile

# Every rustc embeds std source paths under /rustc/<commit>/; Microsoft builds also embed versions
# like 1.97.1-ms-20261116.4. Binaries without the rustc marker (for example C extensions) are skipped.
RUST_MARKER = re.compile(rb"/rustc/[0-9a-f]{40}/")
MS_RUST_FINGERPRINT = re.compile(rb"-ms-\d{8}")
BINARY_SUFFIXES = (".so", ".pyd", ".dylib")
TOOLCHAIN_FILES = ("rust-toolchain", "rust-toolchain.toml")


def check_wheel(path):
    with zipfile.ZipFile(path) as wheel:
        binaries = {name: wheel.read(name) for name in wheel.namelist() if name.endswith(BINARY_SUFFIXES)}
    rust = [name for name, binary in binaries.items() if RUST_MARKER.search(binary)]
    public = [name for name in rust if not MS_RUST_FINGERPRINT.search(binaries[name])]
    if rust and not public:
        print(f"{path.name}: Rust binaries were built with Microsoft Rust")
    return [f"{path.name}: {name} was built with public Rust" for name in public]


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
    directory = parser.parse_args().directory
    if not directory.is_dir():
        sys.exit(f"Artifact directory does not exist: {directory}")
    errors = [error for path in sorted(directory.rglob("*.whl")) for error in check_wheel(path)]
    errors += [error for path in sorted(directory.rglob("*.tar.gz")) for error in check_sdist(path)]
    if errors:
        sys.exit("\n".join(errors))


if __name__ == "__main__":
    main()
