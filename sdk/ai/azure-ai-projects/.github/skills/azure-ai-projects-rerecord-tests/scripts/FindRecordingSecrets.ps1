# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

# Scans Test Proxy recording files for values that look like unsanitized secrets. Reports the file, line, rule, and
# property or header name of each finding, and never the value itself.

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [AllowEmptyCollection()]
    [string[]]$Path,

    [string]$PythonExecutable
)

$ErrorActionPreference = "Stop"
if (-not $PythonExecutable) {
    $PythonExecutable = "python"
}
$files = @($Path | Where-Object { $_ } | ForEach-Object { (Resolve-Path -LiteralPath $_).Path })
if ($files.Count -eq 0) {
    return
}

$scannerSource = @'
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

SECRET_HEADERS = {
    "authorization",
    "proxy-authorization",
    "api-key",
    "x-api-key",
    "ocp-apim-subscription-key",
    "x-ms-authorization-auxiliary",
}
SECRET_PROPERTIES = {
    "access_token",
    "accesstoken",
    "account_key",
    "accountkey",
    "api_key",
    "apikey",
    "client_secret",
    "clientsecret",
    "password",
    "refresh_token",
    "sas_token",
    "sastoken",
    "secret",
}
SANITIZED = re.compile(
    r"(?i)(?:(?:bearer|basic|sharedkey)\s+)?(?:sanitized.*|fake.*|redacted|\*+|0+|"
    r"00000000-0000-0000-0000-000000000000|<[^>]*>)"
)
TEXT_RULES = (
    ("jwt", re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"), 0),
    ("sas-signature", re.compile(r"(?i)[?&]sig=([^&\"'\s\\]+)"), 1),
    ("account-key", re.compile(r"(?i)AccountKey=([^;\"'\s\\]+)"), 1),
)


def is_sanitized(value: str) -> bool:
    stripped = value.strip()
    return not stripped or SANITIZED.fullmatch(stripped) is not None


def line_of(text: str, value: str) -> int:
    """Return the first line that contains the value as JSON-escaped text, or 0 if it can't be located."""
    escaped_once = json.dumps(value)[1:-1]
    for candidate in (escaped_once, json.dumps(escaped_once)[1:-1], value):
        index = text.find(candidate)
        if index >= 0:
            return text.count("\n", 0, index) + 1
    return 0


def embedded_payloads(text: str) -> list:
    """Parse JSON documents embedded in a string body, either whole or as server-sent event data lines."""
    stripped = text.strip()
    if stripped[:1] in ("{", "["):
        try:
            return [json.loads(stripped)]
        except ValueError:
            pass
    payloads = []
    for line in text.splitlines():
        if line.startswith("data:"):
            data = line[5:].strip()
            if data[:1] in ("{", "["):
                try:
                    payloads.append(json.loads(data))
                except ValueError:
                    continue
    return payloads


def walk(value, parent, findings: list, raw: str) -> None:
    if isinstance(value, dict):
        for name, child in value.items():
            lowered = str(name).lower()
            rule = None
            if lowered in SECRET_HEADERS:
                rule = "secret-header"
            elif lowered in SECRET_PROPERTIES:
                rule = "secret-property"
            elif lowered == "key" and str(parent).lower() == "credentials":
                rule = "credentials-key"
            if rule:
                for item in child if isinstance(child, list) else [child]:
                    if isinstance(item, str) and not is_sanitized(item):
                        findings.append({"Line": line_of(raw, item), "Rule": rule, "Name": str(name)})
            walk(child, name, findings, raw)
    elif isinstance(value, list):
        for child in value:
            walk(child, parent, findings, raw)
    elif isinstance(value, str) and len(value) > 1:
        for payload in embedded_payloads(value):
            walk(payload, parent, findings, raw)


results = []
for file_name in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines():
    if not file_name:
        continue
    raw = Path(file_name).read_text(encoding="utf-8-sig")
    findings: list = []
    for rule, pattern, group in TEXT_RULES:
        for match in pattern.finditer(raw):
            if group and is_sanitized(match.group(group)):
                continue
            findings.append({"Line": raw.count("\n", 0, match.start()) + 1, "Rule": rule, "Name": ""})
    try:
        walk(json.loads(raw), None, findings, raw)
    except ValueError:
        findings.append({"Line": 0, "Rule": "invalid-json", "Name": ""})
    unique = {(item["Line"], item["Rule"], item["Name"]) for item in findings}
    for line, rule, name in sorted(unique):
        results.append({"File": file_name, "Line": line, "Rule": rule, "Name": name})

print(json.dumps(results))
'@

$listPath = Join-Path ([System.IO.Path]::GetTempPath()) ("recording-secret-scan-{0}.txt" -f [guid]::NewGuid())
try {
    [System.IO.File]::WriteAllLines($listPath, [string[]]$files, [System.Text.UTF8Encoding]::new($false))
    $output = @($scannerSource | & $PythonExecutable - $listPath)
    if ($LASTEXITCODE -ne 0) {
        throw "The recording secret scan failed."
    }
} finally {
    Remove-Item -LiteralPath $listPath -Force -ErrorAction SilentlyContinue
}
@(($output -join [Environment]::NewLine) | ConvertFrom-Json) | Where-Object { $_ }
