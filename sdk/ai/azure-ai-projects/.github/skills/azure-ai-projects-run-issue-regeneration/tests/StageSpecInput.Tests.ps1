# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

$stageScript = (Resolve-Path (Join-Path (Join-Path $PSScriptRoot "..") "scripts/StageSpecInput.ps1")).Path
$project = "specification/ai-foundry/data-plane/Foundry/src/sdk-python-js-azure-ai-projects"
$agents = "specification/ai-foundry/data-plane/Foundry/src/agents"
$common = "specification/ai-foundry/data-plane/Foundry/src/common"

function Invoke-TestGit {
    $root = $args[0]
    $arguments = @($args | Select-Object -Skip 1)
    $output = @(& git -C $root -c user.name=Test -c user.email=test@example.com @arguments 2>&1)
    if ($LASTEXITCODE -ne 0) {
        throw "git $($arguments -join ' ') failed: $($output -join [Environment]::NewLine)"
    }
    ($output -join [Environment]::NewLine).Trim()
}

function Write-TestFile {
    param([string]$Root, [string]$RelativePath, [string]$Content)
    $path = Join-Path $Root $RelativePath
    New-Item -ItemType Directory -Path (Split-Path $path -Parent) -Force | Out-Null
    [IO.File]::WriteAllText($path, $Content)
}

# Matches this package's tsp-location.yaml.saved, which lists additional directories without indentation.
function Get-TspLocationContent {
    param([string]$Commit, [string]$AgentsDirectory = $agents)
    $lines = @(
        "directory: $project",
        "commit: $Commit",
        "repo: Azure/azure-rest-api-specs",
        "additionalDirectories: ",
        "- $AgentsDirectory",
        "- $common",
        ""
    )
    $lines -join "`n"
}

# Mirrors the Foundry project's tspconfig.yaml, which declares the directories that tsp-client must copy.
function Get-TspConfigContent {
    param([string[]]$Directories)
    $lines = @(
        "emit:",
        "  - ""@azure-tools/typespec-python""",
        "options:",
        "  ""@azure-tools/typespec-python"":",
        "    flavor: azure",
        "  ""@azure-tools/typespec-client-generator-cli"":",
        "    additionalDirectories:"
    ) + @($Directories | ForEach-Object { "      - $_" }) + @("")
    $lines -join "`n"
}

# A local stand-in for Azure/azure-rest-api-specs with a base and a target commit.
function New-StagingFixture {
    param([string]$Root)
    $specs = Join-Path $Root "specs"
    New-Item -ItemType Directory -Path $specs -Force | Out-Null
    Invoke-TestGit $specs init --quiet --initial-branch=main | Out-Null
    Invoke-TestGit $specs config uploadpack.allowFilter true | Out-Null
    Invoke-TestGit $specs config uploadpack.allowAnySHA1InWant true | Out-Null
    Write-TestFile $specs "$project/tspconfig.yaml" "options: {}`n"
    Write-TestFile $specs "$agents/main.tsp" "// v1`n"
    Write-TestFile $specs "$common/models.tsp" "// common`n"
    Write-TestFile $specs "specification/other/ignored.tsp" "// other`n"
    Invoke-TestGit $specs add . | Out-Null
    Invoke-TestGit $specs commit --quiet -m "Base spec" | Out-Null
    $base = Invoke-TestGit $specs rev-parse HEAD
    Write-TestFile $specs "$agents/main.tsp" "// v2`n"
    Invoke-TestGit $specs commit --quiet -am "Add agents v2" -m "Explains the agents change." | Out-Null
    $target = Invoke-TestGit $specs rev-parse HEAD
    $sdk = Join-Path $Root "sdk-repo"
    Write-TestFile $sdk "sdk/ai/azure-ai-projects/tsp-location.yaml.saved" (Get-TspLocationContent $base)
    [pscustomobject]@{
        Root = $Root
        Specs = $specs
        Sdk = $sdk
        Base = $base
        Target = $target
        Output = Join-Path $Root "azure-ai-projects-regen-input"
    }
}

function Get-RegenerationStub {
    param($Fixture, [string]$Commit)
    @{
        pr = @{
            number = 12
            body = "Thanks for assigning this issue to me."
            baseRefName = "feature/azure-ai-projects/vnext"
            createdAt = [datetime]::UtcNow.ToString("o")
            closingIssuesReferences = @(@{ number = 11; url = "https://github.com/Azure/azure-sdk-for-python/issues/11" })
        }
        issues = @{ "11" = (@("### TypeSpec commit", $Commit, "", "### Base branch", "feature/azure-ai-projects/vnext", "") -join "`n") }
        baseContent = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes((Get-TspLocationContent $Fixture.Base)))
    }
}

