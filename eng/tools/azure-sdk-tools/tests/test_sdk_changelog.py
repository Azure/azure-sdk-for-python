import pytest
from unittest.mock import patch
from pathlib import Path
import json
import tempfile
import shutil
import multiprocessing
import sys

from packaging_tools.sdk_changelog import main as changelog_main
from packaging_tools.sdk_changelog import generate_main
from packaging_tools.sdk_changelog import trim_changelog_if_needed
from packaging_tools.sdk_changelog import update_api_versions_in_changelog


@pytest.mark.parametrize(
    "api_versions, expected",
    [
        ({"Microsoft.Test": "2026-01-01-preview"}, "Microsoft.Test: `2026-01-01-preview`"),
        (
            {"Gallery": "2025-12-03", "Compute": "2026-03-01", "Disk": "2026-03-02"},
            "Compute: `2026-03-01`, Disk: `2026-03-02`, Gallery: `2025-12-03`",
        ),
    ],
)
@pytest.mark.parametrize("indent", ["", "  "])
def test_api_versions_are_first_feature_and_preserve_history(tmp_path, api_versions, expected, indent):
    history = "## 1.0.0 (2026-01-01)\n\n### Features Added\n\n- Package API versions: Old: `2025-01-01`.\n"
    (tmp_path / "_metadata.json").write_text(json.dumps({"apiVersions": api_versions, "apiVersion": "ignored"}))
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text(
        "# Release History\n\n## 1.0.1 (Unreleased)\n\n"
        "> Existing warning.\n\n### Bugs Fixed\n\n- Fixed a bug.\n\n"
        f"### Features Added\n\n{indent}- Existing feature.\n\n"
        f"{indent}  - Nested feature.\n\n"
        "- Package API versions: Stale: `2024-01-01`.\n\n" + history
    )

    update_api_versions_in_changelog(tmp_path, "1.0.1")
    updated = changelog.read_text()
    update_api_versions_in_changelog(tmp_path, "1.0.1")

    assert changelog.read_text() == updated
    assert f"### Features Added\n\n{indent}- Package API versions: {expected}.\n{indent}- Existing feature." in updated
    assert f"{indent}  - Nested feature.\n" in updated
    assert "Stale:" not in updated
    assert "> Existing warning.\n\n### Bugs Fixed\n\n- Fixed a bug." in updated
    assert updated.endswith(history)


@pytest.mark.parametrize(
    "release, indent",
    [
        ("\n### Bugs Fixed\n\n- Fixed a bug.\n\n", ""),
        ("\n### Other Changes\n\n  - Initial version\n", "  "),
        ("\n> Existing warning.\n", "  "),
        ("", "  "),
        ("\n### Features Added", "  "),
        ("\n### Features Added\n\n### Bugs Fixed\n\n  - Fixed a bug.\n", "  "),
    ],
)
def test_api_versions_create_features_section(tmp_path, release, indent):
    (tmp_path / "_metadata.json").write_text(json.dumps({"apiVersions": {"Test": "v1"}}))
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text("# Release History\n\n## 1.0.0b1 (Unreleased)\n" + release)

    update_api_versions_in_changelog(tmp_path, "1.0.0b1")

    updated = changelog.read_text()
    features = updated.split("### Features Added", 1)[1]
    assert features.lstrip().startswith("- Package API versions: Test: `v1`.\n")
    assert f"\n{indent}- Package API versions: Test: `v1`.\n" in features
    assert updated.count("### Features Added") == 1
    if "### Bugs Fixed" in release:
        assert updated.index("### Features Added") < updated.index("### Bugs Fixed")
        assert "- Fixed a bug." in updated
    if "Initial version" in release:
        assert "- Initial version" in updated
    if "Existing warning" in release:
        assert "> Existing warning." in updated


@pytest.mark.parametrize(
    "metadata",
    [
        None,
        "{",
        "[]",
        '{"apiVersion": "2026-01-01"}',
        '{"apiVersions": {}}',
        '{"apiVersions": []}',
        '{"apiVersions": {"Test": null}}',
        '{"apiVersions": {"Test": ""}}',
        '{"apiVersions": {"": "2026-01-01"}}',
        '{"apiVersions": {"Test": "2026-01-01\\ninvalid"}}',
    ],
)
def test_invalid_api_versions_leave_changelog_unchanged(tmp_path, metadata, caplog):
    if metadata is not None:
        (tmp_path / "_metadata.json").write_text(metadata)
    changelog = tmp_path / "CHANGELOG.md"
    original = "# Release History\n\n## 1.0.0 (Unreleased)\n\n### Features Added\n\n- Existing feature.\n"
    changelog.write_text(original)

    update_api_versions_in_changelog(tmp_path, "1.0.0")

    assert changelog.read_text() == original
    assert "Skip API-version disclosure" in caplog.text


