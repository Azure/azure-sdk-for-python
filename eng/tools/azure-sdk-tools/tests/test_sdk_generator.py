import pytest
import json
import tempfile
import shutil
import logging
import re
import multiprocessing
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import call, patch


MODULE = "packaging_tools.sdk_generator"


@pytest.fixture
def io_paths():
    """Create temp input/output JSON files and clean up after test."""
    tmp_dir = tempfile.mkdtemp()
    input_path = str(Path(tmp_dir) / "input.json")
    output_path = str(Path(tmp_dir) / "output.json")
    yield input_path, output_path
    shutil.rmtree(tmp_dir)


def _write_input(path, data):
    with open(path, "w") as f:
        json.dump(data, f)


def _read_output(path):
    with open(path, "r") as f:
        return json.load(f)


# ── helpers for the heavy mocking needed by main() ──────────────────────


def _common_patches():
    """Return a dict of patch targets used by most tests."""
    return {
        "gen_typespec": patch(f"{MODULE}.gen_typespec", return_value=None),
        "gen_dpg": patch(f"{MODULE}.gen_dpg", return_value=None),
        "generate": patch(f"{MODULE}.generate", return_value=None),
        "get_package_names": patch(f"{MODULE}.get_package_names"),
        "judge_tag_preview": patch(f"{MODULE}.judge_tag_preview"),
        "format_samples_and_tests": patch(f"{MODULE}.format_samples_and_tests"),
        "check_call": patch(f"{MODULE}.check_call"),
        "sdk_changelog_generate": patch(f"{MODULE}.sdk_changelog_generate"),
        "sdk_update_version": patch(f"{MODULE}.sdk_update_version"),
        "sdk_update_metadata": patch(f"{MODULE}.sdk_update_metadata"),
        "update_api_versions_in_changelog": patch(f"{MODULE}.update_api_versions_in_changelog"),
        "create_package": patch(f"{MODULE}.create_package"),
        "check_file": patch(f"{MODULE}.check_file"),
        "del_outdated_generated_files": patch(f"{MODULE}.del_outdated_generated_files"),
        "del_outdated_files": patch(f"{MODULE}.del_outdated_files"),
    }


def _run_main(
    input_path,
    output_path,
    input_data,
    package_names,
    judge_return=False,
    expected_create_package_calls=None,
    changelog_side_effect=None,
):
    """Helper that wires up all the mocks and calls main()."""
    _write_input(input_path, input_data)

    patches = _common_patches()
    mocks = {name: p.start() for name, p in patches.items()}

    # get_package_names returns our controlled list
    mocks["get_package_names"].return_value = package_names
    mocks["judge_tag_preview"].return_value = judge_return
    mocks["sdk_changelog_generate"].side_effect = changelog_side_effect

    # create_package needs a dist folder with a .whl
    def fake_create_package(folder, pkg):
        # Use a temporary base directory to avoid polluting the repo workspace
        base_dir = Path(tempfile.mkdtemp())
        dist = base_dir / folder / pkg / "dist"
        dist.mkdir(parents=True, exist_ok=True)
        (dist / f"{pkg}-0.0.0-py3-none-any.whl").touch()

    mocks["create_package"].side_effect = fake_create_package

    try:
        from packaging_tools.sdk_generator import main

        main(input_path, output_path)
        if expected_create_package_calls is not None:
            mocks["create_package"].assert_has_calls(expected_create_package_calls, any_order=True)
    finally:
        for p in patches.values():
            p.stop()

    return _read_output(output_path)


@pytest.mark.parametrize("client_name", ["ContosoMgmtClient", "ContosoManagementClient"])
def test_check_client_name_accepts_management_suffixes(tmp_path, client_name):
    from packaging_tools.sdk_generator import check_client_name

    package_path = tmp_path / "azure-mgmt-contoso"
    init_path = package_path / "azure" / "mgmt" / "contoso" / "__init__.py"
    init_path.parent.mkdir(parents=True)
    init_path.write_text(f"__all__ = ['{client_name}']\n")

    assert check_client_name(package_path, "Contoso.Management") == ""


