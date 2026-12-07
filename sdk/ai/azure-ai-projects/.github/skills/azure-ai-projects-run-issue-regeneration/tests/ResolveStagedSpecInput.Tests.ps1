# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

$resolveScript = (Resolve-Path (Join-Path (Join-Path $PSScriptRoot "..") "scripts/ResolveStagedSpecInput.ps1")).Path
$project = "specification/ai-foundry/data-plane/Foundry/src/sdk-python-js-azure-ai-projects"
$agents = "specification/ai-foundry/data-plane/Foundry/src/agents"
$router = "specification/ai-foundry/data-plane/Foundry/src/model-router"
$common = "specification/ai-foundry/data-plane/Foundry/src/common"
$target = "1" * 40
$base = "2" * 40

# Writes what StageSpecInput.ps1 stages, plus the package's tsp-location.yaml after the emit skill's Step 5a.
function New-StagedInputFixture {
    param([string]$Root, [string]$PinnedCommit, [string]$StagedCommit, [string[]]$StagedDirectories, [string[]]$PinnedDirectories)
    $specInput = Join-Path $Root "azure-ai-projects-regen-input"
    $projectPath = Join-Path (Join-Path $specInput "spec") $project
    New-Item -ItemType Directory -Path $projectPath -Force | Out-Null
    Set-Content -LiteralPath (Join-Path $projectPath "tspconfig.yaml") -Value "options: {}"
    $staged = [ordered]@{
        repo = "Azure/azure-rest-api-specs"
        commit = $StagedCommit
        baseCommit = $base
        directory = $project
    }
    if ($StagedDirectories) {
        $staged.additionalDirectories = $StagedDirectories
        $staged.additionalDirectoriesSource = "tspconfig.yaml"
        foreach ($directory in $StagedDirectories) {
            New-Item -ItemType Directory -Path (Join-Path (Join-Path $specInput "spec") $directory) -Force | Out-Null
        }
    }
    $staged | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $specInput "input.json")
    $packageRoot = Join-Path $Root "package"
    New-Item -ItemType Directory -Path $packageRoot -Force | Out-Null
    $tspLocation = Join-Path $packageRoot "tsp-location.yaml"
    $lines = @("directory: $project", "commit: $PinnedCommit", "repo: Azure/azure-rest-api-specs")
    if ($PinnedDirectories) { $lines += @("additionalDirectories: ") + @($PinnedDirectories | ForEach-Object { "- $_" }) }
    Set-Content -LiteralPath $tspLocation -Value $lines
    [pscustomobject]@{ SpecInput = $specInput; TspLocation = $tspLocation; Project = $projectPath }
}

function Get-ResolveError {
    param($Fixture, [string]$Commit)
    try {
        & $resolveScript -Commit $Commit -SpecInput $Fixture.SpecInput -TspLocationPath $Fixture.TspLocation | Out-Null
    } catch {
        return $_.Exception.Message
    }
    $null
}

Describe "ResolveStagedSpecInput.ps1" {
    It "prints the staged TypeSpec project for the validated commit" {
        $fixture = New-StagedInputFixture (Join-Path $TestDrive "match") $target $target
        $actual = & $resolveScript -Commit $target -SpecInput $fixture.SpecInput -TspLocationPath $fixture.TspLocation

        $actual | Should Be (Resolve-Path -LiteralPath $fixture.Project).Path
    }

    It "updates tsp-location.yaml to the additional directories that were staged" {
        $fixture = New-StagedInputFixture (Join-Path $TestDrive "directories") $target $target @($agents, $router, $common) @($agents, $common)
        $actual = & $resolveScript -Commit $target -SpecInput $fixture.SpecInput -TspLocationPath $fixture.TspLocation

        $actual | Should Be (Resolve-Path -LiteralPath $fixture.Project).Path
        $expected = @("directory: $project", "commit: $target", "repo: Azure/azure-rest-api-specs", "additionalDirectories: ", "- $agents", "- $router", "- $common")
        ((Get-Content -LiteralPath $fixture.TspLocation) -join "|") | Should Be ($expected -join "|")
    }

    It "rejects a tsp-location.yaml that still pins another commit" {
        $fixture = New-StagedInputFixture (Join-Path $TestDrive "stale-pin") $base $target

        Get-ResolveError $fixture $target | Should Match "pins $base, not $target"
    }

    It "rejects staged input for a different commit" {
        $fixture = New-StagedInputFixture (Join-Path $TestDrive "stale-input") $base $target

        Get-ResolveError $fixture $base | Should Match "staged TypeSpec input is for $target, not $base"
    }

    It "reports the staging failure recorded in error.txt" {
        $fixture = New-StagedInputFixture (Join-Path $TestDrive "failed") $target $target
        Set-Content -LiteralPath (Join-Path $fixture.SpecInput "error.txt") -Value "'specification/x' does not exist"

        Get-ResolveError $fixture $target | Should Match "failed before this session: 'specification/x' does not exist"
    }

    It "refuses to continue without staged input" {
        $fixture = New-StagedInputFixture (Join-Path $TestDrive "missing") $target $target
        Remove-Item -LiteralPath (Join-Path $fixture.SpecInput "input.json")

        Get-ResolveError $fixture $target | Should Match "No staged TypeSpec input .* do not clone the spec repository instead"
    }
}