@pytest.mark.parametrize(
    "content",
    [
        None,
        "# Release History\n",
        "## 2.0.0 (Unreleased)\n\n## 1.0.0 (2026-01-01)\n",
    ],
)
def test_api_versions_do_not_update_missing_or_historical_release(tmp_path, content, caplog):
    (tmp_path / "_metadata.json").write_text(json.dumps({"apiVersions": {"Test": "v1"}}))
    changelog = tmp_path / "CHANGELOG.md"
    if content is not None:
        changelog.write_text(content)

    update_api_versions_in_changelog(tmp_path, "1.0.0")

    assert (changelog.read_text() if changelog.exists() else None) == content
    assert "Skip API-version disclosure" in caplog.text


@pytest.fixture
def temp_package():
    temp_dir = tempfile.mkdtemp()
    package_path = Path(temp_dir)
    changelog_path = package_path / "CHANGELOG.md"
    with open(changelog_path, "w") as f:
        f.write("# Release History\n\n")

    yield package_path, changelog_path

    shutil.rmtree(temp_dir)


@pytest.fixture
def temp_arm_package():
    temp_dir = tempfile.mkdtemp()
    package_path = Path(temp_dir) / "azure-mgmt-test"
    package_path.mkdir(parents=True, exist_ok=True)
    changelog_path = package_path / "CHANGELOG.md"
    with open(changelog_path, "w") as f:
        f.write("# Release History\n\n")

    yield package_path, changelog_path

    shutil.rmtree(temp_dir)


@patch("packaging_tools.sdk_changelog.get_changelog_content")
def test_update_changelog_new_version(mock_get_changelog_content, temp_package):
    package_path, changelog_path = temp_package
    mock_get_changelog_content.return_value = ("### Features\n\n- New feature", "1.0.0")

    changelog_main(package_path)

    with open(changelog_path, "r") as f:
        content = f.read()

    assert "## 0.0.0 (UnReleased)" in content
    assert "### Features\n\n- New feature" in content


@patch("packaging_tools.sdk_changelog.get_changelog_content")
def test_update_changelog_initial_version(mock_get_changelog_content, temp_package):
    package_path, changelog_path = temp_package
    mock_get_changelog_content.return_value = ("", None)

    changelog_main(package_path)

    with open(changelog_path, "r") as f:
        content = f.read()

    assert "## 0.0.0 (UnReleased)" in content
    assert "- Initial version" in content


def test_changelog_error_log_for_arm_sdk(monkeypatch, temp_arm_package):
    package_path, _ = temp_arm_package
    log_level = None
    called = False

    def mock_get_changelog_content(*args, **kwargs):
        return ("", None)

    def mock_log_failed_message(message: str, enable_log_error: bool):
        nonlocal log_level, called
        called = True
        log_level = enable_log_error

    monkeypatch.setattr("packaging_tools.sdk_changelog.get_changelog_content", mock_get_changelog_content)
    monkeypatch.setattr("packaging_tools.sdk_changelog.log_failed_message", mock_log_failed_message)
    changelog_main(package_path)

    assert called
    assert (
        log_level is True
    ), "Expected error log to be enabled for invalid changelog content in ARM SDK if not in pipeline"


def test_valid_changelog_no_log_for_arm_sdk(monkeypatch, temp_arm_package):
    package_path, _ = temp_arm_package
    log_level = None
    called = False

    def mock_get_changelog_content(*args, **kwargs):
        return ("### Features Added", None)

    def mock_log_failed_message(message: str, enable_log_error: bool):
        nonlocal log_level, called
        called = True
        log_level = enable_log_error

    monkeypatch.setattr("packaging_tools.sdk_changelog.get_changelog_content", mock_get_changelog_content)
    monkeypatch.setattr("packaging_tools.sdk_changelog.log_failed_message", mock_log_failed_message)
    changelog_main(package_path)

    assert not called
    assert log_level is None, "Expected no error log for valid changelog content in ARM SDK"


