"""Copy the Python PR validation build's published API reports to GitHub."""

import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen
from zipfile import ZipFile


REPOSITORY = "Azure/azure-sdk-for-python"
ADO_PROJECT = "29ec6040-b234-4e31-b139-33dc4287b756"
ADO_BUILDS_URL = f"https://dev.azure.com/azure-sdk/{ADO_PROJECT}/_apis/build/builds"
ARTIFACT = "python-pr-api"
MAX_ARCHIVE_BYTES = 128 * 1024 * 1024
MAX_FILE_BYTES = 2 * 1024 * 1024
REPORT_PATH = re.compile(rf"{ARTIFACT}/([A-Za-z0-9][A-Za-z0-9_.-]{{0,199}})\.md")


def build_id_from_check(check):
    url = urlsplit(check["details_url"])
    build_ids = parse_qs(url.query).get("buildId", [])
    if (
        url.scheme != "https"
        or url.netloc != "dev.azure.com"
        or url.path != f"/azure-sdk/{ADO_PROJECT}/_build/results"
        or len(build_ids) != 1
        or not re.fullmatch(r"[0-9]+", build_ids[0])
    ):
        raise ValueError("Check did not identify a public Azure SDK build")
    return build_ids[0]


def pr_from_build(build, check):
    trigger = build["triggerInfo"]
    number = trigger.get("pr.number", "")
    head = trigger.get("pr.sourceSha", "")
    if (
        build["reason"] != "pullRequest"
        or build["definition"]["id"] != 7050
        or build["repository"]["id"] != REPOSITORY
        or not re.fullmatch(r"[1-9][0-9]*", number)
        or build["sourceBranch"] != f"refs/pull/{number}/merge"
        or not re.fullmatch(r"[0-9a-f]{40}", head)
        or head != check["head_sha"]
    ):
        raise ValueError("Azure DevOps build did not match the Python PR check")
    return number, head


def read_file(archive, path):
    with archive.open(path) as source:
        content = source.read(MAX_FILE_BYTES + 1)
    if not content.strip() or len(content) > MAX_FILE_BYTES:
        raise ValueError(f"{path} is empty or exceeds the size limit")
    return content


def ado_json(url):
    with urlopen(url, timeout=30) as response:
        return json.load(response)


def main():
    check = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))["check_run"]
    build_url = f"{ADO_BUILDS_URL}/{build_id_from_check(check)}"
    number, head = pr_from_build(ado_json(f"{build_url}?api-version=7.1"), check)
    artifacts = ado_json(f"{build_url}/artifacts?api-version=7.1")["value"]
    artifact = next((entry for entry in artifacts if entry["name"] == ARTIFACT), None)
    if artifact is None:
        print(f"No {ARTIFACT} artifact was published by the build.")
        return 0

    with urlopen(artifact["resource"]["downloadUrl"], timeout=60) as response:
        download = response.read(MAX_ARCHIVE_BYTES + 1)
    if len(download) > MAX_ARCHIVE_BYTES:
        raise ValueError("Azure DevOps artifact exceeds the download size limit")
    failures = 0
    with ZipFile(io.BytesIO(download)) as archive:
        reports = [(path, match[1]) for path in sorted(archive.namelist()) if (match := REPORT_PATH.fullmatch(path))]
        if not reports:
            raise ValueError(f"The {ARTIFACT} artifact contains no API reports")

        for path, package in reports:
            print(f"Publishing Python API for {package}", flush=True)
            try:
                body = read_file(archive, path).decode("utf-8")
                subprocess.run(
                    [
                        "gh",
                        "api",
                        "--method",
                        "PUT",
                        "--header",
                        "X-GitHub-Api-Version: 2026-03-10",
                        f"repos/{REPOSITORY}/pulls/{number}/artifacts/{package}-python-api",
                        "--input",
                        "-",
                        "--silent",
                    ],
                    input=json.dumps({"body": body, "commit_oid": head}),
                    text=True,
                    check=True,
                    timeout=60,
                )
            except (ValueError, subprocess.SubprocessError) as error:
                failures += 1
                print(f"::warning::Skipped Python API artifact for {package}: {error}", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
