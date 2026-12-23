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
.PARAMETER LogFile
    Optional log file path. Defaults to OutputJsonFile with ".log" appended.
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
    $SdkRepoPath,

    [Parameter(Mandatory = $false, HelpMessage = "Path to the detector log file")]
    [string]
    $LogFile
)

$initialLocation = Get-Location
$logWriter = $null
$absoluteOutputJsonFile = $null
$canRemoveOutput = $false
$exitCode = 1
$started = Get-Date

function Write-DetectorLog([string] $Message) {
    Write-Host $Message
    if ($null -ne $logWriter) {
        $logWriter.WriteLine("{0:o} {1}", [DateTime]::UtcNow, $Message)
    }
}

function Get-AbsoluteDetectorPath([string] $Path) {
    if ([System.IO.Path]::IsPathRooted($Path)) {
        return [System.IO.Path]::GetFullPath($Path)
    }
    return [System.IO.Path]::GetFullPath((Join-Path (Get-Location).Path $Path))
}

try {
    if ($SdkRepoPath) {
        Set-Location -LiteralPath $SdkRepoPath -ErrorAction Stop
    }

    $absolutePackagePath = Get-AbsoluteDetectorPath $PackagePath
    $absoluteOutputJsonFile = Get-AbsoluteDetectorPath $OutputJsonFile
    $absoluteLogFile = if ($LogFile) { Get-AbsoluteDetectorPath $LogFile } else { "$absoluteOutputJsonFile.log" }
    $protectedPaths = @("CHANGELOG.md", "stable.json", "current.json") | ForEach-Object {
        Join-Path $absolutePackagePath $_
    }
    if ($absoluteOutputJsonFile -in $protectedPaths -or
        $absoluteLogFile -in $protectedPaths -or
        $absoluteOutputJsonFile -eq $absoluteLogFile) {
        throw "The output and log paths must be distinct and must not overwrite package changelog inputs."
    }
    if (Test-Path -LiteralPath $absoluteOutputJsonFile -PathType Container) {
        throw "OutputJsonFile must be a file path: $absoluteOutputJsonFile"
    }
    $canRemoveOutput = $true
    if (Test-Path -LiteralPath $absoluteOutputJsonFile) {
        Remove-Item -LiteralPath $absoluteOutputJsonFile -ErrorAction Stop
    }
    [System.IO.Directory]::CreateDirectory((Split-Path -Parent $absoluteLogFile)) | Out-Null
    $logWriter = [System.IO.StreamWriter]::new(
        $absoluteLogFile, $false, [System.Text.UTF8Encoding]::new($false)
    )
    $logWriter.AutoFlush = $true
    Write-DetectorLog "Working directory: $((Get-Location).Path)"
    Write-DetectorLog "PackagePath: $absolutePackagePath"
    Write-DetectorLog "OutputJsonFile: $absoluteOutputJsonFile"
    Write-DetectorLog "LogFile: $absoluteLogFile"

    if (-not (Test-Path -LiteralPath $absolutePackagePath -PathType Container)) {
        throw "PackagePath is not a directory: $absolutePackagePath"
    }
    $pythonPath = if ($IsWindows -or ($PSVersionTable.PSEdition -eq 'Desktop')) {
        Join-Path (Get-Location).Path ".venv\Scripts\python.exe"
    }
    else {
        Join-Path (Get-Location).Path ".venv/bin/python"
    }
    if (-not (Test-Path -LiteralPath $pythonPath -PathType Leaf)) {
        Write-DetectorLog "Virtual environment Python not found at '$pythonPath'. Falling back to 'python' on PATH."
        $pythonPath = (Get-Command python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
    }
    $pythonArgs = @(
        "-u", "-m", "packaging_tools.sdk_changelog",
        "--package-path", $absolutePackagePath, "--output-json", $absoluteOutputJsonFile
    )
    Write-DetectorLog "Running command: `"$pythonPath`" $($pythonArgs | ConvertTo-Json -Compress)"

    # Windows PowerShell can wrap native stderr in ErrorRecord objects even on success.
    $savedErrorActionPreference = $ErrorActionPreference
    $savedConsoleEncoding = [Console]::OutputEncoding
    $savedPythonEncoding = $env:PYTHONIOENCODING
    $PSNativeCommandUseErrorActionPreference = $false
    try {
        $ErrorActionPreference = "Continue"
        [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
        $env:PYTHONIOENCODING = "utf-8"
        $LASTEXITCODE = $null
        & $pythonPath @pythonArgs 2>&1 | ForEach-Object { Write-DetectorLog ($_.ToString()) }
        $pythonExitCode = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $savedErrorActionPreference
        [Console]::OutputEncoding = $savedConsoleEncoding
        $env:PYTHONIOENCODING = $savedPythonEncoding
    }
    Write-DetectorLog "Python exit code: $pythonExitCode"
    if ($null -eq $pythonExitCode) {
        throw "The Python SDK change detector did not start."
    }
    if ($pythonExitCode -ne 0) {
        $exitCode = $pythonExitCode
        throw "The Python SDK change detector failed with exit code $pythonExitCode."
    }
    if (-not (Test-Path -LiteralPath $absoluteOutputJsonFile -PathType Leaf)) {
        throw "The Python SDK change detector did not produce its output JSON file."
    }
    $json = Get-Content -LiteralPath $absoluteOutputJsonFile -Raw -Encoding UTF8 -ErrorAction Stop
    if (-not $json.TrimStart().StartsWith("{")) {
        throw "Invalid detector JSON: expected an object."
    }
    $result = $json | ConvertFrom-Json -ErrorAction Stop
    if ($null -eq $result -or $result.changes -isnot [string] -or $result.hasBreakingChange -isnot [bool]) {
        throw "Invalid detector JSON: expected string 'changes' and Boolean 'hasBreakingChange'."
    }
    Write-DetectorLog "SDK change detection succeeded. hasBreakingChange: $($result.hasBreakingChange)"
    $exitCode = 0
}
catch {
    $details = "[ERROR] $($_.Exception.ToString())`n$($_ | Out-String)`n$($_.ScriptStackTrace)"
    Write-Host $details
    if ($null -ne $logWriter) {
        try { $logWriter.WriteLine($details) }
        catch { Write-Host "[ERROR] Could not write failure details to the detector log: $_" }
    }
    if ($canRemoveOutput -and (Test-Path -LiteralPath $absoluteOutputJsonFile -PathType Leaf)) {
        try { Remove-Item -LiteralPath $absoluteOutputJsonFile -ErrorAction Stop }
        catch { Write-Host "[ERROR] Could not remove failed detector output: $_" }
    }
}
finally {
    $summary = "SDK change detection finished with exit code $exitCode after $([int]((Get-Date) - $started).TotalSeconds) seconds."
    Write-Host $summary
    if ($null -ne $logWriter) {
        try {
            $logWriter.WriteLine($summary)
            $logWriter.Dispose()
        }
        catch {
            Write-Host "[ERROR] Could not close the detector log: $_"
            $exitCode = 1
        }
    }
    Set-Location -LiteralPath $initialLocation.Path -ErrorAction Stop
}
exit $exitCode
