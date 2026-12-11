#!/usr/bin/env python
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.

"""Reject source archives that select an internal Rust channel; never rewrite them."""

import argparse
from pathlib import Path, PurePosixPath
import tarfile

try:
    import tomllib
except ImportError:
    import tomli as tomllib


def check_sdists(directory):
    if not directory.is_dir():
        raise FileNotFoundError(f"Artifact directory does not exist: {directory}")
    for path in sorted(directory.rglob("*.tar.gz")):
        with tarfile.open(path, "r:gz") as archive:
            for member in archive:
                name = PurePosixPath(member.name)
                if len(name.parts) != 2 or name.name != "rust-toolchain.toml":
                    continue
                if not member.isfile():
                    raise ValueError(f"{path}: {member.name} must be a regular file")
                with archive.extractfile(member) as source:
                    channel = tomllib.loads(source.read().decode("utf-8"))["toolchain"]["channel"]
                if channel.startswith("ms-"):
                    raise ValueError(f"{path}: {member.name} selects internal Rust channel {channel!r}")
                print(f"{path.name}: public Rust channel {channel}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    check_sdists(parser.parse_args().directory)
