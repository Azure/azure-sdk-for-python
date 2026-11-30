# Release History

## 3.1.0 (2026-11-30)

tool can't generate changelog for this release, please update manually.

### Features Added

- Package API versions: Microsoft.DBforPostgreSQL: `2026-10-01`.

## 3.0.0 (2026-10-13)

### Features Added

  - Client `PostgreSQLManagementClient` added method `send_request`
  - Client `PostgreSQLManagementClient` added operation group `maintenance_events`
  - Client `PostgreSQLManagementClient` added operation group `major_version_upgrade_precheck`
  - Model `AdministratorMicrosoftEntra` added property `properties`
  - Model `AdvancedThreatProtectionSettingsModel` added property `properties`
  - Model `Backup` added property `immutable_backup`
  - Model `BackupAutomaticAndOnDemand` added property `properties`
  - Model `BackupForPatch` added property `immutable_backup`
  - Model `BackupsLongTermRetentionOperation` added property `properties`
  - Model `CapturedLog` added property `properties`
  - Model `Configuration` added property `properties`
  - Model `DataEncryption` added property `geo_backup_federated_identity_client_id`
  - Model `DataEncryption` added property `primary_federated_identity_client_id`
  - Model `Database` added property `properties`
  - Model `FirewallRule` added property `properties`
  - Enum `HighAvailabilityState` added member `COMPUTE_UPDATING_BY_FAILOVER`
  - Enum `HighAvailabilityState` added member `RECREATING_STANDBY`
  - Model `Migration` added property `properties`
  - Model `MigrationResourceForPatch` added property `properties`
  - Model `ObjectRecommendation` added property `properties`
  - Model `PrivateEndpointConnection` added property `properties`
  - Model `PrivateLinkResource` added property `properties`
  - Enum `RecommendationTypeEnum` added member `VACUUM_TABLE`
  - Enum `RecommendationTypeParameterEnum` added member `VACUUM_TABLE`
  - Model `Server` added property `properties`
  - Model `ServerForPatch` added property `properties`
  - Model `Storage` added property `auto_grow_increment_percent`
  - Model `Storage` added property `auto_grow_max_threshold_mb`
  - Model `TuningOptions` added property `properties`
  - Model `VirtualEndpoint` added property `properties`
  - Added model `AdministratorMicrosoftEntraProperties`
  - Added model `AdministratorMicrosoftEntraPropertiesForAdd`
  - Added model `AdvancedThreatProtectionSettingsProperties`
  - Added model `BackupAutomaticAndOnDemandProperties`
  - Added model `BackupsLongTermRetentionResponseProperties`
  - Added model `CapturedLogProperties`
  - Added model `ConfigurationProperties`
  - Added model `DatabaseProperties`
  - Added enum `FipsMode`
  - Added model `FirewallRuleProperties`
  - Added enum `ImmutableBackup`
  - Added model `LogSpecification`
  - Added model `LtrBackupOperationResponseProperties`
  - Added model `MaintenanceEventActionResponse`
  - Added model `MaintenanceEventRescheduleRequest`
  - Added model `MaintenanceEventResource`
  - Added model `MaintenanceEventResourceProperties`
  - Added enum `MaintenanceEventStatus`
  - Added enum `MaintenanceEventStatusFilter`
  - Added enum `MaintenanceType`
  - Added model `MajorVersionUpgradePrecheckResource`
  - Added model `MajorVersionUpgradePrecheckResourceProperties`
  - Added enum `MajorVersionUpgradePrecheckStatus`
  - Added model `MetricSpecification`
  - Added model `MigrateNetworkStatus`
  - Added model `MigrationProperties`
  - Added model `MigrationPropertiesForPatch`
  - Added enum `NetworkMigrationState`
  - Added model `ObjectRecommendationProperties`
  - Added model `OperationProperties`
  - Added model `PolicyDetail`
  - Added enum `PostgreSqlFlexibleServerHighAvailabilityMode`
  - Added model `PrecheckErrorInfo`
  - Added model `PrecheckResult`
  - Added model `PrivateEndpointConnectionProperties`
  - Added model `PrivateLinkResourceProperties`
  - Added model `ServerProperties`
  - Added model `ServerPropertiesForPatch`
  - Added model `ServiceSpecification`
  - Added model `StartMajorVersionUpgradePrecheckRequest`
  - Added model `StartMajorVersionUpgradePrecheckResponse`
  - Added model `TuningOptionsProperties`
  - Added model `UpgradeSequence`
  - Added model `VirtualEndpointResourceProperties`
  - Operation group `ServersOperations` added method `begin_migrate_network_mode`
  - Operation group `ServersOperations` added method `begin_start_major_version_upgrade_precheck`
  - Added operation group `MaintenanceEventsOperations`
  - Added operation group `MajorVersionUpgradePrecheckOperations`