def test_changelog_warning_log_for_arm_sdk(monkeypatch, temp_arm_package):
    package_path, _ = temp_arm_package
    log_level = None
    called = False

    def mock_get_changelog_content(*args, **kwargs):
        return ("", "3.0.0")

    def mock_log_failed_message(message: str, enable_log_error: bool):
        nonlocal log_level, called
        called = True
        log_level = enable_log_error

    monkeypatch.setattr("packaging_tools.sdk_changelog.get_changelog_content", mock_get_changelog_content)
    monkeypatch.setattr("packaging_tools.sdk_changelog.log_failed_message", mock_log_failed_message)
    package_result = {"test": True}
    changelog_main(package_path, package_result=package_result)

    changelog = package_result.get("changelog") or {}
    assert isinstance(changelog, dict), "Expected changelog entry in package_result for ARM SDK"
    assert changelog.get("content") == "", "Expected no changelog content in package_result for ARM SDK"
    assert changelog.get("hasBreakingChange") is False
    assert changelog.get("breakingChangeItems") == []
    assert package_result.get("version") == "3.0.0"

    assert called
    assert (
        log_level is False
    ), "Expected warning log to be enabled for invalid changelog content in ARM SDK if in pipeline"


def test_invalid_changelog_no_log_for_non_arm_sdk(monkeypatch, temp_package):
    package_path, _ = temp_package
    log_level = None
    called = False

    def mock_get_changelog_content(*args, **kwargs):
        return ("", None)

    def mock_log_failed_message(message: str, enable_log_error: bool):
        nonlocal log_level, called
        called = True
        log_level = enable_log_error

    monkeypatch.setattr("packaging_tools.sdk_changelog.get_changelog_content", mock_get_changelog_content)
    monkeypatch.setattr("packaging_tools.sdk_changelog.log_failed_message", mock_log_failed_message)
    changelog_main(package_path)

    assert not called
    assert log_level is None, "Expected no error log for invalid changelog content in data-plane SDK"


@patch("packaging_tools.sdk_changelog.get_changelog_content")
def test_timeout_forwarded_to_get_changelog_content(mock_get_changelog_content, temp_package):
    package_path, _ = temp_package
    mock_get_changelog_content.return_value = ("### Features Added\n\n- New feature", "1.0.0")

    changelog_main(package_path, timeout=60)

    mock_get_changelog_content.assert_called_once()
    _, kwargs = mock_get_changelog_content.call_args
    assert kwargs["timeout"] == 60


@patch("packaging_tools.sdk_changelog.get_changelog_content")
def test_timeout_default_is_900(mock_get_changelog_content, temp_package):
    package_path, _ = temp_package
    mock_get_changelog_content.return_value = ("### Features Added\n\n- New feature", "1.0.0")

    changelog_main(package_path)

    mock_get_changelog_content.assert_called_once()
    _, kwargs = mock_get_changelog_content.call_args
    assert kwargs["timeout"] == 900


@patch("pypi_tools.pypi.PyPIClient.project", return_value={"releases": {"1.2.3": [{}]}})
@patch("packaging_tools.sdk_changelog.get_changelog_content")
def test_output_json_detector_mode_breaking(mock_get_changelog_content, mock_project, temp_arm_package):
    package_path, changelog_path = temp_arm_package
    md_output = "### Features Added\n\n  - foo\n\n### Breaking Changes\n\n  - dropped bar\n"
    mock_get_changelog_content.return_value = (md_output, "1.2.3")
    output_json = package_path / "changes.json"

    changelog_main(package_path, output_json=output_json)

    # JSON output is written with the expected shape
    assert output_json.exists()
    with open(output_json, "r", encoding="utf-8") as f:
        result = json.load(f)
    assert result["changes"] == md_output
    assert result["hasBreakingChange"] is True
    assert "breakingChangeItems" not in result

    # CHANGELOG.md must NOT be modified in detector mode
    with open(changelog_path, "r") as f:
        assert f.read() == "# Release History\n\n"


@patch("packaging_tools.sdk_changelog.get_changelog_content")
def test_output_json_detector_mode_no_breaking(mock_get_changelog_content, temp_arm_package):
    package_path, changelog_path = temp_arm_package
    md_output = "### Features Added\n\n  - only feature\n"
    mock_get_changelog_content.return_value = (md_output, "1.0.0")
    output_json = package_path / "nested" / "changes.json"

    changelog_main(package_path, output_json=output_json)

    # Nested output directory is created and JSON written
    assert output_json.exists()
    with open(output_json, "r", encoding="utf-8") as f:
        result = json.load(f)
    assert result["changes"] == md_output
    assert result["hasBreakingChange"] is False
    assert "breakingChangeItems" not in result

    # CHANGELOG.md must NOT be modified in detector mode
    with open(changelog_path, "r") as f:
        assert f.read() == "# Release History\n\n"


