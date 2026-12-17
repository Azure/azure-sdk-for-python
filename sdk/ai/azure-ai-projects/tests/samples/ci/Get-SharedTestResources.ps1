# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
#Requires -Version 7.2
<#
.SYNOPSIS
Copies the language-neutral live-test resources (ci/shared) from the shared test-resource repository.

.DESCRIPTION
Sparse-clones only <Folder>/ci/shared from <Repository> at <Branch> and replaces <Destination> with it.
Repository and Folder default to the TEST_RESOURCE_REPO and TEST_RESOURCE_REPO_FOLDER variables from the
"Foundry SDK Env Vars and Secrets" library.

.EXAMPLE
$env:TEST_RESOURCE_REPO = 'https://github.com/Azure/azure-sdk-tools'
$env:TEST_RESOURCE_REPO_FOLDER = 'tools\azure-ai-projects-test-resources'
./tests/samples/ci/Get-SharedTestResources.ps1 -Branch main
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $Branch,
    [string] $Repository = $env:TEST_RESOURCE_REPO,
    [string] $Folder = $env:TEST_RESOURCE_REPO_FOLDER,
    [string] $Destination = (Join-Path $PSScriptRoot 'shared')
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false

foreach ($setting in @(@('Repository', 'TEST_RESOURCE_REPO', $Repository), @('Folder', 'TEST_RESOURCE_REPO_FOLDER', $Folder))) {
    # An undefined pipeline variable is passed through literally as $(NAME).
    if ([string]::IsNullOrWhiteSpace($setting[2]) -or $setting[2] -match '^\$\(.+\)$') {
        throw "$($setting[0]) is required; set $($setting[1]) or pass -$($setting[0])."
    }
}
$Branch = $Branch.Trim()
$null = git check-ref-format --branch $Branch 2>$null
if ($LASTEXITCODE -ne 0 -or $Branch.StartsWith('-')) { throw "Invalid test-resource branch name '$Branch'." }
$normalizedFolder = $Folder.Trim().Replace('\', '/').Trim('/')
if (-not $normalizedFolder -or $normalizedFolder -split '/' -contains '..') { throw "Invalid test-resource folder '$Folder'." }
$source = "$normalizedFolder/ci/shared"

$clone = Join-Path ([IO.Path]::GetTempPath()) ('test-resources-' + [guid]::NewGuid().ToString('N'))
try {
    git clone --quiet --depth 1 --filter=blob:none --sparse --branch $Branch -- $Repository $clone
    if ($LASTEXITCODE -ne 0) { throw "Could not clone branch '$Branch' of $Repository." }
    git -C $clone sparse-checkout set -- $source
    if ($LASTEXITCODE -ne 0) { throw "Could not check out $source from $Repository." }
    $sourcePath = Join-Path $clone $source
    if (-not (Test-Path -LiteralPath (Join-Path $sourcePath 'Invoke-ResourceProvisioning.ps1') -PathType Leaf)) {
        throw "$source was not found on branch '$Branch' of $Repository."
    }
    $commit = git -C $clone rev-parse HEAD
    if (Test-Path -LiteralPath $Destination) { Remove-Item -LiteralPath $Destination -Recurse -Force }
    $null = New-Item -ItemType Directory -Path (Split-Path -Parent $Destination) -Force
    Copy-Item -LiteralPath $sourcePath -Destination $Destination -Recurse
    Write-Host "Copied $source from $Repository@$Branch ($commit) to $Destination."
}
finally {
    if (Test-Path -LiteralPath $clone) { Remove-Item -LiteralPath $clone -Recurse -Force -ErrorAction SilentlyContinue }
}
