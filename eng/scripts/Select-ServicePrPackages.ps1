[CmdletBinding()]
param (
    [Parameter(Mandatory)][string] $ServiceDirectory,
    [Parameter(Mandatory)][string] $PackagePropertiesFolder
)

$ErrorActionPreference = 'Stop'
$kept = @()
if (Test-Path -LiteralPath $PackagePropertiesFolder -PathType Container) {
    foreach ($file in Get-ChildItem -LiteralPath $PackagePropertiesFolder -Filter '*.json' -File) {
        $package = Get-Content -LiteralPath $file.FullName -Raw | ConvertFrom-Json
        if ($package.ServiceDirectory -eq $ServiceDirectory) {
            $kept += $package.Name
        } else {
            Remove-Item -LiteralPath $file.FullName
        }
    }
}

if ($kept) {
    Write-Host "Selected ${ServiceDirectory} packages: $($kept -join ', ')"
} else {
    Write-Host "No ${ServiceDirectory} packages changed in this PR; nothing to build or test."
}