@pytest.mark.parametrize(
    "error", [RuntimeError("comparison failed"), multiprocessing.TimeoutError("comparison timed out")]
)
@pytest.mark.parametrize("package_result", [{}, {"tagIsStable": True}])
def test_detector_propagates_worker_failure_without_success_report(temp_arm_package, error, package_result):
    package_path, changelog = temp_arm_package
    original = changelog.read_bytes()
    output = package_path / "changes.json"
    output.write_text('{"changes": "", "hasBreakingChange": false}')
    for name in ("stable.json", "current.json"):
        (package_path / name).write_text("{}")

    with (
        patch("packaging_tools.sdk_changelog.judge_tag_preview", return_value=False),
        patch("packaging_tools.sdk_changelog.get_version_info", return_value=("1.0.0", "1.0.0")) as versions,
        patch("packaging_tools.sdk_changelog.execute_func_with_timeout", side_effect=error),
        pytest.raises(type(error), match=str(error)),
    ):
        changelog_main(package_path, package_result=package_result.copy(), output_json=output)

    versions.assert_called_once_with(package_path.name, True, raise_on_error=True)
    assert not output.exists()
    assert not (package_path / "stable.json").exists()
    assert not (package_path / "current.json").exists()
    assert changelog.read_bytes() == original


@pytest.mark.parametrize(
    "error", [RuntimeError("comparison failed"), multiprocessing.TimeoutError("comparison timed out")]
)
def test_pipeline_keeps_worker_failure_as_warning(temp_arm_package, error, caplog):
    package_path, changelog = temp_arm_package
    package_result = {"tagIsStable": True}
    with (
        patch("packaging_tools.sdk_changelog.get_version_info", return_value=("1.0.0", "1.0.0")) as versions,
        patch("packaging_tools.sdk_changelog.execute_func_with_timeout", side_effect=error),
    ):
        changelog_main(package_path, package_result=package_result)

    versions.assert_called_once_with(package_path.name, True)
    assert "You need to write it manually" in package_result["changelog"]["content"]
    assert package_result["changelog"]["content"] in changelog.read_text()
    assert package_result["changelog"]["hasBreakingChange"] is False
    assert package_result["version"] == "1.0.0"
    assert not any(record.levelname == "ERROR" for record in caplog.records)


@pytest.mark.parametrize("package_name, enable_changelog", [("azure-example", True), ("azure-mgmt-example", False)])
def test_detector_rejects_skipped_checks(tmp_path, package_name, enable_changelog):
    package = tmp_path / package_name
    package.mkdir()
    output = tmp_path / "changes.json"
    with pytest.raises(ValueError, match="not supported|disabled"):
        changelog_main(package, enable_changelog=enable_changelog, output_json=output)
    assert not output.exists()


def test_detector_accepts_completed_empty_comparison(temp_arm_package):
    package_path, changelog = temp_arm_package
    original = changelog.read_bytes()
    output = package_path / "changes.json"
    with (
        patch("packaging_tools.sdk_changelog.judge_tag_preview", return_value=False),
        patch("packaging_tools.sdk_changelog.get_version_info", return_value=("1.0.0", "1.0.0")),
        patch("packaging_tools.sdk_changelog.execute_func_with_timeout", return_value=""),
    ):
        changelog_main(package_path, output_json=output)
    assert json.loads(output.read_text()) == {"changes": "", "hasBreakingChange": False}
    assert changelog.read_bytes() == original


def test_detector_initial_release_runs_in_worker(temp_arm_package):
    import logging

    package_path, changelog = temp_arm_package
    output = package_path / "changes.json"
    original = changelog.read_bytes()
    initial_log_level = logging.getLogger().level
    with (
        patch("packaging_tools.sdk_changelog.judge_tag_preview", return_value=False),
        patch("packaging_tools.sdk_changelog.get_version_info", return_value=("", "")),
    ):
        changelog_main(package_path, output_json=output, timeout=30)
    assert json.loads(output.read_text()) == {
        "changes": "### Other Changes\n\n  - Initial version",
        "hasBreakingChange": False,
    }
    assert changelog.read_bytes() == original
    assert logging.getLogger().level == initial_log_level


def test_detector_does_not_publish_partial_json(temp_arm_package):
    package_path, changelog = temp_arm_package
    output = package_path / "changes.json"
    original = changelog.read_bytes()

    def failed_write(result, stream, **kwargs):
        stream.write('{"changes":')
        raise OSError("disk full")

    with (
        patch("packaging_tools.sdk_changelog.get_changelog_content", return_value=("", "1.0.0")),
        patch("packaging_tools.sdk_changelog.json.dump", side_effect=failed_write),
        pytest.raises(OSError, match="disk full"),
    ):
        changelog_main(package_path, output_json=output)
    assert not output.exists()
    assert not list(package_path.glob(".changes.json.*"))
    assert changelog.read_bytes() == original