@pytest.mark.parametrize("client_name", ["ComputeClient", "MgmtClient", "ManagementClient", ""])
def test_check_client_name_explains_failure_and_customization(tmp_path, client_name):
    from packaging_tools.sdk_generator import check_client_name

    package_path = tmp_path / "azure-mgmt-compute"
    init_path = package_path / "azure" / "mgmt" / "compute" / "__init__.py"
    init_path.parent.mkdir(parents=True)
    init_path.write_text(f"__all__ = ['{client_name}']\n")

    message = check_client_name(package_path, "Microsoft.Compute/Compute.Management")

    assert "[CLIENT-NAME] Validation failed for azure-mgmt-compute 1.0.0b1" in message
    if client_name:
        assert f"Client name '{client_name}'" in message
    else:
        assert "Cannot extract the client name" in message
    assert "beside main.tsp in 'Microsoft.Compute/Compute.Management'" in message
    assert "Choose <Service> to match 'compute' in the SDK name." in message
    assert '@@clientName(YourServiceNamespace, "<Service>MgmtClient", "python");' in message
    assert "Replace YourServiceNamespace with the service namespace in main.tsp" in message
    assert "<Service> with your chosen name:" in message
    assert 'Ensure main.tsp contains: import "./client.tsp";' in message
    assert "Contoso" not in message
    assert "Commit the customization to the spec PR." in message
    assert len(message.splitlines()) <= 5
    assert "regenerate" not in message
    assert "generated Python files" not in message


@pytest.mark.parametrize("service", ["publicip", "resource-graph"])
def test_client_name_advice_preserves_package_context_without_guessing_name(tmp_path, service):
    from packaging_tools.sdk_generator import check_client_name

    package_path = tmp_path / f"azure-mgmt-{service}"
    init_path = package_path / package_path.name.replace("-", "/") / "__init__.py"
    init_path.parent.mkdir(parents=True)
    init_path.write_text("__all__ = ['InvalidClient']\n")

    message = check_client_name(package_path, "Service.Management")

    assert f"Choose <Service> to match '{service}' in the SDK name." in message
    assert "Use PascalCase with meaningful word boundaries and acronym casing" in message
    assert "do not just capitalize the lowercase name" in message
    assert '@@clientName(YourServiceNamespace, "<Service>MgmtClient", "python");' in message
    assert "PublicipMgmtClient" not in message
    assert "ResourceGraphMgmtClient" not in message


@pytest.mark.parametrize("init_content", [None, "invalid python !"])
def test_check_client_name_reports_unreadable_exports(tmp_path, init_content):
    from packaging_tools.sdk_generator import check_client_name

    package_path = tmp_path / "azure-mgmt-contoso"
    if init_content is not None:
        init_path = package_path / "azure" / "mgmt" / "contoso" / "__init__.py"
        init_path.parent.mkdir(parents=True)
        init_path.write_text(init_content)

    assert "Cannot extract the client name" in check_client_name(package_path, "Contoso.Management")


