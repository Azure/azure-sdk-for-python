# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

# Re-records azure-ai-projects service tests with the Test Proxy, verifies the recordings in playback with sanitized
# default values only, scans the changed recordings for secrets, and optionally pushes them to Azure/azure-sdk-assets,
# which updates the Tag in each affected assets.json file.

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [string[]]$Tests,

    [string]$Keyword,

    [ValidateSet("record-and-playback", "playback-only")]
    [string]$Mode,

    [ValidateSet("main", "feature/azure-ai-projects/vnext")]
    [string]$BaseBranch,

    [string]$EnvFile,
    [string]$PythonExecutable,
    [string]$PackageRoot,
    [string]$RecordingConflictCheckScript,
    [string]$RecordingCleanupScript,
    [string]$RecordingManagerScript,
    [switch]$Run,
    [switch]$ConfirmSelection,
    [switch]$ConfirmRecording,
    [switch]$Push,
    [switch]$ConfirmPush
)

$ErrorActionPreference = "Stop"
if ([string]::IsNullOrWhiteSpace($Mode)) {
    throw "Mode is required. Choose record-and-playback or playback-only."
}
if ($PackageRoot) {
    $packageRoot = (Get-Item -LiteralPath (Resolve-Path -LiteralPath $PackageRoot).Path).FullName
} else {
    $packageRoot = (Get-Item -LiteralPath (Resolve-Path (Join-Path $PSScriptRoot "..\..\..\..")).Path).FullName
}
if (-not $PythonExecutable) {
    $windowsVenvPython = Join-Path $packageRoot ".venv\Scripts\python.exe"
    $posixVenvPython = Join-Path $packageRoot ".venv\bin\python"
    if (Test-Path -LiteralPath $windowsVenvPython) {
        $PythonExecutable = $windowsVenvPython
    } elseif (Test-Path -LiteralPath $posixVenvPython) {
        $PythonExecutable = $posixVenvPython
    } else {
        $PythonExecutable = "python"
    }
}
if (-not $EnvFile) {
    $EnvFile = Join-Path $packageRoot ".env"
}

$repositoryRoot = (& git -C $packageRoot rev-parse --show-toplevel 2>$null)
if ($LASTEXITCODE -ne 0 -or -not $repositoryRoot) {
    throw "The package root '$packageRoot' is not inside a git repository."
}
$repositoryRoot = (Get-Item -LiteralPath $repositoryRoot.Trim()).FullName

$recordSampleScripts = Join-Path $PSScriptRoot "..\..\azure-ai-projects-record-sample\scripts"
$environmentFileScanner = Join-Path $recordSampleScripts "GetEnvironmentFileVariables.ps1"
if (-not $RecordingConflictCheckScript) {
    $RecordingConflictCheckScript = Join-Path $recordSampleScripts "TestRecordingGitConflicts.ps1"
}
if (-not $RecordingCleanupScript) {
    $RecordingCleanupScript = Join-Path $recordSampleScripts "ResetRecordingState.ps1"
}
if (-not $RecordingManagerScript) {
    $RecordingManagerScript = Join-Path $repositoryRoot "scripts\manage_recordings.py"
}
$resolver = Join-Path $PSScriptRoot "ResolveTestRecordings.ps1"
$secretScanner = Join-Path $PSScriptRoot "FindRecordingSecrets.ps1"

# Settings that the test harness reads when it runs live or pushes recordings. Passed through from .env when set.
$harnessNames = @(
    "AZURE_TEST_USE_CLI_AUTH",
    "AZURE_TEST_USE_PWSH_AUTH",
    "AZURE_TEST_USE_AZD_AUTH",
    "AZURE_TEST_FORCE_FALLBACK_DAC",
    "AZURE_TENANT_ID",
    "AZURE_CLIENT_ID",
    "AZURE_CLIENT_SECRET",
    "PROXY_URL",
    "PROXY_MANUAL_START"
)
$pushIdentityNames = @("GIT_COMMIT_OWNER", "GIT_COMMIT_EMAIL")
$flags = @{
    record = @("--azure_test_run_live=true", "--azure_skip_live_recording=false")
    playback = @("--azure_test_run_live=false", "--azure_skip_live_recording=true")
}
$steps = switch ($Mode) {
    "record-and-playback" { @("record", "playback") }
    "playback-only" { @("playback") }
}
$recording = $steps -contains "record"

