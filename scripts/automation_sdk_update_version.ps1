#Requires -Version 5
<#
.SYNOPSIS
    Update version for a given package.
.DESCRIPTION
    This script is a wrapper of python script `packaging_tools.sdk_update_version`.
    It calls `python -m packaging_tools.sdk_update_version` to update version.
.PARAMETER PackagePath
    Path to the package.
.PARAMETER ReleaseType
    Release type. Must be either "stable" or "beta".
.PARAMETER Version
    Version string to set.
.PARAMETER ReleaseDate
    Release date in YYYY-MM-DD format or 'Current'.
.PARAMETER SdkRepoPath
    Absolute path string where SDK code is. Optional.
#>
param(
    [Parameter(Mandatory = $true, HelpMessage = "Path to the package")]
    [string]
    $PackagePath,

    [Parameter(Mandatory = $false, HelpMessage = "Release type (stable or beta)")]
    [ValidateSet("stable", "beta")]
    [string]
    $ReleaseType,

    [Parameter(Mandatory = $false, HelpMessage = "Version string")]
    [string]
    $Version,

    [Parameter(Mandatory = $false, HelpMessage = "Release date in YYYY-MM-DD format or 'Current'")]
    [ValidatePattern('^(?:\d{4}-\d{2}-\d{2}|(?-i:Current))$')]
    [string]
    $ReleaseDate,

    [Parameter(Mandatory = $false, HelpMessage = "Absolute path string where SDK code is")]
    [string]
    $SdkRepoPath
)

$scriptPath = $MyInvocation.MyCommand.Path
$scriptParent = Split-Path $scriptPath -Parent
$repoRoot = (Get-Location).Path

# Change to SDK repo path if provided
if ($SdkRepoPath) {
    if (-not (Test-Path $SdkRepoPath)) {
        Write-Error "SdkRepoPath: $SdkRepoPath does not exist"
        exit 1
    }
    Write-Host "Changing directory to: $SdkRepoPath"
    Set-Location -Path $SdkRepoPath
}

if (-not (Test-Path $PackagePath)) {
    Write-Error "PackagePath: $PackagePath does not exist"
    exit 1
}

$absolutePackagePath = Resolve-Path -Path $PackagePath
Write-Host "absolutePackagePath: $absolutePackagePath"

# Determine the correct Python path based on OS
if ($IsWindows -or ($PSVersionTable.PSEdition -eq 'Desktop')) {
    $venvPythonPath = ".venv\Scripts\python.exe"
}
else {
    $venvPythonPath = ".venv/bin/python"
}

if (Test-Path $venvPythonPath) {
    $pythonPath = $venvPythonPath
}
else {
    Write-Host "Virtual environment Python not found at '$venvPythonPath'. Falling back to 'python' on PATH."
    $pythonPath = "python"
}
# Build the command with required parameter
$command = "$pythonPath -m packaging_tools.sdk_update_version --package-path $absolutePackagePath"

# Add optional parameters if provided
if ($ReleaseType) {
    $command += " --release-type $ReleaseType"
}

if ($Version) {
    $command += " --version $Version"
}

if ($ReleaseDate) {
    $command += " --release-date $ReleaseDate"
}

Write-Host "running command: $command"

# Capture output first
$output = Invoke-Expression $command 2>&1

# Display the output
$output | ForEach-Object { Write-Host $_ }

# Convert to string and check for [ERROR]
$outputString = $output | Out-String

if ($outputString -match "\[ERROR\]") {
    exit 1
}
else {
    exit 0
}