@pytest.mark.parametrize(
    "input_type, run_mode, repo_url, package_name, version, should_check",
    [
        (
            "relatedTypeSpecProjectFolder",
            "spec-pull-request",
            "https://github.com/Azure/azure-rest-api-specs",
            "azure-mgmt-test",
            "1.0.0b1",
            True,
        ),
        (
            "relatedTypeSpecProjectFolder",
            "spec-pull-request",
            "https://GITHUB.COM/azure/AZURE-REST-API-SPECS.git/",
            "azure-mgmt-test",
            "1.0.0b1",
            True,
        ),
        (
            "relatedReadmeMdFiles",
            "spec-pull-request",
            "https://github.com/Azure/azure-rest-api-specs",
            "azure-mgmt-test",
            "1.0.0b1",
            False,
        ),
        (
            "relatedTypeSpecProjectFolder",
            "release",
            "https://github.com/Azure/azure-rest-api-specs",
            "azure-mgmt-test",
            "1.0.0b1",
            False,
        ),
        (
            "relatedTypeSpecProjectFolder",
            None,
            "https://github.com/Azure/azure-rest-api-specs",
            "azure-mgmt-test",
            "1.0.0b1",
            False,
        ),
        (
            "relatedTypeSpecProjectFolder",
            "other",
            "https://github.com/Azure/azure-rest-api-specs",
            "azure-mgmt-test",
            "1.0.0b1",
            False,
        ),
        (
            "relatedTypeSpecProjectFolder",
            "spec-pull-request",
            "https://github.com/Azure/azure-rest-api-specs-pr",
            "azure-mgmt-test",
            "1.0.0b1",
            False,
        ),
        (
            "relatedTypeSpecProjectFolder",
            "spec-pull-request",
            "https://github.com/Azure/azure-rest-api-specs-internal",
            "azure-mgmt-test",
            "1.0.0b1",
            False,
        ),
        (
            "relatedTypeSpecProjectFolder",
            "spec-pull-request",
            "https://github.com/msyyc/azure-rest-api-specs",
            "azure-mgmt-test",
            "1.0.0b1",
            False,
        ),
        (
            "relatedTypeSpecProjectFolder",
            "spec-pull-request",
            "https://example.com/Azure/azure-rest-api-specs",
            "azure-mgmt-test",
            "1.0.0b1",
            False,
        ),
        ("relatedTypeSpecProjectFolder", "spec-pull-request", "", "azure-mgmt-test", "1.0.0b1", False),
        ("relatedTypeSpecProjectFolder", "spec-pull-request", "https://[invalid", "azure-mgmt-test", "1.0.0b1", False),
        (
            "relatedTypeSpecProjectFolder",
            "spec-pull-request",
            "https://github.com/Azure/azure-rest-api-specs-extra",
            "azure-mgmt-test",
            "1.0.0b1",
            False,
        ),
        (
            "relatedTypeSpecProjectFolder",
            "spec-pull-request",
            "https://github.com/Azure/azure-rest-api-specs",
            "azure-test",
            "1.0.0b1",
            False,
        ),
        (
            "relatedTypeSpecProjectFolder",
            "spec-pull-request",
            "https://github.com/Azure/azure-rest-api-specs",
            "azure-mgmt-test",
            "1.0.0b2",
            False,
        ),
        (
            "relatedTypeSpecProjectFolder",
            "spec-pull-request",
            "https://github.com/Azure/azure-rest-api-specs",
            "azure-mgmt-test",
            "1.0.0",
            False,
        ),
    ],
)
def test_client_name_check_gating(
    io_paths, tmp_path, input_type, run_mode, repo_url, package_name, version, should_check
):
    from packaging_tools.sdk_generator import main

    input_path, output_path = io_paths
    package_path = tmp_path / package_name
    package_path.mkdir()
    project = (
        "specification/test/resource-manager/readme.md" if input_type == "relatedReadmeMdFiles" else "Test.Management"
    )
    _write_input(
        input_path,
        {input_type: [project], "headSha": "abc123", "repoHttpsUrl": repo_url, "runMode": run_mode},
    )

    def update_version(path, *, package_result):
        package_result["version"] = version

    with ExitStack() as stack:
        mocks = {name: stack.enter_context(patch_context) for name, patch_context in _common_patches().items()}
        mocks["get_package_names"].return_value = [(str(tmp_path), package_name)]
        mocks["sdk_update_version"].side_effect = update_version
        check = stack.enter_context(patch(f"{MODULE}.check_client_name", return_value=""))
        stack.enter_context(patch(f"{MODULE}.run_post_emitter_script"))

        main(input_path, output_path)

    assert check.call_count == int(should_check)
    if should_check:
        check.assert_called_once_with(package_path, project)
    assert _read_output(output_path)["packages"][0]["result"] == "succeeded"


