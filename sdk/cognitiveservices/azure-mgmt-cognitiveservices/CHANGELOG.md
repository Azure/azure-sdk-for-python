# Release History

## 15.1.0b2 (2026-12-17)

tool can't generate changelog for this release, please update manually.

### Features Added

  - Package API versions: Microsoft.CognitiveServices: `2026-11-15-preview`.

## 15.1.0b1 (2026-11-16)

### Features Added

  - Client `CognitiveServicesManagementClient` added operation group `account_cost_controls`
  - Client `CognitiveServicesManagementClient` added operation group `adapter_deployments`
  - Client `CognitiveServicesManagementClient` added operation group `arc_deployments`
  - Client `CognitiveServicesManagementClient` added operation group `attached_aks_clusters`
  - Client `CognitiveServicesManagementClient` added operation group `compute_operations`
  - Client `CognitiveServicesManagementClient` added operation group `computes`
  - Client `CognitiveServicesManagementClient` added operation group `managed_compute_deployments`
  - Client `CognitiveServicesManagementClient` added operation group `managed_compute_usages_operation_group`
  - Client `CognitiveServicesManagementClient` added operation group `project_cost_controls`
  - Client `CognitiveServicesManagementClient` added operation group `rai_bindings`
  - Client `CognitiveServicesManagementClient` added operation group `rai_regos`
  - Client `CognitiveServicesManagementClient` added operation group `workbenches`
  - Model `AccountProperties` added property `agent_hosting_configurations`
  - Model `AccountProperties` added property `capability_settings`
  - Model `AccountProperties` added property `cost_control_connections`
  - Model `AccountProperties` added property `foundry_auto_upgrade`
  - Enum `ConnectionCategory` added member `OPEN_API`
  - Model `DeploymentProperties` added property `speculative_decoding`
  - Model `ProjectProperties` added property `capability_settings`
  - Model `ProjectProperties` added property `tool_controls`
  - Enum `ProvisioningState` added member `EXTENSION_UNREACHABLE`
  - Enum `RaiPolicyContentSource` added member `AGENT_SHUTDOWN`
  - Enum `RaiPolicyContentSource` added member `AGENT_STARTUP`
  - Enum `RaiPolicyContentSource` added member `POST_MODEL_CALL`
  - Enum `RaiPolicyContentSource` added member `PRE_MODEL_CALL`
  - Model `RaiPolicyProperties` added property `acs`
  - Model `RaiPolicyProperties` added property `acs_regos`
  - Model `RaiPolicyProperties` added property `custom_external_safety_providers`
  - Model `RaiPolicyProperties` added property `format`
  - Added model `AccountCostControl`
  - Added model `AdapterDeployment`
  - Added model `AdapterDeploymentLastOperation`
  - Added enum `AdapterDeploymentOperationState`
  - Added enum `AdapterDeploymentOperationType`
  - Added model `AdapterDeploymentProperties`
  - Added model `AgentHostingConfiguration`
  - Added enum `AgentHostingType`
  - Added model `ArcDeployment`
  - Added enum `ArcDeploymentComputeType`
  - Added model `ArcDeploymentCpuMemoryResourceRequirements`
  - Added model `ArcDeploymentKubernetesResources`
  - Added model `ArcDeploymentModel`
  - Added model `ArcDeploymentPatchCpuMemoryResourceRequirements`
  - Added model `ArcDeploymentPatchKubernetesResources`
  - Added model `ArcDeploymentProperties`
  - Added model `ArcDeploymentProvisioningDetails`
  - Added model `ArcDeploymentResourceRequirements`
  - Added enum `ArcDeploymentRuntime`
  - Added model `ArcDeploymentSku`
  - Added enum `ArcDeploymentSkuName`
  - Added model `ArcDeploymentUpdate`
  - Added model `ArcDeploymentUpdateProperties`
  - Added model `ArcDeploymentVllmParameters`
  - Added model `AttachedAksCluster`
  - Added model `AttachedAksClusterAccountIdentityStatus`
  - Added model `AttachedAksClusterAiManagerStatus`
  - Added enum `AttachedAksClusterCapability`
  - Added model `AttachedAksClusterCapabilityStatus`
  - Added model `AttachedAksClusterConnectorRegistration`
  - Added model `AttachedAksClusterExtensionConfiguration`
  - Added enum `AttachedAksClusterExtensionInstallationMode`
  - Added model `AttachedAksClusterExtensionProfile`
  - Added model `AttachedAksClusterHealthComponent`
  - Added model `AttachedAksClusterHealthReason`
  - Added enum `AttachedAksClusterHealthState`
  - Added model `AttachedAksClusterHealthStatus`
  - Added model `AttachedAksClusterIdentityStatus`
  - Added model `AttachedAksClusterIntegrationResourceStatus`
  - Added model `AttachedAksClusterListItem`
  - Added model `AttachedAksClusterListProperties`
  - Added model `AttachedAksClusterProjectBinding`
  - Added enum `AttachedAksClusterProjectBindingStage`
  - Added model `AttachedAksClusterProperties`
  - Added enum `AttachedAksClusterProvisioningStage`
  - Added model `AttachedAksClusterReadinessStatus`
  - Added model `AttachedAksClusterRoleAssignmentStatus`
  - Added model `AttachedAksClusterStatus`
  - Added model `CapabilitySettings`
  - Added model `ClusterComputeProperties`
  - Added model `Compute`
  - Added model `ComputeOperationStatus`
  - Added model `ComputeOperationStatusProperties`
  - Added enum `ComputeOperationStatusType`
  - Added model `ComputeProperties`
  - Added enum `ComputeProvisioningState`
  - Added enum `ComputeType`
  - Added model `ConnectivityEndpoints`
  - Added model `ContainerInstanceComputeProperties`
  - Added model `CostControlAction`
  - Added model `CostControlActionPatch`
  - Added model `CostControlAdditionalInfoFilter`
  - Added enum `CostControlCategory`
  - Added model `CostControlConnections`
  - Added model `CostControlFilter`
  - Added enum `CostControlFilterName`
  - Added model `CostControlGrouping`
  - Added enum `CostControlGroupingName`
  - Added model `CostControlNotification`
  - Added model `CostControlNotificationPatch`
  - Added model `CostControlPatch`
  - Added model `CostControlPatchProperties`
  - Added model `CostControlProperties`
  - Added model `CostControlProviderProperties`
  - Added model `CostControlProviderPropertiesPatch`
  - Added enum `CostControlThresholdType`
  - Added enum `CostControlTimeGrain`
  - Added model `CostControlTimePeriod`
  - Added model `CostControlTimePeriodPatch`
  - Added model `DeploymentPolicyEvaluationResult`
  - Added model `DeploymentSpeculativeDecoding`
  - Added model `EvaluateDeploymentPoliciesDeployment`
  - Added model `EvaluateDeploymentPoliciesDeploymentProperties`
  - Added model `EvaluateDeploymentPoliciesRequest`
  - Added model `EvaluateDeploymentPoliciesResponse`
  - Added model `FoundryAutoUpgrade`
  - Added enum `FoundryAutoUpgradeMode`
  - Added model `GatedModelAccessProperties`
  - Added model `ManagedClusterAgentHostingConfiguration`
  - Added model `ManagedComputeDeployment`
  - Added model `ManagedComputeDeploymentInfo`
  - Added model `ManagedComputeDeploymentProperties`
  - Added model `ManagedComputeDeploymentProvisioningDetails`
  - Added model `ManagedComputeDeploymentRoutes`
  - Added model `ManagedComputeUsage`
  - Added model `PatchResourceSku`
  - Added model `PolicyAssignmentEvaluationDetails`
  - Added enum `PolicyEvaluationOutcome`
  - Added model `PolicyExpressionEvaluationDetails`
  - Added model `Pool`
  - Added model `ProjectCostControl`
  - Added model `RaiAcsAgentShutdownInterventionPoint`
  - Added model `RaiAcsAgentStartupInterventionPoint`
  - Added model `RaiAcsAnnotationBinding`
  - Added model `RaiAcsAnnotatorDefinition`
  - Added enum `RaiAcsAnnotatorType`
  - Added enum `RaiAcsHarmCategory`
  - Added model `RaiAcsHarmConfiguration`
  - Added model `RaiAcsInterventionPoint`
  - Added model `RaiAcsInterventionPoints`
  - Added model `RaiAcsManifest`
  - Added model `RaiAcsModerationBindingExtension`
  - Added enum `RaiAcsModerationSubjectFormat`
  - Added model `RaiAcsPolicyBinding`
  - Added enum `RaiAcsPolicyDefinitionType`
  - Added enum `RaiAcsPolicyTarget`
  - Added enum `RaiAcsPolicyTargetKind`
  - Added model `RaiAcsPostModelCallInterventionPoint`
  - Added model `RaiAcsPreModelCallInterventionPoint`
  - Added model `RaiAcsRegoPolicyDefinition`
  - Added model `RaiAcsToolDefinition`
  - Added model `RaiAcsToolInterventionPoint`
  - Added enum `RaiAcsToolNameSelector`
  - Added model `RaiBinding`
  - Added model `RaiBindingProperties`
  - Added model `RaiPolicyCustomExternalSafetyProviderReference`
  - Added enum `RaiPolicyFormat`
  - Added model `RaiRego`
  - Added enum `RaiRegoEncoding`
  - Added model `RaiRegoProperties`
  - Added model `RaiRegoReference`
  - Added model `SshSettings`
  - Added model `ToolControlEntry`
  - Added enum `ToolControlType`
  - Added model `ToolControls`
  - Added enum `ToolControlsDefaultAction`
  - Added enum `VmPriority`
  - Added model `Workbench`
  - Added model `WorkbenchProperties`
  - Added enum `WorkbenchProvisioningState`
  - Added enum `WorkbenchStatus`
  - Added model `WorkbenchUpdate`
  - Added model `WorkbenchUpdateProperties`
  - Model `AccountsOperations` added method `evaluate_deployment_policies`
  - Model `RaiPoliciesOperations` added parameter `etag` in method `begin_delete`
  - Model `RaiPoliciesOperations` added parameter `match_condition` in method `begin_delete`
  - Model `RaiPoliciesOperations` added parameter `etag` in method `create_or_update`
  - Model `RaiPoliciesOperations` added parameter `match_condition` in method `create_or_update`
  - Added operation group `AccountCostControlsOperations`
  - Added operation group `AdapterDeploymentsOperations`
  - Added operation group `ArcDeploymentsOperations`
  - Added operation group `AttachedAksClustersOperations`
  - Added operation group `ComputeOperationsOperations`
  - Added operation group `ComputesOperations`
  - Added operation group `ManagedComputeDeploymentsOperations`
  - Added operation group `ManagedComputeUsagesOperationGroupOperations`
  - Added operation group `ProjectCostControlsOperations`
  - Added operation group `RaiBindingsOperations`
  - Added operation group `RaiRegosOperations`
  - Added operation group `WorkbenchesOperations`

