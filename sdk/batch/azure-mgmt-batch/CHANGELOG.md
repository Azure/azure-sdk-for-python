# Release History

## 20.1.0b1 (2026-12-11)

tool can't generate changelog for this release, please update manually.

### Features Added

  - Package API versions: Microsoft.Batch: `2026-10-01`.

## 20.0.0 (2026-12-01)

### Features Added

  - Model `PoolProperties` added property `vm_sku_profile`
  - Model `VirtualMachineConfiguration` added property `hardware_profile`
  - Model `VirtualMachineConfiguration` added property `placement`
  - Model `VirtualMachineConfiguration` added property `resiliency_policy`
  - Added model `DeploymentConfigurationPatch`
  - Added model `HardwareProfile`
  - Added model `MaxInstancePercentPerZonePolicy`
  - Added model `MaxInstancePercentPerZonePolicyPatch`
  - Added model `Placement`
  - Added model `PlacementPatch`
  - Added model `PoolPatch`
  - Added model `PoolPatchProperties`
  - Added enum `RequestedComputeNodeDeallocationOption`
  - Added model `ResiliencyPolicy`
  - Added model `ResiliencyPolicyPatch`
  - Added model `TrackedResource`
  - Added model `VirtualMachineConfigurationPatch`
  - Added enum `VirtualMachineSkuAllocationStrategy`
  - Added model `VirtualMachineSkuProfile`
  - Added model `VirtualMachineSkuProfileVmSize`
  - Added model `VmSizeProperties`
  - Added model `ZoneAllocationPolicy`
  - Added model `ZoneAllocationPolicyPatch`
  - Added enum `ZonePlacementPolicyType`

### Breaking Changes

  - Python 3.9 is no longer supported. Python 3.10 or later is required.
  - `FixedScaleSettings.node_deallocation_option` now uses `RequestedComputeNodeDeallocationOption`, which no longer includes `RetainedData`. The service no longer accepts `RetainedData` in resize requests with API version `2026-10-01`.
  - Deleted or renamed enum value `AuthenticationMode.TASK_AUTHENTICATION_TOKEN`
  - Method `PoolOperations.update` changed type of its parameter `parameters` from `Pool` to `PoolPatch`

### Other Changes

  - Deleted model `AzureResource` which actually were not used by SDK users

## 19.0.0 (2026-02-27)

### Features Added

  - Model `BatchManagementClient` added parameter `cloud_setting` in method `__init__`
  - Client `BatchManagementClient` added method `send_request`
  - Model `Application` added property `system_data`
  - Model `ApplicationPackage` added property `system_data`
  - Model `AzureResource` added property `system_data`
  - Model `BatchAccount` added property `system_data`
  - Model `BatchAccountCreateParameters` added property `properties`
  - Model `BatchAccountUpdateParameters` added property `properties`
  - Model `CheckNameAvailabilityParameters` added property `type`
  - Model `DataDisk` added property `managed_disk`
  - Model `DetectorResponse` added property `system_data`
  - Model `DiskEncryptionConfiguration` added property `customer_managed_key`
  - Model `IPRule` added property `action`
  - Model `ManagedDisk` added property `disk_encryption_set`
  - Model `Pool` added property `system_data`
  - Model `PrivateEndpointConnection` added property `system_data`
  - Model `PrivateLinkResource` added property `system_data`
  - Model `PublicIPAddressConfiguration` added property `ip_families`
  - Model `PublicIPAddressConfiguration` added property `ip_tags`
  - Enum `SecurityEncryptionTypes` added member `DISK_WITH_VM_GUEST_STATE`
  - Model `SecurityProfile` added property `proxy_agent_settings`
  - Model `TaskSchedulingPolicy` added property `job_default_order`
  - Model `VMDiskSecurityProfile` added property `disk_encryption_set`
  - Added model `AccessRulePropertiesSubscription`
  - Added model `BatchAccountCreateProperties`
  - Added model `BatchAccountUpdateProperties`
  - Added model `CloudError`
  - Added enum `DiffDiskPlacement`
  - Added model `DiskCustomerManagedKey`
  - Added model `DiskEncryptionSetParameters`
  - Added model `HostEndpointSettings`
  - Added enum `HostEndpointSettingsModeTypes`
  - Added enum `IPFamily`
  - Added enum `IPRuleAction`
  - Added model `IPTag`
  - Added enum `JobDefaultOrder`
  - Added model `ProxyAgentSettings`
  - Added enum `ResourceType`