def test_client_name_failure_only_logs_and_preserves_generation_flow(tmp_path, io_paths, caplog):
    from packaging_tools.sdk_generator import check_client_name, main

    caplog.set_level("INFO")
    input_path, output_path = io_paths
    names = ["azure-mgmt-first", "azure-mgmt-valid", "azure-mgmt-last"]
    for name in names:
        (tmp_path / name).mkdir()
    _write_input(
        input_path,
        {
            "relatedTypeSpecProjectFolder": ["Test.Management"],
            "headSha": "abc123",
            "repoHttpsUrl": "https://github.com/Azure/azure-rest-api-specs",
            "runMode": "spec-pull-request",
        },
    )

    def generate_changelog(path, *, package_result, **kwargs):
        package_result["version"] = ""

    def update_version(path, *, package_result):
        package_result["version"] = "1.0.0b1"

    def post_emitter(path):
        package_path = Path(path)
        init_path = package_path / "azure" / "mgmt" / package_path.name.removeprefix("azure-mgmt-") / "__init__.py"
        init_path.parent.mkdir(parents=True)
        client = "ValidMgmtClient" if package_path.name == "azure-mgmt-valid" else "InvalidClient"
        init_path.write_text(f"__all__ = ['{client}']\n")

    def build(folder, name):
        dist = Path(folder, name, "dist")
        dist.mkdir()
        (dist / f"{name}.whl").touch()

    with ExitStack() as stack:
        mocks = {name: stack.enter_context(patch_context) for name, patch_context in _common_patches().items()}
        mocks["get_package_names"].return_value = [(str(tmp_path), name) for name in names]
        mocks["sdk_changelog_generate"].side_effect = generate_changelog
        mocks["sdk_update_version"].side_effect = update_version
        mocks["create_package"].side_effect = build
        stack.enter_context(patch(f"{MODULE}.run_post_emitter_script", side_effect=post_emitter))

        main(input_path, output_path)

    packages = _read_output(output_path)["packages"]
    assert {p["packageName"]: p["result"] for p in packages} == {
        "azure-mgmt-first": "succeeded",
        "azure-mgmt-valid": "succeeded",
        "azure-mgmt-last": "succeeded",
    }
    assert all(p["packageFolder"] == str(tmp_path) for p in packages)
    mocks["create_package"].assert_has_calls([call(str(tmp_path), name) for name in names])
    assert mocks["create_package"].call_count == len(names)
    assert mocks["check_file"].call_count == len(names)
    assert mocks["update_api_versions_in_changelog"].call_count == len(names)
    assert [
        invocation.args[0]
        for invocation in mocks["check_call"].call_args_list
        if invocation.args[0][:2] == ["azpysdk", "apistub"]
    ] == [["azpysdk", "apistub", name] for name in names]
    for package in packages:
        assert package["artifacts"] == [
            str(tmp_path / package["packageName"] / "dist" / f"{package['packageName']}.whl")
        ]
        assert package["language"] == "Python"
        assert "installInstructions" in package
    assert caplog.text.count("[CLIENT-NAME] Validation failed") == 2
    error_records = [record for record in caplog.records if record.levelname == "ERROR"]
    expected_lines = [
        line
        for name in (names[0], names[2])
        for line in check_client_name(tmp_path / name, "Test.Management").splitlines()
    ]
    assert [record.getMessage() for record in error_records] == expected_lines
    assert len(error_records) <= 10
    config = json.loads((Path(__file__).resolve().parents[4] / "swagger_to_sdk_config.json").read_text())
    comment_filter = config["generateOptions"]["generateScript"]["stdout"]["showInComment"]
    formatter = logging.Formatter("[%(levelname)s] %(message)s")
    visible_lines = [
        line
        for record in error_records
        for line in formatter.format(record).splitlines()
        if re.search(comment_filter, line)
    ]
    assert visible_lines == [f"[ERROR] {line}" for line in expected_lines]
    assert "Congratulations!" in caplog.text


@pytest.mark.parametrize("enable_changelog", [True, False])
def test_api_version_disclosure_uses_final_metadata_before_build(tmp_path, io_paths, enable_changelog):
    from packaging_tools.sdk_changelog import update_api_versions_in_changelog
    from packaging_tools.sdk_generator import main

    input_path, output_path = io_paths
    package_path = tmp_path / "azure-mgmt-test"
    package_path.mkdir()
    changelog = package_path / "CHANGELOG.md"
    metadata = package_path / "_metadata.json"
    dist = package_path / "dist"
    dist.mkdir()
    (dist / "test.whl").touch()
    events = []
    diff = "### Bugs Fixed\n\n- Fixed a bug.\n"

    def generate_changelog(path, *, package_result, **kwargs):
        events.append("changelog")
        assert kwargs["enable_changelog"] is enable_changelog
        changelog.write_text("# Release History\n\n## 0.0.0 (Unreleased)\n\n" + diff)
        package_result["changelog"] = {"content": diff, "hasBreakingChange": False, "breakingChangeItems": []}
        package_result["version"] = "1.0.0"

    def update_version(path, *, package_result):
        events.append("version")
        assert package_result["changelog"]["content"] == diff
        assert "Package API versions:" not in changelog.read_text()
        package_result["version"] = "1.0.1"
        changelog.write_text(changelog.read_text().replace("0.0.0", "1.0.1"))

    def update_metadata(*args, **kwargs):
        events.append("metadata")
        metadata.write_text(json.dumps({"apiVersions": {"Test": "2025-01-01"}}))

    def post_emitter(*args):
        events.append("post-emitter")
        metadata.write_text(json.dumps({"apiVersions": {"Test": "2026-01-01"}}))

    def build(*args):
        events.append("build")
        assert "### Features Added\n\n- Package API versions: Test: `2026-01-01`.\n" in changelog.read_text()
        assert "2025-01-01" not in changelog.read_text()

    _write_input(
        input_path,
        {
            "relatedTypeSpecProjectFolder": ["Microsoft.Test/Test.Management"],
            "headSha": "abc123",
            "repoHttpsUrl": "https://github.com/Azure/azure-rest-api-specs",
            "enableChangelog": enable_changelog,
        },
    )
    with ExitStack() as stack:
        mocks = {name: stack.enter_context(patch_context) for name, patch_context in _common_patches().items()}
        mocks["get_package_names"].return_value = [(str(tmp_path), package_path.name)]
        mocks["sdk_changelog_generate"].side_effect = generate_changelog
        mocks["sdk_update_version"].side_effect = update_version
        mocks["sdk_update_metadata"].side_effect = update_metadata
        mocks["update_api_versions_in_changelog"].side_effect = update_api_versions_in_changelog
        mocks["create_package"].side_effect = build
        stack.enter_context(patch(f"{MODULE}.run_post_emitter_script", side_effect=post_emitter))

        main(input_path, output_path)

    package = _read_output(output_path)["packages"][0]
    assert events == ["changelog", "version", "metadata", "post-emitter", "build"]
    assert package["version"] == "1.0.1"
    assert package["changelog"]["content"] == diff


