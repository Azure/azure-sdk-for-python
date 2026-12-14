# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

. (Join-Path $PSScriptRoot "TestHelpers.ps1")
$paths = Get-RerecordTestPaths $PSScriptRoot

function New-PublishRepository {
    param([string]$Root)

    $remote = Join-Path $Root "remote.git"
    New-Item -ItemType Directory -Path $remote -Force | Out-Null
    Invoke-TestGit $remote init --bare --initial-branch=main | Out-Null
    $source = Join-Path $Root "source"
    $package = Join-Path $source "sdk\ai\azure-ai-projects"
    Initialize-TestRepository $source
    Write-TestAssetsFile (Join-Path $package "assets.json") "python/ai/azure-ai-projects_root0"
    Write-TestAssetsFile (Join-Path $package "tests\recordings\agents\assets.json") "python/ai/azure-ai-projects_agents0"
    Write-TestFile (Join-Path $source ".github\PULL_REQUEST_TEMPLATE.md") "# Description`n`nPlaceholder.`n`n# All SDK Contribution checklist:`n- [ ] **Checklist item**`n"
    Invoke-TestGit $source add . | Out-Null
    Invoke-TestGit $source commit -m "package" | Out-Null
    Invoke-TestGit $source remote add origin $remote | Out-Null
    Invoke-TestGit $source push --quiet origin main | Out-Null
    Invoke-TestGit $source switch --quiet -c feature/azure-ai-projects/vnext | Out-Null
    Invoke-TestGit $source push --quiet origin feature/azure-ai-projects/vnext | Out-Null

    $gh = Join-Path $Root "gh.ps1"
    Write-TestFile $gh @'
Add-Content -LiteralPath $env:SYNTHETIC_GH_LOG -Value ($args -join " ")
if ($args[0] -eq "pr" -and $args[1] -eq "list") {
    if ($env:SYNTHETIC_GH_EXISTING_PR) { $env:SYNTHETIC_GH_EXISTING_PR }
    exit 0
}
if ($args[0] -eq "pr" -and $args[1] -eq "create") {
    Copy-Item -LiteralPath $args[[array]::IndexOf($args, "--body-file") + 1] -Destination $env:SYNTHETIC_GH_BODY
    "https://github.com/Azure/azure-sdk-for-python/pull/123"
    exit 0
}
exit 1
'@
    [pscustomobject]@{
        Root = $Root
        Remote = $remote
        Source = $source
        Package = $package
        AgentsAssets = Join-Path $package "tests\recordings\agents\assets.json"
        GitHubCli = $gh
        GitHubLog = Join-Path $Root "gh-log.txt"
        GitHubBody = Join-Path $Root "gh-body.md"
    }
}

function Invoke-Publisher {
    param([pscustomobject]$Repo, [hashtable]$Arguments, [string]$ExistingPullRequest)
    $env:SYNTHETIC_GH_LOG = $Repo.GitHubLog
    $env:SYNTHETIC_GH_BODY = $Repo.GitHubBody
    $env:SYNTHETIC_GH_EXISTING_PR = $ExistingPullRequest
    $lines = [System.Collections.Generic.List[string]]::new()
    $caught = $null
    try {
        & $paths.Publisher -PackageRoot $Repo.Package -GitHubCli $Repo.GitHubCli @Arguments |
            ForEach-Object { $lines.Add([string]$_) }
    } catch { $caught = $_ } finally {
        Remove-Item Env:SYNTHETIC_GH_LOG, Env:SYNTHETIC_GH_BODY, Env:SYNTHETIC_GH_EXISTING_PR -ErrorAction SilentlyContinue
    }
    [pscustomobject]@{ Text = $lines -join "`n"; Error = $caught }
}

