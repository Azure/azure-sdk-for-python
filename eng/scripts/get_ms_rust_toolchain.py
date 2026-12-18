#!/usr/bin/env python
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.

"""Read paired Rust pins without changing the checkout.

Uses only the standard library so it runs on the agent's default Python, without changing which
interpreter or virtual environment the calling job has selected.
"""

import argparse
from pathlib import Path
import re

_STRING = r"\"[^\"\\\n]*\"|'[^'\n]*'"
_COMMENT = r"(?:#.*)?"
_TABLE = re.compile(r"\[\s*toolchain\s*\]\s*" + _COMMENT)
_SETTING = re.compile(
    rf"([A-Za-z0-9_-]+)\s*=\s*(?:({_STRING})|\[((?:\s*(?:{_STRING})\s*,)*\s*(?:{_STRING})?\s*)\])\s*{_COMMENT}"
)


def parse_pin(path):
    """Parse the [toolchain] table of a rust-toolchain.toml file.

    Accepts only single-line string and string-array settings and fails on anything else, so an
    unexpected pin file can't be misread.
    """
    toolchain = None
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if toolchain is None:
            if not _TABLE.fullmatch(line):
                raise ValueError(f"{path}:{number}: expected [toolchain]")
            toolchain = {}
            continue
        setting = _SETTING.fullmatch(line)
        if not setting:
            raise ValueError(f"{path}:{number}: unsupported pin syntax: {line}")
        key, value, values = setting.groups()
        if key in toolchain:
            raise ValueError(f"{path}:{number}: duplicate setting {key!r}")
        toolchain[key] = value[1:-1] if value else [item[1:-1] for item in re.findall(_STRING, values)]
    if toolchain is None:
        raise ValueError(f"{path}: missing [toolchain]")
    return toolchain


def read_toolchain(directory):
    public = parse_pin(directory / "rust-toolchain.toml")
    internal = parse_pin(directory / "ms-rust-toolchain.toml")
    channel = internal.get("channel")
    if not isinstance(channel, str):
        raise ValueError(f"Expected a pinned ms-prod channel, got {channel!r}")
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
