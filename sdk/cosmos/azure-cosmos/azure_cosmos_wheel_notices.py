# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Build the wheel NOTICE from the selected Cargo sources and compiler notices."""

from __future__ import annotations

import hashlib
import html
import re
from collections import defaultdict
from pathlib import Path

_LICENSE = re.compile(r"^(?:licen[cs]e|copying)(?:[._-]|$)", re.I)
_NOTICE = re.compile(r"^(?:notice|copyright|third[-_ ]?party)(?:[._-]|$)", re.I)
_COPYRIGHT = re.compile(r"^\s*(?://|\*)?\s*(?:(?i:copyright)\s+(?:\([cC]\)\s+)?(?:©|\[?\d{4}|[A-Z][a-z])|©\s*\S)", re.M)

# These releases offer both licenses but supply no holder in their MIT text.
_APACHE = {
    "async-lock": "3.4.2",
    "concurrent-queue": "2.5.0",
    "dyn-clone": "1.0.20",
    "event-listener": "5.4.1",
    "event-listener-strategy": "0.5.4",
    "itoa": "1.0.18",
    "once_cell": "1.21.4",
    "pin-project": "1.1.13",
    "pin-project-lite": "0.2.17",
    "serde": "1.0.228",
    "serde_core": "1.0.228",
    "serde_json": "1.0.157",
}
_MICROSOFT = {
    "azure_core": "1.1.0",
    "azure_data_cosmos_driver": "1.1.1",
    "typespec": "1.1.0",
    "typespec_client_core": "1.1.0",
    **{
        f"azure_cosmos_queryplan_{suffix}": "0.2.6"
        for suffix in (
            "sys",
            "win_x64",
            "win_arm64",
            "linux_x64",
            "linux_arm64",
            "macos_arm64",
        )
    },
}
_HTTP_SOURCES = {"typespec": "status_code.rs", "typespec_client_core": "method.rs"}


def _read(path: Path) -> str:
    text = path.read_text(encoding="utf-8-sig").strip()
    if not text:
        raise ValueError(f"Empty attribution file: {path}")
    return text


def _microsoft(root: Path, name: str) -> list[str]:
    header = _read(root / "src" / "lib.rs").splitlines()[:2]
    if header != ["// Copyright (c) Microsoft Corporation. All rights reserved.", "// Licensed under the MIT License."]:
        raise ValueError(f"Review the Microsoft license header for {name}")
    texts = [_read(Path(__file__).with_name("LICENSE"))]
    if name in _HTTP_SOURCES:
        source = _read(root / "src" / "http" / _HTTP_SOURCES[name])
        # Both files carry the same upstream MIT notice before Microsoft's modifications.
        start = source.index("// The MIT License (MIT)")
        end = source.index("// Modifications:", start)
        notice = "\n".join(line.removeprefix("//").lstrip() for line in source[start:end].splitlines()).strip()
        if not _COPYRIGHT.search(notice) or not notice.endswith("SOFTWARE."):
            raise ValueError(f"Incomplete http_types notice for {name}")
        texts.append("http_types\n" + notice)
    return texts


def _crate_texts(root: Path, name: str, version: str, expression: str) -> list[str]:
    label = f"{name} {version}"
    if name in _MICROSOFT:
        if version != _MICROSOFT[name] or expression != "MIT":
            raise ValueError(f"Review the Microsoft notices for {label}")
        return _microsoft(root, name)

    paths = sorted(
        path
        for path in root.rglob("*")
        if (_LICENSE.match(path.name) or _NOTICE.match(path.name))
        and path.is_file()
        and not (name == "aws-lc-sys" and root / "aws-lc" in path.parents)
    )
    if not any(p.parent == root and _LICENSE.match(p.name) for p in paths):
        raise ValueError(f"No package license file for {label}")
    if any(not p.resolve().is_relative_to(root.resolve()) for p in paths):
        raise ValueError(f"Attribution file outside the package for {label}")
    if _APACHE.get(name) == version:
        if expression not in ("MIT OR Apache-2.0", "Apache-2.0 OR MIT") or root / "LICENSE-APACHE" not in paths:
            raise ValueError(f"Review the Apache-2.0 option for {label}")
        paths = [p for p in paths if p != root / "LICENSE-MIT"]
    texts = [_read(path) for path in paths]
    if name == "sync_wrapper":
        line = _read(root / "src" / "lib.rs").splitlines()[1].lstrip(" *")
        if not _COPYRIGHT.match(line):
            raise ValueError(f"Missing source copyright for {label}")
        texts.append(line)
    # The upstream MIT-only release has no copyright line. Keep its text as supplied.
    if not (_APACHE.get(name) == version or (name, version, expression) == ("zmij", "1.0.21", "MIT")):
        if not any(_COPYRIGHT.search(text) for text in texts):
            raise ValueError(f"Review copyright attribution for {label}")
    return texts