### Breaking Changes

  - This version introduces new hybrid models which have dual dictionary and model nature. Please follow https://aka.ms/azsdk/python/migrate/hybrid-models for migration.
  - For the method breakings, please refer to https://aka.ms/azsdk/python/migrate/operations for migration.
  - Model `BatchAccountCreateParameters` moved instance variable `auto_storage`, `pool_allocation_mode`, `key_vault_reference`, `public_network_access`, `network_profile`, `encryption` and `allowed_authentication_modes` under property `properties`
  - Model `BatchAccountUpdateParameters` moved instance variable `auto_storage`, `encryption`, `allowed_authentication_modes`, `public_network_access` and `network_profile` under property `properties`
  - Model `DataDisk` deleted or renamed its instance variable `storage_account_type`
  - Deleted or renamed model `AzureProxyResource`
  - Deleted or renamed model `Certificate`
  - Deleted or renamed model `CertificateBaseProperties`
  - Deleted or renamed model `CertificateCreateOrUpdateParameters`
  - Deleted or renamed model `CertificateCreateOrUpdateProperties`
  - Deleted or renamed model `CertificateFormat`
  - Deleted or renamed model `CertificateProperties`
  - Deleted or renamed model `CertificateProvisioningState`
  - Deleted or renamed model `CertificateReference`
  - Deleted or renamed model `CertificateStoreLocation`
  - Deleted or renamed model `CertificateVisibility`
  - Deleted or renamed model `DeleteCertificateError`
  - Deleted or renamed model `NodeCommunicationMode`
  - Method `ApplicationOperations.list` changed its parameter `maxresults` from `positional_or_keyword` to `keyword_only`
  - Method `ApplicationPackageOperations.list` changed its parameter `maxresults` from `positional_or_keyword` to `keyword_only`
  - Method `LocationOperations.list_supported_virtual_machine_skus` changed its parameter `maxresults` from `positional_or_keyword` to `keyword_only`
  - Method `PrivateEndpointConnectionOperations.list_by_batch_account` changed its parameter `maxresults` from `positional_or_keyword` to `keyword_only`
  - Method `PrivateLinkResourceOperations.list_by_batch_account` changed its parameter `maxresults` from `positional_or_keyword` to `keyword_only`
  - Method `PoolOperations.create` replaced positional_or_keyword parameters `if_match`/`if_none_match` to keyword_only parameters `etag`/`match_condition`
  - Method `PoolOperations.list_by_batch_account` changed its parameter `maxresults`/`select` from `positional_or_keyword` to `keyword_only`
  - Method `PoolOperations.update` replaced positional_or_keyword parameter `if_match` to keyword_only parameter `etag`/`match_condition`
  - Method `PrivateEndpointConnectionOperations.begin_update` replaced positional_or_keyword parameter `if_match` to keyword_only parameter `etag`/`match_condition`
  - Deleted or renamed operation group `CertificateOperations`

### Other Changes

  - Deleted model `AccessRulePropertiesSubscriptionsItem`/`ListApplicationPackagesResult`/`ListApplicationsResult`/`ListCertificatesResult`/`ListPoolsResult`/`ListPrivateEndpointConnectionsResult`/`ListPrivateLinkResourcesResult`/`SupportedSkusResult`/`OutboundEnvironmentEndpointCollection` which actually were not used by SDK users

## 18.0.0 (2024-09-25)