@pytest.mark.parametrize("name", ["CHANGELOG.md", "stable.json", "current.json"])
def test_detector_does_not_overwrite_changelog_inputs(temp_arm_package, name):
    package_path, _ = temp_arm_package
    output = package_path / name
    output.write_text("original input")
    with pytest.raises(ValueError, match="must not overwrite"):
        changelog_main(package_path, output_json=output)
    assert output.read_text() == "original input"


def test_detector_cli_logs_traceback_and_exits_nonzero(temp_arm_package, monkeypatch, caplog):
    package, _ = temp_arm_package
    monkeypatch.setattr(
        sys, "argv", ["sdk_changelog", "--package-path", str(package), "--output-json", str(package / "out.json")]
    )
    with patch("packaging_tools.sdk_changelog.main", side_effect=RuntimeError("comparison failed")):
        with pytest.raises(SystemExit) as failure:
            generate_main()
    assert failure.value.code == 1
    assert any(record.exc_info and "SDK change detection failed" in record.message for record in caplog.records)
    assert "RuntimeError: comparison failed" in caplog.text


@pytest.mark.parametrize("tag_is_stable", [False, True], ids=["preview-target", "stable-target"])
@pytest.mark.parametrize(
    "releases, expected_breaking",
    [
        pytest.param(
            {"1.0.0b1": [{}], "1.0.0rc1": [{}], "1.0.0.dev1": [{}]},
            False,
            id="preview-only",
        ),
        pytest.param({}, False, id="unpublished"),
        pytest.param(
            {"0.0.0": [{}], "0.0.0b1": [{}], "1.0.0b1": [{}]},
            False,
            id="placeholder-only-stable",
        ),
        pytest.param({"1.0.0": [], "1.0.0b1": [{}]}, False, id="stable-without-files"),
        pytest.param({"1.0.0": [{}], "2.0.0b1": [{}]}, True, id="prior-ga"),
        pytest.param({"1.0.0": [{"yanked": True}], "2.0.0b1": [{}]}, True, id="yanked-prior-ga"),
        pytest.param({"1.0.0.post1": [{}]}, True, id="stable-post-release"),
    ],
)
def test_breaking_change_reporting_uses_published_ga_history(
    temp_arm_package, tag_is_stable, releases, expected_breaking
):
    package_path, changelog_path = temp_arm_package
    md_output = "### Features Added\n\n  - foo\n\n### Breaking Changes\n\n  - dropped bar\n"
    package_result = {"tagIsStable": tag_is_stable}
    output_json = package_path / "changes.json"

    with (
        patch("packaging_tools.sdk_changelog.get_changelog_content", return_value=(md_output, "1.0.0b1")),
        patch("pypi_tools.pypi.PyPIClient") as mock_client,
    ):
        mock_client.return_value.project.return_value = {"releases": releases}

        changelog_main(package_path, package_result=package_result, output_json=output_json)

        mock_client.assert_called_once_with(force_pypi=True)
        mock_client.return_value.project.assert_called_once_with(package_path.name)

    assert package_result["changelog"] == {
        "content": md_output,
        "hasBreakingChange": expected_breaking,
        "breakingChangeItems": ["dropped bar"],
    }
    assert package_result["version"] == "1.0.0b1"
    assert json.loads(output_json.read_text(encoding="utf-8")) == {
        "changes": md_output,
        "hasBreakingChange": expected_breaking,
    }
    assert changelog_path.read_text() == "# Release History\n\n"


@pytest.mark.parametrize(
    "project",
    [{}, {"releases": None}, {"releases": {"invalid-version": [{}]}}],
    ids=["missing-release-history", "invalid-release-history", "invalid-version"],
)
def test_unknown_release_history_preserves_breaking_change_reporting(temp_arm_package, project, caplog):
    package_path, _ = temp_arm_package
    md_output = "### Breaking Changes\n\n  - dropped bar\n"
    package_result = {"tagIsStable": True}
    output_json = package_path / "changes.json"

    with (
        patch("packaging_tools.sdk_changelog.get_changelog_content", return_value=(md_output, "1.0.0b1")),
        patch("pypi_tools.pypi.PyPIClient.project", return_value=project),
    ):
        changelog_main(package_path, package_result=package_result, output_json=output_json)

    assert package_result["changelog"]["hasBreakingChange"] is True
    assert package_result["changelog"]["content"] == md_output
    assert json.loads(output_json.read_text()) == {"changes": md_output, "hasBreakingChange": True}
    assert "keeping breaking-change reporting enabled" in caplog.text


