# Release History

## 2.0.0b2 (2026-12-30)

### Features Added

  - Package API versions: Microsoft.Mission: `2026-11-01-preview`.
  - Client `EnclaveMgmtClient` added operation group `catalog_services`
  - Client `EnclaveMgmtClient` added operation group `service_catalog`
  - Model `VirtualEnclavePatchProperties` added property `dns_servers`
  - Model `VirtualEnclaveProperties` added property `dns_servers`
  - Added model `CatalogServiceProperties`
  - Added model `CatalogServiceResource`
  - Added model `ProxyResource`
  - Added model `ServiceCatalogItem`
  - Added model `ServiceCatalogPatchModel`
  - Added model `ServiceCatalogPatchProperties`
  - Added model `ServiceCatalogProperties`
  - Added model `ServiceCatalogResource`
  - Added operation group `CatalogServicesOperations`
  - Added operation group `ServiceCatalogOperations`

## 2.0.0b1 (2026-12-04)

### Features Added

  - Package API versions: Microsoft.Mission: `2026-10-01-preview`.
  - Model `CheckAddressSpaceAvailabilityRequest` added property `address_space`
  - Model `CheckAddressSpaceAvailabilityRequest` added property `prefix_length`
  - Model `CommunityEndpointDestinationRule` added property `direction`
  - Model `CommunityEndpointPatchProperties` added property `sync_to`
  - Model `CommunityEndpointProperties` added property `sync_destination_statuses`
  - Model `CommunityEndpointProperties` added property `sync_from`
  - Model `CommunityEndpointProperties` added property `sync_performed_by`
  - Model `CommunityEndpointProperties` added property `sync_status`
  - Model `CommunityEndpointProperties` added property `sync_to`
  - Model `CommunityPatchProperties` added property `subnet_join_policy_mode`
  - Model `CommunityProperties` added property `subnet_join_policy_mode`
  - Enum `DiagnosticDestination` added member `UNSPECIFIED`
  - Enum `EnclaveConnectionState` added member `DEGRADED`
  - Enum `EnclaveConnectionState` added member `RECONCILING`
  - Enum `ServiceIdentifier` added member `AZURE_LOCAL`
  - Model `SubnetConfiguration` added property `subnet_purpose`
  - Model `VirtualEnclavePatchProperties` added property `address_spaces`
  - Model `VirtualEnclavePatchProperties` added property `subnet_configurations`
  - Model `VirtualEnclaveProperties` added property `address_spaces`
  - Model `VirtualEnclaveProperties` added property `allow_subnet_communication`
  - Model `VirtualEnclaveProperties` added property `computed_address_spaces`
  - Model `VirtualEnclaveProperties` added property `network_name`
  - Model `VirtualEnclaveProperties` added property `subnet_configurations`
  - Added model `AddressSpaceEntry`
  - Added enum `AddressSpaceOwnership`
  - Added enum `ApprovalActionRequestApprovalStatus`
  - Added enum `ApprovalCallbackRequestApprovalStatus`
  - Added enum `ApprovalCallbackRequestResourceRequestAction`
  - Added enum `ApprovalDeletionCallbackRequestResourceRequestAction`
  - Added enum `CommunityPropertiesPolicyOverride`
  - Added model `ComputedAddressSpaceEntry`
  - Added enum `GovernedServiceItemEnforcement`
  - Added enum `GovernedServiceItemOption`
  - Added enum `GovernedServiceItemPolicyAction`
  - Added enum `MaintenanceModeConfigurationModelJustification`
  - Added enum `MaintenanceModeConfigurationModelMode`
  - Added enum `PrincipalType`
  - Added enum `RuleDirection`
  - Added enum `SubnetJoinPolicyMode`
  - Added enum `SubnetPurpose`
  - Added model `SyncDestinationStatus`
  - Added model `SyncPerformedBy`
  - Added enum `SyncStatus`
  - Operation group `CommunityEndpointsOperations` added method `begin_sync`

