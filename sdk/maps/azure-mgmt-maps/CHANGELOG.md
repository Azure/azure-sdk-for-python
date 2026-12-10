# Release History

## 3.0.0 (2026-12-10)

### Features Added

  - Package API versions: Microsoft.Maps: `2026-12-01`.
  - Client `AzureMapsManagementClient` added parameter `cloud_setting` in method `__init__`
  - Client `AzureMapsManagementClient` added parameter `polling_interval` in method `__init__`
  - Client `AzureMapsManagementClient` added method `send_request`
  - Client `AzureMapsManagementClient` added operation group `operation_status`
  - Client `AzureMapsManagementClient` added operation group `private_endpoint_connections`
  - Client `AzureMapsManagementClient` added operation group `private_link_resources`
  - Model `CustomerManagedKeyEncryptionKeyIdentity` added property `federated_client_id`
  - Model `MapsAccountProperties` added property `locations`
  - Model `MapsAccountProperties` added property `private_endpoint_connections`
  - Model `MapsAccountProperties` added property `public_network_access`
  - Model `MapsAccountUpdateParameters` added property `properties`
  - Model `Resource` added property `system_data`
  - Model `TrackedResource` added property `system_data`
  - Added enum `ActionType`
  - Added model `LocationsItem`
  - Added model `MapsAccountUpdateProperties`
  - Added model `Operation`
  - Added model `OperationStatusResult`
  - Added enum `Origin`
  - Added model `PrivateEndpoint`
  - Added model `PrivateEndpointConnection`
  - Added model `PrivateEndpointConnectionProperties`
  - Added enum `PrivateEndpointConnectionProvisioningState`
  - Added enum `PrivateEndpointServiceConnectionStatus`
  - Added model `PrivateLinkResource`
  - Added model `PrivateLinkResourceProperties`
  - Added model `PrivateLinkServiceConnectionState`
  - Added model `ProxyResource`
  - Added enum `PublicNetworkAccess`
  - Added enum `ResourceProvisioningState`
  - Added model `SkuUpdate`
  - Operation group `AccountsOperations` added method `begin_create_or_update`
  - Operation group `AccountsOperations` added method `begin_delete`
  - Operation group `AccountsOperations` added method `begin_update`
  - Added operation group `OperationStatusOperations`
  - Added operation group `PrivateEndpointConnectionsOperations`
  - Added operation group `PrivateLinkResourcesOperations`

