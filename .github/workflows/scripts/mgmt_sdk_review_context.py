#!/usr/bin/env python3
"""Collect immutable, non-executable evidence for the management SDK PR reviewer.

Confirmed new packages with a single release and no breaking-change sections or
entries do not require a previous release baseline. Existing or ambiguous packages
retain missing-evidence diagnostics.
"""

import base64
import binascii
import datetime
import difflib
import http.client
import json
import os
import re
import sys
import tomllib
import urllib.error
import urllib.parse
import urllib.request

from mgmt_sdk_review_routing import DEFAULT_REF, authorized_request
from mgmt_sdk_review_evidence import (
    MAX_SNAPSHOT_BYTES,
    SUPPRESSION_REPOSITORY,
    allowed_sdk_file,
    deterministic_checks,
    normalize_api_versions,
    source_record,
    suppression_location,
)


API_ROOT = os.environ.get("GH_API_ROOT", "https://api.github.com")
MAX_API_RESPONSE_BYTES = 12 * 1024 * 1024
MAX_TEXT_FILE_BYTES = 256 * 1024
MAX_PAGES = 30
MAX_API_REQUESTS = 500
API_TIMEOUT_SECONDS = 30
PACKAGE_PATTERN = re.compile(r"^(sdk/[^/]+/azure-mgmt-[^/]+)(?:/|$)")
MANAGEMENT_RULES_PATH = ".github/instructions/reviewer/management.instructions.md"
REPOSITORY_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
SHA_PATTERN = re.compile(r"^[0-9a-f]{40}$")
RELEASE_HEADING = re.compile(r"^##\s+(.+?)\s*$")
SECTION_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
BULLET = re.compile(r"^\s*[-*]\s+(.*)$")
VERSION_LIKE_KEY = re.compile(
    r"typespec|emitter|compiler|generator|client-generator|http-client-python|autorest",
    re.IGNORECASE,
)
PROVENANCE_PATHS = (
    "_metadata.json",
    "tsp-location.yaml",
    "api.metadata.yml",
    "pyproject.toml",
    "TempTypeSpecFiles/package-lock.json",
)
MAX_PACKAGE_API_REQUESTS = 4 * len(PROVENANCE_PATHS) + 2 + 2


class NoSpecificationRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_public_specification_file(repository, revision, path):
    """Read pinned public content without credentials or REST API rate-limit usage."""
    url = f"https://raw.githubusercontent.com/{repository}/{revision}/" + urllib.parse.quote(path, safe="/")
    request = urllib.request.Request(url, headers={"User-Agent": "azure-sdk-python-mgmt-review"})
    record = {"path": path, "revision": revision, "status": "unverified"}
    try:
        # A fresh opener cannot inherit a global authenticated opener. Redirects
        # are rejected rather than following a new host or mutable destination.
        opener = urllib.request.build_opener(NoSpecificationRedirects())
        with opener.open(request, timeout=API_TIMEOUT_SECONDS) as response:
            declared_size = response.headers.get("Content-Length")
            declared_size = int(declared_size) if declared_size is not None else None
            if declared_size is not None and declared_size < 0:
                raise ValueError("negative Content-Length")
            if declared_size is not None and declared_size > MAX_TEXT_FILE_BYTES:
                return {
                    **record,
                    "status": "truncated",
                    "error": f"Public specification exceeded the {MAX_TEXT_FILE_BYTES}-byte evidence limit.",
                }
            content = response.read(MAX_TEXT_FILE_BYTES + 1)
            if len(content) > MAX_TEXT_FILE_BYTES:
                return {
                    **record,
                    "status": "truncated",
                    "error": f"Public specification exceeded the {MAX_TEXT_FILE_BYTES}-byte evidence limit.",
                }
            if declared_size is not None and len(content) != declared_size:
                raise ValueError("Content-Length does not match received content")
            return {**record, "status": "available", "content": content.decode("utf-8"), "error": ""}
    except urllib.error.HTTPError as error:
        error.close()
        return {
            **record,
            "status": "missing" if error.code == 404 else "unverified",
            "httpStatus": error.code,
            "error": (
                f"Public specification read returned HTTP {error.code} for {path} at {revision}. "
                "Only public, immutable GitHub content is supported; no authenticated fallback is attempted."
            ),
        }
    except (OSError, ValueError, http.client.HTTPException) as error:
        return {
            **record,
            "error": f"Could not read public specification {path} at {revision}: {error}",
        }


