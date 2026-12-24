#!/usr/bin/env python
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.

"""Verify wheel compiler provenance and reject internal toolchain pins in sdists."""

import argparse
from pathlib import Path, PurePosixPath
import re
import sys
import tarfile
import tomllib
import zipfile

# Every rustc embeds std source paths under /rustc/<commit>/; Microsoft builds also embed versions
# like 1.97.1-ms-20261116.4. Binaries without the rustc marker (for example C extensions) are skipped.
RUST_MARKER = re.compile(rb"[\\/]rustc[\\/][0-9a-f]{40}[\\/]")
MS_RUST_FINGERPRINT = re.compile(rb"-ms-\d{8}")
BINARY_SUFFIXES = (".so", ".pyd", ".dylib")


def check_wheel(path, toolchain, require_rust=False):
    errors = []
    found_rust = False
    with zipfile.ZipFile(path) as wheel:
        for name in wheel.namelist():
            if not name.endswith(BINARY_SUFFIXES):
                continue
            binary = wheel.read(name)
            is_ms = bool(MS_RUST_FINGERPRINT.search(binary))
            if not is_ms and not RUST_MARKER.search(binary):
                continue
            found_rust = True
            if is_ms != (toolchain == "ms"):
                compiler = "Microsoft Rust" if is_ms else "public Rust"
                errors.append(f"{path.name}: {name} was built with {compiler}")
    if require_rust and not found_rust:
        errors.append(f"{path.name}: no identifiable Rust binary found")
    if found_rust and not errors:
        compiler = "Microsoft Rust" if toolchain == "ms" else "public Rust"
        print(f"{path.name}: Rust binaries were built with {compiler}")
    return errors


def toolchain_channel(name, content):
    # rustup also accepts a legacy plain-text rust-toolchain whose first line is the channel.
    if name == "rust-toolchain" and not content.lstrip().startswith("["):
        lines = (line.strip() for line in content.splitlines())
        return next((line for line in lines if line and not line.startswith("#")), None)
    return tomllib.loads(content).get("toolchain", {}).get("channel")


def check_sdist(path):
    errors = []
    with tarfile.open(path, "r:gz") as archive:
        for member in archive:
            name = PurePosixPath(member.name).name
            if name == "ms-rust-toolchain.toml":
                errors.append(f"{path.name}: {member.name} ships an internal Rust pin file")
            elif member.isfile() and name in ("rust-toolchain", "rust-toolchain.toml"):
                try:
                    channel = toolchain_channel(name, archive.extractfile(member).read().decode("utf-8"))
                except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
                    errors.append(f"{path.name}: {member.name} is not a valid toolchain pin: {error}")
                    continue
                if isinstance(channel, str) and channel.startswith("ms-"):
                    errors.append(f"{path.name}: {member.name} pins an internal Rust channel")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--toolchain", choices=("ms", "public"), default="ms")
    parser.add_argument("--rust-package", type=Path, help="Package directory whose wheels must contain Rust binaries.")
    args = parser.parse_args()
    if not args.directory.is_dir():
        sys.exit(f"Artifact directory does not exist: {args.directory}")
    rust_artifacts = args.directory / args.rust_package.name if args.rust_package else None
    wheels = sorted(args.directory.rglob("*.whl"))
    errors = [error for path in wheels for error in check_wheel(path, args.toolchain, path.parent == rust_artifacts)]
    # Package targeting deletes PackageInfo files for packages this run does not build.
    targeted = rust_artifacts and (args.directory / "PackageInfo" / f"{rust_artifacts.name}.json").is_file()
    if targeted and not any(path.parent == rust_artifacts for path in wheels):
        errors.append(f"No Rust wheels built for {rust_artifacts.name}")
    errors += [error for path in sorted(args.directory.rglob("*.tar.gz")) for error in check_sdist(path)]
    if errors:
        sys.exit("\n".join(errors))


if __name__ == "__main__":
    main()