### Breaking Changes

  - Deleted or renamed client operation group `AzureMapsManagementClient.creators`
  - Model `AccountSasParameters` changed type of property `regions` from `list[str]` to `Optional[list[str]]`
  - Model `CorsRules` changed type of property `cors_rules` from `list[CorsRule]` to `Optional[list[CorsRule]]`
  - Model `CustomerManagedKeyEncryption` changed type of property `key_encryption_key_identity` from `CustomerManagedKeyEncryptionKeyIdentity` to `Optional[CustomerManagedKeyEncryptionKeyIdentity]`
  - Model `CustomerManagedKeyEncryption` changed type of property `key_encryption_key_url` from `str` to `Optional[str]`
  - Model `CustomerManagedKeyEncryptionKeyIdentity` changed type of property `delegated_identity_client_id` from `str` to `Optional[str]`
  - Model `CustomerManagedKeyEncryptionKeyIdentity` changed type of property `identity_type` from `Union[str, IdentityType]` to `Optional[Union[str, IdentityType]]`
  - Model `CustomerManagedKeyEncryptionKeyIdentity` changed type of property `user_assigned_identity_resource_id` from `str` to `Optional[str]`
  - Model `Encryption` changed type of property `customer_managed_key_encryption` from `CustomerManagedKeyEncryption` to `Optional[CustomerManagedKeyEncryption]`
  - Model `Encryption` changed type of property `infrastructure_encryption` from `Union[str, InfrastructureEncryption]` to `Optional[Union[str, InfrastructureEncryption]]`
  - Model `ErrorAdditionalInfo` changed type of property `info` from `JSON` to `Optional[Any]`
  - Model `ErrorAdditionalInfo` changed type of property `type` from `str` to `Optional[str]`
  - Model `ErrorDetail` changed type of property `additional_info` from `list[ErrorAdditionalInfo]` to `Optional[list[ErrorAdditionalInfo]]`
  - Model `ErrorDetail` changed type of property `code` from `str` to `Optional[str]`
  - Model `ErrorDetail` changed type of property `details` from `list[ErrorDetail]` to `Optional[list[ErrorDetail]]`
  - Model `ErrorDetail` changed type of property `message` from `str` to `Optional[str]`
  - Model `ErrorDetail` changed type of property `target` from `str` to `Optional[str]`
  - Model `ErrorResponse` changed type of property `error` from `ErrorDetail` to `Optional[ErrorDetail]`
  - Deleted or renamed enum value `Kind.GEN1`
  - Model `ManagedServiceIdentity` changed type of property `principal_id` from `str` to `Optional[str]`
  - Model `ManagedServiceIdentity` changed type of property `tenant_id` from `str` to `Optional[str]`
  - Model `ManagedServiceIdentity` changed type of property `user_assigned_identities` from `dict[str, UserAssignedIdentity]` to `Optional[dict[str, UserAssignedIdentity]]`
  - Model `MapsAccount` changed type of property `identity` from `ManagedServiceIdentity` to `Optional[ManagedServiceIdentity]`
  - Model `MapsAccount` changed type of property `kind` from `Union[str, Kind]` to `Optional[Union[str, Kind]]`
  - Model `MapsAccount` changed type of property `properties` from `MapsAccountProperties` to `Optional[MapsAccountProperties]`
  - Model `MapsAccountKeys` changed type of property `primary_key` from `str` to `Optional[str]`
  - Model `MapsAccountKeys` changed type of property `primary_key_last_updated` from `str` to `Optional[str]`
  - Model `MapsAccountKeys` changed type of property `secondary_key` from `str` to `Optional[str]`
  - Model `MapsAccountKeys` changed type of property `secondary_key_last_updated` from `str` to `Optional[str]`
  - Model `MapsAccountProperties` changed type of property `cors` from `CorsRules` to `Optional[CorsRules]`
  - Model `MapsAccountProperties` changed type of property `disable_local_auth` from `bool` to `Optional[bool]`
  - Model `MapsAccountProperties` changed type of property `encryption` from `Encryption` to `Optional[Encryption]`
  - Model `MapsAccountProperties` changed type of property `linked_resources` from `list[LinkedResource]` to `Optional[list[LinkedResource]]`
  - Model `MapsAccountProperties` changed type of property `provisioning_state` from `str` to `Optional[Union[str, ResourceProvisioningState]]`
  - Model `MapsAccountProperties` changed type of property `unique_id` from `str` to `Optional[str]`
  - Model `MapsAccountSasToken` changed type of property `account_sas_token` from `str` to `Optional[str]`
  - Model `MapsAccountUpdateParameters` deleted or renamed its instance variable `cors`
  - Model `MapsAccountUpdateParameters` deleted or renamed its instance variable `disable_local_auth`
  - Model `MapsAccountUpdateParameters` deleted or renamed its instance variable `encryption`
  - Model `MapsAccountUpdateParameters` deleted or renamed its instance variable `linked_resources`
  - Model `MapsAccountUpdateParameters` deleted or renamed its instance variable `provisioning_state`
  - Model `MapsAccountUpdateParameters` deleted or renamed its instance variable `unique_id`
  - Model `MapsAccountUpdateParameters` changed type of property `identity` from `ManagedServiceIdentity` to `Optional[ManagedServiceIdentity]`
  - Model `MapsAccountUpdateParameters` changed type of property `kind` from `Union[str, Kind]` to `Optional[Union[str, Kind]]`
  - Model `MapsAccountUpdateParameters` changed type of property `sku` from `Sku` to `Optional[SkuUpdate]`
  - Model `MapsAccountUpdateParameters` changed type of property `tags` from `dict[str, str]` to `Optional[dict[str, str]]`
  - Deleted or renamed enum value `Name.S0`
  - Deleted or renamed enum value `Name.S1`
  - Model `OperationDisplay` changed type of property `description` from `str` to `Optional[str]`
  - Model `OperationDisplay` changed type of property `operation` from `str` to `Optional[str]`
  - Model `OperationDisplay` changed type of property `provider` from `str` to `Optional[str]`
  - Model `OperationDisplay` changed type of property `resource` from `str` to `Optional[str]`
  - Model `Resource` changed type of property `id` from `str` to `Optional[str]`
  - Model `Resource` changed type of property `name` from `str` to `Optional[str]`
  - Model `Resource` changed type of property `type` from `str` to `Optional[str]`
  - Model `Sku` changed type of property `tier` from `str` to `Optional[str]`
  - Model `SystemData` changed type of property `created_at` from `datetime` to `Optional[datetime]`
  - Model `SystemData` changed type of property `created_by` from `str` to `Optional[str]`
  - Model `SystemData` changed type of property `created_by_type` from `Union[str, CreatedByType]` to `Optional[Union[str, CreatedByType]]`
  - Model `SystemData` changed type of property `last_modified_at` from `datetime` to `Optional[datetime]`
  - Model `SystemData` changed type of property `last_modified_by` from `str` to `Optional[str]`
  - Model `SystemData` changed type of property `last_modified_by_type` from `Union[str, CreatedByType]` to `Optional[Union[str, CreatedByType]]`
  - Model `TrackedResource` changed type of property `tags` from `dict[str, str]` to `Optional[dict[str, str]]`
  - Model `UserAssignedIdentity` changed type of property `client_id` from `str` to `Optional[str]`
  - Model `UserAssignedIdentity` changed type of property `principal_id` from `str` to `Optional[str]`
  - Deleted or renamed model `Creator`
  - Deleted or renamed model `CreatorList`
  - Deleted or renamed model `CreatorProperties`
  - Deleted or renamed model `CreatorUpdateParameters`
  - Deleted or renamed model `Dimension`
  - Deleted or renamed model `MapsAccounts`
  - Deleted or renamed model `MapsOperations`
  - Deleted or renamed model `MetricSpecification`
  - Deleted or renamed model `OperationDetail`
  - Deleted or renamed model `ServiceSpecification`
  - Deleted or renamed method `AccountsOperations.create_or_update`
  - Deleted or renamed method `AccountsOperations.delete`
  - Deleted or renamed method `AccountsOperations.update`
  - Deleted or renamed method `MapsOperations.list_subscription_operations`
  - Deleted or renamed operation group `CreatorsOperations`
  - Method `MapsOperations.list_operations` changed return type from `AsyncIterable[OperationDetail]` to `AsyncItemPaged[Operation]`
  - Method `MapsOperations.list_operations` changed return type from `Iterable[OperationDetail]` to `ItemPaged[Operation]`

