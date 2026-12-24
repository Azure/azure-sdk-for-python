# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
#Requires -Version 7.2

Describe 'Get-SharedTestResources' {
    BeforeEach {
        $script:repository = Join-Path $TestDrive 'test-resource-repo'
        $script:sourcePath = Join-Path $script:repository 'tools/azure-ai-projects-test-resources/ci/shared'
        New-Item -ItemType Directory -Path $script:sourcePath -Force | Out-Null
        Set-Content -LiteralPath (Join-Path $script:sourcePath 'Invoke-ResourceProvisioning.ps1') -Value '# fixture'
        Set-Content -LiteralPath (Join-Path $script:sourcePath 'new.txt') -Value 'new bundle'

        git -C $script:repository init --quiet
        if ($LASTEXITCODE -ne 0) { throw 'Could not initialize the fixture repository.' }
        git -C $script:repository config user.name 'Pester'
        git -C $script:repository config user.email 'pester@example.invalid'
        git -C $script:repository add .
        git -C $script:repository commit --quiet -m 'Create test bundle'
        if ($LASTEXITCODE -ne 0) { throw 'Could not commit the fixture repository.' }
    }

    It 'replaces an existing bundle when the destination is relative' {
        $destination = Join-Path $TestDrive 'shared'
        New-Item -ItemType Directory -Path $destination | Out-Null
        Set-Content -LiteralPath (Join-Path $destination 'old.txt') -Value 'old bundle'
        $scriptPath = Join-Path $PSScriptRoot '../Get-SharedTestResources.ps1'

        Push-Location $TestDrive
        try {
            & $scriptPath -RepositoryPath $script:repository -Folder 'tools/azure-ai-projects-test-resources' -Destination 'shared'
        }
        finally {
            Pop-Location
        }

        Test-Path -LiteralPath (Join-Path $destination 'new.txt') | Should -Be $true
        Test-Path -LiteralPath (Join-Path $destination 'old.txt') | Should -Be $false
    }
}