class GitHubApiError(RuntimeError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class GitHubClient:
    def __init__(self, repository, token, api_root=API_ROOT):
        if not REPOSITORY_PATTERN.fullmatch(repository):
            raise ValueError(f"Invalid GitHub repository reference: {repository!r}")
        self.repository = repository
        self.token = token
        self.api_root = api_root.rstrip("/")
        self.request_count = 0
        self.files = {}

    def get(self, path):
        if not path.startswith("/"):
            raise ValueError("GitHub API paths must be absolute")
        if self.request_count >= MAX_API_REQUESTS:
            raise GitHubApiError(f"GitHub API request limit ({MAX_API_REQUESTS}) was reached")
        self.request_count += 1
        request = urllib.request.Request(
            f"{self.api_root}{path}",
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self.token}",
                "User-Agent": "azure-sdk-python-mgmt-review",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=API_TIMEOUT_SECONDS) as response:
                content_length = response.headers.get("Content-Length")
                if content_length and int(content_length) > MAX_API_RESPONSE_BYTES:
                    raise GitHubApiError(f"GitHub API response exceeded the size limit for {path}")
                payload = response.read(MAX_API_RESPONSE_BYTES + 1)
                if len(payload) > MAX_API_RESPONSE_BYTES:
                    raise GitHubApiError(f"GitHub API response exceeded the size limit for {path}")
                return json.loads(payload.decode("utf-8"))
        except urllib.error.HTTPError as error:
            detail = error.read(4096).decode("utf-8", errors="replace")
            raise GitHubApiError(
                f"GitHub API request failed ({error.code}) for {path}: {detail}", status=error.code
            ) from error
        except urllib.error.URLError as error:
            raise GitHubApiError(f"GitHub API request failed for {path}: {error.reason}") from error
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
            raise GitHubApiError(f"GitHub API returned invalid or oversized data for {path}: {error}") from error

    def paged_get(self, path, max_items):
        items = []
        for page in range(1, MAX_PAGES + 1):
            separator = "&" if "?" in path else "?"
            batch = self.get(f"{path}{separator}per_page=100&page={page}")
            if not isinstance(batch, list):
                raise GitHubApiError(f"GitHub API returned a non-list response for {path}")
            items.extend(batch)
            if len(items) >= max_items:
                return items[:max_items], len(batch) == 100
            if len(batch) < 100:
                return items, False
        return items, True

    def read_file(self, path, revision):
        key = (path, revision)
        if key not in self.files:
            self.files[key] = self._read_file(path, revision)
        return self.files[key]

    def _read_file(self, path, revision):
        encoded_path = urllib.parse.quote(path, safe="/")
        encoded_ref = urllib.parse.quote(revision, safe="")
        api_path = f"/repos/{self.repository}/contents/{encoded_path}?ref={encoded_ref}"
        try:
            payload = self.get(api_path)
        except GitHubApiError as error:
            return {
                "status": "missing" if error.status == 404 else "unverified",
                "httpStatus": error.status,
                "path": path,
                "revision": revision,
                "error": str(error),
            }
        try:
            if not isinstance(payload, dict):
                raise TypeError("GitHub API response was not an object")
            if payload.get("type") != "file" or payload.get("encoding") != "base64":
                raise ValueError("content was unavailable as a base64 file")
            declared_size = payload.get("size")
            if isinstance(declared_size, int) and declared_size > MAX_TEXT_FILE_BYTES:
                return {
                    "status": "truncated",
                    "path": path,
                    "revision": revision,
                    "htmlUrl": payload.get("html_url"),
                    "size": declared_size,
                    "error": f"File exceeded the {MAX_TEXT_FILE_BYTES}-byte evidence limit",
                }
            encoded_content = re.sub(r"\s+", "", payload["content"])
            content = base64.b64decode(encoded_content, validate=True)
            if len(content) > MAX_TEXT_FILE_BYTES:
                raise ValueError(f"decoded content exceeded {MAX_TEXT_FILE_BYTES} bytes")
            return {
                "status": "available",
                "path": path,
                "revision": revision,
                "htmlUrl": payload.get("html_url"),
                "sha": payload.get("sha"),
                "content": content.decode("utf-8"),
            }
        except (binascii.Error, KeyError, TypeError, ValueError, UnicodeDecodeError) as error:
            return {
                "status": "unverified",
                "path": path,
                "revision": revision,
                "error": f"Could not read {path} at {revision}: {error}",
            }


class SuppressionAuthority:
    """Only commits merged into the official specification main can approve skips."""

    def __init__(self, client):
        self.client = client
        self.main_revision = None
        self.decisions = {}

    def get(self, path):
        if self.client.request_count >= MAX_API_REQUESTS - 1:
            raise GitHubApiError("Suppression authority request budget exhausted.")
        return self.client.get(path)

    def approve(self, repository, revision, main_revision=None):
        if repository.lower() != SUPPRESSION_REPOSITORY.lower() or not SHA_PATTERN.fullmatch(revision):
            return None
        try:
            if main_revision is None:
                if self.main_revision is None:
                    ref = self.get(f"/repos/{SUPPRESSION_REPOSITORY}/git/ref/heads/main")
                    if ref.get("object", {}).get("type") != "commit":
                        return None
                    self.main_revision = ref["object"]["sha"]
                main_revision = self.main_revision
            if not isinstance(main_revision, str) or not SHA_PATTERN.fullmatch(main_revision):
                return None
            key = (revision, main_revision)
            if key not in self.decisions:
                # Page two omits the potentially large changed-files list.
                comparison = self.get(
                    f"/repos/{SUPPRESSION_REPOSITORY}/compare/{revision}...{main_revision}?per_page=1&page=2"
                )
                self.decisions[key] = (
                    comparison.get("merge_base_commit", {}).get("sha") == revision
                    and comparison.get("base_commit", {}).get("sha") == revision
                    and comparison.get("status") in {"ahead", "identical"}
                )
            if self.decisions[key]:
                return {
                    "repository": SUPPRESSION_REPOSITORY,
                    "revision": revision,
                    "mainRevision": main_revision,
                }
        except (GitHubApiError, OSError, ValueError, KeyError, TypeError, AttributeError, http.client.HTTPException):
            pass
        return None