Describe "OpenRecordingsPullRequest.ps1" {
    It "refuses to publish when other files changed" {
        $repo = New-PublishRepository (Join-Path $TestDrive "other")
        Write-TestAssetsFile $repo.AgentsAssets "python/ai/azure-ai-projects_agents1"
        Write-TestFile (Join-Path $repo.Package "notes.txt") "unrelated"
        $result = Invoke-Publisher $repo @{ ConfirmPublish = $true }

        $result.Error.Exception.Message | Should Match "changes other than updated assets.json files"
    }

    It "refuses to publish when no assets.json changed" {
        $repo = New-PublishRepository (Join-Path $TestDrive "none")
        $result = Invoke-Publisher $repo @{ ConfirmPublish = $true }

        $result.Error.Exception.Message | Should Match "No assets.json file has changed"
    }

    It "refuses an assets.json change beyond the Tag" {
        $repo = New-PublishRepository (Join-Path $TestDrive "beyond")
        $assets = Get-Content -LiteralPath $repo.AgentsAssets -Raw | ConvertFrom-Json
        $assets.TagPrefix = "python/ai/other"
        $assets.Tag = "python/ai/azure-ai-projects_agents1"
        Write-TestFile $repo.AgentsAssets ($assets | ConvertTo-Json)
        $result = Invoke-Publisher $repo @{ ConfirmPublish = $true }

        $result.Error.Exception.Message | Should Match "changed more than its Tag \(TagPrefix\)"
    }

    It "previews the publication without changing anything" {
        $repo = New-PublishRepository (Join-Path $TestDrive "preview")
        Write-TestAssetsFile $repo.AgentsAssets "python/ai/azure-ai-projects_agents1"
        $head = Invoke-TestGit $repo.Source rev-parse HEAD
        $result = Invoke-Publisher $repo @{}

        $result.Error | Should BeNullOrEmpty
        $result.Text | Should Match "Branch: rerecord/azure-ai-projects/\d{8}-\d{4} \(new\)"
        $result.Text | Should Match "assets.json: sdk/ai/azure-ai-projects/tests/recordings/agents/assets.json Tag python/ai/azure-ai-projects_agents0 -> python/ai/azure-ai-projects_agents1"
        $result.Text | Should Match "Pull request: open a draft against feature/azure-ai-projects/vnext"
        Invoke-TestGit $repo.Source rev-parse HEAD | Should Be $head
        Invoke-TestGit $repo.Source branch --show-current | Should Be "feature/azure-ai-projects/vnext"
    }

    It "commits only assets.json on a new branch and opens a draft pull request" {
        $repo = New-PublishRepository (Join-Path $TestDrive "create")
        Write-TestAssetsFile $repo.AgentsAssets "python/ai/azure-ai-projects_agents1"
        $result = Invoke-Publisher $repo @{ BranchName = "rerecord/azure-ai-projects/test"; ConfirmPublish = $true }

        $result.Error | Should BeNullOrEmpty
        $result.Text | Should Match "Opened draft pull request: https://github.com/Azure/azure-sdk-for-python/pull/123"
        Invoke-TestGit $repo.Source show --name-only --format= HEAD | Should Be "sdk/ai/azure-ai-projects/tests/recordings/agents/assets.json"
        (Invoke-TestGit $repo.Source ls-remote origin refs/heads/rerecord/azure-ai-projects/test).Split("`t")[0] | Should Be (Invoke-TestGit $repo.Source rev-parse HEAD)
        Get-Content -LiteralPath $repo.GitHubLog -Raw | Should Match "pr create --draft --base feature/azure-ai-projects/vnext --head rerecord/azure-ai-projects/test"
        $body = Get-Content -LiteralPath $repo.GitHubBody -Raw
        $body | Should Match "https://github.com/Azure/azure-sdk-assets/tree/python/ai/azure-ai-projects_agents1"
        $body | Should Match "# All SDK Contribution checklist:"
        $body | Should Not Match "Placeholder"
    }

    It "updates the open pull request of the current topic branch" {
        $repo = New-PublishRepository (Join-Path $TestDrive "update")
        Invoke-TestGit $repo.Source switch --quiet -c topic | Out-Null
        Invoke-TestGit $repo.Source push --quiet -u origin topic | Out-Null
        Write-TestAssetsFile $repo.AgentsAssets "python/ai/azure-ai-projects_agents1"
        $result = Invoke-Publisher $repo @{ ConfirmPublish = $true } "https://github.com/Azure/azure-sdk-for-python/pull/99"

        $result.Error | Should BeNullOrEmpty
        $result.Text | Should Match "Updated pull request: https://github.com/Azure/azure-sdk-for-python/pull/99"
        Get-Content -LiteralPath $repo.GitHubLog -Raw | Should Not Match "pr create"
        (Invoke-TestGit $repo.Source ls-remote origin refs/heads/topic).Split("`t")[0] | Should Be (Invoke-TestGit $repo.Source rev-parse HEAD)
    }

    It "requires a base branch for a topic branch without a pull request" {
        $repo = New-PublishRepository (Join-Path $TestDrive "no-pr")
        Invoke-TestGit $repo.Source switch --quiet -c topic | Out-Null
        Write-TestAssetsFile $repo.AgentsAssets "python/ai/azure-ai-projects_agents1"
        $result = Invoke-Publisher $repo @{ ConfirmPublish = $true }

        $result.Error.Exception.Message | Should Match "No open pull request tracks 'topic'"
    }
}