@pytest.mark.parametrize("sdk_release_type", ["preview", "stable"])
@pytest.mark.parametrize(
    "releases, expected_breaking",
    [
        pytest.param({"1.0.0b1": [{}]}, False, id="preview-only"),
        pytest.param({}, False, id="unpublished"),
        pytest.param({"1.0.0": [{}], "2.0.0b1": [{}]}, True, id="prior-ga"),
    ],
)
def test_generation_output_uses_published_ga_history(io_paths, tmp_path, sdk_release_type, releases, expected_breaking):
    from packaging_tools.sdk_changelog import main as changelog_main

    input_path, output_path = io_paths
    package_path = tmp_path / "azure-mgmt-test"
    package_path.mkdir()
    changelog_path = package_path / "CHANGELOG.md"
    changelog_path.write_text("# Release History\n\n")
    md_output = "### Breaking Changes\n\n  - dropped bar\n"

    with (
        patch("packaging_tools.sdk_changelog.get_changelog_content", return_value=(md_output, "1.0.0b1")),
        patch("pypi_tools.pypi.PyPIClient.project", return_value={"releases": releases}),
    ):
        result = _run_main(
            input_path,
            output_path,
            {
                "specFolder": "spec",
                "headSha": "abc123",
                "repoHttpsUrl": "https://github.com/test/repo",
                "relatedTypeSpecProjectFolder": ["Microsoft.Test/Test.Management"],
                "sdkReleaseType": sdk_release_type,
                "runMode": "spec-pull-request",
            },
            package_names=[(str(tmp_path), package_path.name)],
            changelog_side_effect=changelog_main,
        )

    package = result["packages"][0]
    assert package["tagIsStable"] is (sdk_release_type == "stable")
    assert package["changelog"] == {
        "content": md_output,
        "hasBreakingChange": expected_breaking,
        "breakingChangeItems": ["dropped bar"],
    }
    assert md_output in changelog_path.read_text()