def parse_breaking_changes(content):
    """Parse Breaking Changes bullets while preserving release and source lines."""
    lines = content.splitlines()
    entries = []
    empty_sections = []
    releases = []
    release = None
    index = 0
    while index < len(lines):
        release_match = RELEASE_HEADING.match(lines[index])
        if release_match:
            release = release_match.group(1)
            releases.append({"heading": release, "line": index + 1})
            index += 1
            continue
        heading_match = SECTION_HEADING.match(lines[index])
        if not heading_match or len(heading_match.group(1)) != 3 or heading_match.group(2).lower() != "breaking changes":
            index += 1
            continue

        section_line = index + 1
        index += 1
        section_entry_count = 0
        while index < len(lines):
            next_heading = SECTION_HEADING.match(lines[index])
            if next_heading and len(next_heading.group(1)) <= 3:
                break
            bullet_match = BULLET.match(lines[index])
            if not bullet_match:
                index += 1
                continue
            start = index
            entry_lines = [bullet_match.group(1).rstrip()]
            index += 1
            while index < len(lines):
                if BULLET.match(lines[index]) or SECTION_HEADING.match(lines[index]):
                    break
                entry_lines.append(lines[index].rstrip())
                index += 1
            while entry_lines and not entry_lines[-1]:
                entry_lines.pop()
            text = "\n".join(entry_lines).strip()
            entries.append(
                {
                    "release": release,
                    "text": text,
                    "startLine": start + 1,
                    "endLine": start + max(1, len(entry_lines)),
                    "sectionLine": section_line,
                }
            )
            section_entry_count += 1
        if section_entry_count == 0:
            empty_sections.append({"release": release, "sectionLine": section_line})
    return {"entries": entries, "emptySections": empty_sections, "releases": releases}


def release_key(entry):
    heading = entry.get("release")
    return heading.split()[0] if heading else None


def introduced_breaking_changes(old_entries, new_entries):
    """Return new or modified target entries, excluding exact historical entries."""
    unmatched_old = list(old_entries)
    introduced = []
    for new_entry in new_entries:
        exact_index = next(
            (
                index
                for index, old_entry in enumerate(unmatched_old)
                if release_key(old_entry) == release_key(new_entry) and old_entry["text"] == new_entry["text"]
            ),
            None,
        )
        if exact_index is not None:
            unmatched_old.pop(exact_index)
            continue

        candidates = [entry for entry in unmatched_old if release_key(entry) == release_key(new_entry)]
        previous = None
        similarity = 0.0
        for candidate in candidates:
            ratio = difflib.SequenceMatcher(None, candidate["text"], new_entry["text"]).ratio()
            if ratio > similarity:
                similarity = ratio
                previous = candidate
        result = dict(new_entry)
        if previous is not None and similarity >= 0.55:
            result["changeKind"] = "modified"
            result["previousText"] = previous["text"]
            unmatched_old.remove(previous)
        else:
            result["changeKind"] = "added"
            result["previousText"] = None
        introduced.append(result)
    return introduced


def parse_json_evidence(file_evidence):
    if file_evidence.get("status") != "available":
        return None, file_evidence.get("error")
    try:
        return json.loads(file_evidence["content"]), None
    except (json.JSONDecodeError, TypeError) as error:
        return None, f"Invalid JSON in {file_evidence['path']}: {error}"


def version_value_kind(value):
    if not isinstance(value, str):
        return "other"
    return "range" if re.search(r"[<>=~^*| ]", value) else "resolved"


def extract_lock_versions(lock_data):
    versions = []
    packages = lock_data.get("packages", {}) if isinstance(lock_data, dict) else {}
    if isinstance(packages, dict):
        for path, details in packages.items():
            if not isinstance(details, dict):
                continue
            name = path.rsplit("node_modules/", 1)[-1] if "node_modules/" in path else details.get("name", path)
            version = details.get("version")
            if VERSION_LIKE_KEY.search(str(name)) and isinstance(version, str):
                versions.append({"name": name, "version": version, "kind": "resolved"})
    return sorted(versions, key=lambda item: (item["name"], item["version"]))[:100]


def parse_tsp_location(content):
    result = {"additionalDirectories": []}
    current_list = None
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("-") and current_list:
            result[current_list].append(line[1:].strip().strip("'\""))
            continue
        match = re.fullmatch(r"([A-Za-z][A-Za-z0-9]*):\s*(.*?)\s*", line)
        if not match:
            continue
        key, value = match.groups()
        if key == "additionalDirectories":
            current_list = key
            if value and value != "[]":
                result[key].append(value.strip("'\""))
        else:
            current_list = None
            result[key] = value.strip("'\"")
    return result


def summarize_provenance(files):
    summary = {
        "files": [],
        "metadata": None,
        "tspLocation": None,
        "resolvedDependencies": [],
        "issues": [],
    }
    for evidence in files:
        compact = {key: value for key, value in evidence.items() if key != "content"}
        summary["files"].append(compact)
        if evidence["path"].endswith("_metadata.json"):
            metadata, error = parse_json_evidence(evidence)
            if error:
                summary["issues"].append(error)
            elif isinstance(metadata, dict):
                selected = {}
                for key, value in metadata.items():
                    if key in {
                        "apiVersion",
                        "apiVersions",
                        "commit",
                        "repository_url",
                        "typespec_src",
                        "typespecAdditionalOptions",
                        "emitterVersion",
                        "httpClientPythonVersion",
                    } or VERSION_LIKE_KEY.search(key):
                        selected[key] = {
                            "value": value,
                            "kind": version_value_kind(value),
                        }
                summary["metadata"] = selected
        elif evidence["path"].endswith("tsp-location.yaml") and evidence.get("status") == "available":
            summary["tspLocation"] = parse_tsp_location(evidence["content"])
        elif evidence["path"].endswith("package-lock.json") and evidence.get("status") == "available":
            lock_data, error = parse_json_evidence(evidence)
            if error:
                summary["issues"].append(error)
            else:
                summary["resolvedDependencies"] = extract_lock_versions(lock_data)
        elif evidence.get("status") == "available":
            summary["files"][-1]["content"] = evidence["content"]
        if evidence.get("status") in {"unverified", "truncated"}:
            summary["issues"].append(evidence.get("error"))
    metadata = summary.get("metadata") or {}
    tsp_location = summary.get("tspLocation") or {}
    comparisons = (("commit", "commit"), ("typespec_src", "directory"))
    for metadata_key, location_key in comparisons:
        metadata_value = (metadata.get(metadata_key) or {}).get("value")
        location_value = tsp_location.get(location_key)
        if metadata_value and location_value and metadata_value != location_value:
            summary["issues"].append(
                f"Conflicting provenance: _metadata.json {metadata_key}={metadata_value!r}, "
                f"tsp-location.yaml {location_key}={location_value!r}"
            )
    repository_url = (metadata.get("repository_url") or {}).get("value")
    location_repository = tsp_location.get("repo")
    if repository_url and location_repository:
        match = re.fullmatch(
            r"https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?", repository_url
        )
        metadata_repository = match.group(1) if match else repository_url
        if metadata_repository.lower() != location_repository.lower():
            summary["issues"].append(
                "Conflicting provenance: _metadata.json repository_url="
                f"{repository_url!r}, tsp-location.yaml repo={location_repository!r}"
            )
    return summary


