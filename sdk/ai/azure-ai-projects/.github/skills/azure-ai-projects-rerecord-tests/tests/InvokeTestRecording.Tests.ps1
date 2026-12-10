# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

. (Join-Path $PSScriptRoot "TestHelpers.ps1")
$paths = Get-RerecordTestPaths $PSScriptRoot

function Invoke-Runner {
    param([pscustomobject]$Repo, [hashtable]$Arguments)
    $lines = [System.Collections.Generic.List[string]]::new()
    $caught = $null
    try {
        & $paths.Runner -PackageRoot $Repo.PackageRoot -PythonExecutable $paths.PythonExecutable `
            -RecordingConflictCheckScript $Repo.ConflictCheck -RecordingCleanupScript $Repo.Cleanup @Arguments |
            ForEach-Object { $lines.Add([string]$_) }
    } catch { $caught = $_ }
    [pscustomobject]@{ Text = $lines -join "`n"; Error = $caught }
}

function Get-AgentsTag {
    param([pscustomobject]$Repo)
    (Get-Content -LiteralPath (Join-Path $Repo.PackageRoot "tests\recordings\agents\assets.json") -Raw | ConvertFrom-Json).Tag
}

$agents = "tests/agents/test_agents_synthetic.py::TestAgentsSynthetic"
$approved = @{ Mode = "record-and-playback"; Run = $true; ConfirmSelection = $true; ConfirmRecording = $true }

Describe "InvokeTestRecording.ps1" {
    It "previews the plan without recording or printing values" {
        $repo = New-SyntheticRecordingRepository (Join-Path $TestDrive "preview")
        $result = Invoke-Runner $repo @{ Tests = @("$agents::test_crud"); Mode = "record-and-playback" }

        $result.Error | Should BeNullOrEmpty
        $result.Text | Should Match "Assets: sdk/ai/azure-ai-projects/tests/recordings/agents/assets.json \(Tag python/ai/azure-ai-projects_agents0\): 1 test\(s\)"
        $result.Text | Should Match "Required: FOUNDRY_MODEL_NAME, FOUNDRY_PROJECT_ENDPOINT"
        $result.Text | Should Match "record command: pytest .*--foundry_model_name=<from \.env>"
        $result.Text | Should Match "playback command: pytest .*--azure_test_run_live=false"
        $result.Text | Should Not Match "real-model"
        Test-Path -LiteralPath (Join-Path $repo.PackageRoot "cleanup-called.txt") | Should Be $false
    }

    It "requires both approvals before recording" {
        $repo = New-SyntheticRecordingRepository (Join-Path $TestDrive "approvals")
        $unconfirmed = Invoke-Runner $repo @{ Tests = @("$agents::test_crud"); Mode = "record-and-playback"; Run = $true }
        $unapproved = Invoke-Runner $repo @{ Tests = @("$agents::test_crud"); Mode = "record-and-playback"; Run = $true; ConfirmSelection = $true }

        $unconfirmed.Error.Exception.Message | Should Match "selection was not confirmed"
        $unapproved.Error.Exception.Message | Should Match "ConfirmRecording"
    }

    It "blocks recording when a required variable is missing from .env" {
        $repo = New-SyntheticRecordingRepository (Join-Path $TestDrive "missing") -WithoutCustomVariable
        $result = Invoke-Runner $repo ($approved + @{ Tests = @("$agents::test_custom") })

        $result.Text | Should Match "Missing: OAUTH_CONNECTION_ID"
        $result.Error.Exception.Message | Should Match "Recording is blocked: set these environment variables .*OAUTH_CONNECTION_ID"
    }

    It "routes sample tests to the record-sample skill" {
        $repo = New-SyntheticRecordingRepository (Join-Path $TestDrive "samples")
        $result = Invoke-Runner $repo @{ Tests = @("tests/samples"); Mode = "playback-only" }

        $result.Error.Exception.Message | Should Match "azure-ai-projects-record-sample"
    }

    It "records with .env values, plays back with sanitized defaults only, and pushes" {
        $repo = New-SyntheticRecordingRepository (Join-Path $TestDrive "happy")
        $pushLog = Join-Path $repo.Root "push-log.txt"
        $env:SYNTHETIC_PUSH_LOG = $pushLog
        try {
            $result = Invoke-Runner $repo ($approved + @{ Tests = @("$agents::test_crud", "$agents::test_custom"); Push = $true; ConfirmPush = $true })
        } finally {
            Remove-Item Env:SYNTHETIC_PUSH_LOG
        }

        $result.Error | Should BeNullOrEmpty
        $result.Text | Should Match "test: $([regex]::Escape("$agents::test_crud")) \| record: passed \| playback: passed \| recording: changed \(M\)"
        $result.Text | Should Match "test: $([regex]::Escape("$agents::test_custom")) \| record: passed \| playback: passed \| recording: changed \(\?\?\)"
        $result.Text | Should Match "secret scan: 2 changed recording\(s\) scanned, 0 finding\(s\)"
        $result.Text | Should Match "pushed: sdk/ai/azure-ai-projects/tests/recordings/agents/assets.json Tag python/ai/azure-ai-projects_agents0 -> python/ai/azure-ai-projects_agents0-pushed"
        Get-AgentsTag $repo | Should Be "python/ai/azure-ai-projects_agents0-pushed"
        Test-Path -LiteralPath (Join-Path $repo.PackageRoot "cleanup-called.txt") | Should Be $true
        Get-Content -LiteralPath $pushLog -Raw | Should Be "Recording Tests"
        $result.Text | Should Not Match "real-model|real-oauth"
    }

    It "refuses to push when playback fails, and shows how to drop the recording" {
        $repo = New-SyntheticRecordingRepository (Join-Path $TestDrive "flaky")
        $result = Invoke-Runner $repo ($approved + @{ Tests = @("$agents::test_flaky"); Push = $true; ConfirmPush = $true })

        $result.Error.Exception.Message | Should Match "Not pushing: one or more selected tests didn't pass"
        $result.Text | Should Match "record: passed \| playback: failed \| recording: changed"
        $result.Text | Should Match "to drop the recording of $([regex]::Escape("$agents::test_flaky")): git -C .* clean -f --"
        Get-AgentsTag $repo | Should Be "python/ai/azure-ai-projects_agents0"
    }

    It "refuses to push a changed recording whose test was skipped in playback" {
        $repo = New-SyntheticRecordingRepository (Join-Path $TestDrive "skipped")
        $result = Invoke-Runner $repo ($approved + @{ Tests = @("$agents::test_skipped"); Push = $true; ConfirmPush = $true })

        $result.Error.Exception.Message | Should Match "Not pushing: one or more selected tests didn't pass"
        $result.Text | Should Match "record: passed \| playback: skipped \| recording: changed"
        Get-AgentsTag $repo | Should Be "python/ai/azure-ai-projects_agents0"
    }

    It "refuses to push when the secret scan reports findings" {
        $repo = New-SyntheticRecordingRepository (Join-Path $TestDrive "leaky")
        $result = Invoke-Runner $repo ($approved + @{ Tests = @("$agents::test_leaky"); Push = $true; ConfirmPush = $true })

        $result.Error.Exception.Message | Should Match "the secret scan reported findings"
        $result.Text | Should Match "secret scan finding: .*test_leaky\.json:\d+ jwt"
        $result.Text | Should Not Match ([regex]::Escape((Get-FakeJwt)))
        Get-AgentsTag $repo | Should Be "python/ai/azure-ai-projects_agents0"
    }

    It "refuses to push recordings that changed outside the selection" {
        $repo = New-SyntheticRecordingRepository (Join-Path $TestDrive "stale")
        Write-TestFile (Join-Path $repo.AgentsRecordings "test_agents_synthetic.pyTestAgentsSynthetictest_stale.json") '{"Entries": [], "Variables": {}}'
        $result = Invoke-Runner $repo ($approved + @{ Tests = @("$agents::test_crud"); Push = $true; ConfirmPush = $true })

        $result.Text | Should Match "recording changed outside the selection: .*test_stale\.json"
        $result.Error.Exception.Message | Should Match "recordings changed outside the selection"
    }

    It "fails when a push doesn't update the Tag" {
        $repo = New-SyntheticRecordingRepository (Join-Path $TestDrive "noop")
        $env:SYNTHETIC_PUSH_NOOP = "1"
        try {
            $result = Invoke-Runner $repo ($approved + @{ Tests = @("$agents::test_crud"); Push = $true; ConfirmPush = $true })
        } finally {
            Remove-Item Env:SYNTHETIC_PUSH_NOOP
        }

        $result.Error.Exception.Message | Should Match "didn't update its Tag"
    }

    It "verifies existing recordings in playback-only mode without recording" {
        $repo = New-SyntheticRecordingRepository (Join-Path $TestDrive "playback")
        $result = Invoke-Runner $repo @{ Tests = @("$agents::test_crud"); Mode = "playback-only"; Run = $true }

        $result.Error | Should BeNullOrEmpty
        $result.Text | Should Match "record: not run \| playback: passed \| recording: unchanged"
        Test-Path -LiteralPath (Join-Path $repo.PackageRoot "cleanup-called.txt") | Should Be $false
    }
}