### Breaking Changes

  - This version introduces new hybrid models which have dual dictionary and model nature. Please follow https://aka.ms/azsdk/python/migrate/hybrid-models for migration.
  - For the method breakings, please refer to https://aka.ms/azsdk/python/migrate/operations for migration.
  - Model `AdministratorMicrosoftEntra` moved instance variable `object_id`, `principal_name`, `principal_type` and `tenant_id` under property `properties` whose type is `AdministratorMicrosoftEntraProperties`
  - Model `AdministratorMicrosoftEntraAdd` moved instance variable `principal_type`, `principal_name` and `tenant_id` under property `properties`
  - Model `AdvancedThreatProtectionSettingsModel` moved instance variable `creation_time` and `state` under property `properties` whose type is `AdvancedThreatProtectionSettingsProperties`
  - Model `BackupAutomaticAndOnDemand` moved instance variable `backup_type`, `completed_time` and `source` under property `properties` whose type is `BackupAutomaticAndOnDemandProperties`
  - Model `BackupsLongTermRetentionOperation` moved instance variable `backup_metadata`, `backup_name`, `data_transferred_in_bytes`, `datasource_size_in_bytes`, `end_time`, `error_code`, `error_message`, `percent_complete`, `start_time` and `status` under property `properties` whose type is `BackupsLongTermRetentionResponseProperties`
  - Model `BackupsLongTermRetentionResponse` moved instance variable `datasource_size_in_bytes`, `data_transferred_in_bytes`, `backup_name`, `backup_metadata`, `status`, `start_time`, `end_time`, `percent_complete`, `error_code` and `error_message` under property `properties`
  - Model `CapturedLog` moved instance variable `created_time`, `last_modified_time`, `size_in_kb`, `type_properties_type` and `url` under property `properties` whose type is `CapturedLogProperties`
  - Model `Configuration` moved instance variable `allowed_values`, `data_type`, `default_value`, `description`, `documentation_link`, `is_config_pending_restart`, `is_dynamic_config`, `is_read_only`, `source`, `unit` and `value` under property `properties` whose type is `ConfigurationProperties`
  - Model `ConfigurationForUpdate` moved instance variable `value`, `description`, `default_value`, `data_type`, `allowed_values`, `source`, `is_dynamic_config`, `is_read_only`, `is_config_pending_restart`, `unit` and `documentation_link` under property `properties`
  - Model `Database` moved instance variable `charset` and `collation` under property `properties` whose type is `DatabaseProperties`
  - Model `FirewallRule` moved instance variable `end_ip_address` and `start_ip_address` under property `properties` whose type is `FirewallRuleProperties`
  - Model `LtrPreBackupResponse` moved instance variable `number_of_containers` under property `properties`
  - Model `Migration` moved instance variable `cancel`, `current_status`, `dbs_to_cancel_migration_on`, `dbs_to_migrate`, `dbs_to_trigger_cutover_on`, `migrate_roles`, `migration_id`, `migration_instance_resource_id`, `migration_mode`, `migration_option`, `migration_window_end_time_in_utc`, `migration_window_start_time_in_utc`, `overwrite_dbs_in_target`, `secret_parameters`, `setup_logical_replication_on_source_db_if_needed`, `source_db_server_fully_qualified_domain_name`, `source_db_server_metadata`, `source_db_server_resource_id`, `source_type`, `ssl_mode`, `start_data_migration`, `target_db_server_fully_qualified_domain_name`, `target_db_server_metadata`, `target_db_server_resource_id` and `trigger_cutover` under property `properties` whose type is `MigrationProperties`
  - Model `MigrationResourceForPatch` moved instance variable `cancel`, `dbs_to_cancel_migration_on`, `dbs_to_migrate`, `dbs_to_trigger_cutover_on`, `migrate_roles`, `migration_mode`, `migration_window_start_time_in_utc`, `overwrite_dbs_in_target`, `secret_parameters`, `setup_logical_replication_on_source_db_if_needed`, `source_db_server_fully_qualified_domain_name`, `source_db_server_resource_id`, `start_data_migration`, `target_db_server_fully_qualified_domain_name` and `trigger_cutover` under property `properties` whose type is `MigrationPropertiesForPatch`
  - Model `ObjectRecommendation` moved instance variable `analyzed_workload`, `current_state`, `details`, `estimated_impact`, `implementation_details`, `improved_query_ids`, `initial_recommended_time`, `last_recommended_time`, `recommendation_reason`, `recommendation_type` and `times_recommended` under property `properties` whose type is `ObjectRecommendationProperties`
  - Model `PrivateEndpointConnection` moved instance variable `group_ids`, `private_endpoint`, `private_link_service_connection_state` and `provisioning_state` under property `properties` whose type is `PrivateEndpointConnectionProperties`
  - Model `PrivateLinkResource` moved instance variable `group_id`, `required_members` and `required_zone_names` under property `properties` whose type is `PrivateLinkResourceProperties`
  - Model `Server` moved instance variable `administrator_login`, `administrator_login_password`, `auth_config`, `availability_zone`, `backup`, `cluster`, `create_mode`, `data_encryption`, `fully_qualified_domain_name`, `high_availability`, `maintenance_window`, `minor_version`, `network`, `point_in_time_utc`, `private_endpoint_connections`, `replica`, `replica_capacity`, `replication_role`, `source_server_resource_id`, `state`, `storage` and `version` under property `properties` whose type is `ServerProperties`
  - Model `ServerForPatch` moved instance variable `administrator_login`, `administrator_login_password`, `auth_config`, `availability_zone`, `backup`, `cluster`, `create_mode`, `data_encryption`, `high_availability`, `maintenance_window`, `network`, `replica`, `replication_role`, `storage` and `version` under property `properties` whose type is `ServerPropertiesForPatch`
  - Model `VirtualEndpoint` moved instance variable `endpoint_type`, `members` and `virtual_endpoints` under property `properties` whose type is `VirtualEndpointResourceProperties`
  - Model `VirtualEndpointResourceForPatch` moved instance variable `endpoint_type`, `members` and `virtual_endpoints` under property `properties` whose type is `VirtualEndpointResourceProperties`
  - Method `MigrationsOperations.list_by_target_server` changed its parameter `migration_list_filter` from `positional_or_keyword` to `keyword_only`
  - Method `TuningOptionsOperations.list_recommendations` changed its parameter `recommendation_type` from `positional_or_keyword` to `keyword_only`

