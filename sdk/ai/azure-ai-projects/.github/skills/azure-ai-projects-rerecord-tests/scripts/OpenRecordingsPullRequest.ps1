# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

# Commits the assets.json files whose Tag a recording push updated, pushes the branch without force, and opens a draft
# pull request, or updates the open pull request that already tracks the branch.

[CmdletBinding()]
param(
    [ValidateSet("main", "feature/azure-ai-projects/vnext")]
    [string]$BaseBranch,

    [string]$BranchName,
    [string]$Remote = "origin",
    [string]$PackageRoot,
    [string]$GitHubCli = "gh",
    [switch]$ConfirmPublish
)

$ErrorActionPreference = "Stop"
if ($PackageRoot) {
    $packageRoot = (Get-Item -LiteralPath (Resolve-Path -LiteralPath $PackageRoot).Path).FullName
} else {
    $packageRoot = (Get-Item -LiteralPath (Resolve-Path (Join-Path $PSScriptRoot "..\..\..\..")).Path).FullName
}

function Invoke-Git {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Arguments)
    $output = @(& git -C $repositoryRoot @Arguments 2>&1)
    if ($LASTEXITCODE -ne 0) {
        throw "git $($Arguments -join ' ') failed:`n$($output -join [Environment]::NewLine)"
    }
    $output
}