### Features Added

  - Client `BatchManagementClient` added operation group `network_security_perimeter`
  - Model `Application` added parameter `tags` in method `__init__`
  - Model `ApplicationPackage` added parameter `tags` in method `__init__`
  - Model `Certificate` added parameter `tags` in method `__init__`
  - Model `CertificateCreateOrUpdateParameters` added parameter `tags` in method `__init__`
  - Model `DetectorResponse` added parameter `tags` in method `__init__`
  - Model `ImageReference` added property `shared_gallery_image_id`
  - Model `ImageReference` added property `community_gallery_image_id`
  - Model `ManagedDisk` added property `security_profile`
  - Model `Pool` added parameter `tags` in method `__init__`
  - Model `PrivateEndpointConnection` added parameter `tags` in method `__init__`
  - Model `PrivateLinkResource` added parameter `tags` in method `__init__`
  - Model `ProxyResource` added property `system_data`
  - Model `ProxyResource` added property `additional_properties`
  - Enum `PublicNetworkAccessType` added member `SECURED_BY_PERIMETER`
  - Model `Resource` added property `system_data`
  - Model `TaskContainerSettings` added property `container_host_batch_bind_mounts`
  - Added model `AccessRule`
  - Added enum `AccessRuleDirection`
  - Added model `AccessRuleProperties`
  - Added model `AccessRulePropertiesSubscriptionsItem`
  - Added model `AzureProxyResource`
  - Added model `AzureResource`
  - Added model `ContainerHostBatchBindMountEntry`
  - Added enum `ContainerHostDataPath`
  - Added enum `CreatedByType`
  - Added model `ErrorAdditionalInfo`
  - Added model `ErrorDetail`
  - Added model `ErrorResponse`
  - Added enum `IssueType`
  - Added model `NetworkSecurityPerimeter`
  - Added model `NetworkSecurityPerimeterConfiguration`
  - Added model `NetworkSecurityPerimeterConfigurationListResult`
  - Added model `NetworkSecurityPerimeterConfigurationProperties`
  - Added enum `NetworkSecurityPerimeterConfigurationProvisioningState`
  - Added model `NetworkSecurityProfile`
  - Added model `ProvisioningIssue`
  - Added model `ProvisioningIssueProperties`
  - Added model `ResourceAssociation`
  - Added enum `ResourceAssociationAccessMode`
  - Added enum `SecurityEncryptionTypes`
  - Added enum `SecurityTypes`
  - Added enum `Severity`
  - Added model `SystemData`
  - Added model `VMDiskSecurityProfile`
  - Added model `NetworkSecurityPerimeterOperations`

### Breaking Changes

  - Model `DeploymentConfiguration` deleted or renamed its instance variable `cloud_service_configuration`
  - Model `ProxyResource` deleted or renamed its instance variable `etag`
  - Model `Resource` deleted or renamed its instance variable `location`
  - Model `Resource` deleted or renamed its instance variable `tags`
  - Deleted or renamed model `CloudServiceConfiguration`
  - Deleted or renamed method `LocationOperations.list_supported_cloud_service_skus`

## 17.3.0 (2024-03-19)

### Features Added

  - Model Pool has a new parameter upgrade_policy
  - Model SupportedSku has a new parameter batch_support_end_of_life

## 17.2.0 (2023-12-18)

### Features Added

  - Model OSDisk has a new parameter caching
  - Model OSDisk has a new parameter disk_size_gb
  - Model OSDisk has a new parameter managed_disk
  - Model OSDisk has a new parameter write_accelerator_enabled
  - Model Pool has a new parameter resource_tags
  - Model VirtualMachineConfiguration has a new parameter security_profile
  - Model VirtualMachineConfiguration has a new parameter service_artifact_reference

## 17.1.0 (2023-07-21)

### Features Added

  - Model NetworkConfiguration has a new parameter enable_accelerated_networking
  - Model VMExtension has a new parameter enable_automatic_upgrade
  - Model ContainerConfiguration allows two possible values: `dockerCompatible` and `criCompatible` instead of fixed value `dockerCompatible`

## 17.0.0 (2022-11-23)

