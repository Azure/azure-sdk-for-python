# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

# Stage the TypeSpec input for an azure-ai-projects regeneration that runs as a Copilot cloud agent task.
#
# Usage (with GH_TOKEN set; the repository's copilot-setup-steps workflow runs it before the agent starts):
#   ./sdk/ai/azure-ai-projects/.github/skills/azure-ai-projects-run-issue-regeneration/scripts/StageSpecInput.ps1
#   ./sdk/ai/azure-ai-projects/.github/skills/azure-ai-projects-run-issue-regeneration/scripts/StageSpecInput.ps1 -Commit <40-char-sha>
#
# Behavior:
#   The Copilot cloud agent must not clone or fetch other repositories, so it can neither run the clone in
#   `tsp-client update` nor read upstream commit history. This script does both before the session starts,
#   while ordinary network access is still available.
#
#   Without -Commit, it finds the pull request for the current branch and reads the `TypeSpec commit` value
#   from the issues that pull request closes (the regeneration issue) or, when it closes none, from the pull
#   request description. Any other session is not a regeneration: the script exits 0 without writing anything.
#
#   For a regeneration, it writes <repository root>/../azure-ai-projects-regen-input/:
#     input.json                       repo, commit, baseCommit, directory, and additionalDirectories
#     typespec-commit-descriptions.md  upstream commit subjects and bodies for baseCommit..commit
#     spec/                            the TypeSpec directories at `commit`, in a new git repository
#                                      with no history or remote, for `tsp-client update --local-spec-repo`
#   additionalDirectories is the list in the TypeSpec project's tspconfig.yaml at `commit` (the option
#   `tsp-client init` reads), so directories the spec added since the last regeneration are staged too. When
#   tspconfig.yaml lists none, the package's tsp-location file is used instead.
#   baseCommit is the commit that the pull request's base branch pins (or -BaseCommit). If staging fails,
#   the script writes error.txt with the reason and exits 1, so the agent reports it instead of cloning.

[CmdletBinding()]
param(
    [string]$Commit,
    [string]$BaseCommit,
    [string]$Repository = $env:GITHUB_REPOSITORY,
    [string]$Branch,
    [string]$RepositoryRoot,
    [string]$OutputDirectory,
    [string]$SpecRepositoryUrl,
    [int]$Attempts = 3,
    [int]$RetryDelaySeconds = 10
)

$ErrorActionPreference = "Stop"

$packagePath = "sdk/ai/azure-ai-projects"
# The emit skill reads tsp-location.yaml first and falls back to tsp-location.yaml.saved.
$locationFileNames = @("tsp-location.yaml", "tsp-location.yaml.saved")
$commitPatterns = @(
    # Regeneration issue form: "### TypeSpec commit" followed by the value on its own line.
    '(?m)^###[ \t]*TypeSpec commit[ \t]*\r?\n(?:[ \t]*\r?\n)*[ \t]*([0-9a-f]{40})[ \t]*\r?$',
    # Single-line forms: "TypeSpec commit: <sha>" or "- TypeSpec commit SHA: `<sha>`".
    '(?m)^[ \t]*(?:-[ \t]*)?TypeSpec commit(?: SHA)?:[ \t]*`?([0-9a-f]{40})`?[ \t]*\r?$'
)

function Invoke-Git {
    $output = & git @args
    if ($LASTEXITCODE -ne 0) {
        throw "git $($args -join ' ') failed with exit code $LASTEXITCODE"
    }
    $output
}

function Get-TypeSpecCommits([string]$Text) {
    if (-not $Text) { return @() }
    $found = foreach ($pattern in $commitPatterns) {
        foreach ($match in [regex]::Matches($Text, $pattern)) { $match.Groups[1].Value }
    }
    @($found | Sort-Object -Unique)
}

function Read-TspLocation([string]$Content) {
    $location = @{ additionalDirectories = @() }
    $inList = $false
    foreach ($line in $Content -split '\r?\n') {
        if ($line -match '^(directory|commit|repo):\s*(\S+)\s*$') {
            $location[$Matches[1]] = $Matches[2].Trim('"', "'")
            $inList = $false
        } elseif ($line -match '^additionalDirectories:\s*$') {
            $inList = $true
        } elseif ($inList -and $line -match '^\s*-\s*(\S+)\s*$') {
            # This package's tsp-location lists items without indentation.
            $location.additionalDirectories += $Matches[1].Trim('"', "'")
        } elseif ($line -match '^\S') {
            $inList = $false
        }
    }
    $location
}

