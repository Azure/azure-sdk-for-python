# Release History

## 19.2.0b1 (2026-12-14)

### Features Added

  - Package API versions: Microsoft.NetApp: `2026-10-15-preview`.
  - Client `NetAppManagementClient` added operation group `active_directory_configs`
  - Client `NetAppManagementClient` added operation group `cluster_peers`
  - Client `NetAppManagementClient` added operation group `elastic_accounts`
  - Client `NetAppManagementClient` added operation group `elastic_backup_policies`
  - Client `NetAppManagementClient` added operation group `elastic_backup_vaults`
  - Client `NetAppManagementClient` added operation group `elastic_backups`
  - Client `NetAppManagementClient` added operation group `elastic_capacity_pools`
  - Client `NetAppManagementClient` added operation group `elastic_snapshot_policies`
  - Client `NetAppManagementClient` added operation group `elastic_snapshots`
  - Client `NetAppManagementClient` added operation group `elastic_volumes`
  - Client `NetAppManagementClient` added operation group `external_cache_connections`
  - Client `NetAppManagementClient` added operation group `external_caches`
  - Client `NetAppManagementClient` added operation group `external_clusters`
  - Client `NetAppManagementClient` added operation group `external_svms`
  - Client `NetAppManagementClient` added operation group `svm_peers`
  - Model `AccountProperties` added property `entra_id_config`
  - Model `AccountPropertiesPatch` added property `entra_id_config`
  - Enum `ApplicationType` added member `CUSTOM`
  - Model `CertificateAkvDetails` added property `user_assigned_identity`
  - Model `CredentialsAkvDetails` added property `user_assigned_identity`
  - Model `VolumePatchProperties` added property `async_directory_delete`
  - Model `VolumePatchProperties` added property `geo_namespace_properties`
  - Model `VolumeProperties` added property `async_directory_delete`
  - Model `VolumeProperties` added property `geo_namespace_properties`
  - Model `VolumeProperties` added property `language`
  - Model `VolumeProperties` added property `large_volume_type`
  - Model `VolumeProperties` added property `workload_application_type`
  - Added model `ActiveDirectoryConfig`
  - Added model `ActiveDirectoryConfigProperties`
  - Added model `ActiveDirectoryConfigUpdate`
  - Added model `ActiveDirectoryConfigUpdateProperties`
  - Added model `AsyncDirectoryDelete`
  - Added enum `AsyncDirectoryDeleteStatus`
  - Added model `ChangeZoneRequest`
  - Added enum `CheckElasticResourceAvailabilityReason`
  - Added model `CheckElasticResourceAvailabilityResponse`
  - Added enum `CheckElasticResourceAvailabilityStatus`
  - Added model `CheckElasticVolumeFilePathAvailabilityRequest`
  - Added model `ClusterPeer`
  - Added model `ClusterPeerProperties`
  - Added enum `ClusterPeerStatus`
  - Added enum `DayOfWeek`
  - Added model `ElasticAccount`
  - Added model `ElasticAccountProperties`
  - Added model `ElasticAccountUpdate`
  - Added model `ElasticAccountUpdateProperties`
  - Added model `ElasticBackup`
  - Added model `ElasticBackupPolicy`
  - Added model `ElasticBackupPolicyProperties`
  - Added enum `ElasticBackupPolicyState`
  - Added model `ElasticBackupPolicyUpdate`
  - Added model `ElasticBackupPolicyUpdateProperties`
  - Added model `ElasticBackupProperties`
  - Added enum `ElasticBackupType`
  - Added model `ElasticBackupVault`
  - Added model `ElasticBackupVaultProperties`
  - Added model `ElasticBackupVaultUpdate`
  - Added model `ElasticCapacityPool`
  - Added model `ElasticCapacityPoolProperties`
  - Added model `ElasticCapacityPoolUpdate`
  - Added model `ElasticCapacityPoolUpdateProperties`
  - Added model `ElasticEncryption`
  - Added model `ElasticEncryptionConfiguration`
  - Added model `ElasticEncryptionIdentity`
  - Added model `ElasticExportPolicy`
  - Added model `ElasticExportPolicyRule`
  - Added model `ElasticKeyVaultProperties`
  - Added enum `ElasticKeyVaultStatus`
  - Added model `ElasticMountTargetProperties`
  - Added enum `ElasticNfsv3Access`
  - Added enum `ElasticNfsv4Access`
  - Added enum `ElasticPoolEncryptionKeySource`
  - Added enum `ElasticProtocolType`
  - Added enum `ElasticResourceAvailabilityStatus`
  - Added enum `ElasticRootAccess`
  - Added enum `ElasticServiceLevel`
  - Added enum `ElasticSmbEncryption`
  - Added model `ElasticSmbPatchProperties`
  - Added model `ElasticSmbProperties`
  - Added model `ElasticSnapshot`
  - Added model `ElasticSnapshotPolicy`
  - Added model `ElasticSnapshotPolicyDailySchedule`
  - Added model `ElasticSnapshotPolicyHourlySchedule`
  - Added model `ElasticSnapshotPolicyMonthlySchedule`
  - Added model `ElasticSnapshotPolicyProperties`
  - Added model `ElasticSnapshotPolicyUpdate`
  - Added model `ElasticSnapshotPolicyUpdateProperties`
  - Added model `ElasticSnapshotPolicyWeeklySchedule`
  - Added model `ElasticSnapshotProperties`
  - Added enum `ElasticUnixAccessRule`
  - Added model `ElasticVolume`
  - Added model `ElasticVolumeBackupProperties`
  - Added model `ElasticVolumeDataProtectionPatchProperties`
  - Added model `ElasticVolumeDataProtectionProperties`
  - Added enum `ElasticVolumePolicyEnforcement`
  - Added model `ElasticVolumeProperties`
  - Added enum `ElasticVolumeRestorationState`
  - Added model `ElasticVolumeRevert`
  - Added model `ElasticVolumeSnapshotProperties`
  - Added model `ElasticVolumeUpdate`
  - Added model `ElasticVolumeUpdateProperties`
  - Added model `EntraIdAkvConfig`
  - Added model `EntraIdAkvConfigPatch`
  - Added model `EntraIdConfig`
  - Added model `EntraIdConfigPatch`
  - Added model `ExternalCache`
  - Added model `ExternalCacheConnection`
  - Added model `ExternalCacheConnectionProperties`
  - Added enum `ExternalCacheConnectionStatus`
  - Added model `ExternalCacheConnectionTagsUpdate`
  - Added model `ExternalCacheProperties`
  - Added enum `ExternalCacheState`
  - Added model `ExternalCluster`
  - Added model `ExternalClusterProperties`
  - Added model `ExternalClusterUpdate`
  - Added model `ExternalClusterUpdateProperties`
  - Added enum `ExternalConnectionSetupState`
  - Added model `ExternalResourceNetworkInterfaces`
  - Added model `ExternalSvm`
  - Added model `ExternalSvmProperties`
  - Added model `ExternalSvmTagsUpdate`
  - Added model `KeyVaultClusterPeerPassphrasePatchProperties`
  - Added model `KeyVaultClusterPeerPassphraseProperties`
  - Added enum `LargeVolumeType`
  - Added enum `OriginVolume`
  - Added enum `PolicyStatus`
  - Added model `SecretPassword`
  - Added model `SecretPasswordIdentity`
  - Added model `SecretPasswordKeyVaultProperties`
  - Added model `SetupInformation`
  - Added enum `SnapshotDirectoryVisibility`
  - Added enum `SnapshotUsage`
  - Added model `SvmPeer`
  - Added model `SvmPeerProperties`
  - Added enum `SvmPeerStatus`
  - Added enum `SvmPeerType`
  - Added model `VolumeNamespaceProperties`
  - Added model `VolumePatchNamespaceProperties`
  - Added enum `VolumeSize`
  - Added enum `WorkloadApplicationType`
  - Added operation group `ActiveDirectoryConfigsOperations`
  - Added operation group `ClusterPeersOperations`
  - Added operation group `ElasticAccountsOperations`
  - Added operation group `ElasticBackupPoliciesOperations`
  - Added operation group `ElasticBackupVaultsOperations`
  - Added operation group `ElasticBackupsOperations`
  - Added operation group `ElasticCapacityPoolsOperations`
  - Added operation group `ElasticSnapshotPoliciesOperations`
  - Added operation group `ElasticSnapshotsOperations`
  - Added operation group `ElasticVolumesOperations`
  - Added operation group `ExternalCacheConnectionsOperations`
  - Added operation group `ExternalCachesOperations`
  - Added operation group `ExternalClustersOperations`
  - Added operation group `ExternalSvmsOperations`
  - Added operation group `SvmPeersOperations`

## 19.1.0 (2026-12-08)

### Features Added

  - Upgraded to Microsoft.NetApp API version `2026-10-01`.

## 19.1.0b1 (2026-11-26)

### Features Added

  - Client `NetAppManagementClient` added operation group `active_directory_configs`
  - Client `NetAppManagementClient` added operation group `cluster_peers`
  - Client `NetAppManagementClient` added operation group `elastic_accounts`
  - Client `NetAppManagementClient` added operation group `elastic_backup_policies`
  - Client `NetAppManagementClient` added operation group `elastic_backup_vaults`
  - Client `NetAppManagementClient` added operation group `elastic_backups`
  - Client `NetAppManagementClient` added operation group `elastic_capacity_pools`
  - Client `NetAppManagementClient` added operation group `elastic_snapshot_policies`
  - Client `NetAppManagementClient` added operation group `elastic_snapshots`
  - Client `NetAppManagementClient` added operation group `elastic_volumes`
  - Client `NetAppManagementClient` added operation group `external_cache_connections`
  - Client `NetAppManagementClient` added operation group `external_caches`
  - Client `NetAppManagementClient` added operation group `external_clusters`
  - Client `NetAppManagementClient` added operation group `external_svms`
  - Client `NetAppManagementClient` added operation group `svm_peers`
  - Model `AccountProperties` added property `entra_id_config`
  - Model `AccountPropertiesPatch` added property `entra_id_config`
  - Enum `ApplicationType` added member `CUSTOM`
  - Model `CertificateAkvDetails` added property `user_assigned_identity`
  - Model `CredentialsAkvDetails` added property `user_assigned_identity`
  - Model `VolumePatchProperties` added property `async_directory_delete`
  - Model `VolumePatchProperties` added property `geo_namespace_properties`
  - Model `VolumeProperties` added property `async_directory_delete`
  - Model `VolumeProperties` added property `geo_namespace_properties`
  - Model `VolumeProperties` added property `language`
  - Model `VolumeProperties` added property `large_volume_type`
  - Model `VolumeProperties` added property `workload_application_type`
  - Added model `ActiveDirectoryConfig`
  - Added model `ActiveDirectoryConfigProperties`
  - Added model `ActiveDirectoryConfigUpdate`
  - Added model `ActiveDirectoryConfigUpdateProperties`
  - Added model `AsyncDirectoryDelete`
  - Added enum `AsyncDirectoryDeleteStatus`
  - Added model `ChangeZoneRequest`
  - Added enum `CheckElasticResourceAvailabilityReason`
  - Added model `CheckElasticResourceAvailabilityResponse`
  - Added enum `CheckElasticResourceAvailabilityStatus`
  - Added model `CheckElasticVolumeFilePathAvailabilityRequest`
  - Added model `ClusterPeer`
  - Added model `ClusterPeerProperties`
  - Added enum `ClusterPeerStatus`
  - Added enum `DayOfWeek`
  - Added model `ElasticAccount`
  - Added model `ElasticAccountProperties`
  - Added model `ElasticAccountUpdate`
  - Added model `ElasticAccountUpdateProperties`
  - Added model `ElasticBackup`
  - Added model `ElasticBackupPolicy`
  - Added model `ElasticBackupPolicyProperties`
  - Added enum `ElasticBackupPolicyState`
  - Added model `ElasticBackupPolicyUpdate`
  - Added model `ElasticBackupPolicyUpdateProperties`
  - Added model `ElasticBackupProperties`
  - Added enum `ElasticBackupType`
  - Added model `ElasticBackupVault`
  - Added model `ElasticBackupVaultProperties`
  - Added model `ElasticBackupVaultUpdate`
  - Added model `ElasticCapacityPool`
  - Added model `ElasticCapacityPoolProperties`
  - Added model `ElasticCapacityPoolUpdate`
  - Added model `ElasticCapacityPoolUpdateProperties`
  - Added model `ElasticEncryption`
  - Added model `ElasticEncryptionConfiguration`
  - Added model `ElasticEncryptionIdentity`
  - Added model `ElasticExportPolicy`
  - Added model `ElasticExportPolicyRule`
  - Added model `ElasticKeyVaultProperties`
  - Added enum `ElasticKeyVaultStatus`
  - Added model `ElasticMountTargetProperties`
  - Added enum `ElasticNfsv3Access`
  - Added enum `ElasticNfsv4Access`
  - Added enum `ElasticPoolEncryptionKeySource`
  - Added enum `ElasticProtocolType`
  - Added enum `ElasticResourceAvailabilityStatus`
  - Added enum `ElasticRootAccess`
  - Added enum `ElasticServiceLevel`
  - Added enum `ElasticSmbEncryption`
  - Added model `ElasticSmbPatchProperties`
  - Added model `ElasticSmbProperties`
  - Added model `ElasticSnapshot`
  - Added model `ElasticSnapshotPolicy`
  - Added model `ElasticSnapshotPolicyDailySchedule`
  - Added model `ElasticSnapshotPolicyHourlySchedule`
  - Added model `ElasticSnapshotPolicyMonthlySchedule`
  - Added model `ElasticSnapshotPolicyProperties`
  - Added model `ElasticSnapshotPolicyUpdate`
  - Added model `ElasticSnapshotPolicyUpdateProperties`
  - Added model `ElasticSnapshotPolicyWeeklySchedule`
  - Added model `ElasticSnapshotProperties`
  - Added enum `ElasticUnixAccessRule`
  - Added model `ElasticVolume`
  - Added model `ElasticVolumeBackupProperties`
  - Added model `ElasticVolumeDataProtectionPatchProperties`
  - Added model `ElasticVolumeDataProtectionProperties`
  - Added enum `ElasticVolumePolicyEnforcement`
  - Added model `ElasticVolumeProperties`
  - Added enum `ElasticVolumeRestorationState`
  - Added model `ElasticVolumeRevert`
  - Added model `ElasticVolumeSnapshotProperties`
  - Added model `ElasticVolumeUpdate`
  - Added model `ElasticVolumeUpdateProperties`
  - Added model `EntraIdAkvConfig`
  - Added model `EntraIdAkvConfigPatch`
  - Added model `EntraIdConfig`
  - Added model `EntraIdConfigPatch`
  - Added model `ExternalCache`
  - Added model `ExternalCacheConnection`
  - Added model `ExternalCacheConnectionProperties`
  - Added enum `ExternalCacheConnectionStatus`
  - Added model `ExternalCacheConnectionTagsUpdate`
  - Added model `ExternalCacheProperties`
  - Added enum `ExternalCacheState`
  - Added model `ExternalCluster`
  - Added model `ExternalClusterProperties`
  - Added model `ExternalClusterUpdate`
  - Added model `ExternalClusterUpdateProperties`
  - Added enum `ExternalConnectionSetupState`
  - Added model `ExternalResourceNetworkInterfaces`
  - Added model `ExternalSvm`
  - Added model `ExternalSvmProperties`
  - Added model `ExternalSvmTagsUpdate`
  - Added model `KeyVaultClusterPeerPassphrasePatchProperties`
  - Added model `KeyVaultClusterPeerPassphraseProperties`
  - Added enum `LargeVolumeType`
  - Added enum `OriginVolume`
  - Added enum `PolicyStatus`
  - Added model `SecretPassword`
  - Added model `SecretPasswordIdentity`
  - Added model `SecretPasswordKeyVaultProperties`
  - Added model `SetupInformation`
  - Added enum `SnapshotDirectoryVisibility`
  - Added enum `SnapshotUsage`
  - Added model `SvmPeer`
  - Added model `SvmPeerProperties`
  - Added enum `SvmPeerStatus`
  - Added enum `SvmPeerType`
  - Added model `VolumeNamespaceProperties`
  - Added model `VolumePatchNamespaceProperties`
  - Added enum `VolumeSize`
  - Added enum `WorkloadApplicationType`
  - Added operation group `ActiveDirectoryConfigsOperations`
  - Added operation group `ClusterPeersOperations`
  - Added operation group `ElasticAccountsOperations`
  - Added operation group `ElasticBackupPoliciesOperations`
  - Added operation group `ElasticBackupVaultsOperations`
  - Added operation group `ElasticBackupsOperations`
  - Added operation group `ElasticCapacityPoolsOperations`
  - Added operation group `ElasticSnapshotPoliciesOperations`
  - Added operation group `ElasticSnapshotsOperations`
  - Added operation group `ElasticVolumesOperations`
  - Added operation group `ExternalCacheConnectionsOperations`
  - Added operation group `ExternalCachesOperations`
  - Added operation group `ExternalClustersOperations`
  - Added operation group `ExternalSvmsOperations`
  - Added operation group `SvmPeersOperations`