def _standard_library(docs: Path, page: str) -> list[str]:
    required = {
        ".",
        "library/backtrace",
        "library/std/src/sync/mpmc",
        "library/core/src/unicode/unicode_data.rs",
    }
    seen = set()
    holders = []
    # Rust nests the backtrace notice inside the root notice.
    for block in re.split(r"</?div\b[^>]*>", page):
        path = re.search(r"<b>File/Directory:</b>\s*<code>([^<]+)</code>", block)
        if not path or path[1].endswith("/fuchsia.rs"):
            continue
        if path[1] not in required:
            raise ValueError(f"Review the Rust library notice for {path[1]}")
        lines = re.findall(r"<b>Copyright:</b>\s*([^<]+)</p>", block)
        if not lines or not all(line.strip() for line in lines):
            raise ValueError(f"Missing Rust copyright for {path[1]}")
        seen.add(path[1])
        holders.extend("Copyright " + html.unescape(line) for line in lines)
    missing = required - seen
    if missing:
        raise ValueError(f"Missing Rust library notices: {', '.join(sorted(missing))}")
    return [
        "\n".join(dict.fromkeys(holders)),
        _read(docs / "licenses" / "Apache-2.0.txt"),
        _read(docs / "licenses" / "Unicode-3.0.txt"),
    ]


def _compiler_crate(page: str, name: str, version: str, sources: dict[str, Path]) -> list[str]:
    url = f'href="https://crates.io/crates/{name}/{version}"'
    for section in page.split("<h3>")[1:]:
        if url in section:
            texts = [html.unescape(t).strip() for t in re.findall(r"<pre>(.*?)</pre>", section, re.S)]
            if texts and all(texts):
                return texts
    # Rust 1.97 omits memchr from its notices. Only reuse the exact upstream 2.7.6 MIT text.
    if (name, version) == ("memchr", "2.7.6"):
        for ref, root in sources.items():
            if "#memchr@" in ref:
                data = (root / "LICENSE-MIT").read_bytes()
                if (
                    hashlib.sha256(data).hexdigest()
                    == "0f96a83840e146e43c0ec96a22ec1f392e0680e6c1226e6f3ba87e0740af850f"
                ):
                    return [data.decode("utf-8").strip()]
    raise ValueError(f"No matching compiler notice for {name} {version}")


def wheel_notice(bom: dict, sources: dict[str, Path], docs: Path) -> bytes:
    """Group identical texts and retain every component and version they cover."""
    page = _read(docs / "COPYRIGHT-library.html")
    dependencies = {d["ref"]: d["dependsOn"] for d in bom["dependencies"]}
    (std,) = [c["bom-ref"] for c in bom["components"] if c["bom-ref"].startswith("rust-std:")]
    groups = defaultdict(list)
    for component in sorted(bom["components"], key=lambda c: (c["name"], c["version"])):
        ref = component["bom-ref"]
        name, version = component["name"], component["version"]
        label = f"{name} {version}"
        if ref == std:
            texts = _standard_library(docs, page)
        elif name == "AWS-LC":
            (wrapper,) = [key for key, children in dependencies.items() if ref in children]
            texts = _crate_texts(sources[wrapper] / "aws-lc", name, version, "")
        elif ref in sources:
            (license_info,) = component["licenses"]
            expression = " ".join(license_info["expression"].split())
            texts = _crate_texts(sources[ref], name, version, expression)
        elif ref in dependencies[std]:
            texts = _compiler_crate(page, name, version, sources)
        else:
            raise ValueError(f"No matching Cargo source for {label}")
        for text in dict.fromkeys(texts):
            groups[text].append(label)
    sections = ["Third-party notices"]
    for text, labels in groups.items():
        sections.append("\n".join(labels) + "\n\n" + text)
    return ("\n\n" + "-" * 72 + "\n\n").join(sections).encode("utf-8") + b"\n"
