# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import importlib.util
from pathlib import Path

import pytest


_SECTIONS = {
    ".": "Rust developers",
    "library/backtrace": "Backtrace contributors",
    "library/core/src/unicode/unicode_data.rs": "Unicode contributors",
    "library/std/src/sync/mpmc": "Crossbeam contributors",
}


@pytest.fixture
def notices():
    path = Path(__file__).resolve().parents[2] / "azure_cosmos_wheel_notices.py"
    spec = importlib.util.spec_from_file_location("azure_cosmos_wheel_notices", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _component(name, version, ref):
    return {"name": name, "version": version, "bom-ref": ref, "licenses": [{"expression": "MIT"}]}


@pytest.fixture
def inventory(tmp_path):
    (tmp_path / "licenses").mkdir()
    for name in ("Apache-2.0", "Unicode-3.0"):
        (tmp_path / "licenses" / f"{name}.txt").write_text(name, encoding="utf-8")
    (tmp_path / "COPYRIGHT-library.html").write_text(
        "".join(
            f"<div><b>File/Directory:</b> <code>{path}</code><p><b>Copyright:</b> {holder}</p></div>"
            for path, holder in _SECTIONS.items()
        )
        + '<h3>linked</h3><a href="https://crates.io/crates/shared/1"></a><pre>One &amp; Two</pre>'
        '<h3>unused</h3><a href="https://crates.io/crates/shared/2"></a><pre>Unused version</pre>',
        encoding="utf-8",
    )
    return {
        "components": [_component("rust-std", "1", "rust-std:test"), _component("shared", "1", "shared@1")],
        "dependencies": [{"ref": "rust-std:test", "dependsOn": ["shared@1"]}],
    }


@pytest.mark.parametrize("missing", _SECTIONS)
def test_missing_standard_library_section_blocks_packaging(notices, inventory, tmp_path, missing):
    page = tmp_path / "COPYRIGHT-library.html"
    blocks = page.read_text(encoding="utf-8").split("</div>")
    page.write_text("</div>".join(b for b in blocks if f"<code>{missing}</code>" not in b), encoding="utf-8")
    with pytest.raises(ValueError, match="Missing Rust library notice") as error:
        notices.wheel_notice(inventory, {}, tmp_path)
    assert str(error.value).endswith(f": {missing}")


def test_nested_backtrace_notice_is_checked_separately(notices, inventory, tmp_path):
    page = tmp_path / "COPYRIGHT-library.html"
    nested = page.read_text(encoding="utf-8").replace("</div><div>", '<div class="exception">', 1)
    page.write_text(nested + "</div>", encoding="utf-8")
    text = notices.wheel_notice(inventory, {}, tmp_path).decode()
    assert "Rust developers" in text and "Backtrace contributors" in text
    page.write_text(nested.replace("<p><b>Copyright:</b> Backtrace contributors</p>", "") + "</div>", encoding="utf-8")
    with pytest.raises(ValueError, match="Missing Rust copyright for library/backtrace"):
        notices.wheel_notice(inventory, {}, tmp_path)


def test_notice_uses_exact_compiler_versions_and_separates_bundled_code(notices, inventory, tmp_path):
    source = tmp_path / "wrapper"
    bundled = source / "aws-lc"
    (bundled / "third_party").mkdir(parents=True)
    for root in (source, bundled):
        (root / "LICENSE").write_text("Copyright 2026 Example", encoding="utf-8")
    (bundled / "third_party" / "NOTICE").write_text("Additional terms", encoding="utf-8")
    inventory["components"].extend([_component("aws-lc-sys", "1", "wrapper"), _component("AWS-LC", "2", "native")])
    inventory["dependencies"].append({"ref": "wrapper", "dependsOn": ["native"]})
    sources = {"wrapper": source, "shared@2": tmp_path / "wrong-version"}
    text = notices.wheel_notice(inventory, sources, tmp_path).decode()
    assert all(holder in text for holder in _SECTIONS.values())
    assert "One & Two" in text and "Unused version" not in text
    assert text.count("Copyright 2026 Example") == 1
    assert "AWS-LC 2\naws-lc-sys 1" in text
    assert "AWS-LC 2\n\nAdditional terms" in text
    inventory["components"].reverse()
    assert notices.wheel_notice(inventory, sources, tmp_path).decode() == text


def test_no_license_or_unmatched_version_blocks_packaging(notices, inventory, tmp_path):
    inventory["components"].append(_component("extra", "1", "extra@1"))
    with pytest.raises(ValueError, match="No matching Cargo source for extra 1"):
        notices.wheel_notice(inventory, {"extra@2": tmp_path}, tmp_path)
    with pytest.raises(ValueError, match="No package license file"):
        notices.wheel_notice(inventory, {"extra@1": tmp_path}, tmp_path)
    (tmp_path / "LICENSE").write_text("Copyright [yyyy] [name of copyright owner]", encoding="utf-8")
    with pytest.raises(ValueError, match="Review copyright"):
        notices.wheel_notice(inventory, {"extra@1": tmp_path}, tmp_path)


def test_license_choice_is_limited_to_reviewed_versions(notices, tmp_path):
    (tmp_path / "LICENSE-MIT").write_text("MIT terms without owner", encoding="utf-8")
    (tmp_path / "LICENSE-APACHE").write_text("Apache terms", encoding="utf-8")
    assert notices._crate_texts(tmp_path, "serde", "1.0.228", "MIT OR Apache-2.0") == ["Apache terms"]
    with pytest.raises(ValueError, match="Review copyright"):
        notices._crate_texts(tmp_path, "serde", "1.0.229", "MIT OR Apache-2.0")
    (tmp_path / "LICENSE-APACHE").unlink()
    assert notices._crate_texts(tmp_path, "zmij", "1.0.21", "MIT") == ["MIT terms without owner"]


@pytest.mark.parametrize("line", ["// Copyright 2016 Example", "Copyright (c) [2021] [Example]"])
def test_preserves_supplied_copyright_format(notices, tmp_path, line):
    (tmp_path / "LICENSE").write_text(line, encoding="utf-8")
    assert notices._crate_texts(tmp_path, "example", "1", "MIT") == [line]