## 19.0.0 (2026-11-16)

### Features Added

  - Model `SmbSettings` added property `smb_oplocks`
  - Model `VolumePatchProperties` added property `smb_oplocks`
  - Model `VolumeProperties` added property `ldap_server_type`
  - Model `VolumeProperties` added property `smb_oplocks`
  - Added enum `SmbOplocks`

### Breaking Changes

  - Deleted or renamed client operation group `NetAppManagementClient.subvolumes`
  - Model `VolumeProperties` deleted or renamed its instance variable `enable_subvolumes`
  - Deleted or renamed model `EnableSubvolumes`
  - Deleted or renamed model `SubvolumeInfo`
  - Deleted or renamed model `SubvolumeModel`
  - Deleted or renamed model `SubvolumeModelProperties`
  - Deleted or renamed model `SubvolumePatchParams`
  - Deleted or renamed model `SubvolumePatchRequest`
  - Deleted or renamed model `SubvolumeProperties`
  - Deleted or renamed model `SubvolumesOperations`

## 18.1.0b1 (2026-10-28)

### Features Added

  - Client `NetAppManagementClient` added operation group `active_directory_configs`
  - Client `NetAppManagementClient` added operation group `cluster_peers`
  - Client `NetAppManagementClient` added operation group `elastic_accounts`
  - Client `NetAppManagementClient` added operation group `elastic_backup_policies`
  - Client `NetAppManagementClient` added operation group `elastic_backup_vaults`
  - Client `NetAppManagementClient` added operation group `elastic_backups`
  - Client `NetAppManagementClient` added operation group `elastic_capacity_pools`
  - Client `NetAppManagementClient` added operation group `elastic_snapshot_policies`
  - Client `NetAppManagementClient` added operation group `elastic_snapshots`
  - Client `NetAppManagementClient` added operation group `elastic_volumes`
  - Client `NetAppManagementClient` added operation group `external_cache_connections`
  - Client `NetAppManagementClient` added operation group `external_caches`
  - Client `NetAppManagementClient` added operation group `external_clusters`
  - Client `NetAppManagementClient` added operation group `external_svms`
  - Client `NetAppManagementClient` added operation group `svm_peers`
  - Model `AccountProperties` added property `entra_id_config`
  - Model `AccountPropertiesPatch` added property `entra_id_config`
  - Model `CertificateAkvDetails` added property `user_assigned_identity`
  - Model `CredentialsAkvDetails` added property `user_assigned_identity`
  - Model `SmbSettings` added property `smb_oplocks`
  - Model `VolumePatchProperties` added property `async_directory_delete`
  - Model `VolumePatchProperties` added property `geo_namespace_properties`
  - Model `VolumePatchProperties` added property `smb_oplocks`
  - Model `VolumeProperties` added property `async_directory_delete`
  - Model `VolumeProperties` added property `geo_namespace_properties`
  - Model `VolumeProperties` added property `language`
  - Model `VolumeProperties` added property `large_volume_type`
  - Model `VolumeProperties` added property `ldap_server_type`
  - Model `VolumeProperties` added property `smb_oplocks`
  - Added model `ActiveDirectoryConfig`
  - Added model `ActiveDirectoryConfigProperties`
  - Added model `ActiveDirectoryConfigUpdate`
  - Added model `ActiveDirectoryConfigUpdateProperties`
  - Added model `AsyncDirectoryDelete`
  - Added enum `AsyncDirectoryDeleteStatus`
  - Added model `ChangeZoneRequest`
  - Added enum `CheckElasticResourceAvailabilityReason`
  - Added model `CheckElasticResourceAvailabilityResponse`
  - Added enum `CheckElasticResourceAvailabilityStatus`
  - Added model `CheckElasticVolumeFilePathAvailabilityRequest`
  - Added model `ClusterPeer`
  - Added model `ClusterPeerProperties`
  - Added enum `ClusterPeerStatus`
  - Added enum `DayOfWeek`
  - Added model `ElasticAccount`
  - Added model `ElasticAccountProperties`
  - Added model `ElasticAccountUpdate`
  - Added model `ElasticAccountUpdateProperties`
  - Added model `ElasticBackup`
  - Added model `ElasticBackupPolicy`
  - Added model `ElasticBackupPolicyProperties`
  - Added enum `ElasticBackupPolicyState`
  - Added model `ElasticBackupPolicyUpdate`
  - Added model `ElasticBackupPolicyUpdateProperties`
  - Added model `ElasticBackupProperties`
  - Added enum `ElasticBackupType`
  - Added model `ElasticBackupVault`
  - Added model `ElasticBackupVaultProperties`
  - Added model `ElasticBackupVaultUpdate`
  - Added model `ElasticCapacityPool`
  - Added model `ElasticCapacityPoolProperties`
  - Added model `ElasticCapacityPoolUpdate`
  - Added model `ElasticCapacityPoolUpdateProperties`
  - Added model `ElasticEncryption`
  - Added model `ElasticEncryptionConfiguration`
  - Added model `ElasticEncryptionIdentity`
  - Added model `ElasticExportPolicy`
  - Added model `ElasticExportPolicyRule`
  - Added model `ElasticKeyVaultProperties`
  - Added enum `ElasticKeyVaultStatus`
  - Added model `ElasticMountTargetProperties`
  - Added enum `ElasticNfsv3Access`
  - Added enum `ElasticNfsv4Access`
  - Added enum `ElasticPoolEncryptionKeySource`
  - Added enum `ElasticProtocolType`
  - Added enum `ElasticResourceAvailabilityStatus`
  - Added enum `ElasticRootAccess`
  - Added enum `ElasticServiceLevel`
  - Added enum `ElasticSmbEncryption`
  - Added model `ElasticSmbPatchProperties`
  - Added model `ElasticSmbProperties`
  - Added model `ElasticSnapshot`
  - Added model `ElasticSnapshotPolicy`
  - Added model `ElasticSnapshotPolicyDailySchedule`
  - Added model `ElasticSnapshotPolicyHourlySchedule`
  - Added model `ElasticSnapshotPolicyMonthlySchedule`
  - Added model `ElasticSnapshotPolicyProperties`
  - Added model `ElasticSnapshotPolicyUpdate`
  - Added model `ElasticSnapshotPolicyUpdateProperties`
  - Added model `ElasticSnapshotPolicyWeeklySchedule`
  - Added model `ElasticSnapshotProperties`
  - Added enum `ElasticUnixAccessRule`
  - Added model `ElasticVolume`
  - Added model `ElasticVolumeBackupProperties`
  - Added model `ElasticVolumeDataProtectionPatchProperties`
  - Added model `ElasticVolumeDataProtectionProperties`
  - Added enum `ElasticVolumePolicyEnforcement`
  - Added model `ElasticVolumeProperties`
  - Added enum `ElasticVolumeRestorationState`
  - Added model `ElasticVolumeRevert`
  - Added model `ElasticVolumeSnapshotProperties`
  - Added model `ElasticVolumeUpdate`
  - Added model `ElasticVolumeUpdateProperties`
  - Added model `EntraIdAkvConfig`
  - Added model `EntraIdAkvConfigPatch`
  - Added model `EntraIdConfig`
  - Added model `EntraIdConfigPatch`
  - Added model `ExternalCache`
  - Added model `ExternalCacheConnection`
  - Added model `ExternalCacheConnectionProperties`
  - Added enum `ExternalCacheConnectionStatus`
  - Added model `ExternalCacheConnectionTagsUpdate`
  - Added model `ExternalCacheProperties`
  - Added enum `ExternalCacheState`
  - Added model `ExternalCluster`
  - Added model `ExternalClusterProperties`
  - Added model `ExternalClusterUpdate`
  - Added model `ExternalClusterUpdateProperties`
  - Added enum `ExternalConnectionSetupState`
  - Added model `ExternalResourceNetworkInterfaces`
  - Added model `ExternalSvm`
  - Added model `ExternalSvmProperties`
  - Added model `ExternalSvmTagsUpdate`
  - Added model `KeyVaultClusterPeerPassphrasePatchProperties`
  - Added model `KeyVaultClusterPeerPassphraseProperties`
  - Added enum `LargeVolumeType`
  - Added enum `OriginVolume`
  - Added enum `PolicyStatus`
  - Added model `SecretPassword`
  - Added model `SecretPasswordIdentity`
  - Added model `SecretPasswordKeyVaultProperties`
  - Added model `SetupInformation`
  - Added enum `SmbOplocks`
  - Added enum `SnapshotDirectoryVisibility`
  - Added enum `SnapshotUsage`
  - Added model `SvmPeer`
  - Added model `SvmPeerProperties`
  - Added enum `SvmPeerStatus`
  - Added enum `SvmPeerType`
  - Added model `VolumeNamespaceProperties`
  - Added model `VolumePatchNamespaceProperties`
  - Added enum `VolumeSize`
  - Added operation group `ActiveDirectoryConfigsOperations`
  - Added operation group `ClusterPeersOperations`
  - Added operation group `ElasticAccountsOperations`
  - Added operation group `ElasticBackupPoliciesOperations`
  - Added operation group `ElasticBackupVaultsOperations`
  - Added operation group `ElasticBackupsOperations`
  - Added operation group `ElasticCapacityPoolsOperations`
  - Added operation group `ElasticSnapshotPoliciesOperations`
  - Added operation group `ElasticSnapshotsOperations`
  - Added operation group `ElasticVolumesOperations`
  - Added operation group `ExternalCacheConnectionsOperations`
  - Added operation group `ExternalCachesOperations`
  - Added operation group `ExternalClustersOperations`
  - Added operation group `ExternalSvmsOperations`
  - Added operation group `SvmPeersOperations`