### Other Changes

  - Deleted models `AdministratorMicrosoftEntraList`/`AdvancedThreatProtectionSettingsList`/`BackupAutomaticAndOnDemandList`/`CapabilityList`/`CapturedLogList`/`ConfigurationList`/`DatabaseList`/`FirewallRuleList`/`LtrServerBackupOperationList`/`MigrationList`/`MigrationDetailsLevel`/`ObjectRecommendationList`/`OperationList`/`PostgresMajorVersion`/`PrivateEndpointConnectionList`/`PrivateLinkResourceList`/`QuotaUsageList`/`ServerList`/`TuningOptionsList`/`VirtualEndpointsList` which actually were not used by SDK users

## 3.0.0b3 (2026-09-29)

### Features Added

  - Client `PostgreSQLManagementClient` added operation group `db_agents`
  - Model `Backup` added property `immutable_backup`
  - Model `BackupForPatch` added property `immutable_backup`
  - Enum `PostgresMajorVersion` added member `ENUM_19`
  - Model `ServerProperties` added property `fips_mode`
  - Model `ServerPropertiesForPatch` added property `fips_mode`
  - Model `ServerPropertiesForPatch` added property `source_server_resource_id`
  - Model `Storage` added property `auto_grow_increment_percent`
  - Model `Storage` added property `auto_grow_max_threshold_mb`
  - Added model `DbAgent`
  - Added model `DbAgentForUpdate`
  - Added model `DbAgentForUpdateProperties`
  - Added enum `DbAgentForUpdateState`
  - Added model `DbAgentProperties`
  - Added enum `DbAgentProvisioningState`
  - Added enum `DbAgentState`
  - Added enum `FipsMode`
  - Added enum `ImmutableBackup`
  - Added operation group `DbAgentsOperations`

## 3.0.0b2 (2026-06-03)

### Features Added

  - Client `PostgreSQLManagementClient` added operation group `maintenance_events`
  - Client `PostgreSQLManagementClient` added operation group `major_version_upgrade_precheck`
  - Model `DataEncryption` added property `primary_federated_identity_client_id`
  - Model `DataEncryption` added property `geo_backup_federated_identity_client_id`
  - Enum `HighAvailabilityState` added member `COMPUTE_UPDATING_BY_FAILOVER`
  - Enum `HighAvailabilityState` added member `RECREATING_STANDBY`
  - Added model `MaintenanceEventActionResponse`
  - Added model `MaintenanceEventRescheduleRequest`
  - Added model `MaintenanceEventResource`
  - Added model `MaintenanceEventResourceProperties`
  - Added enum `MaintenanceEventStatus`
  - Added enum `MaintenanceEventStatusFilter`
  - Added enum `MaintenanceType`
  - Added model `MajorVersionUpgradePrecheckResource`
  - Added model `MajorVersionUpgradePrecheckResourceProperties`
  - Added enum `MajorVersionUpgradePrecheckStatus`
  - Added model `PolicyDetail`
  - Added model `PrecheckErrorInfo`
  - Added model `PrecheckResult`
  - Added model `StartMajorVersionUpgradePrecheckRequest`
  - Added model `StartMajorVersionUpgradePrecheckResponse`
  - Added model `UpgradeSequence`
  - Operation group `ServersOperations` added method `begin_start_major_version_upgrade_precheck`
  - Added operation group `MaintenanceEventsOperations`
  - Added operation group `MajorVersionUpgradePrecheckOperations`

## 3.0.0b1 (2026-02-13)

### Features Added

  - Client `PostgreSQLManagementClient` added method `send_request`
  - Model `AdvancedThreatProtectionSettingsModel` added property `properties`
  - Model `BackupsLongTermRetentionOperation` added property `properties`
  - Model `MigrationResourceForPatch` added property `properties`
  - Enum `RecommendationTypeEnum` added member `VACUUM_TABLE`
  - Enum `RecommendationTypeParameterEnum` added member `VACUUM_TABLE`
  - Model `ServerForPatch` added property `properties`
  - Model `VirtualEndpoint` added property `properties`
  - Added model `AdministratorMicrosoftEntraPropertiesForAdd`
  - Added model `AdvancedThreatProtectionSettingsProperties`
  - Added model `BackupsLongTermRetentionResponseProperties`
  - Added model `LogSpecification`
  - Added model `LtrBackupOperationResponseProperties`
  - Added model `MetricSpecification`
  - Added model `MigrateNetworkStatus`
  - Added model `MigrationPropertiesForPatch`
  - Added enum `NetworkMigrationState`
  - Added model `OperationProperties`
  - Added enum `PostgreSqlFlexibleServerHighAvailabilityMode`
  - Added model `ServerPropertiesForPatch`
  - Added model `ServiceSpecification`
  - Added model `VirtualEndpointResourceProperties`
  - Operation group `ServersOperations` added method `begin_migrate_network_mode`