## 3.0.0b1 (2026-04-03)

### Features Added

  - Client `AzureMapsManagementClient` added parameter `cloud_setting` in method `__init__`
  - Client `AzureMapsManagementClient` added method `send_request`
  - Client `AzureMapsManagementClient` added operation group `private_link_resources`
  - Client `AzureMapsManagementClient` added operation group `private_endpoint_connections`
  - Client `AzureMapsManagementClient` added operation group `operation_result`
  - Client `AzureMapsManagementClient` added operation group `operation_status`
  - Model `CreatorProperties` added property `total_storage_unit_size_in_bytes`
  - Model `CreatorProperties` added property `consumed_storage_unit_size_in_bytes`
  - Model `CustomerManagedKeyEncryptionKeyIdentity` added property `federated_client_id`
  - Model `MapsAccountProperties` added property `locations`
  - Model `MapsAccountProperties` added property `private_endpoint_connections`
  - Model `MapsAccountProperties` added property `public_network_access`
  - Model `Resource` added property `system_data`
  - Model `TrackedResource` added property `system_data`
  - Added enum `ActionType`
  - Added model `LocationsItem`
  - Added model `Operation`
  - Added model `OperationStatusResult`
  - Added enum `Origin`
  - Added model `PrivateEndpoint`
  - Added model `PrivateEndpointConnection`
  - Added model `PrivateEndpointConnectionProperties`
  - Added enum `PrivateEndpointConnectionProvisioningState`
  - Added enum `PrivateEndpointServiceConnectionStatus`
  - Added model `PrivateLinkResource`
  - Added model `PrivateLinkResourceProperties`
  - Added model `PrivateLinkServiceConnectionState`
  - Added model `ProxyResource`
  - Added enum `PublicNetworkAccess`
  - Added operation group `OperationResultOperations`
  - Added operation group `OperationStatusOperations`
  - Added operation group `PrivateEndpointConnectionsOperations`
  - Added operation group `PrivateLinkResourcesOperations`

