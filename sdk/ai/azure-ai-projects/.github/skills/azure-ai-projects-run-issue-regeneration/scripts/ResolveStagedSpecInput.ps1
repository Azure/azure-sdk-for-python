# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

# Check the TypeSpec input that StageSpecInput.ps1 staged for a Copilot cloud agent regeneration, and print
# the staged TypeSpec project directory to pass to `tsp-client update --local-spec-repo`.
#
# Usage (from sdk/ai/azure-ai-projects, after the emit skill's Step 5a renamed tsp-location.yaml.saved and
# the commit in tsp-location.yaml was set to the validated TypeSpec commit):
#   ./.github/skills/azure-ai-projects-run-issue-regeneration/scripts/ResolveStagedSpecInput.ps1 -Commit <40-char-sha>
#
# Behavior:
#   Fails if staging failed before the session (error.txt), if no input was staged, or if the staged commit
#   or directory does not match -Commit and tsp-location.yaml. The agent must then stop and report the
#   error. It must not clone the spec repository instead.
#
#   tsp-client copies only the additional directories that tsp-location.yaml lists, so the script makes that
#   list match the staged one, which comes from the TypeSpec project's tspconfig.yaml at the commit. It
#   reports any directories it added or removed on stderr. Keep that change: it is committed with the pin.

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Commit,
    [string]$SpecInput,
    [string]$TspLocationPath = "tsp-location.yaml"
)

$ErrorActionPreference = "Stop"

if (-not $SpecInput) {
    $repositoryRoot = (& git rev-parse --show-toplevel) -join ""
    if ($LASTEXITCODE -ne 0 -or -not $repositoryRoot) { throw "Run this script from the azure-sdk-for-python repository." }
    $SpecInput = Join-Path (Split-Path $repositoryRoot.Trim() -Parent) "azure-ai-projects-regen-input"
}

$errorFile = Join-Path $SpecInput "error.txt"
if (Test-Path -LiteralPath $errorFile) {
    throw "Staging the TypeSpec input failed before this session: $((Get-Content -LiteralPath $errorFile -Raw).Trim())"
}
$inputFile = Join-Path $SpecInput "input.json"
if (-not (Test-Path -LiteralPath $inputFile)) {
    throw "No staged TypeSpec input at $inputFile. The repository's Copilot setup steps stage it with StageSpecInput.ps1; do not clone the spec repository instead."
}
$staged = Get-Content -LiteralPath $inputFile -Raw | ConvertFrom-Json

if (-not (Test-Path -LiteralPath $TspLocationPath)) {
    throw "No $TspLocationPath in $(Get-Location). Rename tsp-location.yaml.saved first, as the emit skill's Step 5a describes."
}
$location = Get-Content -LiteralPath $TspLocationPath -Raw
$pinnedCommit = [regex]::Match($location, '(?m)^commit:\s*(\S+)').Groups[1].Value
$directory = [regex]::Match($location, '(?m)^directory:\s*(\S+)').Groups[1].Value

if ($staged.commit -cne $Commit) {
    throw "The staged TypeSpec input is for $($staged.commit), not $Commit."
}
if ($pinnedCommit -cne $Commit) {
    throw "$TspLocationPath pins $pinnedCommit, not $Commit. Set its commit first, as the emit skill's Step 5b describes."
}
if ($staged.directory -cne $directory) {
    throw "The staged TypeSpec input is $($staged.directory), but $TspLocationPath pins $directory."
}

$specRoot = Join-Path $SpecInput "spec"
$project = Join-Path $specRoot $directory
if (-not (Test-Path -LiteralPath (Join-Path $project "tspconfig.yaml"))) {
    throw "The staged TypeSpec input has no tspconfig.yaml in $project."
}

if ($null -ne $staged.additionalDirectories) {
    $wanted = @($staged.additionalDirectories)
    foreach ($path in $wanted) {
        if (-not (Test-Path -LiteralPath (Join-Path $specRoot $path))) { throw "The staged TypeSpec input has no $path." }
    }
    $newline = if ($location.Contains("`r`n")) { "`r`n" } else { "`n" }
    $lines = @($location -split '\r?\n')
    $keyIndex = -1
    for ($i = 0; $i -lt $lines.Count; $i++) { if ($lines[$i] -match '^additionalDirectories:\s*$') { $keyIndex = $i; break } }
    $current = @()
    $itemPrefix = "- "
    $lastItem = $keyIndex
    if ($keyIndex -ge 0) {
        for ($i = $keyIndex + 1; $i -lt $lines.Count -and $lines[$i] -match '^(\s*-\s*)(\S+)\s*$'; $i++) {
            if (-not $current.Count) { $itemPrefix = $Matches[1] }
            $current += $Matches[2].Trim('"', "'")
            $lastItem = $i
        }
    }
    $added = @($wanted | Where-Object { [Array]::IndexOf($current, $_) -lt 0 })
    $removed = @($current | Where-Object { [Array]::IndexOf($wanted, $_) -lt 0 })
    if ($added.Count -or $removed.Count) {
        $items = @($wanted | ForEach-Object { "$itemPrefix$_" })
        if ($keyIndex -ge 0) {
            $rest = if ($lastItem + 1 -lt $lines.Count) { $lines[($lastItem + 1)..($lines.Count - 1)] } else { @() }
            $lines = @($lines[0..$keyIndex]) + $items + @($rest)
        } else {
            $end = $lines.Count
            while ($end -gt 0 -and -not $lines[$end - 1]) { $end-- }
            $head = if ($end -gt 0) { $lines[0..($end - 1)] } else { @() }
            $tail = if ($end -lt $lines.Count) { $lines[$end..($lines.Count - 1)] } else { @() }
            $lines = @($head) + @("additionalDirectories:") + $items + @($tail)
        }
        $locationPath = (Resolve-Path -LiteralPath $TspLocationPath).Path
        [IO.File]::WriteAllText($locationPath, ($lines -join $newline), [Text.UTF8Encoding]::new($false))
        # stdout carries only the project path, which callers capture.
        [Console]::Error.WriteLine("Updated additionalDirectories in $TspLocationPath to the $($wanted.Count) directories that $($staged.additionalDirectoriesSource) lists at $Commit. Added: $(if ($added.Count) { $added -join ', ' } else { 'none' }). Removed: $(if ($removed.Count) { $removed -join ', ' } else { 'none' }).")
    }
}

(Resolve-Path -LiteralPath $project).Path
