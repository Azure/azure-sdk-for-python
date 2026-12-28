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

$initialLocation = Get-Location
$savedConsoleEncoding = [Console]::OutputEncoding
$savedPythonEncoding = $env:PYTHONIOENCODING
$savedErrorActionPreference = $ErrorActionPreference
$logFile = $null
$absoluteOutputJsonFile = $null
$canRemoveOutput = $false
$exitCode = 1

try {
    if ($SdkRepoPath) {
        Set-Location -LiteralPath $SdkRepoPath -ErrorAction Stop
    }

    $absoluteOutputJsonFile = if ([System.IO.Path]::IsPathRooted($OutputJsonFile)) {
        [System.IO.Path]::GetFullPath($OutputJsonFile)
    }
    else {
        [System.IO.Path]::GetFullPath((Join-Path (Get-Location).Path $OutputJsonFile))
    }
    $logFile = "$absoluteOutputJsonFile.log"
    [System.IO.Directory]::CreateDirectory((Split-Path -Parent $logFile)) | Out-Null
    @(
        "Working directory: $((Get-Location).Path)"
        "PackagePath: $PackagePath"
        "OutputJsonFile: $absoluteOutputJsonFile"
    ) | Out-File -LiteralPath $logFile -Encoding UTF8 -ErrorAction Stop
    $absolutePackagePath = (Resolve-Path -LiteralPath $PackagePath -ErrorAction Stop).Path
    $protectedPaths = @("CHANGELOG.md", "stable.json", "current.json") | ForEach-Object {
        Join-Path $absolutePackagePath $_
    }
    if ($absoluteOutputJsonFile -in $protectedPaths) {
        throw "The output path must not overwrite package changelog inputs."
    }
    if (Test-Path -LiteralPath $absoluteOutputJsonFile -PathType Container) {
        throw "OutputJsonFile must be a file path: $absoluteOutputJsonFile"
    }
    $canRemoveOutput = $true
    if (Test-Path -LiteralPath $absoluteOutputJsonFile) {
        Remove-Item -LiteralPath $absoluteOutputJsonFile -ErrorAction Stop
    }
    $pythonPath = if ($IsWindows -or ($PSVersionTable.PSEdition -eq 'Desktop')) {
        Join-Path (Get-Location).Path ".venv\Scripts\python.exe"
    }
    else {
        Join-Path (Get-Location).Path ".venv/bin/python"
    }
    if (-not (Test-Path -LiteralPath $pythonPath -PathType Leaf)) {
        Write-Host "Virtual environment Python not found at '$pythonPath'. Falling back to 'python' on PATH."
        $pythonPath = (Get-Command python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
    }
    $pythonArgs = @(
        "-u", "-m", "packaging_tools.sdk_changelog",
        "--package-path", $absolutePackagePath, "--output-json", $absoluteOutputJsonFile
    )
    $commandLog = "Running command: `"$pythonPath`" $($pythonArgs | ConvertTo-Json -Compress)"
    Write-Host $commandLog
    $commandLog | Out-File -LiteralPath $logFile -Append -Encoding UTF8 -ErrorAction Stop

    # Native stderr alone is not a failure in Windows PowerShell.
    $ErrorActionPreference = "Continue"
    $PSNativeCommandUseErrorActionPreference = $false
    [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $env:PYTHONIOENCODING = "utf-8"
    $LASTEXITCODE = $null
    $output = & $pythonPath @pythonArgs 2>&1
    $pythonExitCode = $LASTEXITCODE
    $output | ForEach-Object { Write-Host $_.ToString() }
    $outputString = ($output | ForEach-Object { $_.ToString() }) -join "`n"
    "$outputString`nPython exit code: $pythonExitCode" |
        Out-File -LiteralPath $logFile -Append -Encoding UTF8 -ErrorAction Stop
    if ($pythonExitCode -ne 0 -or $outputString -match "(?m)^\[ERROR\]\s") {
        $exitCode = if ($pythonExitCode) { $pythonExitCode } else { 1 }
        throw "The Python SDK change detector failed. See $logFile."
    }
    if (-not (Test-Path -LiteralPath $absoluteOutputJsonFile -PathType Leaf)) {
        throw "The Python SDK change detector did not produce its output JSON file."
    }
    Write-Host "SDK change detection succeeded."
    $exitCode = 0
}
catch {
    $details = "[ERROR] $($_.Exception.ToString())`n$($_ | Out-String)`n$($_.ScriptStackTrace)"
    Write-Host $details
    if ($logFile) {
        $details | Out-File -LiteralPath $logFile -Append -Encoding UTF8 -ErrorAction Continue
    }
    if ($canRemoveOutput -and (Test-Path -LiteralPath $absoluteOutputJsonFile -PathType Leaf)) {
        Remove-Item -LiteralPath $absoluteOutputJsonFile -ErrorAction Continue
    }
}
finally {
    $ErrorActionPreference = $savedErrorActionPreference
    [Console]::OutputEncoding = $savedConsoleEncoding
    $env:PYTHONIOENCODING = $savedPythonEncoding
    Set-Location -LiteralPath $initialLocation.Path -ErrorAction Stop
}
exit $exitCode