## 18.0.0 (2026-10-21)

### Features Added

  - Model `AccountProperties` added property `ldap_configuration`
  - Enum `NetAppProvisioningState` added member `CANCELED`
  - Added model `AccountEncryptionPatch`
  - Added model `AccountPropertiesPatch`
  - Added model `ActiveDirectoryPatch`
  - Added enum `BindAuthenticationLevel`
  - Added model `BindPasswordAkvConfig`
  - Added model `BindPasswordAkvConfigPatch`
  - Added model `EncryptionIdentityPatch`
  - Added model `KeyVaultPropertiesPatch`
  - Added model `LdapConfiguration`
  - Added model `LdapConfigurationPatch`
  - Added enum `SecureLdapType`
  - Operation group `AccountsOperations` added method `begin_refresh_ldap_bind_password`

### Breaking Changes

  - Model `NetAppAccountPatch` deleted or renamed its instance variable `id`
  - Model `NetAppAccountPatch` deleted or renamed its instance variable `location`
  - Model `NetAppAccountPatch` deleted or renamed its instance variable `name`
  - Model `NetAppAccountPatch` deleted or renamed its instance variable `type`

## 18.0.0b3 (2026-08-26)

### Features Added

  - Model `LdapConfiguration` added property `secure_ldap_type`
  - Model `LdapConfigurationPatch` added property `secure_ldap_type`
  - Added enum `SecureLdapType`

### Breaking Changes

  - Model `LdapConfiguration` deleted or renamed its instance variable `ldap_over_tls`
  - Model `LdapConfigurationPatch` deleted or renamed its instance variable `ldap_over_tls`

## 18.0.0b2 (2026-07-27)

### Features Added

  - Model `LdapConfiguration` added property `dns_servers`
  - Model `LdapConfiguration` added property `group_dn`
  - Model `LdapConfiguration` added property `ldap_port`
  - Model `LdapConfiguration` added property `net_group_dn`
  - Model `LdapConfiguration` added property `user_dn`
  - Model `LdapConfigurationPatch` added property `dns_servers`
  - Model `LdapConfigurationPatch` added property `group_dn`
  - Model `LdapConfigurationPatch` added property `ldap_port`
  - Model `LdapConfigurationPatch` added property `net_group_dn`
  - Model `LdapConfigurationPatch` added property `user_dn`

## 17.1.0 (2026-07-22)

### Features Added

  - Model `VolumeProperties` added property `breakthrough_mode`
  - Added enum `BreakthroughMode`

## 18.0.0b1 (2026-06-29)

### Features Added

  - Client `NetAppManagementClient` added operation group `elastic_accounts`
  - Client `NetAppManagementClient` added operation group `elastic_capacity_pools`
  - Client `NetAppManagementClient` added operation group `elastic_volumes`
  - Client `NetAppManagementClient` added operation group `elastic_snapshots`
  - Client `NetAppManagementClient` added operation group `elastic_snapshot_policies`
  - Client `NetAppManagementClient` added operation group `elastic_backup_vaults`
  - Client `NetAppManagementClient` added operation group `elastic_backup_policies`
  - Client `NetAppManagementClient` added operation group `elastic_backups`
  - Client `NetAppManagementClient` added operation group `active_directory_configs`
  - Model `AccountProperties` added property `entra_id_config`
  - Model `AccountProperties` added property `ldap_configuration`
  - Model `CertificateAkvDetails` added property `user_assigned_identity`
  - Model `CredentialsAkvDetails` added property `user_assigned_identity`
  - Model `VolumeProperties` added property `ldap_server_type`
  - Model `VolumeProperties` added property `large_volume_type`
  - Model `VolumeProperties` added property `language`
  - Model `VolumeProperties` added property `breakthrough_mode`
  - Added model `AccountPropertiesPatch`
  - Added model `ActiveDirectoryConfig`
  - Added model `ActiveDirectoryConfigProperties`
  - Added model `ActiveDirectoryConfigUpdate`
  - Added model `ActiveDirectoryConfigUpdateProperties`
  - Added enum `BindAuthenticationLevel`
  - Added model `BindPasswordAkvConfig`
  - Added model `BindPasswordAkvConfigPatch`
  - Added enum `BreakthroughMode`
  - Added model `ChangeZoneRequest`
  - Added enum `CheckElasticResourceAvailabilityReason`
  - Added model `CheckElasticResourceAvailabilityResponse`
  - Added enum `CheckElasticResourceAvailabilityStatus`
  - Added model `CheckElasticVolumeFilePathAvailabilityRequest`
  - Added enum `DayOfWeek`
  - Added model `ElasticAccount`
  - Added model `ElasticAccountProperties`
  - Added model `ElasticAccountUpdate`
  - Added model `ElasticAccountUpdateProperties`
  - Added model `ElasticBackup`
  - Added model `ElasticBackupPolicy`
  - Added model `ElasticBackupPolicyProperties`
  - Added enum `ElasticBackupPolicyState`
  - Added model `ElasticBackupPolicyUpdate`
  - Added model `ElasticBackupPolicyUpdateProperties`
  - Added model `ElasticBackupProperties`
  - Added enum `ElasticBackupType`
  - Added model `ElasticBackupVault`
  - Added model `ElasticBackupVaultProperties`
  - Added model `ElasticBackupVaultUpdate`
  - Added model `ElasticCapacityPool`
  - Added model `ElasticCapacityPoolProperties`
  - Added model `ElasticCapacityPoolUpdate`
  - Added model `ElasticCapacityPoolUpdateProperties`
  - Added model `ElasticEncryption`
  - Added model `ElasticEncryptionConfiguration`
  - Added model `ElasticEncryptionIdentity`
  - Added model `ElasticExportPolicy`
  - Added model `ElasticExportPolicyRule`
  - Added model `ElasticKeyVaultProperties`
  - Added enum `ElasticKeyVaultStatus`
  - Added model `ElasticMountTargetProperties`
  - Added enum `ElasticNfsv3Access`
  - Added enum `ElasticNfsv4Access`
  - Added enum `ElasticPoolEncryptionKeySource`
  - Added enum `ElasticProtocolType`
  - Added enum `ElasticResourceAvailabilityStatus`
  - Added enum `ElasticRootAccess`
  - Added enum `ElasticServiceLevel`
  - Added enum `ElasticSmbEncryption`
  - Added model `ElasticSmbPatchProperties`
  - Added model `ElasticSmbProperties`
  - Added model `ElasticSnapshot`
  - Added model `ElasticSnapshotPolicy`
  - Added model `ElasticSnapshotPolicyDailySchedule`
  - Added model `ElasticSnapshotPolicyHourlySchedule`
  - Added model `ElasticSnapshotPolicyMonthlySchedule`
  - Added model `ElasticSnapshotPolicyProperties`
  - Added model `ElasticSnapshotPolicyUpdate`
  - Added model `ElasticSnapshotPolicyUpdateProperties`
  - Added model `ElasticSnapshotPolicyWeeklySchedule`
  - Added model `ElasticSnapshotProperties`
  - Added enum `ElasticUnixAccessRule`
  - Added model `ElasticVolume`
  - Added model `ElasticVolumeBackupProperties`
  - Added model `ElasticVolumeDataProtectionPatchProperties`
  - Added model `ElasticVolumeDataProtectionProperties`
  - Added enum `ElasticVolumePolicyEnforcement`
  - Added model `ElasticVolumeProperties`
  - Added enum `ElasticVolumeRestorationState`
  - Added model `ElasticVolumeRevert`
  - Added model `ElasticVolumeSnapshotProperties`
  - Added model `ElasticVolumeUpdate`
  - Added model `ElasticVolumeUpdateProperties`
  - Added model `EntraIdAkvConfig`
  - Added model `EntraIdAkvConfigPatch`
  - Added model `EntraIdConfig`
  - Added model `EntraIdConfigPatch`
  - Added enum `LargeVolumeType`
  - Added model `LdapConfiguration`
  - Added model `LdapConfigurationPatch`
  - Added enum `PolicyStatus`
  - Added model `SecretPassword`
  - Added model `SecretPasswordIdentity`
  - Added model `SecretPasswordKeyVaultProperties`
  - Added enum `SnapshotDirectoryVisibility`
  - Added enum `SnapshotUsage`
  - Added enum `VolumeSize`
  - Model `AccountsOperations` added method `begin_refresh_ldap_bind_password`
  - Added model `ActiveDirectoryConfigsOperations`
  - Added model `ElasticAccountsOperations`
  - Added model `ElasticBackupPoliciesOperations`
  - Added model `ElasticBackupVaultsOperations`
  - Added model `ElasticBackupsOperations`
  - Added model `ElasticCapacityPoolsOperations`
  - Added model `ElasticSnapshotPoliciesOperations`
  - Added model `ElasticSnapshotsOperations`
  - Added model `ElasticVolumesOperations`

### Breaking Changes

  - Model `NetAppAccountPatch` deleted or renamed its instance variable `location`
  - Model `NetAppAccountPatch` deleted or renamed its instance variable `id`
  - Model `NetAppAccountPatch` deleted or renamed its instance variable `name`
  - Model `NetAppAccountPatch` deleted or renamed its instance variable `type`

## 17.0.0 (2026-06-10)

### Features Added

  - Model `CacheProperties` added property `file_access_logs`
  - Added enum `CacheFileAccessLogs`

### Breaking Changes

  - Method `CachesOperations.begin_pool_change` changed return type from `AsyncLROPoller[None]` to `AsyncLROPoller[Cache]`
  - Method `CachesOperations.begin_reset_smb_password` changed return type from `AsyncLROPoller[None]` to `AsyncLROPoller[Cache]`
  - Method `CachesOperations.begin_pool_change` changed return type from `LROPoller[None]` to `LROPoller[Cache]`
  - Method `CachesOperations.begin_reset_smb_password` changed return type from `LROPoller[None]` to `LROPoller[Cache]`

## 16.0.0 (2026-04-20)

### Features Added

  - Client `NetAppManagementClient` added operation group `buckets`
  - Client `NetAppManagementClient` added operation group `caches`
  - Model `ReplicationObject` added property `external_replication_setup_status`
  - Model `ReplicationObject` added property `external_replication_setup_info`
  - Model `ReplicationObject` added property `mirror_state`
  - Model `ReplicationObject` added property `relationship_status`
  - Added model `AzureKeyVaultDetails`
  - Added model `Bucket`
  - Added model `BucketCredentialsExpiry`
  - Added model `BucketGenerateCredentials`
  - Added model `BucketPatch`
  - Added enum `BucketPatchPermissions`
  - Added model `BucketPatchProperties`
  - Added enum `BucketPermissions`
  - Added model `BucketProperties`
  - Added model `BucketServerPatchProperties`
  - Added model `BucketServerProperties`
  - Added model `Cache`
  - Added enum `CacheLifeCycleState`
  - Added model `CacheMountTargetProperties`
  - Added model `CacheProperties`
  - Added model `CachePropertiesExportPolicy`
  - Added enum `CacheProvisioningState`
  - Added model `CacheUpdate`
  - Added model `CacheUpdateProperties`
  - Added model `CertificateAkvDetails`
  - Added enum `CifsChangeNotifyState`
  - Added model `CifsUser`
  - Added model `ClusterPeerCommandResponseProperties`
  - Added model `CredentialsAkvDetails`
  - Added enum `CredentialsStatus`
  - Added enum `EnableWriteBackState`
  - Added enum `EncryptionState`
  - Added enum `ExternalReplicationSetupStatus`
  - Added model `FileSystemUser`
  - Added enum `GlobalFileLockingState`
  - Added enum `KerberosState`
  - Added enum `LdapServerType`
  - Added enum `LdapState`
  - Added model `NfsUser`
  - Added enum `OnCertificateConflictAction`
  - Added model `OriginClusterInformation`
  - Added model `PeeringPassphrases`
  - Added enum `ProtocolTypes`
  - Added enum `SmbEncryptionState`
  - Added model `SmbSettings`
  - Added model `SvmPeerCommandResponseProperties`
  - Added enum `VolumeLanguage`
  - Added operation group `BucketsOperations`
  - Added operation group `CachesOperations`

### Breaking Changes

  - Model `ClusterPeerCommandResponse` deleted or renamed its instance variable `peer_accept_command`
  - Model `SvmPeerCommandResponse` deleted or renamed its instance variable `svm_peering_command`

## 15.1.0b1 (2026-03-16)