def metadata_api_versions(provenance):
    metadata = provenance.get("metadata") or {}
    item = metadata.get("apiVersions") or {}
    return normalize_api_versions(item.get("value"))


def collect_provenance(client, package_path, revision):
    files = [client.read_file(f"{package_path}/{relative_path}", revision) for relative_path in PROVENANCE_PATHS]
    return summarize_provenance(files)


def api_version_drift(package_path, first_revision, latest_revision, first_provenance, latest_provenance):
    drift_errors = first_provenance["issues"] + latest_provenance["issues"]
    versions = {}
    for label, revision, provenance in (
        ("first", first_revision, first_provenance),
        ("latest", latest_revision, latest_provenance),
    ):
        try:
            versions[label] = metadata_api_versions(provenance)
        except ValueError as error:
            versions[label] = None
            drift_errors.append(f"{package_path}/_metadata.json at {label} revision {revision}: {error}")
    first_api_versions, latest_api_versions = versions["first"], versions["latest"]
    return {
        "packagePath": package_path,
        "metadataPath": f"{package_path}/_metadata.json",
        "status": (
            "unverified"
            if first_api_versions is None or latest_api_versions is None
            else "unchanged" if first_api_versions == latest_api_versions else "changed"
        ),
        "firstRevision": first_revision,
        "firstApiVersions": first_api_versions,
        "latestRevision": latest_revision,
        "latestApiVersions": latest_api_versions,
        "error": "; ".join(drift_errors) if (first_api_versions is None or latest_api_versions is None) else None,
    }


def latest_release_version(parsed_changelog):
    for release in parsed_changelog.get("releases", []):
        version = release["heading"].split()[0]
        if version != "0.0.0" and not re.search(r"\(\s*unreleased\s*\)", release["heading"], re.IGNORECASE):
            return version
    return None


def is_released_heading(heading):
    match = re.fullmatch(r"([0-9]+\.[0-9]+\.[0-9]+(?:b[0-9]+)?)\s+\(([0-9]{4}-[0-9]{2}-[0-9]{2})\)", heading)
    if not match or match[1] == "0.0.0":
        return False
    try:
        datetime.date.fromisoformat(match[2])
    except ValueError:
        return False
    return True


def resolve_release_tag(client, package_name, version):
    if not version:
        return {"status": "unverified", "error": "No previous release heading was found at the merge base"}
    tag = f"{package_name}_{version}"
    encoded_tag = urllib.parse.quote(tag, safe="")
    try:
        ref = client.get(f"/repos/{client.repository}/git/ref/tags/{encoded_tag}")
        if not isinstance(ref, dict):
            raise GitHubApiError(f"Tag lookup for {tag} returned a non-object response")
        target = ref.get("object", {})
        if target.get("type") == "tag":
            tag_payload = client.get(f"/repos/{client.repository}/git/tags/{target.get('sha')}")
            if not isinstance(tag_payload, dict):
                raise GitHubApiError(f"Annotated tag lookup for {tag} returned a non-object response")
            target = tag_payload.get("object", {})
        sha = target.get("sha")
        if target.get("type") != "commit" or not isinstance(sha, str) or not SHA_PATTERN.fullmatch(sha):
            raise GitHubApiError(f"Tag {tag} did not resolve to an immutable commit")
        return {"status": "available", "tag": tag, "revision": sha}
    except GitHubApiError as error:
        return {"status": "unverified", "tag": tag, "error": str(error)}


def validated_source_reference(provenance):
    conflicts = [issue for issue in provenance.get("issues", []) if issue.startswith("Conflicting provenance:")]
    if conflicts:
        return {"status": "unverified", "error": "; ".join(conflicts)}
    metadata = provenance.get("metadata") or {}
    repository_item = metadata.get("repository_url") or {}
    commit_item = metadata.get("commit") or {}
    repository_url = repository_item.get("value")
    commit = commit_item.get("value")
    tsp_location = provenance.get("tspLocation") or {}
    repository = tsp_location.get("repo")
    if repository_url:
        match = re.fullmatch(
            r"https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?", repository_url
        )
        repository = match.group(1) if match else None
    commit = commit or tsp_location.get("commit")
    match = REPOSITORY_PATTERN.fullmatch(repository or "")
    if not match or not isinstance(commit, str) or not SHA_PATTERN.fullmatch(commit):
        return {
            "status": "unverified",
            "error": "Specification repository URL or commit was missing or invalid",
        }
    return {"status": "available", "repository": repository, "revision": commit}


