# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

. (Join-Path $PSScriptRoot "TestHelpers.ps1")
$paths = Get-RerecordTestPaths $PSScriptRoot

Describe "ResolveTestRecordings.ps1" {
    BeforeAll {
        $script:repo = New-SyntheticRecordingRepository (Join-Path $TestDrive "resolve")
        $script:resolution = & $paths.Resolver -PackageRoot $repo.PackageRoot -PythonExecutable $paths.PythonExecutable `
            -Tests "tests/agents", "tests/other"
        $script:byNode = @{}
        foreach ($node in $resolution.Nodes) {
            $byNode[$node.NodeId] = $node
        }
        $script:agents = "tests/agents/test_agents_synthetic.py::TestAgentsSynthetic"

        Write-TestFile (Join-Path $repo.PackageRoot "tests\query\test_query.py") @'
from test_base import TestBase, EnvVar, queryServicePreparer


class TestQuery(TestBase):
    @queryServicePreparer(EnvVar.foundry_project_endpoint, EnvVar.unused_connection_id)
    def test_query(self, **kwargs):
        self.create_client(**kwargs)
'@
        $script:query = & $paths.Resolver -PackageRoot $repo.PackageRoot -PythonExecutable $paths.PythonExecutable `
            -Tests "tests/query"
    }

    It "resolves the keys that a query preparer declares at the decorator" {
        $node = $query.Nodes | Where-Object { $_.NodeId -eq "tests/query/test_query.py::TestQuery::test_query" }
        ($node.Preparers -join ",") | Should Be "queryServicePreparer"
        ($node.RequiredNames -join ",") | Should Be "FOUNDRY_PROJECT_ENDPOINT"
        ($node.OptionalNames -join ",") | Should Be "UNUSED_CONNECTION_ID"
    }

    It "maps each test to the assets.json that the Test Proxy uses" {
        $byNode["$agents::test_crud"].AssetsJson | Should Be "sdk/ai/azure-ai-projects/tests/recordings/agents/assets.json"
        $byNode["tests/other/test_other.py::TestOther::test_other"].AssetsJson | Should Be "sdk/ai/azure-ai-projects/assets.json"
    }

    It "names recordings the way devtools_testutils does, including parameters" {
        $byNode["$agents::test_variant[one]"].RecordingPath |
            Should Be "python/sdk/ai/azure-ai-projects/tests/recordings/agents/test_agents_synthetic.pyTestAgentsSynthetictest_variant[one].json"
    }

    It "requires the preparer keys that a test reads, including through forwarded kwargs" {
        ($byNode["$agents::test_crud"].RequiredNames -join ",") | Should Be "FOUNDRY_MODEL_NAME,FOUNDRY_PROJECT_ENDPOINT"
        ($byNode["$agents::test_crud"].OptionalNames -join ",") | Should Be "UNUSED_CONNECTION_ID"
    }

    It "requires every key of another preparer that the harness doesn't default" {
        ($byNode["$agents::test_custom"].Preparers -join ",") | Should Be "customPreparer"
        ($byNode["$agents::test_custom"].RequiredNames -join ",") | Should Be "OAUTH_CONNECTION_ID"
        ($byNode["$agents::test_custom"].OptionalNames -join ",") | Should Be "FOUNDRY_PROJECT_ENDPOINT"
    }

    It "requires direct environment reads only for the test that makes them" {
        ($byNode["tests/other/test_other.py::TestOther::test_direct"].RequiredNames -join ",") | Should Be "DIRECT_REQUIRED"
        $byNode["tests/other/test_other.py::TestOther::test_other"].RequiredNames -contains "DIRECT_REQUIRED" | Should Be $false
        $byNode["tests/other/test_other.py::TestOther::test_other"].OptionalNames -contains "DIRECT_OPTIONAL" | Should Be $true
    }

    It "returns the servicePreparer keys that the package conftest accepts as options" {
        ($resolution.ServicePreparerKeys -join ",") | Should Be "foundry_model_name,foundry_project_endpoint,unused_connection_id"
    }

    It "applies a keyword filter" {
        $filtered = & $paths.Resolver -PackageRoot $repo.PackageRoot -PythonExecutable $paths.PythonExecutable `
            -Tests "tests/agents" -Keyword "variant"
        ($filtered.Nodes.NodeId -join ",") | Should Be "$agents::test_variant[one],$agents::test_variant[two]"
    }

    It "fails when the selection collects no tests" {
        $caught = $null
        try {
            & $paths.Resolver -PackageRoot $repo.PackageRoot -PythonExecutable $paths.PythonExecutable `
                -Tests "tests/agents" -Keyword "no_such_test"
        } catch { $caught = $_ }

        $caught.Exception.Message | Should Match "collected no tests"
    }
}