### Breaking Changes

  - This version introduces new hybrid models which have dual dictionary and model nature. Please follow https://aka.ms/azsdk/python/migrate/hybrid-models for migration.
  - For the method breakings, please refer to https://aka.ms/azsdk/python/migrate/operations for migration.
  - Model `AdministratorMicrosoftEntraAdd` moved instance variable `principal_type`, `principal_name` and `tenant_id` under property `properties`
  - Model `AdvancedThreatProtectionSettingsModel` moved instance variable `state` and `creation_time` under property `properties`
  - Model `BackupsLongTermRetentionOperation` moved instance variable `datasource_size_in_bytes`, `data_transferred_in_bytes`, `backup_name`, `backup_metadata`, `status`, `start_time`, `end_time`, `percent_complete`, `error_code` and `error_message` under property `properties`
  - Model `BackupsLongTermRetentionResponse` moved instance variable `datasource_size_in_bytes`, `data_transferred_in_bytes`, `backup_name`, `backup_metadata`, `status`, `start_time`, `end_time`, `percent_complete`, `error_code` and `error_message` under property `properties`
  - Model `ConfigurationForUpdate` moved instance variable `value`, `description`, `default_value`, `data_type`, `allowed_values`, `source`, `is_dynamic_config`, `is_read_only`, `is_config_pending_restart`, `unit` and `documentation_link` under property `properties`
  - Model `LtrPreBackupResponse` moved instance variable `number_of_containers` under property `properties`
  - Model `MigrationResourceForPatch` moved instance variable `source_db_server_resource_id`, `source_db_server_fully_qualified_domain_name`, `target_db_server_fully_qualified_domain_name`, `secret_parameters`, `dbs_to_migrate`, `setup_logical_replication_on_source_db_if_needed`, `overwrite_dbs_in_target`, `migration_window_start_time_in_utc`, `migrate_roles`, `start_data_migration`, `trigger_cutover`, `dbs_to_trigger_cutover_on`, `cancel`, `dbs_to_cancel_migration_on` and `migration_mode` under property `properties`
  - Model `ServerForPatch` moved instance variable `administrator_login`, `administrator_login_password`, `version`, `storage`, `backup`, `high_availability`, `maintenance_window`, `auth_config`, `data_encryption`, `availability_zone`, `create_mode`, `replication_role`, `replica`, `network` and `cluster` under property `properties`
  - Model `VirtualEndpoint` moved instance variable `endpoint_type`, `members` and `virtual_endpoints` under property `properties`
  - Model `VirtualEndpointResourceForPatch` moved instance variable `endpoint_type`, `members` and `virtual_endpoints` under property `properties`
  - Method `MigrationsOperations.list_by_target_server` changed its parameter `migration_list_filter` from `positional_or_keyword` to `keyword_only`
  - Method `TuningOptionsOperations.list_recommendations` changed its parameter `recommendation_type` from `positional_or_keyword` to `keyword_only`

### Other Changes

  - Deleted model `MigrationDetailsLevel`/`AdministratorMicrosoftEntraList`/`AdvancedThreatProtectionSettingsList`/`BackupAutomaticAndOnDemandList`/`CapabilityList`/`CapturedLogList`/`ConfigurationList`/`DatabaseList`/`FirewallRuleList`/`LtrServerBackupOperationList`/`MigrationList`/`ObjectRecommendationList`/`OperationList`/`PrivateEndpointConnectionList`/`PrivateLinkResourceList`/`QuotaUsageList`/`ServerList`/`TuningOptionsList`/`VirtualEndpointsList` which actually were not used by SDK users

## 2.0.0 (2025-11-17)