# Reads options."@azure-tools/typespec-client-generator-cli".additionalDirectories from a TypeSpec project's
# tspconfig.yaml. Returns $null when the option is absent.
function Read-TspConfigAdditionalDirectories([string]$Content) {
    $optionIndent = -1
    $listIndent = -1
    $directories = $null
    foreach ($rawLine in $Content -split '\r?\n') {
        $line = $rawLine -replace '\s+#.*$', ""
        if ($line -match '^\s*(#|$)') { continue }
        $indent = $line.Length - $line.TrimStart().Length
        if ($optionIndent -lt 0) {
            if ($line -match '^\s*["'']?@azure-tools/typespec-client-generator-cli["'']?:\s*$') { $optionIndent = $indent }
        } elseif ($indent -le $optionIndent) {
            break
        } elseif ($listIndent -lt 0) {
            if ($line -match '^\s*["'']?additionalDirectories["'']?:\s*$') {
                $listIndent = $indent
                $directories = @()
            }
        } elseif ($indent -ge $listIndent -and $line -match '^\s*-\s*["'']?([^"''\s]+)["'']?$') {
            $directories += $Matches[1]
        } elseif ($indent -le $listIndent) {
            break
        }
    }
    if ($null -eq $directories) { return $null }
    , $directories
}

function Assert-SpecPath([string]$Path, [string]$Source) {
    if ($Path -cnotmatch '^specification/[A-Za-z0-9._/-]+$' -or $Path -match '(^|/)\.\.?(/|$)') {
        throw "Unexpected TypeSpec directory '$Path' in $Source."
    }
}

function Find-RegenerationCommit {
    for ($attempt = 1; ; $attempt++) {
        $json = & gh pr view $Branch --repo $Repository --json "number,body,baseRefName,createdAt,closingIssuesReferences" 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $json) { return $null }
        $pr = ($json -join "`n") | ConvertFrom-Json
        $issues = @($pr.closingIssuesReferences | Where-Object { $_.url -like "https://github.com/$Repository/issues/*" })
        $issueText = foreach ($issue in $issues) {
            $body = & gh issue view $issue.number --repo $Repository --json body --jq .body
            if ($LASTEXITCODE -eq 0) { $body -join "`n" }
        }
        $commits = @(Get-TypeSpecCommits $(if ($issues.Count) { $issueText -join "`n" } else { $pr.body }))
        # The issue link can trail a new pull request by a few seconds when the session starts.
        $fresh = ([datetime]::UtcNow - ([datetime]$pr.createdAt).ToUniversalTime()).TotalMinutes -lt 5
        if ($commits.Count -or $issues.Count -or -not $fresh -or $attempt -ge $Attempts) {
            return [pscustomobject]@{ PullRequest = $pr; Issues = @($issues | ForEach-Object number); Commits = $commits }
        }
        Start-Sleep -Seconds $RetryDelaySeconds
    }
}

if (-not $RepositoryRoot) { $RepositoryRoot = (Invoke-Git -C $PSScriptRoot rev-parse --show-toplevel).Trim() }
if (-not $OutputDirectory) { $OutputDirectory = Join-Path (Split-Path $RepositoryRoot -Parent) "azure-ai-projects-regen-input" }

$pullRequest = $null
$issueNumbers = @()
if (-not $Commit) {
    if (-not $Branch) { $Branch = (& git -C $RepositoryRoot branch --show-current) -join "" }
    if (-not $Repository -or -not $Branch) {
        Write-Host "No repository or branch to inspect; not an azure-ai-projects regeneration."
        exit 0
    }
    $found = Find-RegenerationCommit
    if (-not $found) {
        Write-Host "No pull request for branch '$Branch'; not an azure-ai-projects regeneration."
        exit 0
    }
    if (-not $found.Commits.Count) {
        Write-Host "Pull request #$($found.PullRequest.number) names no TypeSpec commit; not an azure-ai-projects regeneration."
        exit 0
    }
    $pullRequest = $found.PullRequest
    $issueNumbers = $found.Issues
}

