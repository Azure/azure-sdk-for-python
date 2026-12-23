# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
#Requires -Version 7.2
<#
.SYNOPSIS
Copies the language-neutral live-test resources (ci/shared) from a checkout of the private Azure/azure-sdk-pr repository.

.DESCRIPTION
Copies <Folder>/ci/shared from the git checkout at <RepositoryPath> to <Destination>, replacing any previous copy,
and logs the source commit. Folder defaults to the TEST_RESOURCE_REPO_FOLDER variable from the
"Foundry SDK Env Vars and Secrets" library.

With -CommitOrBranch, the script first narrows the checkout to <Folder>/ci/shared, fetches that full 40-character
commit SHA or branch from origin, and checks it out detached. It then verifies that a requested commit was checked out
exactly. The pipeline uses this on a dedicated checkout that the Azure GitHub service connection authenticates.
Without -CommitOrBranch, the script copies the checkout's current working tree and leaves the checkout unchanged.
Use that mode with your own local clone.

.EXAMPLE
$env:TEST_RESOURCE_REPO_FOLDER = 'tools/azure-ai-projects-test-resources'
./tests/samples/ci/Get-SharedTestResources.ps1 -RepositoryPath C:\repo\azure-sdk-pr
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $RepositoryPath,
    [string] $CommitOrBranch,
    [string] $Folder = $env:TEST_RESOURCE_REPO_FOLDER,
    [string] $Destination = (Join-Path $PSScriptRoot 'shared')
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false

# An undefined pipeline variable is passed through literally as $(NAME).
if ([string]::IsNullOrWhiteSpace($Folder) -or $Folder -match '^\$\(.+\)$') {
    throw 'Folder is required; set TEST_RESOURCE_REPO_FOLDER or pass -Folder.'
}
$normalizedFolder = $Folder.Trim().Replace('\', '/').Trim('/')
if (-not $normalizedFolder -or $normalizedFolder -split '/' -contains '..') { throw "Invalid test-resource folder '$Folder'." }
$source = "$normalizedFolder/ci/shared"

$repository = (Resolve-Path -LiteralPath $RepositoryPath).Path
$null = git -C $repository rev-parse --git-dir 2>$null
if ($LASTEXITCODE -ne 0) { throw "$RepositoryPath is not a git checkout." }

if (-not [string]::IsNullOrWhiteSpace($CommitOrBranch)) {
    $ref = $CommitOrBranch.Trim()
    $isCommit = $ref -match '^[0-9a-fA-F]{40}$'
    if ($isCommit) {
        $ref = $ref.ToLowerInvariant()
        $fetchRef = $ref
    }
    else {
        $null = git check-ref-format --branch $ref 2>$null
        if ($LASTEXITCODE -ne 0 -or $ref.StartsWith('-')) {
            throw "Invalid test-resource ref '$CommitOrBranch'; pass a full 40-character commit SHA or a branch name."
        }
        $fetchRef = "refs/heads/$ref"
    }
    git -C $repository sparse-checkout set -- $source
    if ($LASTEXITCODE -ne 0) { throw "Could not limit the checkout to $source." }
    git -C $repository fetch --quiet --depth 1 --no-tags origin $fetchRef
    if ($LASTEXITCODE -ne 0) { throw "Could not fetch '$ref' from the test-resource repository." }
    git -C $repository -c advice.detachedHead=false checkout --quiet --force --detach FETCH_HEAD
    if ($LASTEXITCODE -ne 0) { throw "Could not check out '$ref'." }
}

$commit = (git -C $repository rev-parse HEAD).Trim()
if ($isCommit -and $commit -ne $ref) { throw "Checked out $commit instead of the requested commit $ref." }
$sourcePath = Join-Path $repository $source
if (-not (Test-Path -LiteralPath (Join-Path $sourcePath 'Invoke-ResourceProvisioning.ps1') -PathType Leaf)) {
    throw "$source was not found at commit $commit."
}
$destinationPath = $PSCmdlet.GetUnresolvedProviderPathFromPSPath($Destination)
$destinationParent = Split-Path -Parent $destinationPath
$null = New-Item -ItemType Directory -Path $destinationParent -Force
if (Test-Path -LiteralPath $destinationPath) { Remove-Item -LiteralPath $destinationPath -Recurse -Force }
Copy-Item -LiteralPath $sourcePath -Destination $destinationPath -Recurse
Write-Host "Copied $source at commit $commit to $destinationPath."