### Features Added

  - Model NetworkConfiguration has a new parameter dynamic_vnet_assignment_scope
  - Model Pool has a new parameter current_node_communication_mode
  - Model Pool has a new parameter target_node_communication_mode
  - Model PrivateLinkServiceConnectionState has a new parameter actions_required

### Breaking Changes

  - Model CIFSMountConfiguration has a new required parameter user_name
  - Model CIFSMountConfiguration no longer has parameter username
  - Model NetworkConfiguration no longer has parameter dynamic_v_net_assignment_scope
  - Model PrivateLinkServiceConnectionState no longer has parameter action_required

## 16.2.0 (2022-06-06)

**Features**

  - Added operation PrivateEndpointConnectionOperations.begin_delete
  - Model BatchAccount has a new parameter network_profile
  - Model BatchAccount has a new parameter node_management_endpoint
  - Model BatchAccountCreateParameters has a new parameter network_profile
  - Model BatchAccountUpdateParameters has a new parameter network_profile
  - Model BatchAccountUpdateParameters has a new parameter public_network_access
  - Model PrivateEndpointConnection has a new parameter group_ids

## 16.1.0 (2022-02-24)

**Features**

  - Added operation BatchAccountOperations.get_detector
  - Added operation BatchAccountOperations.list_detectors
  - Model NetworkConfiguration has a new parameter dynamic_v_net_assignment_scope

## 16.0.0 (2021-07-30)

**Features**

  - Model BatchAccount has a new parameter allowed_authentication_modes
  - Model AutoStorageBaseProperties has a new parameter node_identity_reference
  - Model AutoStorageBaseProperties has a new parameter authentication_mode
  - Model AzureBlobFileSystemConfiguration has a new parameter identity_reference
  - Model BatchAccountUpdateParameters has a new parameter allowed_authentication_modes
  - Model ContainerRegistry has a new parameter identity_reference
  - Model Operation has a new parameter is_data_action
  - Model BatchAccountCreateParameters has a new parameter allowed_authentication_modes
  - Model AutoStorageProperties has a new parameter node_identity_reference
  - Model AutoStorageProperties has a new parameter authentication_mode
  - Model ResourceFile has a new parameter identity_reference
  - Model VirtualMachineConfiguration has a new parameter os_disk
  - Added operation BatchAccountOperations.list_outbound_network_dependencies_endpoints
  - Added operation LocationOperations.list_supported_cloud_service_skus
  - Added operation LocationOperations.list_supported_virtual_machine_skus

**Breaking changes**

  - Rename `BatchManagement` to `BatchManagementClient`

## 15.0.0 (2021-02-01)

- Fix changelog

## 15.0.0b1 (2021-01-28)

**Features**

  - Added new extensions property to VirtualMachineConfiguration on pools to specify virtual machine extensions for nodes
  - Added the ability to specify availability zones using a new property node_placement_configuration on VirtualMachineConfiguration
  - Added a new identity property on Pool to specify a managed identity
  - Added a new user_assigned_identities on BatchAccountIdentity to specify a user managed identity
  - Added certificate operation method PoolOperations.create
  - Added certificate operation method CertificateOperations.create

**Breaking changes**

  - Removed certificate operation method PoolOperations.begin_create. Certificate operations are not long running operations so this was incorrect.
  - Removed certificate operation method CertificateOperations.begin_create. Certificate operations are not long running operations so this was incorrect.

## 14.0.0 (2020-12-22)

- GA release

## 14.0.0b1 (2020-10-23)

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

## 9.0.0 (2020-05-29)
### REST API version
- This version targets REST API version 2020-05-01.

### Features
- Added ability to access the Batch DataPlane API without needing a public DNS entry for the account via the new `public_network_access` property on `BatchAccount`.
- Added new `PrivateLinkResource` and `PrivateEndpointConnection` resource types. These are both only used when the `public_network_access` property on `BatchAccount` is set to `Disabled`.
  - When `public_network_access` is set to `Disabled` a new `PrivateLinkResource` is visible in that account, which can be used to connect to the account using an ARM Private Endpoint in your VNET.