### Features Added

  - Client `NetAppManagementClient` added operation group `buckets`
  - Client `NetAppManagementClient` added operation group `caches`
  - Client `NetAppManagementClient` added operation group `elastic_accounts`
  - Client `NetAppManagementClient` added operation group `elastic_capacity_pools`
  - Client `NetAppManagementClient` added operation group `elastic_volumes`
  - Client `NetAppManagementClient` added operation group `elastic_snapshots`
  - Client `NetAppManagementClient` added operation group `elastic_snapshot_policies`
  - Client `NetAppManagementClient` added operation group `elastic_backup_vaults`
  - Client `NetAppManagementClient` added operation group `elastic_backup_policies`
  - Client `NetAppManagementClient` added operation group `elastic_backups`
  - Client `NetAppManagementClient` added operation group `active_directory_configs`
  - Model `AccountProperties` added property `entra_id_config`
  - Model `AccountProperties` added property `ldap_configuration`
  - Model `ReplicationObject` added property `external_replication_setup_status`
  - Model `ReplicationObject` added property `external_replication_setup_info`
  - Model `ReplicationObject` added property `mirror_state`
  - Model `ReplicationObject` added property `relationship_status`
  - Model `VolumeProperties` added property `ldap_server_type`
  - Model `VolumeProperties` added property `large_volume_type`
  - Model `VolumeProperties` added property `language`
  - Model `VolumeProperties` added property `breakthrough_mode`
  - Added model `AccountPropertiesPatch`
  - Added model `ActiveDirectoryConfig`
  - Added model `ActiveDirectoryConfigProperties`
  - Added model `ActiveDirectoryConfigUpdate`
  - Added model `ActiveDirectoryConfigUpdateProperties`
  - Added model `AzureKeyVaultDetails`
  - Added enum `BreakthroughMode`
  - Added model `Bucket`
  - Added model `BucketCredentialsExpiry`
  - Added model `BucketGenerateCredentials`
  - Added model `BucketPatch`
  - Added enum `BucketPatchPermissions`
  - Added model `BucketPatchProperties`
  - Added enum `BucketPermissions`
  - Added model `BucketProperties`
  - Added model `BucketServerPatchProperties`
  - Added model `BucketServerProperties`
  - Added model `Cache`
  - Added enum `CacheLifeCycleState`
  - Added model `CacheMountTargetProperties`
  - Added model `CacheProperties`
  - Added model `CachePropertiesExportPolicy`
  - Added enum `CacheProvisioningState`
  - Added model `CacheUpdate`
  - Added model `CacheUpdateProperties`
  - Added model `CertificateAkvDetails`
  - Added model `ChangeZoneRequest`
  - Added enum `CheckElasticResourceAvailabilityReason`
  - Added model `CheckElasticResourceAvailabilityResponse`
  - Added enum `CheckElasticResourceAvailabilityStatus`
  - Added model `CheckElasticVolumeFilePathAvailabilityRequest`
  - Added enum `CifsChangeNotifyState`
  - Added model `CifsUser`
  - Added model `CredentialsAkvDetails`
  - Added enum `CredentialsStatus`
  - Added enum `DayOfWeek`
  - Added model `ElasticAccount`
  - Added model `ElasticAccountProperties`
  - Added model `ElasticAccountUpdate`
  - Added model `ElasticAccountUpdateProperties`
  - Added model `ElasticBackup`
  - Added model `ElasticBackupPolicy`
  - Added model `ElasticBackupPolicyProperties`
  - Added enum `ElasticBackupPolicyState`
  - Added model `ElasticBackupPolicyUpdate`
  - Added model `ElasticBackupPolicyUpdateProperties`
  - Added model `ElasticBackupProperties`
  - Added enum `ElasticBackupType`
  - Added model `ElasticBackupVault`
  - Added model `ElasticBackupVaultProperties`
  - Added model `ElasticBackupVaultUpdate`
  - Added model `ElasticCapacityPool`
  - Added model `ElasticCapacityPoolProperties`
  - Added model `ElasticCapacityPoolUpdate`
  - Added model `ElasticCapacityPoolUpdateProperties`
  - Added model `ElasticEncryption`
  - Added model `ElasticEncryptionConfiguration`
  - Added model `ElasticEncryptionIdentity`
  - Added model `ElasticExportPolicy`
  - Added model `ElasticExportPolicyRule`
  - Added model `ElasticKeyVaultProperties`
  - Added enum `ElasticKeyVaultStatus`
  - Added model `ElasticMountTargetProperties`
  - Added enum `ElasticNfsv3Access`
  - Added enum `ElasticNfsv4Access`
  - Added enum `ElasticPoolEncryptionKeySource`
  - Added enum `ElasticProtocolType`
  - Added enum `ElasticResourceAvailabilityStatus`
  - Added enum `ElasticRootAccess`
  - Added enum `ElasticServiceLevel`
  - Added enum `ElasticSmbEncryption`
  - Added model `ElasticSmbPatchProperties`
  - Added model `ElasticSmbProperties`
  - Added model `ElasticSnapshot`
  - Added model `ElasticSnapshotPolicy`
  - Added model `ElasticSnapshotPolicyDailySchedule`
  - Added model `ElasticSnapshotPolicyHourlySchedule`
  - Added model `ElasticSnapshotPolicyMonthlySchedule`
  - Added model `ElasticSnapshotPolicyProperties`
  - Added model `ElasticSnapshotPolicyUpdate`
  - Added model `ElasticSnapshotPolicyUpdateProperties`
  - Added model `ElasticSnapshotPolicyWeeklySchedule`
  - Added model `ElasticSnapshotProperties`
  - Added enum `ElasticUnixAccessRule`
  - Added model `ElasticVolume`
  - Added model `ElasticVolumeBackupProperties`
  - Added model `ElasticVolumeDataProtectionPatchProperties`
  - Added model `ElasticVolumeDataProtectionProperties`
  - Added enum `ElasticVolumePolicyEnforcement`
  - Added model `ElasticVolumeProperties`
  - Added enum `ElasticVolumeRestorationState`
  - Added model `ElasticVolumeRevert`
  - Added model `ElasticVolumeSnapshotProperties`
  - Added model `ElasticVolumeUpdate`
  - Added model `ElasticVolumeUpdateProperties`
  - Added enum `EnableWriteBackState`
  - Added enum `EncryptionState`
  - Added model `EntraIdAkvConfig`
  - Added model `EntraIdAkvConfigPatch`
  - Added model `EntraIdConfig`
  - Added model `EntraIdConfigPatch`
  - Added enum `ExternalReplicationSetupStatus`
  - Added model `FileSystemUser`
  - Added enum `GlobalFileLockingState`
  - Added enum `KerberosState`
  - Added enum `LargeVolumeType`
  - Added model `LdapConfiguration`
  - Added model `LdapConfigurationPatch`
  - Added enum `LdapServerType`
  - Added enum `LdapState`
  - Added model `NfsUser`
  - Added enum `OnCertificateConflictAction`
  - Added model `OriginClusterInformation`
  - Added model `PeeringPassphrases`
  - Added enum `PolicyStatus`
  - Added enum `ProtocolTypes`
  - Added model `SecretPassword`
  - Added model `SecretPasswordIdentity`
  - Added model `SecretPasswordKeyVaultProperties`
  - Added enum `SmbEncryptionState`
  - Added model `SmbSettings`
  - Added enum `SnapshotDirectoryVisibility`
  - Added enum `SnapshotUsage`
  - Added enum `VolumeLanguage`
  - Added enum `VolumeSize`
  - Added operation group `ActiveDirectoryConfigsOperations`
  - Added operation group `BucketsOperations`
  - Added operation group `CachesOperations`
  - Added operation group `ElasticAccountsOperations`
  - Added operation group `ElasticBackupPoliciesOperations`
  - Added operation group `ElasticBackupVaultsOperations`
  - Added operation group `ElasticBackupsOperations`
  - Added operation group `ElasticCapacityPoolsOperations`
  - Added operation group `ElasticSnapshotPoliciesOperations`
  - Added operation group `ElasticSnapshotsOperations`
  - Added operation group `ElasticVolumesOperations`

## 15.0.0 (2026-02-27)

### Features Added

  - Client `NetAppManagementClient` added operation group `ransomware_reports`
  - Model `VolumePatchPropertiesDataProtection` added property `ransomware_protection`
  - Model `VolumePropertiesDataProtection` added property `ransomware_protection`
  - Added enum `ActualRansomwareProtectionState`
  - Added enum `DesiredRansomwareProtectionState`
  - Added model `ListQuotaReportResponse`
  - Added model `ListQuotaReportResult`
  - Added model `QuotaReport`
  - Added model `QuotaReportFilterRequest`
  - Added enum `QuotaType`
  - Added model `RansomwareProtectionPatchSettings`
  - Added model `RansomwareProtectionSettings`
  - Added model `RansomwareReport`
  - Added model `RansomwareReportProperties`
  - Added enum `RansomwareReportSeverity`
  - Added enum `RansomwareReportState`
  - Added enum `RansomwareSuspectResolution`
  - Added model `RansomwareSuspects`
  - Added model `RansomwareSuspectsClearRequest`
  - Added model `SuspectFile`
  - Operation group `VolumesOperations` added method `begin_list_quota_report`
  - Added operation group `RansomwareReportsOperations`

### Breaking Changes

  - Deleted or renamed model `Type`

## 14.1.0b1 (2025-12-02)

### Features Added

  - Client `NetAppManagementClient` added operation group `ransomware_reports`
  - Client `NetAppManagementClient` added operation group `buckets`
  - Client `NetAppManagementClient` added operation group `caches`
  - Client `NetAppManagementClient` added operation group `elastic_accounts`
  - Client `NetAppManagementClient` added operation group `elastic_capacity_pools`
  - Client `NetAppManagementClient` added operation group `elastic_volumes`
  - Client `NetAppManagementClient` added operation group `elastic_snapshots`
  - Client `NetAppManagementClient` added operation group `elastic_snapshot_policies`
  - Client `NetAppManagementClient` added operation group `elastic_backup_vaults`
  - Client `NetAppManagementClient` added operation group `elastic_backup_policies`
  - Client `NetAppManagementClient` added operation group `elastic_backups`
  - Client `NetAppManagementClient` added operation group `active_directory_configs`
  - Model `AccountProperties` added property `ldap_configuration`
  - Model `ReplicationObject` added property `external_replication_setup_status`
  - Model `ReplicationObject` added property `external_replication_setup_info`
  - Model `ReplicationObject` added property `mirror_state`
  - Model `ReplicationObject` added property `relationship_status`
  - Model `VolumePatchPropertiesDataProtection` added property `ransomware_protection`
  - Model `VolumeProperties` added property `ldap_server_type`
  - Model `VolumeProperties` added property `large_volume_type`
  - Model `VolumeProperties` added property `language`
  - Model `VolumeProperties` added property `breakthrough_mode`
  - Model `VolumePropertiesDataProtection` added property `ransomware_protection`
  - Added model `ActiveDirectoryConfig`
  - Added model `ActiveDirectoryConfigProperties`
  - Added model `ActiveDirectoryConfigUpdate`
  - Added model `ActiveDirectoryConfigUpdateProperties`
  - Added enum `ActualRansomwareProtectionState`
  - Added enum `BreakthroughMode`
  - Added model `Bucket`
  - Added model `BucketCredentialsExpiry`
  - Added model `BucketGenerateCredentials`
  - Added model `BucketPatch`
  - Added enum `BucketPatchPermissions`
  - Added model `BucketPatchProperties`
  - Added enum `BucketPermissions`
  - Added model `BucketProperties`
  - Added model `BucketServerPatchProperties`
  - Added model `BucketServerProperties`
  - Added model `Cache`
  - Added enum `CacheLifeCycleState`
  - Added model `CacheMountTargetProperties`
  - Added model `CacheProperties`
  - Added model `CachePropertiesExportPolicy`
  - Added enum `CacheProvisioningState`
  - Added model `CacheUpdate`
  - Added model `CacheUpdateProperties`
  - Added model `ChangeZoneRequest`
  - Added enum `CheckElasticResourceAvailabilityReason`
  - Added model `CheckElasticResourceAvailabilityResponse`
  - Added enum `CheckElasticResourceAvailabilityStatus`
  - Added model `CheckElasticVolumeFilePathAvailabilityRequest`
  - Added enum `CifsChangeNotifyState`
  - Added model `CifsUser`
  - Added enum `CredentialsStatus`
  - Added enum `DayOfWeek`
  - Added enum `DesiredRansomwareProtectionState`
  - Added model `ElasticAccount`
  - Added model `ElasticAccountProperties`
  - Added model `ElasticAccountUpdate`
  - Added model `ElasticAccountUpdateProperties`
  - Added model `ElasticBackup`
  - Added model `ElasticBackupPolicy`
  - Added model `ElasticBackupPolicyProperties`
  - Added enum `ElasticBackupPolicyState`
  - Added model `ElasticBackupPolicyUpdate`
  - Added model `ElasticBackupPolicyUpdateProperties`
  - Added model `ElasticBackupProperties`
  - Added enum `ElasticBackupType`
  - Added model `ElasticBackupVault`
  - Added model `ElasticBackupVaultProperties`
  - Added model `ElasticBackupVaultUpdate`
  - Added model `ElasticCapacityPool`
  - Added model `ElasticCapacityPoolProperties`
  - Added model `ElasticCapacityPoolUpdate`
  - Added model `ElasticCapacityPoolUpdateProperties`
  - Added model `ElasticEncryption`
  - Added model `ElasticEncryptionConfiguration`
  - Added model `ElasticEncryptionIdentity`
  - Added model `ElasticExportPolicy`
  - Added model `ElasticExportPolicyRule`
  - Added model `ElasticKeyVaultProperties`
  - Added enum `ElasticKeyVaultStatus`
  - Added model `ElasticMountTargetProperties`
  - Added enum `ElasticNfsv3Access`
  - Added enum `ElasticNfsv4Access`
  - Added enum `ElasticPoolEncryptionKeySource`
  - Added enum `ElasticProtocolType`
  - Added enum `ElasticResourceAvailabilityStatus`
  - Added enum `ElasticRootAccess`
  - Added enum `ElasticServiceLevel`
  - Added enum `ElasticSmbEncryption`
  - Added model `ElasticSmbPatchProperties`
  - Added model `ElasticSmbProperties`
  - Added model `ElasticSnapshot`
  - Added model `ElasticSnapshotPolicy`
  - Added model `ElasticSnapshotPolicyDailySchedule`
  - Added model `ElasticSnapshotPolicyHourlySchedule`
  - Added model `ElasticSnapshotPolicyMonthlySchedule`
  - Added model `ElasticSnapshotPolicyProperties`
  - Added model `ElasticSnapshotPolicyUpdate`
  - Added model `ElasticSnapshotPolicyUpdateProperties`
  - Added model `ElasticSnapshotPolicyWeeklySchedule`
  - Added model `ElasticSnapshotProperties`
  - Added enum `ElasticUnixAccessRule`
  - Added model `ElasticVolume`
  - Added model `ElasticVolumeBackupProperties`
  - Added model `ElasticVolumeDataProtectionPatchProperties`
  - Added model `ElasticVolumeDataProtectionProperties`
  - Added enum `ElasticVolumePolicyEnforcement`
  - Added model `ElasticVolumeProperties`
  - Added enum `ElasticVolumeRestorationState`
  - Added model `ElasticVolumeRevert`
  - Added model `ElasticVolumeSnapshotProperties`
  - Added model `ElasticVolumeUpdate`
  - Added model `ElasticVolumeUpdateProperties`
  - Added enum `EnableWriteBackState`
  - Added enum `EncryptionState`
  - Added enum `ExternalReplicationSetupStatus`
  - Added model `FileSystemUser`
  - Added enum `GlobalFileLockingState`
  - Added enum `KerberosState`
  - Added enum `LargeVolumeType`
  - Added model `LdapConfiguration`
  - Added enum `LdapServerType`
  - Added enum `LdapState`
  - Added model `ListQuotaReportResponse`
  - Added model `NfsUser`
  - Added model `OriginClusterInformation`
  - Added model `PeeringPassphrases`
  - Added enum `PolicyStatus`
  - Added enum `ProtocolTypes`
  - Added model `QuotaReport`
  - Added model `RansomwareProtectionPatchSettings`
  - Added model `RansomwareProtectionSettings`
  - Added model `RansomwareReport`
  - Added model `RansomwareReportProperties`
  - Added enum `RansomwareReportSeverity`
  - Added enum `RansomwareReportState`
  - Added enum `RansomwareSuspectResolution`
  - Added model `RansomwareSuspects`
  - Added model `RansomwareSuspectsClearRequest`
  - Added model `SecretPassword`
  - Added model `SecretPasswordIdentity`
  - Added model `SecretPasswordKeyVaultProperties`
  - Added enum `SmbEncryptionState`
  - Added model `SmbSettings`
  - Added enum `SnapshotDirectoryVisibility`
  - Added enum `SnapshotUsage`
  - Added model `SuspectFile`
  - Added enum `VolumeLanguage`
  - Added enum `VolumeSize`
  - Operation group `VolumesOperations` added method `begin_list_quota_report`
  - Added operation group `ActiveDirectoryConfigsOperations`
  - Added operation group `BucketsOperations`
  - Added operation group `CachesOperations`
  - Added operation group `ElasticAccountsOperations`
  - Added operation group `ElasticBackupPoliciesOperations`
  - Added operation group `ElasticBackupVaultsOperations`
  - Added operation group `ElasticBackupsOperations`
  - Added operation group `ElasticCapacityPoolsOperations`
  - Added operation group `ElasticSnapshotPoliciesOperations`
  - Added operation group `ElasticSnapshotsOperations`
  - Added operation group `ElasticVolumesOperations`
  - Added operation group `RansomwareReportsOperations`