@pytest.mark.parametrize("run_mode, timeout", [("spec-pull-request", 900), ("release", 7200)])
@pytest.mark.parametrize("scenario", ["failure", "timeout", "disabled", "data-plane"])
def test_generation_keeps_best_effort_changelog_flow(io_paths, tmp_path, caplog, run_mode, timeout, scenario):
    from packaging_tools.sdk_changelog import main as changelog_main
    from packaging_tools.sdk_generator import main
    from packaging_tools.sdk_update_version import main as update_version

    input_path, output_path = io_paths
    name = "azure-example" if scenario == "data-plane" else "azure-mgmt-example"
    package = tmp_path / name
    package.mkdir()
    changelog = package / "CHANGELOG.md"
    changelog.write_text("# Release History\n\n")
    version_file = package / "_version.py"
    version_file.write_text('VERSION = "0.0.0"\n')
    _write_input(
        input_path,
        {
            "relatedTypeSpecProjectFolder": ["Example.Management"],
            "headSha": "abc123",
            "repoHttpsUrl": "https://github.com/Azure/azure-rest-api-specs",
            "runMode": run_mode,
            "enableChangelog": scenario != "disabled",
            "sdkReleaseType": "stable",
        },
    )
    error = (
        multiprocessing.TimeoutError("comparison timed out")
        if scenario == "timeout"
        else RuntimeError("comparison failed")
    )

    def metadata(path, **kwargs):
        assert version_file.read_text() == 'VERSION = "1.1.0"\n'
        (path / "_metadata.json").write_text('{"updated": true}')

    def build(folder, package_name):
        assert json.loads((package / "_metadata.json").read_text()) == {"updated": True}
        dist = package / "dist"
        dist.mkdir()
        (dist / "example.whl").touch()

    with ExitStack() as stack:
        mocks = {name: stack.enter_context(patch_context) for name, patch_context in _common_patches().items()}
        mocks["get_package_names"].return_value = [(str(tmp_path), name)]
        mocks["sdk_changelog_generate"].side_effect = changelog_main
        mocks["sdk_update_version"].side_effect = update_version
        mocks["sdk_update_metadata"].side_effect = metadata
        mocks["create_package"].side_effect = build
        stack.enter_context(patch(f"{MODULE}.run_post_emitter_script"))
        versions = stack.enter_context(
            patch("packaging_tools.sdk_changelog.get_version_info", return_value=("1.0.0", "1.0.0"))
        )
        worker = stack.enter_context(
            patch("packaging_tools.sdk_changelog.execute_func_with_timeout", side_effect=error)
        )

        main(input_path, output_path)

    result = _read_output(output_path)["packages"][0]
    assert result["result"] == "succeeded"
    assert result["version"] == "1.1.0"
    assert result["changelog"]["hasBreakingChange"] is False
    assert "## 1.1.0" in changelog.read_text()
    assert not any(record.levelname == "ERROR" for record in caplog.records)
    if scenario == "data-plane":
        versions.assert_called_once_with(name)
    else:
        versions.assert_called_once_with(name, True)
    if scenario in ("disabled", "data-plane"):
        worker.assert_not_called()
    else:
        assert worker.call_args.args[1] == timeout
    mocks["sdk_update_metadata"].assert_called_once()
    mocks["create_package"].assert_called_once()


class TestTagIsStableForTypeSpec:
    """Tests for the tagIsStable logic change: TypeSpec projects use sdkReleaseType,
    while Swagger projects still use judge_tag_preview."""

    # ── TypeSpec: sdkReleaseType == "stable" → tagIsStable = True ────

    def test_typespec_stable_release_type(self, io_paths):
        input_path, output_path = io_paths
        input_data = {
            "specFolder": "spec",
            "headSha": "abc123",
            "repoHttpsUrl": "https://github.com/test/repo",
            "relatedTypeSpecProjectFolder": ["Microsoft.Test/stable"],
            "sdkReleaseType": "stable",
        }
        result = _run_main(
            input_path,
            output_path,
            input_data,
            package_names=[("sdk/test", "azure-mgmt-test")],
        )
        pkg = result["packages"][0]
        assert pkg["tagIsStable"] is True

    # ── TypeSpec: sdkReleaseType == "preview" → tagIsStable = False ──

    def test_typespec_preview_release_type(self, io_paths):
        input_path, output_path = io_paths
        input_data = {
            "specFolder": "spec",
            "headSha": "abc123",
            "repoHttpsUrl": "https://github.com/test/repo",
            "relatedTypeSpecProjectFolder": ["Microsoft.Test/preview"],
            "sdkReleaseType": "preview",
        }
        result = _run_main(
            input_path,
            output_path,
            input_data,
            package_names=[("sdk/test", "azure-mgmt-test")],
        )
        pkg = result["packages"][0]
        assert pkg["tagIsStable"] is False

    # ── TypeSpec: sdkReleaseType missing → tagIsStable = False ───────

    def test_typespec_no_release_type(self, io_paths):
        input_path, output_path = io_paths
        input_data = {
            "specFolder": "spec",
            "headSha": "abc123",
            "repoHttpsUrl": "https://github.com/test/repo",
            "relatedTypeSpecProjectFolder": ["Microsoft.Test/preview"],
            # no sdkReleaseType key
        }
        result = _run_main(
            input_path,
            output_path,
            input_data,
            package_names=[("sdk/test", "azure-mgmt-test")],
            judge_return=True,  # preview package → tagIsStable = False
        )
        pkg = result["packages"][0]
        assert pkg["tagIsStable"] is False

    # ── Swagger: tagIsStable delegates to judge_tag_preview ──────────

    def test_swagger_stable_by_judge(self, io_paths):
        """When judge_tag_preview returns False (not preview), tagIsStable should be True."""
        input_path, output_path = io_paths
        input_data = {
            "specFolder": "spec",
            "relatedReadmeMdFiles": ["specification/test/resource-manager/readme.md"],
            "sdkReleaseType": "stable",
        }
        result = _run_main(
            input_path,
            output_path,
            input_data,
            package_names=[("sdk/test", "azure-mgmt-test")],
            judge_return=False,  # not preview → tagIsStable = True
        )
        pkg = result["packages"][0]
        assert pkg["tagIsStable"] is True

    def test_swagger_preview_by_sdk_release_type(self, io_paths):
        input_path, output_path = io_paths
        input_data = {
            "specFolder": "spec",
            "relatedReadmeMdFiles": ["specification/test/resource-manager/readme.md"],
            "sdkReleaseType": "stable",
        }
        result = _run_main(
            input_path,
            output_path,
            input_data,
            package_names=[("sdk/test", "azure-mgmt-test")],
            judge_return=True,  # preview → tagIsStable = False
        )
        pkg = result["packages"][0]
        assert pkg["tagIsStable"] is True