def test_release_history_lookup_failure_preserves_breaking_change_reporting(temp_arm_package, caplog):
    package_path, _ = temp_arm_package
    md_output = "### Breaking Changes\n\n  - dropped bar\n"
    package_result = {"tagIsStable": True}
    output_json = package_path / "changes.json"

    with (
        patch("packaging_tools.sdk_changelog.get_changelog_content", return_value=(md_output, "1.0.0b1")),
        patch("pypi_tools.pypi.PyPIClient.project", side_effect=RuntimeError("PyPI unavailable")),
    ):
        changelog_main(package_path, package_result=package_result, output_json=output_json)

    assert package_result["changelog"]["hasBreakingChange"] is True
    assert package_result["changelog"]["breakingChangeItems"] == ["dropped bar"]
    assert json.loads(output_json.read_text()) == {"changes": md_output, "hasBreakingChange": True}
    assert "PyPI unavailable" in caplog.text
    assert "keeping breaking-change reporting enabled" in caplog.text


def test_pre_ga_changelog_preserves_breaking_change_details(temp_arm_package):
    package_path, changelog_path = temp_arm_package
    md_output = "### Breaking Changes\n\n  - dropped bar\n"
    package_result = {"tagIsStable": True}

    with (
        patch("packaging_tools.sdk_changelog.get_changelog_content", return_value=(md_output, "1.0.0b1")),
        patch("pypi_tools.pypi.PyPIClient.project", return_value={"releases": {"1.0.0b1": [{}]}}),
    ):
        changelog_main(package_path, package_result=package_result)

    assert package_result["changelog"]["hasBreakingChange"] is False
    assert package_result["changelog"]["breakingChangeItems"] == ["dropped bar"]
    assert md_output in changelog_path.read_text()


def test_non_breaking_changes_do_not_query_release_history(temp_arm_package):
    package_path, _ = temp_arm_package
    md_output = "### Features Added\n\n  - new feature\n"
    package_result = {"tagIsStable": True}
    output_json = package_path / "changes.json"

    with (
        patch("packaging_tools.sdk_changelog.get_changelog_content", return_value=(md_output, "1.0.0")),
        patch("pypi_tools.pypi.PyPIClient") as mock_client,
    ):
        changelog_main(package_path, package_result=package_result, output_json=output_json)

        mock_client.assert_not_called()

    assert package_result["changelog"]["hasBreakingChange"] is False
    assert package_result["changelog"]["breakingChangeItems"] == []
    assert json.loads(output_json.read_text()) == {"changes": md_output, "hasBreakingChange": False}


def _make_changelog(num_versions: int, body_per_version: str = "  - some change\n") -> str:
    lines = ["# Release History\n", "\n"]
    # Newest version first (highest number), matching real CHANGELOG ordering.
    for v in range(num_versions, 0, -1):
        lines.append(f"## {v}.0.0 (2024-01-01)\n")
        lines.append("\n")
        lines.append("### Features Added\n")
        lines.append("\n")
        lines.append(body_per_version)
        lines.append("\n")
    return "".join(lines)


def _version_headers(content: str) -> list[str]:
    import re

    header_re = re.compile(r"^##\s+\S+")
    return [line.split()[1] for line in content.splitlines() if header_re.match(line)]


def test_trim_changelog_when_over_limit(temp_arm_package):
    package_path, changelog_path = temp_arm_package
    # 10 sizeable version entries so the file is well over the tiny limit.
    with open(changelog_path, "w") as f:
        f.write(_make_changelog(10, body_per_version="  - " + "x" * 400 + "\n"))

    # Trigger at 2048, but cut down toward an explicit 1024 target.
    trimmed = trim_changelog_if_needed(package_path, size_limit=2048, trim_target=1024)

    assert trimmed is True
    content = changelog_path.read_text(encoding="utf-8")

    # min-keep forces keeping the newest entries even past the 1024 target, but never past the
    # hard 2048 limit. Each entry is ~450 bytes, so 4 entries exceed the limit and it settles on 3.
    assert len(content.encode("utf-8")) <= 2048
    assert content.startswith("# Release History\n")

    kept = _version_headers(content)
    # Newest entry is always kept; the oldest ones are completely removed.
    assert "10.0.0" in kept
    assert "1.0.0" not in kept
    # The note references exactly the oldest kept version.
    oldest_kept = kept[-1]
    assert f"> Changelog entries prior to {oldest_kept} were removed" in content
    assert f"https://pypi.org/project/azure-mgmt-test/{oldest_kept}/" in content
    assert content.count("> Changelog entries prior to") == 1