## 14.0.1 (2025-11-17)

### Bugs Fixed

  - Certain models that were not available in last release version `14.0.0` was removed.
  - Model `AccountProperties` deleted or renamed its instance variable `ldap_configuration`
  - Model `ReplicationObject` deleted or renamed its instance variable `external_replication_setup_status`
  - Model `ReplicationObject` deleted or renamed its instance variable `external_replication_setup_info`
  - Model `ReplicationObject` deleted or renamed its instance variable `mirror_state`
  - Model `ReplicationObject` deleted or renamed its instance variable `relationship_status`
  - Model `VolumeProperties` deleted or renamed its instance variable `ldap_server_type`
  - Model `VolumeProperties` deleted or renamed its instance variable `language`
  - Deleted or renamed model `ExternalReplicationSetupStatus`
  - Deleted or renamed model `LdapConfiguration`
  - Deleted or renamed model `LdapServerType`
  - Deleted or renamed model `ListQuotaReportResponse`
  - Deleted or renamed model `QuotaReport`
  - Deleted or renamed model `VolumeLanguage`
  - Deleted or renamed method `VolumesOperations.begin_list_quota_report`

## 14.0.0 (2025-11-10)

### Features Added

  - Model `NetAppManagementClient` added parameter `cloud_setting` in method `__init__`
  - Client `NetAppManagementClient` added method `send_request`
  - Client `NetAppManagementClient` added operation group `net_app_resource_quota_limits_account`
  - Model `BackupPolicyPatch` added property `properties`
  - Model `CapacityPool` added property `properties`
  - Model `CapacityPoolPatch` added property `properties`
  - Enum `CheckNameResourceTypes` added member `MICROSOFT_NET_APP_NET_APP_ACCOUNTS_BACKUP_VAULTS_BACKUPS`
  - Enum `CheckNameResourceTypes` added member `MICROSOFT_NET_APP_NET_APP_ACCOUNTS_CAPACITY_POOLS_VOLUMES_BACKUPS`
  - Enum `CheckQuotaNameResourceTypes` added member `MICROSOFT_NET_APP_NET_APP_ACCOUNTS_BACKUP_VAULTS_BACKUPS`
  - Enum `CheckQuotaNameResourceTypes` added member `MICROSOFT_NET_APP_NET_APP_ACCOUNTS_CAPACITY_POOLS_VOLUMES_BACKUPS`
  - Model `NetAppAccount` added property `properties`
  - Model `NetAppAccountPatch` added property `properties`
  - Model `RegionInfoResource` added property `properties`
  - Model `Replication` added property `mirror_state`
  - Model `Replication` added property `replication_creation_time`
  - Model `Replication` added property `replication_deletion_time`
  - Model `ReplicationObject` added property `external_replication_setup_status`
  - Model `ReplicationObject` added property `external_replication_setup_info`
  - Model `ReplicationObject` added property `mirror_state`
  - Model `ReplicationObject` added property `relationship_status`
  - Enum `ReplicationSchedule` added member `ENUM_10_MINUTELY`
  - Model `SnapshotPolicyPatch` added property `properties`
  - Model `SnapshotPolicyVolumeList` added property `next_link`
  - Model `SubvolumeInfo` added property `properties`
  - Model `UsageResult` added property `properties`
  - Model `VolumeGroupDetails` added property `properties`
  - Model `VolumeGroupDetails` added property `system_data`
  - Model `VolumeGroupVolumeProperties` added property `properties`
  - Model `VolumeQuotaRule` added property `properties`
  - Model `VolumeQuotaRulePatch` added property `properties`
  - Added model `AccountProperties`
  - Added model `BackupPatchProperties`
  - Added enum `Exclude`
  - Added enum `ExternalReplicationSetupStatus`
  - Added model `GetKeyVaultStatusResponseProperties`
  - Added model `LdapConfiguration`
  - Added enum `LdapServerType`
  - Added model `ListQuotaReportResponse`
  - Added model `ListReplicationsRequest`
  - Added enum `NetAppProvisioningState`
  - Added model `PoolPatchProperties`
  - Added model `PoolProperties`
  - Added model `QuotaItem`
  - Added model `QuotaItemProperties`
  - Added model `QuotaReport`
  - Added enum `ReplicationMirrorState`
  - Added model `SnapshotPatch`
  - Added model `SubvolumePatchParams`
  - Added model `SubvolumeProperties`
  - Added model `UsageProperties`
  - Added enum `VolumeBackupRelationshipStatus`
  - Added model `VolumeGroupListProperties`
  - Added enum `VolumeLanguage`
  - Added model `VolumeQuotaRulesProperties`
  - Added enum `VolumeReplicationRelationshipStatus`
  - Added enum `VolumeRestoreRelationshipStatus`
  - Added operation group `NetAppResourceQuotaLimitsAccountOperations`
  - Operation group `VolumesOperations` added method `begin_list_quota_report`

### Breaking Changes

  - This version introduces new hybrid models which have dual dictionary and model nature. And please follow https://aka.ms/azsdk/python/migrate/hybrid-models for migration.
  - For the method breakings, please refer to https://aka.ms/azsdk/python/migrate/operations for migration.
  - Model `BackupPatch` instance variable `label` has been moved under property `properties`
  - Model `BackupPolicyPatch` instance variables `backup_policy_id`, `provisioning_state`, `daily_backups_to_keep`, `weekly_backups_to_keep`, `monthly_backups_to_keep`, `volumes_assigned`, `enabled`, and `volume_backups` have been moved under property `properties`
  - Model `CapacityPool` instance variables `pool_id`, `size`, `service_level`, `provisioning_state`, `total_throughput_mibps`, `utilized_throughput_mibps`, `custom_throughput_mibps`, `qos_type`, `cool_access`, and `encryption_type` have been moved under property `properties`
  - Model `CapacityPoolPatch` instance variables `size`, `qos_type`, `cool_access`, and `custom_throughput_mibps` have been moved under property `properties`
  - Model `GetKeyVaultStatusResponse` instance variables `key_vault_uri`, `key_name`, `key_vault_resource_id`, and `key_vault_private_endpoints` have been moved under property `properties`
  - Model `NetAppAccount` instance variables `provisioning_state`, `active_directories`, `encryption`, `disable_showmount`, `nfs_v4_id_domain`, and `multi_ad_status` have been moved under property `properties`
  - Model `NetAppAccountPatch` instance variables `provisioning_state`, `active_directories`, `encryption`, `disable_showmount`, `nfs_v4_id_domain`, and `multi_ad_status` have been moved under property `properties`
  - Model `RegionInfoResource` instance variables `storage_to_network_proximity` and `availability_zone_mappings` have been moved under property `properties`
  - Model `SnapshotPolicyPatch` instance variables `hourly_schedule`, `daily_schedule`, `weekly_schedule`, `monthly_schedule`, `enabled`, and `provisioning_state` have been moved under property `properties`
  - Model `SubvolumeInfo` instance variables `path`, `size`, `parent_path`, and `provisioning_state` have been moved under property `properties`
  - Model `SubvolumePatchRequest` instance variables `size` and `path` have been moved under property `properties`
  - Model `UsageResult` instance variables `current_value`, `limit`, and `unit` have been moved under property `properties`
  - Model `VolumeGroupDetails` instance variables `provisioning_state`, `group_meta_data`, and `volumes` have been moved under property `properties`
  - Model `VolumeGroupVolumeProperties` instance variables `file_system_id`, `creation_token`, `service_level`, `usage_threshold`, `export_policy`, `protocol_types`, `provisioning_state`, `snapshot_id`, `delete_base_snapshot`, `backup_id`, `baremetal_tenant_id`, `subnet_id`, `network_features`, `effective_network_features`, `network_sibling_set_id`, `storage_to_network_proximity`, `mount_targets`, `volume_type`, `data_protection`, `accept_grow_capacity_pool_for_short_term_clone_split`, `is_restoring`, `snapshot_directory_visible`, `kerberos_enabled`, `security_style`, `smb_encryption`, `smb_access_based_enumeration`, `smb_non_browsable`, `smb_continuously_available`, `throughput_mibps`, `actual_throughput_mibps`, `encryption_key_source`, `key_vault_private_endpoint_resource_id`, `ldap_enabled`, `cool_access`, `coolness_period`, `cool_access_retrieval_policy`, `cool_access_tiering_policy`, `unix_permissions`, `clone_progress`, `file_access_logs`, `avs_data_store`, `data_store_resource_id`, `is_default_quota_enabled`, `default_user_quota_in_ki_bs`, `default_group_quota_in_ki_bs`, `maximum_number_of_files`, `volume_group_name`, `capacity_pool_resource_id`, `proximity_placement_group`, `t2_network`, `volume_spec_name`, `encrypted`, `placement_rules`, `enable_subvolumes`, `provisioned_availability_zone`, `is_large_volume`, `originating_resource_id`, and `inherited_size_in_bytes` have been moved under property `properties`
  - Model `VolumeQuotaRule` instance variables `provisioning_state`, `quota_size_in_ki_bs`, `quota_type`, and `quota_target` have been moved under property `properties`
  - Model `VolumeQuotaRulePatch` instance variables `provisioning_state`, `quota_size_in_ki_bs`, `quota_type`, and `quota_target` have been moved under property `properties`
  - Deleted or renamed model `BackupPoliciesList`
  - Deleted or renamed model `BackupVaultsList`
  - Deleted or renamed model `BackupsList`
  - Deleted or renamed model `CapacityPoolList`
  - Deleted or renamed model `CloudErrorBody`
  - Deleted or renamed model `ListReplications`
  - Deleted or renamed model `MountTarget`
  - Deleted or renamed model `NetAppAccountList`
  - Deleted or renamed model `ProvisioningState`
  - Deleted or renamed model `RegionInfosList`
  - Deleted or renamed model `RelationshipStatus`
  - Deleted or renamed model `ResourceIdentity`
  - Deleted or renamed model `SnapshotPoliciesList`
  - Deleted or renamed model `SnapshotPolicyDetails`
  - Deleted or renamed model `SnapshotsList`
  - Deleted or renamed model `SubscriptionQuotaItem`
  - Deleted or renamed model `SubscriptionQuotaItemList`
  - Deleted or renamed model `SubvolumesList`
  - Deleted or renamed model `VolumeGroupList`
  - Deleted or renamed model `VolumeList`
  - Deleted or renamed model `VolumeQuotaRulesList`
  - Method `NetAppResourceOperations.begin_update_network_sibling_set` parameters `network_sibling_set_id`, `subnet_id`, `network_sibling_set_state_id` and `network_features` have been moved under `positional_or_keyword` parameter `body`
  - Method `NetAppResourceOperations.check_file_path_availability` parameters `name`, `subnet_id`, and `availability_zone` have been moved under `positional_or_keyword` parameter `body`
  - Method `NetAppResourceOperations.check_name_availability` parameters `name`, `type`, and `resource_group` have been moved under `positional_or_keyword` parameter `body`
  - Method `NetAppResourceOperations.check_quota_availability` parameters `name`, `type`, and `resource_group` have been moved under `positional_or_keyword` parameter `body`
  - Method `NetAppResourceOperations.query_network_sibling_set` parameters `network_sibling_set_id` and `subnet_id` have been moved under `positional_or_keyword` parameter `body`
  - Method `VolumesOperations.begin_delete` changed its parameter `force_delete` from `positional_or_keyword` to `keyword_only`

