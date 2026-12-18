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


TOOLCHAIN_FILES = ("rust-toolchain", "rust-toolchain.toml")


def read_channel(name, content):
    """Return the channel a toolchain file selects, or None if it doesn't select one."""
    try:
        toolchain = tomllib.loads(content).get("toolchain")
    except tomllib.TOMLDecodeError:
        # rustup also accepts a legacy extensionless file containing only the channel name.
        lines = content.split()
        if name != "rust-toolchain" or len(lines) != 1:
            raise
        return lines[0]
    if not isinstance(toolchain, dict) or "channel" not in toolchain:
        return None
    channel = toolchain["channel"]
    if not isinstance(channel, str):
        raise ValueError(f"Rust toolchain channel must be a string, got {channel!r}")
    return channel


def check_sdists(directory):
    if not directory.is_dir():
        raise FileNotFoundError(f"Artifact directory does not exist: {directory}")
    for path in sorted(directory.rglob("*.tar.gz")):
        with tarfile.open(path, "r:gz") as archive:
            for member in archive:
                name = PurePosixPath(member.name).name
                if name not in TOOLCHAIN_FILES:
                    continue
                if not member.isfile():
                    raise ValueError(f"{path}: {member.name} must be a regular file")
                with archive.extractfile(member) as source:
                    channel = read_channel(name, source.read().decode("utf-8"))
                if channel is None:
                    print(f"{path.name}: {member.name} does not select a Rust channel")
                    continue
                if channel.startswith("ms-"):
                    raise ValueError(f"{path}: {member.name} selects internal Rust channel {channel!r}")
                print(f"{path.name}: {member.name} selects public Rust channel {channel}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    check_sdists(parser.parse_args().directory)