def authorize_manual_run(repository, event_name, actor, triggering_actor, ref):
    if event_name != "workflow_dispatch":
        return
    if repository.casefold() != "azure/azure-sdk-for-python":
        raise GitHubApiError("manual_repository_forbidden: Run reviews in Azure/azure-sdk-for-python.")
    automated = actor == "github-actions[bot]" and triggering_actor in ("github-actions[bot]", "msyyc")
    if not automated and (actor.casefold() != "msyyc" or triggering_actor.casefold() != "msyyc"):
        raise GitHubApiError("manual_actor_forbidden: Only msyyc may dispatch or rerun a manual review.")
    if ref != DEFAULT_REF:
        raise GitHubApiError("manual_ref_forbidden: Reviews must run from the upstream default branch.")


def authorize_current_run():
    authorize_manual_run(
        os.environ.get("GH_REPOSITORY", ""),
        os.environ.get("GITHUB_EVENT_NAME", ""),
        os.environ.get("GITHUB_ACTOR", ""),
        os.environ.get("GITHUB_TRIGGERING_ACTOR", ""),
        os.environ.get("GITHUB_REF", ""),
    )
    if os.environ.get("GITHUB_ACTOR") == "github-actions[bot]":
        with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as source:
            event = json.load(source)
        target = resolve_review_target(
            GitHubClient(os.environ["GH_REPOSITORY"], os.environ["GH_TOKEN"]),
            event,
            os.environ["GITHUB_EVENT_NAME"],
            os.environ["GITHUB_ACTOR"],
            os.environ["GITHUB_TRIGGERING_ACTOR"],
            os.environ["GITHUB_REF"],
        )
        if (
            target["pr_number"] != os.environ["PR_NUMBER"]
            or target["head_sha"] != os.environ["REVIEW_HEAD_SHA"]
        ):
            raise GitHubApiError("wrong_review_target: The current request does not match the reused PR or head.")


def resolve_review_target(client, event, event_name, actor, triggering_actor, ref):
    """Resolve a fixed review target before exposing any evidence to the agent."""
    repository = client.repository
    if event_name != "workflow_dispatch":
        raise GitHubApiError("invalid_trigger: Expected workflow_dispatch.")
    authorize_manual_run(repository, event_name, actor, triggering_actor, ref)
    inputs = event.get("inputs", {})
    number = inputs.get("pr_number")
    if not isinstance(number, str) or not re.fullmatch(r"[1-9][0-9]{0,9}", number):
        raise GitHubApiError("invalid_pr_number: pr_number must be a positive decimal PR number.")
    pr_number = int(number)
    if actor == "github-actions[bot]":
        try:
            request = authorized_request(
                client,
                inputs.get("request_run_id"),
                inputs.get("request_event_id"),
                number,
                inputs.get("head_sha"),
            )
        except (ValueError, KeyError, TypeError) as error:
            raise GitHubApiError(f"invalid_review_request: {error}") from error
        if not request or not inputs.get("request_event_id"):
            raise GitHubApiError("invalid_review_request: The label request is missing, stale or withdrawn.")
        return {"pr_number": request["pr_number"], "head_sha": request["head_sha"]}

    pull = client.get(f"/repos/{repository}/pulls/{pr_number}")
    if (
        pull.get("number") != pr_number
        or (pull.get("base", {}).get("repo") or {}).get("full_name", "").casefold() != repository.casefold()
    ):
        raise GitHubApiError("wrong_review_target: GitHub returned a different PR or base repository.")
    head = pull.get("head") or {}
    head_sha = head.get("sha")
    if not isinstance(head_sha, str) or not SHA_PATTERN.fullmatch(head_sha):
        raise GitHubApiError("invalid_head_revision: The PR must have an immutable head SHA.")
    head_repository = head.get("repo") or {}
    owner = head_repository.get("owner") or {}
    if (
        owner.get("login", "").casefold() != "azure"
        or owner.get("type") != "Organization"
        or not head_repository.get("full_name", "").casefold().startswith("azure/")
    ):
        raise GitHubApiError("manual_source_forbidden: The SDK PR source repository must belong to Azure.")
    return {"pr_number": str(pr_number), "head_sha": head_sha}


def resolve_target():
    with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as source:
        event = json.load(source)
    target = resolve_review_target(
        GitHubClient(os.environ["GH_REPOSITORY"], os.environ["GH_TOKEN"]),
        event,
        os.environ["GITHUB_EVENT_NAME"],
        os.environ["GITHUB_ACTOR"],
        os.environ["GITHUB_TRIGGERING_ACTOR"],
        os.environ["GITHUB_REF"],
    )
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        for name, value in target.items():
            output.write(f"{name}={value}\n")
    print(json.dumps({"reviewTarget": target, "event": os.environ["GITHUB_EVENT_NAME"]}))