### Features Added

  - Model `PostgreSQLManagementClient` added parameter `cloud_setting` in method `__init__`
  - Client `PostgreSQLManagementClient` added operation group `administrators_microsoft_entra`
  - Client `PostgreSQLManagementClient` added operation group `advanced_threat_protection_settings`
  - Client `PostgreSQLManagementClient` added operation group `backups_automatic_and_on_demand`
  - Client `PostgreSQLManagementClient` added operation group `capabilities_by_location`
  - Client `PostgreSQLManagementClient` added operation group `capabilities_by_server`
  - Client `PostgreSQLManagementClient` added operation group `captured_logs`
  - Client `PostgreSQLManagementClient` added operation group `backups_long_term_retention`
  - Client `PostgreSQLManagementClient` added operation group `name_availability`
  - Client `PostgreSQLManagementClient` added operation group `private_dns_zone_suffix`
  - Client `PostgreSQLManagementClient` added operation group `quota_usages`
  - Client `PostgreSQLManagementClient` added operation group `tuning_options`
  - Enum `ConfigurationDataType` added member `SET`
  - Enum `ConfigurationDataType` added member `STRING`
  - Model `Server` added property `cluster`
  - Model `ServerSkuCapability` added property `supported_features`
  - Model `ServerSkuCapability` added property `security_profile`
  - Enum `ServerState` added member `INACCESSIBLE`
  - Enum `ServerState` added member `PROVISIONING`
  - Enum `ServerState` added member `RESTARTING`
  - Model `ServerVersionCapability` added property `supported_features`
  - Enum `SourceType` added member `APSARA_DB_RDS`
  - Enum `SourceType` added member `CRUNCHY_POSTGRE_SQL`
  - Enum `SourceType` added member `DIGITAL_OCEAN_DROPLETS`
  - Enum `SourceType` added member `DIGITAL_OCEAN_POSTGRE_SQL`
  - Enum `SourceType` added member `EDB_ORACLE_SERVER`
  - Enum `SourceType` added member `EDB_POSTGRE_SQL`
  - Enum `SourceType` added member `HEROKU_POSTGRE_SQL`
  - Enum `SourceType` added member `HUAWEI_COMPUTE`
  - Enum `SourceType` added member `HUAWEI_RDS`
  - Enum `SourceType` added member `POSTGRE_SQL_COSMOS_DB`
  - Enum `SourceType` added member `POSTGRE_SQL_FLEXIBLE_SERVER`
  - Enum `SourceType` added member `SUPABASE_POSTGRE_SQL`
  - Enum `StorageType` added member `ULTRA_SSD_LRS`
  - Added model `AdminCredentialsForPatch`
  - Added model `AdministratorMicrosoftEntra`
  - Added model `AdministratorMicrosoftEntraAdd`
  - Added model `AdministratorMicrosoftEntraList`
  - Added model `AdvancedThreatProtectionSettingsList`
  - Added model `AdvancedThreatProtectionSettingsModel`
  - Added model `AuthConfigForPatch`
  - Added enum `AzureManagedDiskPerformanceTier`
  - Added model `BackupAutomaticAndOnDemand`
  - Added model `BackupAutomaticAndOnDemandList`
  - Added model `BackupForPatch`
  - Added enum `BackupType`
  - Added model `BackupsLongTermRetentionOperation`
  - Added model `BackupsLongTermRetentionRequest`
  - Added model `BackupsLongTermRetentionResponse`
  - Added enum `Cancel`
  - Added model `Capability`
  - Added model `CapabilityList`
  - Added model `CapturedLog`
  - Added model `CapturedLogList`
  - Added model `Cluster`
  - Added model `ConfigurationList`
  - Added enum `CreateModeForPatch`
  - Added enum `DataEncryptionType`
  - Added model `DatabaseList`
  - Added model `DatabaseMigrationState`
  - Added enum `EncryptionKeyStatus`
  - Added enum `FastProvisioningSupport`
  - Added enum `FeatureStatus`
  - Added model `FirewallRuleList`
  - Added enum `GeographicallyRedundantBackup`
  - Added enum `GeographicallyRedundantBackupSupport`
  - Added model `HighAvailabilityForPatch`
  - Added enum `HighAvailabilityState`
  - Added model `ImpactRecord`
  - Added enum `LocationRestricted`
  - Added enum `LogicalReplicationOnSourceServer`
  - Added model `MaintenanceWindowForPatch`
  - Added enum `MicrosoftEntraAuth`
  - Added enum `MigrateRolesAndPermissions`
  - Added model `Migration`
  - Added enum `MigrationDatabaseState`
  - Added model `MigrationList`
  - Added model `MigrationNameAvailability`
  - Added model `MigrationSecretParametersForPatch`
  - Added enum `MigrationSubstate`
  - Added model `MigrationSubstateDetails`
  - Added model `NameAvailabilityModel`
  - Added model `NameProperty`
  - Added model `ObjectRecommendation`
  - Added model `ObjectRecommendationDetails`
  - Added model `ObjectRecommendationList`
  - Added model `ObjectRecommendationPropertiesAnalyzedWorkload`
  - Added model `ObjectRecommendationPropertiesImplementationDetails`
  - Added enum `OnlineStorageResizeSupport`
  - Added model `OperationList`
  - Added enum `OverwriteDatabasesOnTargetServer`
  - Added enum `PasswordBasedAuth`
  - Added enum `PostgresMajorVersion`
  - Added model `PrivateEndpointConnectionList`
  - Added model `PrivateLinkResourceList`
  - Added model `QuotaUsage`
  - Added model `QuotaUsageList`
  - Added enum `ReadReplicaPromoteOption`
  - Added enum `RecommendationTypeEnum`
  - Added enum `RecommendationTypeParameterEnum`
  - Added model `ServerEditionCapability`
  - Added model `ServerForPatch`
  - Added model `ServerList`
  - Added model `SkuForPatch`
  - Added enum `StartDataMigration`
  - Added enum `StorageAutoGrowthSupport`
  - Added model `SupportedFeature`
  - Added enum `TriggerCutover`
  - Added enum `TuningOptionParameterEnum`
  - Added model `TuningOptions`
  - Added model `TuningOptionsList`
  - Added model `VirtualEndpoint`
  - Added model `VirtualEndpointsList`
  - Added model `VirtualNetworkSubnetUsageModel`
  - Added enum `ZoneRedundantHighAvailabilityAndGeographicallyRedundantBackupSupport`
  - Added enum `ZoneRedundantHighAvailabilitySupport`
  - Operation group `MigrationsOperations` added method `cancel`
  - Operation group `MigrationsOperations` added method `check_name_availability`
  - Operation group `PrivateEndpointConnectionsOperations` added method `begin_delete`
  - Operation group `PrivateEndpointConnectionsOperations` added method `begin_update`
  - Operation group `ServersOperations` added method `begin_create_or_update`
  - Operation group `ServersOperations` added method `list_by_subscription`
  - Operation group `VirtualNetworkSubnetUsageOperations` added method `list`
  - Added operation group `AdministratorsMicrosoftEntraOperations`
  - Added operation group `AdvancedThreatProtectionSettingsOperations`
  - Added operation group `BackupsAutomaticAndOnDemandOperations`
  - Added operation group `BackupsLongTermRetentionOperations`
  - Added operation group `CapabilitiesByLocationOperations`
  - Added operation group `CapabilitiesByServerOperations`
  - Added operation group `CapturedLogsOperations`
  - Added operation group `NameAvailabilityOperations`
  - Added operation group `PrivateDnsZoneSuffixOperations`
  - Added operation group `QuotaUsagesOperations`
  - Added operation group `TuningOptionsOperations`