$repositoryRoot = (& git -C $packageRoot rev-parse --show-toplevel 2>$null)
if ($LASTEXITCODE -ne 0 -or -not $repositoryRoot) {
    throw "The package root '$packageRoot' is not inside a git repository."
}
$repositoryRoot = (Get-Item -LiteralPath $repositoryRoot.Trim()).FullName
$packageRelative = [System.IO.Path]::GetRelativePath($repositoryRoot, $packageRoot).Replace("\", "/")
$protectedBranches = @("main", "feature/azure-ai-projects/vnext")

$statusRecords = @(((Invoke-Git status --porcelain=v1 -z --untracked-files=all) -join "") -split "`0" | Where-Object { $_ })
$changes = [System.Collections.Generic.List[object]]::new()
for ($index = 0; $index -lt $statusRecords.Count; $index++) {
    $status = $statusRecords[$index].Substring(0, 2)
    $changes.Add([pscustomobject]@{ Status = $status; Path = $statusRecords[$index].Substring(3) })
    if ($status.Contains("R") -or $status.Contains("C")) {
        $index++
    }
}
$assetsPattern = "^$([regex]::Escape($packageRelative))/(?:.+/)?assets\.json$"
$assetsChanges = @($changes | Where-Object { $_.Path -match $assetsPattern -and $_.Status.Trim() -eq "M" })
$otherChanges = @($changes | Where-Object { $_ -notin $assetsChanges })
if ($otherChanges.Count -gt 0) {
    throw "Refusing to publish: changes other than updated assets.json files are present. Commit or stash them first:$([Environment]::NewLine)$(($otherChanges | ForEach-Object { "$($_.Status) $($_.Path)" }) -join [Environment]::NewLine)"
}
if ($assetsChanges.Count -eq 0) {
    throw "No assets.json file has changed. Push the recordings first with InvokeTestRecording.ps1 -Push."
}

$tagChanges = foreach ($change in $assetsChanges) {
    $current = Get-Content -LiteralPath (Join-Path $repositoryRoot $change.Path) -Raw | ConvertFrom-Json
    $previous = (Invoke-Git show "HEAD:$($change.Path)") -join [Environment]::NewLine | ConvertFrom-Json
    $differences = @(
        @($current.PSObject.Properties.Name) + @($previous.PSObject.Properties.Name) | Sort-Object -Unique |
            Where-Object { $_ -ne "Tag" -and [string]$current.$_ -cne [string]$previous.$_ }
    )
    if ($differences.Count -gt 0) {
        throw "Refusing to publish: $($change.Path) changed more than its Tag ($($differences -join ', '))."
    }
    [pscustomobject]@{ Path = $change.Path; Previous = [string]$previous.Tag; Current = [string]$current.Tag }
}

$currentBranch = (Invoke-Git branch --show-current) -join ""
$createBranch = (-not $currentBranch) -or ($currentBranch -in $protectedBranches)
if ($createBranch) {
    $targetBranch = if ($BranchName) { $BranchName } else { "rerecord/azure-ai-projects/$((Get-Date).ToString('yyyyMMdd-HHmm'))" }
    if (-not $BaseBranch) {
        if ($currentBranch) {
            $BaseBranch = $currentBranch
        } else {
            throw "BaseBranch is required when publishing from a detached HEAD."
        }
    }
    $existingPullRequest = $null
} else {
    $targetBranch = $currentBranch
    $existingPullRequest = (& $GitHubCli pr list --head $targetBranch --state open --json url --jq ".[0].url" 2>$null) -join ""
    if ($LASTEXITCODE -ne 0) {
        throw "Unable to look up the pull requests for branch '$targetBranch'."
    }
    if (-not $existingPullRequest -and -not $BaseBranch) {
        throw "No open pull request tracks '$targetBranch'. Rerun with -BaseBranch to open one."
    }
}

Write-Output "Branch: $targetBranch ($(if ($createBranch) { 'new' } else { 'current' }))"
foreach ($change in $tagChanges) {
    Write-Output "assets.json: $($change.Path) Tag $($change.Previous) -> $($change.Current)"
}
Write-Output "Pull request: $(if ($existingPullRequest) { "update $existingPullRequest" } else { "open a draft against $BaseBranch" })"
if (-not $ConfirmPublish) {
    Write-Output "Rerun with -ConfirmPublish to commit the assets.json files, push the branch, and open or update the pull request."
    return
}

if ($createBranch) {
    Invoke-Git switch -c $targetBranch | Out-Null
}
Invoke-Git add -- @($tagChanges.Path) | Out-Null
Invoke-Git commit -m "[azure-ai-projects] Re-record tests: update assets.json" | Out-Null
Write-Output "commit: $((Invoke-Git rev-parse --short HEAD) -join '')"
Invoke-Git push --set-upstream $Remote $targetBranch | Out-Null
Write-Output "pushed: $Remote/$targetBranch"

if ($existingPullRequest) {
    Write-Output "Updated pull request: $existingPullRequest"
    return
}

$tagLines = foreach ($change in $tagChanges) {
    "- ``$($change.Path)``: ``$($change.Previous)`` -> [``$($change.Current)``](https://github.com/Azure/azure-sdk-assets/tree/$($change.Current))"
}
$description = @"
# Description

Updates the Test Proxy recordings for ``azure-ai-projects`` by moving the ``Tag`` in these ``assets.json`` files:

$($tagLines -join [Environment]::NewLine)

The recordings live in Azure/azure-sdk-assets, so this pull request changes only ``assets.json`` files. The ``azure-ai-projects-rerecord-tests`` skill recorded the tests against live resources, verified the recordings in playback with sanitized default values only, and scanned them for unsanitized secrets before pushing them.
"@
$templatePath = Join-Path $repositoryRoot ".github\PULL_REQUEST_TEMPLATE.md"
$body = $description
if (Test-Path -LiteralPath $templatePath -PathType Leaf) {
    $template = Get-Content -LiteralPath $templatePath -Raw
    $checklistIndex = $template.IndexOf("# All SDK Contribution checklist")
    if ($checklistIndex -ge 0) {
        $body = "$description$([Environment]::NewLine)$($template.Substring($checklistIndex))"
    }
}
$bodyPath = Join-Path ([System.IO.Path]::GetTempPath()) ("rerecord-pr-body-{0}.md" -f [guid]::NewGuid())
try {
    [System.IO.File]::WriteAllText($bodyPath, $body, [System.Text.UTF8Encoding]::new($false))
    $output = @(
        & $GitHubCli pr create --draft --base $BaseBranch --head $targetBranch `
            --title "[azure-ai-projects] Re-record tests: update assets.json" --body-file $bodyPath 2>&1
    )
    if ($LASTEXITCODE -ne 0) {
        throw "gh pr create failed:`n$($output -join [Environment]::NewLine)"
    }
} finally {
    Remove-Item -LiteralPath $bodyPath -Force -ErrorAction SilentlyContinue
}
$url = $output | Where-Object { "$_" -match '^https://github\.com/.+/pull/\d+$' } | Select-Object -Last 1
Write-Output "Opened draft pull request: $(if ($url) { $url } else { $output -join ' ' })"