def collect():
    repository = os.environ["GH_REPOSITORY"]
    pr_number = int(os.environ["PR_NUMBER"])
    client = GitHubClient(repository, os.environ["GH_TOKEN"])

    rules_revision = os.environ.get("REVIEW_TOOLING_SHA")
    if not isinstance(rules_revision, str) or not SHA_PATTERN.fullmatch(rules_revision):
        raise GitHubApiError("REVIEW_TOOLING_SHA must pin review rules to the trusted workflow commit.")
    rules_file = client.read_file(MANAGEMENT_RULES_PATH, rules_revision)
    if rules_file.get("status") != "available":
        raise GitHubApiError(rules_file.get("error", "Could not load review rules"))
    management_review_rules = rules_file["content"].strip()

    pull_request = client.get(f"/repos/{repository}/pulls/{pr_number}")
    expected_changed_files = pull_request.get("changed_files")
    latest_revision = pull_request.get("head", {}).get("sha")
    base_revision = pull_request.get("base", {}).get("sha")
    if not isinstance(expected_changed_files, int) or expected_changed_files < 0:
        raise GitHubApiError("Pull request metadata did not contain a valid changed_files count")
    if not all(isinstance(value, str) and SHA_PATTERN.fullmatch(value) for value in (latest_revision, base_revision)):
        raise GitHubApiError("Pull request metadata did not contain valid base and head SHAs")
    expected_head = os.environ.get("REVIEW_HEAD_SHA")
    if expected_head and latest_revision != expected_head:
        raise GitHubApiError("PR head changed since the triggering event; rerun against the current head")

    compare = client.get(f"/repos/{repository}/compare/{base_revision}...{latest_revision}")
    merge_base_revision = compare.get("merge_base_commit", {}).get("sha")
    if not isinstance(merge_base_revision, str) or not SHA_PATTERN.fullmatch(merge_base_revision):
        raise GitHubApiError("The compare API did not return a valid merge-base SHA")

    changed_files, file_list_truncated = client.paged_get(
        f"/repos/{repository}/pulls/{pr_number}/files", max_items=3000
    )
    package_discovery_complete = len(changed_files) == expected_changed_files and not file_list_truncated
    package_discovery_error = None
    if not package_discovery_complete:
        package_discovery_error = (
            "Management package discovery is incomplete: pull request metadata reports "
            f"{expected_changed_files} changed files, the API returned {len(changed_files)}, "
            "or the bounded pagination limit was reached."
        )

    package_paths = sorted(
        {
            match.group(1)
            for item in changed_files
            for field in ("filename", "previous_filename")
            for path in (item.get(field),)
            if isinstance(path, str)
            for match in (PACKAGE_PATTERN.match(path),)
            if match
        }
    )
    commits, commits_truncated = client.paged_get(f"/repos/{repository}/pulls/{pr_number}/commits", max_items=250)
    commit_shas = [item.get("sha") for item in commits if isinstance(item.get("sha"), str)]
    expected_commits = pull_request.get("commits")
    commit_discovery_complete = (
        isinstance(expected_commits, int)
        and not isinstance(expected_commits, bool)
        and expected_commits > 0
        and len(commits) == expected_commits
        and len(commit_shas) == len(commits)
        and not commits_truncated
    )
    if not commit_shas:
        raise GitHubApiError("Pull request metadata returned an empty commit list")
    first_revision = commit_shas[0]

    drift_results = []
    breaking_change_context = []
    for package_path in package_paths:
        remaining_requests = MAX_API_REQUESTS - client.request_count - int(bool(expected_head))
        if remaining_requests < MAX_PACKAGE_API_REQUESTS:
            reason = (
                f"Needs human review: evidence collection for {package_path} was skipped because only "
                f"{remaining_requests} API requests remain; a package requires a budget of up to "
                f"{MAX_PACKAGE_API_REQUESTS} requests (four provenance snapshots, two changelogs, "
                "and two tag lookups). Completed package results are preserved."
            )
            unavailable = {"status": "unverified", "error": reason}
            drift_results.append(
                {
                    "packagePath": package_path,
                    "metadataPath": f"{package_path}/_metadata.json",
                    "status": "unverified",
                    "firstRevision": first_revision,
                    "firstApiVersions": None,
                    "latestRevision": latest_revision,
                    "latestApiVersions": None,
                    "error": reason,
                }
            )
            breaking_change_context.append(
                {
                    "packagePath": package_path,
                    "changelogPath": f"{package_path}/CHANGELOG.md",
                    "baseChangelogPath": None,
                    "mergeBaseRevision": merge_base_revision,
                    "latestRevision": latest_revision,
                    "status": "unverified",
                    "introducedEntries": [],
                    "releases": [],
                    "emptyBreakingChangeSections": [],
                    "collectionIssues": [reason],
                    "releaseBaseline": unavailable,
                    "provenance": {"mergeBase": unavailable, "latest": unavailable},
                    "specificationSources": {"mergeBase": unavailable, "latest": unavailable, "release": unavailable},
                }
            )
            continue
        first_provenance = collect_provenance(client, package_path, first_revision)
        latest_provenance = collect_provenance(client, package_path, latest_revision)
        drift_results.append(
            api_version_drift(package_path, first_revision, latest_revision, first_provenance, latest_provenance)
        )

        head_changelog_path = f"{package_path}/CHANGELOG.md"
        changelog_change = next(
            (item for item in changed_files if item.get("filename") == head_changelog_path), None
        )
        base_changelog_path = (
            changelog_change.get("previous_filename")
            if changelog_change and changelog_change.get("status") == "renamed"
            else head_changelog_path
        )
        old_file = client.read_file(base_changelog_path, merge_base_revision)
        new_file = client.read_file(head_changelog_path, latest_revision)
        collection_issues = []
        old_parsed = {"entries": [], "emptySections": [], "releases": []}
        new_parsed = {"entries": [], "emptySections": [], "releases": []}
        baseline_available = old_file.get("status") == "available" or (
            old_file.get("status") == "missing"
            and changelog_change is not None
            and changelog_change.get("status") == "added"
        )
        if old_file.get("status") == "available":
            old_parsed = parse_breaking_changes(old_file["content"])
        elif not baseline_available:
            collection_issues.append(
                old_file.get("error") or f"Merge-base changelog was unavailable: {base_changelog_path}"
            )
        if new_file.get("status") == "available":
            new_parsed = parse_breaking_changes(new_file["content"])
        else:
            collection_issues.append(new_file.get("error"))

        introduced = (
            introduced_breaking_changes(old_parsed["entries"], new_parsed["entries"])
            if baseline_available and new_file.get("status") == "available"
            else []
        )
        merge_base_provenance = collect_provenance(client, package_path, merge_base_revision)
        package_changes = [
            item
            for item in changed_files
            if any(
                isinstance(item.get(field), str) and item[field].startswith(f"{package_path}/")
                for field in ("filename", "previous_filename")
            )
        ]
        initial_release = False
        if (
            package_discovery_complete
            and changelog_change is not None
            and changelog_change.get("status") == "added"
            and old_file.get("status") == "missing"
            and new_file.get("status") == "available"
            and len(new_parsed["releases"]) == 1
            and is_released_heading(new_parsed["releases"][0]["heading"])
            and not new_parsed["entries"]
            and not new_parsed["emptySections"]
            and all(item.get("status") == "added" and not item.get("previous_filename") for item in package_changes)
            and all(file.get("status") == "missing" for file in merge_base_provenance["files"])
        ):
            # File-level 404s alone cannot distinguish a new package from missing provenance.
            encoded_path = urllib.parse.quote(package_path, safe="/")
            try:
                client.get(f"/repos/{repository}/contents/{encoded_path}?ref={merge_base_revision}")
            except GitHubApiError as error:
                if error.status == 404:
                    initial_release = True
                else:
                    collection_issues.append(str(error))

        previous_version = latest_release_version(old_parsed)
        if initial_release:
            release_baseline = {
                "status": "not_applicable",
                "reason": (
                    f"Initial release: the complete changed-file list adds {package_path}, its directory is "
                    f"absent at merge base {merge_base_revision}, and its only release has no Breaking Changes "
                    "entries or empty Breaking Changes sections. No previous release baseline is required."
                ),
            }
            merge_base_provenance.update(
                status="not_applicable",
                reason=release_baseline["reason"],
                issues=[],
                files=[
                    {
                        "path": file["path"],
                        "revision": file["revision"],
                        "status": "not_applicable",
                        "reason": release_baseline["reason"],
                        "retrieval": file,
                    }
                    for file in merge_base_provenance["files"]
                ],
            )
        else:
            release_baseline = resolve_release_tag(client, package_path.rsplit("/", 1)[-1], previous_version)
        if release_baseline["status"] == "available":
            release_baseline["provenance"] = collect_provenance(
                client, package_path, release_baseline["revision"]
            )
            release_baseline["differsFromMergeBase"] = release_baseline["revision"] != merge_base_revision
            release_baseline["basis"] = (
                "Inferred from the newest release heading at the merge base; the changelog generator's exact "
                "comparison target is not recorded by CHANGELOG.md."
            )
        elif release_baseline["status"] == "unverified":
            collection_issues.append(release_baseline.get("error"))

        collection_issues.extend(merge_base_provenance["issues"])
        collection_issues.extend(latest_provenance["issues"])
        if release_baseline.get("provenance"):
            collection_issues.extend(release_baseline["provenance"]["issues"])
        collection_issues = list(dict.fromkeys(issue for issue in collection_issues if issue))
        breaking_change_context.append(
            {
                "packagePath": package_path,
                "changelogPath": head_changelog_path,
                "baseChangelogPath": base_changelog_path,
                "mergeBaseRevision": merge_base_revision,
                "latestRevision": latest_revision,
                "status": "unverified" if collection_issues else "complete",
                "introducedEntries": introduced,
                "releases": new_parsed["releases"],
                "emptyBreakingChangeSections": new_parsed["emptySections"],
                "collectionIssues": [issue for issue in collection_issues if issue],
                "releaseBaseline": release_baseline,
                "provenance": {
                    "mergeBase": merge_base_provenance,
                    "latest": latest_provenance,
                },
                "specificationSources": {
                    "mergeBase": (
                        release_baseline if initial_release else validated_source_reference(merge_base_provenance)
                    ),
                    "latest": validated_source_reference(latest_provenance),
                    "release": (
                        release_baseline
                        if initial_release
                        else (
                            validated_source_reference(release_baseline["provenance"])
                            if release_baseline.get("provenance")
                            else {"status": "unverified", "error": "Release provenance was unavailable"}
                        )
                    ),
                },
            }
        )

    context = {
        "schemaVersion": "2",
        "reviewDate": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
        "repository": repository,
        "pullRequestNumber": pr_number,
        "toolingRevision": os.environ.get("REVIEW_TOOLING_SHA"),
        "rulesSource": f"{MANAGEMENT_RULES_PATH}@{rules_revision}",
        "mgmtSdkCodeReviewRules": management_review_rules,
        "packageDiscovery": {
            "status": "complete" if package_discovery_complete else "unverified",
            "expectedChangedFiles": expected_changed_files,
            "returnedChangedFiles": len(changed_files),
            "error": package_discovery_error,
        },
        "affectedPackages": package_paths,
        "changedFiles": [
            {
                "filename": item.get("filename"),
                "previousFilename": item.get("previous_filename"),
                "status": item.get("status"),
                "additions": item.get("additions"),
                "deletions": item.get("deletions"),
            }
            for item in changed_files
        ],
        "firstRevision": first_revision,
        "latestRevision": latest_revision,
        "mergeBaseRevision": merge_base_revision,
        "commitDiscovery": {
            "status": "complete" if commit_discovery_complete else "unverified",
            "expectedCommits": expected_commits,
            "returnedCommits": len(commits),
            "error": (
                None
                if commit_discovery_complete
                else f"PR commit discovery is incomplete: expected {expected_commits!r}, returned {len(commits)} "
                f"with {len(commit_shas)} commit SHAs; the commit endpoint is limited to 250 commits "
                "and bounded pagination may be incomplete."
            ),
        },
        "apiVersionDrift": drift_results,
        "breakingChangeContext": breaking_change_context,
        "collectionLimits": {
            "maxApiResponseBytes": MAX_API_RESPONSE_BYTES,
            "maxTextFileBytes": MAX_TEXT_FILE_BYTES,
            "maxPages": MAX_PAGES,
            "maxApiRequests": MAX_API_REQUESTS,
            "maxPackageApiRequests": MAX_PACKAGE_API_REQUESTS,
            "apiTimeoutSeconds": API_TIMEOUT_SECONDS,
            "githubApiRequests": client.request_count,
        },
    }
    collect_review_sources(client, context)
    collect_suppression_sources(context, SuppressionAuthority(client))
    if expected_head:
        current = client.get(f"/repos/{repository}/pulls/{pr_number}")
        if (
            current.get("head", {}).get("sha") != latest_revision
            or current.get("base", {}).get("sha") != base_revision
            or current.get("changed_files") != expected_changed_files
            or current.get("commits") != expected_commits
        ):
            raise GitHubApiError("PR changed during evidence collection; rerun to collect a consistent snapshot")
        context["collectionLimits"]["githubApiRequests"] = client.request_count
    with open("review-context.json", "w", encoding="utf-8") as output:
        json.dump(context, output, indent=2)
        output.write("\n")