$staging = "$OutputDirectory.partial"
try {
    if ($pullRequest -and $found.Commits.Count -gt 1) {
        throw "Pull request #$($pullRequest.number) and its issues name more than one TypeSpec commit: $($found.Commits -join ', ')."
    }
    if (-not $Commit) { $Commit = $found.Commits[0] }
    if ($Commit -cnotmatch '^[0-9a-f]{40}$') { throw "TypeSpec commit '$Commit' is not a 40-character lowercase SHA." }

    $packageRoot = Join-Path $RepositoryRoot $packagePath
    $locationFile = $locationFileNames | ForEach-Object { Join-Path $packageRoot $_ } |
        Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (-not $locationFile) { throw "No $($locationFileNames -join ' or ') in $packageRoot." }
    $location = Read-TspLocation (Get-Content -LiteralPath $locationFile -Raw)
    if ($location.repo -cne "Azure/azure-rest-api-specs") { throw "Unexpected TypeSpec repository '$($location.repo)'." }
    Assert-SpecPath $location.directory $locationFile

    if (-not $BaseCommit) {
        $BaseCommit = $location.commit
        if ($pullRequest.baseRefName) {
            foreach ($name in $locationFileNames) {
                $encoded = & gh api "repos/$Repository/contents/$packagePath/$($name)?ref=$($pullRequest.baseRefName)" --jq .content 2>$null
                if ($LASTEXITCODE -eq 0 -and $encoded) {
                    $base64 = ($encoded -join "") -replace '\s', ""
                    $baseContent = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($base64))
                    $BaseCommit = (Read-TspLocation $baseContent).commit
                    break
                }
            }
        }
    }
    if ($BaseCommit -cnotmatch '^[0-9a-f]{40}$') { throw "Base TypeSpec commit '$BaseCommit' is not a 40-character lowercase SHA." }

    if (Test-Path -LiteralPath $staging) { Remove-Item -LiteralPath $staging -Recurse -Force }
    New-Item -ItemType Directory -Force $staging | Out-Null
    $specRoot = Join-Path $staging "spec"
    if (-not $SpecRepositoryUrl) { $SpecRepositoryUrl = "https://github.com/$($location.repo).git" }

    # The same treeless sparse checkout that `tsp-client update` performs.
    Invoke-Git clone --quiet --no-checkout --filter=tree:0 $SpecRepositoryUrl $specRoot
    foreach ($sha in @($Commit, $BaseCommit) | Sort-Object -Unique) {
        & git -C $specRoot cat-file -e "$sha^{commit}" 2>$null
        if ($LASTEXITCODE -ne 0) { Invoke-Git -C $specRoot fetch --quiet --no-tags --filter=tree:0 origin $sha }
    }

    # tsp-client copies only the directories that the location file lists. Stage the list that the project's
    # tspconfig.yaml declares at this commit, so imports of directories added since the last regeneration resolve.
    $tspConfig = (& git -C $specRoot show "$($Commit):$($location.directory)/tspconfig.yaml" 2>$null) -join "`n"
    $declared = if ($LASTEXITCODE -eq 0) { Read-TspConfigAdditionalDirectories $tspConfig } else { $null }
    if ($null -ne $declared) {
        $additionalDirectories = @($declared)
        $directoriesSource = "tspconfig.yaml"
    } else {
        $additionalDirectories = @($location.additionalDirectories)
        $directoriesSource = "tsp-location"
    }
    foreach ($path in $additionalDirectories) { Assert-SpecPath $path "the $directoriesSource directory list" }
    $paths = @($location.directory) + $additionalDirectories

    Invoke-Git -C $specRoot sparse-checkout init
    foreach ($path in $paths) { Invoke-Git -C $specRoot sparse-checkout add $path }
    Invoke-Git -C $specRoot checkout --quiet --detach $Commit
    foreach ($path in $paths) {
        if (-not (Test-Path -LiteralPath (Join-Path $specRoot $path))) {
            throw "'$path' does not exist in $($location.repo) at $Commit."
        }
    }
    $format = @("commit %H", "subject: %s", "", "%b", "---") -join "%n"
    $descriptions = Invoke-Git -C $specRoot log --reverse "--format=$format" "$BaseCommit..$Commit"

    # Leave only the sources: the agent gets no upstream history or remote to fetch from. tsp-client still
    # needs a git repository root to resolve the additional directories.
    Remove-Item -LiteralPath (Join-Path $specRoot ".git") -Recurse -Force
    Invoke-Git init --quiet $specRoot

    Set-Content -LiteralPath (Join-Path $staging "typespec-commit-descriptions.md") -Value ($descriptions -join "`n")
    [ordered]@{
        repo = $location.repo
        commit = $Commit
        baseCommit = $BaseCommit
        directory = $location.directory
        additionalDirectories = @($additionalDirectories)
        additionalDirectoriesSource = $directoriesSource
        pullRequest = $pullRequest.number
        issues = @($issueNumbers)
    } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $staging "input.json")

    if (Test-Path -LiteralPath $OutputDirectory) { Remove-Item -LiteralPath $OutputDirectory -Recurse -Force }
    Move-Item -LiteralPath $staging -Destination $OutputDirectory
    Write-Host "Staged $($location.repo)@$Commit (base $BaseCommit) in $OutputDirectory"
} catch {
    if (Test-Path -LiteralPath $staging) { Remove-Item -LiteralPath $staging -Recurse -Force -ErrorAction SilentlyContinue }
    New-Item -ItemType Directory -Force $OutputDirectory | Out-Null
    Set-Content -LiteralPath (Join-Path $OutputDirectory "error.txt") -Value "$_"
    Write-Error "Could not stage the TypeSpec input: $_" -ErrorAction Continue
    exit 1
}