### Breaking Changes

  - Deleted or renamed client operation group `PostgreSQLManagementClient.administrators`
  - Deleted or renamed client operation group `PostgreSQLManagementClient.backups`
  - Deleted or renamed client operation group `PostgreSQLManagementClient.location_based_capabilities`
  - Deleted or renamed client operation group `PostgreSQLManagementClient.server_capabilities`
  - Deleted or renamed client operation group `PostgreSQLManagementClient.check_name_availability`
  - Deleted or renamed client operation group `PostgreSQLManagementClient.check_name_availability_with_location`
  - Deleted or renamed client operation group `PostgreSQLManagementClient.flexible_server`
  - Deleted or renamed client operation group `PostgreSQLManagementClient.ltr_backup_operations`
  - Deleted or renamed client operation group `PostgreSQLManagementClient.get_private_dns_zone_suffix`
  - Deleted or renamed client operation group `PostgreSQLManagementClient.private_endpoint_connection`
  - Deleted or renamed client operation group `PostgreSQLManagementClient.log_files`
  - Deleted or renamed client method `PostgreSQLManagementClient.check_migration_name_availability`
  - Parameter `password_auth` of `AuthConfig.__init__` is now optional
  - Parameter `geo_redundant_backup` of `Backup.__init__` is now optional
  - Parameter `mode` of `HighAvailability.__init__` is now optional
  - Deleted or renamed enum value `HighAvailabilityMode.DISABLED`
  - Deleted or renamed model `ActiveDirectoryAdministrator`
  - Deleted or renamed model `ActiveDirectoryAdministratorAdd`
  - Deleted or renamed model `ActiveDirectoryAuthEnum`
  - Deleted or renamed model `ArmServerKeyType`
  - Deleted or renamed model `AzureManagedDiskPerformanceTiers`
  - Deleted or renamed model `CancelEnum`
  - Deleted or renamed model `CreateModeForUpdate`
  - Deleted or renamed model `DbMigrationStatus`
  - Deleted or renamed model `FastProvisioningSupportedEnum`
  - Deleted or renamed model `FlexibleServerCapability`
  - Deleted or renamed model `FlexibleServerEditionCapability`
  - Deleted or renamed model `GeoBackupSupportedEnum`
  - Deleted or renamed model `GeoRedundantBackupEnum`
  - Deleted or renamed model `HaMode`
  - Deleted or renamed model `KeyStatusEnum`
  - Deleted or renamed model `LogFile`
  - Deleted or renamed model `LogicalReplicationOnSourceDbEnum`
  - Deleted or renamed model `LtrBackupRequest`
  - Deleted or renamed model `LtrBackupResponse`
  - Deleted or renamed model `LtrServerBackupOperation`
  - Deleted or renamed model `MigrateRolesEnum`
  - Deleted or renamed model `MigrationDbState`
  - Deleted or renamed model `MigrationNameAvailabilityResource`
  - Deleted or renamed model `MigrationResource`
  - Deleted or renamed model `MigrationSubState`
  - Deleted or renamed model `MigrationSubStateDetails`
  - Deleted or renamed model `NameAvailability`
  - Deleted or renamed model `OnlineResizeSupportedEnum`
  - Deleted or renamed model `Origin`
  - Deleted or renamed model `OverwriteDbsInTargetEnum`
  - Deleted or renamed model `PasswordAuthEnum`
  - Deleted or renamed model `ReplicationPromoteOption`
  - Deleted or renamed model `RestrictedEnum`
  - Deleted or renamed model `ServerBackup`
  - Deleted or renamed model `ServerForUpdate`
  - Deleted or renamed model `ServerHAState`
  - Deleted or renamed model `ServerThreatProtectionSettingsModel`
  - Deleted or renamed model `ServerVersion`
  - Deleted or renamed model `StartDataMigrationEnum`
  - Deleted or renamed model `StorageAutoGrowthSupportedEnum`
  - Deleted or renamed model `TriggerCutoverEnum`
  - Deleted or renamed model `VirtualEndpointResource`
  - Deleted or renamed model `VirtualNetworkSubnetUsageResult`
  - Deleted or renamed model `ZoneRedundantHaAndGeoBackupSupportedEnum`
  - Deleted or renamed model `ZoneRedundantHaSupportedEnum`
  - Method `MigrationsOperations.create` renamed its parameter `target_db_server_name` to `server_name`
  - Method `MigrationsOperations.create` deleted or renamed its parameter `subscription_id` of kind `positional_or_keyword`
  - Method `MigrationsOperations.get` renamed its parameter `target_db_server_name` to `server_name`
  - Method `MigrationsOperations.get` deleted or renamed its parameter `subscription_id` of kind `positional_or_keyword`
  - Method `MigrationsOperations.list_by_target_server` renamed its parameter `target_db_server_name` to `server_name`
  - Method `MigrationsOperations.list_by_target_server` deleted or renamed its parameter `subscription_id` of kind `positional_or_keyword`
  - Method `MigrationsOperations.update` renamed its parameter `target_db_server_name` to `server_name`
  - Method `MigrationsOperations.update` deleted or renamed its parameter `subscription_id` of kind `positional_or_keyword`
  - Deleted or renamed method `MigrationsOperations.delete`
  - Deleted or renamed method `ServerThreatProtectionSettingsOperations.get`
  - Deleted or renamed method `ServerThreatProtectionSettingsOperations.list_by_server`
  - Deleted or renamed method `ServersOperations.begin_create`
  - Deleted or renamed method `ServersOperations.list`
  - Deleted or renamed method `VirtualNetworkSubnetUsageOperations.execute`
  - Deleted or renamed operation group `AdministratorsOperations`
  - Deleted or renamed operation group `BackupsOperations`
  - Deleted or renamed operation group `CheckNameAvailabilityOperations`
  - Deleted or renamed operation group `CheckNameAvailabilityWithLocationOperations`
  - Deleted or renamed operation group `FlexibleServerOperations`
  - Deleted or renamed operation group `GetPrivateDnsZoneSuffixOperations`
  - Deleted or renamed operation group `LocationBasedCapabilitiesOperations`
  - Deleted or renamed operation group `LogFilesOperations`
  - Deleted or renamed operation group `LtrBackupOperationsOperations`
  - Deleted or renamed operation group `PostgreSQLManagementClientOperationsMixin`
  - Deleted or renamed operation group `PrivateEndpointConnectionOperations`
  - Deleted or renamed operation group `ServerCapabilitiesOperations`