def collect_suppression_sources(context, authority):
    byte_count = sum(len(record["content"].encode()) for record in context["sources"])
    for breaking in context["breakingChangeContext"]:
        location = suppression_location(breaking)
        if not breaking["introducedEntries"] or location is None:
            continue
        repository, revision, path = location
        if MAX_SNAPSHOT_BYTES - byte_count < MAX_TEXT_FILE_BYTES:
            context.setdefault("sourceCollectionIssues", []).append(
                f"{breaking['packagePath']}: Insufficient snapshot text budget for suppression lookup."
            )
            continue
        approval = authority.approve(repository, revision)
        if approval is None:
            context.setdefault("sourceCollectionIssues", []).append(
                f"{breaking['packagePath']}: Suppression approval authority is unverified; "
                "breaking changes remain reviewable."
            )
            continue
        record = read_public_specification_file(repository, revision, path)
        source = source_record(repository, record, breaking["packagePath"], "specification")
        source["roles"].append("suppression")
        source["suppressionApproval"] = approval
        context["sources"].append(source)
        byte_count += len(source["content"].encode())


def collect_review_sources(client, context):
    """Collect bounded package data without importing or executing any PR code."""
    context["sources"] = []
    context["sourceCollectionIssues"] = []
    byte_count = 0

    def read(path):
        key = (path, context["latestRevision"])
        if key not in client.files and client.request_count >= MAX_API_REQUESTS - 1:
            client.files[key] = {
                "path": path,
                "revision": context["latestRevision"],
                "status": "unverified",
                "error": "Evidence request budget exhausted; completed evidence is preserved.",
            }
        else:
            client.read_file(*key)
        return client.files[key]

    for package in context["affectedPackages"]:
        paths = {
            f"{package}/{name}" for name in ("README.md", "api.md", "_metadata.json", "pyproject.toml", "CHANGELOG.md")
        }
        project_path = f"{package}/pyproject.toml"
        project = read(project_path)
        if project.get("status") == "available":
            try:
                attr = (
                    tomllib.loads(project["content"])
                    .get("tool", {})
                    .get("setuptools", {})
                    .get("dynamic", {})
                    .get("version", {})
                    .get("attr", "")
                )
                if re.fullmatch(r"azure\.mgmt\.(?:[A-Za-z_][A-Za-z0-9_]*\.)+_version\.VERSION", attr):
                    version_path = attr.rsplit(".", 1)[0].replace(".", "/") + ".py"
                    paths.update(
                        {
                            f"{package}/{version_path}",
                            f"{package}/{version_path.rsplit('/', 1)[0]}/_client.py",
                            f"{package}/{version_path.rsplit('/', 1)[0]}/aio/_client.py",
                        }
                    )
            except (ValueError, TypeError, AttributeError) as error:
                context["sourceCollectionIssues"].append(
                    f"{package}/pyproject.toml cannot identify version data: {error}"
                )
        for changed in context["changedFiles"]:
            path = changed["filename"]
            if path.startswith(package + "/") and path.endswith(("/_client.py", "/_version.py")):
                paths.add(path)
        if not any(path.endswith("/_version.py") for path in paths):
            context["sourceCollectionIssues"].append(
                f"{package}: version/client paths were not discoverable from literal packaging metadata or changed files."
            )
        if len(paths) > 16:
            context["sourceCollectionIssues"].append(f"{package}: source discovery exceeded the 16-file package limit.")
        for path in sorted(paths, key=lambda path: (path != project_path, path))[:16]:
            read(path)
        for (path, revision), evidence in client.files.items():
            if not path.startswith(package + "/"):
                continue
            if not allowed_sdk_file(path[len(package) + 1 :], "Version consistency"):
                continue
            evidence = dict(evidence)
            size = len(evidence.get("content", "").encode())
            if byte_count + size > MAX_SNAPSHOT_BYTES:
                evidence.update(status="truncated", error="Total snapshot text budget exhausted.")
                evidence.pop("content", None)
            else:
                byte_count += size
            context["sources"].append(source_record(context["repository"], evidence, package))
    context["deterministicChecks"] = {
        package: dict(zip(("checks", "findings"), deterministic_checks(context, package)))
        for package in context["affectedPackages"]
    }
    context["collectionLimits"]["githubApiRequests"] = client.request_count


if __name__ == "__main__":
    if sys.argv[1:] == ["target"]:
        resolve_target()
    elif not sys.argv[1:]:
        collect()
    else:
        raise SystemExit("Usage: mgmt_sdk_review_context.py [target]")