function ConvertTo-ComparablePath {
    param([string]$Path)
    $full = [System.IO.Path]::GetFullPath($Path).Replace("\", "/")
    if ($env:OS -eq "Windows_NT") { $full.ToLowerInvariant() } else { $full }
}

function Get-AssetsClone {
    param([string]$AssetsJson)
    $assetsRoot = Join-Path $repositoryRoot ".assets"
    $entries = @()
    $breadcrumbDirectory = Join-Path $assetsRoot "breadcrumb"
    $singleBreadcrumb = Join-Path $assetsRoot ".breadcrumb"
    if (Test-Path -LiteralPath $breadcrumbDirectory -PathType Container) {
        $entries += @(Get-ChildItem -LiteralPath $breadcrumbDirectory -File -Filter "*.breadcrumb" |
                ForEach-Object { Get-Content -LiteralPath $_.FullName })
    }
    if (Test-Path -LiteralPath $singleBreadcrumb -PathType Leaf) {
        $entries += @(Get-Content -LiteralPath $singleBreadcrumb)
    }
    foreach ($entry in $entries) {
        $parts = $entry.Trim().Split(";")
        if ($parts.Count -ge 2 -and $parts[0].Replace("\", "/") -eq $AssetsJson) {
            $clone = Join-Path $assetsRoot $parts[1].Trim()
            if (Test-Path -LiteralPath (Join-Path $clone ".git")) {
                return $clone
            }
        }
    }
    $null
}

function Get-ChangedRecordings {
    param([string]$Clone)
    $output = & git -C $Clone status --porcelain=v1 -z --untracked-files=all 2>$null
    if ($LASTEXITCODE -ne 0) {
        throw "Unable to read the recording changes in '$Clone'."
    }
    $records = @(($output -join "") -split "`0" | Where-Object { $_ })
    $changes = [System.Collections.Generic.List[object]]::new()
    for ($index = 0; $index -lt $records.Count; $index++) {
        $status = $records[$index].Substring(0, 2)
        $relative = $records[$index].Substring(3)
        if ($status.Contains("R") -or $status.Contains("C")) {
            $index++
        }
        $changes.Add([pscustomobject]@{
                Status = $status.Trim()
                Path = $relative
                FullPath = Join-Path $Clone $relative
            })
    }
    $changes
}

function Read-AssetsTag {
    param([string]$AssetsJson)
    [string](Get-Content -LiteralPath (Join-Path $repositoryRoot $AssetsJson) -Raw | ConvertFrom-Json).Tag
}

$resolution = & $resolver -Tests $Tests -Keyword $Keyword -PackageRoot $packageRoot -PythonExecutable $PythonExecutable
$nodes = @($resolution.Nodes)
$sampleNodes = @($nodes | Where-Object { $_.TestFile.StartsWith("tests/samples/") })
if ($sampleNodes.Count -gt 0) {
    throw "The selection includes sample tests. Record them with the azure-ai-projects-record-sample skill instead:$([Environment]::NewLine)$(($sampleNodes.NodeId | Select-Object -First 10) -join [Environment]::NewLine)"
}
$unmappedNodes = @($nodes | Where-Object { -not $_.AssetsJson })
if ($unmappedNodes.Count -gt 0) {
    throw "No assets.json file governs these tests:$([Environment]::NewLine)$($unmappedNodes.NodeId -join [Environment]::NewLine)"
}
$groups = @($nodes | Group-Object -Property AssetsJson | Sort-Object Name)

$requiredNames = @($nodes | ForEach-Object { $_.RequiredNames } | Where-Object { $_ } | Sort-Object -Unique)
$optionalNames = @(
    $nodes | ForEach-Object { $_.OptionalNames } | Where-Object { $_ -and $_ -notin $requiredNames } | Sort-Object -Unique
)
$envByName = @{}
if (($recording -or $Push) -and (Test-Path -LiteralPath $EnvFile -PathType Leaf)) {
    foreach ($variable in @(& $environmentFileScanner -EnvFile $EnvFile -PackageRoot $packageRoot -PythonExecutable $PythonExecutable -IncludeValues)) {
        $envByName[$variable.Name] = [string]$variable.Value
    }
}
$optionMap = @{}
foreach ($key in @($resolution.ServicePreparerKeys)) {
    $optionMap[$key.ToUpperInvariant()] = $key
}
$missingNames = @($requiredNames | Where-Object { -not $envByName.ContainsKey($_) })
$emptyNames = @($requiredNames | Where-Object { $envByName.ContainsKey($_) -and [string]::IsNullOrEmpty($envByName[$_]) })
$commandLineValues = [ordered]@{}
$processValues = [ordered]@{}
foreach ($name in @($requiredNames) + @($optionalNames) + $harnessNames) {
    if (-not $envByName.ContainsKey($name) -or [string]::IsNullOrEmpty($envByName[$name])) {
        continue
    }
    if ($optionMap.ContainsKey($name)) {
        $commandLineValues[$optionMap[$name]] = $envByName[$name]
    } else {
        $processValues[$name] = $envByName[$name]
    }
}
$pushValues = [ordered]@{}
foreach ($name in $pushIdentityNames) {
    if ($envByName.ContainsKey($name) -and -not [string]::IsNullOrEmpty($envByName[$name])) {
        $pushValues[$name] = $envByName[$name]
    }
}

$conflictResults = @()
if ($recording -or $Push) {
    foreach ($group in $groups) {
        $conflictArguments = @{ PackageRoot = $packageRoot; AssetsJsonPath = (Join-Path $repositoryRoot $group.Name) }
        if ($BaseBranch) {
            $conflictArguments.BaseBranch = $BaseBranch
        }
        $conflictResults += & $RecordingConflictCheckScript @conflictArguments
    }
}

Write-Output "Mode: $Mode"
Write-Output "Tests: $($nodes.Count)"
foreach ($group in $groups) {
    Write-Output "Assets: $($group.Name) (Tag $(Read-AssetsTag $group.Name)): $($group.Count) test(s)"
    foreach ($node in @($group.Group | Select-Object -First 25)) {
        Write-Output "  $($node.NodeId)"
    }
    if ($group.Count -gt 25) {
        Write-Output "  ... and $($group.Count - 25) more"
    }
}
if ($recording) {
    Write-Output "Required: $($requiredNames -join ', ')"
    Write-Output "Missing: $($missingNames -join ', ')"
    Write-Output "Empty: $($emptyNames -join ', ')"
    $usedNames = @(@($commandLineValues.Keys | ForEach-Object { $_.ToUpperInvariant() }) + @($processValues.Keys) | Sort-Object)
    Write-Output "Environment variables used: $(if ($usedNames.Count) { $usedNames -join ', ' } else { '<none>' })"
}
foreach ($result in $conflictResults) {
    Write-Output "Recording conflict check: $($result.AssetsJson): safe ($($result.AssetRelationship))"
}
Write-Output "Steps: $(@($steps) + @(if ($Push) { 'push' }) -join ', ')"

$selection = @($Tests)
$selectionDisplay = $Tests -join " "
if ($Keyword) {
    $selection += @("-k", $Keyword)
    $selectionDisplay += " -k `"$Keyword`""
}
if (-not $Run) {
    foreach ($step in $steps) {
        $redactedOptions = if ($step -eq "record") { @($commandLineValues.Keys | ForEach-Object { "--$_=<from .env>" }) } else { @() }
        Write-Output "$step command: pytest $(@($selectionDisplay) + $redactedOptions + $flags[$step] -join ' ')"
    }
    return
}

if ($recording) {
    if (-not $ConfirmSelection) {
        throw "The test selection was not confirmed. Review the tests and environment variable names, then rerun with -Run -ConfirmSelection."
    }
    if (-not $ConfirmRecording) {
        throw "Recording calls live Azure resources and replaces recordings. Rerun with -Run -ConfirmRecording after user approval."
    }
    if ($missingNames.Count -gt 0 -or $emptyNames.Count -gt 0) {
        throw "Recording is blocked: set these environment variables in '$EnvFile': $(@($missingNames) + @($emptyNames) -join ', ')"
    }
}
if ($Push -and -not $ConfirmPush) {
    throw "Pushing publishes recordings to Azure/azure-sdk-assets. Rerun with -Push -ConfirmPush after user approval."
}

$resultsPluginSource = @'
import json
import os
from pathlib import Path

_ORDER = {"passed": 0, "skipped": 1, "failed": 2, "error": 3}
_outcomes = {}


def pytest_runtest_logreport(report):
    if report.failed:
        outcome = "failed" if report.when == "call" else "error"
    elif report.skipped:
        outcome = "skipped"
    else:
        outcome = "passed"
    previous = _outcomes.get(report.nodeid)
    if previous is None or _ORDER[outcome] > _ORDER[previous]:
        _outcomes[report.nodeid] = outcome


def pytest_sessionfinish(session, exitstatus):
    package_root = Path(os.environ["AZURE_AI_PROJECTS_RERECORD_PACKAGE_ROOT"]).resolve()
    root = Path(str(session.config.rootpath))
    results = {}
    for nodeid, outcome in _outcomes.items():
        file_part, separator, rest = nodeid.partition("::")
        try:
            relative = (root / file_part).resolve().relative_to(package_root).as_posix()
        except ValueError:
            relative = file_part
        results[f"{relative}::{rest}" if separator else relative] = outcome
    Path(os.environ["AZURE_AI_PROJECTS_RERECORD_OUTPUT"]).write_text(json.dumps(results), encoding="utf-8")
'@
$temporaryDirectory = Join-Path ([System.IO.Path]::GetTempPath()) ("rerecord-tests-{0}" -f [guid]::NewGuid())
New-Item -ItemType Directory -Path $temporaryDirectory | Out-Null
[System.IO.File]::WriteAllText(
    (Join-Path $temporaryDirectory "rerecord_test_results.py"), $resultsPluginSource, [System.Text.UTF8Encoding]::new($false)
)

$exitCodes = [ordered]@{}
$outcomes = @{}
$originalEnvironment = @{}
$environmentNames = @($processValues.Keys) + @("PYTHONPATH", "AZURE_AI_PROJECTS_RERECORD_PACKAGE_ROOT", "AZURE_AI_PROJECTS_RERECORD_OUTPUT")
foreach ($name in $environmentNames) {
    $originalEnvironment[$name] = [Environment]::GetEnvironmentVariable($name, "Process")
}
try {
    $pythonPath = $originalEnvironment["PYTHONPATH"]
    $env:PYTHONPATH = if ($pythonPath) { "$temporaryDirectory$([System.IO.Path]::PathSeparator)$pythonPath" } else { $temporaryDirectory }
    $env:AZURE_AI_PROJECTS_RERECORD_PACKAGE_ROOT = $packageRoot
    foreach ($step in $steps) {
        if ($step -eq "record") {
            foreach ($group in $groups) {
                $conflictArguments = @{ PackageRoot = $packageRoot; AssetsJsonPath = (Join-Path $repositoryRoot $group.Name) }
                if ($BaseBranch) {
                    $conflictArguments.BaseBranch = $BaseBranch
                }
                $recheck = & $RecordingConflictCheckScript @conflictArguments
                Write-Output "recording conflict recheck: $($recheck.AssetsJson): safe ($($recheck.AssetRelationship))"
            }
            & $RecordingCleanupScript -PackageRoot $packageRoot
            Write-Output "recording cleanup: completed"
            foreach ($entry in $processValues.GetEnumerator()) {
                [Environment]::SetEnvironmentVariable($entry.Key, $entry.Value, "Process")
            }
        } else {
            # Playback must succeed with the harness defaults alone, the same way it runs in CI.
            foreach ($name in $processValues.Keys) {
                [Environment]::SetEnvironmentVariable($name, $originalEnvironment[$name], "Process")
            }
        }

        $outputPath = Join-Path $temporaryDirectory "$step-results.json"
        $env:AZURE_AI_PROJECTS_RERECORD_OUTPUT = $outputPath
        $pytestArguments = @("-m", "pytest") + $selection + @("-p", "no:cacheprovider", "-p", "rerecord_test_results", "-q", "-rfE")
        if ($step -eq "record") {
            foreach ($entry in $commandLineValues.GetEnumerator()) {
                $pytestArguments += "--$($entry.Key)=$($entry.Value)"
            }
        }
        $pytestArguments += $flags[$step]
        Push-Location $packageRoot
        try {
            & $PythonExecutable @pytestArguments | Out-Host
            $exitCodes[$step] = $LASTEXITCODE
        } finally {
            Pop-Location
        }
        $outcomes[$step] = if (Test-Path -LiteralPath $outputPath) {
            Get-Content -LiteralPath $outputPath -Raw | ConvertFrom-Json -AsHashtable
        } else {
            @{}
        }
    }
} finally {
    foreach ($entry in $originalEnvironment.GetEnumerator()) {
        [Environment]::SetEnvironmentVariable($entry.Key, $entry.Value, "Process")
    }
    Remove-Item -LiteralPath $temporaryDirectory -Recurse -Force -ErrorAction SilentlyContinue
}

$selectedRecordings = @{}
foreach ($node in $nodes) {
    $selectedRecordings[$node.RecordingPath.ToLowerInvariant()] = $node
}
$groupChanges = [ordered]@{}
$otherChanges = [System.Collections.Generic.List[string]]::new()
$changedByNode = @{}
foreach ($group in $groups) {
    $clone = Get-AssetsClone $group.Name
    $changes = @()
    if ($clone) {
        $changes = @(Get-ChangedRecordings $clone)
    }
    $groupChanges[$group.Name] = [pscustomobject]@{ Clone = $clone; Changes = $changes }
    foreach ($change in $changes) {
        $node = $selectedRecordings[$change.Path.Replace("\", "/").ToLowerInvariant()]
        if ($node -and $node.AssetsJson -eq $group.Name) {
            $changedByNode[$node.NodeId] = $change
        } else {
            $otherChanges.Add("$($group.Name): $($change.Path)")
        }
    }
}

$changedFiles = @(
    $groupChanges.Values | ForEach-Object { $_.Changes } | Where-Object { Test-Path -LiteralPath $_.FullPath -PathType Leaf } |
        ForEach-Object { $_.FullPath }
)
$secretFindings = @(& $secretScanner -Path $changedFiles -PythonExecutable $PythonExecutable)

$failedNodes = [System.Collections.Generic.List[object]]::new()
foreach ($node in $nodes) {
    $recordOutcome = if ($recording) { $outcomes["record"][$node.NodeId] } else { "not run" }
    $playbackOutcome = $outcomes["playback"][$node.NodeId]
    if (-not $recordOutcome) { $recordOutcome = "not reported" }
    if (-not $playbackOutcome) { $playbackOutcome = "not reported" }
    $change = $changedByNode[$node.NodeId]
    $recordingState = if ($change) { "changed ($($change.Status))" } else { "unchanged" }
    Write-Output "test: $($node.NodeId) | record: $recordOutcome | playback: $playbackOutcome | recording: $recordingState"
    # pytest exits zero when it skips a test, so publish only recordings whose tests passed.
    if ($playbackOutcome -ne "passed" -or ($recording -and $recordOutcome -ne "passed")) {
        $failedNodes.Add([pscustomobject]@{ Node = $node; Change = $change })
    }
}
foreach ($entry in $exitCodes.GetEnumerator()) {
    Write-Output "$($entry.Key) result: $($entry.Value)"
}
foreach ($group in $groups) {
    $state = $groupChanges[$group.Name]
    Write-Output "recordings changed for $($group.Name): $(@($state.Changes).Count)$(if ($state.Clone) { " in $($state.Clone)" } else { ' (no local assets clone)' })"
}
foreach ($change in $otherChanges) {
    Write-Output "recording changed outside the selection: $change"
}
foreach ($finding in $secretFindings) {
    $relative = [System.IO.Path]::GetRelativePath($repositoryRoot, $finding.File).Replace("\", "/")
    Write-Output "secret scan finding: ${relative}:$($finding.Line) $($finding.Rule)$(if ($finding.Name) { " ($($finding.Name))" })"
}
Write-Output "secret scan: $($changedFiles.Count) changed recording(s) scanned, $($secretFindings.Count) finding(s)"

$playbackFailed = $exitCodes["playback"] -ne 0 -or $failedNodes.Count -gt 0
if ($playbackFailed) {
    foreach ($failure in $failedNodes) {
        if ($failure.Change) {
            $state = $groupChanges[$failure.Node.AssetsJson]
            Write-Output "to drop the recording of $($failure.Node.NodeId): git -C `"$($state.Clone)`" $(if ($failure.Change.Status -eq '??') { 'clean -f --' } else { 'restore --staged --worktree --' }) `"$($failure.Change.Path)`""
        }
    }
}