def test_trim_changelog_target_defaults_to_half_limit(temp_arm_package):
    # When trim_target is not given it defaults to half of size_limit, leaving headroom below the
    # trigger limit so the file is not immediately re-trimmed on the next release.
    package_path, changelog_path = temp_arm_package
    with open(changelog_path, "w") as f:
        f.write(_make_changelog(20, body_per_version="  - " + "x" * 200 + "\n"))

    trimmed = trim_changelog_if_needed(package_path, size_limit=4096)

    assert trimmed is True
    content = changelog_path.read_text(encoding="utf-8")
    # Cut to under half the limit (the default target), not merely under the limit. Here the
    # target keeps more than the 4-entry minimum, so min-keep does not raise the size.
    assert len(content.encode("utf-8")) <= 4096 // 2


def test_trim_changelog_keeps_min_entries_past_target(temp_arm_package):
    # Even when the target would keep fewer, at least CHANGELOG_MIN_KEEP_ENTRIES (4) newest entries
    # are retained -- as long as they still fit under the hard size_limit.
    package_path, changelog_path = temp_arm_package
    # Each entry is large enough that only 1 fits under the 4096 target, but 4 fit under 16 KB.
    with open(changelog_path, "w") as f:
        f.write(_make_changelog(10, body_per_version="  - " + "x" * 3000 + "\n"))

    trimmed = trim_changelog_if_needed(package_path, size_limit=16 * 1024, trim_target=4096)

    assert trimmed is True
    content = changelog_path.read_text(encoding="utf-8")
    kept = _version_headers(content)
    # min-keep wins over the small target: exactly the 4 newest entries are kept.
    assert kept == ["10.0.0", "9.0.0", "8.0.0", "7.0.0"]
    assert len(content.encode("utf-8")) <= 16 * 1024


def test_trim_changelog_noop_when_under_limit(temp_arm_package):
    package_path, changelog_path = temp_arm_package
    original = _make_changelog(6)
    with open(changelog_path, "w") as f:
        f.write(original)

    trimmed = trim_changelog_if_needed(package_path, size_limit=1024 * 1024)

    assert trimmed is False
    with open(changelog_path, "r") as f:
        assert f.read() == original


def test_trim_changelog_skips_when_single_entry(temp_arm_package):
    # With only one version entry there is nothing to trim, even if it is over the limit.
    package_path, changelog_path = temp_arm_package
    original = _make_changelog(1, body_per_version="  - " + "x" * 2000 + "\n")
    with open(changelog_path, "w") as f:
        f.write(original)

    trimmed = trim_changelog_if_needed(package_path, size_limit=1024)

    assert trimmed is False
    with open(changelog_path, "r") as f:
        assert f.read() == original


def test_trim_changelog_idempotent(temp_arm_package):
    package_path, changelog_path = temp_arm_package
    with open(changelog_path, "w") as f:
        f.write(_make_changelog(10, body_per_version="  - " + "x" * 400 + "\n"))

    assert trim_changelog_if_needed(package_path, size_limit=2048) is True
    with open(changelog_path, "r") as f:
        first = f.read()

    # Second run: file is now under the limit, so nothing changes and the note is not duplicated.
    trim_changelog_if_needed(package_path, size_limit=2048)
    with open(changelog_path, "r") as f:
        second = f.read()

    assert first == second
    assert second.count("> Changelog entries prior to") == 1


def test_trim_changelog_preserves_note_when_single_entry(temp_arm_package):
    # A large file that already has a trim note but now has a single version entry and is still
    # over the limit must keep its note (regression for destructive no-op mutation).
    package_path, changelog_path = temp_arm_package
    changelog = _make_changelog(1, body_per_version="  - " + "x" * 2000 + "\n")
    note = (
        "> Changelog entries prior to 1.0.0 were removed to reduce file size. "
        "See https://pypi.org/project/azure-mgmt-test/1.0.0/ for the older history.\n"
    )
    original = changelog + "\n" + note
    with open(changelog_path, "w") as f:
        f.write(original)

    trimmed = trim_changelog_if_needed(package_path, size_limit=1024)

    assert trimmed is False
    with open(changelog_path, "r") as f:
        content = f.read()
    assert content == original
    assert note in content


