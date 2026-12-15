[CmdletBinding()]
param (
    [Parameter(Mandatory)][string] $ServiceDirectory,
    [Parameter(Mandatory)][string] $PackagePropertiesFolder
)

$ErrorActionPreference = 'Stop'
$kept = @()
$blobSelectedForValidation = $false
if (Test-Path -LiteralPath $PackagePropertiesFolder -PathType Container) {
    foreach ($file in Get-ChildItem -LiteralPath $PackagePropertiesFolder -Filter '*.json' -File) {
        $package = Get-Content -LiteralPath $file.FullName -Raw | ConvertFrom-Json
        if ($package.ServiceDirectory -eq $ServiceDirectory) {
            $kept += $package.Name
            if ($package.Name -eq 'azure-storage-blob' -and $package.IncludedForValidation) {
                $blobSelectedForValidation = $true
            }
        } else {
            Remove-Item -LiteralPath $file.FullName
        }
    }
}

if ($ServiceDirectory -eq 'storage' -and $blobSelectedForValidation -and 'azure-storage-extensions' -notin $kept) {
    # Build blob's native dev requirement on the build agents, not the test agents.
    & (Join-Path $PSScriptRoot '../common/scripts/Save-Package-Properties.ps1') `
        -ServiceDirectory $ServiceDirectory -OutDirectory $PackagePropertiesFolder -ArtifactList @('azure-storage-extensions')
    if ($LASTEXITCODE) {
        exit $LASTEXITCODE
    }
    $kept += 'azure-storage-extensions'
}

# Artifact transfer drops empty directories, including after indirect packages are filtered out.
New-Item -ItemType Directory -Force -Path $PackagePropertiesFolder | Out-Null
Set-Content -LiteralPath (Join-Path $PackagePropertiesFolder 'selection.txt') -Value 'PR package selection completed.'

if ($kept) {
    Write-Host "Selected ${ServiceDirectory} packages: $($kept -join ', ')"
} else {
    Write-Host "No ${ServiceDirectory} packages changed in this PR; nothing to build or test."
}