if ($Push) {
    $blockers = @()
    if ($playbackFailed) { $blockers += "one or more selected tests didn't pass" }
    if ($secretFindings.Count -gt 0) { $blockers += "the secret scan reported findings" }
    if ($otherChanges.Count -gt 0) { $blockers += "recordings changed outside the selection" }
    if ($blockers.Count -gt 0) {
        throw "Not pushing: $($blockers -join '; ')."
    }
    $pushGroups = @($groups | Where-Object { @($groupChanges[$_.Name].Changes).Count -gt 0 })
    if ($pushGroups.Count -eq 0) {
        Write-Output "push: no recording changes to push"
    }
    $originalPushEnvironment = @{}
    foreach ($entry in $pushValues.GetEnumerator()) {
        $originalPushEnvironment[$entry.Key] = [Environment]::GetEnvironmentVariable($entry.Key, "Process")
        [Environment]::SetEnvironmentVariable($entry.Key, $entry.Value, "Process")
    }
    try {
        foreach ($group in $pushGroups) {
            $before = Read-AssetsTag $group.Name
            Push-Location $repositoryRoot
            try {
                # manage_recordings.py doesn't return the tool's exit code, so the changed Tag confirms the push.
                & $PythonExecutable $RecordingManagerScript push -p $group.Name | Out-Host
            } finally {
                Pop-Location
            }
            $after = Read-AssetsTag $group.Name
            if ($after -eq $before) {
                throw "Pushing the recordings for $($group.Name) didn't update its Tag. Check the push output above."
            }
            Write-Output "pushed: $($group.Name) Tag $before -> $after (https://github.com/Azure/azure-sdk-assets/tree/$after)"
        }
    } finally {
        foreach ($entry in $originalPushEnvironment.GetEnumerator()) {
            [Environment]::SetEnvironmentVariable($entry.Key, $entry.Value, "Process")
        }
    }
}

$failedSteps = @($exitCodes.GetEnumerator() | Where-Object { $_.Value -ne 0 } | ForEach-Object { "$($_.Key)=$($_.Value)" })
if ($failedSteps.Count -gt 0 -or $failedNodes.Count -gt 0) {
    throw "Test recording workflow failed: $(if ($failedSteps.Count) { $failedSteps -join ', ' } else { "$($failedNodes.Count) test(s) failed" })"
}
