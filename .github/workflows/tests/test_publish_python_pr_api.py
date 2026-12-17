import hashlib
import io
import json
from pathlib import Path
import sys
from unittest.mock import patch
from zipfile import ZipFile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "eng" / "scripts"))
import publish_python_pr_api as publisher
from stage_python_pr_api import stage_reports


HEAD = "a" * 40
CHECK = {
    "head_sha": HEAD,
    "details_url": f"https://dev.azure.com/azure-sdk/{publisher.ADO_PROJECT}/_build/results?buildId=123",
}
BUILD = {
    "definition": {"id": 7050},
    "repository": {"id": publisher.REPOSITORY},
    "reason": "pullRequest",
    "sourceBranch": "refs/pull/456/merge",
    "triggerInfo": {"pr.number": "456", "pr.sourceSha": HEAD},
}
API = b"```py\nclass Api: ...\n```"
METADATA = f"apiHash: {hashlib.sha256(API).hexdigest()}\npackageVersion: 1.0.0\n"


def build_archive(reports):
    output = io.BytesIO()
    with ZipFile(output, "w") as archive:
        for report in reports.glob("*.md"):
            archive.write(report, f"python-pr-api/{report.name}")
    return output.getvalue()


def write_snapshots(tmp_path, metadata):
    source = tmp_path / "package-artifacts"
    package = source / "azure-example"
    package.mkdir(parents=True)
    (package / "api.md").write_bytes(API)
    if metadata is not None:
        (package / "api.metadata.yml").write_text(metadata, encoding="utf-8")
    return source


@pytest.fixture
def invoke_publisher(tmp_path, monkeypatch):
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"check_run": CHECK}), encoding="utf-8")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    with patch.object(publisher, "ado_json") as ado, patch.object(publisher, "urlopen") as download, patch.object(
        publisher.subprocess, "run"
    ) as upload:
        yield ado, download, upload


def test_copies_the_prebuilt_report_verbatim_for_the_build_head(tmp_path, invoke_publisher):
    reports = tmp_path / "reports"
    stage_reports(write_snapshots(tmp_path, METADATA), reports)
    ado, download, upload = invoke_publisher
    ado.side_effect = [BUILD, {"value": [{"name": "python-pr-api", "resource": {"downloadUrl": "test"}}]}]
    download.return_value = io.BytesIO(build_archive(reports))
    assert publisher.main() == 0
    upload.assert_called_once()
    assert f"repos/{publisher.REPOSITORY}/pulls/456/artifacts/azure-example-python-api" in upload.call_args.args[0]
    payload = json.loads(upload.call_args.kwargs["input"])
    assert payload["commit_oid"] == HEAD
    expected_hash = hashlib.sha256(API).hexdigest()
    assert (
        payload["body"]
        == (reports / "azure-example.md").read_text(encoding="utf-8")
        == (
            f"## api.metadata.yml\n\n    apiHash: {expected_hash}\n    packageVersion: 1.0.0\n\n"
            f"## api.md\n\n{API.decode()}"
        )
    )


@pytest.mark.parametrize("metadata", [None, "", "apiHash: incorrect\n"])
def test_does_not_stage_an_incomplete_or_mismatched_pair(tmp_path, metadata):
    reports = tmp_path / "reports"
    with pytest.raises((FileNotFoundError, ValueError)):
        stage_reports(write_snapshots(tmp_path, metadata), reports)
    assert not list(reports.glob("*.md"))


def test_does_not_copy_from_packages_extended_if_optional_artifact_is_missing(invoke_publisher):
    ado, download, upload = invoke_publisher
    ado.side_effect = [BUILD, {"value": [{"name": "packages_extended", "resource": {"downloadUrl": "test"}}]}]
    assert publisher.main() == 0
    download.assert_not_called()
    upload.assert_not_called()


@pytest.mark.parametrize("build", [{**BUILD, "reason": "manual"}, {**BUILD, "triggerInfo": {"pr.number": "456"}}])
def test_does_not_publish_for_non_pr_or_unmatched_build(invoke_publisher, build):
    ado, download, upload = invoke_publisher
    ado.return_value = build
    with pytest.raises(ValueError, match="did not match"):
        publisher.main()
    ado.assert_called_once()
    download.assert_not_called()
    upload.assert_not_called()