## 15.0.0 (2026-11-11)

### Features Added

  - Client `CognitiveServicesManagementClient` added parameter `content_type` in method `calculate_model_capacity`
  - Client `CognitiveServicesManagementClient` added parameter `content_type` in method `check_domain_availability`
  - Client `CognitiveServicesManagementClient` added parameter `content_type` in method `check_sku_availability`
  - Client `CognitiveServicesManagementClient` added method `send_request`
  - Client `CognitiveServicesManagementClient` added operation group `agent_applications`
  - Client `CognitiveServicesManagementClient` added operation group `agent_deployments`
  - Client `CognitiveServicesManagementClient` added operation group `managed_compute_capacities`
  - Client `CognitiveServicesManagementClient` added operation group `managed_network_provisions`
  - Client `CognitiveServicesManagementClient` added operation group `managed_network_settings`
  - Client `CognitiveServicesManagementClient` added operation group `outbound_rule`
  - Client `CognitiveServicesManagementClient` added operation group `outbound_rules`
  - Client `CognitiveServicesManagementClient` added operation group `rai_external_safety_provider`
  - Client `CognitiveServicesManagementClient` added operation group `rai_external_safety_providers`
  - Client `CognitiveServicesManagementClient` added operation group `rai_tool_labels`
  - Client `CognitiveServicesManagementClient` added operation group `subscription_rai_policy`
  - Client `CognitiveServicesManagementClient` added operation group `test_rai_external_safety_provider`
  - Model `AccountProperties` added property `a365_logging_enabled`
  - Model `AccountProperties` added property `trusted_certificate_sources`
  - Model `CapabilityHostProperties` added property `enable_public_hosting_environment`
  - Enum `ConnectionAuthType` added member `ACCOUNT_MANAGED_IDENTITY`
  - Enum `ConnectionAuthType` added member `AGENTIC_IDENTITY_TOKEN`
  - Enum `ConnectionAuthType` added member `AGENTIC_USER`
  - Enum `ConnectionAuthType` added member `AGENT_USER_IMPERSONATION`
  - Enum `ConnectionAuthType` added member `DELEGATED_SAS`
  - Enum `ConnectionAuthType` added member `PROJECT_MANAGED_IDENTITY`
  - Enum `ConnectionAuthType` added member `USER_ENTRA_TOKEN`
  - Enum `ConnectionCategory` added member `API_MANAGEMENT`
  - Enum `ConnectionCategory` added member `APP_CONFIG`
  - Enum `ConnectionCategory` added member `APP_INSIGHTS`
  - Enum `ConnectionCategory` added member `AZURE_CONTAINER_APP_ENVIRONMENT`
  - Enum `ConnectionCategory` added member `AZURE_KEY_VAULT`
  - Enum `ConnectionCategory` added member `DATABRICKS`
  - Enum `ConnectionCategory` added member `GROUNDING_WITH_BING_SEARCH`
  - Enum `ConnectionCategory` added member `GROUNDING_WITH_CUSTOM_SEARCH`
  - Enum `ConnectionCategory` added member `MICROSOFT_FABRIC`
  - Enum `ConnectionCategory` added member `MODEL_GATEWAY`
  - Enum `ConnectionCategory` added member `POWER_PLATFORM_ENVIRONMENT`
  - Enum `ConnectionCategory` added member `REMOTE_A2_A`
  - Enum `ConnectionCategory` added member `REMOTE_TOOL`
  - Enum `ConnectionCategory` added member `SHAREPOINT`
  - Model `DeploymentProperties` added property `context_cache_container_id`
  - Model `DeploymentProperties` added property `deployment_state`
  - Model `DeploymentProperties` added property `routing`
  - Model `DeploymentProperties` added property `service_tier`
  - Model `ModelSkuCapacityProperties` added property `scope_id`
  - Model `ModelSkuCapacityProperties` added property `scope_type`
  - Model `RaiPolicyContentFilter` added property `action`
  - Enum `RaiPolicyContentSource` added member `POST_RUN`
  - Enum `RaiPolicyContentSource` added member `POST_TOOL_CALL`
  - Enum `RaiPolicyContentSource` added member `PRE_RUN`
  - Enum `RaiPolicyContentSource` added member `PRE_TOOL_CALL`
  - Model `RaiPolicyProperties` added property `egress_policy`
  - Model `RaiPolicyProperties` added property `safety_providers`
  - Model `Usage` added property `id`
  - Model `Usage` added property `scope_id`
  - Model `Usage` added property `scope_type`
  - Model `Usage` added property `type`
  - Added model `AgentApplication`
  - Added model `AgentDeployment`
  - Added model `AgentDeploymentProperties`
  - Added enum `AgentDeploymentProvisioningState`
  - Added enum `AgentDeploymentState`
  - Added enum `AgentDeploymentType`
  - Added enum `AgentProtocol`
  - Added model `AgentProtocolVersion`
  - Added model `AgentReference`
  - Added model `AgentReferenceProperties`
  - Added model `AgentReferenceResourceArmPaginatedResult`
  - Added model `AgenticApplicationProperties`
  - Added enum `AgenticApplicationProvisioningState`
  - Added model `ApplicationAuthorizationPolicy`
  - Added model `ApplicationTrafficRoutingPolicy`
  - Added model `AssignedIdentity`
  - Added enum `BuiltInAuthorizationScheme`
  - Added model `CertificateBundleReference`
  - Added model `ChannelsBuiltInAuthorizationPolicy`
  - Added model `DeploymentRouting`
  - Added model `DeploymentSizeCapacity`
  - Added enum `DeploymentState`
  - Added enum `FirewallSku`
  - Added model `FqdnOutboundRule`
  - Added model `HostedAgentDeployment`
  - Added enum `IdentityKind`
  - Added enum `IdentityManagementType`
  - Added enum `IdentityProvisioningState`
  - Added enum `IsolationMode`
  - Added model `ManagedAgentDeployment`
  - Added model `ManagedComputeCapacity`
  - Added model `ManagedComputeCapacityProperties`
  - Added enum `ManagedNetworkKind`
  - Added model `ManagedNetworkProvisionOptions`
  - Added model `ManagedNetworkProvisionStatus`
  - Added enum `ManagedNetworkProvisioningState`
  - Added model `ManagedNetworkSettings`
  - Added model `ManagedNetworkSettingsBasicResource`
  - Added model `ManagedNetworkSettingsEx`
  - Added model `ManagedNetworkSettingsProperties`
  - Added model `ManagedNetworkSettingsPropertiesBasicResource`
  - Added enum `ManagedNetworkStatus`
  - Added model `OrganizationSharedBuiltInAuthorizationPolicy`
  - Added model `OutboundRule`
  - Added model `OutboundRuleBasicResource`
  - Added model `PrivateEndpointOutboundRule`
  - Added model `PrivateEndpointOutboundRuleDestination`
  - Added model `ProjectCapabilityHost`
  - Added model `ProjectCapabilityHostProperties`
  - Added enum `QuotaScopeType`
  - Added enum `RaiActionType`
  - Added enum `RaiEgressDefaultAction`
  - Added enum `RaiEgressHeaderOperation`
  - Added model `RaiEgressHeaderTransform`
  - Added model `RaiEgressHeaderValueRef`
  - Added model `RaiEgressManagedIdentityRef`
  - Added enum `RaiEgressMode`
  - Added model `RaiEgressPolicyConfig`
  - Added model `RaiEgressRewriteTarget`
  - Added model `RaiEgressRule`
  - Added model `RaiEgressRuleAction`
  - Added enum `RaiEgressRuleActionType`
  - Added model `RaiEgressRuleMatch`
  - Added enum `RaiEgressRuleType`
  - Added enum `RaiEgressScheme`
  - Added model `RaiEgressSecretRef`
  - Added model `RaiExternalSafetyProviderSchema`
  - Added model `RaiExternalSafetyProviderSchemaProperties`
  - Added model `RaiSafetyProviderConfig`
  - Added model `RaiToolLabel`
  - Added model `RaiToolLabelProperties`
  - Added model `RaiToolLabelPropertiesAccountScope`
  - Added model `RaiToolLabelPropertiesProjectScopesItem`
  - Added model `RoleBasedBuiltInAuthorizationPolicy`
  - Added enum `RoutingMode`
  - Added enum `RuleAction`
  - Added enum `RuleCategory`
  - Added enum `RuleStatus`
  - Added enum `RuleType`
  - Added model `SafetyProviderConfig`
  - Added model `ServiceTagOutboundRule`
  - Added model `ServiceTagOutboundRuleDestination`
  - Added enum `ServiceTier`
  - Added enum `TrafficRoutingProtocol`
  - Added model `TrafficRoutingRule`
  - Added model `TrustedCertificateSource`
  - Added enum `TrustedCertificateSourceType`
  - Added model `VersionedAgentReference`
  - Operation group `AccountCapabilityHostsOperations` added method `list`
  - Operation group `AccountsOperations` added parameter `content_type` in method `regenerate_key`
  - Operation group `DeploymentsOperations` added method `pause`
  - Operation group `DeploymentsOperations` added method `resume`
  - Operation group `ProjectCapabilityHostsOperations` added method `list`
  - Operation group `RaiBlocklistItemsOperations` added parameter `content_type` in method `batch_delete`
  - Added operation group `AgentApplicationsOperations`
  - Added operation group `AgentDeploymentsOperations`
  - Added operation group `ManagedComputeCapacitiesOperations`
  - Added operation group `ManagedNetworkProvisionsOperations`
  - Added operation group `ManagedNetworkSettingsOperations`
  - Added operation group `OutboundRuleOperations`
  - Added operation group `OutboundRulesOperations`
  - Added operation group `RaiExternalSafetyProviderOperations`
  - Added operation group `RaiExternalSafetyProvidersOperations`
  - Added operation group `RaiToolLabelsOperations`
  - Added operation group `SubscriptionRaiPolicyOperations`
  - Added operation group `TestRaiExternalSafetyProviderOperations`

