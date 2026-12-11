#!/usr/bin/env python
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.

"""Read paired Rust pins without changing the checkout."""

import argparse
from pathlib import Path
import re

try:
    import tomllib
except ImportError:
    import tomli as tomllib


def read_toolchain(directory):
    with (directory / "rust-toolchain.toml").open("rb") as source:
        public = tomllib.load(source)["toolchain"]
    with (directory / "ms-rust-toolchain.toml").open("rb") as source:
        internal = tomllib.load(source)["toolchain"]
    channel = internal["channel"]
    match = re.fullmatch(r"ms-prod-(\d+\.\d+(?:\.\d+)?)", channel)
    if not match:
        raise ValueError(f"Expected a pinned ms-prod channel, got {channel!r}")
    version = match[1]
    public_version = public["channel"]
    public_pins = (version, version + ".0") if version.count(".") == 1 else (version,)
    if public_version not in public_pins:
        raise ValueError(f"Public Rust {public_version!r} does not match {channel!r}")
    for setting in ("profile", "components", "targets"):
        if public.get(setting) != internal.get(setting):
            raise ValueError(f"Rust toolchain {setting} must match in both pin files")
    for setting in ("components", "targets"):
        values = internal.get(setting, [])
        if not isinstance(values, list) or not all(
            isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9_-]+", value) for value in values
        ):
            raise ValueError(f"Invalid Rust toolchain {setting}: {values!r}")
    return internal


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--pipeline", action="store_true")
    parser.add_argument("--additional-targets", default="")
    args = parser.parse_args()
    toolchain = read_toolchain(args.directory)
    if args.pipeline:
        targets = [*toolchain.get("targets", []), *args.additional_targets.split()]
        for name, value in (
            ("MsRustChannel", toolchain["channel"]),
            ("MsRustComponents", " ".join(toolchain.get("components", []))),
            ("MsRustTargets", " ".join(dict.fromkeys(targets))),
        ):
            print(f"##vso[task.setvariable variable={name}]{value}")
    else:
        print(toolchain["channel"])


if __name__ == "__main__":
    main()
