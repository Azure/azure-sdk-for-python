# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
#Requires -Version 7.2

# Offline answers for the read-only lookups made by Resolve-SampleResourceGroupScope.
function Get-TestIdentityResourceGroupId {
    param([string] $Name = 'rg-azsdk-identities-westus3-102826_164519',
        [string] $SubscriptionId = '11111111-1111-1111-1111-111111111111')

    return '/subscriptions/{0}/resourceGroups/{1}' -f $SubscriptionId, $Name
}

function Get-TestScopeAzureResponse {
    param([string[]] $Arguments)

    $arguments = @($Arguments | Where-Object { $_ -notin @('--only-show-errors', '--output', 'json') })
    if ($arguments.Count -eq 2 -and $arguments[0] -eq 'account' -and $arguments[1] -eq 'show') {
        return @{ id = '11111111-1111-1111-1111-111111111111'; tenantId = '22222222-2222-2222-2222-222222222222'; state = 'Enabled'
            user = @{ type = 'servicePrincipal'; name = '33333333-3333-3333-3333-333333333333' } }
    }
    if ($arguments.Count -ge 2 -and $arguments[0] -eq 'rest' -and
        ($arguments -join ' ') -match '/subscriptions/(?<sub>[0-9a-fA-F-]{36})\?api-version=') {
        return @{ subscriptionId = $Matches['sub']; tenantId = '22222222-2222-2222-2222-222222222222'; state = 'Enabled' }
    }
    if ($arguments.Count -ge 2 -and $arguments[0] -eq 'group' -and $arguments[1] -eq 'show') {
        $name = $arguments[[array]::IndexOf($arguments, '--name') + 1]
        $subscription = $arguments[[array]::IndexOf($arguments, '--subscription') + 1]
        return @{ id = (Get-TestIdentityResourceGroupId -Name $name -SubscriptionId $subscription); name = $name }
    }
    return $null
}

function Get-TestScopeAzureJson {
    param([string[]] $Arguments)

    $response = Get-TestScopeAzureResponse -Arguments $Arguments
    if ($null -eq $response) { return $null }
    $global:LASTEXITCODE = 0
    return ($response | ConvertTo-Json -Depth 5 -Compress)
}