### Breaking Changes

  - This version introduces new hybrid models which have dual dictionary and model nature. Please follow https://aka.ms/azsdk/python/migrate/hybrid-models for migration.
  - For the method breakings, please refer to https://aka.ms/azsdk/python/migrate/operations for migration.
  - Method `CognitiveServicesManagementClient.calculate_model_capacity` grouped `model`/`sku_name`/`workloads` into new signature `parameters`
  - Method `CognitiveServicesManagementClient.check_domain_availability` grouped `subdomain_name`/`type`/`kind` into new signature `parameters`
  - Method `CognitiveServicesManagementClient.check_sku_availability` grouped `skus`/`kind`/`type` into new signature `parameters`
  - Method `AccountsOperations.regenerate_key` grouped `key_name` into new signature `parameters`
  - Model `CommitmentPlanAccountAssociation` moved instance variable `account_id` under property `properties` whose type is `CommitmentPlanAccountAssociationProperties`
  - Model `CustomKeys` renamed its instance variable `keys` to `keys_property`
  - Model `ResourceSkuRestrictions` renamed its instance variable `values` to `values_property`
  - Model `DefenderForAISetting` moved instance variable `state` under property `properties` whose type is `DefenderForAISettingProperties`
  - Model `RaiPolicyProperties` deleted or renamed its instance variable `custom_topics`
  - Deleted or renamed model `CustomTopicConfig`
  - Deleted or renamed model `RaiTopicConfig`
  - Method `AccountConnectionsOperations.list` changed its parameters `category`/`include_all`/`target` from `positional_or_keyword` to `keyword_only`
  - Method `LocationBasedModelCapacitiesOperations.list` changed its parameters `model_format`/`model_name`/`model_version` from `positional_or_keyword` to `keyword_only`
  - Method `ModelCapacitiesOperations.list` changed its parameters `model_format`/`model_name`/`model_version` from `positional_or_keyword` to `keyword_only`
  - Method `ProjectConnectionsOperations.list` changed its parameters `category`/`include_all`/`target` from `positional_or_keyword` to `keyword_only`
  - Method `ProjectCapabilityHostsOperations.begin_create_or_update` changed type of its parameter `capability_host` from `CapabilityHost` to `ProjectCapabilityHost`
  - Method `RaiBlocklistItemsOperations.batch_delete` changed type of its parameter `rai_blocklist_items_names` from `JSON` to `List[str]`
  - Method `ProjectCapabilityHostsOperations.begin_create_or_update` changed return type from `LROPoller[CapabilityHost]` to `LROPoller[ProjectCapabilityHost]`
  - Method `ProjectCapabilityHostsOperations.get` changed return type from `CapabilityHost` to `ProjectCapabilityHost`

### Other Changes

  - Deleted model `AzureEntityResource`/`ErrorDetailAutoGenerated`/`ErrorResponseAutoGenerated` which actually were not used by SDK users
  - Deleted model `AccountListResult`/`AccountModelListResult`/`CommitmentPlanAccountAssociationListResult`/`CommitmentPlanListResult`/`CommitmentTierListResult`/`ConnectionPropertiesV2BasicResourceArmPaginatedResult`/`DefenderForAISettingResult`/`DeploymentListResult`/`DeploymentSkuListResult`/`EncryptionScopeListResult`/`ModelCapacityListResult`/`ModelListResult`/`NetworkSecurityPerimeterConfigurationList`/`OperationListResult`/`ProjectListResult`/`QuotaTierListResult`/`RaiBlockListItemsResult`/`RaiBlockListResult`/`RaiContentFilterListResult`/`RaiPolicyListResult`/`RaiTopicResult`/`ResourceSkuListResult` which actually were not used by SDK users

## 15.0.0b6 (2026-10-10)

### Features Added

  - Client `CognitiveServicesManagementClient` added operation group `adapter_deployments`
  - Client `CognitiveServicesManagementClient` added operation group `cost_controls`
  - Client `CognitiveServicesManagementClient` added operation group `rai_bindings`
  - Client `CognitiveServicesManagementClient` added operation group `rai_regos`
  - Model `AccountProperties` added property `cost_control_connections`
  - Model `AccountProperties` added property `cost_control_ids`
  - Enum `ConnectionCategory` added member `OPEN_API`
  - Model `DeploymentProperties` added property `cost_control_ids`
  - Model `ManagedComputeDeploymentProperties` added property `gated_model_access`
  - Model `RaiPolicyProperties` added property `acs`
  - Model `RaiPolicyProperties` added property `acs_regos`
  - Model `RaiPolicyProperties` added property `custom_external_safety_providers`
  - Model `RaiPolicyProperties` added property `format`
  - Model `Usage` added property `id`
  - Model `Usage` added property `type`
  - Model `WorkbenchProperties` added property `gpu_count`
  - Model `WorkbenchProperties` added property `instance_type`
  - Model `WorkbenchProperties` added property `status`
  - Added model `AdapterDeployment`
  - Added model `AdapterDeploymentLastOperation`
  - Added enum `AdapterDeploymentOperationState`
  - Added enum `AdapterDeploymentOperationType`
  - Added model `AdapterDeploymentProperties`
  - Added model `CostControl`
  - Added model `CostControlConnections`
  - Added model `CostControlDimension`
  - Added enum `CostControlDimensionType`
  - Added model `CostControlMatch`
  - Added model `CostControlPatch`
  - Added model `CostControlPatchProperties`
  - Added enum `CostControlPeriod`
  - Added model `CostControlProperties`
  - Added model `CostControlRule`
  - Added model `CostControlThreshold`
  - Added enum `CostControlThresholdAction`
  - Added enum `CostControlThresholdType`
  - Added enum `CostControlUnit`
  - Added model `GatedModelAccessProperties`
  - Added model `RaiAcsEmptyObject`
  - Added enum `RaiAcsHarmCategory`
  - Added model `RaiAcsHarmConfiguration`
  - Added model `RaiAcsInterventionPoint`
  - Added model `RaiAcsInterventionPoints`
  - Added model `RaiAcsManifest`
  - Added model `RaiAcsModerationBindingExtension`
  - Added enum `RaiAcsModerationSubjectFormat`
  - Added model `RaiAcsPolicyBinding`
  - Added enum `RaiAcsPolicyDefinitionType`
  - Added enum `RaiAcsPolicyTarget`
  - Added enum `RaiAcsPolicyTargetKind`
  - Added model `RaiAcsRegoPolicyDefinition`
  - Added model `RaiAcsToolDefinition`
  - Added model `RaiAcsToolInterventionPoint`
  - Added enum `RaiAcsToolNameSelector`
  - Added model `RaiBinding`
  - Added model `RaiBindingProperties`
  - Added model `RaiPolicyCustomExternalSafetyProviderReference`
  - Added enum `RaiPolicyFormat`
  - Added model `RaiRego`
  - Added enum `RaiRegoEncoding`
  - Added model `RaiRegoProperties`
  - Added model `RaiRegoReference`
  - Added enum `WorkbenchProvisioningState`
  - Added enum `WorkbenchStatus`
  - Added model `WorkbenchUpdate`
  - Added model `WorkbenchUpdateProperties`
  - Operation group `RaiPoliciesOperations` added parameter `etag` in method `begin_delete`
  - Operation group `RaiPoliciesOperations` added parameter `match_condition` in method `begin_delete`
  - Operation group `RaiPoliciesOperations` added parameter `etag` in method `create_or_update`
  - Operation group `RaiPoliciesOperations` added parameter `match_condition` in method `create_or_update`
  - Operation group `WorkbenchesOperations` added method `update`
  - Added operation group `AdapterDeploymentsOperations`
  - Added operation group `CostControlsOperations`
  - Added operation group `RaiBindingsOperations`
  - Added operation group `RaiRegosOperations`

