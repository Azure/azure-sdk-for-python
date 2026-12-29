# Release History

## 1.0.0b3 (2026-12-03)

### Features Added

  - Package API versions: Microsoft.Compute.WorkloadManager: `2026-11-01-preview`.
  - Enum `CapabilityKind` added member `POD_SNAPSHOT_RESTORE`
  - Model `CapabilityProperties` added property `message`
  - Model `CapabilityProperties` added property `settings`
  - Model `CapabilityProperties` added property `state`
  - Model `CapabilityUpdateProperties` added property `settings`
  - Enum `EgressMode` added member `SERVICE_MANAGED`
  - Model `ManagedRuntimeBindingProperties` added property `message`
  - Model `ManagedRuntimeBindingProperties` added property `ownership`
  - Model `ManagedRuntimeBindingProperties` added property `state`
  - Model `ReferencedRuntimeBindingProperties` added property `message`
  - Model `ReferencedRuntimeBindingProperties` added property `ownership`
  - Model `ReferencedRuntimeBindingProperties` added property `state`
  - Model `RuntimeBindingProperties` added property `message`
  - Model `RuntimeBindingProperties` added property `ownership`
  - Model `RuntimeBindingProperties` added property `state`
  - Model `RuntimeLinkProperties` added property `message`
  - Model `RuntimeLinkProperties` added property `state`
  - Model `RuntimeLinkProperties` added property `subnet_resource_id`
  - Model `WorkloadSpace` added property `identity`
  - Model `WorkloadSpaceProperties` added property `operation_status`
  - Model `WorkloadSpaceProperties` added property `state`
  - Model `WorkloadSpaceUpdate` added property `identity`
  - Added model `AggregateOperationStatus`
  - Added model `CapabilityDependencyStatus`
  - Added model `CapabilitySetting`
  - Added enum `CapabilityState`
  - Added enum `DependencyState`
  - Added model `DependencyStatus`
  - Added model `ProxyResource`
  - Added enum `RuntimeOwnership`
  - Added enum `RuntimeState`
  - Added model `SystemAssignedServiceIdentity`
  - Added enum `SystemAssignedServiceIdentityType`
  - Added enum `WorkloadSpaceState`

### Breaking Changes

  - Model `Capability` deleted or renamed its instance variable `location`
  - Model `Capability` deleted or renamed its instance variable `tags`
  - `Capability.kind` is now required.
  - `Capability.properties` is now required.
  - Model `CapabilityProperties` deleted or renamed its instance variable `effective_version`
  - Model `CapabilityProperties` changed type of property `version_policy` from `Union[str, VersionPolicy]` to `Optional[Union[str, VersionPolicy]]`
  - Model `CapabilityUpdate` deleted or renamed its instance variable `tags`
  - Model `RuntimeBinding` deleted or renamed its instance variable `location`
  - Model `RuntimeBinding` deleted or renamed its instance variable `tags`
  - `RuntimeBinding.kind` is now required.
  - `RuntimeBinding.properties` is now required.
  - Model `RuntimeBindingUpdate` deleted or renamed its instance variable `tags`
  - `RuntimeIdentityProfile.execution_identity` is now required.
  - Model `RuntimeLink` deleted or renamed its instance variable `location`
  - Model `RuntimeLink` deleted or renamed its instance variable `tags`
  - `RuntimeLink.properties` is now required.
  - Model `RuntimeLinkUpdate` deleted or renamed its instance variable `tags`

## 1.0.0b2 (2026-09-28)

### Breaking Changes

  - Renamed client `WorkloadManagerClient` to `ComputeWorkloadManagerMgmtClient`

## 1.0.0b1 (2026-09-23)

### Other Changes

  - Initial version
