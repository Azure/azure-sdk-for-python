# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

. (Join-Path $PSScriptRoot "TestHelpers.ps1")
$paths = Get-RerecordTestPaths $PSScriptRoot

function Write-Recording {
    param([string]$Name, [object[]]$Entries)
    $path = Join-Path $TestDrive "$Name.json"
    Write-TestFile $path (@{ Entries = $Entries; Variables = @{} } | ConvertTo-Json -Depth 10)
    $path
}

Describe "FindRecordingSecrets.ps1" {
    BeforeAll {
        $script:jwt = Get-FakeJwt
        $script:signature = "q" + "4RmLk2Xb9VwZp7TnYc3sDf8GhJ5aE1uOiPlKjHgFdSa%3D"
    }

    It "reports nothing for sanitized recordings" {
        $path = Write-Recording "clean" @(
            @{
                RequestUri = "https://sanitized.blob.core.windows.net/c/b?sv=2024&sig=Sanitized"
                RequestHeaders = @{ Authorization = "Sanitized"; "api-key" = "sanitized-api-key" }
                RequestBody = @{ credentials = @{ type = "ApiKey"; key = "sanitized-api-key" } }
                ResponseBody = @{ id = "00000000-0000-0000-0000-000000000000"; password = "" }
            }
        )

        @(& $paths.SecretScanner -Path $path -PythonExecutable $paths.PythonExecutable).Count | Should Be 0
    }

    It "reports each rule with its line and never the value" {
        $path = Write-Recording "leaky" @(
            @{
                RequestUri = "https://account.blob.core.windows.net/c/b?sv=2024&sig=$signature"
                RequestHeaders = @{ Authorization = "Bearer $jwt" }
                RequestBody = @{ credentials = @{ type = "ApiKey"; key = "live-key-value-123" } }
                ResponseBody = @{ client_secret = "live-client-secret-456" }
            }
        )

        $findings = @(& $paths.SecretScanner -Path $path -PythonExecutable $paths.PythonExecutable)
        $rules = @($findings | ForEach-Object { $_.Rule } | Sort-Object -Unique) -join ","
        $rules | Should Be "credentials-key,jwt,sas-signature,secret-header,secret-property"
        @($findings | Where-Object { $_.Line -lt 1 }).Count | Should Be 0
        $text = $findings | ConvertTo-Json -Depth 5
        $text | Should Not Match ([regex]::Escape($jwt))
        $text | Should Not Match "live-key-value-123"
        $text | Should Not Match "live-client-secret-456"
        $text | Should Not Match ([regex]::Escape($signature))
    }

    It "finds secrets in JSON and server-sent event text bodies" {
        $json = '{"access_token": "live-access-token-789"}'
        $events = @'
event: done
data: {"refresh_token": "live-refresh-token-012"}

'@
        $path = Write-Recording "embedded" @(
            @{ ResponseBody = $json },
            @{ ResponseBody = $events }
        )

        $findings = @(& $paths.SecretScanner -Path $path -PythonExecutable $paths.PythonExecutable)
        (@($findings | ForEach-Object { $_.Name } | Sort-Object) -join ",") | Should Be "access_token,refresh_token"
        @($findings | Where-Object { $_.Line -lt 1 }).Count | Should Be 0
    }

    It "returns nothing when no files are given" {
        @(& $paths.SecretScanner -Path @() -PythonExecutable $paths.PythonExecutable).Count | Should Be 0
    }
}