### Breaking Changes

  - Model `Compute` deleted or renamed its instance variable `tags`
  - Model `Workbench` deleted or renamed its instance variable `location`
  - Model `Workbench` deleted or renamed its instance variable `tags`
  - Deleted or renamed method `WorkbenchesOperations.begin_update`

## 15.0.0b5 (2026-08-27)

### Features Added

  - Client `CognitiveServicesManagementClient` added operation group `arc_deployments`
  - Model `AccountProperties` added property `a365_logging_enabled`
  - Model `AccountProperties` added property `agent_hosting_configurations`
  - Model `AccountProperties` added property `capability_settings`
  - Model `ClusterComputeProperties` added property `location`
  - Model `ComputeProperties` added property `location`
  - Model `ContainerInstanceComputeProperties` added property `location`
  - Model `DeploymentProperties` added property `context_cache_container_id`
  - Model `ProjectProperties` added property `capability_settings`
  - Enum `ProvisioningState` added member `EXTENSION_UNREACHABLE`
  - Enum `VmPriority` added member `SPOT`
  - Added model `AgentHostingConfiguration`
  - Added enum `AgentHostingType`
  - Added model `ArcDeployment`
  - Added enum `ArcDeploymentComputeType`
  - Added model `ArcDeploymentCpuMemoryResourceRequirements`
  - Added model `ArcDeploymentKubernetesResources`
  - Added model `ArcDeploymentModel`
  - Added model `ArcDeploymentPatchCpuMemoryResourceRequirements`
  - Added model `ArcDeploymentPatchKubernetesResources`
  - Added model `ArcDeploymentProperties`
  - Added model `ArcDeploymentProvisioningDetails`
  - Added model `ArcDeploymentResourceRequirements`
  - Added enum `ArcDeploymentRuntime`
  - Added model `ArcDeploymentSku`
  - Added enum `ArcDeploymentSkuName`
  - Added model `ArcDeploymentUpdate`
  - Added model `ArcDeploymentUpdateProperties`
  - Added model `ArcDeploymentVllmParameters`
  - Added model `CapabilitySettings`
  - Added model `ManagedClusterAgentHostingConfiguration`
  - Added operation group `ArcDeploymentsOperations`

### Breaking Changes

  - Model `Compute` deleted or renamed its instance variable `location`
  - Deleted or renamed enum value `VmPriority.LOW_PRIORITY`
  - Deleted or renamed method `ComputesOperations.begin_update`

## 15.0.0b4 (2026-07-21)

### Bugs Fixed

  - `ComputesOperations.begin_create_or_update` now works for asynchronous compute creation that returns
    HTTP 202 (Accepted) and no longer polls the compute operation-status endpoint. Previously the create
    failed in two ways: the generated code rejected the 202 response with
    `Operation returned an invalid status 'Accepted'`, and (when it did poll) the operation-status endpoint
    (`.../locations/{location}/computeOperations/{operationId}`) required the
    `Microsoft.CognitiveServices/locations/computeOperations/read` permission, so callers allowed to create a
    compute but not granted that read permission were shown a misleading `AuthorizationFailed` error even
    though the create succeeded. The 202 is now accepted and the long-running operation is tracked by reading
    `provisioningState` from the `list` API, so it only needs the `computes/read` permission that callers
    already have. The `list` API is used rather than a `get` on the resource because a `GET` on a just-created
    compute returns `404 "Cluster not found"` for an extended period while it provisions, whereas `list`
    reflects the compute's state from the moment the create is accepted. The poller still blocks until the
    operation reaches a terminal state and surfaces the compute's own error detail (e.g. a quota message) on a
    genuine provisioning failure; non-2xx create failures still propagate, and callers can opt out of blocking
    with `polling=False`.

## 15.0.0b3 (2026-06-26)

### Features Added

  - Model `DeploymentProperties` added property `speculative_decoding`
  - Model `ManagedComputeDeploymentProperties` added property `capabilities`
  - Model `RaiPolicyProperties` added property `egress_policy`
  - Added model `DeploymentSpeculativeDecoding`
  - Added enum `RaiEgressDefaultAction`
  - Added enum `RaiEgressHeaderOperation`
  - Added model `RaiEgressHeaderTransform`
  - Added model `RaiEgressHeaderValueRef`
  - Added model `RaiEgressManagedIdentityRef`
  - Added enum `RaiEgressMode`
  - Added model `RaiEgressPolicyConfig`
  - Added model `RaiEgressRewriteTarget`
  - Added model `RaiEgressRule`
  - Added model `RaiEgressRuleAction`
  - Added enum `RaiEgressRuleActionType`
  - Added model `RaiEgressRuleMatch`
  - Added enum `RaiEgressRuleType`
  - Added enum `RaiEgressScheme`
  - Added model `RaiEgressSecretRef`

### Breaking Changes

  - Model `ManagedComputeCapacityProperties` deleted or renamed its instance variable `location`

## 15.0.0b2 (2026-05-22)

### Features Added

  - Client `CognitiveServicesManagementClient` added operation group `managed_compute_deployments`
  - Client `CognitiveServicesManagementClient` added operation group `managed_compute_usages_operation_group`
  - Client `CognitiveServicesManagementClient` added operation group `computes`
  - Client `CognitiveServicesManagementClient` added operation group `workbenches`
  - Client `CognitiveServicesManagementClient` added operation group `managed_compute_capacities`
  - Enum `RoutingMode` added member `QUALITY`
  - Added model `ClusterComputeProperties`
  - Added model `Compute`
  - Added model `ComputeProperties`
  - Added enum `ComputeProvisioningState`
  - Added enum `ComputeType`
  - Added model `ConnectivityEndpoints`
  - Added model `ContainerInstanceComputeProperties`
  - Added model `DeploymentPolicyEvaluationResult`
  - Added model `DeploymentSizeCapacity`
  - Added model `EvaluateDeploymentPoliciesDeployment`
  - Added model `EvaluateDeploymentPoliciesDeploymentProperties`
  - Added model `EvaluateDeploymentPoliciesRequest`
  - Added model `EvaluateDeploymentPoliciesResponse`
  - Added model `ManagedComputeCapacity`
  - Added model `ManagedComputeCapacityProperties`
  - Added model `ManagedComputeDeployment`
  - Added model `ManagedComputeDeploymentInfo`
  - Added model `ManagedComputeDeploymentProperties`
  - Added model `ManagedComputeDeploymentProvisioningDetails`
  - Added model `ManagedComputeDeploymentRoutes`
  - Added model `ManagedComputeUsage`
  - Added model `PatchResourceSku`
  - Added model `PolicyAssignmentEvaluationDetails`
  - Added enum `PolicyEvaluationOutcome`
  - Added model `PolicyExpressionEvaluationDetails`
  - Added model `Pool`
  - Added model `SshSettings`
  - Added enum `VmPriority`
  - Added model `Workbench`
  - Added model `WorkbenchProperties`
  - Operation group `AccountsOperations` added method `evaluate_deployment_policies`
  - Added operation group `ComputesOperations`
  - Added operation group `ManagedComputeCapacitiesOperations`
  - Added operation group `ManagedComputeDeploymentsOperations`
  - Added operation group `ManagedComputeUsagesOperationGroupOperations`
  - Added operation group `WorkbenchesOperations`

### Breaking Changes

  - Model `RaiPolicyProperties` deleted or renamed its instance variable `custom_topics`
  - Deleted or renamed enum value `RoutingMode.ACCURACY`
  - Deleted or renamed model `CustomTopicConfig`
  - Deleted or renamed model `RaiExternalSafetyProvider`
  - Deleted or renamed model `RaiExternalSafetyProviderProperties`
  - Deleted or renamed model `RaiTopicConfig`
  - Method `OutboundRulesOperations.begin_post` changed return type from `LROPoller[OutboundRuleListResult]` to `LROPoller[ItemPaged[_models.OutboundRuleBasicResource]]`
  - Method `RaiExternalSafetyProviderOperations.create_or_update` changed return type from `Union[RaiExternalSafetyProviderSchema, RaiExternalSafetyProvider]` to `RaiExternalSafetyProviderSchema`

## 15.0.0b1 (2026-03-26)

