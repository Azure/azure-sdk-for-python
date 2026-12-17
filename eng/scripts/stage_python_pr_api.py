"""Prepare Markdown reports for the GitHub PR Artifacts tab."""

import argparse
import hashlib
import re
import textwrap
from pathlib import Path


def stage_reports(source: Path, destination: Path) -> None:
    snapshots = sorted(source.glob("*/api.md"))
    if not snapshots:
        print("No generated Python API snapshots to stage.")
        return

    destination.mkdir()
    for api_path in snapshots:
        package = api_path.parent.name
        api = api_path.read_bytes()
        metadata = api_path.with_name("api.metadata.yml").read_text(encoding="utf-8-sig")
        digest = hashlib.sha256(api).hexdigest()
        if not api.strip() or not re.search(rf"^apiHash: {digest}$", metadata, re.MULTILINE):
            raise ValueError(f"{package}: empty API snapshot or api.metadata.yml hash mismatch")

        report = (
            f"## api.metadata.yml\n\n{textwrap.indent(metadata.rstrip(), '    ')}\n\n"
            f"## api.md\n\n{api.decode('utf-8-sig')}"
        )
        (destination / f"{package}.md").write_text(report, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    stage_reports(args.source, args.destination)