# Runs StageSpecInput.ps1 in a child pwsh, because it calls exit, with `gh` answering from $Stub.
function Invoke-StageScript {
    param($Fixture, $Stub)
    $stubPath = Join-Path $Fixture.Root "gh-stub.json"
    $Stub | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $stubPath
    $harness = Join-Path $Fixture.Root "stage-harness.ps1"
    @'
function global:gh {
    $stub = Get-Content -LiteralPath $env:GH_STUB -Raw | ConvertFrom-Json
    $global:LASTEXITCODE = 0
    switch ($args[0]) {
        "pr" { if ($stub.pr) { $stub.pr | ConvertTo-Json -Depth 5 } else { $global:LASTEXITCODE = 1 } }
        "issue" { $stub.issues."$($args[2])" }
        "api" { $stub.baseContent }
    }
}
& $env:STAGE_SCRIPT -Repository Azure/azure-sdk-for-python -Branch copilot/regen -RepositoryRoot $env:SDK_ROOT `
    -OutputDirectory $env:STAGE_OUTPUT -SpecRepositoryUrl $env:SPEC_URL -Attempts 1
exit $LASTEXITCODE
'@ | Set-Content -LiteralPath $harness
    $environment = @{
        GH_STUB = $stubPath
        STAGE_SCRIPT = $stageScript
        SDK_ROOT = $Fixture.Sdk
        STAGE_OUTPUT = $Fixture.Output
        SPEC_URL = ([uri]$Fixture.Specs).AbsoluteUri
    }
    foreach ($name in $environment.Keys) { Set-Item -Path "env:$name" -Value $environment[$name] }
    try {
        $output = @(& pwsh -NoProfile -NonInteractive -File $harness 2>&1)
        [pscustomobject]@{ ExitCode = $LASTEXITCODE; Output = $output -join [Environment]::NewLine }
    } finally {
        foreach ($name in $environment.Keys) { Remove-Item -Path "env:$name" -ErrorAction SilentlyContinue }
    }
}

Describe "StageSpecInput.ps1" {
    It "stages the issue's TypeSpec commit without upstream history" {
        $fixture = New-StagingFixture (Join-Path $TestDrive "stage")
        $result = Invoke-StageScript $fixture (Get-RegenerationStub $fixture $fixture.Target)

        $result.ExitCode | Should Be 0
        $staged = Get-Content -LiteralPath (Join-Path $fixture.Output "input.json") -Raw | ConvertFrom-Json
        $staged.commit | Should Be $fixture.Target
        $staged.baseCommit | Should Be $fixture.Base
        $staged.directory | Should Be $project
        ($staged.additionalDirectories -join ",") | Should Be "$agents,$common"
        $staged.additionalDirectoriesSource | Should Be "tsp-location"
        ($staged.issues -join ",") | Should Be "11"
        $descriptions = Get-Content -LiteralPath (Join-Path $fixture.Output "typespec-commit-descriptions.md") -Raw
        $descriptions | Should Match "commit $($fixture.Target)\r?\nsubject: Add agents v2"
        $descriptions | Should Not Match $fixture.Base
        $spec = Join-Path $fixture.Output "spec"
        (Get-Content -LiteralPath (Join-Path $spec "$agents/main.tsp") -Raw).Trim() | Should Be "// v2"
        Test-Path -LiteralPath (Join-Path $spec "$project/tspconfig.yaml") | Should Be $true
        Test-Path -LiteralPath (Join-Path $spec "$common/models.tsp") | Should Be $true
        Test-Path -LiteralPath (Join-Path $spec "specification/other") | Should Be $false
        Invoke-TestGit $spec remote | Should BeNullOrEmpty
        & git -C $spec rev-parse --verify --quiet HEAD | Out-Null
        $LASTEXITCODE | Should Not Be 0
    }

    It "stages the additional directories that the commit's tspconfig.yaml lists" {
        $fixture = New-StagingFixture (Join-Path $TestDrive "tspconfig-directories")
        $router = "specification/ai-foundry/data-plane/Foundry/src/model-router"
        Write-TestFile $fixture.Specs "$router/routes.tsp" "// model router`n"
        Write-TestFile $fixture.Specs "$project/tspconfig.yaml" (Get-TspConfigContent @($agents, $router, $common))
        Invoke-TestGit $fixture.Specs add . | Out-Null
        Invoke-TestGit $fixture.Specs commit --quiet -m "Add model router" | Out-Null
        $target = Invoke-TestGit $fixture.Specs rev-parse HEAD
        $result = Invoke-StageScript $fixture (Get-RegenerationStub $fixture $target)

        $result.ExitCode | Should Be 0
        $staged = Get-Content -LiteralPath (Join-Path $fixture.Output "input.json") -Raw | ConvertFrom-Json
        ($staged.additionalDirectories -join ",") | Should Be "$agents,$router,$common"
        $staged.additionalDirectoriesSource | Should Be "tspconfig.yaml"
        Test-Path -LiteralPath (Join-Path $fixture.Output "spec/$router/routes.tsp") | Should Be $true
    }

    It "ignores sessions that do not name a TypeSpec commit" {
        $fixture = New-StagingFixture (Join-Path $TestDrive "no-commit")
        $stub = Get-RegenerationStub $fixture $fixture.Target
        $stub.issues["11"] = "Please fix the README typo."
        $result = Invoke-StageScript $fixture $stub

        $result.ExitCode | Should Be 0
        Test-Path -LiteralPath $fixture.Output | Should Be $false
    }

    It "reports a TypeSpec directory missing at the commit in error.txt" {
        $fixture = New-StagingFixture (Join-Path $TestDrive "missing-directory")
        Write-TestFile $fixture.Sdk "sdk/ai/azure-ai-projects/tsp-location.yaml.saved" (Get-TspLocationContent $fixture.Base "$agents-missing")
        $result = Invoke-StageScript $fixture (Get-RegenerationStub $fixture $fixture.Target)

        $result.ExitCode | Should Be 1
        (Get-Content -LiteralPath (Join-Path $fixture.Output "error.txt") -Raw) | Should Match "agents-missing' does not exist"
        Test-Path -LiteralPath (Join-Path $fixture.Output "input.json") | Should Be $false
    }
}