### Features Added

  - Client `CognitiveServicesManagementClient` added method `send_request`
  - Client `CognitiveServicesManagementClient` added operation group `subscription_rai_policy`
  - Client `CognitiveServicesManagementClient` added operation group `rai_tool_labels`
  - Client `CognitiveServicesManagementClient` added operation group `agent_applications`
  - Client `CognitiveServicesManagementClient` added operation group `compute_operations`
  - Client `CognitiveServicesManagementClient` added operation group `test_rai_external_safety_provider`
  - Client `CognitiveServicesManagementClient` added operation group `rai_external_safety_provider`
  - Client `CognitiveServicesManagementClient` added operation group `rai_external_safety_providers`
  - Client `CognitiveServicesManagementClient` added operation group `outbound_rule`
  - Client `CognitiveServicesManagementClient` added operation group `managed_network_settings`
  - Client `CognitiveServicesManagementClient` added operation group `outbound_rules`
  - Client `CognitiveServicesManagementClient` added operation group `managed_network_provisions`
  - Client `CognitiveServicesManagementClient` added operation group `agent_deployments`
  - Model `AccountProperties` added property `foundry_auto_upgrade`
  - Model `CapabilityHostProperties` added property `enable_public_hosting_environment`
  - Enum `ConnectionAuthType` added member `ACCOUNT_MANAGED_IDENTITY`
  - Enum `ConnectionAuthType` added member `AGENTIC_IDENTITY_TOKEN`
  - Enum `ConnectionAuthType` added member `AGENTIC_USER`
  - Enum `ConnectionAuthType` added member `AGENT_USER_IMPERSONATION`
  - Enum `ConnectionAuthType` added member `DELEGATED_SAS`
  - Enum `ConnectionAuthType` added member `PROJECT_MANAGED_IDENTITY`
  - Enum `ConnectionAuthType` added member `USER_ENTRA_TOKEN`
  - Enum `ConnectionCategory` added member `API_MANAGEMENT`
  - Enum `ConnectionCategory` added member `APP_CONFIG`
  - Enum `ConnectionCategory` added member `APP_INSIGHTS`
  - Enum `ConnectionCategory` added member `AZURE_CONTAINER_APP_ENVIRONMENT`
  - Enum `ConnectionCategory` added member `AZURE_KEY_VAULT`
  - Enum `ConnectionCategory` added member `DATABRICKS`
  - Enum `ConnectionCategory` added member `GROUNDING_WITH_BING_SEARCH`
  - Enum `ConnectionCategory` added member `GROUNDING_WITH_CUSTOM_SEARCH`
  - Enum `ConnectionCategory` added member `MICROSOFT_FABRIC`
  - Enum `ConnectionCategory` added member `MODEL_GATEWAY`
  - Enum `ConnectionCategory` added member `POWER_PLATFORM_ENVIRONMENT`
  - Enum `ConnectionCategory` added member `REMOTE_A2_A`
  - Enum `ConnectionCategory` added member `REMOTE_TOOL`
  - Enum `ConnectionCategory` added member `SHAREPOINT`
  - Model `DeploymentProperties` added property `service_tier`
  - Model `DeploymentProperties` added property `deployment_state`
  - Model `DeploymentProperties` added property `routing`
  - Model `ModelSkuCapacityProperties` added property `scope_id`
  - Model `ModelSkuCapacityProperties` added property `scope_type`
  - Model `RaiPolicyContentFilter` added property `action`
  - Enum `RaiPolicyContentSource` added member `POST_RUN`
  - Enum `RaiPolicyContentSource` added member `POST_TOOL_CALL`
  - Enum `RaiPolicyContentSource` added member `PRE_RUN`
  - Enum `RaiPolicyContentSource` added member `PRE_TOOL_CALL`
  - Model `RaiPolicyProperties` added property `safety_providers`
  - Model `ResourceSkuRestrictions` added property `values_property`
  - Model `Usage` added property `scope_type`
  - Model `Usage` added property `scope_id`
  - Added model `AgentApplication`
  - Added model `AgentDeployment`
  - Added model `AgentDeploymentProperties`
  - Added enum `AgentDeploymentProvisioningState`
  - Added enum `AgentDeploymentState`
  - Added enum `AgentDeploymentType`
  - Added enum `AgentProtocol`
  - Added model `AgentProtocolVersion`
  - Added model `AgentReference`
  - Added model `AgentReferenceProperties`
  - Added model `AgentReferenceResourceArmPaginatedResult`
  - Added model `AgenticApplicationProperties`
  - Added enum `AgenticApplicationProvisioningState`
  - Added model `ApplicationAuthorizationPolicy`
  - Added model `ApplicationTrafficRoutingPolicy`
  - Added model `AssignedIdentity`
  - Added enum `BuiltInAuthorizationScheme`
  - Added model `ChannelsBuiltInAuthorizationPolicy`
  - Added model `ComputeOperationStatus`
  - Added model `ComputeOperationStatusProperties`
  - Added enum `ComputeOperationStatusType`
  - Added model `DeploymentRouting`
  - Added enum `DeploymentState`
  - Added enum `FirewallSku`
  - Added model `FoundryAutoUpgrade`
  - Added enum `FoundryAutoUpgradeMode`
  - Added model `FqdnOutboundRule`
  - Added model `HostedAgentDeployment`
  - Added enum `IdentityKind`
  - Added enum `IdentityManagementType`
  - Added enum `IdentityProvisioningState`
  - Added enum `IsolationMode`
  - Added model `ManagedAgentDeployment`
  - Added enum `ManagedNetworkKind`
  - Added model `ManagedNetworkProvisionOptions`
  - Added model `ManagedNetworkProvisionStatus`
  - Added enum `ManagedNetworkProvisioningState`
  - Added model `ManagedNetworkSettings`
  - Added model `ManagedNetworkSettingsBasicResource`
  - Added model `ManagedNetworkSettingsEx`
  - Added model `ManagedNetworkSettingsProperties`
  - Added model `ManagedNetworkSettingsPropertiesBasicResource`
  - Added enum `ManagedNetworkStatus`
  - Added model `OrganizationSharedBuiltInAuthorizationPolicy`
  - Added model `OutboundRule`
  - Added model `OutboundRuleBasicResource`
  - Added model `OutboundRuleListResult`
  - Added model `PrivateEndpointOutboundRule`
  - Added model `PrivateEndpointOutboundRuleDestination`
  - Added model `ProjectCapabilityHost`
  - Added model `ProjectCapabilityHostProperties`
  - Added enum `QuotaScopeType`
  - Added enum `RaiActionType`
  - Added model `RaiExternalSafetyProvider`
  - Added model `RaiExternalSafetyProviderProperties`
  - Added model `RaiExternalSafetyProviderSchema`
  - Added model `RaiExternalSafetyProviderSchemaProperties`
  - Added model `RaiSafetyProviderConfig`
  - Added model `RaiToolLabel`
  - Added model `RaiToolLabelProperties`
  - Added model `RaiToolLabelPropertiesAccountScope`
  - Added model `RaiToolLabelPropertiesProjectScopesItem`
  - Added model `RoleBasedBuiltInAuthorizationPolicy`
  - Added enum `RoutingMode`
  - Added enum `RuleAction`
  - Added enum `RuleCategory`
  - Added enum `RuleStatus`
  - Added enum `RuleType`
  - Added model `SafetyProviderConfig`
  - Added model `ServiceTagOutboundRule`
  - Added model `ServiceTagOutboundRuleDestination`
  - Added enum `ServiceTier`
  - Added enum `TrafficRoutingProtocol`
  - Added model `TrafficRoutingRule`
  - Added model `VersionedAgentReference`
  - Operation group `AccountCapabilityHostsOperations` added method `list`
  - Operation group `DeploymentsOperations` added method `pause`
  - Operation group `DeploymentsOperations` added method `resume`
  - Operation group `ProjectCapabilityHostsOperations` added method `list`
  - Added operation group `AgentApplicationsOperations`
  - Added operation group `AgentDeploymentsOperations`
  - Added operation group `ComputeOperationsOperations`
  - Added operation group `ManagedNetworkProvisionsOperations`
  - Added operation group `ManagedNetworkSettingsOperations`
  - Added operation group `OutboundRuleOperations`
  - Added operation group `OutboundRulesOperations`
  - Added operation group `RaiExternalSafetyProviderOperations`
  - Added operation group `RaiExternalSafetyProvidersOperations`
  - Added operation group `RaiToolLabelsOperations`
  - Added operation group `SubscriptionRaiPolicyOperations`
  - Added operation group `TestRaiExternalSafetyProviderOperations`

