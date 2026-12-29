#Requires -Version 5
<#
.SYNOPSIS
    Detect SDK changes for a given package and write the result to a JSON file.
.DESCRIPTION
    This script is a wrapper of python script `packaging_tools.sdk_changelog`.
    It calls `python -m packaging_tools.sdk_changelog --output-json` to run the SDK
    change detector. The detector compares the package against the latest release and
    writes a JSON file with the shape:
        { "changes": "<changelog markdown>", "hasBreakingChange": true/false }
    It does NOT modify CHANGELOG.md.
.PARAMETER PackagePath
    Path to the package.
.PARAMETER OutputJsonFile
    Path to the JSON output file to write the SDK change detection result to.
.PARAMETER SdkRepoPath
    Absolute path string where SDK code is. Optional.
#>
param(
    [Parameter(Mandatory = $true, HelpMessage = "Path to the package")]
    [string]
    $PackagePath,

    [Parameter(Mandatory = $true, HelpMessage = "Path to the JSON output file")]
    [string]
    $OutputJsonFile,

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

$absolutePackagePath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($PackagePath)
$packageExists = Test-Path -LiteralPath $absolutePackagePath -PathType Container
Write-Host "absolutePackagePath: $absolutePackagePath"

# Resolve the output JSON path to an absolute path (the file may not exist yet)
if ([System.IO.Path]::IsPathRooted($OutputJsonFile)) {
    $absoluteOutputJsonFile = [System.IO.Path]::GetFullPath($OutputJsonFile)
}
else {
    $absoluteOutputJsonFile = [System.IO.Path]::GetFullPath((Join-Path (Get-Location).Path $OutputJsonFile))
}
Write-Host "absoluteOutputJsonFile: $absoluteOutputJsonFile"

# Determine the correct Python path based on OS
if ($IsWindows -or ($PSVersionTable.PSEdition -eq 'Desktop')) {
    $pythonPath = ".venv\Scripts\python.exe"
}
else {
    $pythonPath = ".venv/bin/python"
}

# Validate virtual environment Python, fall back to global python if not found
if (-not (Test-Path $pythonPath)) {
    Write-Host "Virtual environment Python not found at '$pythonPath'. Falling back to 'python' on PATH."
    $pythonPath = "python"
}
$command = "$pythonPath -m packaging_tools.sdk_changelog --package-path $absolutePackagePath --output-json $absoluteOutputJsonFile"
Write-Host "running command: $command"

$logFile = "$absoluteOutputJsonFile.log"
$protectedPaths = @("CHANGELOG.md", "stable.json", "current.json") | ForEach-Object {
    Join-Path $absolutePackagePath $_
}
if ($absoluteOutputJsonFile -in $protectedPaths) {
    $message = "[ERROR] OutputJsonFile must not overwrite package changelog inputs."
    Write-Error $message -ErrorAction Continue
    exit 1
}
try {
    if (Test-Path -LiteralPath $absoluteOutputJsonFile -PathType Leaf) {
        Remove-Item -LiteralPath $absoluteOutputJsonFile -ErrorAction Stop
    }
    [System.IO.Directory]::CreateDirectory((Split-Path -Parent $logFile)) | Out-Null
    @(
        "PackagePath: $absolutePackagePath"
        "OutputJsonFile: $absoluteOutputJsonFile"
        "Running command: $command"
    ) | Out-File -LiteralPath $logFile -Encoding UTF8 -ErrorAction Stop
}
catch {
    Write-Error "[ERROR] Could not prepare detector output and log: $_" -ErrorAction Continue
    exit 1
}
if (-not $packageExists) {
    $message = "[ERROR] PackagePath is not a directory: $absolutePackagePath"
    Add-Content -LiteralPath $logFile -Value $message -Encoding UTF8 -ErrorAction Stop
    Write-Error $message -ErrorAction Continue
    exit 1
}

# Capture output first
$global:LASTEXITCODE = $null
$savedErrorActionPreference = $ErrorActionPreference
$ErrorActionPreference = "Continue"
$output = & $pythonPath -m packaging_tools.sdk_changelog --package-path $absolutePackagePath --output-json $absoluteOutputJsonFile 2>&1
$pythonExitCode = $global:LASTEXITCODE
$ErrorActionPreference = $savedErrorActionPreference

# Display the output
$output | ForEach-Object { Write-Host $_ }

# Convert to string and check for [ERROR]
$outputString = ($output | ForEach-Object { $_.ToString() }) -join "`n"
"$outputString`nPython exit code: $pythonExitCode" |
    Out-File -LiteralPath $logFile -Append -Encoding UTF8 -ErrorAction Stop

if ($outputString -match "(?m)^(?:\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:[.,]\d+)? )?\[ERROR\]\s" -or $pythonExitCode -ne 0 -or
    -not (Test-Path -LiteralPath $absoluteOutputJsonFile -PathType Leaf)) {
    if (Test-Path -LiteralPath $absoluteOutputJsonFile -PathType Leaf) {
        Remove-Item -LiteralPath $absoluteOutputJsonFile -ErrorAction Stop
    }
    $message = "[ERROR] SDK change detection failed. See $logFile."
    Add-Content -LiteralPath $logFile -Value $message -Encoding UTF8 -ErrorAction Stop
    Write-Error $message -ErrorAction Continue
    $exitCode = if ($pythonExitCode) { $pythonExitCode } else { 1 }
    exit $exitCode
}
else {
    exit 0
}