## 1.2.0b1 (2025-05-19)

### Features Added

  - Client `PostgreSQLManagementClient` added operation group `quota_usages`
  - Client `PostgreSQLManagementClient` added operation group `tuning_options`
  - Client `PostgreSQLManagementClient` added operation group `tuning_index`
  - Client `PostgreSQLManagementClient` added operation group `tuning_configuration`
  - Model `FlexibleServerCapability` added property `supported_features`
  - Model `Server` added property `cluster`
  - Model `ServerForUpdate` added property `cluster`
  - Model `ServerSkuCapability` added property `supported_features`
  - Model `ServerSkuCapability` added property `security_profile`
  - Enum `ServerState` added member `INACCESSIBLE`
  - Enum `ServerState` added member `PROVISIONING`
  - Enum `ServerState` added member `RESTARTING`
  - Enum `ServerVersion` added member `SEVENTEEN`
  - Model `ServerVersionCapability` added property `supported_features`
  - Enum `SourceType` added member `APSARA_DB_RDS`
  - Enum `SourceType` added member `CRUNCHY_POSTGRE_SQL`
  - Enum `SourceType` added member `DIGITAL_OCEAN_DROPLETS`
  - Enum `SourceType` added member `DIGITAL_OCEAN_POSTGRE_SQL`
  - Enum `SourceType` added member `EDB_ORACLE_SERVER`
  - Enum `SourceType` added member `EDB_POSTGRE_SQL`
  - Enum `SourceType` added member `HEROKU_POSTGRE_SQL`
  - Enum `SourceType` added member `HUAWEI_COMPUTE`
  - Enum `SourceType` added member `HUAWEI_RDS`
  - Enum `SourceType` added member `POSTGRE_SQL_COSMOS_DB`
  - Enum `SourceType` added member `POSTGRE_SQL_FLEXIBLE_SERVER`
  - Enum `SourceType` added member `SUPABASE_POSTGRE_SQL`
  - Enum `StorageType` added member `ULTRA_SSD_LRS`
  - Added model `Cluster`
  - Added model `ConfigTuningRequestParameter`
  - Added model `ImpactRecord`
  - Added model `IndexRecommendationDetails`
  - Added model `IndexRecommendationListResult`
  - Added model `IndexRecommendationResource`
  - Added model `IndexRecommendationResourcePropertiesAnalyzedWorkload`
  - Added model `IndexRecommendationResourcePropertiesImplementationDetails`
  - Added model `NameProperty`
  - Added model `QuotaUsage`
  - Added model `QuotaUsagesListResult`
  - Added enum `RecommendationType`
  - Added enum `RecommendationTypeEnum`
  - Added model `SessionDetailsListResult`
  - Added model `SessionDetailsResource`
  - Added model `SessionResource`
  - Added model `SessionsListResult`
  - Added model `SupportedFeature`
  - Added enum `SupportedFeatureStatusEnum`
  - Added enum `TuningOptionEnum`
  - Added model `TuningOptionsListResult`
  - Added model `TuningOptionsResource`
  - Added operation group `QuotaUsagesOperations`
  - Added operation group `TuningIndexOperations`
  - Added operation group `TuningConfigurationOperations`
  - Added operation group `TuningOptionsOperations`