class TestPackagePaths:
    def test_reports_package_source_root(self, io_paths):
        input_path, output_path = io_paths
        result = _run_main(
            input_path,
            output_path,
            {
                "specFolder": "spec",
                "headSha": "abc123",
                "repoHttpsUrl": "https://github.com/test/repo",
                "relatedTypeSpecProjectFolder": ["Microsoft.DevTestLab/DevTestLab.Management"],
            },
            package_names=[("sdk/devtestlabs", "azure-mgmt-devtestlabs")],
            expected_create_package_calls=[call("sdk/devtestlabs", "azure-mgmt-devtestlabs")],
        )

        assert result["packages"][0]["path"] == ["sdk/devtestlabs/azure-mgmt-devtestlabs"]

    def test_reports_distinct_roots_for_packages_in_same_service(self, io_paths):
        input_path, output_path = io_paths
        result = _run_main(
            input_path,
            output_path,
            {
                "specFolder": "spec",
                "headSha": "abc123",
                "repoHttpsUrl": "https://github.com/test/repo",
                "relatedTypeSpecProjectFolder": ["Microsoft.ServiceFabric/ServiceFabric.Management"],
            },
            package_names=[
                ("sdk/servicefabric", "azure-servicefabric"),
                ("sdk/servicefabric", "azure-mgmt-servicefabric"),
            ],
            expected_create_package_calls=[
                call("sdk/servicefabric", "azure-servicefabric"),
                call("sdk/servicefabric", "azure-mgmt-servicefabric"),
            ],
        )

        package_paths = {package["packageName"]: package["path"] for package in result["packages"]}
        assert package_paths == {
            "azure-servicefabric": ["sdk/servicefabric/azure-servicefabric"],
            "azure-mgmt-servicefabric": ["sdk/servicefabric/azure-mgmt-servicefabric"],
        }


class TestExtractSdkFolder:
    def test_extracts_folder(self):
        from packaging_tools.sdk_generator import extract_sdk_folder

        lines = [
            "``` yaml $(python)\n",
            "  output-folder: $(python-sdks-folder)/network/azure-mgmt-network\n",
            "```\n",
        ]
        assert extract_sdk_folder(lines) == "network/azure-mgmt-network"

    def test_returns_empty_when_no_match(self):
        from packaging_tools.sdk_generator import extract_sdk_folder

        lines = ["some random line\n"]
        assert extract_sdk_folder(lines) == ""


class TestGetReadmePythonContent:
    def test_returns_content_when_file_exists(self, tmp_path):
        from packaging_tools.sdk_generator import get_readme_python_content

        readme = tmp_path / "readme.md"
        readme.touch()
        python_readme = tmp_path / "readme.python.md"
        python_readme.write_text("line1\nline2\n")

        result = get_readme_python_content(str(readme))
        assert len(result) == 2
        assert "line1\n" in result

    def test_returns_empty_when_no_python_readme(self, tmp_path):
        from packaging_tools.sdk_generator import get_readme_python_content

        readme = tmp_path / "readme.md"
        readme.touch()

        result = get_readme_python_content(str(readme))
        assert result == []