## 14.0.0b4 (2025-10-24)

### Features Added

  - Client `NetAppManagementClient` added method `send_request`
  - Model `BackupPolicyPatch` added property `properties`
  - Model `CapacityPool` added property `properties`
  - Model `CapacityPoolPatch` added property `properties`
  - Model `NetAppAccount` added property `properties`
  - Model `NetAppAccountPatch` added property `properties`
  - Enum `NetAppProvisioningState` added member `CREATING`
  - Enum `NetAppProvisioningState` added member `PATCHING`
  - Model `RegionInfoResource` added property `properties`
  - Enum `ReplicationSchedule` added member `ENUM_10_MINUTELY`
  - Model `SnapshotPolicyPatch` added property `properties`
  - Model `SnapshotPolicyVolumeList` added property `next_link`
  - Model `SubvolumeInfo` added property `properties`
  - Model `UsageResult` added property `properties`
  - Model `VolumeGroupDetails` added property `properties`
  - Model `VolumeGroupDetails` added property `system_data`
  - Model `VolumeGroupVolumeProperties` added property `properties`
  - Model `VolumeQuotaRule` added property `properties`
  - Model `VolumeQuotaRulePatch` added property `properties`
  - Added model `AccountProperties`
  - Added model `BackupPatchProperties`
  - Added model `GetKeyVaultStatusResponseProperties`
  - Added model `PoolPatchProperties`
  - Added model `PoolProperties`
  - Added model `SnapshotPatch`
  - Added model `SubvolumePatchParams`
  - Added model `SubvolumeProperties`
  - Added model `UsageProperties`
  - Added enum `VolumeBackupRelationshipStatus`
  - Added model `VolumeGroupListProperties`
  - Added model `VolumeQuotaRulesProperties`
  - Added enum `VolumeReplicationRelationshipStatus`
  - Added enum `VolumeRestoreRelationshipStatus`

### Breaking Changes

  - This version introduces new hybrid models which have dual dictionary and model nature. And please follow https://aka.ms/azsdk/python/migrate/hybrid-models for migration.
  - Model `BackupPatch` instance variable `label` has been moved under property `properties`
  - Model `BackupPolicyPatch` instance variables `backup_policy_id`, `provisioning_state`, `daily_backups_to_keep`, `weekly_backups_to_keep`, `monthly_backups_to_keep`, `volumes_assigned`, `enabled`, and `volume_backups` have been moved under property `properties`
  - Model `CapacityPool` instance variables `pool_id`, `size`, `service_level`, `provisioning_state`, `total_throughput_mibps`, `utilized_throughput_mibps`, `custom_throughput_mibps`, `qos_type`, `cool_access`, and `encryption_type` have been moved under property `properties`
  - Model `CapacityPoolPatch` instance variables `size`, `qos_type`, `cool_access`, and `custom_throughput_mibps` have been moved under property `properties`
  - Model `GetKeyVaultStatusResponse` instance variables `key_vault_uri`, `key_name`, `key_vault_resource_id`, and `key_vault_private_endpoints` have been moved under property `properties`
  - Model `NetAppAccount` instance variables `provisioning_state`, `active_directories`, `encryption`, `disable_showmount`, `nfs_v4_id_domain`, `multi_ad_status`, and `ldap_configuration` have been moved under property `properties`
  - Model `NetAppAccountPatch` instance variables `provisioning_state`, `active_directories`, `encryption`, `disable_showmount`, `nfs_v4_id_domain`, `multi_ad_status`, and `ldap_configuration` have been moved under property `properties`
  - Deleted or renamed enum value `NetAppProvisioningState.CANCELED`
  - Deleted or renamed enum value `NetAppProvisioningState.PROVISIONING`
  - Deleted or renamed enum value `NetAppProvisioningState.UPDATING`
  - Model `RegionInfoResource` instance variables `storage_to_network_proximity` and `availability_zone_mappings` have been moved under property `properties`
  - Model `SnapshotPolicyPatch` instance variables `hourly_schedule`, `daily_schedule`, `weekly_schedule`, `monthly_schedule`, `enabled`, and `provisioning_state` have been moved under property `properties`
  - Model `SubvolumeInfo` instance variables `path`, `size`, `parent_path`, and `provisioning_state` have been moved under property `properties`
  - Model `SubvolumePatchRequest` instance variables `size` and `path` have been moved under property `properties`
  - Model `UsageResult` instance variables `current_value`, `limit`, and `unit` have been moved under property `properties`
  - Model `VolumeGroupDetails` instance variables `provisioning_state`, `group_meta_data`, and `volumes` have been moved under property `properties`
  - Model `VolumeGroupVolumeProperties` instance variables `file_system_id`, `creation_token`, `service_level`, `usage_threshold`, `export_policy`, `protocol_types`, `provisioning_state`, `snapshot_id`, `delete_base_snapshot`, `backup_id`, `baremetal_tenant_id`, `subnet_id`, `network_features`, `effective_network_features`, `network_sibling_set_id`, `storage_to_network_proximity`, `mount_targets`, `volume_type`, `data_protection`, `accept_grow_capacity_pool_for_short_term_clone_split`, `is_restoring`, `snapshot_directory_visible`, `kerberos_enabled`, `security_style`, `smb_encryption`, `smb_access_based_enumeration`, `smb_non_browsable`, `smb_continuously_available`, `throughput_mibps`, `actual_throughput_mibps`, `encryption_key_source`, `key_vault_private_endpoint_resource_id`, `ldap_enabled`, `ldap_server_type`, `cool_access`, `coolness_period`, `cool_access_retrieval_policy`, `cool_access_tiering_policy`, `unix_permissions`, `clone_progress`, `file_access_logs`, `avs_data_store`, `data_store_resource_id`, `is_default_quota_enabled`, `default_user_quota_in_ki_bs`, `default_group_quota_in_ki_bs`, `maximum_number_of_files`, `volume_group_name`, `capacity_pool_resource_id`, `proximity_placement_group`, `t2_network`, `volume_spec_name`, `encrypted`, `placement_rules`, `enable_subvolumes`, `provisioned_availability_zone`, `is_large_volume`, `originating_resource_id`, `inherited_size_in_bytes`, and `language` have been moved under property `properties`
  - Model `VolumeQuotaRule` instance variables `provisioning_state`, `quota_size_in_ki_bs`, `quota_type`, and `quota_target` have been moved under property `properties`
  - Model `VolumeQuotaRulePatch` instance variables `provisioning_state`, `quota_size_in_ki_bs`, `quota_type`, and `quota_target` have been moved under property `properties`
  - Deleted or renamed model `BackupPoliciesList`
  - Deleted or renamed model `BackupVaultsList`
  - Deleted or renamed model `BackupsList`
  - Deleted or renamed model `BucketList`
  - Deleted or renamed model `CapacityPoolList`
  - Deleted or renamed model `CloudErrorBody`
  - Deleted or renamed model `ListReplications`
  - Deleted or renamed model `MountTarget`
  - Deleted or renamed model `NetAppAccountList`
  - Deleted or renamed model `QuotaItemList`
  - Deleted or renamed model `RegionInfosList`
  - Deleted or renamed model `RelationshipStatus`
  - Deleted or renamed model `ResourceIdentity`
  - Deleted or renamed model `SnapshotPoliciesList`
  - Deleted or renamed model `SnapshotPolicyDetails`
  - Deleted or renamed model `SnapshotsList`
  - Deleted or renamed model `SubvolumesList`
  - Deleted or renamed model `VolumeGroupList`
  - Deleted or renamed model `VolumeList`
  - Deleted or renamed model `VolumeQuotaRulesList`
  - Method `NetAppResourceOperations.begin_update_network_sibling_set` parameters `network_sibling_set_id`, `subnet_id`, and `network_features` have been moved under `positional_or_keyword` parameter `body`
  - Method `NetAppResourceOperations.check_file_path_availability` parameters `name`, `subnet_id`, and `availability_zone` have been moved under `positional_or_keyword` parameter `body`
  - Method `NetAppResourceOperations.check_name_availability` parameters `name`, `type`, and `resource_group` have been moved under `positional_or_keyword` parameter `body`
  - Method `NetAppResourceOperations.check_quota_availability` parameters `name`, `type`, and `resource_group` have been moved under `positional_or_keyword` parameter `body`
  - Method `NetAppResourceOperations.query_network_sibling_set` parameters `network_sibling_set_id` and `subnet_id` have been moved under `positional_or_keyword` parameter `body`
  - Parameter `force_delete` of method `VolumesOperations.begin_delete` is now required

## 14.0.0b3 (2025-10-09)

### Bugs Fixed

- Exclude `generated_samples` and `generated_tests` from wheel

## 14.0.0b2 (2025-09-26)

### Features Added

  - Model `NetAppManagementClient` added parameter `cloud_setting` in method `__init__`
  - Model `Bucket` added property `permissions`
  - Model `BucketPatch` added property `permissions`
  - Model `ReplicationObject` added property `mirror_state`
  - Model `ReplicationObject` added property `relationship_status`
  - Added enum `BucketPatchPermissions`
  - Added enum `BucketPermissions`
  - Added enum `NetAppProvisioningState`

### Breaking Changes

  - Model `ListQuotaReportResponse` deleted or renamed its instance variable `next_link`
  - Deleted or renamed enum value `RelationshipStatus.FAILED`
  - Deleted or renamed enum value `RelationshipStatus.UNKNOWN`
  - Deleted or renamed model `NetappProvisioningState`
  - Deleted or renamed model `ProvisioningState`
  - Parameter `body` of method `BucketsOperations.begin_update` is now required

## 13.7.0 (2025-08-18)

### Features Added

  - Model `CapacityPool` added property `custom_throughput_mibps`
  - Model `CapacityPoolPatch` added property `custom_throughput_mibps`
  - Enum `ServiceLevel` added member `FLEXIBLE`
  - Model `Volume` added property `accept_grow_capacity_pool_for_short_term_clone_split`
  - Model `Volume` added property `inherited_size_in_bytes`
  - Model `VolumeGroupVolumeProperties` added property `accept_grow_capacity_pool_for_short_term_clone_split`
  - Model `VolumeGroupVolumeProperties` added property `inherited_size_in_bytes`
  - Added enum `AcceptGrowCapacityPoolForShortTermCloneSplit`
  - Model `VolumesOperations` added method `begin_split_clone_from_parent`

## 13.6.0 (2025-07-21)

### Features Added

  - Model `SubscriptionQuotaItemList` added property `next_link`

## 14.0.0b1 (2025-05-20)

### Features Added

  - Client `NetAppManagementClient` added operation group `net_app_resource_quota_limits_account`
  - Client `NetAppManagementClient` added operation group `buckets`
  - Model `CapacityPool` added property `custom_throughput_mibps`
  - Model `CapacityPoolPatch` added property `custom_throughput_mibps`
  - Model `NetAppAccount` added property `ldap_configuration`
  - Model `NetAppAccountPatch` added property `ldap_configuration`
  - Model `ReplicationObject` added property `external_replication_setup_status`
  - Model `ReplicationObject` added property `external_replication_setup_info`
  - Enum `ServiceLevel` added member `FLEXIBLE`
  - Model `Volume` added property `accept_grow_capacity_pool_for_short_term_clone_split`
  - Model `Volume` added property `ldap_server_type`
  - Model `Volume` added property `inherited_size_in_bytes`
  - Model `Volume` added property `language`
  - Model `VolumeGroupVolumeProperties` added property `accept_grow_capacity_pool_for_short_term_clone_split`
  - Model `VolumeGroupVolumeProperties` added property `ldap_server_type`
  - Model `VolumeGroupVolumeProperties` added property `inherited_size_in_bytes`
  - Model `VolumeGroupVolumeProperties` added property `language`
  - Added enum `AcceptGrowCapacityPoolForShortTermCloneSplit`
  - Added model `Bucket`
  - Added model `BucketCredentialsExpiry`
  - Added model `BucketGenerateCredentials`
  - Added model `BucketList`
  - Added model `BucketPatch`
  - Added model `BucketServerPatchProperties`
  - Added model `BucketServerProperties`
  - Added model `CifsUser`
  - Added enum `CredentialsStatus`
  - Added enum `ExternalReplicationSetupStatus`
  - Added model `FileSystemUser`
  - Added model `LdapConfiguration`
  - Added enum `LdapServerType`
  - Added model `ListQuotaReportResponse`
  - Added enum `NetappProvisioningState`
  - Added model `NfsUser`
  - Added model `QuotaItem`
  - Added model `QuotaItemList`
  - Added model `QuotaReport`
  - Added enum `VolumeLanguage`
  - Model `VolumesOperations` added method `begin_list_quota_report`
  - Model `VolumesOperations` added method `begin_split_clone_from_parent`
  - Added operation group `BucketsOperations`
  - Added operation group `NetAppResourceQuotaLimitsAccountOperations`