- Added ability to encrypt `ComputeNode` disk drives using the new `disk_encryption_configuration` property of `VirtualMachineConfiguration`.
- **[Breaking]** The `id` property of `ImageReference` can now only refer to a Shared Image Gallery image.
- **[Breaking]** Pools can now be provisioned without a public IP using the new `public_ip_configuration` property of `NetworkConfiguration`.
  - The `public_ips` property of `NetworkConfiguration` has moved in to `PublicIPAddressConfiguration` as well. This property can only be specified if `IPAddressProvisioningType` is `UserManaged`.
- Adds a new property `identity` of type `BatchAccountIdentity` to `BatchAccount`. This can be used to configure how customer data is encrypted inside the Batch account.
    - This new property is configurable at  the account level on create and update through a new `identity` property on `BatchAccountCreateParameters` and `BatchAccountUpdateParameters`

### Fixes
- [Breaking] Move tags from being an argument on create and update pool parameters to being a part of `BatchAccountCreateParameters` and `BatchAccountUpdateParameters` to properly reflect the REST API

## 8.0.1 (2020-05-26) [Deprecated]
### Notices
- This version targeted an invalid REST API. This version does not honor the associated REST API contract.

### Bugfixes
- Fix issues in PrivateEndpointConnection get and update methods due to mistakes in the Swagger specification causing validation to fail. It is advised to use version 9+ to make use of the features added in this version.

## 8.0.0 (2020-04-10) [Deprecated]
### Notices
- This version targeted an invalid REST API. Currently the PrivateEndpoint get() and update() functions do not function correctly. It is advised to use version 9+ to make use of the features added in this version.

### REST API version
- This version targets REST API version 2020-03-01.

### Features
- Added ability to access the Batch DataPlane API without needing a public DNS entry for the account via the new `public_network_access` property on `BatchAccount`.
- Added new `PrivateLinkResource` and `PrivateEndpointConnection` resource types. These are both only used when the `public_network_access` property on `BatchAccount` is set to `Disabled`.
  - When `public_network_access` is set to `Disabled` a new `PrivateLinkResource` is visible in that account, which can be used to connect to the account using an ARM Private Endpoint in your VNET.
- Added ability to encrypt `ComputeNode` disk drives using the new `disk_encryption_configuration` property of `VirtualMachineConfiguration`.
- **[Breaking]** The `id` property of `ImageReference` can now only refer to a Shared Image Gallery image.
- **[Breaking]** Pools can now be provisioned without a public IP using the new `public_ip_configuration` property of `NetworkConfiguration`.
  - The `public_ips` property of `NetworkConfiguration` has moved in to `PublicIPAddressConfiguration` as well. This property can only be specified if `IPAddressProvisioningType` is `UserManaged`.


## 7.0.0 (2019-08-05)

  - Added ability to specify a collection of public IPs on
    `NetworkConfiguration` via the new `public_ips` property. This
    guarantees nodes in the Pool will have an IP from the list user
    provided IPs.
  - Added ability to mount remote file-systems on each node of a pool
    via the `mount_configuration` property on `Pool`.
  - Shared Image Gallery images can now be specified on the `id`
    property of `ImageReference` by referencing the image via its ARM
    ID.
  - **[Breaking]** When not specified, the default value for
    `wait_for_success` on `StartTask` is now `True` (was
    `False`).
  - **[Breaking]** When not specified, the default value for `scope`
    on `AutoUserSpecification` is now always `Pool` (was `Task` on
    Windows nodes, `Pool` on Linux nodes).
  - **Breaking** Model signatures are now using only keywords-arguments
    syntax. Each positional argument must be rewritten as a keyword
    argument.
  - Enum types now use the "str" mixin (class AzureEnum(str, Enum)) to
    improve the behavior when unrecognized enum values are encountered.