### Breaking Changes

  - This version introduces new hybrid models which have dual dictionary and model nature. Please follow https://aka.ms/azsdk/python/migrate/hybrid-models for migration.
  - For the method breakings, please refer to https://aka.ms/azsdk/python/migrate/operations for migration.
  - Method `CognitiveServicesManagementClient.calculate_model_capacity` grouped `model`/`sku_name`/`workloads` into new signature `parameters`
  - Method `CognitiveServicesManagementClient.check_domain_availability` grouped `subdomain_name`/`type`/`kind` into new signature `parameters`
  - Method `CognitiveServicesManagementClient.check_sku_availability` grouped `skus`/`kind`/`type` into new signature `parameters`
  - Method `AccountsOperations.regenerate_key` grouped `key_name` into new signature parameters`
  - Model `CustomKeys` renamed its instance variable `keys` to `keys_property`
  - Model `ResourceSkuRestrictions` renamed its instance variable `values` to `values_property`
  - Method `AccountConnectionsOperations.list` changed its parameter `target`/`category`/`include_all` from `positional_or_keyword` to `keyword_only`
  - Method `LocationBasedModelCapacitiesOperations.list` changed its parameter `model_format`/`model_name`/`model_version` from `positional_or_keyword` to `keyword_only`
  - Method `ModelCapacitiesOperations.list` changed its parameter `model_format`/`model_name`/`model_version` from `positional_or_keyword` to `keyword_only`
  - Method `ProjectConnectionsOperations.list` changed its parameter `target`/`category`/`include_all` from `positional_or_keyword` to `keyword_only`

### Other Changes

  - Deleted model `AzureEntityResource`/`ConnectionPropertiesV2BasicResourceArmPaginatedResult`/`DefenderForAISettingResult`/`ErrorDetailAutoGenerated`/`ErrorResponseAutoGenerated`/`NetworkSecurityPerimeterConfigurationList`/`RaiBlockListItemsResult`/`RaiTopicResult` which actually were not used by SDK users

## 14.1.0 (2025-10-24)

### Features Added

  - Model `CognitiveServicesManagementClient` added parameter `cloud_setting` in method `__init__`
  - Client `CognitiveServicesManagementClient` added operation group `rai_topics`
  - Client `CognitiveServicesManagementClient` added operation group `quota_tiers`
  - Model `AccountModel` added property `replacement_config`
  - Model `AccountModel` added property `model_catalog_asset_id`
  - Model `AccountProperties` added property `stored_completions_disabled`
  - Model `AzureEntityResource` added property `system_data`
  - Model `CapabilityHost` added property `system_data`
  - Enum `ConnectionCategory` added member `AZURE_STORAGE_ACCOUNT`
  - Model `ConnectionPropertiesV2BasicResource` added property `system_data`
  - Model `ModelCapacityListResultValueItem` added property `system_data`
  - Model `ModelDeprecationInfo` added property `deprecation_status`
  - Enum `ModelLifecycleStatus` added member `LEGACY`
  - Model `NetworkSecurityPerimeterConfiguration` added property `system_data`
  - Model `PrivateLinkResource` added property `system_data`
  - Model `ProxyResource` added property `system_data`
  - Model `RaiContentFilter` added property `system_data`
  - Model `RaiPolicyProperties` added property `custom_topics`
  - Model `Resource` added property `system_data`
  - Added model `CustomTopicConfig`
  - Added enum `DeprecationStatus`
  - Added model `ErrorDetailAutoGenerated`
  - Added model `ErrorResponseAutoGenerated`
  - Added model `QuotaTier`
  - Added model `QuotaTierListResult`
  - Added model `QuotaTierProperties`
  - Added model `QuotaTierUpgradeEligibilityInfo`
  - Added model `RaiTopic`
  - Added model `RaiTopicConfig`
  - Added model `RaiTopicProperties`
  - Added model `RaiTopicResult`
  - Added model `ReplacementConfig`
  - Added enum `TierUpgradePolicy`
  - Added enum `UpgradeAvailabilityStatus`
  - Added operation group `QuotaTiersOperations`
  - Added operation group `RaiTopicsOperations`

## 14.0.0 (2025-09-22)

### Features Added

  - Added model `NetworkInjection`

### Breaking Changes

  - Deleted or renamed model `NetworkInjections`
  - Deleted or renamed operation group `CognitiveServicesManagementClientOperationsMixin`

## 13.7.0 (2025-07-21)

### Features Added

  - Client `CognitiveServicesManagementClient` added operation group `projects`
  - Client `CognitiveServicesManagementClient` added operation group `account_connections`
  - Client `CognitiveServicesManagementClient` added operation group `project_connections`
  - Client `CognitiveServicesManagementClient` added operation group `account_capability_hosts`
  - Client `CognitiveServicesManagementClient` added operation group `project_capability_hosts`
  - Model `AccountProperties` added property `network_injections`
  - Model `AccountProperties` added property `allow_project_management`
  - Model `AccountProperties` added property `default_project`
  - Model `AccountProperties` added property `associated_projects`
  - Model `DeploymentProperties` added property `spillover_deployment_name`
  - Enum `ProvisioningState` added member `CANCELED`
  - Added model `AADAuthTypeConnectionProperties`
  - Added model `AccessKeyAuthTypeConnectionProperties`
  - Added model `AccountKeyAuthTypeConnectionProperties`
  - Added model `ApiKeyAuthConnectionProperties`
  - Added model `CapabilityHost`
  - Added enum `CapabilityHostKind`
  - Added model `CapabilityHostProperties`
  - Added enum `CapabilityHostProvisioningState`
  - Added model `ConnectionAccessKey`
  - Added model `ConnectionAccountKey`
  - Added model `ConnectionApiKey`
  - Added enum `ConnectionAuthType`
  - Added enum `ConnectionCategory`
  - Added enum `ConnectionGroup`
  - Added model `ConnectionManagedIdentity`
  - Added model `ConnectionOAuth2`
  - Added model `ConnectionPersonalAccessToken`
  - Added model `ConnectionPropertiesV2`
  - Added model `ConnectionPropertiesV2BasicResource`
  - Added model `ConnectionPropertiesV2BasicResourceArmPaginatedResult`
  - Added model `ConnectionServicePrincipal`
  - Added model `ConnectionSharedAccessSignature`
  - Added model `ConnectionUpdateContent`
  - Added model `ConnectionUsernamePassword`
  - Added model `CustomKeys`
  - Added model `CustomKeysConnectionProperties`
  - Added model `ManagedIdentityAuthTypeConnectionProperties`
  - Added enum `ManagedPERequirement`
  - Added enum `ManagedPEStatus`
  - Added model `NetworkInjections`
  - Added model `NoneAuthTypeConnectionProperties`
  - Added model `OAuth2AuthTypeConnectionProperties`
  - Added model `PATAuthTypeConnectionProperties`
  - Added model `Project`
  - Added model `ProjectListResult`
  - Added model `ProjectProperties`
  - Added model `ResourceBase`
  - Added model `SASAuthTypeConnectionProperties`
  - Added enum `ScenarioType`
  - Added model `ServicePrincipalAuthTypeConnectionProperties`
  - Added model `UsernamePasswordAuthTypeConnectionProperties`
  - Added operation group `AccountCapabilityHostsOperations`
  - Added operation group `AccountConnectionsOperations`
  - Added operation group `ProjectCapabilityHostsOperations`
  - Added operation group `ProjectConnectionsOperations`
  - Added operation group `ProjectsOperations`

## 13.7.0b1 (2025-05-15)

### Features Added

  - Client `CognitiveServicesManagementClient` added operation group `projects`
  - Client `CognitiveServicesManagementClient` added operation group `account_connection`
  - Client `CognitiveServicesManagementClient` added operation group `project_connection`
  - Client `CognitiveServicesManagementClient` added operation group `account_capability_hosts`
  - Client `CognitiveServicesManagementClient` added operation group `project_capability_hosts`
  - Model `AccountProperties` added property `network_injections`
  - Model `AccountProperties` added property `allow_project_management`
  - Model `AccountProperties` added property `default_project`
  - Model `AccountProperties` added property `associated_projects`
  - Model `DeploymentProperties` added property `spillover_deployment_name`
  - Enum `ProvisioningState` added member `CANCELED`
  - Added model `AADAuthTypeConnectionProperties`
  - Added model `AccessKeyAuthTypeConnectionProperties`
  - Added model `AccountKeyAuthTypeConnectionProperties`
  - Added model `ApiKeyAuthConnectionProperties`
  - Added model `CapabilityHost`
  - Added enum `CapabilityHostKind`
  - Added model `CapabilityHostProperties`
  - Added enum `CapabilityHostProvisioningState`
  - Added model `ConnectionAccessKey`
  - Added model `ConnectionAccountKey`
  - Added model `ConnectionApiKey`
  - Added enum `ConnectionAuthType`
  - Added enum `ConnectionCategory`
  - Added enum `ConnectionGroup`
  - Added model `ConnectionManagedIdentity`
  - Added model `ConnectionOAuth2`
  - Added model `ConnectionPersonalAccessToken`
  - Added model `ConnectionPropertiesV2`
  - Added model `ConnectionPropertiesV2BasicResource`
  - Added model `ConnectionPropertiesV2BasicResourceArmPaginatedResult`
  - Added model `ConnectionServicePrincipal`
  - Added model `ConnectionSharedAccessSignature`
  - Added model `ConnectionUpdateContent`
  - Added model `ConnectionUsernamePassword`
  - Added model `CustomKeys`
  - Added model `CustomKeysConnectionProperties`
  - Added model `ManagedIdentityAuthTypeConnectionProperties`
  - Added enum `ManagedPERequirement`
  - Added enum `ManagedPEStatus`
  - Added model `NetworkInjections`
  - Added model `NoneAuthTypeConnectionProperties`
  - Added model `OAuth2AuthTypeConnectionProperties`
  - Added model `PATAuthTypeConnectionProperties`
  - Added model `Project`
  - Added model `ProjectListResult`
  - Added model `ProjectProperties`
  - Added model `ResourceBase`
  - Added model `SASAuthTypeConnectionProperties`
  - Added enum `ScenarioType`
  - Added model `ServicePrincipalAuthTypeConnectionProperties`
  - Added model `UsernamePasswordAuthTypeConnectionProperties`
  - Added operation group `AccountCapabilityHostsOperations`
  - Added operation group `AccountConnectionOperations`
  - Added operation group `ProjectCapabilityHostsOperations`
  - Added operation group `ProjectConnectionOperations`
  - Added operation group `ProjectsOperations`

## 13.6.0 (2024-12-19)

### Features Added

  - Client `CognitiveServicesManagementClient` added method `calculate_model_capacity`
  - Client `CognitiveServicesManagementClient` added operation group `location_based_model_capacities`
  - Client `CognitiveServicesManagementClient` added operation group `model_capacities`
  - Client `CognitiveServicesManagementClient` added operation group `encryption_scopes`
  - Client `CognitiveServicesManagementClient` added operation group `rai_policies`
  - Client `CognitiveServicesManagementClient` added operation group `rai_blocklists`
  - Client `CognitiveServicesManagementClient` added operation group `rai_blocklist_items`
  - Client `CognitiveServicesManagementClient` added operation group `rai_content_filters`
  - Client `CognitiveServicesManagementClient` added operation group `network_security_perimeter_configurations`
  - Client `CognitiveServicesManagementClient` added operation group `defender_for_ai_settings`
  - Model `AccountModel` added property `publisher`
  - Model `AccountModel` added property `source_account`
  - Model `AccountProperties` added property `aml_workspace`
  - Model `AccountProperties` added property `rai_monitor_config`
  - Model `CapacityConfig` added property `allowed_values`
  - Model `CommitmentPlanAccountAssociation` added property `tags`
  - Model `Deployment` added property `tags`
  - Model `DeploymentModel` added property `publisher`
  - Model `DeploymentModel` added property `source_account`
  - Model `DeploymentProperties` added property `dynamic_throttling_enabled`
  - Model `DeploymentProperties` added property `current_capacity`
  - Model `DeploymentProperties` added property `capacity_settings`
  - Model `DeploymentProperties` added property `parent_deployment_name`
  - Model `Model` added property `description`
  - Enum `ModelLifecycleStatus` added member `DEPRECATED`
  - Enum `ModelLifecycleStatus` added member `DEPRECATING`
  - Enum `ModelLifecycleStatus` added member `STABLE`
  - Model `ModelSku` added property `cost`
  - Model `NetworkRuleSet` added property `bypass`
  - Added model `BillingMeterInfo`
  - Added enum `ByPassSelection`
  - Added model `CalculateModelCapacityParameter`
  - Added model `CalculateModelCapacityResult`
  - Added model `CalculateModelCapacityResultEstimatedCapacity`
  - Added enum `ContentLevel`
  - Added model `CustomBlocklistConfig`
  - Added model `DefenderForAISetting`
  - Added model `DefenderForAISettingResult`
  - Added enum `DefenderForAISettingState`
  - Added model `DeploymentCapacitySettings`
  - Added model `DeploymentSkuListResult`
  - Added model `EncryptionScope`
  - Added model `EncryptionScopeListResult`
  - Added model `EncryptionScopeProperties`
  - Added enum `EncryptionScopeProvisioningState`
  - Added enum `EncryptionScopeState`
  - Added model `ModelCapacityCalculatorWorkload`
  - Added model `ModelCapacityCalculatorWorkloadRequestParam`
  - Added model `ModelCapacityListResult`
  - Added model `ModelCapacityListResultValueItem`
  - Added model `ModelSkuCapacityProperties`
  - Added model `NetworkSecurityPerimeter`
  - Added model `NetworkSecurityPerimeterAccessRule`
  - Added model `NetworkSecurityPerimeterAccessRuleProperties`
  - Added model `NetworkSecurityPerimeterAccessRulePropertiesSubscriptionsItem`
  - Added model `NetworkSecurityPerimeterConfiguration`
  - Added model `NetworkSecurityPerimeterConfigurationAssociationInfo`
  - Added model `NetworkSecurityPerimeterConfigurationList`
  - Added model `NetworkSecurityPerimeterConfigurationProperties`
  - Added model `NetworkSecurityPerimeterProfileInfo`
  - Added enum `NspAccessRuleDirection`
  - Added model `ProvisioningIssue`
  - Added model `ProvisioningIssueProperties`
  - Added model `RaiBlockListItemsResult`
  - Added model `RaiBlockListResult`
  - Added model `RaiBlocklist`
  - Added model `RaiBlocklistConfig`
  - Added model `RaiBlocklistItem`
  - Added model `RaiBlocklistItemBulkRequest`
  - Added model `RaiBlocklistItemProperties`
  - Added model `RaiBlocklistProperties`
  - Added model `RaiContentFilter`
  - Added model `RaiContentFilterListResult`
  - Added model `RaiContentFilterProperties`
  - Added model `RaiMonitorConfig`
  - Added model `RaiPolicy`
  - Added model `RaiPolicyContentFilter`
  - Added enum `RaiPolicyContentSource`
  - Added model `RaiPolicyListResult`
  - Added enum `RaiPolicyMode`
  - Added model `RaiPolicyProperties`
  - Added enum `RaiPolicyType`
  - Added model `SkuResource`
  - Added model `UserOwnedAmlWorkspace`
  - Operation group `CognitiveServicesManagementClientOperationsMixin` added method `calculate_model_capacity`
  - Operation group `DeploymentsOperations` added method `begin_update`
  - Operation group `DeploymentsOperations` added method `list_skus`
  - Added operation group `DefenderForAISettingsOperations`
  - Added operation group `EncryptionScopesOperations`
  - Added operation group `LocationBasedModelCapacitiesOperations`
  - Added operation group `ModelCapacitiesOperations`
  - Added operation group `NetworkSecurityPerimeterConfigurationsOperations`
  - Added operation group `RaiBlocklistItemsOperations`
  - Added operation group `RaiBlocklistsOperations`
  - Added operation group `RaiContentFiltersOperations`
  - Added operation group `RaiPoliciesOperations`

## 13.5.0 (2023-07-21)

### Features Added

  - Added operation group ModelsOperations
  - Added operation group UsagesOperations
  - Model AccountModel has a new parameter is_default_version
  - Model AccountModel has a new parameter skus
  - Model AccountModel has a new parameter source
  - Model AccountProperties has a new parameter abuse_penalty
  - Model CommitmentPlanProperties has a new parameter provisioning_issues
  - Model Deployment has a new parameter sku
  - Model DeploymentModel has a new parameter source
  - Model DeploymentProperties has a new parameter rate_limits
  - Model DeploymentProperties has a new parameter version_upgrade_option
  - Model UsageListResult has a new parameter next_link

## 13.4.0 (2023-02-15)

### Features Added

  - Added operation CommitmentPlansOperations.begin_create_or_update_association
  - Added operation CommitmentPlansOperations.begin_create_or_update_plan
  - Added operation CommitmentPlansOperations.begin_delete_association
  - Added operation CommitmentPlansOperations.begin_delete_plan
  - Added operation CommitmentPlansOperations.begin_update_plan
  - Added operation CommitmentPlansOperations.get_association
  - Added operation CommitmentPlansOperations.get_plan
  - Added operation CommitmentPlansOperations.list_associations
  - Added operation CommitmentPlansOperations.list_plans_by_resource_group
  - Added operation CommitmentPlansOperations.list_plans_by_subscription
  - Model AccountModel has a new parameter finetune_capabilities
  - Model AccountModel has a new parameter lifecycle_status
  - Model AccountProperties has a new parameter commitment_plan_associations
  - Model AccountProperties has a new parameter locations
  - Model CommitmentPlan has a new parameter kind
  - Model CommitmentPlan has a new parameter location
  - Model CommitmentPlan has a new parameter sku
  - Model CommitmentPlan has a new parameter tags
  - Model CommitmentPlanProperties has a new parameter commitment_plan_guid
  - Model CommitmentPlanProperties has a new parameter provisioning_state

## 13.4.0b1 (2022-12-29)

### Features Added

  - Added operation CommitmentPlansOperations.begin_create_or_update_association
  - Added operation CommitmentPlansOperations.begin_create_or_update_plan
  - Added operation CommitmentPlansOperations.begin_delete_association
  - Added operation CommitmentPlansOperations.begin_delete_plan
  - Added operation CommitmentPlansOperations.begin_update_plan
  - Added operation CommitmentPlansOperations.get_association
  - Added operation CommitmentPlansOperations.get_plan
  - Added operation CommitmentPlansOperations.list_associations
  - Added operation CommitmentPlansOperations.list_plans_by_resource_group
  - Added operation CommitmentPlansOperations.list_plans_by_subscription
  - Model AccountModel has a new parameter finetune_capabilities
  - Model AccountModel has a new parameter lifecycle_status
  - Model AccountProperties has a new parameter commitment_plan_associations
  - Model AccountProperties has a new parameter locations
  - Model CommitmentPlan has a new parameter kind
  - Model CommitmentPlan has a new parameter location
  - Model CommitmentPlan has a new parameter sku
  - Model CommitmentPlan has a new parameter tags
  - Model CommitmentPlanProperties has a new parameter commitment_plan_guid
  - Model CommitmentPlanProperties has a new parameter provisioning_state

## 13.3.0 (2022-10-24)

### Features Added

  - Model AccountModel has a new parameter call_rate_limit
  - Model DeploymentModel has a new parameter call_rate_limit
  - Model DeploymentProperties has a new parameter call_rate_limit
  - Model DeploymentProperties has a new parameter capabilities
  - Model DeploymentProperties has a new parameter rai_policy_name

## 13.2.0 (2022-06-08)

**Features**

  - `scale_type` of Model DeploymentScaleType has a new Enum type STANDARD

## 13.1.0 (2022-03-25)

**Features**

  - Added operation AccountsOperations.list_models
  - Model AccountProperties has a new parameter deletion_date
  - Model AccountProperties has a new parameter dynamic_throttling_enabled
  - Model AccountProperties has a new parameter scheduled_purge_date
  - Model DeploymentScaleSettings has a new parameter active_capacity

## 13.0.0 (2021-11-15)

**Features**

  - Model DomainAvailability has a new parameter kind
  - Model CheckDomainAvailabilityParameter has a new parameter kind
  - Added operation group CommitmentPlansOperations
  - Added operation group CommitmentTiersOperations
  - Added operation group DeploymentsOperations

**Breaking changes**

  - Operation CognitiveServicesManagementClientOperationsMixin.check_domain_availability has a new signature

## 12.0.0 (2021-06-03)

**Features**

  - Model UserOwnedStorage has a new parameter identity_client_id
  - Model Sku has a new parameter family
  - Model Sku has a new parameter capacity
  - Model Sku has a new parameter size
  - Model PrivateEndpointConnection has a new parameter location
  - Model PrivateEndpointConnection has a new parameter system_data
  - Model PrivateEndpointConnection has a new parameter etag
  - Model PrivateEndpointConnectionProperties has a new parameter provisioning_state
  - Model KeyVaultProperties has a new parameter identity_client_id
  - Model PrivateLinkServiceConnectionState has a new parameter actions_required
  - Added operation PrivateEndpointConnectionsOperations.begin_create_or_update
  - Added operation PrivateEndpointConnectionsOperations.begin_delete
  - Added operation AccountsOperations.list_usages
  - Added operation AccountsOperations.begin_delete
  - Added operation AccountsOperations.get
  - Added operation AccountsOperations.begin_create
  - Added operation AccountsOperations.begin_update
  - Added operation group DeletedAccountsOperations

**Breaking changes**

  - Model PrivateLinkServiceConnectionState no longer has parameter action_required
  - Removed operation PrivateEndpointConnectionsOperations.create_or_update
  - Removed operation PrivateEndpointConnectionsOperations.delete
  - Removed operation AccountsOperations.delete
  - Removed operation AccountsOperations.create
  - Removed operation AccountsOperations.get_usages
  - Removed operation AccountsOperations.update
  - Removed operation AccountsOperations.get_properties

## 11.0.0 (2020-12-22)

**Features**

  - Model CognitiveServicesAccountProperties has a new parameter date_created

## 11.0.0b1 (2020-11-03)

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

## 6.3.0 (2020-10-09)

**Features**

  - Model CognitiveServicesAccountApiProperties has a new parameter website_name
  - Model CognitiveServicesAccountApiProperties has a new parameter super_user
  - Model CognitiveServicesAccountApiProperties has a new parameter aad_client_id
  - Model CognitiveServicesAccountApiProperties has a new parameter aad_tenant_id
  - Added operation PrivateEndpointConnectionsOperations.list

## 6.2.0 (2020-05-29)

**Features**

  - Model CognitiveServicesAccountProperties has a new parameter public_network_access
  - Model CognitiveServicesAccountProperties has a new parameter private_endpoint_connections
  - Model CognitiveServicesAccountProperties has a new parameter capabilities
  - Added operation group PrivateEndpointConnectionsOperations
  - Added operation group PrivateLinkResourcesOperations

## 6.1.0 (2020-03-25)

**Features**

  - Model CognitiveServicesAccount has a new parameter identity
  - Model CognitiveServicesAccountProperties has a new parameter user_owned_storage
  - Model CognitiveServicesAccountProperties has a new parameter encryption

## 6.0.0 (2020-02-07)

**Features**

- Model CognitiveServicesAccount has a new parameter properties
- Added operation CognitiveServicesManagementClientOperationsMixin.check_sku_availability

**Breaking changes**

- Operation AccountsOperations.create has a new signature
- Model CognitiveServicesAccount no longer has parameter network_acls
- Model CognitiveServicesAccount no longer has parameter provisioning_state
- Model CognitiveServicesAccount no longer has parameter internal_id
- Model CognitiveServicesAccount no longer has parameter custom_sub_domain_name
- Model CognitiveServicesAccount no longer has parameter endpoint
- Model NetworkRuleSet no longer has parameter bypass
- Operation AccountsOperations.update has a new signature
- Removed operation group CheckSkuAvailabilityOperations

## 5.0.0 (2019-06-21)

**Features**

  - Model CognitiveServicesAccount has a new parameter network_acls
  - Add operation check_domain_availability

**General Breaking changes**

This version uses a next-generation code generator that *might*
introduce breaking changes for some imports. In summary, some modules
were incorrectly visible/importable and have been renamed. This fixed
several issues caused by usage of classes that were not supposed to be
used in the first place.

  - CognitiveServicesManagementClient cannot be imported from
    `azure.mgmt.cognitiveservices.v20xx_yy_zz.cognitive_services_management_client`
    anymore (import from `azure.mgmt.cognitiveservices.v20xx_yy_zz`
    works like before)
  - CognitiveServicesManagementClientConfiguration import has been moved
    from
    `azure.mgmt.cognitiveservices.v20xx_yy_zz.cognitive_services_management_client`
    to `azure.mgmt.cognitiveservices.v20xx_yy_zz`
  - A model `MyClass` from a "models" sub-module cannot be imported
    anymore using
    `azure.mgmt.cognitiveservices.v20xx_yy_zz.models.my_class`
    (import from `azure.mgmt.cognitiveservices.v20xx_yy_zz.models`
    works like before)
  - An operation class `MyClassOperations` from an `operations`
    sub-module cannot be imported anymore using
    `azure.mgmt.cognitiveservices.v20xx_yy_zz.operations.my_class_operations`
    (import from
    `azure.mgmt.cognitiveservices.v20xx_yy_zz.operations` works like
    before)

Last but not least, HTTP connection pooling is now enabled by default.
You should always use a client as a context manager, or call close(), or
use no more than one client per process.

## 4.0.0 (2019-05-01)

**Features**

  - Model CognitiveServicesAccount has a new parameter
    custom_sub_domain_name
  - Model CognitiveServicesAccountUpdateParameters has a new parameter
    properties
  - Operation AccountsOperations.update now takes optional properties

**Breaking changes**

  - Remove limited enum Kind and SkuName. Replace all usage by a simple
    string (e.g. "Bing.SpellCheck.v7")

## 3.0.0 (2018-05-21)

**General Breaking changes**

This version uses a next-generation code generator that *might*
introduce breaking changes.

  - Model signatures now use only keyword-argument syntax. All
    positional arguments must be re-written as keyword-arguments. To
    keep auto-completion in most cases, models are now generated for
    Python 2 and Python 3. Python 3 uses the "*" syntax for
    keyword-only arguments.
  - Enum types now use the "str" mixin (class AzureEnum(str, Enum)) to
    improve the behavior when unrecognized enum values are encountered.
    While this is not a breaking change, the distinctions are important,
    and are documented here:
    <https://docs.python.org/3/library/enum.html#others> At a glance:
      - "is" should not be used at all.
      - "format" will return the string value, where "%s" string
        formatting will return `NameOfEnum.stringvalue`. Format syntax
        should be prefered.
  - New Long Running Operation:
      - Return type changes from
        `msrestazure.azure_operation.AzureOperationPoller` to
        `msrest.polling.LROPoller`. External API is the same.
      - Return type is now **always** a `msrest.polling.LROPoller`,
        regardless of the optional parameters used.
      - The behavior has changed when using `raw=True`. Instead of
        returning the initial call result as `ClientRawResponse`,
        without polling, now this returns an LROPoller. After polling,
        the final resource will be returned as a `ClientRawResponse`.
      - New `polling` parameter. The default behavior is
        `Polling=True` which will poll using ARM algorithm. When
        `Polling=False`, the response of the initial call will be
        returned without polling.
      - `polling` parameter accepts instances of subclasses of
        `msrest.polling.PollingMethod`.
      - `add_done_callback` will no longer raise if called after
        polling is finished, but will instead execute the callback right
        away.

**Features**

  - Add "resource_skus" operation group
  - Update SKU list
  - Add "accounts.get_usages" operation
  - Client class can be used as a context manager to keep the underlying
    HTTP session open for performance

**Bugfixes**

  - Compatibility of the sdist with wheel 0.31.0

## 2.0.0 (2017-10-26)

**Breaking changes**

  - remove "location" as a constructor parameter
  - sku_name in "check_sku_availability" result is now a str (from an
    enum)
  - merge "cognitive_services_accounts" into "accounts" operation
    group
  - "key_name" is now required to regenerate keys
  - "location/skus/kind/type" are now required for "list" available skus

## 1.0.0 (2017-05-01)

  - No changes, this is the 0.30.0 approved as stable.

## 0.30.0 (2017-05-01)

  - Initial Release (ApiVersion 2017-04-18)
  - This wheel package is now built with the azure wheel extension