### Breaking Changes

  - Deleted or renamed model `SubscriptionQuotaItem`
  - Deleted or renamed model `SubscriptionQuotaItemList`

## 13.5.0 (2025-04-21)

### Features Added

  - Client `NetAppManagementClient` added operation group `net_app_resource_usages`
  - Model `Backup` added property `snapshot_creation_date`
  - Model `Backup` added property `completion_date`
  - Model `Backup` added property `is_large_volume`
  - Model `EncryptionIdentity` added property `federated_client_id`
  - Model `NetAppAccount` added property `nfs_v4_id_domain`
  - Model `NetAppAccount` added property `multi_ad_status`
  - Model `NetAppAccountPatch` added property `nfs_v4_id_domain`
  - Model `NetAppAccountPatch` added property `multi_ad_status`
  - Model `OperationListResult` added property `next_link`
  - Model `ReplicationObject` added property `destination_replications`
  - Added model `DestinationReplication`
  - Added enum `MultiAdStatus`
  - Added enum `ReplicationType`
  - Added model `UsageName`
  - Added model `UsageResult`
  - Added model `UsagesListResult`
  - Added model `NetAppResourceUsagesOperations`

## 13.4.0 (2025-02-26)

### Features Added

  - Model `Volume` added property `cool_access_tiering_policy`
  - Model `VolumeGroupVolumeProperties` added property `cool_access_tiering_policy`
  - Model `VolumePatch` added property `cool_access_tiering_policy`
  - Added model `ChangeKeyVault`
  - Added enum `CoolAccessTieringPolicy`
  - Added model `EncryptionTransitionRequest`
  - Added model `GetKeyVaultStatusResponse`
  - Added model `KeyVaultPrivateEndpoint`
  - Operation group `AccountsOperations` added method `begin_change_key_vault`
  - Operation group `AccountsOperations` added method `begin_get_change_key_vault_information`
  - Operation group `AccountsOperations` added method `begin_transition_to_cmk`

## 13.4.0b1 (2024-11-18)

### Features Added

  - Model `Backup` added property `is_large_volume`
  - Model `CapacityPool` added property `custom_throughput_mibps`
  - Model `CapacityPoolPatch` added property `custom_throughput_mibps`
  - Model `EncryptionIdentity` added property `federated_client_id`
  - Model `NetAppAccount` added property `nfs_v4_id_domain`
  - Model `NetAppAccount` added property `is_multi_ad_enabled`
  - Model `NetAppAccountPatch` added property `nfs_v4_id_domain`
  - Model `NetAppAccountPatch` added property `is_multi_ad_enabled`
  - Model `ReplicationObject` added property `destination_replications`
  - Enum `ServiceLevel` added member `FLEXIBLE`
  - Model `Volume` added property `accept_grow_capacity_pool_for_short_term_clone_split`
  - Model `Volume` added property `inherited_size_in_bytes`
  - Model `Volume` added property `language`
  - Model `VolumeGroupVolumeProperties` added property `accept_grow_capacity_pool_for_short_term_clone_split`
  - Model `VolumeGroupVolumeProperties` added property `inherited_size_in_bytes`
  - Model `VolumeGroupVolumeProperties` added property `language`
  - Added enum `AcceptGrowCapacityPoolForShortTermCloneSplit`
  - Added model `ChangeKeyVault`
  - Added model `DestinationReplication`
  - Added model `EncryptionTransitionRequest`
  - Added model `KeyVaultPrivateEndpoint`
  - Added model `ListQuotaReportResponse`
  - Added model `QuotaReport`
  - Added enum `ReplicationType`
  - Added enum `VolumeLanguage`
  - Operation group `AccountsOperations` added method `begin_change_key_vault`
  - Operation group `AccountsOperations` added method `begin_get_change_key_vault_information`
  - Operation group `AccountsOperations` added method `begin_transition_to_cmk`
  - Operation group `VolumesOperations` added method `begin_list_quota_report`
  - Operation group `VolumesOperations` added method `begin_split_clone_from_parent`

## 13.3.0 (2024-10-21)

### Features Added

  - Model `FilePathAvailabilityRequest` added property `availability_zone`
  - Model `ReplicationObject` added property `remote_path`
  - Model `Volume` added property `effective_network_features`
  - Model `VolumeGroupVolumeProperties` added property `effective_network_features`
  - Added model `ClusterPeerCommandResponse`
  - Added model `PeerClusterForVolumeMigrationRequest`
  - Added model `RemotePath`
  - Added model `SvmPeerCommandResponse`
  - Operation group `VolumesOperations` added method `begin_authorize_external_replication`
  - Operation group `VolumesOperations` added method `begin_finalize_external_replication`
  - Operation group `VolumesOperations` added method `begin_peer_external_cluster`
  - Operation group `VolumesOperations` added method `begin_perform_replication_transfer`

## 13.2.0 (2024-08-19)

### Features Added

  - Model Replication has a new parameter replication_id

## 13.1.0 (2024-07-22)

### Features Added

  - Model VolumePatch has a new parameter protocol_types

## 13.0.0 (2024-05-20)

### Features Added

  - Added operation BackupsOperations.begin_create
  - Added operation BackupsOperations.begin_delete
  - Added operation BackupsOperations.begin_update
  - Added operation BackupsOperations.get
  - Added operation BackupsOperations.get_latest_status
  - Added operation BackupsOperations.get_volume_latest_restore_status
  - Added operation BackupsOperations.list_by_vault
  - Added operation group BackupVaultsOperations
  - Added operation group BackupsUnderAccountOperations
  - Added operation group BackupsUnderBackupVaultOperations
  - Added operation group BackupsUnderVolumeOperations
  - Added operation group NetAppResourceRegionInfosOperations
  - Model VolumeBackups has a new parameter volume_resource_id
  - Model VolumePatchPropertiesDataProtection has a new parameter backup
  - Model VolumePropertiesDataProtection has a new parameter backup

### Breaking Changes

  - Removed operation BackupsOperations.get_volume_restore_status

## 12.0.0 (2024-03-18)

### Breaking Changes

  - Model VolumeGroupMetaData no longer has parameter deployment_spec_id

## 12.0.0b1 (2023-12-22)

### Features Added

  - Added operation AccountsOperations.begin_migrate_encryption_key
  - Added operation BackupsOperations.begin_create
  - Added operation BackupsOperations.begin_delete
  - Added operation BackupsOperations.begin_update
  - Added operation BackupsOperations.get
  - Added operation BackupsOperations.get_latest_status
  - Added operation BackupsOperations.list_by_vault
  - Added operation VolumesOperations.begin_split_clone_from_parent
  - Added operation group AccountBackupsOperations
  - Added operation group BackupVaultsOperations
  - Added operation group BackupsUnderAccountOperations
  - Added operation group BackupsUnderBackupVaultOperations
  - Added operation group BackupsUnderVolumeOperations
  - Added operation group NetAppResourceRegionInfosOperations
  - Model NetAppAccount has a new parameter is_multi_ad_enabled
  - Model NetAppAccount has a new parameter nfs_v4_id_domain
  - Model NetAppAccountPatch has a new parameter is_multi_ad_enabled
  - Model NetAppAccountPatch has a new parameter nfs_v4_id_domain
  - Model ReplicationObject has a new parameter remote_path
  - Model Volume has a new parameter inherited_size_in_bytes
  - Model VolumeGroupVolumeProperties has a new parameter inherited_size_in_bytes
  - Model VolumePatchPropertiesDataProtection has a new parameter backup
  - Model VolumePropertiesDataProtection has a new parameter backup

### Breaking Changes

  - Model VolumeGroupMetaData no longer has parameter deployment_spec_id

## 11.0.0 (2023-10-23)

### Features Added

  - Added operation NetAppResourceOperations.begin_update_network_sibling_set
  - Added operation NetAppResourceOperations.query_network_sibling_set
  - Added operation VolumesOperations.begin_populate_availability_zone
  - Model Volume has a new parameter cool_access_retrieval_policy
  - Model VolumeGroupVolumeProperties has a new parameter cool_access_retrieval_policy
  - Model VolumeGroupVolumeProperties has a new parameter zones
  - Model VolumePatch has a new parameter cool_access_retrieval_policy
  - Model VolumePatch has a new parameter smb_access_based_enumeration
  - Model VolumePatch has a new parameter smb_non_browsable

### Breaking Changes

  - Model VolumePatchPropertiesDataProtection no longer has parameter backup
  - Model VolumePropertiesDataProtection no longer has parameter backup
  - Removed operation BackupsOperations.begin_create
  - Removed operation BackupsOperations.begin_delete
  - Removed operation BackupsOperations.begin_restore_files
  - Removed operation BackupsOperations.begin_update
  - Removed operation BackupsOperations.get
  - Removed operation BackupsOperations.get_status
  - Removed operation BackupsOperations.list
  - Removed operation group AccountBackupsOperations

## 10.1.0 (2023-07-21)

### Features Added

  - Added operation VolumesOperations.begin_list_get_group_id_list_for_ldap_user
  - Model NetAppAccountPatch has a new parameter identity
  - Model Volume has a new parameter actual_throughput_mibps
  - Model Volume has a new parameter originating_resource_id
  - Model VolumeGroupVolumeProperties has a new parameter actual_throughput_mibps
  - Model VolumeGroupVolumeProperties has a new parameter originating_resource_id
  - Model VolumePatch has a new parameter snapshot_directory_visible

## 10.0.0 (2023-04-20)

### Features Added

  - Added operation BackupsOperations.begin_restore_files
  - Added operation VolumesOperations.begin_break_file_locks
  - Model ActiveDirectory has a new parameter preferred_servers_for_ldap_client
  - Model Backup has a new parameter system_data
  - Model BackupPolicyDetails has a new parameter system_data
  - Model Snapshot has a new parameter system_data
  - Model Volume has a new parameter data_store_resource_id
  - Model Volume has a new parameter file_access_logs
  - Model Volume has a new parameter is_large_volume
  - Model Volume has a new parameter provisioned_availability_zone
  - Model VolumeGroupVolumeProperties has a new parameter data_store_resource_id
  - Model VolumeGroupVolumeProperties has a new parameter file_access_logs
  - Model VolumeGroupVolumeProperties has a new parameter is_large_volume
  - Model VolumeGroupVolumeProperties has a new parameter provisioned_availability_zone
  - Model VolumePropertiesDataProtection has a new parameter volume_relocation
  - Model VolumeQuotaRulePatch has a new parameter tags
  - Model VolumeRelocationProperties has a new parameter ready_to_be_finalized

### Breaking Changes

  - Model VolumeBackupProperties no longer has parameter vault_id
  - Model VolumeRelocationProperties no longer has parameter old_bare_metal_tenant_id
  - Model VolumeRelocationProperties no longer has parameter old_volume_id
  - Parameter location of model BackupPolicyDetails is now required
  - Removed operation group VaultsOperations

## 9.0.2b1 (2023-02-16)

### Other Changes

  - Added generated samples in github repo
  - Drop support for python<3.7.0

## 9.0.1 (2022-10-26)

### Bugs Fixed

  - Added missing parameter `api_version` for operation AccountsOperations.begin_renew_credentials

## 9.0.0 (2022-09-26)

### Features Added

  - Added operation AccountsOperations.begin_renew_credentials
  - Added operation NetAppResourceOperations.query_region_info
  - Model AccountEncryption has a new parameter identity
  - Model AccountEncryption has a new parameter key_vault_properties
  - Model NetAppAccount has a new parameter disable_showmount
  - Model NetAppAccount has a new parameter identity
  - Model NetAppAccountPatch has a new parameter disable_showmount
  - Model Volume has a new parameter delete_base_snapshot
  - Model Volume has a new parameter smb_access_based_enumeration
  - Model Volume has a new parameter smb_non_browsable
  - Model VolumeGroupVolumeProperties has a new parameter delete_base_snapshot
  - Model VolumeGroupVolumeProperties has a new parameter smb_access_based_enumeration
  - Model VolumeGroupVolumeProperties has a new parameter smb_non_browsable

### Breaking Changes

  - Model Vault no longer has parameter location
  - Operation VolumesOperations.begin_relocate has a new parameter body

## 8.1.0 (2022-08-02)

**Features**

  - Added operation VolumesOperations.begin_reestablish_replication
  - Model CapacityPoolPatch has a new parameter cool_access
  - Model Volume has a new parameter key_vault_private_endpoint_resource_id
  - Model VolumeGroupVolumeProperties has a new parameter key_vault_private_endpoint_resource_id
  - Model VolumePatch has a new parameter cool_access
  - Model VolumePatch has a new parameter coolness_period