### Breaking Changes

  - This version introduces new hybrid models which have dual dictionary and model nature. Please follow https://aka.ms/azsdk/python/migrate/hybrid-models for migration.
  - Model `CreatorUpdateParameters` moved instance variable `provisioning_state` and `storage_units` under property `properties` whose type is `CreatorProperties`
  - Deleted or renamed enum value `Kind.GEN1`
  - Model `MapsAccountUpdateParameters` moved instance variable `unique_id`, `disable_local_auth`, `provisioning_state`, `linked_resources`, `cors` and `encryption` under property `properties` whose type is `MapsAccountProperties`
  - Deleted or renamed enum value `Name.S0`
  - Deleted or renamed enum value `Name.S1`
  - Deleted or renamed model `Dimension`
  - Deleted or renamed model `MetricSpecification`
  - Deleted or renamed model `OperationDetail`
  - Deleted or renamed model `ServiceSpecification`
  - Deleted or renamed method `MapsOperations.list_subscription_operations`

### Other Changes

  - Deleted model `CreatorList`/`MapsAccounts`/`MapsOperations` which actually were not used by SDK users

## 2.1.0 (2023-09-11)

### Features Added

  - Added operation AccountsOperations.list_sas
  - Added operation MapsOperations.list_subscription_operations
  - Model Creator has a new parameter system_data
  - Model Dimension has a new parameter internal_metric_name
  - Model Dimension has a new parameter internal_name
  - Model Dimension has a new parameter source_mdm_namespace
  - Model Dimension has a new parameter to_be_exported_to_shoebox
  - Model MapsAccount has a new parameter identity
  - Model MapsAccountProperties has a new parameter cors
  - Model MapsAccountProperties has a new parameter encryption
  - Model MapsAccountProperties has a new parameter linked_resources
  - Model MapsAccountUpdateParameters has a new parameter cors
  - Model MapsAccountUpdateParameters has a new parameter encryption
  - Model MapsAccountUpdateParameters has a new parameter identity
  - Model MapsAccountUpdateParameters has a new parameter linked_resources
  - Model MetricSpecification has a new parameter internal_metric_name
  - Model MetricSpecification has a new parameter lock_aggregation_type
  - Model MetricSpecification has a new parameter source_mdm_account
  - Model MetricSpecification has a new parameter source_mdm_namespace
  - Model MetricSpecification has a new parameter supported_aggregation_types

## 2.1.0b1 (2022-11-01)

### Features Added

  - Added operation AccountsOperations.list_sas
  - Added operation MapsOperations.list_subscription_operations
  - Model Creator has a new parameter system_data
  - Model Dimension has a new parameter internal_metric_name
  - Model Dimension has a new parameter internal_name
  - Model Dimension has a new parameter source_mdm_namespace
  - Model Dimension has a new parameter to_be_exported_to_shoebox
  - Model MapsAccount has a new parameter identity
  - Model MapsAccountProperties has a new parameter cors
  - Model MapsAccountProperties has a new parameter linked_resources
  - Model MapsAccountUpdateParameters has a new parameter cors
  - Model MapsAccountUpdateParameters has a new parameter identity
  - Model MapsAccountUpdateParameters has a new parameter linked_resources
  - Model MetricSpecification has a new parameter internal_metric_name
  - Model MetricSpecification has a new parameter source_mdm_account

## 2.0.0 (2021-05-08)

**Features**

  - Model CreatorUpdateParameters has a new parameter storage_units
  - Model CreatorUpdateParameters has a new parameter provisioning_state
  - Model MapsOperations has a new parameter next_link
  - Model CreatorList has a new parameter next_link
  - Model MapsAccountKeys has a new parameter secondary_key_last_updated
  - Model MapsAccountKeys has a new parameter primary_key_last_updated
  - Model MapsAccount has a new parameter kind
  - Model MapsAccounts has a new parameter next_link

**Breaking changes**

  - Operation AccountsOperations.create_or_update has a new signature
  - Operation CreatorsOperations.create_or_update has a new signature
  - Parameter properties of model Creator is now required
  - Parameter sku of model MapsAccount is now required
  - Model CreatorProperties has a new required parameter storage_units
  - Model MapsAccountKeys no longer has parameter id
  - Model MapsAccountUpdateParameters has a new signature
  - Model MapsAccountProperties has a new signature
  - Removed operation group PrivateAtlasesOperations

## 1.0.0 (2021-04-23)

- GA release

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

## 0.1.0 (2018-05-07)

  - Initial Release