### Breaking Changes

  - Model `ApprovalActionRequest` changed type of property `approval_status` from `Union[Literal["Approved"], Literal["Rejected"], str]` to `Union[str, ApprovalActionRequestApprovalStatus]`
  - Model `ApprovalCallbackRequest` changed type of property `approval_status` from `Union[Literal["Approved"], Literal["Rejected"], str]` to `Union[str, ApprovalCallbackRequestApprovalStatus]`
  - Model `ApprovalCallbackRequest` changed type of property `resource_request_action` from `Union[Literal["Create"], Literal["Delete"], Literal["Update"], Literal["Reset"], str]` to `Union[str, ApprovalCallbackRequestResourceRequestAction]`
  - Model `ApprovalDeletionCallbackRequest` changed type of property `resource_request_action` from `Union[Literal["Create"], Literal["Delete"], Literal["Update"], str]` to `Union[str, ApprovalDeletionCallbackRequestResourceRequestAction]`
  - Model `CheckAddressSpaceAvailabilityRequest` deleted or renamed its instance variable `enclave_virtual_network`
  - Model `CommunityPatchProperties` changed type of property `policy_override` from `Optional[Union[Literal["Enclave"], Literal["None"], str]]` to `Optional[Union[str, CommunityPropertiesPolicyOverride]]`
  - Model `CommunityProperties` changed type of property `policy_override` from `Optional[Union[Literal["Enclave"], Literal["None"], str]]` to `Optional[Union[str, CommunityPropertiesPolicyOverride]]`
  - Model `GovernedServiceItem` changed type of property `enforcement` from `Optional[Union[Literal["Enabled"], Literal["Disabled"], str]]` to `Optional[Union[str, GovernedServiceItemEnforcement]]`
  - Model `GovernedServiceItem` changed type of property `option` from `Optional[Union[Literal["Allow"], Literal["Deny"], Literal["ExceptionOnly"], Literal["NotApplicable"], str]]` to `Optional[Union[str, GovernedServiceItemOption]]`
  - Model `GovernedServiceItem` changed type of property `policy_action` from `Optional[Union[Literal["AuditOnly"], Literal["Enforce"], Literal["None"], str]]` to `Optional[Union[str, GovernedServiceItemPolicyAction]]`
  - Model `MaintenanceModeConfigurationModel` changed type of property `justification` from `Optional[Union[Literal["Networking"], Literal["Governance"], Literal["Off"], str]]` to `Optional[Union[str, MaintenanceModeConfigurationModelJustification]]`
  - Model `MaintenanceModeConfigurationModel` changed type of property `mode` from `Union[Literal["On"], Literal["CanNotDelete"], Literal["Off"], Literal["General"], Literal["Advanced"], str]` to `Union[str, MaintenanceModeConfigurationModelMode]`
  - Model `MaintenanceModeConfigurationPatchModel` changed type of property `justification` from `Optional[Union[Literal["Networking"], Literal["Governance"], Literal["Off"], str]]` to `Optional[Union[str, MaintenanceModeConfigurationModelJustification]]`
  - Model `MaintenanceModeConfigurationPatchModel` changed type of property `mode` from `Union[Literal["On"], Literal["CanNotDelete"], Literal["Off"], Literal["General"], Literal["Advanced"], str]` to `Union[str, MaintenanceModeConfigurationModelMode]`
  - Model `Principal` changed type of property `type` from `Union[Literal["User"], Literal["Group"], Literal["ServicePrincipal"], str]` to `Union[str, PrincipalType]`
  - Model `VirtualEnclavePatchProperties` deleted or renamed its instance variable `enclave_virtual_network`
  - Model `VirtualEnclaveProperties` deleted or renamed its instance variable `enclave_address_spaces`
  - Model `VirtualEnclaveProperties` deleted or renamed its instance variable `enclave_virtual_network`
  - Deleted or renamed model `EnclaveAddressSpacesModel`
  - Deleted or renamed model `EnclaveVirtualNetworkModel`

## 1.0.0 (2026-08-27)

### Other Changes

  - First GA

## 1.0.0b1 (2026-07-17)

### Other Changes

  - Initial version