def test_trim_changelog_note_ignores_unreleased_placeholder(temp_arm_package):
    package_path, changelog_path = temp_arm_package
    changelog = _make_changelog(5, body_per_version="  - " + "x" * 200 + "\n")
    placeholder = "## 0.0.0 (UnReleased)\n" "\n" "### Features Added\n" "\n" f"  - {'x' * 2000}\n" "\n"
    changelog_path.write_text(changelog.replace("\n\n", f"\n\n{placeholder}", 1), encoding="utf-8")

    trimmed = trim_changelog_if_needed(package_path, size_limit=2300, trim_target=1024)

    assert trimmed is True
    content = changelog_path.read_text(encoding="utf-8")
    assert "## 0.0.0 (UnReleased)" in content
    assert "> Changelog entries prior to 0.0.0 were removed" not in content
    assert "> Changelog entries prior to 5.0.0 were removed" in content


def _assert_real_changelog_trim(tmp_path, package_name, newest, oldest, kept_count):
    # Real-world fixtures (~210 KB) trigger trimming (over the 128 KB limit). Trimming aims for the
    # 64 KB target but always keeps at least CHANGELOG_MIN_KEEP_ENTRIES (4) newest entries for
    # usefulness -- unless keeping 4 would exceed the 128 KB hard limit, in which case only as many
    # as fit are kept. The expected trimmed output is checked in for easy review.
    data_dir = Path(__file__).parent / "data"
    fixture = data_dir / f"{package_name}-CHANGELOG.md"
    expected = (data_dir / f"{package_name}-CHANGELOG.trimmed.md").read_text(encoding="utf-8")

    package_path = tmp_path / package_name.rsplit("-", 1)[0]
    package_path.mkdir()
    shutil.copy(fixture, package_path / "CHANGELOG.md")

    trimmed = trim_changelog_if_needed(package_path)

    assert trimmed is True
    content = (package_path / "CHANGELOG.md").read_text(encoding="utf-8")

    # Trimmed output matches the checked-in expected fixture exactly.
    assert content == expected
    # Stays under the 128 KB hard limit. Measure normalized (LF) bytes so the check matches the
    # pipeline (Linux) regardless of the local platform's newline translation.
    assert len(content.encode("utf-8")) <= 128 * 1024

    pkg = package_path.name
    kept = _version_headers(content)
    # The newest entries are kept; the oldest history is removed completely.
    assert len(kept) == kept_count
    assert kept[0] == newest
    assert kept[-1] == oldest
    assert (
        f"> Changelog entries prior to {oldest} were removed to reduce file size. "
        f"See https://pypi.org/project/{pkg}/{oldest}/ for the older history." in content
    )


def test_trim_changelog_azure_mgmt_sql_fixture(tmp_path):
    # The 4.0.0 stable entry alone is ~95 KB, so keeping the 4-entry minimum (~138 KB) would exceed
    # the 128 KB limit; the hard-limit cap reduces it to the 3 newest entries (~127 KB).
    _assert_real_changelog_trim(tmp_path, "azure-mgmt-sql-4.0.0", newest="4.0.0", oldest="4.0.0b24", kept_count=3)


def test_trim_changelog_azure_mgmt_network_fixture(tmp_path):
    # min-keep=4 keeps the 4 newest entries (~121 KB), still under the 128 KB limit.
    _assert_real_changelog_trim(tmp_path, "azure-mgmt-network-31.0.0", newest="31.0.0", oldest="30.1.0", kept_count=4)


def test_trim_changelog_azure_mgmt_datafactory_fixture(tmp_path):
    # min-keep=4 keeps the 4 newest entries (~90 KB), well under the 128 KB limit.
    _assert_real_changelog_trim(
        tmp_path, "azure-mgmt-datafactory-10.0.0b1", newest="10.0.0b1", oldest="9.1.0", kept_count=4
    )


def test_trim_changelog_azure_mgmt_containerservice_fixture(tmp_path):
    # Many small entries: the 64 KB target keeps the 15 newest entries (~60 KB), well above the
    # 4-entry floor and under the 128 KB limit.
    _assert_real_changelog_trim(
        tmp_path, "azure-mgmt-containerservice-41.4.0b1", newest="41.4.0b1", oldest="39.1.0", kept_count=15
    )


def test_trim_changelog_azure_mgmt_cosmosdb_fixture(tmp_path):
    # Many small entries: the 64 KB target keeps the 18 newest entries (~63 KB), well above the
    # 4-entry floor and under the 128 KB limit.
    _assert_real_changelog_trim(
        tmp_path, "azure-mgmt-cosmosdb-10.0.0b6", newest="10.0.0b6", oldest="9.1.0b1", kept_count=18
    )