## 8.0.0 (2022-06-13)

**Features**

  - Added operation VolumesOperations.begin_finalize_relocation
  - Added operation VolumesOperations.begin_relocate
  - Added operation VolumesOperations.begin_reset_cifs_password
  - Added operation VolumesOperations.begin_revert_relocation
  - Added operation VolumesOperations.list_replications
  - Added operation group VolumeQuotaRulesOperations
  - Model ProxyResource has a new parameter system_data
  - Model Resource has a new parameter system_data
  - Model Volume has a new parameter encrypted
  - Model Volume has a new parameter zones
  - Model VolumeGroupVolumeProperties has a new parameter encrypted

**Breaking changes**

  - Model VolumeGroup no longer has parameter tags
  - Model VolumeGroupDetails no longer has parameter tags

## 7.0.0 (2022-03-15)

**Features**

  - Added operation SnapshotsOperations.begin_restore_files
  - Added operation group SubvolumesOperations
  - Model ActiveDirectory has a new parameter ldap_search_scope
  - Model BackupPolicy has a new parameter system_data
  - Model CapacityPool has a new parameter system_data
  - Model SnapshotPolicy has a new parameter system_data
  - Model Volume has a new parameter enable_subvolumes
  - Model Volume has a new parameter maximum_number_of_files
  - Model Volume has a new parameter system_data
  - Model VolumeGroupVolumeProperties has a new parameter enable_subvolumes
  - Model VolumeGroupVolumeProperties has a new parameter maximum_number_of_files
  - Model VolumePatch has a new parameter unix_permissions

**Breaking changes**

  - Operation VolumesOperations.begin_delete has a new signature

## 6.0.1 (2022-01-12)

**Fixes**

  - add support for Python 3.6

## 6.0.0 (2022-01-06)

**Features**

  - Added operation group VolumeGroupsOperations
  - Model ActiveDirectory has a new parameter encrypt_dc_connections
  - Model Volume has a new parameter capacity_pool_resource_id
  - Model Volume has a new parameter placement_rules
  - Model Volume has a new parameter proximity_placement_group
  - Model Volume has a new parameter t2_network
  - Model Volume has a new parameter volume_group_name
  - Model Volume has a new parameter volume_spec_name

**Breaking changes**

  - Model BackupPolicy no longer has parameter name_properties_name
  - Model BackupPolicyDetails no longer has parameter name_properties_name
  - Model BackupPolicyPatch no longer has parameter name_properties_name
  - Model SubscriptionQuotaItem no longer has parameter name_properties_name

## 5.1.0 (2021-09-22)

**Features**

  - Model ServiceSpecification has a new parameter log_specifications
  - Model MetricSpecification has a new parameter enable_regional_mdm_account
  - Model MetricSpecification has a new parameter is_internal
  - Model Volume has a new parameter network_sibling_set_id
  - Model Volume has a new parameter storage_to_network_proximity
  - Model Volume has a new parameter network_features
  - Added operation group NetAppResourceQuotaLimitsOperations

## 5.0.0 (2021-08-20)

**Features**

  - Model BackupPolicy has a new parameter etag
  - Model BackupPolicy has a new parameter backup_policy_id
  - Model BackupPolicyPatch has a new parameter backup_policy_id
  - Model NetAppAccount has a new parameter etag
  - Model VolumePatch has a new parameter is_default_quota_enabled
  - Model VolumePatch has a new parameter default_user_quota_in_ki_bs
  - Model VolumePatch has a new parameter default_group_quota_in_ki_bs
  - Model BackupPolicyDetails has a new parameter backup_policy_id
  - Model Volume has a new parameter clone_progress
  - Model Volume has a new parameter default_group_quota_in_ki_bs
  - Model Volume has a new parameter is_default_quota_enabled
  - Model Volume has a new parameter default_user_quota_in_ki_bs
  - Model Volume has a new parameter avs_data_store
  - Model Volume has a new parameter etag
  - Model MetricSpecification has a new parameter supported_aggregation_types
  - Model MetricSpecification has a new parameter supported_time_grain_types
  - Model MetricSpecification has a new parameter internal_metric_name
  - Model MetricSpecification has a new parameter source_mdm_namespace
  - Model MetricSpecification has a new parameter source_mdm_account
  - Model CapacityPool has a new parameter encryption_type
  - Model CapacityPool has a new parameter etag
  - Model SnapshotPolicy has a new parameter etag
  - Added operation AccountsOperations.list_by_subscription

**Breaking changes**

  - Model BackupPolicy no longer has parameter yearly_backups_to_keep
  - Model BackupPolicyPatch no longer has parameter yearly_backups_to_keep
  - Model BackupPolicyDetails no longer has parameter yearly_backups_to_keep

## 4.0.0 (2021-06-11)

**Features**

  - Model ExportPolicyRule has a new parameter chown_mode
  - Model BackupStatus has a new parameter last_transfer_size
  - Model BackupStatus has a new parameter total_transfer_bytes
  - Model BackupStatus has a new parameter last_transfer_type
  - Model Volume has a new parameter cool_access
  - Model Volume has a new parameter unix_permissions
  - Model Volume has a new parameter coolness_period
  - Model CapacityPool has a new parameter cool_access
  - Model ActiveDirectory has a new parameter administrators
  - Added operation BackupsOperations.get_volume_restore_status

**Breaking changes**

  - Operation NetAppResourceOperations.check_file_path_availability has a new signature

## 3.0.0 (2021-05-21)

**Features**

  - Model Backup has a new parameter use_existing_snapshot
  - Model VolumePatchPropertiesDataProtection has a new parameter snapshot
  - Model BackupPatch has a new parameter use_existing_snapshot
  - Added operation BackupPoliciesOperations.begin_update
  - Added operation BackupsOperations.get_status

**Breaking changes**

  - Removed operation BackupPoliciesOperations.update
  - Removed operation group VolumeBackupStatusOperations

## 2.0.0 (2021-03-16)

**Features**

  - Model Volume has a new parameter ldap_enabled
  - Model Backup has a new parameter volume_name
  - Model ActiveDirectory has a new parameter allow_local_nfs_users_with_ldap
  - Model BackupPatch has a new parameter volume_name
  - Added operation BackupsOperations.begin_update
  - Added operation group VolumeBackupStatusOperations

**Breaking changes**

  - Model SnapshotPolicyDetails no longer has parameter name_properties_name
  - Model SnapshotPolicyPatch no longer has parameter name_properties_name
  - Model Volume no longer has parameter name_properties_name
  - Model SnapshotPolicy no longer has parameter name_properties_name
  - Removed operation BackupsOperations.update

## 1.0.0 (2021-02-04)

**Features**

  - Model VolumeList has a new parameter next_link
  - Model BackupPatch has a new parameter failure_reason
  - Model Backup has a new parameter failure_reason
  - Model NetAppAccountList has a new parameter next_link
  - Model ActiveDirectory has a new parameter security_operators
  - Model ActiveDirectory has a new parameter ldap_over_tls
  - Model NetAppAccountPatch has a new parameter encryption
  - Model CapacityPoolList has a new parameter next_link
  - Model Volume has a new parameter encryption_key_source
  - Model Volume has a new parameter smb_encryption
  - Model Volume has a new parameter smb_continuously_available
  - Model Volume has a new parameter name_properties_name
  - Model NetAppAccount has a new parameter system_data
  - Model NetAppAccount has a new parameter encryption
  - Added operation SnapshotPoliciesOperations.begin_update

**Breaking changes**

  - Removed operation SnapshotPoliciesOperations.update

## 1.0.0b1 (2020-12-01)

This is beta preview version.

This version uses a next-generation code generator that introduces important breaking changes, but also important new features (like unified authentication and async programming).

**General breaking changes**

- Credential system has been completly revamped:

  - `azure.common.credentials` or `msrestazure.azure_active_directory` instances are no longer supported, use the `azure-identity` classes instead: https://pypi.org/project/azure-identity/
  - `credentials` parameter has been renamed `credential`

- The `config` attribute no longer exists on a client, configuration should be passed as kwarg. Example: `MyClient(credential, subscription_id, enable_logging=True)`. For a complete set of
  supported options, see the [parameters accept in init documentation of azure-core](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/core/azure-core/CLIENT_LIBRARY_DEVELOPER.md#available-policies)
- You can't import a `version` module anymore, use `__version__` instead
- Operations that used to return a `msrest.polling.LROPoller` now returns a `azure.core.polling.LROPoller` and are prefixed with `begin_`.
- Exceptions tree have been simplified and most exceptions are now `azure.core.exceptions.HttpResponseError` (`CloudError` has been removed).
- Most of the operation kwarg have changed. Some of the most noticeable:

  - `raw` has been removed. Equivalent feature can be found using `cls`, a callback that will give access to internal HTTP response for advanced user
  - For a complete set of
  supported options, see the [parameters accept in Request documentation of azure-core](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/core/azure-core/CLIENT_LIBRARY_DEVELOPER.md#available-policies)

**General new features**

- Type annotations support using `typing`. SDKs are mypy ready.
- This client has now stable and official support for async. Check the `aio` namespace of your package to find the async client.
- This client now support natively tracing library like OpenCensus or OpenTelemetry. See this [tracing quickstart](https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/core/azure-core-tracing-opentelemetry) for an overview.

## 0.10.0 (2020-04-21)

**Features**

  - Model MountTarget has a new parameter end_ip
  - Model MountTarget has a new parameter start_ip
  - Model MountTarget has a new parameter netmask
  - Model MountTarget has a new parameter gateway
  - Model MountTarget has a new parameter subnet

## 0.9.0 (2020-04-02)

**Features**

  - Model ActiveDirectory has a new parameter site
  - Added operation VolumesOperations.revert

**Breaking changes**

  - Operation SnapshotsOperations.update has a new signature
  - Operation SnapshotsOperations.update has a new signature
  - Operation SnapshotsOperations.create has a new signature
  - Model Snapshot no longer has parameter tags
  - Model MountTarget no longer has parameter netmask
  - Model MountTarget no longer has parameter subnet
  - Model MountTarget no longer has parameter start_ip
  - Model MountTarget no longer has parameter provisioning_state
  - Model MountTarget no longer has parameter gateway
  - Model MountTarget no longer has parameter end_ip
  - Removed operation group MountTargetsOperations

## 0.8.0 (2020-01-12)

**Features**

  - Model Volume has a new parameter is_restoring
  - Model ReplicationObject has a new parameter remote_volume_region
  - Added operation VolumesOperations.delete_replication
  - Added operation VolumesOperations.break_replication
  - Added operation VolumesOperations.resync_replication
  - Added operation VolumesOperations.authorize_replication
  - Added operation VolumesOperations.replication_status_method

## 0.7.0 (2019-11-12)

**Features**

  - Model MountTarget has a new parameter type
  - Model Volume has a new parameter data_protection
  - Model Volume has a new parameter volume_type
  - Added operation group NetAppResourceOperations

**Breaking changes**

  - Removed operation group
    AzureNetAppFilesManagementClientOperationsMixin

## 0.6.0 (2019-09-26)

**Features**

  - Model Snapshot has a new parameter created
  - Model ExportPolicyRule has a new parameter nfsv41
  - Added operation group
    AzureNetAppFilesManagementClientOperationsMixin

**Breaking changes**

  - Model Snapshot no longer has parameter creation_date
  - Model ExportPolicyRule no longer has parameter nfsv4

## 0.5.0 (2019-07-03)

**Features**

  - Model Volume has a new parameter protocol_types
  - Model Volume has a new parameter mount_targets

**Breaking changes**

  - Parameter subnet_id of model Volume is now required
  - Parameter usage_threshold of model Volume is now required
  - Parameter service_level of model CapacityPool is now required
  - Parameter size of model CapacityPool is now required

## 0.4.0 (2019-04-29)

**Features**

  - Model Volume has a new parameter baremetal_tenant_id
  - Model Volume has a new parameter snapshot_id

**Breaking changes**

  - Model ActiveDirectory fixing d_ns to dns, and s_mb_server_name
    to smb_server_name

## 0.3.0 (2019-03-25)

**Features**

  - Model VolumePatch has a new parameter export_policy
  - Model NetAppAccount has a new parameter active_directories
  - Model Volume has a new parameter export_policy
  - Model MountTarget has a new parameter smb_server_fqdn
  - Model MountTarget has a new parameter subnet

**Breaking changes**

  - Operation PoolsOperations.update has a new signature
  - Model MountTarget no longer has parameter vlan_id
  - Operation AccountsOperations.update has a new signature
  - Operation AccountsOperations.create_or_update has a new signature
  - Model CapacityPoolPatch has a new signature
  - Model NetAppAccountPatch has a new signature

## 0.2.0 (2019-03-04)

**Breaking changes**

  - The resource_group parameter in MountTargetsOperations.list has
    changed to resource_group_name
  - The resource_group parameter in SnapshotsOperations.get has changed
    to resource_group_name
  - The resource_group parameter in SnapshotsOperations.create has
    changed to resource_group_name
  - The resource_group parameter in SnapshotsOperations.list has
    changed to resource_group_name
  - The resource_group parameter in SnapshotsOperations.delete has
    changed to resource_group_name
  - The resource_group parameter in SnapshotsOperations.update has
    changed to resource_group_name

## 0.1.0 (2018-01-02)

  - Initial Release