## 1.1.0 (2025-03-24)

### Features Added

  - Enum `IdentityType` added member `SYSTEM_ASSIGNED`
  - Enum `IdentityType` added member `SYSTEM_ASSIGNED_USER_ASSIGNED`
  - Model `UserAssignedIdentity` added property `principal_id`

## 1.1.0b2 (2024-12-16)

### Features Added

  - Model `ServerForUpdate` added property `cluster`

## 1.1.0b1 (2024-11-04)

### Features Added

  - Client `PostgreSQLManagementClient` added operation group `quota_usages`
  - Client `PostgreSQLManagementClient` added operation group `tuning_options`
  - Model `FlexibleServerCapability` added property `supported_features`
  - Enum `IdentityType` added member `SYSTEM_ASSIGNED`
  - Model `Server` added property `cluster`
  - Model `ServerSkuCapability` added property `supported_features`
  - Model `ServerSkuCapability` added property `security_profile`
  - Enum `ServerVersion` added member `SEVENTEEN`
  - Model `ServerVersionCapability` added property `supported_features`
  - Enum `SourceType` added member `APSARA_DB_RDS`
  - Enum `SourceType` added member `CRUNCHY_POSTGRE_SQL`
  - Enum `SourceType` added member `DIGITAL_OCEAN_DROPLETS`
  - Enum `SourceType` added member `DIGITAL_OCEAN_POSTGRE_SQL`
  - Enum `SourceType` added member `EDB_ORACLE_SERVER`
  - Enum `SourceType` added member `EDB_POSTGRE_SQL`
  - Enum `SourceType` added member `HEROKU_POSTGRE_SQL`
  - Enum `SourceType` added member `HUAWEI_COMPUTE`
  - Enum `SourceType` added member `HUAWEI_RDS`
  - Enum `SourceType` added member `POSTGRE_SQL_COSMOS_DB`
  - Enum `SourceType` added member `POSTGRE_SQL_FLEXIBLE_SERVER`
  - Enum `SourceType` added member `SUPABASE_POSTGRE_SQL`
  - Enum `StorageType` added member `ULTRA_SSD_LRS`
  - Added model `Cluster`
  - Added model `ImpactRecord`
  - Added model `IndexRecommendationDetails`
  - Added model `IndexRecommendationListResult`
  - Added model `IndexRecommendationResource`
  - Added model `IndexRecommendationResourcePropertiesAnalyzedWorkload`
  - Added model `IndexRecommendationResourcePropertiesImplementationDetails`
  - Added model `NameProperty`
  - Added model `QuotaUsage`
  - Added model `QuotaUsagesListResult`
  - Added enum `RecommendationType`
  - Added enum `RecommendationTypeEnum`
  - Added model `SupportedFeature`
  - Added enum `SupportedFeatureStatusEnum`
  - Added enum `TuningOptionEnum`
  - Added model `TuningOptionsListResult`
  - Added model `TuningOptionsResource`

## 1.0.0 (2024-10-11)

### Features Added

  - Enum `Origin` added member `CUSTOMER_ON_DEMAND`
  - Model `ServerForUpdate` added property `administrator_login`
  - Model `BackupsOperations` added method `begin_create`
  - Model `BackupsOperations` added method `begin_delete`
  - Added operation group `LongRunningBackupOperations`
  - Added operation group `LongRunningBackupsOperations`
  - Added operation group `MaintenancesOperations`
  - Added operation group `LogFilesOperations`
  - Added operation group `MigrationsOperations`
  - Added operation group `PrivateEndpointConnectionOperations`
  - Added operation group `VirtualEndpointsOperations`
  - Added operation group `ServerThreatProtectionSettingsOperations`
  - Added operation group `AdvancedThreatProtectionSettingsOperations`
  - Added operation group `LocationBasedCapabilitySetOperations`
  - Added operation group `OperationProgressOperations`
  - Added operation group `OperationResultsOperations`
  - Model `DataEncryption` has a new parameter `geo_backup_encryption_key_status`
  - Model `DataEncryption` has a new parameter `geo_backup_key_uri`
  - Model `DataEncryption` has a new parameter `geo_backup_user_assigned_identity_id`
  - Model `DataEncryption` has a new parameter `primary_encryption_key_status`
  - Model `Storage` has a new parameter `auto_grow`
  - Model `Storage` has a new parameter `iops`
  - Model `Storage` has a new parameter `iops_tier`
  - Model `Storage` has a new parameter `throughput`
  - Model `Storage` has a new parameter `type`
  - Model `Server` has a new parameter `private_endpoint_connections`
  - Model `Server` has a new parameter `replica`
  - Model `ServerForUpdate` has a new parameter `replica`

### Breaking Changes

  - Deleted or renamed client operation group `PostgreSQLManagementClient.quota_usages`
  - Deleted or renamed model `NameProperty`
  - Deleted or renamed model `QuotaUsage`
  - Deleted or renamed model `QuotaUsagesOperations`

## 1.0.0b1 (2024-08-27)

### Other Changes

  - Initial version