## 6.0.0 (2019-01-14)

  -   - **[Breaking]** ResourceFile improvements

          - Added the ability specify an entire Azure Storage container
            in `ResourceFile`.

          - A new property `HttpUrl` replaces `BlobSource`. This can
            be any HTTP URL. Previously, this had to be an Azure Blob
            Storage URL.

          -   - When constructing a `ResourceFile` you can now choose
                from one of the following options:

                  - `HttpUrl`: Specify an HTTP URL pointing to a
                    specific file to download.
                  - `StorageContainerUrl`: Specify an Azure Storage
                    container URL. All blobs matching the `BlobPrefix`
                    in the Storage container will be downloaded.
                  - `AutoStorageContainerName`: Specify the name of a
                    container in the Batch registered auto-storage
                    account. All blobs matching the `BlobPrefix` in
                    the Storage container will be downloaded.

  - **[Breaking]** Removed `OSDisk` property from
    `VirtualMachineConfiguration`. This property is no longer
    supported.

  - **[Breaking]** `Application` no longer has a `Packages`
    property, instead the packages can be retrieved via the new
    `ApplicationPackage.List` API.

  - **[Breaking]** `TargetOsVersion` is now `OsVersion`, and
    `CurrentOsVersion` is no longer supported on
    `CloudServiceConfiguration`.

  - Added support on Windows pools for creating users with a specific
    login mode (either `Batch` or `Interactive`) via
    `WindowsUserConfiguration.LoginMode`.

  - Added support for `ContainerConfiguration` when creating a pool.

## 5.0.1 (2018-05-25)

**Bugfixes**

  - Compatibility of the sdist with wheel 0.31.0
  - msrestazure dependency version range

## 5.0.0 (2017-11-13)

  - Batch Pools are now ARM resources that can be created, updated and
    managed using the new client.PoolOperations.
  - Batch Certificates are now ARM resources that can be created,
    updated and managed using the new client.CertificateOperations.

## 4.1.0 (2017-07-24)

  - New operation to check the availability and validity of a Batch
    account name.

## 4.0.0 (2017-05-10)

  - New operation to list the operations available for the
    Microsoft.Batch provider, includes new `Operation` and
    `OperationDisplay` models.
  - Renamed `AddApplicationParameters` to
    `ApplicationCreateParameters`.
  - Renamed `UpdateApplicationParameters` to
    `ApplicationUpdateParameters`.
  - Removed `core_quota` attribute from `BatchAccount` object, now
    replaced by separate `dedicated_core_quota` and
    `low_priority_core_quota`.
  - `BatchAccountKeys` object now has additional `account_name`
    attribute.

## 3.0.1 (2017-04-19)

  - This wheel package is now built with the azure wheel extension

## 3.0.0 (2017-03-07)

  - Updated `BatchAccount` model - support for pool allocation in the
    user's subscription.
  - Updated `BatchAccount` model - support for referencing an Azure
    Key Vault for accounts created with a pool allocation mode of
    UserSubscription.
  - Updated `BatchAccount` model - properties are now read only.
  - Updated `ApplicationPackage` model - properties are now read only.
  - Updated `BatchAccountKeys` model - properties are now read only.
  - Updated `BatchLocationQuota` model - properties are now read only.

## 2.0.0 (2016-10-04)

  - Renamed `AccountResource` to `BatchAccount`.
  - Renamed `AccountOperations` to `BatchAccountOperations`. The
    `IBatchManagementClient.Account` property was also renamed to
    `IBatchManagementClient.BatchAccount`.
  - Split `Application` and `ApplicationPackage` operations up into
    two separate operation groups.
  - Updated `Application` and `ApplicationPackage` methods to use
    the standard `Create`, `Delete`, `Update` syntax. For example
    creating an `Application` is done via
    `ApplicationOperations.Create`.
  - Renamed `SubscriptionOperations` to `LocationOperations` and
    changed `SubscriptionOperations.GetSubscriptionQuotas` to be
    `LocationOperations.GetQuotas`.
  - This version targets REST API version 2015-12-01.

## 1.0.0 (2016-08-09)

  - Initial Release
