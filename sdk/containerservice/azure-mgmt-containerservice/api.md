```py
namespace azure.mgmt.containerservice

    class azure.mgmt.containerservice.ContainerServiceClient: implements ContextManager 
        agent_fabric_memberships: AgentFabricMembershipsOperations
        agent_pools: AgentPoolsOperations
        alert_configurations: AlertConfigurationsOperations
        container_service: ContainerServiceOperations
        identity_bindings: IdentityBindingsOperations
        jwt_authenticators: JWTAuthenticatorsOperations
        load_balancers: LoadBalancersOperations
        machines: MachinesOperations
        maintenance_configurations: MaintenanceConfigurationsOperations
        maintenance_windows: MaintenanceWindowsOperations
        managed_cluster_snapshots: ManagedClusterSnapshotsOperations
        managed_clusters: ManagedClustersOperations
        managed_namespaces: ManagedNamespacesOperations
        mesh_memberships: MeshMembershipsOperations
        operation_status_result: OperationStatusResultOperations
        operations: Operations
        private_endpoint_connections: PrivateEndpointConnectionsOperations
        private_link_resources: PrivateLinkResourcesOperations
        resolve_private_link_service_id: ResolvePrivateLinkServiceIdOperations
        snapshots: SnapshotsOperations
        trusted_access_role_bindings: TrustedAccessRoleBindingsOperations
        trusted_access_roles: TrustedAccessRolesOperations
        upgrade_insights: UpgradeInsightsOperations
        vm_skus: VmSkusOperations

        def __init__(
                self, 
                credential: TokenCredential, 
                subscription_id: str, 
                base_url: Optional[str] = None, 
                *, 
                api_version: str = ..., 
                cloud_setting: Optional[AzureClouds] = ..., 
                polling_interval: Optional[int] = ..., 
                **kwargs: Any
            ) -> None: ...

        def close(self) -> None: ...

        def send_request(
                self, 
                request: HttpRequest, 
                *, 
                stream: bool = False, 
                **kwargs: Any
            ) -> HttpResponse: ...


namespace azure.mgmt.containerservice.aio

    class azure.mgmt.containerservice.aio.ContainerServiceClient: implements AsyncContextManager 
        agent_fabric_memberships: AgentFabricMembershipsOperations
        agent_pools: AgentPoolsOperations
        alert_configurations: AlertConfigurationsOperations
        container_service: ContainerServiceOperations
        identity_bindings: IdentityBindingsOperations
        jwt_authenticators: JWTAuthenticatorsOperations
        load_balancers: LoadBalancersOperations
        machines: MachinesOperations
        maintenance_configurations: MaintenanceConfigurationsOperations
        maintenance_windows: MaintenanceWindowsOperations
        managed_cluster_snapshots: ManagedClusterSnapshotsOperations
        managed_clusters: ManagedClustersOperations
        managed_namespaces: ManagedNamespacesOperations
        mesh_memberships: MeshMembershipsOperations
        operation_status_result: OperationStatusResultOperations
        operations: Operations
        private_endpoint_connections: PrivateEndpointConnectionsOperations
        private_link_resources: PrivateLinkResourcesOperations
        resolve_private_link_service_id: ResolvePrivateLinkServiceIdOperations
        snapshots: SnapshotsOperations
        trusted_access_role_bindings: TrustedAccessRoleBindingsOperations
        trusted_access_roles: TrustedAccessRolesOperations
        upgrade_insights: UpgradeInsightsOperations
        vm_skus: VmSkusOperations

        def __init__(
                self, 
                credential: AsyncTokenCredential, 
                subscription_id: str, 
                base_url: Optional[str] = None, 
                *, 
                api_version: str = ..., 
                cloud_setting: Optional[AzureClouds] = ..., 
                polling_interval: Optional[int] = ..., 
                **kwargs: Any
            ) -> None: ...

        async def close(self) -> None: ...

        def send_request(
                self, 
                request: HttpRequest, 
                *, 
                stream: bool = False, 
                **kwargs: Any
            ) -> Awaitable[AsyncHttpResponse]: ...


namespace azure.mgmt.containerservice.aio.operations

    class azure.mgmt.containerservice.aio.operations.AgentFabricMembershipsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_fabric_membership_name: str, 
                resource: AgentFabricMembership, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[AgentFabricMembership]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_fabric_membership_name: str, 
                resource: AgentFabricMembership, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[AgentFabricMembership]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_fabric_membership_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[AgentFabricMembership]: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'agent_fabric_membership_name']}, api_versions_list=['2026-10-02-preview'])
        async def begin_delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_fabric_membership_name: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'agent_fabric_membership_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        async def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_fabric_membership_name: str, 
                **kwargs: Any
            ) -> AgentFabricMembership: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list_by_managed_cluster(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[AgentFabricMembership]: ...


    class azure.mgmt.containerservice.aio.operations.AgentPoolsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def begin_abort_latest_operation(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'agent_pool_name']}, api_versions_list=['2026-10-02-preview'])
        async def begin_complete_upgrade(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                parameters: AgentPool, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> AsyncLROPoller[AgentPool]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                parameters: AgentPool, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> AsyncLROPoller[AgentPool]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> AsyncLROPoller[AgentPool]: ...

        @distributed_trace_async
        async def begin_delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                *, 
                etag: Optional[str] = ..., 
                ignore_pod_disruption_budget: Optional[bool] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @overload
        async def begin_delete_machines(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                machines: AgentPoolDeleteMachinesParameter, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @overload
        async def begin_delete_machines(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                machines: AgentPoolDeleteMachinesParameter, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @overload
        async def begin_delete_machines(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                machines: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @overload
        async def begin_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                parameters: AgentPoolUpdate, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> AsyncLROPoller[AgentPool]: ...

        @overload
        async def begin_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                parameters: AgentPoolUpdate, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> AsyncLROPoller[AgentPool]: ...

        @overload
        async def begin_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> AsyncLROPoller[AgentPool]: ...

        @distributed_trace_async
        async def begin_upgrade_node_image_version(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                **kwargs: Any
            ) -> AgentPool: ...

        @distributed_trace_async
        async def get_available_agent_pool_versions(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> AgentPoolAvailableVersions: ...

        @distributed_trace_async
        async def get_upgrade_profile(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                **kwargs: Any
            ) -> AgentPoolUpgradeProfile: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[AgentPool]: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'agent_pool_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        async def list_bootstrap_data(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                **kwargs: Any
            ) -> PoolBootstrapData: ...


    class azure.mgmt.containerservice.aio.operations.AlertConfigurationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                configuration_name: str, 
                resource: AlertConfiguration, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[AlertConfiguration]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                configuration_name: str, 
                resource: AlertConfiguration, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[AlertConfiguration]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                configuration_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[AlertConfiguration]: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'configuration_name']}, api_versions_list=['2026-10-02-preview'])
        async def begin_delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                configuration_name: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'configuration_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        async def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                configuration_name: str, 
                **kwargs: Any
            ) -> AlertConfiguration: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list_by_managed_cluster(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[AlertConfiguration]: ...


    class azure.mgmt.containerservice.aio.operations.ContainerServiceOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list_node_image_versions(
                self, 
                location: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[NodeImageVersion]: ...


    class azure.mgmt.containerservice.aio.operations.IdentityBindingsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                identity_binding_name: str, 
                parameters: IdentityBinding, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[IdentityBinding]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                identity_binding_name: str, 
                parameters: IdentityBinding, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[IdentityBinding]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                identity_binding_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[IdentityBinding]: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-04-01', params_added_on={'2026-04-01': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'identity_binding_name']}, api_versions_list=['2026-04-01', '2026-05-01', '2026-06-01', '2026-07-01', '2026-08-01', '2026-09-01', '2026-10-01', '2026-10-02-preview'])
        async def begin_delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                identity_binding_name: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-04-01', params_added_on={'2026-04-01': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'identity_binding_name', 'accept']}, api_versions_list=['2026-04-01', '2026-05-01', '2026-06-01', '2026-07-01', '2026-08-01', '2026-09-01', '2026-10-01', '2026-10-02-preview'])
        async def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                identity_binding_name: str, 
                **kwargs: Any
            ) -> IdentityBinding: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-04-01', params_added_on={'2026-04-01': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'accept']}, api_versions_list=['2026-04-01', '2026-05-01', '2026-06-01', '2026-07-01', '2026-08-01', '2026-09-01', '2026-10-01', '2026-10-02-preview'])
        def list_by_managed_cluster(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[IdentityBinding]: ...


    class azure.mgmt.containerservice.aio.operations.JWTAuthenticatorsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                jwt_authenticator_name: str, 
                parameters: JWTAuthenticator, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[JWTAuthenticator]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                jwt_authenticator_name: str, 
                parameters: JWTAuthenticator, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[JWTAuthenticator]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                jwt_authenticator_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[JWTAuthenticator]: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'jwt_authenticator_name']}, api_versions_list=['2026-10-02-preview'])
        async def begin_delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                jwt_authenticator_name: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'jwt_authenticator_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        async def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                jwt_authenticator_name: str, 
                **kwargs: Any
            ) -> JWTAuthenticator: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list_by_managed_cluster(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[JWTAuthenticator]: ...


    class azure.mgmt.containerservice.aio.operations.LoadBalancersOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'load_balancer_name']}, api_versions_list=['2026-10-02-preview'])
        async def begin_delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                load_balancer_name: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @overload
        async def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                load_balancer_name: str, 
                parameters: LoadBalancer, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LoadBalancer: ...

        @overload
        async def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                load_balancer_name: str, 
                parameters: LoadBalancer, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LoadBalancer: ...

        @overload
        async def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                load_balancer_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LoadBalancer: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'load_balancer_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        async def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                load_balancer_name: str, 
                **kwargs: Any
            ) -> LoadBalancer: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list_by_managed_cluster(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[LoadBalancer]: ...


    class azure.mgmt.containerservice.aio.operations.MachinesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                machine_name: str, 
                parameters: Machine, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> AsyncLROPoller[Machine]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                machine_name: str, 
                parameters: Machine, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> AsyncLROPoller[Machine]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                machine_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> AsyncLROPoller[Machine]: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                machine_name: str, 
                **kwargs: Any
            ) -> Machine: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[Machine]: ...


    class azure.mgmt.containerservice.aio.operations.MaintenanceConfigurationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                config_name: str, 
                parameters: MaintenanceConfiguration, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MaintenanceConfiguration: ...

        @overload
        async def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                config_name: str, 
                parameters: MaintenanceConfiguration, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MaintenanceConfiguration: ...

        @overload
        async def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                config_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MaintenanceConfiguration: ...

        @distributed_trace_async
        async def delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                config_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                config_name: str, 
                **kwargs: Any
            ) -> MaintenanceConfiguration: ...

        @distributed_trace
        def list_by_managed_cluster(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[MaintenanceConfiguration]: ...


    class azure.mgmt.containerservice.aio.operations.MaintenanceWindowsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                maintenance_window_name: str, 
                resource: MaintenanceWindowResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[MaintenanceWindowResource]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                maintenance_window_name: str, 
                resource: MaintenanceWindowResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[MaintenanceWindowResource]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                maintenance_window_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[MaintenanceWindowResource]: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'maintenance_window_name']}, api_versions_list=['2026-10-02-preview'])
        async def begin_delete(
                self, 
                resource_group_name: str, 
                maintenance_window_name: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'maintenance_window_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        async def get(
                self, 
                resource_group_name: str, 
                maintenance_window_name: str, 
                **kwargs: Any
            ) -> MaintenanceWindowResource: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list(
                self, 
                resource_group_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[MaintenanceWindowResource]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list_by_subscription(self, **kwargs: Any) -> AsyncItemPaged[MaintenanceWindowResource]: ...

        @overload
        async def update_tags(
                self, 
                resource_group_name: str, 
                maintenance_window_name: str, 
                properties: TagsObject, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MaintenanceWindowResource: ...

        @overload
        async def update_tags(
                self, 
                resource_group_name: str, 
                maintenance_window_name: str, 
                properties: TagsObject, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MaintenanceWindowResource: ...

        @overload
        async def update_tags(
                self, 
                resource_group_name: str, 
                maintenance_window_name: str, 
                properties: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MaintenanceWindowResource: ...


    class azure.mgmt.containerservice.aio.operations.ManagedClusterSnapshotsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: ManagedClusterSnapshot, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ManagedClusterSnapshot: ...

        @overload
        async def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: ManagedClusterSnapshot, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ManagedClusterSnapshot: ...

        @overload
        async def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ManagedClusterSnapshot: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name']}, api_versions_list=['2026-10-02-preview'])
        async def delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        async def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> ManagedClusterSnapshot: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list(self, **kwargs: Any) -> AsyncItemPaged[ManagedClusterSnapshot]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list_by_resource_group(
                self, 
                resource_group_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[ManagedClusterSnapshot]: ...

        @overload
        async def update_tags(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: TagsObject, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ManagedClusterSnapshot: ...

        @overload
        async def update_tags(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: TagsObject, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ManagedClusterSnapshot: ...

        @overload
        async def update_tags(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ManagedClusterSnapshot: ...


    class azure.mgmt.containerservice.aio.operations.ManagedClustersOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def begin_abort_latest_operation(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: ManagedCluster, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> AsyncLROPoller[ManagedCluster]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: ManagedCluster, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> AsyncLROPoller[ManagedCluster]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> AsyncLROPoller[ManagedCluster]: ...

        @distributed_trace_async
        @api_version_validation(params_added_on={'2026-10-02-preview': ['ignore_pod_disruption_budget']}, api_versions_list=['2025-10-01', '2026-01-01', '2026-02-01', '2026-03-01', '2026-04-01', '2026-05-01', '2026-06-01', '2026-07-01', '2026-08-01', '2026-09-01', '2026-10-01', '2026-10-02-preview'])
        async def begin_delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                *, 
                etag: Optional[str] = ..., 
                ignore_pod_disruption_budget: Optional[bool] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @overload
        async def begin_rebalance_load_balancers(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: RebalanceLoadBalancersRequestBody, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @overload
        async def begin_rebalance_load_balancers(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: RebalanceLoadBalancersRequestBody, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @overload
        async def begin_rebalance_load_balancers(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @overload
        async def begin_reset_aad_profile(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: ManagedClusterAADProfile, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @overload
        async def begin_reset_aad_profile(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: ManagedClusterAADProfile, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @overload
        async def begin_reset_aad_profile(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @overload
        async def begin_reset_service_principal_profile(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: ManagedClusterServicePrincipalProfile, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @overload
        async def begin_reset_service_principal_profile(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: ManagedClusterServicePrincipalProfile, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @overload
        async def begin_reset_service_principal_profile(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @distributed_trace_async
        async def begin_rotate_cluster_certificates(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @distributed_trace_async
        async def begin_rotate_service_account_signing_keys(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @overload
        async def begin_run_command(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                request_payload: RunCommandRequest, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[RunCommandResult]: ...

        @overload
        async def begin_run_command(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                request_payload: RunCommandRequest, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[RunCommandResult]: ...

        @overload
        async def begin_run_command(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                request_payload: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[RunCommandResult]: ...

        @distributed_trace_async
        async def begin_start(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @distributed_trace_async
        async def begin_stop(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @overload
        async def begin_update_tags(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: TagsObject, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> AsyncLROPoller[ManagedCluster]: ...

        @overload
        async def begin_update_tags(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: TagsObject, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> AsyncLROPoller[ManagedCluster]: ...

        @overload
        async def begin_update_tags(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> AsyncLROPoller[ManagedCluster]: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> ManagedCluster: ...

        @distributed_trace_async
        async def get_access_profile(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                role_name: str, 
                **kwargs: Any
            ) -> ManagedClusterAccessProfile: ...

        @distributed_trace_async
        async def get_command_result(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                command_id: str, 
                **kwargs: Any
            ) -> Optional[RunCommandResult]: ...

        @distributed_trace_async
        async def get_guardrails_versions(
                self, 
                location: str, 
                version: str, 
                **kwargs: Any
            ) -> GuardrailsAvailableVersion: ...

        @distributed_trace_async
        async def get_mesh_revision_profile(
                self, 
                location: str, 
                mode: str, 
                **kwargs: Any
            ) -> MeshRevisionProfile: ...

        @distributed_trace_async
        async def get_mesh_upgrade_profile(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                mode: str, 
                **kwargs: Any
            ) -> MeshUpgradeProfile: ...

        @distributed_trace_async
        async def get_safeguards_versions(
                self, 
                location: str, 
                version: str, 
                **kwargs: Any
            ) -> SafeguardsAvailableVersion: ...

        @distributed_trace_async
        async def get_upgrade_profile(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> ManagedClusterUpgradeProfile: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> AsyncItemPaged[ManagedCluster]: ...

        @distributed_trace
        def list_by_resource_group(
                self, 
                resource_group_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[ManagedCluster]: ...

        @distributed_trace_async
        async def list_cluster_admin_credentials(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                *, 
                server_fqdn: Optional[str] = ..., 
                **kwargs: Any
            ) -> CredentialResults: ...

        @distributed_trace_async
        async def list_cluster_monitoring_user_credentials(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                *, 
                server_fqdn: Optional[str] = ..., 
                **kwargs: Any
            ) -> CredentialResults: ...

        @distributed_trace_async
        async def list_cluster_user_credentials(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                *, 
                format: Optional[Union[str, Format]] = ..., 
                server_fqdn: Optional[str] = ..., 
                **kwargs: Any
            ) -> CredentialResults: ...

        @distributed_trace
        def list_guardrails_versions(
                self, 
                location: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[GuardrailsAvailableVersion]: ...

        @distributed_trace_async
        async def list_kubernetes_versions(
                self, 
                location: str, 
                **kwargs: Any
            ) -> KubernetesVersionListResult: ...

        @distributed_trace
        def list_mesh_revision_profiles(
                self, 
                location: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[MeshRevisionProfile]: ...

        @distributed_trace
        def list_mesh_upgrade_profiles(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[MeshUpgradeProfile]: ...

        @distributed_trace
        def list_outbound_network_dependencies_endpoints(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[OutboundEnvironmentEndpoint]: ...

        @distributed_trace
        def list_safeguards_versions(
                self, 
                location: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[SafeguardsAvailableVersion]: ...


    class azure.mgmt.containerservice.aio.operations.ManagedNamespacesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                managed_namespace_name: str, 
                parameters: ManagedNamespace, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ManagedNamespace]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                managed_namespace_name: str, 
                parameters: ManagedNamespace, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ManagedNamespace]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                managed_namespace_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ManagedNamespace]: ...

        @distributed_trace_async
        async def begin_delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                managed_namespace_name: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                managed_namespace_name: str, 
                **kwargs: Any
            ) -> ManagedNamespace: ...

        @distributed_trace
        def list_by_managed_cluster(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[ManagedNamespace]: ...

        @distributed_trace_async
        async def list_credential(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                managed_namespace_name: str, 
                **kwargs: Any
            ) -> CredentialResults: ...

        @overload
        async def update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                managed_namespace_name: str, 
                parameters: TagsObject, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ManagedNamespace: ...

        @overload
        async def update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                managed_namespace_name: str, 
                parameters: TagsObject, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ManagedNamespace: ...

        @overload
        async def update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                managed_namespace_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ManagedNamespace: ...


    class azure.mgmt.containerservice.aio.operations.MeshMembershipsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                mesh_membership_name: str, 
                parameters: MeshMembership, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[MeshMembership]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                mesh_membership_name: str, 
                parameters: MeshMembership, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[MeshMembership]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                mesh_membership_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[MeshMembership]: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'mesh_membership_name']}, api_versions_list=['2026-10-02-preview'])
        async def begin_delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                mesh_membership_name: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'mesh_membership_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        async def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                mesh_membership_name: str, 
                **kwargs: Any
            ) -> MeshMembership: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list_by_managed_cluster(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[MeshMembership]: ...


    class azure.mgmt.containerservice.aio.operations.OperationStatusResultOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'operation_id', 'accept']}, api_versions_list=['2026-10-02-preview'])
        async def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                operation_id: str, 
                **kwargs: Any
            ) -> OperationStatusResult: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'agent_pool_name', 'operation_id', 'accept']}, api_versions_list=['2026-10-02-preview'])
        async def get_by_agent_pool(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                operation_id: str, 
                **kwargs: Any
            ) -> OperationStatusResult: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[OperationStatusResult]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'agent_pool_name', 'active_only', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list_by_agent_pool(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                *, 
                active_only: Optional[bool] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[OperationStatusResult]: ...


    class azure.mgmt.containerservice.aio.operations.Operations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> AsyncItemPaged[OperationValue]: ...


    class azure.mgmt.containerservice.aio.operations.PrivateEndpointConnectionsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def begin_delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                private_endpoint_connection_name: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                private_endpoint_connection_name: str, 
                **kwargs: Any
            ) -> PrivateEndpointConnection: ...

        @distributed_trace_async
        async def list(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> PrivateEndpointConnectionListResult: ...

        @overload
        async def update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                private_endpoint_connection_name: str, 
                parameters: PrivateEndpointConnection, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PrivateEndpointConnection: ...

        @overload
        async def update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                private_endpoint_connection_name: str, 
                parameters: PrivateEndpointConnection, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PrivateEndpointConnection: ...

        @overload
        async def update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                private_endpoint_connection_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PrivateEndpointConnection: ...


    class azure.mgmt.containerservice.aio.operations.PrivateLinkResourcesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def list(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> PrivateLinkResourcesListResult: ...


    class azure.mgmt.containerservice.aio.operations.ResolvePrivateLinkServiceIdOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def post(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: PrivateLinkResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PrivateLinkResource: ...

        @overload
        async def post(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: PrivateLinkResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PrivateLinkResource: ...

        @overload
        async def post(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PrivateLinkResource: ...


    class azure.mgmt.containerservice.aio.operations.SnapshotsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: Snapshot, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Snapshot: ...

        @overload
        async def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: Snapshot, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Snapshot: ...

        @overload
        async def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Snapshot: ...

        @distributed_trace_async
        async def delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> Snapshot: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> AsyncItemPaged[Snapshot]: ...

        @distributed_trace
        def list_by_resource_group(
                self, 
                resource_group_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[Snapshot]: ...

        @overload
        async def update_tags(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: TagsObject, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Snapshot: ...

        @overload
        async def update_tags(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: TagsObject, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Snapshot: ...

        @overload
        async def update_tags(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Snapshot: ...


    class azure.mgmt.containerservice.aio.operations.TrustedAccessRoleBindingsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                trusted_access_role_binding_name: str, 
                trusted_access_role_binding: TrustedAccessRoleBinding, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[TrustedAccessRoleBinding]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                trusted_access_role_binding_name: str, 
                trusted_access_role_binding: TrustedAccessRoleBinding, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[TrustedAccessRoleBinding]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                trusted_access_role_binding_name: str, 
                trusted_access_role_binding: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[TrustedAccessRoleBinding]: ...

        @distributed_trace_async
        async def begin_delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                trusted_access_role_binding_name: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                trusted_access_role_binding_name: str, 
                **kwargs: Any
            ) -> TrustedAccessRoleBinding: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[TrustedAccessRoleBinding]: ...


    class azure.mgmt.containerservice.aio.operations.TrustedAccessRolesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list(
                self, 
                location: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[TrustedAccessRole]: ...


    class azure.mgmt.containerservice.aio.operations.UpgradeInsightsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def generate(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                body: GenerateUpgradeInsightsContent, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UpgradeInsight: ...

        @overload
        async def generate(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                body: GenerateUpgradeInsightsContent, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UpgradeInsight: ...

        @overload
        async def generate(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UpgradeInsight: ...

        @distributed_trace_async
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'upgrade_insight_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        async def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                upgrade_insight_name: str, 
                **kwargs: Any
            ) -> UpgradeInsight: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[UpgradeInsight]: ...


    class azure.mgmt.containerservice.aio.operations.VmSkusOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list(
                self, 
                location: str, 
                *, 
                include_extended_locations: Optional[bool] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[ResourceSku]: ...


namespace azure.mgmt.containerservice.models

    class azure.mgmt.containerservice.models.AbsoluteMonthlySchedule(_Model):
        day_of_month: int
        interval_months: int

        @overload
        def __init__(
                self, 
                *, 
                day_of_month: int, 
                interval_months: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AccelerationMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BPF_VETH = "BpfVeth"
        NONE = "None"


    class azure.mgmt.containerservice.models.AccessProfile(_Model):
        kube_config: Optional[bytes]

        @overload
        def __init__(
                self, 
                *, 
                kube_config: Optional[bytes] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AddonAutoscaling(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DISABLED = "Disabled"
        ENABLED = "Enabled"


    class azure.mgmt.containerservice.models.AdoptionPolicy(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ALWAYS = "Always"
        IF_IDENTICAL = "IfIdentical"
        NEVER = "Never"


    class azure.mgmt.containerservice.models.AdvancedNetworkPolicies(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FQDN = "FQDN"
        L7 = "L7"
        NONE = "None"


    class azure.mgmt.containerservice.models.AdvancedNetworking(_Model):
        enabled: Optional[bool]
        observability: Optional[AdvancedNetworkingObservability]
        performance: Optional[AdvancedNetworkingPerformance]
        security: Optional[AdvancedNetworkingSecurity]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ..., 
                observability: Optional[AdvancedNetworkingObservability] = ..., 
                performance: Optional[AdvancedNetworkingPerformance] = ..., 
                security: Optional[AdvancedNetworkingSecurity] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AdvancedNetworkingObservability(_Model):
        enabled: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AdvancedNetworkingPerformance(_Model):
        acceleration_mode: Optional[Union[str, AccelerationMode]]

        @overload
        def __init__(
                self, 
                *, 
                acceleration_mode: Optional[Union[str, AccelerationMode]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AdvancedNetworkingSecurity(_Model):
        advanced_network_policies: Optional[Union[str, AdvancedNetworkPolicies]]
        enabled: Optional[bool]
        transit_encryption: Optional[AdvancedNetworkingSecurityTransitEncryption]

        @overload
        def __init__(
                self, 
                *, 
                advanced_network_policies: Optional[Union[str, AdvancedNetworkPolicies]] = ..., 
                enabled: Optional[bool] = ..., 
                transit_encryption: Optional[AdvancedNetworkingSecurityTransitEncryption] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AdvancedNetworkingSecurityTransitEncryption(_Model):
        type: Optional[Union[str, TransitEncryptionType]]

        @overload
        def __init__(
                self, 
                *, 
                type: Optional[Union[str, TransitEncryptionType]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentFabricMembership(ProxyResource):
        id: str
        managed_by: str
        name: str
        properties: Optional[AgentFabricMembershipProperties]
        sku: AgentFabricMembershipSku
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                managed_by: str, 
                properties: Optional[AgentFabricMembershipProperties] = ..., 
                sku: AgentFabricMembershipSku
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentFabricMembershipProperties(_Model):
        provisioning_state: Optional[Union[str, AgentFabricMembershipProvisioningState]]


    class azure.mgmt.containerservice.models.AgentFabricMembershipProvisioningState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CANCELED = "Canceled"
        CREATING = "Creating"
        DELETING = "Deleting"
        FAILED = "Failed"
        SUCCEEDED = "Succeeded"
        UPDATING = "Updating"


    class azure.mgmt.containerservice.models.AgentFabricMembershipSku(_Model):
        name: Union[str, AgentFabricMembershipSkuName]

        @overload
        def __init__(
                self, 
                *, 
                name: Union[str, AgentFabricMembershipSkuName]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentFabricMembershipSkuName(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PREMIUM = "Premium"
        STANDARD = "Standard"


    class azure.mgmt.containerservice.models.AgentPool(ProxyResource):
        id: str
        name: str
        properties: Optional[AgentPoolManagedClusterAgentPoolProfileProperties]
        system_data: SystemData
        type: str

        def __getattr__(self, name: str) -> Any: ...

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[AgentPoolManagedClusterAgentPoolProfileProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...

        def __setattr__(
                self, 
                key: str, 
                value: Any
            ) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolArtifactStreamingProfile(_Model):
        enabled: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolAvailableVersions(_Model):
        id: Optional[str]
        name: Optional[str]
        properties: AgentPoolAvailableVersionsProperties
        type: Optional[str]

        def __getattr__(self, name: str) -> Any: ...

        @overload
        def __init__(
                self, 
                *, 
                properties: AgentPoolAvailableVersionsProperties
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...

        def __setattr__(
                self, 
                key: str, 
                value: Any
            ) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolAvailableVersionsProperties(_Model):
        agent_pool_versions: Optional[list[AgentPoolAvailableVersionsPropertiesAgentPoolVersionsItem]]

        @overload
        def __init__(
                self, 
                *, 
                agent_pool_versions: Optional[list[AgentPoolAvailableVersionsPropertiesAgentPoolVersionsItem]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolAvailableVersionsPropertiesAgentPoolVersionsItem(_Model):
        default: Optional[bool]
        is_preview: Optional[bool]
        kubernetes_version: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                default: Optional[bool] = ..., 
                is_preview: Optional[bool] = ..., 
                kubernetes_version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolBlueGreenUpgradeSettings(_Model):
        batch_soak_duration_in_minutes: Optional[int]
        drain_batch_size: Optional[str]
        drain_timeout_in_minutes: Optional[int]
        final_soak_duration_in_minutes: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                batch_soak_duration_in_minutes: Optional[int] = ..., 
                drain_batch_size: Optional[str] = ..., 
                drain_timeout_in_minutes: Optional[int] = ..., 
                final_soak_duration_in_minutes: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolDeleteMachinesParameter(_Model):
        machine_names: list[str]

        @overload
        def __init__(
                self, 
                *, 
                machine_names: list[str]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolFlexNodesProfile(_Model):
        disconnect_tolerance: Optional[DisconnectToleranceProfile]

        @overload
        def __init__(
                self, 
                *, 
                disconnect_tolerance: Optional[DisconnectToleranceProfile] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolGatewayProfile(_Model):
        public_ip_prefix_size: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                public_ip_prefix_size: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolGenerateUpgradeInsightsContent(GenerateUpgradeInsightsContent, discriminator='AgentPool'):
        agent_pool_name: str
        target_kubernetes_version: str
        upgrade_type: Literal[UpgradeType.AGENT_POOL]

        @overload
        def __init__(
                self, 
                *, 
                agent_pool_name: str, 
                target_kubernetes_version: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolManagedClusterAgentPoolProfileProperties(_Model):
        artifact_streaming_profile: Optional[AgentPoolArtifactStreamingProfile]
        availability_zones: Optional[list[str]]
        capacity_reservation_group_id: Optional[str]
        count: Optional[int]
        creation_data: Optional[CreationData]
        current_orchestrator_version: Optional[str]
        e_tag: Optional[str]
        enable_auto_scaling: Optional[bool]
        enable_encryption_at_host: Optional[bool]
        enable_fips: Optional[bool]
        enable_node_public_ip: Optional[bool]
        enable_os_disk_full_caching: Optional[bool]
        enable_ultra_ssd: Optional[bool]
        flex_nodes_profile: Optional[AgentPoolFlexNodesProfile]
        gateway_profile: Optional[AgentPoolGatewayProfile]
        gpu_instance_profile: Optional[Union[str, GPUInstanceProfile]]
        gpu_profile: Optional[GPUProfile]
        host_group_id: Optional[str]
        kubelet_config: Optional[KubeletConfig]
        kubelet_disk_type: Optional[Union[str, KubeletDiskType]]
        linux_os_config: Optional[LinuxOSConfig]
        local_dns_profile: Optional[LocalDNSProfile]
        max_count: Optional[int]
        max_pods: Optional[int]
        message_of_the_day: Optional[str]
        min_count: Optional[int]
        mode: Optional[Union[str, AgentPoolMode]]
        network_profile: Optional[AgentPoolNetworkProfile]
        node_image_version: Optional[str]
        node_initialization_taints: Optional[list[str]]
        node_labels: Optional[dict[str, str]]
        node_public_ip_prefix_id: Optional[str]
        node_taints: Optional[list[str]]
        orchestrator_version: Optional[str]
        os_disk_size_gb: Optional[int]
        os_disk_type: Optional[Union[str, OSDiskType]]
        os_sku: Optional[Union[str, _models.OSSKU]]
        os_type: Optional[Union[str, OSType]]
        pod_ip_allocation_mode: Optional[Union[str, PodIPAllocationMode]]
        pod_subnet_id: Optional[str]
        power_state: Optional[PowerState]
        prepared_image_specification_profile: Optional[PreparedImageSpecificationProfile]
        provisioning_state: Optional[str]
        proximity_placement_group_id: Optional[str]
        scale_down_mode: Optional[Union[str, ScaleDownMode]]
        scale_set_eviction_policy: Optional[Union[str, ScaleSetEvictionPolicy]]
        scale_set_priority: Optional[Union[str, ScaleSetPriority]]
        security_profile: Optional[AgentPoolSecurityProfile]
        spot_max_price: Optional[float]
        status: Optional[AgentPoolStatus]
        tags: Optional[dict[str, str]]
        type_properties_type: Optional[Union[str, AgentPoolType]]
        upgrade_settings: Optional[AgentPoolUpgradeSettings]
        upgrade_settings_blue_green: Optional[AgentPoolBlueGreenUpgradeSettings]
        upgrade_strategy: Optional[Union[str, UpgradeStrategy]]
        virtual_machine_nodes_status: Optional[list[VirtualMachineNodes]]
        virtual_machines_profile: Optional[VirtualMachinesProfile]
        vm_size: Optional[str]
        vnet_subnet_id: Optional[str]
        windows_profile: Optional[AgentPoolWindowsProfile]
        workload_runtime: Optional[Union[str, WorkloadRuntime]]

        @overload
        def __init__(
                self, 
                *, 
                artifact_streaming_profile: Optional[AgentPoolArtifactStreamingProfile] = ..., 
                availability_zones: Optional[list[str]] = ..., 
                capacity_reservation_group_id: Optional[str] = ..., 
                count: Optional[int] = ..., 
                creation_data: Optional[CreationData] = ..., 
                enable_auto_scaling: Optional[bool] = ..., 
                enable_encryption_at_host: Optional[bool] = ..., 
                enable_fips: Optional[bool] = ..., 
                enable_node_public_ip: Optional[bool] = ..., 
                enable_os_disk_full_caching: Optional[bool] = ..., 
                enable_ultra_ssd: Optional[bool] = ..., 
                flex_nodes_profile: Optional[AgentPoolFlexNodesProfile] = ..., 
                gateway_profile: Optional[AgentPoolGatewayProfile] = ..., 
                gpu_instance_profile: Optional[Union[str, GPUInstanceProfile]] = ..., 
                gpu_profile: Optional[GPUProfile] = ..., 
                host_group_id: Optional[str] = ..., 
                kubelet_config: Optional[KubeletConfig] = ..., 
                kubelet_disk_type: Optional[Union[str, KubeletDiskType]] = ..., 
                linux_os_config: Optional[LinuxOSConfig] = ..., 
                local_dns_profile: Optional[LocalDNSProfile] = ..., 
                max_count: Optional[int] = ..., 
                max_pods: Optional[int] = ..., 
                message_of_the_day: Optional[str] = ..., 
                min_count: Optional[int] = ..., 
                mode: Optional[Union[str, AgentPoolMode]] = ..., 
                network_profile: Optional[AgentPoolNetworkProfile] = ..., 
                node_image_version: Optional[str] = ..., 
                node_initialization_taints: Optional[list[str]] = ..., 
                node_labels: Optional[dict[str, str]] = ..., 
                node_public_ip_prefix_id: Optional[str] = ..., 
                node_taints: Optional[list[str]] = ..., 
                orchestrator_version: Optional[str] = ..., 
                os_disk_size_gb: Optional[int] = ..., 
                os_disk_type: Optional[Union[str, OSDiskType]] = ..., 
                os_sku: Optional[Union[str, _models.OSSKU]] = ..., 
                os_type: Optional[Union[str, OSType]] = ..., 
                pod_ip_allocation_mode: Optional[Union[str, PodIPAllocationMode]] = ..., 
                pod_subnet_id: Optional[str] = ..., 
                power_state: Optional[PowerState] = ..., 
                prepared_image_specification_profile: Optional[PreparedImageSpecificationProfile] = ..., 
                proximity_placement_group_id: Optional[str] = ..., 
                scale_down_mode: Optional[Union[str, ScaleDownMode]] = ..., 
                scale_set_eviction_policy: Optional[Union[str, ScaleSetEvictionPolicy]] = ..., 
                scale_set_priority: Optional[Union[str, ScaleSetPriority]] = ..., 
                security_profile: Optional[AgentPoolSecurityProfile] = ..., 
                spot_max_price: Optional[float] = ..., 
                status: Optional[AgentPoolStatus] = ..., 
                tags: Optional[dict[str, str]] = ..., 
                type_properties_type: Optional[Union[str, AgentPoolType]] = ..., 
                upgrade_settings: Optional[AgentPoolUpgradeSettings] = ..., 
                upgrade_settings_blue_green: Optional[AgentPoolBlueGreenUpgradeSettings] = ..., 
                upgrade_strategy: Optional[Union[str, UpgradeStrategy]] = ..., 
                virtual_machine_nodes_status: Optional[list[VirtualMachineNodes]] = ..., 
                virtual_machines_profile: Optional[VirtualMachinesProfile] = ..., 
                vm_size: Optional[str] = ..., 
                vnet_subnet_id: Optional[str] = ..., 
                windows_profile: Optional[AgentPoolWindowsProfile] = ..., 
                workload_runtime: Optional[Union[str, WorkloadRuntime]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        GATEWAY = "Gateway"
        MACHINES = "Machines"
        MANAGED_SYSTEM = "ManagedSystem"
        SYSTEM = "System"
        USER = "User"


    class azure.mgmt.containerservice.models.AgentPoolNICPublicIPAddressConfiguration(_Model):
        ip_tags: Optional[list[IPTag]]
        public_ip_address_version: Union[str, AgentPoolNICPublicIPAddressVersion]
        public_ip_prefix_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                ip_tags: Optional[list[IPTag]] = ..., 
                public_ip_address_version: Union[str, AgentPoolNICPublicIPAddressVersion], 
                public_ip_prefix_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolNICPublicIPAddressVersion(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        I_PV4 = "IPv4"
        I_PV6 = "IPv6"


    class azure.mgmt.containerservice.models.AgentPoolNetworkInterface(_Model):
        enable_accelerated_networking: Optional[bool]
        public_ip_address_configurations: Optional[list[AgentPoolNICPublicIPAddressConfiguration]]
        type: Optional[Union[str, AgentPoolNetworkInterfaceType]]
        vnet_subnet_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                enable_accelerated_networking: Optional[bool] = ..., 
                public_ip_address_configurations: Optional[list[AgentPoolNICPublicIPAddressConfiguration]] = ..., 
                type: Optional[Union[str, AgentPoolNetworkInterfaceType]] = ..., 
                vnet_subnet_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolNetworkInterfaceType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DYNAMIC = "Dynamic"
        STANDARD = "Standard"


    class azure.mgmt.containerservice.models.AgentPoolNetworkProfile(_Model):
        allowed_host_ports: Optional[list[PortRange]]
        application_security_groups: Optional[list[str]]
        dranet: Optional[DRANETProfile]
        node_public_ip_prefix_i_ds: Optional[list[str]]
        node_public_ip_tags: Optional[list[IPTag]]
        secondary_network_interfaces: Optional[list[AgentPoolNetworkInterface]]

        @overload
        def __init__(
                self, 
                *, 
                allowed_host_ports: Optional[list[PortRange]] = ..., 
                application_security_groups: Optional[list[str]] = ..., 
                dranet: Optional[DRANETProfile] = ..., 
                node_public_ip_prefix_i_ds: Optional[list[str]] = ..., 
                node_public_ip_tags: Optional[list[IPTag]] = ..., 
                secondary_network_interfaces: Optional[list[AgentPoolNetworkInterface]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolRecentlyUsedVersion(_Model):
        node_image_version: Optional[str]
        orchestrator_version: Optional[str]
        timestamp: Optional[datetime]

        @overload
        def __init__(
                self, 
                *, 
                node_image_version: Optional[str] = ..., 
                orchestrator_version: Optional[str] = ..., 
                timestamp: Optional[datetime] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolSSHAccess(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DISABLED = "Disabled"
        ENTRA_ID = "EntraId"
        LOCAL_USER = "LocalUser"


    class azure.mgmt.containerservice.models.AgentPoolScopeEvaluation(_Model):
        agent_pool_name: Optional[str]
        context: Optional[UpgradeContext]
        current_kubernetes_version: Optional[str]
        evaluation: Optional[UpgradeInsightEvaluation]
        kubernetes_version_end_of_support_date: Optional[date]
        kubernetes_version_support_status: Optional[Union[str, KubernetesVersionSupportStatus]]


    class azure.mgmt.containerservice.models.AgentPoolSecurityProfile(_Model):
        enable_secure_boot: Optional[bool]
        enable_vtpm: Optional[bool]
        ssh_access: Optional[Union[str, AgentPoolSSHAccess]]

        @overload
        def __init__(
                self, 
                *, 
                enable_secure_boot: Optional[bool] = ..., 
                enable_vtpm: Optional[bool] = ..., 
                ssh_access: Optional[Union[str, AgentPoolSSHAccess]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolStatus(_Model):
        provisioning_error: Optional[ErrorDetail]


    class azure.mgmt.containerservice.models.AgentPoolType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AVAILABILITY_SET = "AvailabilitySet"
        FLEX_NODES = "FlexNodes"
        VIRTUAL_MACHINES = "VirtualMachines"
        VIRTUAL_MACHINE_SCALE_SETS = "VirtualMachineScaleSets"


    class azure.mgmt.containerservice.models.AgentPoolUpdate(_Model):
        properties: Optional[AgentPoolUpdateProperties]

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[AgentPoolUpdateProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolUpdateManualScaleProfile(_Model):
        count: Optional[int]
        size: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                count: Optional[int] = ..., 
                size: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolUpdateProperties(_Model):
        count: Optional[int]
        virtual_machines_profile: Optional[AgentPoolUpdateVirtualMachinesProfile]

        @overload
        def __init__(
                self, 
                *, 
                count: Optional[int] = ..., 
                virtual_machines_profile: Optional[AgentPoolUpdateVirtualMachinesProfile] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolUpdateScaleProfile(_Model):
        manual: Optional[list[AgentPoolUpdateManualScaleProfile]]

        @overload
        def __init__(
                self, 
                *, 
                manual: Optional[list[AgentPoolUpdateManualScaleProfile]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolUpdateVirtualMachinesProfile(_Model):
        scale: Optional[AgentPoolUpdateScaleProfile]

        @overload
        def __init__(
                self, 
                *, 
                scale: Optional[AgentPoolUpdateScaleProfile] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolUpgradeInsightProperties(UpgradeInsightProperties, discriminator='AgentPool'):
        agent_pool_name: Optional[str]
        context: Optional[UpgradeContext]
        current_kubernetes_version: Optional[str]
        evaluation: Optional[UpgradeInsightEvaluation]
        expires_at: datetime
        kubernetes_version_end_of_support_date: Optional[date]
        kubernetes_version_support_status: Optional[Union[str, KubernetesVersionSupportStatus]]
        last_evaluated_at: datetime
        provisioning_state: Union[str, ResourceProvisioningState]
        target_kubernetes_version: Optional[str]
        upgrade_type: Literal[UpgradeType.AGENT_POOL]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolUpgradeProfile(ProxyResource):
        id: str
        name: str
        properties: AgentPoolUpgradeProfileProperties
        system_data: SystemData
        type: str

        def __getattr__(self, name: str) -> Any: ...

        @overload
        def __init__(
                self, 
                *, 
                properties: AgentPoolUpgradeProfileProperties
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...

        def __setattr__(
                self, 
                key: str, 
                value: Any
            ) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolUpgradeProfileProperties(_Model):
        components_by_releases: Optional[list[ComponentsByRelease]]
        kubernetes_version: str
        latest_node_image_version: Optional[str]
        os_type: Union[str, OSType]
        recently_used_versions: Optional[list[AgentPoolRecentlyUsedVersion]]
        upgrades: Optional[list[AgentPoolUpgradeProfilePropertiesUpgradesItem]]

        @overload
        def __init__(
                self, 
                *, 
                components_by_releases: Optional[list[ComponentsByRelease]] = ..., 
                kubernetes_version: str, 
                latest_node_image_version: Optional[str] = ..., 
                os_type: Union[str, OSType], 
                upgrades: Optional[list[AgentPoolUpgradeProfilePropertiesUpgradesItem]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolUpgradeProfilePropertiesUpgradesItem(_Model):
        is_out_of_support: Optional[bool]
        is_preview: Optional[bool]
        kubernetes_version: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                is_out_of_support: Optional[bool] = ..., 
                is_preview: Optional[bool] = ..., 
                kubernetes_version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolUpgradeSettings(_Model):
        drain_timeout_in_minutes: Optional[int]
        max_blocked_nodes: Optional[str]
        max_surge: Optional[str]
        max_unavailable: Optional[str]
        node_soak_duration_in_minutes: Optional[int]
        undrainable_node_behavior: Optional[Union[str, UndrainableNodeBehavior]]
        upgrade_gate_settings: Optional[UpgradeGateSettings]

        @overload
        def __init__(
                self, 
                *, 
                drain_timeout_in_minutes: Optional[int] = ..., 
                max_blocked_nodes: Optional[str] = ..., 
                max_surge: Optional[str] = ..., 
                max_unavailable: Optional[str] = ..., 
                node_soak_duration_in_minutes: Optional[int] = ..., 
                undrainable_node_behavior: Optional[Union[str, UndrainableNodeBehavior]] = ..., 
                upgrade_gate_settings: Optional[UpgradeGateSettings] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AgentPoolWindowsProfile(_Model):
        disable_outbound_nat: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                disable_outbound_nat: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AlertConfiguration(ProxyResource):
        id: str
        name: str
        properties: Optional[AlertConfigurationProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[AlertConfigurationProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AlertConfigurationMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DISABLED = "Disabled"
        MANAGED = "Managed"


    class azure.mgmt.containerservice.models.AlertConfigurationProperties(_Model):
        mode: Union[str, AlertConfigurationMode]
        notification: AlertNotification
        provisioning_state: Optional[Union[str, AlertConfigurationProvisioningState]]

        @overload
        def __init__(
                self, 
                *, 
                mode: Union[str, AlertConfigurationMode], 
                notification: AlertNotification
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AlertConfigurationProvisioningState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CANCELED = "Canceled"
        CREATING = "Creating"
        DELETING = "Deleting"
        FAILED = "Failed"
        SUCCEEDED = "Succeeded"
        UPDATING = "Updating"


    class azure.mgmt.containerservice.models.AlertNotification(_Model):
        action_group_id: str

        @overload
        def __init__(
                self, 
                *, 
                action_group_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AllowedSubject(_Model):
        namespace_selector: LabelSelector
        service_account_selector: Optional[LabelSelector]

        @overload
        def __init__(
                self, 
                *, 
                namespace_selector: LabelSelector, 
                service_account_selector: Optional[LabelSelector] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ArmImpactedResource(UpgradeInsightImpactedResource, discriminator='Arm'):
        kind: Literal[ImpactedResourceKind.ARM]
        resource_id: Optional[str]
        resource_type: str

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ArtifactSource(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CACHE = "Cache"
        DIRECT = "Direct"


    class azure.mgmt.containerservice.models.AutoScaleProfile(_Model):
        max_count: Optional[int]
        min_count: Optional[int]
        size: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                max_count: Optional[int] = ..., 
                min_count: Optional[int] = ..., 
                size: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.AzureKeyVaultKms(_Model):
        enabled: Optional[bool]
        key_id: Optional[str]
        key_vault_network_access: Optional[Union[str, KeyVaultNetworkAccessTypes]]
        key_vault_resource_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ..., 
                key_id: Optional[str] = ..., 
                key_vault_network_access: Optional[Union[str, KeyVaultNetworkAccessTypes]] = ..., 
                key_vault_resource_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.BackendPoolType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        NODE_IP = "NodeIP"
        NODE_IP_CONFIGURATION = "NodeIPConfiguration"
        POD_IP = "PodIP"


    class azure.mgmt.containerservice.models.BastionProfile(_Model):
        bastion_id: Optional[str]
        enabled: Optional[bool]
        public_ip_address_id: Optional[str]
        scale_units: Optional[int]
        sku: Optional[Union[str, BastionSku]]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ..., 
                public_ip_address_id: Optional[str] = ..., 
                scale_units: Optional[int] = ..., 
                sku: Optional[Union[str, BastionSku]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.BastionSku(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PREMIUM = "Premium"
        STANDARD = "Standard"


    class azure.mgmt.containerservice.models.BootstrapAzureConfig(_Model):
        bootstrap_token: Optional[BootstrapTokenInfo]
        resource_manager_endpoint: Optional[str]
        target_agent_pool_name: Optional[str]
        target_cluster: Optional[BootstrapTargetCluster]


    class azure.mgmt.containerservice.models.BootstrapComponentVersions(_Model):
        containerd: Optional[str]
        kubernetes: Optional[str]
        runc: Optional[str]


    class azure.mgmt.containerservice.models.BootstrapKubeletConfig(_Model):
        ca_cert_data: Optional[str]
        cluster_fqdn: Optional[str]


    class azure.mgmt.containerservice.models.BootstrapNetworkingConfig(_Model):
        cni_version: Optional[str]
        dns_service_ip: Optional[str]


    class azure.mgmt.containerservice.models.BootstrapNodeConfig(_Model):
        disconnect_tolerance: Optional[DisconnectToleranceProfile]
        kubelet: Optional[BootstrapKubeletConfig]
        labels: Optional[dict[str, str]]
        max_pods: Optional[int]
        taints: Optional[list[str]]


    class azure.mgmt.containerservice.models.BootstrapTargetCluster(_Model):
        resource_id: Optional[str]


    class azure.mgmt.containerservice.models.BootstrapTokenInfo(_Model):
        token: Optional[str]


    class azure.mgmt.containerservice.models.CapacityReservation(_Model):
        capacity_reservation_group: Optional[CapacityReservationGroup]

        @overload
        def __init__(
                self, 
                *, 
                capacity_reservation_group: Optional[CapacityReservationGroup] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.CapacityReservationGroup(_Model):
        id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.CloudShellNetworkProfile(_Model):
        relay_namespace_id: Optional[str]
        subnet_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                relay_namespace_id: Optional[str] = ..., 
                subnet_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.CloudShellProfile(_Model):
        mode: Optional[Union[str, CloudShellProfileMode]]
        network: Optional[CloudShellNetworkProfile]
        storage: Optional[CloudShellStorageProfile]

        @overload
        def __init__(
                self, 
                *, 
                mode: Optional[Union[str, CloudShellProfileMode]] = ..., 
                network: Optional[CloudShellNetworkProfile] = ..., 
                storage: Optional[CloudShellStorageProfile] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.CloudShellProfileMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CUSTOM = "Custom"
        DISABLED = "Disabled"
        MANAGED = "Managed"


    class azure.mgmt.containerservice.models.CloudShellStorageProfile(_Model):
        file_share_name: Optional[str]
        mode: Optional[Union[str, CloudShellStorageProfileMode]]
        storage_account_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                file_share_name: Optional[str] = ..., 
                mode: Optional[Union[str, CloudShellStorageProfileMode]] = ..., 
                storage_account_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.CloudShellStorageProfileMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CUSTOM = "Custom"
        DISABLED = "Disabled"
        MANAGED = "Managed"


    class azure.mgmt.containerservice.models.ClusterAPIConnectivityProfile(_Model):
        bastion: Optional[BastionProfile]
        cloud_shell: Optional[CloudShellProfile]

        @overload
        def __init__(
                self, 
                *, 
                bastion: Optional[BastionProfile] = ..., 
                cloud_shell: Optional[CloudShellProfile] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ClusterServiceLoadBalancerHealthProbeMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        SERVICE_NODE_PORT = "ServiceNodePort"
        SHARED = "Shared"


    class azure.mgmt.containerservice.models.ClusterUpgradeSettings(_Model):
        override_settings: Optional[UpgradeOverrideSettings]
        upgrade_gate_settings: Optional[UpgradeGateSettings]

        @overload
        def __init__(
                self, 
                *, 
                override_settings: Optional[UpgradeOverrideSettings] = ..., 
                upgrade_gate_settings: Optional[UpgradeGateSettings] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.Code(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        RUNNING = "Running"
        STOPPED = "Stopped"


    class azure.mgmt.containerservice.models.CommandResultProperties(_Model):
        exit_code: Optional[int]
        finished_at: Optional[datetime]
        logs: Optional[str]
        provisioning_state: Optional[str]
        reason: Optional[str]
        started_at: Optional[datetime]


    class azure.mgmt.containerservice.models.CompatibleVersions(_Model):
        name: Optional[str]
        versions: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                name: Optional[str] = ..., 
                versions: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.Component(_Model):
        has_breaking_changes: Optional[bool]
        name: Optional[str]
        version: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                has_breaking_changes: Optional[bool] = ..., 
                name: Optional[str] = ..., 
                version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ComponentsByRelease(_Model):
        components: Optional[list[Component]]
        kubernetes_version: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                components: Optional[list[Component]] = ..., 
                kubernetes_version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ConnectionStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        APPROVED = "Approved"
        DISCONNECTED = "Disconnected"
        PENDING = "Pending"
        REJECTED = "Rejected"


    class azure.mgmt.containerservice.models.ContainerNetworkLogs(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DISABLED = "Disabled"
        ENABLED = "Enabled"


    class azure.mgmt.containerservice.models.ContainerServiceLinuxProfile(_Model):
        admin_username: str
        ssh: ContainerServiceSshConfiguration

        @overload
        def __init__(
                self, 
                *, 
                admin_username: str, 
                ssh: ContainerServiceSshConfiguration
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ContainerServiceNetworkProfile(_Model):
        advanced_networking: Optional[AdvancedNetworking]
        cluster_api_connectivity_profile: Optional[ClusterAPIConnectivityProfile]
        dns_service_ip: Optional[str]
        ip_families: Optional[list[Union[str, IPFamily]]]
        kube_proxy_config: Optional[ContainerServiceNetworkProfileKubeProxyConfig]
        load_balancer_profile: Optional[ManagedClusterLoadBalancerProfile]
        load_balancer_sku: Optional[Union[str, LoadBalancerSku]]
        nat_gateway_id: Optional[str]
        nat_gateway_profile: Optional[ManagedClusterNATGatewayProfile]
        network_dataplane: Optional[Union[str, NetworkDataplane]]
        network_mode: Optional[Union[str, NetworkMode]]
        network_plugin: Optional[Union[str, NetworkPlugin]]
        network_plugin_mode: Optional[Union[str, NetworkPluginMode]]
        network_policy: Optional[Union[str, NetworkPolicy]]
        outbound_type: Optional[Union[str, OutboundType]]
        pod_cidr: Optional[str]
        pod_cidrs: Optional[list[str]]
        pod_link_local_access: Optional[Union[str, PodLinkLocalAccess]]
        service_cidr: Optional[str]
        service_cidrs: Optional[list[str]]
        static_egress_gateway_profile: Optional[ManagedClusterStaticEgressGatewayProfile]

        @overload
        def __init__(
                self, 
                *, 
                advanced_networking: Optional[AdvancedNetworking] = ..., 
                cluster_api_connectivity_profile: Optional[ClusterAPIConnectivityProfile] = ..., 
                dns_service_ip: Optional[str] = ..., 
                ip_families: Optional[list[Union[str, IPFamily]]] = ..., 
                kube_proxy_config: Optional[ContainerServiceNetworkProfileKubeProxyConfig] = ..., 
                load_balancer_profile: Optional[ManagedClusterLoadBalancerProfile] = ..., 
                load_balancer_sku: Optional[Union[str, LoadBalancerSku]] = ..., 
                nat_gateway_id: Optional[str] = ..., 
                nat_gateway_profile: Optional[ManagedClusterNATGatewayProfile] = ..., 
                network_dataplane: Optional[Union[str, NetworkDataplane]] = ..., 
                network_mode: Optional[Union[str, NetworkMode]] = ..., 
                network_plugin: Optional[Union[str, NetworkPlugin]] = ..., 
                network_plugin_mode: Optional[Union[str, NetworkPluginMode]] = ..., 
                network_policy: Optional[Union[str, NetworkPolicy]] = ..., 
                outbound_type: Optional[Union[str, OutboundType]] = ..., 
                pod_cidr: Optional[str] = ..., 
                pod_cidrs: Optional[list[str]] = ..., 
                pod_link_local_access: Optional[Union[str, PodLinkLocalAccess]] = ..., 
                service_cidr: Optional[str] = ..., 
                service_cidrs: Optional[list[str]] = ..., 
                static_egress_gateway_profile: Optional[ManagedClusterStaticEgressGatewayProfile] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ContainerServiceNetworkProfileKubeProxyConfig(_Model):
        enabled: Optional[bool]
        ipvs_config: Optional[ContainerServiceNetworkProfileKubeProxyConfigIpvsConfig]
        mode: Optional[Union[str, Mode]]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ..., 
                ipvs_config: Optional[ContainerServiceNetworkProfileKubeProxyConfigIpvsConfig] = ..., 
                mode: Optional[Union[str, Mode]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ContainerServiceNetworkProfileKubeProxyConfigIpvsConfig(_Model):
        scheduler: Optional[Union[str, IpvsScheduler]]
        tcp_fin_timeout_seconds: Optional[int]
        tcp_timeout_seconds: Optional[int]
        udp_timeout_seconds: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                scheduler: Optional[Union[str, IpvsScheduler]] = ..., 
                tcp_fin_timeout_seconds: Optional[int] = ..., 
                tcp_timeout_seconds: Optional[int] = ..., 
                udp_timeout_seconds: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ContainerServiceSshConfiguration(_Model):
        public_keys: list[ContainerServiceSshPublicKey]

        @overload
        def __init__(
                self, 
                *, 
                public_keys: list[ContainerServiceSshPublicKey]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ContainerServiceSshPublicKey(_Model):
        key_data: str

        @overload
        def __init__(
                self, 
                *, 
                key_data: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ControlPlaneAndAgentPoolsGenerateUpgradeInsightsContent(GenerateUpgradeInsightsContent, discriminator='ControlPlaneAndAgentPools'):
        target_kubernetes_version: str
        upgrade_type: Literal[UpgradeType.CONTROL_PLANE_AND_AGENT_POOLS]

        @overload
        def __init__(
                self, 
                *, 
                target_kubernetes_version: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ControlPlaneAndAgentPoolsUpgradeInsightProperties(UpgradeInsightProperties, discriminator='ControlPlaneAndAgentPools'):
        agent_pools: Optional[list[AgentPoolScopeEvaluation]]
        control_plane: Optional[ScopeEvaluationResult]
        expires_at: datetime
        last_evaluated_at: datetime
        provisioning_state: Union[str, ResourceProvisioningState]
        target_kubernetes_version: Optional[str]
        upgrade_type: Literal[UpgradeType.CONTROL_PLANE_AND_AGENT_POOLS]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ControlPlaneGenerateUpgradeInsightsContent(GenerateUpgradeInsightsContent, discriminator='ControlPlane'):
        target_kubernetes_version: str
        upgrade_type: Literal[UpgradeType.CONTROL_PLANE]

        @overload
        def __init__(
                self, 
                *, 
                target_kubernetes_version: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ControlPlaneScalingSize(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DISABLED = "Disabled"
        H2 = "H2"
        H4 = "H4"
        H8 = "H8"


    class azure.mgmt.containerservice.models.ControlPlaneUpgradeInsightProperties(UpgradeInsightProperties, discriminator='ControlPlane'):
        context: Optional[UpgradeContext]
        current_kubernetes_version: Optional[str]
        evaluation: Optional[UpgradeInsightEvaluation]
        expires_at: datetime
        kubernetes_version_end_of_support_date: Optional[date]
        kubernetes_version_support_status: Optional[Union[str, KubernetesVersionSupportStatus]]
        last_evaluated_at: datetime
        provisioning_state: Union[str, ResourceProvisioningState]
        target_kubernetes_version: Optional[str]
        upgrade_type: Literal[UpgradeType.CONTROL_PLANE]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.CreatedByType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        APPLICATION = "Application"
        KEY = "Key"
        MANAGED_IDENTITY = "ManagedIdentity"
        USER = "User"


    class azure.mgmt.containerservice.models.CreationData(_Model):
        source_resource_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                source_resource_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.CredentialResult(_Model):
        name: Optional[str]
        value: Optional[bytes]


    class azure.mgmt.containerservice.models.CredentialResults(_Model):
        kubeconfigs: Optional[list[CredentialResult]]


    class azure.mgmt.containerservice.models.DRANETMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MANAGED = "Managed"
        UNMANAGED = "Unmanaged"


    class azure.mgmt.containerservice.models.DRANETProfile(_Model):
        mode: Optional[Union[str, DRANETMode]]

        @overload
        def __init__(
                self, 
                *, 
                mode: Optional[Union[str, DRANETMode]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.DailySchedule(_Model):
        interval_days: int

        @overload
        def __init__(
                self, 
                *, 
                interval_days: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.DateSpan(_Model):
        end: date
        start: date

        @overload
        def __init__(
                self, 
                *, 
                end: date, 
                start: date
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.DelegatedResource(_Model):
        location: Optional[str]
        referral_resource: Optional[str]
        resource_id: Optional[str]
        tenant_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                location: Optional[str] = ..., 
                referral_resource: Optional[str] = ..., 
                resource_id: Optional[str] = ..., 
                tenant_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.DeletePolicy(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DELETE = "Delete"
        KEEP = "Keep"


    class azure.mgmt.containerservice.models.DetectedUpgradeIssue(_Model):
        impacted_resources: Optional[list[UpgradeInsightImpactedResource]]
        issue_type: Optional[Union[str, UpgradeIssueType]]
        message: Optional[str]
        recommended_actions: Optional[list[UpgradeInsightRecommendedAction]]
        severity: Optional[Union[str, UpgradeIssueSeverity]]


    class azure.mgmt.containerservice.models.DisconnectToleranceProfile(_Model):
        enabled: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.DriftAction(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        RECREATE = "Recreate"
        SYNCED = "Synced"


    class azure.mgmt.containerservice.models.DriverType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CUDA = "CUDA"
        GRID = "GRID"


    class azure.mgmt.containerservice.models.EndpointDependency(_Model):
        domain_name: Optional[str]
        endpoint_details: Optional[list[EndpointDetail]]

        @overload
        def __init__(
                self, 
                *, 
                domain_name: Optional[str] = ..., 
                endpoint_details: Optional[list[EndpointDetail]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.EndpointDetail(_Model):
        description: Optional[str]
        ip_address: Optional[str]
        port: Optional[int]
        protocol: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                ip_address: Optional[str] = ..., 
                port: Optional[int] = ..., 
                protocol: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ErrorAdditionalInfo(_Model):
        info: Optional[Any]
        type: Optional[str]


    class azure.mgmt.containerservice.models.ErrorDetail(_Model):
        additional_info: Optional[list[ErrorAdditionalInfo]]
        code: Optional[str]
        details: Optional[list[ErrorDetail]]
        message: Optional[str]
        target: Optional[str]


    class azure.mgmt.containerservice.models.ErrorResponse(_Model):
        error: Optional[ErrorDetail]

        @overload
        def __init__(
                self, 
                *, 
                error: Optional[ErrorDetail] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.Expander(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        LEAST_WASTE = "least-waste"
        MOST_PODS = "most-pods"
        PRIORITY = "priority"
        RANDOM = "random"


    class azure.mgmt.containerservice.models.ExtendedLocation(_Model):
        name: Optional[str]
        type: Optional[Union[str, ExtendedLocationTypes]]

        @overload
        def __init__(
                self, 
                *, 
                name: Optional[str] = ..., 
                type: Optional[Union[str, ExtendedLocationTypes]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ExtendedLocationTypes(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EDGE_ZONE = "EdgeZone"


    class azure.mgmt.containerservice.models.Format(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE = "azure"
        EXEC = "exec"


    class azure.mgmt.containerservice.models.GPUDriver(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INSTALL = "Install"
        NONE = "None"


    class azure.mgmt.containerservice.models.GPUInstanceProfile(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MIG1_G = "MIG1g"
        MIG2_G = "MIG2g"
        MIG3_G = "MIG3g"
        MIG4_G = "MIG4g"
        MIG7_G = "MIG7g"


    class azure.mgmt.containerservice.models.GPUProfile(_Model):
        driver: Optional[Union[str, GPUDriver]]
        driver_type: Optional[Union[str, DriverType]]
        nvidia: Optional[NvidiaGPUProfile]

        @overload
        def __init__(
                self, 
                *, 
                driver: Optional[Union[str, GPUDriver]] = ..., 
                driver_type: Optional[Union[str, DriverType]] = ..., 
                nvidia: Optional[NvidiaGPUProfile] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.GatewayAPIIstioEnabled(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DISABLED = "Disabled"
        ENABLED = "Enabled"


    class azure.mgmt.containerservice.models.GenerateUpgradeInsightsContent(_Model):
        upgrade_type: str

        @overload
        def __init__(
                self, 
                *, 
                upgrade_type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.GuardrailsAvailableVersion(ProxyResource):
        id: str
        name: str
        properties: GuardrailsAvailableVersionsProperties
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: GuardrailsAvailableVersionsProperties
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.GuardrailsAvailableVersionsProperties(_Model):
        is_default_version: Optional[bool]
        support: Optional[Union[str, GuardrailsSupport]]


    class azure.mgmt.containerservice.models.GuardrailsSupport(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PREVIEW = "Preview"
        STABLE = "Stable"


    class azure.mgmt.containerservice.models.HardEvictionThreshold(_Model):
        memory_available: Optional[str]
        node_fs_available: Optional[str]
        node_fs_inodes_free: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                memory_available: Optional[str] = ..., 
                node_fs_available: Optional[str] = ..., 
                node_fs_inodes_free: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.IPFamily(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        I_PV4 = "IPv4"
        I_PV6 = "IPv6"


    class azure.mgmt.containerservice.models.IPTag(_Model):
        ip_tag_type: Optional[str]
        tag: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                ip_tag_type: Optional[str] = ..., 
                tag: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.IdentityBinding(ProxyResource):
        e_tag: Optional[str]
        id: str
        managed_by: Optional[str]
        name: str
        properties: Optional[IdentityBindingProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                managed_by: Optional[str] = ..., 
                properties: Optional[IdentityBindingProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.IdentityBindingManagedIdentityProfile(_Model):
        client_id: Optional[str]
        object_id: Optional[str]
        resource_id: str
        tenant_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                resource_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.IdentityBindingOidcIssuerProfile(_Model):
        oidc_issuer_url: Optional[str]


    class azure.mgmt.containerservice.models.IdentityBindingProperties(_Model):
        allowed_subjects: Optional[list[AllowedSubject]]
        managed_identity: IdentityBindingManagedIdentityProfile
        oidc_issuer: Optional[IdentityBindingOidcIssuerProfile]
        provisioning_state: Optional[Union[str, IdentityBindingProvisioningState]]

        @overload
        def __init__(
                self, 
                *, 
                allowed_subjects: Optional[list[AllowedSubject]] = ..., 
                managed_identity: IdentityBindingManagedIdentityProfile
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.IdentityBindingProvisioningState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CANCELED = "Canceled"
        CREATING = "Creating"
        DELETING = "Deleting"
        FAILED = "Failed"
        SUCCEEDED = "Succeeded"
        UPDATING = "Updating"


    class azure.mgmt.containerservice.models.ImpactedResourceKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ARM = "Arm"
        KUBERNETES = "Kubernetes"


    class azure.mgmt.containerservice.models.InfrastructureEncryption(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ENABLED = "Enabled"


    class azure.mgmt.containerservice.models.IpvsScheduler(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        LEAST_CONNECTION = "LeastConnection"
        ROUND_ROBIN = "RoundRobin"


    class azure.mgmt.containerservice.models.IstioCertificateAuthority(_Model):
        plugin: Optional[IstioPluginCertificateAuthority]

        @overload
        def __init__(
                self, 
                *, 
                plugin: Optional[IstioPluginCertificateAuthority] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.IstioComponents(_Model):
        egress_gateways: Optional[list[IstioEgressGateway]]
        ingress_gateways: Optional[list[IstioIngressGateway]]
        proxy_redirection_mechanism: Optional[Union[str, ProxyRedirectionMechanism]]

        @overload
        def __init__(
                self, 
                *, 
                egress_gateways: Optional[list[IstioEgressGateway]] = ..., 
                ingress_gateways: Optional[list[IstioIngressGateway]] = ..., 
                proxy_redirection_mechanism: Optional[Union[str, ProxyRedirectionMechanism]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.IstioEgressGateway(_Model):
        enabled: bool
        gateway_configuration_name: Optional[str]
        name: str
        namespace: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                enabled: bool, 
                gateway_configuration_name: Optional[str] = ..., 
                name: str, 
                namespace: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.IstioIngressGateway(_Model):
        enabled: bool
        mode: Union[str, IstioIngressGatewayMode]

        @overload
        def __init__(
                self, 
                *, 
                enabled: bool, 
                mode: Union[str, IstioIngressGatewayMode]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.IstioIngressGatewayMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EXTERNAL = "External"
        INTERNAL = "Internal"


    class azure.mgmt.containerservice.models.IstioPluginCertificateAuthority(_Model):
        cert_chain_object_name: Optional[str]
        cert_object_name: Optional[str]
        key_object_name: Optional[str]
        key_vault_id: Optional[str]
        root_cert_object_name: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                cert_chain_object_name: Optional[str] = ..., 
                cert_object_name: Optional[str] = ..., 
                key_object_name: Optional[str] = ..., 
                key_vault_id: Optional[str] = ..., 
                root_cert_object_name: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.IstioServiceMesh(_Model):
        certificate_authority: Optional[IstioCertificateAuthority]
        components: Optional[IstioComponents]
        revisions: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                certificate_authority: Optional[IstioCertificateAuthority] = ..., 
                components: Optional[IstioComponents] = ..., 
                revisions: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.JWTAuthenticator(ProxyResource):
        id: str
        name: str
        properties: JWTAuthenticatorProperties
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: JWTAuthenticatorProperties
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.JWTAuthenticatorClaimMappingExpression(_Model):
        expression: str

        @overload
        def __init__(
                self, 
                *, 
                expression: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.JWTAuthenticatorClaimMappings(_Model):
        extra: Optional[list[JWTAuthenticatorExtraClaimMappingExpression]]
        groups: Optional[JWTAuthenticatorClaimMappingExpression]
        uid: Optional[JWTAuthenticatorClaimMappingExpression]
        username: JWTAuthenticatorClaimMappingExpression

        @overload
        def __init__(
                self, 
                *, 
                extra: Optional[list[JWTAuthenticatorExtraClaimMappingExpression]] = ..., 
                groups: Optional[JWTAuthenticatorClaimMappingExpression] = ..., 
                uid: Optional[JWTAuthenticatorClaimMappingExpression] = ..., 
                username: JWTAuthenticatorClaimMappingExpression
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.JWTAuthenticatorExtraClaimMappingExpression(_Model):
        key: str
        value_expression: str

        @overload
        def __init__(
                self, 
                *, 
                key: str, 
                value_expression: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.JWTAuthenticatorIssuer(_Model):
        audiences: list[str]
        url: str

        @overload
        def __init__(
                self, 
                *, 
                audiences: list[str], 
                url: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.JWTAuthenticatorProperties(_Model):
        certificate_authority_bundle: Optional[str]
        claim_mappings: JWTAuthenticatorClaimMappings
        claim_validation_rules: Optional[list[JWTAuthenticatorValidationRule]]
        issuer: JWTAuthenticatorIssuer
        provisioning_state: Optional[Union[str, JWTAuthenticatorProvisioningState]]
        user_validation_rules: Optional[list[JWTAuthenticatorValidationRule]]

        @overload
        def __init__(
                self, 
                *, 
                certificate_authority_bundle: Optional[str] = ..., 
                claim_mappings: JWTAuthenticatorClaimMappings, 
                claim_validation_rules: Optional[list[JWTAuthenticatorValidationRule]] = ..., 
                issuer: JWTAuthenticatorIssuer, 
                user_validation_rules: Optional[list[JWTAuthenticatorValidationRule]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.JWTAuthenticatorProvisioningState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CANCELED = "Canceled"
        CREATING = "Creating"
        DELETING = "Deleting"
        FAILED = "Failed"
        SUCCEEDED = "Succeeded"
        UPDATING = "Updating"


    class azure.mgmt.containerservice.models.JWTAuthenticatorValidationRule(_Model):
        expression: str
        message: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                expression: str, 
                message: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.KeyVaultNetworkAccessTypes(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PRIVATE = "Private"
        PUBLIC = "Public"


    class azure.mgmt.containerservice.models.KubeReserved(_Model):
        cpu_millicores: Optional[int]
        memory_mb: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                cpu_millicores: Optional[int] = ..., 
                memory_mb: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.KubeletConfig(_Model):
        allowed_unsafe_sysctls: Optional[list[str]]
        container_log_max_files: Optional[int]
        container_log_max_size_mb: Optional[int]
        cpu_cfs_quota: Optional[bool]
        cpu_cfs_quota_period: Optional[str]
        cpu_manager_policy: Optional[str]
        eviction_max_pod_grace_period_in_seconds: Optional[int]
        fail_swap_on: Optional[bool]
        hard_eviction_threshold: Optional[HardEvictionThreshold]
        image_gc_high_threshold: Optional[int]
        image_gc_low_threshold: Optional[int]
        kube_reserved: Optional[KubeReserved]
        pod_max_pids: Optional[int]
        seccomp_default: Optional[Union[str, SeccompDefault]]
        soft_eviction_grace_period: Optional[SoftEvictionGracePeriod]
        soft_eviction_threshold: Optional[SoftEvictionThreshold]
        topology_manager_policy: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                allowed_unsafe_sysctls: Optional[list[str]] = ..., 
                container_log_max_files: Optional[int] = ..., 
                container_log_max_size_mb: Optional[int] = ..., 
                cpu_cfs_quota: Optional[bool] = ..., 
                cpu_cfs_quota_period: Optional[str] = ..., 
                cpu_manager_policy: Optional[str] = ..., 
                eviction_max_pod_grace_period_in_seconds: Optional[int] = ..., 
                fail_swap_on: Optional[bool] = ..., 
                hard_eviction_threshold: Optional[HardEvictionThreshold] = ..., 
                image_gc_high_threshold: Optional[int] = ..., 
                image_gc_low_threshold: Optional[int] = ..., 
                kube_reserved: Optional[KubeReserved] = ..., 
                pod_max_pids: Optional[int] = ..., 
                seccomp_default: Optional[Union[str, SeccompDefault]] = ..., 
                soft_eviction_grace_period: Optional[SoftEvictionGracePeriod] = ..., 
                soft_eviction_threshold: Optional[SoftEvictionThreshold] = ..., 
                topology_manager_policy: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.KubeletDiskType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        OS = "OS"
        TEMPORARY = "Temporary"


    class azure.mgmt.containerservice.models.KubernetesImpactedResource(UpgradeInsightImpactedResource, discriminator='Kubernetes'):
        kind: Literal[ImpactedResourceKind.KUBERNETES]
        name: Optional[str]
        namespace: Optional[str]
        resource_type: str

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.KubernetesPatchVersion(_Model):
        upgrades: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                upgrades: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.KubernetesResourceObjectEncryptionProfile(_Model):
        infrastructure_encryption: Optional[Union[str, InfrastructureEncryption]]

        @overload
        def __init__(
                self, 
                *, 
                infrastructure_encryption: Optional[Union[str, InfrastructureEncryption]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.KubernetesSupportPlan(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AKS_LONG_TERM_SUPPORT = "AKSLongTermSupport"
        KUBERNETES_OFFICIAL = "KubernetesOfficial"


    class azure.mgmt.containerservice.models.KubernetesVersion(_Model):
        capabilities: Optional[KubernetesVersionCapabilities]
        is_default: Optional[bool]
        is_preview: Optional[bool]
        patch_versions: Optional[dict[str, KubernetesPatchVersion]]
        version: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                capabilities: Optional[KubernetesVersionCapabilities] = ..., 
                is_default: Optional[bool] = ..., 
                is_preview: Optional[bool] = ..., 
                patch_versions: Optional[dict[str, KubernetesPatchVersion]] = ..., 
                version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.KubernetesVersionCapabilities(_Model):
        support_plan: Optional[list[Union[str, KubernetesSupportPlan]]]

        @overload
        def __init__(
                self, 
                *, 
                support_plan: Optional[list[Union[str, KubernetesSupportPlan]]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.KubernetesVersionListResult(_Model):
        values_property: Optional[list[KubernetesVersion]]

        @overload
        def __init__(
                self, 
                *, 
                values_property: Optional[list[KubernetesVersion]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.KubernetesVersionSupportStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IN_SUPPORT = "InSupport"
        OUT_OF_SUPPORT = "OutOfSupport"


    class azure.mgmt.containerservice.models.LabelSelector(_Model):
        match_expressions: Optional[list[LabelSelectorRequirement]]
        match_labels: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                match_expressions: Optional[list[LabelSelectorRequirement]] = ..., 
                match_labels: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.LabelSelectorRequirement(_Model):
        key: Optional[str]
        operator: Optional[Union[str, Operator]]
        values_property: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                key: Optional[str] = ..., 
                operator: Optional[Union[str, Operator]] = ..., 
                values_property: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.LicenseType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        NONE = "None"
        WINDOWS_SERVER = "Windows_Server"


    class azure.mgmt.containerservice.models.LinuxOSConfig(_Model):
        swap_file_size_mb: Optional[int]
        sysctls: Optional[SysctlConfig]
        transparent_huge_page_defrag: Optional[str]
        transparent_huge_page_enabled: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                swap_file_size_mb: Optional[int] = ..., 
                sysctls: Optional[SysctlConfig] = ..., 
                transparent_huge_page_defrag: Optional[str] = ..., 
                transparent_huge_page_enabled: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.LoadBalancer(ProxyResource):
        id: str
        name: str
        properties: Optional[LoadBalancerProperties]
        system_data: SystemData
        type: str

        def __getattr__(self, name: str) -> Any: ...

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[LoadBalancerProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...

        def __setattr__(
                self, 
                key: str, 
                value: Any
            ) -> None: ...


    class azure.mgmt.containerservice.models.LoadBalancerProperties(_Model):
        allow_service_placement: Optional[bool]
        node_selector: Optional[LabelSelector]
        primary_agent_pool_name: str
        provisioning_state: Optional[str]
        service_label_selector: Optional[LabelSelector]
        service_namespace_selector: Optional[LabelSelector]

        @overload
        def __init__(
                self, 
                *, 
                allow_service_placement: Optional[bool] = ..., 
                node_selector: Optional[LabelSelector] = ..., 
                primary_agent_pool_name: str, 
                service_label_selector: Optional[LabelSelector] = ..., 
                service_namespace_selector: Optional[LabelSelector] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.LoadBalancerSku(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BASIC = "basic"
        SERVICE = "service"
        STANDARD = "standard"


    class azure.mgmt.containerservice.models.LocalDNSForwardDestination(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CLUSTER_CORE_DNS = "ClusterCoreDNS"
        VNET_DNS = "VnetDNS"


    class azure.mgmt.containerservice.models.LocalDNSForwardPolicy(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        RANDOM = "Random"
        ROUND_ROBIN = "RoundRobin"
        SEQUENTIAL = "Sequential"


    class azure.mgmt.containerservice.models.LocalDNSMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DISABLED = "Disabled"
        PREFERRED = "Preferred"
        REQUIRED = "Required"


    class azure.mgmt.containerservice.models.LocalDNSOverride(_Model):
        cache_duration_in_seconds: Optional[int]
        forward_destination: Optional[Union[str, LocalDNSForwardDestination]]
        forward_policy: Optional[Union[str, LocalDNSForwardPolicy]]
        max_concurrent: Optional[int]
        protocol: Optional[Union[str, LocalDNSProtocol]]
        query_logging: Optional[Union[str, LocalDNSQueryLogging]]
        serve_stale: Optional[Union[str, LocalDNSServeStale]]
        serve_stale_duration_in_seconds: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                cache_duration_in_seconds: Optional[int] = ..., 
                forward_destination: Optional[Union[str, LocalDNSForwardDestination]] = ..., 
                forward_policy: Optional[Union[str, LocalDNSForwardPolicy]] = ..., 
                max_concurrent: Optional[int] = ..., 
                protocol: Optional[Union[str, LocalDNSProtocol]] = ..., 
                query_logging: Optional[Union[str, LocalDNSQueryLogging]] = ..., 
                serve_stale: Optional[Union[str, LocalDNSServeStale]] = ..., 
                serve_stale_duration_in_seconds: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.LocalDNSProfile(_Model):
        kube_dns_overrides: Optional[dict[str, LocalDNSOverride]]
        mode: Optional[Union[str, LocalDNSMode]]
        state: Optional[Union[str, LocalDNSState]]
        vnet_dns_overrides: Optional[dict[str, LocalDNSOverride]]

        @overload
        def __init__(
                self, 
                *, 
                kube_dns_overrides: Optional[dict[str, LocalDNSOverride]] = ..., 
                mode: Optional[Union[str, LocalDNSMode]] = ..., 
                vnet_dns_overrides: Optional[dict[str, LocalDNSOverride]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.LocalDNSProtocol(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FORCE_TCP = "ForceTCP"
        PREFER_UDP = "PreferUDP"


    class azure.mgmt.containerservice.models.LocalDNSQueryLogging(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ERROR = "Error"
        LOG = "Log"


    class azure.mgmt.containerservice.models.LocalDNSServeStale(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DISABLE = "Disable"
        IMMEDIATE = "Immediate"
        VERIFY = "Verify"


    class azure.mgmt.containerservice.models.LocalDNSState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DISABLED = "Disabled"
        ENABLED = "Enabled"


    class azure.mgmt.containerservice.models.Machine(ProxyResource):
        id: str
        name: str
        properties: Optional[MachineProperties]
        system_data: SystemData
        type: str
        zones: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[MachineProperties] = ..., 
                zones: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.MachineBillingProfile(_Model):
        spot_max_price: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                spot_max_price: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.MachineFlexNodesProfile(_Model):
        disconnect_tolerance: Optional[DisconnectToleranceProfile]

        @overload
        def __init__(
                self, 
                *, 
                disconnect_tolerance: Optional[DisconnectToleranceProfile] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.MachineHardwareProfile(_Model):
        gpu_instance_profile: Optional[Union[str, GPUInstanceProfile]]
        gpu_profile: Optional[GPUProfile]
        ultra_ssd_enabled: Optional[bool]
        vm_size: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                gpu_instance_profile: Optional[Union[str, GPUInstanceProfile]] = ..., 
                gpu_profile: Optional[GPUProfile] = ..., 
                ultra_ssd_enabled: Optional[bool] = ..., 
                vm_size: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.MachineIpAddress(_Model):
        family: Optional[Union[str, IPFamily]]
        ip: Optional[str]


    class azure.mgmt.containerservice.models.MachineKubernetesProfile(_Model):
        artifact_streaming_profile: Optional[AgentPoolArtifactStreamingProfile]
        current_orchestrator_version: Optional[str]
        kubelet_config: Optional[KubeletConfig]
        kubelet_disk_type: Optional[Union[str, KubeletDiskType]]
        max_pods: Optional[int]
        node_initialization_taints: Optional[list[str]]
        node_labels: Optional[dict[str, str]]
        node_name: Optional[str]
        node_taints: Optional[list[str]]
        orchestrator_version: Optional[str]
        workload_runtime: Optional[Union[str, WorkloadRuntime]]

        @overload
        def __init__(
                self, 
                *, 
                artifact_streaming_profile: Optional[AgentPoolArtifactStreamingProfile] = ..., 
                kubelet_config: Optional[KubeletConfig] = ..., 
                kubelet_disk_type: Optional[Union[str, KubeletDiskType]] = ..., 
                max_pods: Optional[int] = ..., 
                node_initialization_taints: Optional[list[str]] = ..., 
                node_labels: Optional[dict[str, str]] = ..., 
                node_taints: Optional[list[str]] = ..., 
                orchestrator_version: Optional[str] = ..., 
                workload_runtime: Optional[Union[str, WorkloadRuntime]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.MachineNetworkProperties(_Model):
        enable_node_public_ip: Optional[bool]
        ip_addresses: Optional[list[MachineIpAddress]]
        node_public_ip_prefix_id: Optional[str]
        node_public_ip_tags: Optional[list[IPTag]]
        pod_ip_allocation_mode: Optional[Union[str, PodIPAllocationMode]]
        pod_subnet_id: Optional[str]
        vnet_subnet_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                enable_node_public_ip: Optional[bool] = ..., 
                node_public_ip_prefix_id: Optional[str] = ..., 
                node_public_ip_tags: Optional[list[IPTag]] = ..., 
                pod_ip_allocation_mode: Optional[Union[str, PodIPAllocationMode]] = ..., 
                pod_subnet_id: Optional[str] = ..., 
                vnet_subnet_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.MachineOSProfile(_Model):
        enable_fips: Optional[bool]
        linux_profile: Optional[MachineOSProfileLinuxProfile]
        os_disk_size_gb: Optional[int]
        os_disk_type: Optional[Union[str, OSDiskType]]
        os_sku: Optional[Union[str, _models.OSSKU]]
        os_type: Optional[Union[str, OSType]]
        windows_profile: Optional[AgentPoolWindowsProfile]

        @overload
        def __init__(
                self, 
                *, 
                enable_fips: Optional[bool] = ..., 
                linux_profile: Optional[MachineOSProfileLinuxProfile] = ..., 
                os_disk_size_gb: Optional[int] = ..., 
                os_disk_type: Optional[Union[str, OSDiskType]] = ..., 
                os_sku: Optional[Union[str, _models.OSSKU]] = ..., 
                os_type: Optional[Union[str, OSType]] = ..., 
                windows_profile: Optional[AgentPoolWindowsProfile] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.MachineOSProfileLinuxProfile(_Model):
        linux_os_config: Optional[LinuxOSConfig]
        message_of_the_day: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                linux_os_config: Optional[LinuxOSConfig] = ..., 
                message_of_the_day: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.MachineProperties(_Model):
        billing: Optional[MachineBillingProfile]
        capacity_reservation: Optional[CapacityReservation]
        e_tag: Optional[str]
        eviction_policy: Optional[Union[str, ScaleSetEvictionPolicy]]
        flex_nodes_profile: Optional[MachineFlexNodesProfile]
        hardware: Optional[MachineHardwareProfile]
        kubernetes: Optional[MachineKubernetesProfile]
        local_dns_profile: Optional[LocalDNSProfile]
        mode: Optional[Union[str, AgentPoolMode]]
        network: Optional[MachineNetworkProperties]
        node_image_version: Optional[str]
        operating_system: Optional[MachineOSProfile]
        priority: Optional[Union[str, ScaleSetPriority]]
        provisioning_state: Optional[str]
        resource_id: Optional[str]
        security: Optional[MachineSecurityProfile]
        status: Optional[MachineStatus]
        tags: Optional[dict[str, str]]

        @overload
        def __init__(
                self, 
                *, 
                billing: Optional[MachineBillingProfile] = ..., 
                capacity_reservation: Optional[CapacityReservation] = ..., 
                eviction_policy: Optional[Union[str, ScaleSetEvictionPolicy]] = ..., 
                hardware: Optional[MachineHardwareProfile] = ..., 
                kubernetes: Optional[MachineKubernetesProfile] = ..., 
                local_dns_profile: Optional[LocalDNSProfile] = ..., 
                mode: Optional[Union[str, AgentPoolMode]] = ..., 
                network: Optional[MachineNetworkProperties] = ..., 
                operating_system: Optional[MachineOSProfile] = ..., 
                priority: Optional[Union[str, ScaleSetPriority]] = ..., 
                security: Optional[MachineSecurityProfile] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.MachineSecurityProfile(_Model):
        enable_encryption_at_host: Optional[bool]
        enable_secure_boot: Optional[bool]
        enable_vtpm: Optional[bool]
        ssh_access: Optional[Union[str, AgentPoolSSHAccess]]

        @overload
        def __init__(
                self, 
                *, 
                enable_encryption_at_host: Optional[bool] = ..., 
                enable_secure_boot: Optional[bool] = ..., 
                enable_vtpm: Optional[bool] = ..., 
                ssh_access: Optional[Union[str, AgentPoolSSHAccess]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.MachineStatus(_Model):
        creation_timestamp: Optional[datetime]
        drift_action: Optional[Union[str, DriftAction]]
        drift_reason: Optional[str]
        provisioning_error: Optional[ErrorDetail]
        vm_state: Optional[Union[str, VmState]]


    class azure.mgmt.containerservice.models.MaintenanceConfiguration(ProxyResource):
        id: str
        name: str
        properties: Optional[MaintenanceConfigurationProperties]
        system_data: SystemData
        type: str

        def __getattr__(self, name: str) -> Any: ...

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[MaintenanceConfigurationProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...

        def __setattr__(
                self, 
                key: str, 
                value: Any
            ) -> None: ...


    class azure.mgmt.containerservice.models.MaintenanceConfigurationProperties(_Model):
        maintenance_window: Optional[MaintenanceWindow]
        maintenance_window_id: Optional[str]
        not_allowed_time: Optional[list[TimeSpan]]
        time_in_week: Optional[list[TimeInWeek]]

        @overload
        def __init__(
                self, 
                *, 
                maintenance_window: Optional[MaintenanceWindow] = ..., 
                maintenance_window_id: Optional[str] = ..., 
                not_allowed_time: Optional[list[TimeSpan]] = ..., 
                time_in_week: Optional[list[TimeInWeek]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.MaintenanceWindow(_Model):
        duration_hours: int
        not_allowed_dates: Optional[list[DateSpan]]
        schedule: Schedule
        start_date: Optional[date]
        start_time: str
        utc_offset: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                duration_hours: int, 
                not_allowed_dates: Optional[list[DateSpan]] = ..., 
                schedule: Schedule, 
                start_date: Optional[date] = ..., 
                start_time: str, 
                utc_offset: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.MaintenanceWindowResource(TrackedResource):
        id: str
        location: str
        name: str
        properties: Optional[MaintenanceWindowResourceProperties]
        system_data: SystemData
        tags: dict[str, str]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                location: str, 
                properties: Optional[MaintenanceWindowResourceProperties] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.MaintenanceWindowResourceProperties(_Model):
        duration_hours: int
        not_allowed_dates: Optional[list[DateSpan]]
        provisioning_state: Optional[Union[str, ResourceProvisioningState]]
        schedule: Schedule
        start_date: Optional[date]
        start_time: str
        utc_offset: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                duration_hours: int, 
                not_allowed_dates: Optional[list[DateSpan]] = ..., 
                schedule: Schedule, 
                start_date: Optional[date] = ..., 
                start_time: str, 
                utc_offset: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.MaintenanceWindowSource(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CLUSTER_AUTO_UPGRADE_SCHEDULE = "ClusterAutoUpgradeSchedule"
        NODE_OS_UPGRADE_SCHEDULE = "NodeOSUpgradeSchedule"


    class azure.mgmt.containerservice.models.ManagedCluster(TrackedResource):
        e_tag: Optional[str]
        extended_location: Optional[ExtendedLocation]
        id: str
        identity: Optional[ManagedClusterIdentity]
        kind: Optional[str]
        location: str
        name: str
        properties: Optional[ManagedClusterProperties]
        sku: Optional[ManagedClusterSKU]
        system_data: SystemData
        tags: dict[str, str]
        type: str

        def __getattr__(self, name: str) -> Any: ...

        @overload
        def __init__(
                self, 
                *, 
                extended_location: Optional[ExtendedLocation] = ..., 
                identity: Optional[ManagedClusterIdentity] = ..., 
                kind: Optional[str] = ..., 
                location: str, 
                properties: Optional[ManagedClusterProperties] = ..., 
                sku: Optional[ManagedClusterSKU] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...

        def __setattr__(
                self, 
                key: str, 
                value: Any
            ) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterAADProfile(_Model):
        admin_group_object_i_ds: Optional[list[str]]
        client_app_id: Optional[str]
        enable_azure_rbac: Optional[bool]
        managed: Optional[bool]
        server_app_id: Optional[str]
        server_app_secret: Optional[str]
        tenant_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                admin_group_object_i_ds: Optional[list[str]] = ..., 
                client_app_id: Optional[str] = ..., 
                enable_azure_rbac: Optional[bool] = ..., 
                managed: Optional[bool] = ..., 
                server_app_id: Optional[str] = ..., 
                server_app_secret: Optional[str] = ..., 
                tenant_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterAIToolchainOperatorProfile(_Model):
        enabled: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterAPIServerAccessProfile(_Model):
        authorized_ip_ranges: Optional[list[str]]
        disable_run_command: Optional[bool]
        enable_private_cluster: Optional[bool]
        enable_private_cluster_public_fqdn: Optional[bool]
        enable_vnet_integration: Optional[bool]
        private_dns_zone: Optional[str]
        subnet_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                authorized_ip_ranges: Optional[list[str]] = ..., 
                disable_run_command: Optional[bool] = ..., 
                enable_private_cluster: Optional[bool] = ..., 
                enable_private_cluster_public_fqdn: Optional[bool] = ..., 
                enable_vnet_integration: Optional[bool] = ..., 
                private_dns_zone: Optional[str] = ..., 
                subnet_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterAccessProfile(TrackedResource):
        id: str
        location: str
        name: str
        properties: Optional[AccessProfile]
        system_data: SystemData
        tags: dict[str, str]
        type: str

        def __getattr__(self, name: str) -> Any: ...

        @overload
        def __init__(
                self, 
                *, 
                location: str, 
                properties: Optional[AccessProfile] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...

        def __setattr__(
                self, 
                key: str, 
                value: Any
            ) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterAddonProfile(_Model):
        config: Optional[dict[str, str]]
        enabled: bool
        identity: Optional[ManagedClusterAddonProfileIdentity]

        @overload
        def __init__(
                self, 
                *, 
                config: Optional[dict[str, str]] = ..., 
                enabled: bool
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterAddonProfileIdentity(UserAssignedIdentity):
        client_id: str
        object_id: str
        resource_id: str

        @overload
        def __init__(
                self, 
                *, 
                client_id: Optional[str] = ..., 
                object_id: Optional[str] = ..., 
                resource_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterAgentPoolProfile(ManagedClusterAgentPoolProfileProperties):
        artifact_streaming_profile: AgentPoolArtifactStreamingProfile
        availability_zones: list[str]
        capacity_reservation_group_id: str
        count: int
        creation_data: CreationData
        current_orchestrator_version: str
        e_tag: str
        enable_auto_scaling: bool
        enable_encryption_at_host: bool
        enable_fips: bool
        enable_node_public_ip: bool
        enable_os_disk_full_caching: bool
        enable_ultra_ssd: bool
        flex_nodes_profile: AgentPoolFlexNodesProfile
        gateway_profile: AgentPoolGatewayProfile
        gpu_instance_profile: Union[str, GPUInstanceProfile]
        gpu_profile: GPUProfile
        host_group_id: str
        kubelet_config: KubeletConfig
        kubelet_disk_type: Union[str, KubeletDiskType]
        linux_os_config: LinuxOSConfig
        local_dns_profile: LocalDNSProfile
        max_count: int
        max_pods: int
        message_of_the_day: str
        min_count: int
        mode: Union[str, AgentPoolMode]
        name: str
        network_profile: AgentPoolNetworkProfile
        node_image_version: str
        node_initialization_taints: list[str]
        node_labels: dict[str, str]
        node_public_ip_prefix_id: str
        node_taints: list[str]
        orchestrator_version: str
        os_disk_size_gb: int
        os_disk_type: Union[str, OSDiskType]
        os_sku: Union[str, azure.mgmt.containerservice.models.OSSKU]
        os_type: Union[str, OSType]
        pod_ip_allocation_mode: Union[str, PodIPAllocationMode]
        pod_subnet_id: str
        power_state: PowerState
        prepared_image_specification_profile: PreparedImageSpecificationProfile
        provisioning_state: str
        proximity_placement_group_id: str
        scale_down_mode: Union[str, ScaleDownMode]
        scale_set_eviction_policy: Union[str, ScaleSetEvictionPolicy]
        scale_set_priority: Union[str, ScaleSetPriority]
        security_profile: AgentPoolSecurityProfile
        spot_max_price: float
        status: AgentPoolStatus
        tags: dict[str, str]
        type: Union[str, AgentPoolType]
        upgrade_settings: AgentPoolUpgradeSettings
        upgrade_settings_blue_green: AgentPoolBlueGreenUpgradeSettings
        upgrade_strategy: Union[str, UpgradeStrategy]
        virtual_machine_nodes_status: list[VirtualMachineNodes]
        virtual_machines_profile: VirtualMachinesProfile
        vm_size: str
        vnet_subnet_id: str
        windows_profile: AgentPoolWindowsProfile
        workload_runtime: Union[str, WorkloadRuntime]

        @overload
        def __init__(
                self, 
                *, 
                artifact_streaming_profile: Optional[AgentPoolArtifactStreamingProfile] = ..., 
                availability_zones: Optional[list[str]] = ..., 
                capacity_reservation_group_id: Optional[str] = ..., 
                count: Optional[int] = ..., 
                creation_data: Optional[CreationData] = ..., 
                enable_auto_scaling: Optional[bool] = ..., 
                enable_encryption_at_host: Optional[bool] = ..., 
                enable_fips: Optional[bool] = ..., 
                enable_node_public_ip: Optional[bool] = ..., 
                enable_os_disk_full_caching: Optional[bool] = ..., 
                enable_ultra_ssd: Optional[bool] = ..., 
                flex_nodes_profile: Optional[AgentPoolFlexNodesProfile] = ..., 
                gateway_profile: Optional[AgentPoolGatewayProfile] = ..., 
                gpu_instance_profile: Optional[Union[str, GPUInstanceProfile]] = ..., 
                gpu_profile: Optional[GPUProfile] = ..., 
                host_group_id: Optional[str] = ..., 
                kubelet_config: Optional[KubeletConfig] = ..., 
                kubelet_disk_type: Optional[Union[str, KubeletDiskType]] = ..., 
                linux_os_config: Optional[LinuxOSConfig] = ..., 
                local_dns_profile: Optional[LocalDNSProfile] = ..., 
                max_count: Optional[int] = ..., 
                max_pods: Optional[int] = ..., 
                message_of_the_day: Optional[str] = ..., 
                min_count: Optional[int] = ..., 
                mode: Optional[Union[str, AgentPoolMode]] = ..., 
                name: str, 
                network_profile: Optional[AgentPoolNetworkProfile] = ..., 
                node_image_version: Optional[str] = ..., 
                node_initialization_taints: Optional[list[str]] = ..., 
                node_labels: Optional[dict[str, str]] = ..., 
                node_public_ip_prefix_id: Optional[str] = ..., 
                node_taints: Optional[list[str]] = ..., 
                orchestrator_version: Optional[str] = ..., 
                os_disk_size_gb: Optional[int] = ..., 
                os_disk_type: Optional[Union[str, OSDiskType]] = ..., 
                os_sku: Optional[Union[str, _models.OSSKU]] = ..., 
                os_type: Optional[Union[str, OSType]] = ..., 
                pod_ip_allocation_mode: Optional[Union[str, PodIPAllocationMode]] = ..., 
                pod_subnet_id: Optional[str] = ..., 
                power_state: Optional[PowerState] = ..., 
                prepared_image_specification_profile: Optional[PreparedImageSpecificationProfile] = ..., 
                proximity_placement_group_id: Optional[str] = ..., 
                scale_down_mode: Optional[Union[str, ScaleDownMode]] = ..., 
                scale_set_eviction_policy: Optional[Union[str, ScaleSetEvictionPolicy]] = ..., 
                scale_set_priority: Optional[Union[str, ScaleSetPriority]] = ..., 
                security_profile: Optional[AgentPoolSecurityProfile] = ..., 
                spot_max_price: Optional[float] = ..., 
                status: Optional[AgentPoolStatus] = ..., 
                tags: Optional[dict[str, str]] = ..., 
                type: Optional[Union[str, AgentPoolType]] = ..., 
                upgrade_settings: Optional[AgentPoolUpgradeSettings] = ..., 
                upgrade_settings_blue_green: Optional[AgentPoolBlueGreenUpgradeSettings] = ..., 
                upgrade_strategy: Optional[Union[str, UpgradeStrategy]] = ..., 
                virtual_machine_nodes_status: Optional[list[VirtualMachineNodes]] = ..., 
                virtual_machines_profile: Optional[VirtualMachinesProfile] = ..., 
                vm_size: Optional[str] = ..., 
                vnet_subnet_id: Optional[str] = ..., 
                windows_profile: Optional[AgentPoolWindowsProfile] = ..., 
                workload_runtime: Optional[Union[str, WorkloadRuntime]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterAgentPoolProfileProperties(_Model):
        artifact_streaming_profile: Optional[AgentPoolArtifactStreamingProfile]
        availability_zones: Optional[list[str]]
        capacity_reservation_group_id: Optional[str]
        count: Optional[int]
        creation_data: Optional[CreationData]
        current_orchestrator_version: Optional[str]
        e_tag: Optional[str]
        enable_auto_scaling: Optional[bool]
        enable_encryption_at_host: Optional[bool]
        enable_fips: Optional[bool]
        enable_node_public_ip: Optional[bool]
        enable_os_disk_full_caching: Optional[bool]
        enable_ultra_ssd: Optional[bool]
        flex_nodes_profile: Optional[AgentPoolFlexNodesProfile]
        gateway_profile: Optional[AgentPoolGatewayProfile]
        gpu_instance_profile: Optional[Union[str, GPUInstanceProfile]]
        gpu_profile: Optional[GPUProfile]
        host_group_id: Optional[str]
        kubelet_config: Optional[KubeletConfig]
        kubelet_disk_type: Optional[Union[str, KubeletDiskType]]
        linux_os_config: Optional[LinuxOSConfig]
        local_dns_profile: Optional[LocalDNSProfile]
        max_count: Optional[int]
        max_pods: Optional[int]
        message_of_the_day: Optional[str]
        min_count: Optional[int]
        mode: Optional[Union[str, AgentPoolMode]]
        network_profile: Optional[AgentPoolNetworkProfile]
        node_image_version: Optional[str]
        node_initialization_taints: Optional[list[str]]
        node_labels: Optional[dict[str, str]]
        node_public_ip_prefix_id: Optional[str]
        node_taints: Optional[list[str]]
        orchestrator_version: Optional[str]
        os_disk_size_gb: Optional[int]
        os_disk_type: Optional[Union[str, OSDiskType]]
        os_sku: Optional[Union[str, _models.OSSKU]]
        os_type: Optional[Union[str, OSType]]
        pod_ip_allocation_mode: Optional[Union[str, PodIPAllocationMode]]
        pod_subnet_id: Optional[str]
        power_state: Optional[PowerState]
        prepared_image_specification_profile: Optional[PreparedImageSpecificationProfile]
        provisioning_state: Optional[str]
        proximity_placement_group_id: Optional[str]
        scale_down_mode: Optional[Union[str, ScaleDownMode]]
        scale_set_eviction_policy: Optional[Union[str, ScaleSetEvictionPolicy]]
        scale_set_priority: Optional[Union[str, ScaleSetPriority]]
        security_profile: Optional[AgentPoolSecurityProfile]
        spot_max_price: Optional[float]
        status: Optional[AgentPoolStatus]
        tags: Optional[dict[str, str]]
        type: Optional[Union[str, AgentPoolType]]
        upgrade_settings: Optional[AgentPoolUpgradeSettings]
        upgrade_settings_blue_green: Optional[AgentPoolBlueGreenUpgradeSettings]
        upgrade_strategy: Optional[Union[str, UpgradeStrategy]]
        virtual_machine_nodes_status: Optional[list[VirtualMachineNodes]]
        virtual_machines_profile: Optional[VirtualMachinesProfile]
        vm_size: Optional[str]
        vnet_subnet_id: Optional[str]
        windows_profile: Optional[AgentPoolWindowsProfile]
        workload_runtime: Optional[Union[str, WorkloadRuntime]]

        @overload
        def __init__(
                self, 
                *, 
                artifact_streaming_profile: Optional[AgentPoolArtifactStreamingProfile] = ..., 
                availability_zones: Optional[list[str]] = ..., 
                capacity_reservation_group_id: Optional[str] = ..., 
                count: Optional[int] = ..., 
                creation_data: Optional[CreationData] = ..., 
                enable_auto_scaling: Optional[bool] = ..., 
                enable_encryption_at_host: Optional[bool] = ..., 
                enable_fips: Optional[bool] = ..., 
                enable_node_public_ip: Optional[bool] = ..., 
                enable_os_disk_full_caching: Optional[bool] = ..., 
                enable_ultra_ssd: Optional[bool] = ..., 
                flex_nodes_profile: Optional[AgentPoolFlexNodesProfile] = ..., 
                gateway_profile: Optional[AgentPoolGatewayProfile] = ..., 
                gpu_instance_profile: Optional[Union[str, GPUInstanceProfile]] = ..., 
                gpu_profile: Optional[GPUProfile] = ..., 
                host_group_id: Optional[str] = ..., 
                kubelet_config: Optional[KubeletConfig] = ..., 
                kubelet_disk_type: Optional[Union[str, KubeletDiskType]] = ..., 
                linux_os_config: Optional[LinuxOSConfig] = ..., 
                local_dns_profile: Optional[LocalDNSProfile] = ..., 
                max_count: Optional[int] = ..., 
                max_pods: Optional[int] = ..., 
                message_of_the_day: Optional[str] = ..., 
                min_count: Optional[int] = ..., 
                mode: Optional[Union[str, AgentPoolMode]] = ..., 
                network_profile: Optional[AgentPoolNetworkProfile] = ..., 
                node_image_version: Optional[str] = ..., 
                node_initialization_taints: Optional[list[str]] = ..., 
                node_labels: Optional[dict[str, str]] = ..., 
                node_public_ip_prefix_id: Optional[str] = ..., 
                node_taints: Optional[list[str]] = ..., 
                orchestrator_version: Optional[str] = ..., 
                os_disk_size_gb: Optional[int] = ..., 
                os_disk_type: Optional[Union[str, OSDiskType]] = ..., 
                os_sku: Optional[Union[str, _models.OSSKU]] = ..., 
                os_type: Optional[Union[str, OSType]] = ..., 
                pod_ip_allocation_mode: Optional[Union[str, PodIPAllocationMode]] = ..., 
                pod_subnet_id: Optional[str] = ..., 
                power_state: Optional[PowerState] = ..., 
                prepared_image_specification_profile: Optional[PreparedImageSpecificationProfile] = ..., 
                proximity_placement_group_id: Optional[str] = ..., 
                scale_down_mode: Optional[Union[str, ScaleDownMode]] = ..., 
                scale_set_eviction_policy: Optional[Union[str, ScaleSetEvictionPolicy]] = ..., 
                scale_set_priority: Optional[Union[str, ScaleSetPriority]] = ..., 
                security_profile: Optional[AgentPoolSecurityProfile] = ..., 
                spot_max_price: Optional[float] = ..., 
                status: Optional[AgentPoolStatus] = ..., 
                tags: Optional[dict[str, str]] = ..., 
                type: Optional[Union[str, AgentPoolType]] = ..., 
                upgrade_settings: Optional[AgentPoolUpgradeSettings] = ..., 
                upgrade_settings_blue_green: Optional[AgentPoolBlueGreenUpgradeSettings] = ..., 
                upgrade_strategy: Optional[Union[str, UpgradeStrategy]] = ..., 
                virtual_machine_nodes_status: Optional[list[VirtualMachineNodes]] = ..., 
                virtual_machines_profile: Optional[VirtualMachinesProfile] = ..., 
                vm_size: Optional[str] = ..., 
                vnet_subnet_id: Optional[str] = ..., 
                windows_profile: Optional[AgentPoolWindowsProfile] = ..., 
                workload_runtime: Optional[Union[str, WorkloadRuntime]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterAgentSandboxProfile(_Model):
        enabled: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterAppRoutingIstio(_Model):
        mode: Optional[Union[str, GatewayAPIIstioEnabled]]

        @overload
        def __init__(
                self, 
                *, 
                mode: Optional[Union[str, GatewayAPIIstioEnabled]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterAutoUpgradeProfile(_Model):
        node_os_upgrade_channel: Optional[Union[str, NodeOSUpgradeChannel]]
        upgrade_channel: Optional[Union[str, UpgradeChannel]]

        @overload
        def __init__(
                self, 
                *, 
                node_os_upgrade_channel: Optional[Union[str, NodeOSUpgradeChannel]] = ..., 
                upgrade_channel: Optional[Union[str, UpgradeChannel]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterAzureMonitorProfile(_Model):
        app_monitoring: Optional[ManagedClusterAzureMonitorProfileAppMonitoring]
        container_insights: Optional[ManagedClusterAzureMonitorProfileContainerInsights]
        metrics: Optional[ManagedClusterAzureMonitorProfileMetrics]

        @overload
        def __init__(
                self, 
                *, 
                app_monitoring: Optional[ManagedClusterAzureMonitorProfileAppMonitoring] = ..., 
                container_insights: Optional[ManagedClusterAzureMonitorProfileContainerInsights] = ..., 
                metrics: Optional[ManagedClusterAzureMonitorProfileMetrics] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterAzureMonitorProfileAppMonitoring(_Model):
        auto_instrumentation: Optional[ManagedClusterAzureMonitorProfileAppMonitoringAutoInstrumentation]
        open_telemetry_logs_and_traces: Optional[ManagedClusterAzureMonitorProfileAppMonitoringOpenTelemetryLogsAndTraces]
        open_telemetry_metrics: Optional[ManagedClusterAzureMonitorProfileAppMonitoringOpenTelemetryMetrics]

        @overload
        def __init__(
                self, 
                *, 
                auto_instrumentation: Optional[ManagedClusterAzureMonitorProfileAppMonitoringAutoInstrumentation] = ..., 
                open_telemetry_logs_and_traces: Optional[ManagedClusterAzureMonitorProfileAppMonitoringOpenTelemetryLogsAndTraces] = ..., 
                open_telemetry_metrics: Optional[ManagedClusterAzureMonitorProfileAppMonitoringOpenTelemetryMetrics] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterAzureMonitorProfileAppMonitoringAutoInstrumentation(_Model):
        enabled: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterAzureMonitorProfileAppMonitoringOpenTelemetryLogsAndTraces(_Model):
        enabled: Optional[bool]
        grpc_port: Optional[int]
        http_port: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ..., 
                grpc_port: Optional[int] = ..., 
                http_port: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterAzureMonitorProfileAppMonitoringOpenTelemetryMetrics(_Model):
        enabled: Optional[bool]
        grpc_port: Optional[int]
        http_port: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ..., 
                grpc_port: Optional[int] = ..., 
                http_port: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterAzureMonitorProfileContainerInsights(_Model):
        container_network_logs: Optional[Union[str, ContainerNetworkLogs]]
        disable_prometheus_metrics_scraping: Optional[bool]
        enabled: Optional[bool]
        log_analytics_workspace_resource_id: Optional[str]
        syslog_port: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                container_network_logs: Optional[Union[str, ContainerNetworkLogs]] = ..., 
                disable_prometheus_metrics_scraping: Optional[bool] = ..., 
                enabled: Optional[bool] = ..., 
                log_analytics_workspace_resource_id: Optional[str] = ..., 
                syslog_port: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterAzureMonitorProfileKubeStateMetrics(_Model):
        metric_annotations_allow_list: Optional[str]
        metric_labels_allowlist: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                metric_annotations_allow_list: Optional[str] = ..., 
                metric_labels_allowlist: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterAzureMonitorProfileMetrics(_Model):
        control_plane: Optional[ManagedClusterAzureMonitorProfileMetricsControlPlane]
        enabled: bool
        kube_state_metrics: Optional[ManagedClusterAzureMonitorProfileKubeStateMetrics]

        @overload
        def __init__(
                self, 
                *, 
                control_plane: Optional[ManagedClusterAzureMonitorProfileMetricsControlPlane] = ..., 
                enabled: bool, 
                kube_state_metrics: Optional[ManagedClusterAzureMonitorProfileKubeStateMetrics] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterAzureMonitorProfileMetricsControlPlane(_Model):
        enabled: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterBootstrapProfile(_Model):
        artifact_source: Optional[Union[str, ArtifactSource]]
        container_registry_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                artifact_source: Optional[Union[str, ArtifactSource]] = ..., 
                container_registry_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterControlPlaneScalingProfile(_Model):
        scaling_size: Union[str, ControlPlaneScalingSize]

        @overload
        def __init__(
                self, 
                *, 
                scaling_size: Union[str, ControlPlaneScalingSize]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterCostAnalysis(_Model):
        enabled: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterHTTPProxyConfig(_Model):
        effective_no_proxy: Optional[list[str]]
        enabled: Optional[bool]
        http_proxy: Optional[str]
        https_proxy: Optional[str]
        no_proxy: Optional[list[str]]
        trusted_ca: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ..., 
                http_proxy: Optional[str] = ..., 
                https_proxy: Optional[str] = ..., 
                no_proxy: Optional[list[str]] = ..., 
                trusted_ca: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterHealthMonitorProfile(_Model):
        enable_continuous_control_plane_and_addon_monitor: Optional[bool]
        enable_on_demand_monitor: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enable_continuous_control_plane_and_addon_monitor: Optional[bool] = ..., 
                enable_on_demand_monitor: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterHostedSystemProfile(_Model):
        enabled: Optional[bool]
        node_subnet_id: Optional[str]
        system_node_subnet_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ..., 
                node_subnet_id: Optional[str] = ..., 
                system_node_subnet_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterIdentity(_Model):
        delegated_resources: Optional[dict[str, DelegatedResource]]
        principal_id: Optional[str]
        tenant_id: Optional[str]
        type: Optional[Union[str, ResourceIdentityType]]
        user_assigned_identities: Optional[dict[str, ManagedServiceIdentityUserAssignedIdentitiesValue]]

        @overload
        def __init__(
                self, 
                *, 
                delegated_resources: Optional[dict[str, DelegatedResource]] = ..., 
                type: Optional[Union[str, ResourceIdentityType]] = ..., 
                user_assigned_identities: Optional[dict[str, ManagedServiceIdentityUserAssignedIdentitiesValue]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterIngressDefaultDomainProfile(_Model):
        domain_name: Optional[str]
        enabled: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterIngressProfile(_Model):
        application_load_balancer: Optional[ManagedClusterIngressProfileApplicationLoadBalancer]
        gateway_api: Optional[ManagedClusterIngressProfileGatewayConfiguration]
        web_app_routing: Optional[ManagedClusterIngressProfileWebAppRouting]

        @overload
        def __init__(
                self, 
                *, 
                application_load_balancer: Optional[ManagedClusterIngressProfileApplicationLoadBalancer] = ..., 
                gateway_api: Optional[ManagedClusterIngressProfileGatewayConfiguration] = ..., 
                web_app_routing: Optional[ManagedClusterIngressProfileWebAppRouting] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterIngressProfileApplicationLoadBalancer(_Model):
        enabled: Optional[bool]
        identity: Optional[UserAssignedIdentity]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterIngressProfileGatewayConfiguration(_Model):
        installation: Optional[Union[str, ManagedGatewayType]]

        @overload
        def __init__(
                self, 
                *, 
                installation: Optional[Union[str, ManagedGatewayType]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterIngressProfileNginx(_Model):
        default_ingress_controller_type: Optional[Union[str, NginxIngressControllerType]]

        @overload
        def __init__(
                self, 
                *, 
                default_ingress_controller_type: Optional[Union[str, NginxIngressControllerType]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterIngressProfileWebAppRouting(_Model):
        default_domain: Optional[ManagedClusterIngressDefaultDomainProfile]
        dns_zone_resource_ids: Optional[list[str]]
        enabled: Optional[bool]
        gateway_api_implementations: Optional[ManagedClusterWebAppRoutingGatewayAPIImplementations]
        identity: Optional[UserAssignedIdentity]
        nginx: Optional[ManagedClusterIngressProfileNginx]

        @overload
        def __init__(
                self, 
                *, 
                default_domain: Optional[ManagedClusterIngressDefaultDomainProfile] = ..., 
                dns_zone_resource_ids: Optional[list[str]] = ..., 
                enabled: Optional[bool] = ..., 
                gateway_api_implementations: Optional[ManagedClusterWebAppRoutingGatewayAPIImplementations] = ..., 
                nginx: Optional[ManagedClusterIngressProfileNginx] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterLoadBalancerProfile(_Model):
        allocated_outbound_ports: Optional[int]
        backend_pool_type: Optional[Union[str, BackendPoolType]]
        cluster_service_load_balancer_health_probe_mode: Optional[Union[str, ClusterServiceLoadBalancerHealthProbeMode]]
        effective_outbound_i_ps: Optional[list[ResourceReference]]
        enable_multiple_standard_load_balancers: Optional[bool]
        idle_timeout_in_minutes: Optional[int]
        managed_outbound_i_ps: Optional[ManagedClusterLoadBalancerProfileManagedOutboundIPs]
        outbound_i_ps: Optional[ManagedClusterLoadBalancerProfileOutboundIPs]
        outbound_ip_prefixes: Optional[ManagedClusterLoadBalancerProfileOutboundIPPrefixes]

        @overload
        def __init__(
                self, 
                *, 
                allocated_outbound_ports: Optional[int] = ..., 
                backend_pool_type: Optional[Union[str, BackendPoolType]] = ..., 
                cluster_service_load_balancer_health_probe_mode: Optional[Union[str, ClusterServiceLoadBalancerHealthProbeMode]] = ..., 
                enable_multiple_standard_load_balancers: Optional[bool] = ..., 
                idle_timeout_in_minutes: Optional[int] = ..., 
                managed_outbound_i_ps: Optional[ManagedClusterLoadBalancerProfileManagedOutboundIPs] = ..., 
                outbound_i_ps: Optional[ManagedClusterLoadBalancerProfileOutboundIPs] = ..., 
                outbound_ip_prefixes: Optional[ManagedClusterLoadBalancerProfileOutboundIPPrefixes] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterLoadBalancerProfileManagedOutboundIPs(_Model):
        count: Optional[int]
        count_ipv6: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                count: Optional[int] = ..., 
                count_ipv6: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterLoadBalancerProfileOutboundIPPrefixes(_Model):
        public_ip_prefixes: Optional[list[ResourceReference]]

        @overload
        def __init__(
                self, 
                *, 
                public_ip_prefixes: Optional[list[ResourceReference]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterLoadBalancerProfileOutboundIPs(_Model):
        public_i_ps: Optional[list[ResourceReference]]

        @overload
        def __init__(
                self, 
                *, 
                public_i_ps: Optional[list[ResourceReference]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterManagedOutboundIPProfile(_Model):
        count: Optional[int]
        count_ipv6: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                count: Optional[int] = ..., 
                count_ipv6: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterMetricsProfile(_Model):
        cost_analysis: Optional[ManagedClusterCostAnalysis]

        @overload
        def __init__(
                self, 
                *, 
                cost_analysis: Optional[ManagedClusterCostAnalysis] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterNATGatewayProfile(_Model):
        effective_outbound_i_ps: Optional[list[ResourceReference]]
        idle_timeout_in_minutes: Optional[int]
        managed_outbound_ip_profile: Optional[ManagedClusterManagedOutboundIPProfile]
        outbound_i_ps: Optional[ManagedClusterNATGatewayProfileOutboundIPs]
        outbound_ip_prefixes: Optional[ManagedClusterNATGatewayProfileOutboundIpPrefixes]
        sku: Optional[Union[str, ManagedClusterNATGatewaySku]]

        @overload
        def __init__(
                self, 
                *, 
                idle_timeout_in_minutes: Optional[int] = ..., 
                managed_outbound_ip_profile: Optional[ManagedClusterManagedOutboundIPProfile] = ..., 
                outbound_i_ps: Optional[ManagedClusterNATGatewayProfileOutboundIPs] = ..., 
                outbound_ip_prefixes: Optional[ManagedClusterNATGatewayProfileOutboundIpPrefixes] = ..., 
                sku: Optional[Union[str, ManagedClusterNATGatewaySku]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterNATGatewayProfileOutboundIPs(_Model):
        public_i_ps: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                public_i_ps: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterNATGatewayProfileOutboundIpPrefixes(_Model):
        public_ip_prefixes: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                public_ip_prefixes: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterNATGatewaySku(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        STANDARD = "Standard"
        STANDARD_V2 = "StandardV2"


    class azure.mgmt.containerservice.models.ManagedClusterNodeProvisioningProfile(_Model):
        default_node_pools: Optional[Union[str, NodeProvisioningDefaultNodePools]]
        mode: Optional[Union[str, NodeProvisioningMode]]

        @overload
        def __init__(
                self, 
                *, 
                default_node_pools: Optional[Union[str, NodeProvisioningDefaultNodePools]] = ..., 
                mode: Optional[Union[str, NodeProvisioningMode]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterNodeResourceGroupProfile(_Model):
        restriction_level: Optional[Union[str, RestrictionLevel]]

        @overload
        def __init__(
                self, 
                *, 
                restriction_level: Optional[Union[str, RestrictionLevel]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterOIDCIssuerProfile(_Model):
        enabled: Optional[bool]
        issuer_url: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterPodIdentity(_Model):
        binding_selector: Optional[str]
        identity: UserAssignedIdentity
        name: str
        namespace: str
        provisioning_info: Optional[ManagedClusterPodIdentityProvisioningInfo]
        provisioning_state: Optional[Union[str, ManagedClusterPodIdentityProvisioningState]]

        @overload
        def __init__(
                self, 
                *, 
                binding_selector: Optional[str] = ..., 
                identity: UserAssignedIdentity, 
                name: str, 
                namespace: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterPodIdentityException(_Model):
        name: str
        namespace: str
        pod_labels: dict[str, str]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                namespace: str, 
                pod_labels: dict[str, str]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterPodIdentityProfile(_Model):
        allow_network_plugin_kubenet: Optional[bool]
        enabled: Optional[bool]
        user_assigned_identities: Optional[list[ManagedClusterPodIdentity]]
        user_assigned_identity_exceptions: Optional[list[ManagedClusterPodIdentityException]]

        @overload
        def __init__(
                self, 
                *, 
                allow_network_plugin_kubenet: Optional[bool] = ..., 
                enabled: Optional[bool] = ..., 
                user_assigned_identities: Optional[list[ManagedClusterPodIdentity]] = ..., 
                user_assigned_identity_exceptions: Optional[list[ManagedClusterPodIdentityException]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterPodIdentityProvisioningError(_Model):
        error: Optional[ManagedClusterPodIdentityProvisioningErrorBody]

        @overload
        def __init__(
                self, 
                *, 
                error: Optional[ManagedClusterPodIdentityProvisioningErrorBody] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterPodIdentityProvisioningErrorBody(_Model):
        code: Optional[str]
        details: Optional[list[ManagedClusterPodIdentityProvisioningErrorBody]]
        message: Optional[str]
        target: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                code: Optional[str] = ..., 
                details: Optional[list[ManagedClusterPodIdentityProvisioningErrorBody]] = ..., 
                message: Optional[str] = ..., 
                target: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterPodIdentityProvisioningInfo(_Model):
        error: Optional[ManagedClusterPodIdentityProvisioningError]

        @overload
        def __init__(
                self, 
                *, 
                error: Optional[ManagedClusterPodIdentityProvisioningError] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterPodIdentityProvisioningState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ASSIGNED = "Assigned"
        CANCELED = "Canceled"
        DELETING = "Deleting"
        FAILED = "Failed"
        SUCCEEDED = "Succeeded"
        UPDATING = "Updating"


    class azure.mgmt.containerservice.models.ManagedClusterPodSnapshotProfile(_Model):
        enabled: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterPoolUpgradeProfile(_Model):
        components_by_releases: Optional[list[ComponentsByRelease]]
        kubernetes_version: str
        name: Optional[str]
        os_type: Union[str, OSType]
        upgrades: Optional[list[ManagedClusterPoolUpgradeProfileUpgradesItem]]

        @overload
        def __init__(
                self, 
                *, 
                components_by_releases: Optional[list[ComponentsByRelease]] = ..., 
                kubernetes_version: str, 
                name: Optional[str] = ..., 
                os_type: Union[str, OSType], 
                upgrades: Optional[list[ManagedClusterPoolUpgradeProfileUpgradesItem]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterPoolUpgradeProfileUpgradesItem(_Model):
        is_out_of_support: Optional[bool]
        is_preview: Optional[bool]
        kubernetes_version: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                is_out_of_support: Optional[bool] = ..., 
                is_preview: Optional[bool] = ..., 
                kubernetes_version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterProperties(_Model):
        aad_profile: Optional[ManagedClusterAADProfile]
        addon_profiles: Optional[dict[str, ManagedClusterAddonProfile]]
        agent_pool_profiles: Optional[list[ManagedClusterAgentPoolProfile]]
        agent_sandbox_profile: Optional[ManagedClusterAgentSandboxProfile]
        ai_toolchain_operator_profile: Optional[ManagedClusterAIToolchainOperatorProfile]
        api_server_access_profile: Optional[ManagedClusterAPIServerAccessProfile]
        auto_scaler_profile: Optional[ManagedClusterPropertiesAutoScalerProfile]
        auto_upgrade_profile: Optional[ManagedClusterAutoUpgradeProfile]
        azure_monitor_profile: Optional[ManagedClusterAzureMonitorProfile]
        azure_portal_fqdn: Optional[str]
        bootstrap_profile: Optional[ManagedClusterBootstrapProfile]
        control_plane_scaling_profile: Optional[ManagedClusterControlPlaneScalingProfile]
        creation_data: Optional[CreationData]
        current_kubernetes_version: Optional[str]
        disable_local_accounts: Optional[bool]
        disk_encryption_set_id: Optional[str]
        dns_prefix: Optional[str]
        enable_fips: Optional[bool]
        enable_namespace_resources: Optional[bool]
        enable_node_hardening: Optional[bool]
        enable_rbac: Optional[bool]
        fqdn: Optional[str]
        fqdn_subdomain: Optional[str]
        health_monitor_profile: Optional[ManagedClusterHealthMonitorProfile]
        hosted_system_profile: Optional[ManagedClusterHostedSystemProfile]
        http_proxy_config: Optional[ManagedClusterHTTPProxyConfig]
        identity_profile: Optional[dict[str, UserAssignedIdentity]]
        ingress_profile: Optional[ManagedClusterIngressProfile]
        kubernetes_version: Optional[str]
        linux_profile: Optional[ContainerServiceLinuxProfile]
        max_agent_pools: Optional[int]
        metrics_profile: Optional[ManagedClusterMetricsProfile]
        network_profile: Optional[ContainerServiceNetworkProfile]
        node_disruption_profile: Optional[NodeDisruptionProfile]
        node_provisioning_profile: Optional[ManagedClusterNodeProvisioningProfile]
        node_resource_group: Optional[str]
        node_resource_group_profile: Optional[ManagedClusterNodeResourceGroupProfile]
        oidc_issuer_profile: Optional[ManagedClusterOIDCIssuerProfile]
        pod_identity_profile: Optional[ManagedClusterPodIdentityProfile]
        pod_snapshot_profile: Optional[ManagedClusterPodSnapshotProfile]
        power_state: Optional[PowerState]
        private_fqdn: Optional[str]
        private_link_resources: Optional[list[PrivateLinkResource]]
        provisioning_state: Optional[str]
        public_network_access: Optional[Union[str, PublicNetworkAccess]]
        resource_uid: Optional[str]
        scheduler_profile: Optional[SchedulerProfile]
        security_profile: Optional[ManagedClusterSecurityProfile]
        service_mesh_profile: Optional[ServiceMeshProfile]
        service_principal_profile: Optional[ManagedClusterServicePrincipalProfile]
        status: Optional[ManagedClusterStatus]
        storage_profile: Optional[ManagedClusterStorageProfile]
        support_plan: Optional[Union[str, KubernetesSupportPlan]]
        upgrade_settings: Optional[ClusterUpgradeSettings]
        windows_profile: Optional[ManagedClusterWindowsProfile]
        workload_auto_scaler_profile: Optional[ManagedClusterWorkloadAutoScalerProfile]

        @overload
        def __init__(
                self, 
                *, 
                aad_profile: Optional[ManagedClusterAADProfile] = ..., 
                addon_profiles: Optional[dict[str, ManagedClusterAddonProfile]] = ..., 
                agent_pool_profiles: Optional[list[ManagedClusterAgentPoolProfile]] = ..., 
                agent_sandbox_profile: Optional[ManagedClusterAgentSandboxProfile] = ..., 
                ai_toolchain_operator_profile: Optional[ManagedClusterAIToolchainOperatorProfile] = ..., 
                api_server_access_profile: Optional[ManagedClusterAPIServerAccessProfile] = ..., 
                auto_scaler_profile: Optional[ManagedClusterPropertiesAutoScalerProfile] = ..., 
                auto_upgrade_profile: Optional[ManagedClusterAutoUpgradeProfile] = ..., 
                azure_monitor_profile: Optional[ManagedClusterAzureMonitorProfile] = ..., 
                bootstrap_profile: Optional[ManagedClusterBootstrapProfile] = ..., 
                control_plane_scaling_profile: Optional[ManagedClusterControlPlaneScalingProfile] = ..., 
                creation_data: Optional[CreationData] = ..., 
                disable_local_accounts: Optional[bool] = ..., 
                disk_encryption_set_id: Optional[str] = ..., 
                dns_prefix: Optional[str] = ..., 
                enable_fips: Optional[bool] = ..., 
                enable_namespace_resources: Optional[bool] = ..., 
                enable_node_hardening: Optional[bool] = ..., 
                enable_rbac: Optional[bool] = ..., 
                fqdn_subdomain: Optional[str] = ..., 
                health_monitor_profile: Optional[ManagedClusterHealthMonitorProfile] = ..., 
                hosted_system_profile: Optional[ManagedClusterHostedSystemProfile] = ..., 
                http_proxy_config: Optional[ManagedClusterHTTPProxyConfig] = ..., 
                identity_profile: Optional[dict[str, UserAssignedIdentity]] = ..., 
                ingress_profile: Optional[ManagedClusterIngressProfile] = ..., 
                kubernetes_version: Optional[str] = ..., 
                linux_profile: Optional[ContainerServiceLinuxProfile] = ..., 
                metrics_profile: Optional[ManagedClusterMetricsProfile] = ..., 
                network_profile: Optional[ContainerServiceNetworkProfile] = ..., 
                node_disruption_profile: Optional[NodeDisruptionProfile] = ..., 
                node_provisioning_profile: Optional[ManagedClusterNodeProvisioningProfile] = ..., 
                node_resource_group: Optional[str] = ..., 
                node_resource_group_profile: Optional[ManagedClusterNodeResourceGroupProfile] = ..., 
                oidc_issuer_profile: Optional[ManagedClusterOIDCIssuerProfile] = ..., 
                pod_identity_profile: Optional[ManagedClusterPodIdentityProfile] = ..., 
                pod_snapshot_profile: Optional[ManagedClusterPodSnapshotProfile] = ..., 
                private_link_resources: Optional[list[PrivateLinkResource]] = ..., 
                public_network_access: Optional[Union[str, PublicNetworkAccess]] = ..., 
                scheduler_profile: Optional[SchedulerProfile] = ..., 
                security_profile: Optional[ManagedClusterSecurityProfile] = ..., 
                service_mesh_profile: Optional[ServiceMeshProfile] = ..., 
                service_principal_profile: Optional[ManagedClusterServicePrincipalProfile] = ..., 
                status: Optional[ManagedClusterStatus] = ..., 
                storage_profile: Optional[ManagedClusterStorageProfile] = ..., 
                support_plan: Optional[Union[str, KubernetesSupportPlan]] = ..., 
                upgrade_settings: Optional[ClusterUpgradeSettings] = ..., 
                windows_profile: Optional[ManagedClusterWindowsProfile] = ..., 
                workload_auto_scaler_profile: Optional[ManagedClusterWorkloadAutoScalerProfile] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterPropertiesAutoScalerProfile(_Model):
        balance_similar_node_groups: Optional[str]
        daemonset_eviction_for_empty_nodes: Optional[bool]
        daemonset_eviction_for_occupied_nodes: Optional[bool]
        expander: Optional[Union[str, Expander]]
        ignore_daemonsets_utilization: Optional[bool]
        max_empty_bulk_delete: Optional[str]
        max_graceful_termination_sec: Optional[str]
        max_node_provision_time: Optional[str]
        max_total_unready_percentage: Optional[str]
        new_pod_scale_up_delay: Optional[str]
        ok_total_unready_count: Optional[str]
        scale_down_delay_after_add: Optional[str]
        scale_down_delay_after_delete: Optional[str]
        scale_down_delay_after_failure: Optional[str]
        scale_down_unneeded_time: Optional[str]
        scale_down_unready_time: Optional[str]
        scale_down_utilization_threshold: Optional[str]
        scan_interval: Optional[str]
        skip_nodes_with_local_storage: Optional[str]
        skip_nodes_with_system_pods: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                balance_similar_node_groups: Optional[str] = ..., 
                daemonset_eviction_for_empty_nodes: Optional[bool] = ..., 
                daemonset_eviction_for_occupied_nodes: Optional[bool] = ..., 
                expander: Optional[Union[str, Expander]] = ..., 
                ignore_daemonsets_utilization: Optional[bool] = ..., 
                max_empty_bulk_delete: Optional[str] = ..., 
                max_graceful_termination_sec: Optional[str] = ..., 
                max_node_provision_time: Optional[str] = ..., 
                max_total_unready_percentage: Optional[str] = ..., 
                new_pod_scale_up_delay: Optional[str] = ..., 
                ok_total_unready_count: Optional[str] = ..., 
                scale_down_delay_after_add: Optional[str] = ..., 
                scale_down_delay_after_delete: Optional[str] = ..., 
                scale_down_delay_after_failure: Optional[str] = ..., 
                scale_down_unneeded_time: Optional[str] = ..., 
                scale_down_unready_time: Optional[str] = ..., 
                scale_down_utilization_threshold: Optional[str] = ..., 
                scan_interval: Optional[str] = ..., 
                skip_nodes_with_local_storage: Optional[str] = ..., 
                skip_nodes_with_system_pods: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterPropertiesForSnapshot(_Model):
        enable_rbac: Optional[bool]
        kubernetes_version: Optional[str]
        network_profile: Optional[NetworkProfileForSnapshot]
        sku: Optional[ManagedClusterSKU]


    class azure.mgmt.containerservice.models.ManagedClusterSKU(_Model):
        name: Optional[Union[str, ManagedClusterSKUName]]
        tier: Optional[Union[str, ManagedClusterSKUTier]]

        @overload
        def __init__(
                self, 
                *, 
                name: Optional[Union[str, ManagedClusterSKUName]] = ..., 
                tier: Optional[Union[str, ManagedClusterSKUTier]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterSKUName(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTOMATIC = "Automatic"
        BASE = "Base"


    class azure.mgmt.containerservice.models.ManagedClusterSKUTier(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FREE = "Free"
        PREMIUM = "Premium"
        STANDARD = "Standard"


    class azure.mgmt.containerservice.models.ManagedClusterSecurityProfile(_Model):
        azure_key_vault_kms: Optional[AzureKeyVaultKms]
        custom_ca_trust_certificates: Optional[list[bytes]]
        defender: Optional[ManagedClusterSecurityProfileDefender]
        image_cleaner: Optional[ManagedClusterSecurityProfileImageCleaner]
        image_integrity: Optional[ManagedClusterSecurityProfileImageIntegrity]
        kubernetes_resource_object_encryption_profile: Optional[KubernetesResourceObjectEncryptionProfile]
        node_restriction: Optional[ManagedClusterSecurityProfileNodeRestriction]
        service_account_image_pull_profile: Optional[ServiceAccountImagePullProfile]
        workload_identity: Optional[ManagedClusterSecurityProfileWorkloadIdentity]

        @overload
        def __init__(
                self, 
                *, 
                azure_key_vault_kms: Optional[AzureKeyVaultKms] = ..., 
                custom_ca_trust_certificates: Optional[list[bytes]] = ..., 
                defender: Optional[ManagedClusterSecurityProfileDefender] = ..., 
                image_cleaner: Optional[ManagedClusterSecurityProfileImageCleaner] = ..., 
                image_integrity: Optional[ManagedClusterSecurityProfileImageIntegrity] = ..., 
                kubernetes_resource_object_encryption_profile: Optional[KubernetesResourceObjectEncryptionProfile] = ..., 
                node_restriction: Optional[ManagedClusterSecurityProfileNodeRestriction] = ..., 
                service_account_image_pull_profile: Optional[ServiceAccountImagePullProfile] = ..., 
                workload_identity: Optional[ManagedClusterSecurityProfileWorkloadIdentity] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterSecurityProfileDefender(_Model):
        log_analytics_workspace_resource_id: Optional[str]
        security_gating: Optional[ManagedClusterSecurityProfileDefenderSecurityGating]
        security_monitoring: Optional[ManagedClusterSecurityProfileDefenderSecurityMonitoring]

        @overload
        def __init__(
                self, 
                *, 
                log_analytics_workspace_resource_id: Optional[str] = ..., 
                security_gating: Optional[ManagedClusterSecurityProfileDefenderSecurityGating] = ..., 
                security_monitoring: Optional[ManagedClusterSecurityProfileDefenderSecurityMonitoring] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterSecurityProfileDefenderSecurityGating(_Model):
        allow_secret_access: Optional[bool]
        enabled: Optional[bool]
        identities: Optional[list[ManagedClusterSecurityProfileDefenderSecurityGatingIdentity]]

        @overload
        def __init__(
                self, 
                *, 
                allow_secret_access: Optional[bool] = ..., 
                enabled: Optional[bool] = ..., 
                identities: Optional[list[ManagedClusterSecurityProfileDefenderSecurityGatingIdentity]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterSecurityProfileDefenderSecurityGatingIdentity(_Model):
        azure_container_registry: Optional[str]
        identity: Optional[UserAssignedIdentity]

        @overload
        def __init__(
                self, 
                *, 
                azure_container_registry: Optional[str] = ..., 
                identity: Optional[UserAssignedIdentity] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterSecurityProfileDefenderSecurityMonitoring(_Model):
        enabled: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterSecurityProfileImageCleaner(_Model):
        enabled: Optional[bool]
        interval_hours: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ..., 
                interval_hours: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterSecurityProfileImageIntegrity(_Model):
        enabled: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterSecurityProfileNodeRestriction(_Model):
        enabled: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterSecurityProfileWorkloadIdentity(_Model):
        enabled: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterServicePrincipalProfile(_Model):
        client_id: str
        secret: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                client_id: str, 
                secret: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterSnapshot(TrackedResource):
        id: str
        location: str
        name: str
        properties: Optional[ManagedClusterSnapshotProperties]
        system_data: SystemData
        tags: dict[str, str]
        type: str

        def __getattr__(self, name: str) -> Any: ...

        @overload
        def __init__(
                self, 
                *, 
                location: str, 
                properties: Optional[ManagedClusterSnapshotProperties] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...

        def __setattr__(
                self, 
                key: str, 
                value: Any
            ) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterSnapshotProperties(_Model):
        creation_data: Optional[CreationData]
        managed_cluster_properties_read_only: Optional[ManagedClusterPropertiesForSnapshot]
        snapshot_type: Optional[Union[str, SnapshotType]]

        @overload
        def __init__(
                self, 
                *, 
                creation_data: Optional[CreationData] = ..., 
                snapshot_type: Optional[Union[str, SnapshotType]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterStaticEgressGatewayProfile(_Model):
        enabled: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterStatus(_Model):
        provisioning_error: Optional[ErrorDetail]


    class azure.mgmt.containerservice.models.ManagedClusterStorageProfile(_Model):
        blob_csi_driver: Optional[ManagedClusterStorageProfileBlobCSIDriver]
        disk_csi_driver: Optional[ManagedClusterStorageProfileDiskCSIDriver]
        file_csi_driver: Optional[ManagedClusterStorageProfileFileCSIDriver]
        snapshot_controller: Optional[ManagedClusterStorageProfileSnapshotController]

        @overload
        def __init__(
                self, 
                *, 
                blob_csi_driver: Optional[ManagedClusterStorageProfileBlobCSIDriver] = ..., 
                disk_csi_driver: Optional[ManagedClusterStorageProfileDiskCSIDriver] = ..., 
                file_csi_driver: Optional[ManagedClusterStorageProfileFileCSIDriver] = ..., 
                snapshot_controller: Optional[ManagedClusterStorageProfileSnapshotController] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterStorageProfileBlobCSIDriver(_Model):
        enabled: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterStorageProfileDiskCSIDriver(_Model):
        enabled: Optional[bool]
        quick_attach_detach: Optional[ManagedClusterStorageProfileDiskCSIDriverQuickAttachDetach]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ..., 
                quick_attach_detach: Optional[ManagedClusterStorageProfileDiskCSIDriverQuickAttachDetach] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterStorageProfileDiskCSIDriverQuickAttachDetach(_Model):
        enabled: Optional[bool]
        identity: Optional[UserAssignedIdentity]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterStorageProfileFileCSIDriver(_Model):
        enabled: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterStorageProfileSnapshotController(_Model):
        enabled: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterUpgradeProfile(ProxyResource):
        id: str
        name: str
        properties: ManagedClusterUpgradeProfileProperties
        system_data: SystemData
        type: str

        def __getattr__(self, name: str) -> Any: ...

        @overload
        def __init__(
                self, 
                *, 
                properties: ManagedClusterUpgradeProfileProperties
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...

        def __setattr__(
                self, 
                key: str, 
                value: Any
            ) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterUpgradeProfileProperties(_Model):
        agent_pool_profiles: list[ManagedClusterPoolUpgradeProfile]
        control_plane_profile: ManagedClusterPoolUpgradeProfile

        @overload
        def __init__(
                self, 
                *, 
                agent_pool_profiles: list[ManagedClusterPoolUpgradeProfile], 
                control_plane_profile: ManagedClusterPoolUpgradeProfile
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterWebAppRoutingGatewayAPIImplementations(_Model):
        app_routing_istio: Optional[ManagedClusterAppRoutingIstio]

        @overload
        def __init__(
                self, 
                *, 
                app_routing_istio: Optional[ManagedClusterAppRoutingIstio] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterWindowsProfile(_Model):
        admin_password: Optional[str]
        admin_username: str
        enable_csi_proxy: Optional[bool]
        gmsa_profile: Optional[WindowsGmsaProfile]
        license_type: Optional[Union[str, LicenseType]]

        @overload
        def __init__(
                self, 
                *, 
                admin_password: Optional[str] = ..., 
                admin_username: str, 
                enable_csi_proxy: Optional[bool] = ..., 
                gmsa_profile: Optional[WindowsGmsaProfile] = ..., 
                license_type: Optional[Union[str, LicenseType]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterWorkloadAutoScalerProfile(_Model):
        keda: Optional[ManagedClusterWorkloadAutoScalerProfileKeda]
        vertical_pod_autoscaler: Optional[ManagedClusterWorkloadAutoScalerProfileVerticalPodAutoscaler]

        @overload
        def __init__(
                self, 
                *, 
                keda: Optional[ManagedClusterWorkloadAutoScalerProfileKeda] = ..., 
                vertical_pod_autoscaler: Optional[ManagedClusterWorkloadAutoScalerProfileVerticalPodAutoscaler] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterWorkloadAutoScalerProfileKeda(_Model):
        enabled: bool

        @overload
        def __init__(
                self, 
                *, 
                enabled: bool
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedClusterWorkloadAutoScalerProfileVerticalPodAutoscaler(_Model):
        addon_autoscaling: Optional[Union[str, AddonAutoscaling]]
        enabled: bool

        @overload
        def __init__(
                self, 
                *, 
                addon_autoscaling: Optional[Union[str, AddonAutoscaling]] = ..., 
                enabled: bool
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedGatewayType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DISABLED = "Disabled"
        STANDARD = "Standard"


    class azure.mgmt.containerservice.models.ManagedNamespace(TrackedResource):
        e_tag: Optional[str]
        id: str
        location: str
        name: str
        properties: Optional[NamespaceProperties]
        system_data: SystemData
        tags: dict[str, str]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                location: str, 
                properties: Optional[NamespaceProperties] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ManagedServiceIdentityUserAssignedIdentitiesValue(_Model):
        client_id: Optional[str]
        principal_id: Optional[str]


    class azure.mgmt.containerservice.models.ManagementMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MANAGED = "Managed"
        UNMANAGED = "Unmanaged"


    class azure.mgmt.containerservice.models.ManualScaleProfile(_Model):
        count: Optional[int]
        size: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                count: Optional[int] = ..., 
                size: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.MeshMembership(ProxyResource):
        e_tag: Optional[str]
        id: str
        managed_by: Optional[str]
        name: str
        properties: Optional[MeshMembershipProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                managed_by: Optional[str] = ..., 
                properties: Optional[MeshMembershipProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.MeshMembershipPrivateConnectProfile(_Model):
        private_ip_address: Optional[str]
        subnet_resource_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                subnet_resource_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.MeshMembershipProperties(_Model):
        managed_mesh_id: str
        private_connect_profile: Optional[MeshMembershipPrivateConnectProfile]
        provisioning_state: Optional[Union[str, MeshMembershipProvisioningState]]

        @overload
        def __init__(
                self, 
                *, 
                managed_mesh_id: str, 
                private_connect_profile: Optional[MeshMembershipPrivateConnectProfile] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.MeshMembershipProvisioningState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CANCELED = "Canceled"
        CREATING = "Creating"
        DELETING = "Deleting"
        FAILED = "Failed"
        SUCCEEDED = "Succeeded"
        UPDATING = "Updating"


    class azure.mgmt.containerservice.models.MeshRevision(_Model):
        compatible_with: Optional[list[CompatibleVersions]]
        revision: Optional[str]
        upgrades: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                compatible_with: Optional[list[CompatibleVersions]] = ..., 
                revision: Optional[str] = ..., 
                upgrades: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.MeshRevisionProfile(ProxyResource):
        id: str
        name: str
        properties: Optional[MeshRevisionProfileProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[MeshRevisionProfileProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.MeshRevisionProfileProperties(_Model):
        mesh_revisions: Optional[list[MeshRevision]]

        @overload
        def __init__(
                self, 
                *, 
                mesh_revisions: Optional[list[MeshRevision]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.MeshUpgradeProfile(ProxyResource):
        id: str
        name: str
        properties: Optional[MeshUpgradeProfileProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[MeshUpgradeProfileProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.MeshUpgradeProfileProperties(MeshRevision):
        compatible_with: list[CompatibleVersions]
        revision: str
        upgrades: list[str]

        @overload
        def __init__(
                self, 
                *, 
                compatible_with: Optional[list[CompatibleVersions]] = ..., 
                revision: Optional[str] = ..., 
                upgrades: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.MigStrategy(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MIXED = "Mixed"
        NONE = "None"
        SINGLE = "Single"


    class azure.mgmt.containerservice.models.Mode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IPTABLES = "IPTABLES"
        IPVS = "IPVS"
        NFTABLES = "NFTABLES"


    class azure.mgmt.containerservice.models.NamespaceProperties(_Model):
        adoption_policy: Optional[Union[str, AdoptionPolicy]]
        annotations: Optional[dict[str, str]]
        default_network_policy: Optional[NetworkPolicies]
        default_resource_quota: Optional[ResourceQuota]
        delete_policy: Optional[Union[str, DeletePolicy]]
        labels: Optional[dict[str, str]]
        portal_fqdn: Optional[str]
        provisioning_state: Optional[Union[str, NamespaceProvisioningState]]

        @overload
        def __init__(
                self, 
                *, 
                adoption_policy: Optional[Union[str, AdoptionPolicy]] = ..., 
                annotations: Optional[dict[str, str]] = ..., 
                default_network_policy: Optional[NetworkPolicies] = ..., 
                default_resource_quota: Optional[ResourceQuota] = ..., 
                delete_policy: Optional[Union[str, DeletePolicy]] = ..., 
                labels: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.NamespaceProvisioningState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CANCELED = "Canceled"
        CREATING = "Creating"
        DELETING = "Deleting"
        FAILED = "Failed"
        SUCCEEDED = "Succeeded"
        UPDATING = "Updating"


    class azure.mgmt.containerservice.models.NetworkDataplane(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE = "azure"
        CILIUM = "cilium"


    class azure.mgmt.containerservice.models.NetworkMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BRIDGE = "bridge"
        TRANSPARENT = "transparent"


    class azure.mgmt.containerservice.models.NetworkPlugin(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE = "azure"
        KUBENET = "kubenet"
        NONE = "none"


    class azure.mgmt.containerservice.models.NetworkPluginMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        OVERLAY = "overlay"


    class azure.mgmt.containerservice.models.NetworkPolicies(_Model):
        egress: Optional[Union[str, PolicyRule]]
        ingress: Optional[Union[str, PolicyRule]]

        @overload
        def __init__(
                self, 
                *, 
                egress: Optional[Union[str, PolicyRule]] = ..., 
                ingress: Optional[Union[str, PolicyRule]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.NetworkPolicy(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE = "azure"
        CALICO = "calico"
        CILIUM = "cilium"
        NONE = "none"


    class azure.mgmt.containerservice.models.NetworkProfileForSnapshot(_Model):
        load_balancer_sku: Optional[Union[str, LoadBalancerSku]]
        network_mode: Optional[Union[str, NetworkMode]]
        network_plugin: Optional[Union[str, NetworkPlugin]]
        network_plugin_mode: Optional[Union[str, NetworkPluginMode]]
        network_policy: Optional[Union[str, NetworkPolicy]]

        @overload
        def __init__(
                self, 
                *, 
                load_balancer_sku: Optional[Union[str, LoadBalancerSku]] = ..., 
                network_mode: Optional[Union[str, NetworkMode]] = ..., 
                network_plugin: Optional[Union[str, NetworkPlugin]] = ..., 
                network_plugin_mode: Optional[Union[str, NetworkPluginMode]] = ..., 
                network_policy: Optional[Union[str, NetworkPolicy]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.NginxIngressControllerType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ANNOTATION_CONTROLLED = "AnnotationControlled"
        EXTERNAL = "External"
        INTERNAL = "Internal"
        NONE = "None"


    class azure.mgmt.containerservice.models.NodeDisruptionPolicy(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ALLOW = "Allow"
        ALLOW_DURING_MAINTENANCE_WINDOW = "AllowDuringMaintenanceWindow"
        BLOCK = "Block"


    class azure.mgmt.containerservice.models.NodeDisruptionProfile(_Model):
        node_disruption_policy: Optional[Union[str, NodeDisruptionPolicy]]

        @overload
        def __init__(
                self, 
                *, 
                node_disruption_policy: Optional[Union[str, NodeDisruptionPolicy]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.NodeImageGenerateUpgradeInsightsContent(GenerateUpgradeInsightsContent, discriminator='NodeImage'):
        agent_pool_name: str
        target_node_image_version: Optional[str]
        upgrade_type: Literal[UpgradeType.NODE_IMAGE]

        @overload
        def __init__(
                self, 
                *, 
                agent_pool_name: str, 
                target_node_image_version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.NodeImageUpgradeInsightProperties(UpgradeInsightProperties, discriminator='NodeImage'):
        agent_pool_name: Optional[str]
        context: Optional[UpgradeContext]
        current_node_image_version: Optional[str]
        evaluation: Optional[UpgradeInsightEvaluation]
        expires_at: datetime
        last_evaluated_at: datetime
        provisioning_state: Union[str, ResourceProvisioningState]
        target_node_image_version: Optional[str]
        upgrade_type: Literal[UpgradeType.NODE_IMAGE]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.NodeImageVersion(_Model):
        full_name: Optional[str]
        os: Optional[str]
        sku: Optional[str]
        version: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                full_name: Optional[str] = ..., 
                os: Optional[str] = ..., 
                sku: Optional[str] = ..., 
                version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.NodeOSUpgradeChannel(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        NODE_IMAGE = "NodeImage"
        NONE = "None"
        SECURITY_PATCH = "SecurityPatch"
        UNMANAGED = "Unmanaged"


    class azure.mgmt.containerservice.models.NodeProvisioningDefaultNodePools(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTO = "Auto"
        NONE = "None"


    class azure.mgmt.containerservice.models.NodeProvisioningMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTO = "Auto"
        MANUAL = "Manual"


    class azure.mgmt.containerservice.models.NvidiaDriverMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DEVICE_PLUGIN = "DevicePlugin"
        DRA = "DRA"


    class azure.mgmt.containerservice.models.NvidiaGPUProfile(_Model):
        driver_mode: Optional[Union[str, NvidiaDriverMode]]
        management_mode: Optional[Union[str, ManagementMode]]
        mig_profiles: Optional[list[Union[str, GPUInstanceProfile]]]
        mig_strategy: Optional[Union[str, MigStrategy]]

        @overload
        def __init__(
                self, 
                *, 
                driver_mode: Optional[Union[str, NvidiaDriverMode]] = ..., 
                management_mode: Optional[Union[str, ManagementMode]] = ..., 
                mig_profiles: Optional[list[Union[str, GPUInstanceProfile]]] = ..., 
                mig_strategy: Optional[Union[str, MigStrategy]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.OSDiskType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EPHEMERAL = "Ephemeral"
        MANAGED = "Managed"


    class azure.mgmt.containerservice.models.OSSKU(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_CONTAINER_LINUX = "AzureContainerLinux"
        AZURE_LINUX = "AzureLinux"
        AZURE_LINUX3 = "AzureLinux3"
        CBL_MARINER = "CBLMariner"
        FLATCAR = "Flatcar"
        MARINER = "Mariner"
        UBUNTU = "Ubuntu"
        UBUNTU2204 = "Ubuntu2204"
        UBUNTU2404 = "Ubuntu2404"
        UBUNTU2604 = "Ubuntu2604"
        WINDOWS2019 = "Windows2019"
        WINDOWS2022 = "Windows2022"
        WINDOWS2025 = "Windows2025"
        WINDOWS_ANNUAL = "WindowsAnnual"


    class azure.mgmt.containerservice.models.OSType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        LINUX = "Linux"
        WINDOWS = "Windows"


    class azure.mgmt.containerservice.models.OperationStatusResult(_Model):
        end_time: Optional[datetime]
        error: Optional[ErrorDetail]
        id: Optional[str]
        name: Optional[str]
        operation_type: Optional[str]
        operations: Optional[list[OperationStatusResult]]
        percent_complete: Optional[float]
        resource_id: Optional[str]
        start_time: Optional[datetime]
        status: str
        sub_operation_type: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                end_time: Optional[datetime] = ..., 
                error: Optional[ErrorDetail] = ..., 
                id: Optional[str] = ..., 
                name: Optional[str] = ..., 
                operations: Optional[list[OperationStatusResult]] = ..., 
                percent_complete: Optional[float] = ..., 
                start_time: Optional[datetime] = ..., 
                status: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.OperationValue(_Model):
        display: Optional[OperationValueDisplay]
        name: Optional[str]
        origin: Optional[str]

        def __getattr__(self, name: str) -> Any: ...

        @overload
        def __init__(
                self, 
                *, 
                display: Optional[OperationValueDisplay] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...

        def __setattr__(
                self, 
                key: str, 
                value: Any
            ) -> None: ...


    class azure.mgmt.containerservice.models.OperationValueDisplay(_Model):
        description: Optional[str]
        operation: Optional[str]
        provider: Optional[str]
        resource: Optional[str]


    class azure.mgmt.containerservice.models.Operator(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DOES_NOT_EXIST = "DoesNotExist"
        EXISTS = "Exists"
        IN = "In"
        NOT_IN = "NotIn"


    class azure.mgmt.containerservice.models.OutboundEnvironmentEndpoint(_Model):
        category: Optional[str]
        endpoints: Optional[list[EndpointDependency]]

        @overload
        def __init__(
                self, 
                *, 
                category: Optional[str] = ..., 
                endpoints: Optional[list[EndpointDependency]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.OutboundType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        LOAD_BALANCER = "loadBalancer"
        MANAGED_NAT_GATEWAY = "managedNATGateway"
        NONE = "none"
        USER_ASSIGNED_NAT_GATEWAY = "userAssignedNATGateway"
        USER_DEFINED_ROUTING = "userDefinedRouting"


    class azure.mgmt.containerservice.models.PodIPAllocationMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DYNAMIC_INDIVIDUAL = "DynamicIndividual"
        STATIC_BLOCK = "StaticBlock"


    class azure.mgmt.containerservice.models.PodLinkLocalAccess(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IMDS = "IMDS"
        NONE = "None"


    class azure.mgmt.containerservice.models.PolicyRule(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ALLOW_ALL = "AllowAll"
        ALLOW_SAME_NAMESPACE = "AllowSameNamespace"
        DENY_ALL = "DenyAll"


    class azure.mgmt.containerservice.models.PoolBootstrapData(_Model):
        azure: Optional[BootstrapAzureConfig]
        components: Optional[BootstrapComponentVersions]
        networking: Optional[BootstrapNetworkingConfig]
        node: Optional[BootstrapNodeConfig]


    class azure.mgmt.containerservice.models.PortRange(_Model):
        port_end: Optional[int]
        port_start: Optional[int]
        protocol: Optional[Union[str, Protocol]]

        @overload
        def __init__(
                self, 
                *, 
                port_end: Optional[int] = ..., 
                port_start: Optional[int] = ..., 
                protocol: Optional[Union[str, Protocol]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.PowerState(_Model):
        code: Optional[Union[str, Code]]

        @overload
        def __init__(
                self, 
                *, 
                code: Optional[Union[str, Code]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.PreparedImageSpecificationProfile(_Model):
        prepared_image_specification_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                prepared_image_specification_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.PrivateEndpoint(_Model):
        id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.PrivateEndpointConnection(ProxyResource):
        id: str
        name: str
        properties: Optional[PrivateEndpointConnectionProperties]
        system_data: SystemData
        type: str

        def __getattr__(self, name: str) -> Any: ...

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[PrivateEndpointConnectionProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...

        def __setattr__(
                self, 
                key: str, 
                value: Any
            ) -> None: ...


    class azure.mgmt.containerservice.models.PrivateEndpointConnectionListResult(_Model):
        next_link: Optional[str]
        value: Optional[list[PrivateEndpointConnection]]

        @overload
        def __init__(
                self, 
                *, 
                next_link: Optional[str] = ..., 
                value: Optional[list[PrivateEndpointConnection]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.PrivateEndpointConnectionProperties(_Model):
        private_endpoint: Optional[PrivateEndpoint]
        private_link_service_connection_state: PrivateLinkServiceConnectionState
        provisioning_state: Optional[Union[str, PrivateEndpointConnectionProvisioningState]]

        @overload
        def __init__(
                self, 
                *, 
                private_endpoint: Optional[PrivateEndpoint] = ..., 
                private_link_service_connection_state: PrivateLinkServiceConnectionState
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.PrivateEndpointConnectionProvisioningState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CANCELED = "Canceled"
        CREATING = "Creating"
        DELETING = "Deleting"
        FAILED = "Failed"
        SUCCEEDED = "Succeeded"


    class azure.mgmt.containerservice.models.PrivateLinkResource(_Model):
        group_id: Optional[str]
        id: Optional[str]
        name: Optional[str]
        private_link_service_id: Optional[str]
        required_members: Optional[list[str]]
        type: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                group_id: Optional[str] = ..., 
                id: Optional[str] = ..., 
                name: Optional[str] = ..., 
                required_members: Optional[list[str]] = ..., 
                type: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.PrivateLinkResourcesListResult(_Model):
        next_link: Optional[str]
        value: Optional[list[PrivateLinkResource]]

        @overload
        def __init__(
                self, 
                *, 
                next_link: Optional[str] = ..., 
                value: Optional[list[PrivateLinkResource]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.PrivateLinkServiceConnectionState(_Model):
        description: Optional[str]
        status: Optional[Union[str, ConnectionStatus]]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                status: Optional[Union[str, ConnectionStatus]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.Protocol(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        TCP = "TCP"
        UDP = "UDP"


    class azure.mgmt.containerservice.models.ProxyRedirectionMechanism(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CNI_CHAINING = "CNIChaining"
        INIT_CONTAINERS = "InitContainers"


    class azure.mgmt.containerservice.models.ProxyResource(Resource):
        id: str
        name: str
        system_data: SystemData
        type: str


    class azure.mgmt.containerservice.models.PublicNetworkAccess(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DISABLED = "Disabled"
        ENABLED = "Enabled"
        SECURED_BY_PERIMETER = "SecuredByPerimeter"


    class azure.mgmt.containerservice.models.RebalanceLoadBalancersRequestBody(_Model):
        load_balancer_names: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                load_balancer_names: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.RelativeMonthlySchedule(_Model):
        day_of_week: Union[str, WeekDay]
        interval_months: int
        week_index: Union[str, Type]

        @overload
        def __init__(
                self, 
                *, 
                day_of_week: Union[str, WeekDay], 
                interval_months: int, 
                week_index: Union[str, Type]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.Resource(_Model):
        id: Optional[str]
        name: Optional[str]
        system_data: Optional[SystemData]
        type: Optional[str]


    class azure.mgmt.containerservice.models.ResourceIdentityType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        NONE = "None"
        SYSTEM_ASSIGNED = "SystemAssigned"
        USER_ASSIGNED = "UserAssigned"


    class azure.mgmt.containerservice.models.ResourceProvisioningState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CANCELED = "Canceled"
        FAILED = "Failed"
        SUCCEEDED = "Succeeded"


    class azure.mgmt.containerservice.models.ResourceQuota(_Model):
        cpu_limit: Optional[str]
        cpu_request: Optional[str]
        memory_limit: Optional[str]
        memory_request: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                cpu_limit: Optional[str] = ..., 
                cpu_request: Optional[str] = ..., 
                memory_limit: Optional[str] = ..., 
                memory_request: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ResourceReference(_Model):
        id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ResourceSku(_Model):
        api_versions: Optional[list[str]]
        capabilities: Optional[list[ResourceSkuCapabilities]]
        capacity: Optional[ResourceSkuCapacity]
        costs: Optional[list[ResourceSkuCosts]]
        family: Optional[str]
        kind: Optional[str]
        location_info: Optional[list[ResourceSkuLocationInfo]]
        locations: Optional[list[str]]
        name: Optional[str]
        resource_type: Optional[str]
        restrictions: Optional[list[ResourceSkuRestrictions]]
        size: Optional[str]
        tier: Optional[str]


    class azure.mgmt.containerservice.models.ResourceSkuCapabilities(_Model):
        name: Optional[str]
        value: Optional[str]


    class azure.mgmt.containerservice.models.ResourceSkuCapacity(_Model):
        default: Optional[int]
        maximum: Optional[int]
        minimum: Optional[int]
        scale_type: Optional[Union[str, ResourceSkuCapacityScaleType]]


    class azure.mgmt.containerservice.models.ResourceSkuCapacityScaleType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTOMATIC = "Automatic"
        MANUAL = "Manual"
        NONE = "None"


    class azure.mgmt.containerservice.models.ResourceSkuCosts(_Model):
        extended_unit: Optional[str]
        meter_id: Optional[str]
        quantity: Optional[int]


    class azure.mgmt.containerservice.models.ResourceSkuLocationInfo(_Model):
        extended_locations: Optional[list[str]]
        location: Optional[str]
        type: Optional[Union[str, ExtendedLocationTypes]]
        zone_details: Optional[list[ResourceSkuZoneDetails]]
        zones: Optional[list[str]]


    class azure.mgmt.containerservice.models.ResourceSkuRestrictionInfo(_Model):
        locations: Optional[list[str]]
        zones: Optional[list[str]]


    class azure.mgmt.containerservice.models.ResourceSkuRestrictions(_Model):
        reason_code: Optional[Union[str, ResourceSkuRestrictionsReasonCode]]
        restriction_info: Optional[ResourceSkuRestrictionInfo]
        type: Optional[Union[str, ResourceSkuRestrictionsType]]
        values_property: Optional[list[str]]


    class azure.mgmt.containerservice.models.ResourceSkuRestrictionsReasonCode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        NOT_AVAILABLE_FOR_SUBSCRIPTION = "NotAvailableForSubscription"
        QUOTA_ID = "QuotaId"


    class azure.mgmt.containerservice.models.ResourceSkuRestrictionsType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        LOCATION = "Location"
        ZONE = "Zone"


    class azure.mgmt.containerservice.models.ResourceSkuZoneDetails(_Model):
        capabilities: Optional[list[ResourceSkuCapabilities]]
        name: Optional[list[str]]


    class azure.mgmt.containerservice.models.RestrictionLevel(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        READ_ONLY = "ReadOnly"
        UNRESTRICTED = "Unrestricted"


    class azure.mgmt.containerservice.models.RunCommandRequest(_Model):
        cluster_token: Optional[str]
        command: str
        context: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                cluster_token: Optional[str] = ..., 
                command: str, 
                context: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.RunCommandResult(_Model):
        id: Optional[str]
        properties: Optional[CommandResultProperties]

        def __getattr__(self, name: str) -> Any: ...

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[CommandResultProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...

        def __setattr__(
                self, 
                key: str, 
                value: Any
            ) -> None: ...


    class azure.mgmt.containerservice.models.SafeguardsAvailableVersion(ProxyResource):
        id: str
        name: str
        properties: SafeguardsAvailableVersionsProperties
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: SafeguardsAvailableVersionsProperties
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.SafeguardsAvailableVersionsProperties(_Model):
        is_default_version: Optional[bool]
        support: Optional[Union[str, SafeguardsSupport]]


    class azure.mgmt.containerservice.models.SafeguardsSupport(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PREVIEW = "Preview"
        STABLE = "Stable"


    class azure.mgmt.containerservice.models.ScaleDownMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DEALLOCATE = "Deallocate"
        DELETE = "Delete"


    class azure.mgmt.containerservice.models.ScaleProfile(_Model):
        autoscale: Optional[list[AutoScaleProfile]]
        manual: Optional[list[ManualScaleProfile]]

        @overload
        def __init__(
                self, 
                *, 
                autoscale: Optional[list[AutoScaleProfile]] = ..., 
                manual: Optional[list[ManualScaleProfile]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ScaleSetEvictionPolicy(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DEALLOCATE = "Deallocate"
        DELETE = "Delete"


    class azure.mgmt.containerservice.models.ScaleSetPriority(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        REGULAR = "Regular"
        SPOT = "Spot"


    class azure.mgmt.containerservice.models.Schedule(_Model):
        absolute_monthly: Optional[AbsoluteMonthlySchedule]
        daily: Optional[DailySchedule]
        relative_monthly: Optional[RelativeMonthlySchedule]
        weekly: Optional[WeeklySchedule]

        @overload
        def __init__(
                self, 
                *, 
                absolute_monthly: Optional[AbsoluteMonthlySchedule] = ..., 
                daily: Optional[DailySchedule] = ..., 
                relative_monthly: Optional[RelativeMonthlySchedule] = ..., 
                weekly: Optional[WeeklySchedule] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.SchedulerConfigMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DEFAULT = "Default"
        MANAGED_BY_CRD = "ManagedByCRD"


    class azure.mgmt.containerservice.models.SchedulerInstanceProfile(_Model):
        scheduler_config_mode: Optional[Union[str, SchedulerConfigMode]]

        @overload
        def __init__(
                self, 
                *, 
                scheduler_config_mode: Optional[Union[str, SchedulerConfigMode]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.SchedulerProfile(_Model):
        upstream: Optional[SchedulerInstanceProfile]

        @overload
        def __init__(
                self, 
                *, 
                upstream: Optional[SchedulerInstanceProfile] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ScopeEvaluationResult(_Model):
        context: Optional[UpgradeContext]
        current_kubernetes_version: Optional[str]
        evaluation: Optional[UpgradeInsightEvaluation]
        kubernetes_version_end_of_support_date: Optional[date]
        kubernetes_version_support_status: Optional[Union[str, KubernetesVersionSupportStatus]]


    class azure.mgmt.containerservice.models.SeccompDefault(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        RUNTIME_DEFAULT = "RuntimeDefault"
        UNCONFINED = "Unconfined"


    class azure.mgmt.containerservice.models.ServiceAccountImagePullProfile(_Model):
        default_managed_identity_id: Optional[str]
        enabled: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                default_managed_identity_id: Optional[str] = ..., 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.ServiceMeshMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DISABLED = "Disabled"
        ISTIO = "Istio"


    class azure.mgmt.containerservice.models.ServiceMeshProfile(_Model):
        istio: Optional[IstioServiceMesh]
        mode: Union[str, ServiceMeshMode]

        @overload
        def __init__(
                self, 
                *, 
                istio: Optional[IstioServiceMesh] = ..., 
                mode: Union[str, ServiceMeshMode]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.Snapshot(TrackedResource):
        id: str
        location: str
        name: str
        properties: Optional[SnapshotProperties]
        system_data: SystemData
        tags: dict[str, str]
        type: str

        def __getattr__(self, name: str) -> Any: ...

        @overload
        def __init__(
                self, 
                *, 
                location: str, 
                properties: Optional[SnapshotProperties] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...

        def __setattr__(
                self, 
                key: str, 
                value: Any
            ) -> None: ...


    class azure.mgmt.containerservice.models.SnapshotProperties(_Model):
        creation_data: Optional[CreationData]
        enable_fips: Optional[bool]
        kubernetes_version: Optional[str]
        node_image_version: Optional[str]
        os_sku: Optional[Union[str, _models.OSSKU]]
        os_type: Optional[Union[str, OSType]]
        snapshot_type: Optional[Union[str, SnapshotType]]
        vm_size: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                creation_data: Optional[CreationData] = ..., 
                snapshot_type: Optional[Union[str, SnapshotType]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.SnapshotType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MANAGED_CLUSTER = "ManagedCluster"
        NODE_POOL = "NodePool"


    class azure.mgmt.containerservice.models.SoftEvictionGracePeriod(_Model):
        memory_available: Optional[str]
        node_fs_available: Optional[str]
        node_fs_inodes_free: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                memory_available: Optional[str] = ..., 
                node_fs_available: Optional[str] = ..., 
                node_fs_inodes_free: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.SoftEvictionThreshold(_Model):
        memory_available: Optional[str]
        node_fs_available: Optional[str]
        node_fs_inodes_free: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                memory_available: Optional[str] = ..., 
                node_fs_available: Optional[str] = ..., 
                node_fs_inodes_free: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.SysctlConfig(_Model):
        fs_aio_max_nr: Optional[int]
        fs_file_max: Optional[int]
        fs_inotify_max_user_watches: Optional[int]
        fs_nr_open: Optional[int]
        kernel_threads_max: Optional[int]
        net_core_netdev_max_backlog: Optional[int]
        net_core_optmem_max: Optional[int]
        net_core_rmem_default: Optional[int]
        net_core_rmem_max: Optional[int]
        net_core_somaxconn: Optional[int]
        net_core_wmem_default: Optional[int]
        net_core_wmem_max: Optional[int]
        net_ipv4_ip_local_port_range: Optional[str]
        net_ipv4_neigh_default_gc_thresh1: Optional[int]
        net_ipv4_neigh_default_gc_thresh2: Optional[int]
        net_ipv4_neigh_default_gc_thresh3: Optional[int]
        net_ipv4_tcp_fin_timeout: Optional[int]
        net_ipv4_tcp_keepalive_probes: Optional[int]
        net_ipv4_tcp_keepalive_time: Optional[int]
        net_ipv4_tcp_max_syn_backlog: Optional[int]
        net_ipv4_tcp_max_tw_buckets: Optional[int]
        net_ipv4_tcp_tw_reuse: Optional[bool]
        net_ipv4_tcpkeepalive_intvl: Optional[int]
        net_netfilter_nf_conntrack_buckets: Optional[int]
        net_netfilter_nf_conntrack_max: Optional[int]
        vm_max_map_count: Optional[int]
        vm_swappiness: Optional[int]
        vm_vfs_cache_pressure: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                fs_aio_max_nr: Optional[int] = ..., 
                fs_file_max: Optional[int] = ..., 
                fs_inotify_max_user_watches: Optional[int] = ..., 
                fs_nr_open: Optional[int] = ..., 
                kernel_threads_max: Optional[int] = ..., 
                net_core_netdev_max_backlog: Optional[int] = ..., 
                net_core_optmem_max: Optional[int] = ..., 
                net_core_rmem_default: Optional[int] = ..., 
                net_core_rmem_max: Optional[int] = ..., 
                net_core_somaxconn: Optional[int] = ..., 
                net_core_wmem_default: Optional[int] = ..., 
                net_core_wmem_max: Optional[int] = ..., 
                net_ipv4_ip_local_port_range: Optional[str] = ..., 
                net_ipv4_neigh_default_gc_thresh1: Optional[int] = ..., 
                net_ipv4_neigh_default_gc_thresh2: Optional[int] = ..., 
                net_ipv4_neigh_default_gc_thresh3: Optional[int] = ..., 
                net_ipv4_tcp_fin_timeout: Optional[int] = ..., 
                net_ipv4_tcp_keepalive_probes: Optional[int] = ..., 
                net_ipv4_tcp_keepalive_time: Optional[int] = ..., 
                net_ipv4_tcp_max_syn_backlog: Optional[int] = ..., 
                net_ipv4_tcp_max_tw_buckets: Optional[int] = ..., 
                net_ipv4_tcp_tw_reuse: Optional[bool] = ..., 
                net_ipv4_tcpkeepalive_intvl: Optional[int] = ..., 
                net_netfilter_nf_conntrack_buckets: Optional[int] = ..., 
                net_netfilter_nf_conntrack_max: Optional[int] = ..., 
                vm_max_map_count: Optional[int] = ..., 
                vm_swappiness: Optional[int] = ..., 
                vm_vfs_cache_pressure: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.SystemData(_Model):
        created_at: Optional[datetime]
        created_by: Optional[str]
        created_by_type: Optional[Union[str, CreatedByType]]
        last_modified_at: Optional[datetime]
        last_modified_by: Optional[str]
        last_modified_by_type: Optional[Union[str, CreatedByType]]

        @overload
        def __init__(
                self, 
                *, 
                created_at: Optional[datetime] = ..., 
                created_by: Optional[str] = ..., 
                created_by_type: Optional[Union[str, CreatedByType]] = ..., 
                last_modified_at: Optional[datetime] = ..., 
                last_modified_by: Optional[str] = ..., 
                last_modified_by_type: Optional[Union[str, CreatedByType]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.TagsObject(_Model):
        tags: Optional[dict[str, str]]

        @overload
        def __init__(
                self, 
                *, 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.TimeInWeek(_Model):
        day: Optional[Union[str, WeekDay]]
        hour_slots: Optional[list[int]]

        @overload
        def __init__(
                self, 
                *, 
                day: Optional[Union[str, WeekDay]] = ..., 
                hour_slots: Optional[list[int]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.TimeSpan(_Model):
        end: Optional[datetime]
        start: Optional[datetime]

        @overload
        def __init__(
                self, 
                *, 
                end: Optional[datetime] = ..., 
                start: Optional[datetime] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.TrackedResource(Resource):
        id: str
        location: str
        name: str
        system_data: SystemData
        tags: Optional[dict[str, str]]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                location: str, 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.TransitEncryptionType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        M_TLS = "mTLS"
        NONE = "None"
        WIRE_GUARD = "WireGuard"


    class azure.mgmt.containerservice.models.TrustedAccessRole(_Model):
        name: Optional[str]
        rules: Optional[list[TrustedAccessRoleRule]]
        source_resource_type: Optional[str]


    class azure.mgmt.containerservice.models.TrustedAccessRoleBinding(ProxyResource):
        id: str
        name: str
        properties: TrustedAccessRoleBindingProperties
        system_data: SystemData
        type: str

        def __getattr__(self, name: str) -> Any: ...

        @overload
        def __init__(
                self, 
                *, 
                properties: TrustedAccessRoleBindingProperties
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...

        def __setattr__(
                self, 
                key: str, 
                value: Any
            ) -> None: ...


    class azure.mgmt.containerservice.models.TrustedAccessRoleBindingProperties(_Model):
        provisioning_state: Optional[Union[str, TrustedAccessRoleBindingProvisioningState]]
        roles: list[str]
        source_resource_id: str

        @overload
        def __init__(
                self, 
                *, 
                roles: list[str], 
                source_resource_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.TrustedAccessRoleBindingProvisioningState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CANCELED = "Canceled"
        DELETING = "Deleting"
        FAILED = "Failed"
        SUCCEEDED = "Succeeded"
        UPDATING = "Updating"


    class azure.mgmt.containerservice.models.TrustedAccessRoleRule(_Model):
        api_groups: Optional[list[str]]
        non_resource_ur_ls: Optional[list[str]]
        resource_names: Optional[list[str]]
        resources: Optional[list[str]]
        verbs: Optional[list[str]]


    class azure.mgmt.containerservice.models.Type(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FIRST = "First"
        FOURTH = "Fourth"
        LAST = "Last"
        SECOND = "Second"
        THIRD = "Third"


    class azure.mgmt.containerservice.models.UndrainableNodeBehavior(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CORDON = "Cordon"
        SCHEDULE = "Schedule"


    class azure.mgmt.containerservice.models.UpgradeChannel(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        NODE_IMAGE = "node-image"
        NONE = "none"
        PATCH = "patch"
        RAPID = "rapid"
        STABLE = "stable"


    class azure.mgmt.containerservice.models.UpgradeContext(_Model):
        current_upgrade_strategy: Optional[Union[str, UpgradeInsightStrategy]]
        last_successful_upgrade_time: Optional[datetime]
        next_maintenance_window: Optional[UpgradeInsightMaintenanceWindow]


    class azure.mgmt.containerservice.models.UpgradeGateSettings(_Model):
        enabled: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.UpgradeInsight(ProxyResource):
        id: str
        name: str
        properties: Optional[UpgradeInsightProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[UpgradeInsightProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.UpgradeInsightEvaluation(_Model):
        detected_issues: Optional[list[DetectedUpgradeIssue]]
        evaluated_at: datetime
        status: Union[str, UpgradeInsightStatus]


    class azure.mgmt.containerservice.models.UpgradeInsightImpactedResource(_Model):
        kind: str
        resource_type: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                kind: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.UpgradeInsightMaintenanceWindow(_Model):
        end_time: Optional[datetime]
        maintenance_configuration_name: Optional[str]
        source: Optional[Union[str, MaintenanceWindowSource]]
        start_time: Optional[datetime]


    class azure.mgmt.containerservice.models.UpgradeInsightProperties(_Model):
        expires_at: Optional[datetime]
        last_evaluated_at: Optional[datetime]
        provisioning_state: Optional[Union[str, ResourceProvisioningState]]
        upgrade_type: str

        @overload
        def __init__(
                self, 
                *, 
                upgrade_type: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.UpgradeInsightRecommendedAction(_Model):
        details: Optional[str]
        documentation_link: Optional[str]
        title: Optional[str]


    class azure.mgmt.containerservice.models.UpgradeInsightStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FAILED = "Failed"
        PASSED = "Passed"
        WARNING = "Warning"


    class azure.mgmt.containerservice.models.UpgradeInsightStrategy(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTO = "Auto"
        MANUAL = "Manual"


    class azure.mgmt.containerservice.models.UpgradeIssueSeverity(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BLOCKING = "Blocking"
        WARNING = "Warning"


    class azure.mgmt.containerservice.models.UpgradeIssueType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        API_BREAKING_CHANGE = "APIBreakingChange"
        COMPONENT_VERSION_MISMATCH = "ComponentVersionMismatch"
        NODE_IMAGE_OUT_OF_SLA = "NodeImageOutOfSLA"
        PDB_CONSTRAINT = "PDBConstraint"
        QUOTA_EXCEEDED = "QuotaExceeded"
        SUBNET_IP_EXHAUSTED = "SubnetIPExhausted"
        UNSUPPORTED_KUBERNETES_VERSION = "UnsupportedKubernetesVersion"


    class azure.mgmt.containerservice.models.UpgradeOverrideSettings(_Model):
        force_upgrade: Optional[bool]
        until: Optional[datetime]

        @overload
        def __init__(
                self, 
                *, 
                force_upgrade: Optional[bool] = ..., 
                until: Optional[datetime] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.UpgradeStrategy(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BLUE_GREEN = "BlueGreen"
        ROLLING = "Rolling"


    class azure.mgmt.containerservice.models.UpgradeType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGENT_POOL = "AgentPool"
        CONTROL_PLANE = "ControlPlane"
        CONTROL_PLANE_AND_AGENT_POOLS = "ControlPlaneAndAgentPools"
        NODE_IMAGE = "NodeImage"


    class azure.mgmt.containerservice.models.UserAssignedIdentity(_Model):
        client_id: Optional[str]
        object_id: Optional[str]
        resource_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                client_id: Optional[str] = ..., 
                object_id: Optional[str] = ..., 
                resource_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.VirtualMachineNodes(_Model):
        count: Optional[int]
        size: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                count: Optional[int] = ..., 
                size: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.VirtualMachinesProfile(_Model):
        scale: Optional[ScaleProfile]

        @overload
        def __init__(
                self, 
                *, 
                scale: Optional[ScaleProfile] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.VmState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DELETED = "Deleted"
        RUNNING = "Running"


    class azure.mgmt.containerservice.models.WeekDay(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FRIDAY = "Friday"
        MONDAY = "Monday"
        SATURDAY = "Saturday"
        SUNDAY = "Sunday"
        THURSDAY = "Thursday"
        TUESDAY = "Tuesday"
        WEDNESDAY = "Wednesday"


    class azure.mgmt.containerservice.models.WeeklySchedule(_Model):
        day_of_week: Union[str, WeekDay]
        interval_weeks: int

        @overload
        def __init__(
                self, 
                *, 
                day_of_week: Union[str, WeekDay], 
                interval_weeks: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.WindowsGmsaProfile(_Model):
        dns_server: Optional[str]
        enabled: Optional[bool]
        root_domain_name: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                dns_server: Optional[str] = ..., 
                enabled: Optional[bool] = ..., 
                root_domain_name: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.containerservice.models.WorkloadRuntime(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        KATA_MSHV_VM_ISOLATION = "KataMshvVmIsolation"
        KATA_VM_ISOLATION = "KataVmIsolation"
        OCI_CONTAINER = "OCIContainer"
        WASM_WASI = "WasmWasi"


namespace azure.mgmt.containerservice.operations

    class azure.mgmt.containerservice.operations.AgentFabricMembershipsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_fabric_membership_name: str, 
                resource: AgentFabricMembership, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[AgentFabricMembership]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_fabric_membership_name: str, 
                resource: AgentFabricMembership, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[AgentFabricMembership]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_fabric_membership_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[AgentFabricMembership]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'agent_fabric_membership_name']}, api_versions_list=['2026-10-02-preview'])
        def begin_delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_fabric_membership_name: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'agent_fabric_membership_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_fabric_membership_name: str, 
                **kwargs: Any
            ) -> AgentFabricMembership: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list_by_managed_cluster(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> ItemPaged[AgentFabricMembership]: ...


    class azure.mgmt.containerservice.operations.AgentPoolsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def begin_abort_latest_operation(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'agent_pool_name']}, api_versions_list=['2026-10-02-preview'])
        def begin_complete_upgrade(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                parameters: AgentPool, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> LROPoller[AgentPool]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                parameters: AgentPool, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> LROPoller[AgentPool]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> LROPoller[AgentPool]: ...

        @distributed_trace
        def begin_delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                *, 
                etag: Optional[str] = ..., 
                ignore_pod_disruption_budget: Optional[bool] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @overload
        def begin_delete_machines(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                machines: AgentPoolDeleteMachinesParameter, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @overload
        def begin_delete_machines(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                machines: AgentPoolDeleteMachinesParameter, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @overload
        def begin_delete_machines(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                machines: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @overload
        def begin_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                parameters: AgentPoolUpdate, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> LROPoller[AgentPool]: ...

        @overload
        def begin_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                parameters: AgentPoolUpdate, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> LROPoller[AgentPool]: ...

        @overload
        def begin_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> LROPoller[AgentPool]: ...

        @distributed_trace
        def begin_upgrade_node_image_version(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                **kwargs: Any
            ) -> AgentPool: ...

        @distributed_trace
        def get_available_agent_pool_versions(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> AgentPoolAvailableVersions: ...

        @distributed_trace
        def get_upgrade_profile(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                **kwargs: Any
            ) -> AgentPoolUpgradeProfile: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> ItemPaged[AgentPool]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'agent_pool_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list_bootstrap_data(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                **kwargs: Any
            ) -> PoolBootstrapData: ...


    class azure.mgmt.containerservice.operations.AlertConfigurationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                configuration_name: str, 
                resource: AlertConfiguration, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[AlertConfiguration]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                configuration_name: str, 
                resource: AlertConfiguration, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[AlertConfiguration]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                configuration_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[AlertConfiguration]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'configuration_name']}, api_versions_list=['2026-10-02-preview'])
        def begin_delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                configuration_name: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'configuration_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                configuration_name: str, 
                **kwargs: Any
            ) -> AlertConfiguration: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list_by_managed_cluster(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> ItemPaged[AlertConfiguration]: ...


    class azure.mgmt.containerservice.operations.ContainerServiceOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list_node_image_versions(
                self, 
                location: str, 
                **kwargs: Any
            ) -> ItemPaged[NodeImageVersion]: ...


    class azure.mgmt.containerservice.operations.IdentityBindingsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                identity_binding_name: str, 
                parameters: IdentityBinding, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[IdentityBinding]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                identity_binding_name: str, 
                parameters: IdentityBinding, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[IdentityBinding]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                identity_binding_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[IdentityBinding]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-04-01', params_added_on={'2026-04-01': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'identity_binding_name']}, api_versions_list=['2026-04-01', '2026-05-01', '2026-06-01', '2026-07-01', '2026-08-01', '2026-09-01', '2026-10-01', '2026-10-02-preview'])
        def begin_delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                identity_binding_name: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-04-01', params_added_on={'2026-04-01': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'identity_binding_name', 'accept']}, api_versions_list=['2026-04-01', '2026-05-01', '2026-06-01', '2026-07-01', '2026-08-01', '2026-09-01', '2026-10-01', '2026-10-02-preview'])
        def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                identity_binding_name: str, 
                **kwargs: Any
            ) -> IdentityBinding: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-04-01', params_added_on={'2026-04-01': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'accept']}, api_versions_list=['2026-04-01', '2026-05-01', '2026-06-01', '2026-07-01', '2026-08-01', '2026-09-01', '2026-10-01', '2026-10-02-preview'])
        def list_by_managed_cluster(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> ItemPaged[IdentityBinding]: ...


    class azure.mgmt.containerservice.operations.JWTAuthenticatorsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                jwt_authenticator_name: str, 
                parameters: JWTAuthenticator, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[JWTAuthenticator]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                jwt_authenticator_name: str, 
                parameters: JWTAuthenticator, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[JWTAuthenticator]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                jwt_authenticator_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[JWTAuthenticator]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'jwt_authenticator_name']}, api_versions_list=['2026-10-02-preview'])
        def begin_delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                jwt_authenticator_name: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'jwt_authenticator_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                jwt_authenticator_name: str, 
                **kwargs: Any
            ) -> JWTAuthenticator: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list_by_managed_cluster(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> ItemPaged[JWTAuthenticator]: ...


    class azure.mgmt.containerservice.operations.LoadBalancersOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'load_balancer_name']}, api_versions_list=['2026-10-02-preview'])
        def begin_delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                load_balancer_name: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @overload
        def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                load_balancer_name: str, 
                parameters: LoadBalancer, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LoadBalancer: ...

        @overload
        def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                load_balancer_name: str, 
                parameters: LoadBalancer, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LoadBalancer: ...

        @overload
        def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                load_balancer_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LoadBalancer: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'load_balancer_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                load_balancer_name: str, 
                **kwargs: Any
            ) -> LoadBalancer: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list_by_managed_cluster(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> ItemPaged[LoadBalancer]: ...


    class azure.mgmt.containerservice.operations.MachinesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                machine_name: str, 
                parameters: Machine, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> LROPoller[Machine]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                machine_name: str, 
                parameters: Machine, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> LROPoller[Machine]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                machine_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> LROPoller[Machine]: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                machine_name: str, 
                **kwargs: Any
            ) -> Machine: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                **kwargs: Any
            ) -> ItemPaged[Machine]: ...


    class azure.mgmt.containerservice.operations.MaintenanceConfigurationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                config_name: str, 
                parameters: MaintenanceConfiguration, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MaintenanceConfiguration: ...

        @overload
        def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                config_name: str, 
                parameters: MaintenanceConfiguration, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MaintenanceConfiguration: ...

        @overload
        def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                config_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MaintenanceConfiguration: ...

        @distributed_trace
        def delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                config_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                config_name: str, 
                **kwargs: Any
            ) -> MaintenanceConfiguration: ...

        @distributed_trace
        def list_by_managed_cluster(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> ItemPaged[MaintenanceConfiguration]: ...


    class azure.mgmt.containerservice.operations.MaintenanceWindowsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                maintenance_window_name: str, 
                resource: MaintenanceWindowResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[MaintenanceWindowResource]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                maintenance_window_name: str, 
                resource: MaintenanceWindowResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[MaintenanceWindowResource]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                maintenance_window_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[MaintenanceWindowResource]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'maintenance_window_name']}, api_versions_list=['2026-10-02-preview'])
        def begin_delete(
                self, 
                resource_group_name: str, 
                maintenance_window_name: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'maintenance_window_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def get(
                self, 
                resource_group_name: str, 
                maintenance_window_name: str, 
                **kwargs: Any
            ) -> MaintenanceWindowResource: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list(
                self, 
                resource_group_name: str, 
                **kwargs: Any
            ) -> ItemPaged[MaintenanceWindowResource]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list_by_subscription(self, **kwargs: Any) -> ItemPaged[MaintenanceWindowResource]: ...

        @overload
        def update_tags(
                self, 
                resource_group_name: str, 
                maintenance_window_name: str, 
                properties: TagsObject, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MaintenanceWindowResource: ...

        @overload
        def update_tags(
                self, 
                resource_group_name: str, 
                maintenance_window_name: str, 
                properties: TagsObject, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MaintenanceWindowResource: ...

        @overload
        def update_tags(
                self, 
                resource_group_name: str, 
                maintenance_window_name: str, 
                properties: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> MaintenanceWindowResource: ...


    class azure.mgmt.containerservice.operations.ManagedClusterSnapshotsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: ManagedClusterSnapshot, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ManagedClusterSnapshot: ...

        @overload
        def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: ManagedClusterSnapshot, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ManagedClusterSnapshot: ...

        @overload
        def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ManagedClusterSnapshot: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name']}, api_versions_list=['2026-10-02-preview'])
        def delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> ManagedClusterSnapshot: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list(self, **kwargs: Any) -> ItemPaged[ManagedClusterSnapshot]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list_by_resource_group(
                self, 
                resource_group_name: str, 
                **kwargs: Any
            ) -> ItemPaged[ManagedClusterSnapshot]: ...

        @overload
        def update_tags(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: TagsObject, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ManagedClusterSnapshot: ...

        @overload
        def update_tags(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: TagsObject, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ManagedClusterSnapshot: ...

        @overload
        def update_tags(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ManagedClusterSnapshot: ...


    class azure.mgmt.containerservice.operations.ManagedClustersOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def begin_abort_latest_operation(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: ManagedCluster, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> LROPoller[ManagedCluster]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: ManagedCluster, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> LROPoller[ManagedCluster]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> LROPoller[ManagedCluster]: ...

        @distributed_trace
        @api_version_validation(params_added_on={'2026-10-02-preview': ['ignore_pod_disruption_budget']}, api_versions_list=['2025-10-01', '2026-01-01', '2026-02-01', '2026-03-01', '2026-04-01', '2026-05-01', '2026-06-01', '2026-07-01', '2026-08-01', '2026-09-01', '2026-10-01', '2026-10-02-preview'])
        def begin_delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                *, 
                etag: Optional[str] = ..., 
                ignore_pod_disruption_budget: Optional[bool] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @overload
        def begin_rebalance_load_balancers(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: RebalanceLoadBalancersRequestBody, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @overload
        def begin_rebalance_load_balancers(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: RebalanceLoadBalancersRequestBody, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @overload
        def begin_rebalance_load_balancers(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @overload
        def begin_reset_aad_profile(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: ManagedClusterAADProfile, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @overload
        def begin_reset_aad_profile(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: ManagedClusterAADProfile, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @overload
        def begin_reset_aad_profile(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @overload
        def begin_reset_service_principal_profile(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: ManagedClusterServicePrincipalProfile, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @overload
        def begin_reset_service_principal_profile(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: ManagedClusterServicePrincipalProfile, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @overload
        def begin_reset_service_principal_profile(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @distributed_trace
        def begin_rotate_cluster_certificates(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @distributed_trace
        def begin_rotate_service_account_signing_keys(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @overload
        def begin_run_command(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                request_payload: RunCommandRequest, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[RunCommandResult]: ...

        @overload
        def begin_run_command(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                request_payload: RunCommandRequest, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[RunCommandResult]: ...

        @overload
        def begin_run_command(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                request_payload: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[RunCommandResult]: ...

        @distributed_trace
        def begin_start(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @distributed_trace
        def begin_stop(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @overload
        def begin_update_tags(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: TagsObject, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> LROPoller[ManagedCluster]: ...

        @overload
        def begin_update_tags(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: TagsObject, 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> LROPoller[ManagedCluster]: ...

        @overload
        def begin_update_tags(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                etag: Optional[str] = ..., 
                match_condition: Optional[MatchConditions] = ..., 
                **kwargs: Any
            ) -> LROPoller[ManagedCluster]: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> ManagedCluster: ...

        @distributed_trace
        def get_access_profile(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                role_name: str, 
                **kwargs: Any
            ) -> ManagedClusterAccessProfile: ...

        @distributed_trace
        def get_command_result(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                command_id: str, 
                **kwargs: Any
            ) -> Optional[RunCommandResult]: ...

        @distributed_trace
        def get_guardrails_versions(
                self, 
                location: str, 
                version: str, 
                **kwargs: Any
            ) -> GuardrailsAvailableVersion: ...

        @distributed_trace
        def get_mesh_revision_profile(
                self, 
                location: str, 
                mode: str, 
                **kwargs: Any
            ) -> MeshRevisionProfile: ...

        @distributed_trace
        def get_mesh_upgrade_profile(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                mode: str, 
                **kwargs: Any
            ) -> MeshUpgradeProfile: ...

        @distributed_trace
        def get_safeguards_versions(
                self, 
                location: str, 
                version: str, 
                **kwargs: Any
            ) -> SafeguardsAvailableVersion: ...

        @distributed_trace
        def get_upgrade_profile(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> ManagedClusterUpgradeProfile: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> ItemPaged[ManagedCluster]: ...

        @distributed_trace
        def list_by_resource_group(
                self, 
                resource_group_name: str, 
                **kwargs: Any
            ) -> ItemPaged[ManagedCluster]: ...

        @distributed_trace
        def list_cluster_admin_credentials(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                *, 
                server_fqdn: Optional[str] = ..., 
                **kwargs: Any
            ) -> CredentialResults: ...

        @distributed_trace
        def list_cluster_monitoring_user_credentials(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                *, 
                server_fqdn: Optional[str] = ..., 
                **kwargs: Any
            ) -> CredentialResults: ...

        @distributed_trace
        def list_cluster_user_credentials(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                *, 
                format: Optional[Union[str, Format]] = ..., 
                server_fqdn: Optional[str] = ..., 
                **kwargs: Any
            ) -> CredentialResults: ...

        @distributed_trace
        def list_guardrails_versions(
                self, 
                location: str, 
                **kwargs: Any
            ) -> ItemPaged[GuardrailsAvailableVersion]: ...

        @distributed_trace
        def list_kubernetes_versions(
                self, 
                location: str, 
                **kwargs: Any
            ) -> KubernetesVersionListResult: ...

        @distributed_trace
        def list_mesh_revision_profiles(
                self, 
                location: str, 
                **kwargs: Any
            ) -> ItemPaged[MeshRevisionProfile]: ...

        @distributed_trace
        def list_mesh_upgrade_profiles(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> ItemPaged[MeshUpgradeProfile]: ...

        @distributed_trace
        def list_outbound_network_dependencies_endpoints(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> ItemPaged[OutboundEnvironmentEndpoint]: ...

        @distributed_trace
        def list_safeguards_versions(
                self, 
                location: str, 
                **kwargs: Any
            ) -> ItemPaged[SafeguardsAvailableVersion]: ...


    class azure.mgmt.containerservice.operations.ManagedNamespacesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                managed_namespace_name: str, 
                parameters: ManagedNamespace, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ManagedNamespace]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                managed_namespace_name: str, 
                parameters: ManagedNamespace, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ManagedNamespace]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                managed_namespace_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ManagedNamespace]: ...

        @distributed_trace
        def begin_delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                managed_namespace_name: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                managed_namespace_name: str, 
                **kwargs: Any
            ) -> ManagedNamespace: ...

        @distributed_trace
        def list_by_managed_cluster(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> ItemPaged[ManagedNamespace]: ...

        @distributed_trace
        def list_credential(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                managed_namespace_name: str, 
                **kwargs: Any
            ) -> CredentialResults: ...

        @overload
        def update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                managed_namespace_name: str, 
                parameters: TagsObject, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ManagedNamespace: ...

        @overload
        def update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                managed_namespace_name: str, 
                parameters: TagsObject, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ManagedNamespace: ...

        @overload
        def update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                managed_namespace_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ManagedNamespace: ...


    class azure.mgmt.containerservice.operations.MeshMembershipsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                mesh_membership_name: str, 
                parameters: MeshMembership, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[MeshMembership]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                mesh_membership_name: str, 
                parameters: MeshMembership, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[MeshMembership]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                mesh_membership_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[MeshMembership]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'mesh_membership_name']}, api_versions_list=['2026-10-02-preview'])
        def begin_delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                mesh_membership_name: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'mesh_membership_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                mesh_membership_name: str, 
                **kwargs: Any
            ) -> MeshMembership: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list_by_managed_cluster(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> ItemPaged[MeshMembership]: ...


    class azure.mgmt.containerservice.operations.OperationStatusResultOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'operation_id', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                operation_id: str, 
                **kwargs: Any
            ) -> OperationStatusResult: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'agent_pool_name', 'operation_id', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def get_by_agent_pool(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                operation_id: str, 
                **kwargs: Any
            ) -> OperationStatusResult: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> ItemPaged[OperationStatusResult]: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'agent_pool_name', 'active_only', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list_by_agent_pool(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                agent_pool_name: str, 
                *, 
                active_only: Optional[bool] = ..., 
                **kwargs: Any
            ) -> ItemPaged[OperationStatusResult]: ...


    class azure.mgmt.containerservice.operations.Operations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> ItemPaged[OperationValue]: ...


    class azure.mgmt.containerservice.operations.PrivateEndpointConnectionsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def begin_delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                private_endpoint_connection_name: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                private_endpoint_connection_name: str, 
                **kwargs: Any
            ) -> PrivateEndpointConnection: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> PrivateEndpointConnectionListResult: ...

        @overload
        def update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                private_endpoint_connection_name: str, 
                parameters: PrivateEndpointConnection, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PrivateEndpointConnection: ...

        @overload
        def update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                private_endpoint_connection_name: str, 
                parameters: PrivateEndpointConnection, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PrivateEndpointConnection: ...

        @overload
        def update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                private_endpoint_connection_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PrivateEndpointConnection: ...


    class azure.mgmt.containerservice.operations.PrivateLinkResourcesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> PrivateLinkResourcesListResult: ...


    class azure.mgmt.containerservice.operations.ResolvePrivateLinkServiceIdOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def post(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: PrivateLinkResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PrivateLinkResource: ...

        @overload
        def post(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: PrivateLinkResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PrivateLinkResource: ...

        @overload
        def post(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> PrivateLinkResource: ...


    class azure.mgmt.containerservice.operations.SnapshotsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: Snapshot, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Snapshot: ...

        @overload
        def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: Snapshot, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Snapshot: ...

        @overload
        def create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Snapshot: ...

        @distributed_trace
        def delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> Snapshot: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> ItemPaged[Snapshot]: ...

        @distributed_trace
        def list_by_resource_group(
                self, 
                resource_group_name: str, 
                **kwargs: Any
            ) -> ItemPaged[Snapshot]: ...

        @overload
        def update_tags(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: TagsObject, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Snapshot: ...

        @overload
        def update_tags(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: TagsObject, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Snapshot: ...

        @overload
        def update_tags(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> Snapshot: ...


    class azure.mgmt.containerservice.operations.TrustedAccessRoleBindingsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                trusted_access_role_binding_name: str, 
                trusted_access_role_binding: TrustedAccessRoleBinding, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[TrustedAccessRoleBinding]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                trusted_access_role_binding_name: str, 
                trusted_access_role_binding: TrustedAccessRoleBinding, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[TrustedAccessRoleBinding]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                trusted_access_role_binding_name: str, 
                trusted_access_role_binding: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[TrustedAccessRoleBinding]: ...

        @distributed_trace
        def begin_delete(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                trusted_access_role_binding_name: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                trusted_access_role_binding_name: str, 
                **kwargs: Any
            ) -> TrustedAccessRoleBinding: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> ItemPaged[TrustedAccessRoleBinding]: ...


    class azure.mgmt.containerservice.operations.TrustedAccessRolesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list(
                self, 
                location: str, 
                **kwargs: Any
            ) -> ItemPaged[TrustedAccessRole]: ...


    class azure.mgmt.containerservice.operations.UpgradeInsightsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def generate(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                body: GenerateUpgradeInsightsContent, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UpgradeInsight: ...

        @overload
        def generate(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                body: GenerateUpgradeInsightsContent, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UpgradeInsight: ...

        @overload
        def generate(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UpgradeInsight: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'upgrade_insight_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def get(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                upgrade_insight_name: str, 
                **kwargs: Any
            ) -> UpgradeInsight: ...

        @distributed_trace
        @api_version_validation(method_added_on='2026-10-02-preview', params_added_on={'2026-10-02-preview': ['api_version', 'subscription_id', 'resource_group_name', 'resource_name', 'accept']}, api_versions_list=['2026-10-02-preview'])
        def list(
                self, 
                resource_group_name: str, 
                resource_name: str, 
                **kwargs: Any
            ) -> ItemPaged[UpgradeInsight]: ...


    class azure.mgmt.containerservice.operations.VmSkusOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list(
                self, 
                location: str, 
                *, 
                include_extended_locations: Optional[bool] = ..., 
                **kwargs: Any
            ) -> ItemPaged[ResourceSku]: ...


namespace azure.mgmt.containerservice.types

    class azure.mgmt.containerservice.types.AbsoluteMonthlySchedule(TypedDict, total=False):
        key "dayOfMonth": Required[int]
        key "intervalMonths": Required[int]
        dayOfMonth: int
        intervalMonths: int


    class azure.mgmt.containerservice.types.AdvancedNetworking(TypedDict, total=False):
        key "enabled": bool
        key "observability": ForwardRef('AdvancedNetworkingObservability', module='types')
        key "performance": ForwardRef('AdvancedNetworkingPerformance', module='types')
        key "security": ForwardRef('AdvancedNetworkingSecurity', module='types')
        enabled: bool
        observability: AdvancedNetworkingObservability
        performance: AdvancedNetworkingPerformance
        security: AdvancedNetworkingSecurity


    class azure.mgmt.containerservice.types.AdvancedNetworkingObservability(TypedDict, total=False):
        key "enabled": bool
        enabled: bool


    class azure.mgmt.containerservice.types.AdvancedNetworkingPerformance(TypedDict, total=False):
        key "accelerationMode": Union[str, AccelerationMode]
        accelerationMode: Union[str, AccelerationMode]


    class azure.mgmt.containerservice.types.AdvancedNetworkingSecurity(TypedDict, total=False):
        key "advancedNetworkPolicies": Union[str, AdvancedNetworkPolicies]
        key "enabled": bool
        key "transitEncryption": ForwardRef('AdvancedNetworkingSecurityTransitEncryption', module='types')
        advancedNetworkPolicies: Union[str, AdvancedNetworkPolicies]
        enabled: bool
        transitEncryption: AdvancedNetworkingSecurityTransitEncryption


    class azure.mgmt.containerservice.types.AdvancedNetworkingSecurityTransitEncryption(TypedDict, total=False):
        key "type": Union[str, TransitEncryptionType]
        type: Union[str, TransitEncryptionType]


    class azure.mgmt.containerservice.types.AgentFabricMembership(ProxyResource, total=False):
        key "id": str
        key "managedBy": Required[str]
        key "name": str
        key "properties": ForwardRef('AgentFabricMembershipProperties', module='types')
        key "sku": Required[AgentFabricMembershipSku]
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        managedBy: str
        name: str
        properties: AgentFabricMembershipProperties
        sku: AgentFabricMembershipSku
        systemData: SystemData
        type: str


    class azure.mgmt.containerservice.types.AgentFabricMembershipProperties(TypedDict, total=False):
        key "provisioningState": Union[str, AgentFabricMembershipProvisioningState]
        provisioningState: Union[str, AgentFabricMembershipProvisioningState]


    class azure.mgmt.containerservice.types.AgentFabricMembershipSku(TypedDict, total=False):
        key "name": Required[Union[str, AgentFabricMembershipSkuName]]
        name: Union[str, AgentFabricMembershipSkuName]


    class azure.mgmt.containerservice.types.AgentPool(ProxyResource, total=False):
        key "id": str
        key "name": str
        key "properties": ForwardRef('AgentPoolManagedClusterAgentPoolProfileProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        properties: AgentPoolManagedClusterAgentPoolProfileProperties
        systemData: SystemData
        type: str


    class azure.mgmt.containerservice.types.AgentPoolArtifactStreamingProfile(TypedDict, total=False):
        key "enabled": bool
        enabled: bool


    class azure.mgmt.containerservice.types.AgentPoolBlueGreenUpgradeSettings(TypedDict, total=False):
        key "batchSoakDurationInMinutes": int
        key "drainBatchSize": str
        key "drainTimeoutInMinutes": int
        key "finalSoakDurationInMinutes": int
        batchSoakDurationInMinutes: int
        drainBatchSize: str
        drainTimeoutInMinutes: int
        finalSoakDurationInMinutes: int


    class azure.mgmt.containerservice.types.AgentPoolDeleteMachinesParameter(TypedDict, total=False):
        key "machineNames": Required[list[str]]
        machineNames: list[str]


    class azure.mgmt.containerservice.types.AgentPoolFlexNodesProfile(TypedDict, total=False):
        key "disconnectTolerance": ForwardRef('DisconnectToleranceProfile', module='types')
        disconnectTolerance: DisconnectToleranceProfile


    class azure.mgmt.containerservice.types.AgentPoolGatewayProfile(TypedDict, total=False):
        key "publicIPPrefixSize": int
        publicIPPrefixSize: int


    class azure.mgmt.containerservice.types.AgentPoolGenerateUpgradeInsightsContent(TypedDict, total=False):
        key "agentPoolName": Required[str]
        key "targetKubernetesVersion": Required[str]
        key "upgradeType": Required[Literal[UpgradeType.AGENT_POOL]]
        agentPoolName: str
        targetKubernetesVersion: str
        upgradeType: Literal[UpgradeType.AGENT_POOL]


    class azure.mgmt.containerservice.types.AgentPoolManagedClusterAgentPoolProfileProperties(TypedDict, total=False):
        key "artifactStreamingProfile": ForwardRef('AgentPoolArtifactStreamingProfile', module='types')
        key "capacityReservationGroupID": str
        key "count": int
        key "creationData": ForwardRef('CreationData', module='types')
        key "currentOrchestratorVersion": str
        key "eTag": str
        key "enableAutoScaling": bool
        key "enableEncryptionAtHost": bool
        key "enableFIPS": bool
        key "enableNodePublicIP": bool
        key "enableOSDiskFullCaching": bool
        key "enableUltraSSD": bool
        key "flexNodesProfile": ForwardRef('AgentPoolFlexNodesProfile', module='types')
        key "gatewayProfile": ForwardRef('AgentPoolGatewayProfile', module='types')
        key "gpuInstanceProfile": Union[str, GPUInstanceProfile]
        key "gpuProfile": ForwardRef('GPUProfile', module='types')
        key "hostGroupID": str
        key "kubeletConfig": ForwardRef('KubeletConfig', module='types')
        key "kubeletDiskType": Union[str, KubeletDiskType]
        key "linuxOSConfig": ForwardRef('LinuxOSConfig', module='types')
        key "localDNSProfile": ForwardRef('LocalDNSProfile', module='types')
        key "maxCount": int
        key "maxPods": int
        key "messageOfTheDay": str
        key "minCount": int
        key "mode": Union[str, AgentPoolMode]
        key "networkProfile": ForwardRef('AgentPoolNetworkProfile', module='types')
        key "nodeImageVersion": str
        key "nodePublicIPPrefixID": str
        key "orchestratorVersion": str
        key "osDiskSizeGB": int
        key "osDiskType": Union[str, OSDiskType]
        key "osSKU": Union[str, OSSKU]
        key "osType": Union[str, OSType]
        key "podIPAllocationMode": Union[str, PodIPAllocationMode]
        key "podSubnetID": str
        key "powerState": ForwardRef('PowerState', module='types')
        key "preparedImageSpecificationProfile": ForwardRef('PreparedImageSpecificationProfile', module='types')
        key "provisioningState": str
        key "proximityPlacementGroupID": str
        key "scaleDownMode": Union[str, ScaleDownMode]
        key "scaleSetEvictionPolicy": Union[str, ScaleSetEvictionPolicy]
        key "scaleSetPriority": Union[str, ScaleSetPriority]
        key "securityProfile": ForwardRef('AgentPoolSecurityProfile', module='types')
        key "spotMaxPrice": float
        key "status": ForwardRef('AgentPoolStatus', module='types')
        key "type": Union[str, AgentPoolType]
        key "upgradeSettings": ForwardRef('AgentPoolUpgradeSettings', module='types')
        key "upgradeSettingsBlueGreen": ForwardRef('AgentPoolBlueGreenUpgradeSettings', module='types')
        key "upgradeStrategy": Union[str, UpgradeStrategy]
        key "virtualMachinesProfile": ForwardRef('VirtualMachinesProfile', module='types')
        key "vmSize": str
        key "vnetSubnetID": str
        key "windowsProfile": ForwardRef('AgentPoolWindowsProfile', module='types')
        key "workloadRuntime": Union[str, WorkloadRuntime]
        artifactStreamingProfile: AgentPoolArtifactStreamingProfile
        availabilityZones: list[str]
        capacityReservationGroupID: str
        count: int
        creationData: CreationData
        currentOrchestratorVersion: str
        eTag: str
        enableAutoScaling: bool
        enableEncryptionAtHost: bool
        enableFIPS: bool
        enableNodePublicIP: bool
        enableOSDiskFullCaching: bool
        enableUltraSSD: bool
        flexNodesProfile: AgentPoolFlexNodesProfile
        gatewayProfile: AgentPoolGatewayProfile
        gpuInstanceProfile: Union[str, GPUInstanceProfile]
        gpuProfile: GPUProfile
        hostGroupID: str
        kubeletConfig: KubeletConfig
        kubeletDiskType: Union[str, KubeletDiskType]
        linuxOSConfig: LinuxOSConfig
        localDNSProfile: LocalDNSProfile
        maxCount: int
        maxPods: int
        messageOfTheDay: str
        minCount: int
        mode: Union[str, AgentPoolMode]
        networkProfile: AgentPoolNetworkProfile
        nodeImageVersion: str
        nodeInitializationTaints: list[str]
        nodeLabels: dict[str, str]
        nodePublicIPPrefixID: str
        nodeTaints: list[str]
        orchestratorVersion: str
        osDiskSizeGB: int
        osDiskType: Union[str, OSDiskType]
        osSKU: Union[str, OSSKU]
        osType: Union[str, OSType]
        podIPAllocationMode: Union[str, PodIPAllocationMode]
        podSubnetID: str
        powerState: PowerState
        preparedImageSpecificationProfile: PreparedImageSpecificationProfile
        provisioningState: str
        proximityPlacementGroupID: str
        scaleDownMode: Union[str, ScaleDownMode]
        scaleSetEvictionPolicy: Union[str, ScaleSetEvictionPolicy]
        scaleSetPriority: Union[str, ScaleSetPriority]
        securityProfile: AgentPoolSecurityProfile
        spotMaxPrice: float
        status: AgentPoolStatus
        tags: dict[str, str]
        type: Union[str, AgentPoolType]
        upgradeSettings: AgentPoolUpgradeSettings
        upgradeSettingsBlueGreen: AgentPoolBlueGreenUpgradeSettings
        upgradeStrategy: Union[str, UpgradeStrategy]
        virtualMachineNodesStatus: list[VirtualMachineNodes]
        virtualMachinesProfile: VirtualMachinesProfile
        vmSize: str
        vnetSubnetID: str
        windowsProfile: AgentPoolWindowsProfile
        workloadRuntime: Union[str, WorkloadRuntime]


    class azure.mgmt.containerservice.types.AgentPoolNICPublicIPAddressConfiguration(TypedDict, total=False):
        key "publicIPAddressVersion": Required[Union[str, AgentPoolNICPublicIPAddressVersion]]
        key "publicIPPrefixID": str
        ipTags: list[IPTag]
        publicIPAddressVersion: Union[str, AgentPoolNICPublicIPAddressVersion]
        publicIPPrefixID: str


    class azure.mgmt.containerservice.types.AgentPoolNetworkInterface(TypedDict, total=False):
        key "enableAcceleratedNetworking": bool
        key "type": Union[str, AgentPoolNetworkInterfaceType]
        key "vnetSubnetId": str
        enableAcceleratedNetworking: bool
        publicIPAddressConfigurations: list[AgentPoolNICPublicIPAddressConfiguration]
        type: Union[str, AgentPoolNetworkInterfaceType]
        vnetSubnetId: str


    class azure.mgmt.containerservice.types.AgentPoolNetworkProfile(TypedDict, total=False):
        key "dranet": ForwardRef('DRANETProfile', module='types')
        allowedHostPorts: list[PortRange]
        applicationSecurityGroups: list[str]
        dranet: DRANETProfile
        nodePublicIPPrefixIDs: list[str]
        nodePublicIPTags: list[IPTag]
        secondaryNetworkInterfaces: list[AgentPoolNetworkInterface]


    class azure.mgmt.containerservice.types.AgentPoolSecurityProfile(TypedDict, total=False):
        key "enableSecureBoot": bool
        key "enableVTPM": bool
        key "sshAccess": Union[str, AgentPoolSSHAccess]
        enableSecureBoot: bool
        enableVTPM: bool
        sshAccess: Union[str, AgentPoolSSHAccess]


    class azure.mgmt.containerservice.types.AgentPoolStatus(TypedDict, total=False):
        key "provisioningError": ForwardRef('ErrorDetail', module='types')
        provisioningError: ErrorDetail


    class azure.mgmt.containerservice.types.AgentPoolUpdate(TypedDict, total=False):
        key "properties": ForwardRef('AgentPoolUpdateProperties', module='types')
        properties: AgentPoolUpdateProperties


    class azure.mgmt.containerservice.types.AgentPoolUpdateManualScaleProfile(TypedDict, total=False):
        key "count": int
        key "size": str
        count: int
        size: str


    class azure.mgmt.containerservice.types.AgentPoolUpdateProperties(TypedDict, total=False):
        key "count": int
        key "virtualMachinesProfile": ForwardRef('AgentPoolUpdateVirtualMachinesProfile', module='types')
        count: int
        virtualMachinesProfile: AgentPoolUpdateVirtualMachinesProfile


    class azure.mgmt.containerservice.types.AgentPoolUpdateScaleProfile(TypedDict, total=False):
        manual: list[AgentPoolUpdateManualScaleProfile]


    class azure.mgmt.containerservice.types.AgentPoolUpdateVirtualMachinesProfile(TypedDict, total=False):
        key "scale": ForwardRef('AgentPoolUpdateScaleProfile', module='types')
        scale: AgentPoolUpdateScaleProfile


    class azure.mgmt.containerservice.types.AgentPoolUpgradeSettings(TypedDict, total=False):
        key "drainTimeoutInMinutes": int
        key "maxBlockedNodes": str
        key "maxSurge": str
        key "maxUnavailable": str
        key "nodeSoakDurationInMinutes": int
        key "undrainableNodeBehavior": Union[str, UndrainableNodeBehavior]
        key "upgradeGateSettings": ForwardRef('UpgradeGateSettings', module='types')
        drainTimeoutInMinutes: int
        maxBlockedNodes: str
        maxSurge: str
        maxUnavailable: str
        nodeSoakDurationInMinutes: int
        undrainableNodeBehavior: Union[str, UndrainableNodeBehavior]
        upgradeGateSettings: UpgradeGateSettings


    class azure.mgmt.containerservice.types.AgentPoolWindowsProfile(TypedDict, total=False):
        key "disableOutboundNat": bool
        disableOutboundNat: bool


    class azure.mgmt.containerservice.types.AlertConfiguration(ProxyResource, total=False):
        key "id": str
        key "name": str
        key "properties": ForwardRef('AlertConfigurationProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        properties: AlertConfigurationProperties
        systemData: SystemData
        type: str


    class azure.mgmt.containerservice.types.AlertConfigurationProperties(TypedDict, total=False):
        key "mode": Required[Union[str, AlertConfigurationMode]]
        key "notification": Required[AlertNotification]
        key "provisioningState": Union[str, AlertConfigurationProvisioningState]
        mode: Union[str, AlertConfigurationMode]
        notification: AlertNotification
        provisioningState: Union[str, AlertConfigurationProvisioningState]


    class azure.mgmt.containerservice.types.AlertNotification(TypedDict, total=False):
        key "actionGroupId": Required[str]
        actionGroupId: str


    class azure.mgmt.containerservice.types.AllowedSubject(TypedDict, total=False):
        key "namespaceSelector": Required[LabelSelector]
        key "serviceAccountSelector": ForwardRef('LabelSelector', module='types')
        namespaceSelector: LabelSelector
        serviceAccountSelector: LabelSelector


    class azure.mgmt.containerservice.types.AutoScaleProfile(TypedDict, total=False):
        key "maxCount": int
        key "minCount": int
        key "size": str
        maxCount: int
        minCount: int
        size: str


    class azure.mgmt.containerservice.types.AzureKeyVaultKms(TypedDict, total=False):
        key "enabled": bool
        key "keyId": str
        key "keyVaultNetworkAccess": Union[str, KeyVaultNetworkAccessTypes]
        key "keyVaultResourceId": str
        enabled: bool
        keyId: str
        keyVaultNetworkAccess: Union[str, KeyVaultNetworkAccessTypes]
        keyVaultResourceId: str


    class azure.mgmt.containerservice.types.BastionProfile(TypedDict, total=False):
        key "bastionId": str
        key "enabled": bool
        key "publicIpAddressId": str
        key "scaleUnits": int
        key "sku": Union[str, BastionSku]
        bastionId: str
        enabled: bool
        publicIpAddressId: str
        scaleUnits: int
        sku: Union[str, BastionSku]


    class azure.mgmt.containerservice.types.CapacityReservation(TypedDict, total=False):
        key "capacityReservationGroup": ForwardRef('CapacityReservationGroup', module='types')
        capacityReservationGroup: CapacityReservationGroup


    class azure.mgmt.containerservice.types.CapacityReservationGroup(TypedDict, total=False):
        key "id": str
        id: str


    class azure.mgmt.containerservice.types.CloudShellNetworkProfile(TypedDict, total=False):
        key "relayNamespaceId": str
        key "subnetId": str
        relayNamespaceId: str
        subnetId: str


    class azure.mgmt.containerservice.types.CloudShellProfile(TypedDict, total=False):
        key "mode": Union[str, CloudShellProfileMode]
        key "network": ForwardRef('CloudShellNetworkProfile', module='types')
        key "storage": ForwardRef('CloudShellStorageProfile', module='types')
        mode: Union[str, CloudShellProfileMode]
        network: CloudShellNetworkProfile
        storage: CloudShellStorageProfile


    class azure.mgmt.containerservice.types.CloudShellStorageProfile(TypedDict, total=False):
        key "fileShareName": str
        key "mode": Union[str, CloudShellStorageProfileMode]
        key "storageAccountId": str
        fileShareName: str
        mode: Union[str, CloudShellStorageProfileMode]
        storageAccountId: str


    class azure.mgmt.containerservice.types.ClusterAPIConnectivityProfile(TypedDict, total=False):
        key "bastion": ForwardRef('BastionProfile', module='types')
        key "cloudShell": ForwardRef('CloudShellProfile', module='types')
        bastion: BastionProfile
        cloudShell: CloudShellProfile


    class azure.mgmt.containerservice.types.ClusterUpgradeSettings(TypedDict, total=False):
        key "overrideSettings": ForwardRef('UpgradeOverrideSettings', module='types')
        key "upgradeGateSettings": ForwardRef('UpgradeGateSettings', module='types')
        overrideSettings: UpgradeOverrideSettings
        upgradeGateSettings: UpgradeGateSettings


    class azure.mgmt.containerservice.types.ContainerServiceLinuxProfile(TypedDict, total=False):
        key "adminUsername": Required[str]
        key "ssh": Required[ContainerServiceSshConfiguration]
        adminUsername: str
        ssh: ContainerServiceSshConfiguration


    class azure.mgmt.containerservice.types.ContainerServiceNetworkProfile(TypedDict, total=False):
        key "advancedNetworking": ForwardRef('AdvancedNetworking', module='types')
        key "clusterAPIConnectivityProfile": ForwardRef('ClusterAPIConnectivityProfile', module='types')
        key "dnsServiceIP": str
        key "kubeProxyConfig": ForwardRef('ContainerServiceNetworkProfileKubeProxyConfig', module='types')
        key "loadBalancerProfile": ForwardRef('ManagedClusterLoadBalancerProfile', module='types')
        key "loadBalancerSku": Union[str, LoadBalancerSku]
        key "natGatewayId": str
        key "natGatewayProfile": ForwardRef('ManagedClusterNATGatewayProfile', module='types')
        key "networkDataplane": Union[str, NetworkDataplane]
        key "networkMode": Union[str, NetworkMode]
        key "networkPlugin": Union[str, NetworkPlugin]
        key "networkPluginMode": Union[str, NetworkPluginMode]
        key "networkPolicy": Union[str, NetworkPolicy]
        key "outboundType": Union[str, OutboundType]
        key "podCidr": str
        key "podLinkLocalAccess": Union[str, PodLinkLocalAccess]
        key "serviceCidr": str
        key "staticEgressGatewayProfile": ForwardRef('ManagedClusterStaticEgressGatewayProfile', module='types')
        advancedNetworking: AdvancedNetworking
        clusterAPIConnectivityProfile: ClusterAPIConnectivityProfile
        dnsServiceIP: str
        ipFamilies: list[Union[str, IPFamily]]
        kubeProxyConfig: ContainerServiceNetworkProfileKubeProxyConfig
        loadBalancerProfile: ManagedClusterLoadBalancerProfile
        loadBalancerSku: Union[str, LoadBalancerSku]
        natGatewayId: str
        natGatewayProfile: ManagedClusterNATGatewayProfile
        networkDataplane: Union[str, NetworkDataplane]
        networkMode: Union[str, NetworkMode]
        networkPlugin: Union[str, NetworkPlugin]
        networkPluginMode: Union[str, NetworkPluginMode]
        networkPolicy: Union[str, NetworkPolicy]
        outboundType: Union[str, OutboundType]
        podCidr: str
        podCidrs: list[str]
        podLinkLocalAccess: Union[str, PodLinkLocalAccess]
        serviceCidr: str
        serviceCidrs: list[str]
        staticEgressGatewayProfile: ManagedClusterStaticEgressGatewayProfile


    class azure.mgmt.containerservice.types.ContainerServiceNetworkProfileKubeProxyConfig(TypedDict, total=False):
        key "enabled": bool
        key "ipvsConfig": ForwardRef('ContainerServiceNetworkProfileKubeProxyConfigIpvsConfig', module='types')
        key "mode": Union[str, Mode]
        enabled: bool
        ipvsConfig: ContainerServiceNetworkProfileKubeProxyConfigIpvsConfig
        mode: Union[str, Mode]


    class azure.mgmt.containerservice.types.ContainerServiceNetworkProfileKubeProxyConfigIpvsConfig(TypedDict, total=False):
        key "scheduler": Union[str, IpvsScheduler]
        key "tcpFinTimeoutSeconds": int
        key "tcpTimeoutSeconds": int
        key "udpTimeoutSeconds": int
        scheduler: Union[str, IpvsScheduler]
        tcpFinTimeoutSeconds: int
        tcpTimeoutSeconds: int
        udpTimeoutSeconds: int


    class azure.mgmt.containerservice.types.ContainerServiceSshConfiguration(TypedDict, total=False):
        key "publicKeys": Required[list[ContainerServiceSshPublicKey]]
        publicKeys: list[ContainerServiceSshPublicKey]


    class azure.mgmt.containerservice.types.ContainerServiceSshPublicKey(TypedDict, total=False):
        key "keyData": Required[str]
        keyData: str


    class azure.mgmt.containerservice.types.ControlPlaneAndAgentPoolsGenerateUpgradeInsightsContent(TypedDict, total=False):
        key "targetKubernetesVersion": Required[str]
        key "upgradeType": Required[Literal[UpgradeType.CONTROL_PLANE_AND_AGENT_POOLS]]
        targetKubernetesVersion: str
        upgradeType: Literal[UpgradeType.CONTROL_PLANE_AND_AGENT_POOLS]


    class azure.mgmt.containerservice.types.ControlPlaneGenerateUpgradeInsightsContent(TypedDict, total=False):
        key "targetKubernetesVersion": Required[str]
        key "upgradeType": Required[Literal[UpgradeType.CONTROL_PLANE]]
        targetKubernetesVersion: str
        upgradeType: Literal[UpgradeType.CONTROL_PLANE]


    class azure.mgmt.containerservice.types.CreationData(TypedDict, total=False):
        key "sourceResourceId": str
        sourceResourceId: str


    class azure.mgmt.containerservice.types.DRANETProfile(TypedDict, total=False):
        key "mode": Union[str, DRANETMode]
        mode: Union[str, DRANETMode]


    class azure.mgmt.containerservice.types.DailySchedule(TypedDict, total=False):
        key "intervalDays": Required[int]
        intervalDays: int


    class azure.mgmt.containerservice.types.DateSpan(TypedDict, total=False):
        key "end": Required[str]
        key "start": Required[str]
        end: str
        start: str


    class azure.mgmt.containerservice.types.DelegatedResource(TypedDict, total=False):
        key "location": str
        key "referralResource": str
        key "resourceId": str
        key "tenantId": str
        location: str
        referralResource: str
        resourceId: str
        tenantId: str


    class azure.mgmt.containerservice.types.DisconnectToleranceProfile(TypedDict, total=False):
        key "enabled": bool
        enabled: bool


    class azure.mgmt.containerservice.types.ErrorAdditionalInfo(TypedDict, total=False):
        key "info": Any
        key "type": str
        info: Any
        type: str


    class azure.mgmt.containerservice.types.ErrorDetail(TypedDict, total=False):
        key "code": str
        key "message": str
        key "target": str
        additionalInfo: list[ErrorAdditionalInfo]
        code: str
        details: list[ErrorDetail]
        message: str
        target: str


    class azure.mgmt.containerservice.types.ExtendedLocation(TypedDict, total=False):
        key "name": str
        key "type": Union[str, ExtendedLocationTypes]
        name: str
        type: Union[str, ExtendedLocationTypes]


    class azure.mgmt.containerservice.types.GPUProfile(TypedDict, total=False):
        key "driver": Union[str, GPUDriver]
        key "driverType": Union[str, DriverType]
        key "nvidia": ForwardRef('NvidiaGPUProfile', module='types')
        driver: Union[str, GPUDriver]
        driverType: Union[str, DriverType]
        nvidia: NvidiaGPUProfile


    class azure.mgmt.containerservice.types.HardEvictionThreshold(TypedDict, total=False):
        key "memoryAvailable": str
        key "nodeFsAvailable": str
        key "nodeFsInodesFree": str
        memoryAvailable: str
        nodeFsAvailable: str
        nodeFsInodesFree: str


    class azure.mgmt.containerservice.types.IPTag(TypedDict, total=False):
        key "ipTagType": str
        key "tag": str
        ipTagType: str
        tag: str


    class azure.mgmt.containerservice.types.IdentityBinding(ProxyResource, total=False):
        key "eTag": str
        key "id": str
        key "managedBy": str
        key "name": str
        key "properties": ForwardRef('IdentityBindingProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        eTag: str
        id: str
        managedBy: str
        name: str
        properties: IdentityBindingProperties
        systemData: SystemData
        type: str


    class azure.mgmt.containerservice.types.IdentityBindingManagedIdentityProfile(TypedDict, total=False):
        key "clientId": str
        key "objectId": str
        key "resourceId": Required[str]
        key "tenantId": str
        clientId: str
        objectId: str
        resourceId: str
        tenantId: str


    class azure.mgmt.containerservice.types.IdentityBindingOidcIssuerProfile(TypedDict, total=False):
        key "oidcIssuerUrl": str
        oidcIssuerUrl: str


    class azure.mgmt.containerservice.types.IdentityBindingProperties(TypedDict, total=False):
        key "managedIdentity": Required[IdentityBindingManagedIdentityProfile]
        key "oidcIssuer": ForwardRef('IdentityBindingOidcIssuerProfile', module='types')
        key "provisioningState": Union[str, IdentityBindingProvisioningState]
        allowedSubjects: list[AllowedSubject]
        managedIdentity: IdentityBindingManagedIdentityProfile
        oidcIssuer: IdentityBindingOidcIssuerProfile
        provisioningState: Union[str, IdentityBindingProvisioningState]


    class azure.mgmt.containerservice.types.IstioCertificateAuthority(TypedDict, total=False):
        key "plugin": ForwardRef('IstioPluginCertificateAuthority', module='types')
        plugin: IstioPluginCertificateAuthority


    class azure.mgmt.containerservice.types.IstioComponents(TypedDict, total=False):
        key "proxyRedirectionMechanism": Union[str, ProxyRedirectionMechanism]
        egressGateways: list[IstioEgressGateway]
        ingressGateways: list[IstioIngressGateway]
        proxyRedirectionMechanism: Union[str, ProxyRedirectionMechanism]


    class azure.mgmt.containerservice.types.IstioEgressGateway(TypedDict, total=False):
        key "enabled": Required[bool]
        key "gatewayConfigurationName": str
        key "name": Required[str]
        key "namespace": str
        enabled: bool
        gatewayConfigurationName: str
        name: str
        namespace: str


    class azure.mgmt.containerservice.types.IstioIngressGateway(TypedDict, total=False):
        key "enabled": Required[bool]
        key "mode": Required[Union[str, IstioIngressGatewayMode]]
        enabled: bool
        mode: Union[str, IstioIngressGatewayMode]


    class azure.mgmt.containerservice.types.IstioPluginCertificateAuthority(TypedDict, total=False):
        key "certChainObjectName": str
        key "certObjectName": str
        key "keyObjectName": str
        key "keyVaultId": str
        key "rootCertObjectName": str
        certChainObjectName: str
        certObjectName: str
        keyObjectName: str
        keyVaultId: str
        rootCertObjectName: str


    class azure.mgmt.containerservice.types.IstioServiceMesh(TypedDict, total=False):
        key "certificateAuthority": ForwardRef('IstioCertificateAuthority', module='types')
        key "components": ForwardRef('IstioComponents', module='types')
        certificateAuthority: IstioCertificateAuthority
        components: IstioComponents
        revisions: list[str]


    class azure.mgmt.containerservice.types.JWTAuthenticator(ProxyResource, total=False):
        key "id": str
        key "name": str
        key "properties": Required[JWTAuthenticatorProperties]
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        properties: JWTAuthenticatorProperties
        systemData: SystemData
        type: str


    class azure.mgmt.containerservice.types.JWTAuthenticatorClaimMappingExpression(TypedDict, total=False):
        key "expression": Required[str]
        expression: str


    class azure.mgmt.containerservice.types.JWTAuthenticatorClaimMappings(TypedDict, total=False):
        key "groups": ForwardRef('JWTAuthenticatorClaimMappingExpression', module='types')
        key "uid": ForwardRef('JWTAuthenticatorClaimMappingExpression', module='types')
        key "username": Required[JWTAuthenticatorClaimMappingExpression]
        extra: list[JWTAuthenticatorExtraClaimMappingExpression]
        groups: JWTAuthenticatorClaimMappingExpression
        uid: JWTAuthenticatorClaimMappingExpression
        username: JWTAuthenticatorClaimMappingExpression


    class azure.mgmt.containerservice.types.JWTAuthenticatorExtraClaimMappingExpression(TypedDict, total=False):
        key "key": Required[str]
        key "valueExpression": Required[str]
        key: str
        valueExpression: str


    class azure.mgmt.containerservice.types.JWTAuthenticatorIssuer(TypedDict, total=False):
        key "audiences": Required[list[str]]
        key "url": Required[str]
        audiences: list[str]
        url: str


    class azure.mgmt.containerservice.types.JWTAuthenticatorProperties(TypedDict, total=False):
        key "certificateAuthorityBundle": str
        key "claimMappings": Required[JWTAuthenticatorClaimMappings]
        key "issuer": Required[JWTAuthenticatorIssuer]
        key "provisioningState": Union[str, JWTAuthenticatorProvisioningState]
        certificateAuthorityBundle: str
        claimMappings: JWTAuthenticatorClaimMappings
        claimValidationRules: list[JWTAuthenticatorValidationRule]
        issuer: JWTAuthenticatorIssuer
        provisioningState: Union[str, JWTAuthenticatorProvisioningState]
        userValidationRules: list[JWTAuthenticatorValidationRule]


    class azure.mgmt.containerservice.types.JWTAuthenticatorValidationRule(TypedDict, total=False):
        key "expression": Required[str]
        key "message": str
        expression: str
        message: str


    class azure.mgmt.containerservice.types.KubeReserved(TypedDict, total=False):
        key "cpuMillicores": int
        key "memoryMB": int
        cpuMillicores: int
        memoryMB: int


    class azure.mgmt.containerservice.types.KubeletConfig(TypedDict, total=False):
        key "containerLogMaxFiles": int
        key "containerLogMaxSizeMB": int
        key "cpuCfsQuota": bool
        key "cpuCfsQuotaPeriod": str
        key "cpuManagerPolicy": str
        key "evictionMaxPodGracePeriodInSeconds": int
        key "failSwapOn": bool
        key "hardEvictionThreshold": ForwardRef('HardEvictionThreshold', module='types')
        key "imageGcHighThreshold": int
        key "imageGcLowThreshold": int
        key "kubeReserved": ForwardRef('KubeReserved', module='types')
        key "podMaxPids": int
        key "seccompDefault": Union[str, SeccompDefault]
        key "softEvictionGracePeriod": ForwardRef('SoftEvictionGracePeriod', module='types')
        key "softEvictionThreshold": ForwardRef('SoftEvictionThreshold', module='types')
        key "topologyManagerPolicy": str
        allowedUnsafeSysctls: list[str]
        containerLogMaxFiles: int
        containerLogMaxSizeMB: int
        cpuCfsQuota: bool
        cpuCfsQuotaPeriod: str
        cpuManagerPolicy: str
        evictionMaxPodGracePeriodInSeconds: int
        failSwapOn: bool
        hardEvictionThreshold: HardEvictionThreshold
        imageGcHighThreshold: int
        imageGcLowThreshold: int
        kubeReserved: KubeReserved
        podMaxPids: int
        seccompDefault: Union[str, SeccompDefault]
        softEvictionGracePeriod: SoftEvictionGracePeriod
        softEvictionThreshold: SoftEvictionThreshold
        topologyManagerPolicy: str


    class azure.mgmt.containerservice.types.KubernetesResourceObjectEncryptionProfile(TypedDict, total=False):
        key "infrastructureEncryption": Union[str, InfrastructureEncryption]
        infrastructureEncryption: Union[str, InfrastructureEncryption]


    class azure.mgmt.containerservice.types.LabelSelector(TypedDict, total=False):
        matchExpressions: list[LabelSelectorRequirement]
        matchLabels: list[str]


    class azure.mgmt.containerservice.types.LabelSelectorRequirement(TypedDict, total=False):
        key "key": str
        key "operator": Union[str, Operator]
        key: str
        operator: Union[str, Operator]
        values: list[str]


    class azure.mgmt.containerservice.types.LinuxOSConfig(TypedDict, total=False):
        key "swapFileSizeMB": int
        key "sysctls": ForwardRef('SysctlConfig', module='types')
        key "transparentHugePageDefrag": str
        key "transparentHugePageEnabled": str
        swapFileSizeMB: int
        sysctls: SysctlConfig
        transparentHugePageDefrag: str
        transparentHugePageEnabled: str


    class azure.mgmt.containerservice.types.LoadBalancer(ProxyResource, total=False):
        key "id": str
        key "name": str
        key "properties": ForwardRef('LoadBalancerProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        properties: LoadBalancerProperties
        systemData: SystemData
        type: str


    class azure.mgmt.containerservice.types.LoadBalancerProperties(TypedDict, total=False):
        key "allowServicePlacement": bool
        key "nodeSelector": ForwardRef('LabelSelector', module='types')
        key "primaryAgentPoolName": Required[str]
        key "provisioningState": str
        key "serviceLabelSelector": ForwardRef('LabelSelector', module='types')
        key "serviceNamespaceSelector": ForwardRef('LabelSelector', module='types')
        allowServicePlacement: bool
        nodeSelector: LabelSelector
        primaryAgentPoolName: str
        provisioningState: str
        serviceLabelSelector: LabelSelector
        serviceNamespaceSelector: LabelSelector


    class azure.mgmt.containerservice.types.LocalDNSOverride(TypedDict, total=False):
        key "cacheDurationInSeconds": int
        key "forwardDestination": Union[str, LocalDNSForwardDestination]
        key "forwardPolicy": Union[str, LocalDNSForwardPolicy]
        key "maxConcurrent": int
        key "protocol": Union[str, LocalDNSProtocol]
        key "queryLogging": Union[str, LocalDNSQueryLogging]
        key "serveStale": Union[str, LocalDNSServeStale]
        key "serveStaleDurationInSeconds": int
        cacheDurationInSeconds: int
        forwardDestination: Union[str, LocalDNSForwardDestination]
        forwardPolicy: Union[str, LocalDNSForwardPolicy]
        maxConcurrent: int
        protocol: Union[str, LocalDNSProtocol]
        queryLogging: Union[str, LocalDNSQueryLogging]
        serveStale: Union[str, LocalDNSServeStale]
        serveStaleDurationInSeconds: int


    class azure.mgmt.containerservice.types.LocalDNSProfile(TypedDict, total=False):
        key "mode": Union[str, LocalDNSMode]
        key "state": Union[str, LocalDNSState]
        kubeDNSOverrides: dict[str, LocalDNSOverride]
        mode: Union[str, LocalDNSMode]
        state: Union[str, LocalDNSState]
        vnetDNSOverrides: dict[str, LocalDNSOverride]


    class azure.mgmt.containerservice.types.Machine(ProxyResource, total=False):
        key "id": str
        key "name": str
        key "properties": ForwardRef('MachineProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        properties: MachineProperties
        systemData: SystemData
        type: str
        zones: list[str]


    class azure.mgmt.containerservice.types.MachineBillingProfile(TypedDict, total=False):
        key "spotMaxPrice": float
        spotMaxPrice: float


    class azure.mgmt.containerservice.types.MachineFlexNodesProfile(TypedDict, total=False):
        key "disconnectTolerance": ForwardRef('DisconnectToleranceProfile', module='types')
        disconnectTolerance: DisconnectToleranceProfile


    class azure.mgmt.containerservice.types.MachineHardwareProfile(TypedDict, total=False):
        key "gpuInstanceProfile": Union[str, GPUInstanceProfile]
        key "gpuProfile": ForwardRef('GPUProfile', module='types')
        key "ultraSsdEnabled": bool
        key "vmSize": str
        gpuInstanceProfile: Union[str, GPUInstanceProfile]
        gpuProfile: GPUProfile
        ultraSsdEnabled: bool
        vmSize: str


    class azure.mgmt.containerservice.types.MachineIpAddress(TypedDict, total=False):
        key "family": Union[str, IPFamily]
        key "ip": str
        family: Union[str, IPFamily]
        ip: str


    class azure.mgmt.containerservice.types.MachineKubernetesProfile(TypedDict, total=False):
        key "artifactStreamingProfile": ForwardRef('AgentPoolArtifactStreamingProfile', module='types')
        key "currentOrchestratorVersion": str
        key "kubeletConfig": ForwardRef('KubeletConfig', module='types')
        key "kubeletDiskType": Union[str, KubeletDiskType]
        key "maxPods": int
        key "nodeName": str
        key "orchestratorVersion": str
        key "workloadRuntime": Union[str, WorkloadRuntime]
        artifactStreamingProfile: AgentPoolArtifactStreamingProfile
        currentOrchestratorVersion: str
        kubeletConfig: KubeletConfig
        kubeletDiskType: Union[str, KubeletDiskType]
        maxPods: int
        nodeInitializationTaints: list[str]
        nodeLabels: dict[str, str]
        nodeName: str
        nodeTaints: list[str]
        orchestratorVersion: str
        workloadRuntime: Union[str, WorkloadRuntime]


    class azure.mgmt.containerservice.types.MachineNetworkProperties(TypedDict, total=False):
        key "enableNodePublicIP": bool
        key "nodePublicIPPrefixID": str
        key "podIPAllocationMode": Union[str, PodIPAllocationMode]
        key "podSubnetID": str
        key "vnetSubnetID": str
        enableNodePublicIP: bool
        ipAddresses: list[MachineIpAddress]
        nodePublicIPPrefixID: str
        nodePublicIPTags: list[IPTag]
        podIPAllocationMode: Union[str, PodIPAllocationMode]
        podSubnetID: str
        vnetSubnetID: str


    class azure.mgmt.containerservice.types.MachineOSProfile(TypedDict, total=False):
        key "enableFIPS": bool
        key "linuxProfile": ForwardRef('MachineOSProfileLinuxProfile', module='types')
        key "osDiskSizeGB": int
        key "osDiskType": Union[str, OSDiskType]
        key "osSKU": Union[str, OSSKU]
        key "osType": Union[str, OSType]
        key "windowsProfile": ForwardRef('AgentPoolWindowsProfile', module='types')
        enableFIPS: bool
        linuxProfile: MachineOSProfileLinuxProfile
        osDiskSizeGB: int
        osDiskType: Union[str, OSDiskType]
        osSKU: Union[str, OSSKU]
        osType: Union[str, OSType]
        windowsProfile: AgentPoolWindowsProfile


    class azure.mgmt.containerservice.types.MachineOSProfileLinuxProfile(TypedDict, total=False):
        key "linuxOSConfig": ForwardRef('LinuxOSConfig', module='types')
        key "messageOfTheDay": str
        linuxOSConfig: LinuxOSConfig
        messageOfTheDay: str


    class azure.mgmt.containerservice.types.MachineProperties(TypedDict, total=False):
        key "billing": ForwardRef('MachineBillingProfile', module='types')
        key "capacityReservation": ForwardRef('CapacityReservation', module='types')
        key "eTag": str
        key "evictionPolicy": Union[str, ScaleSetEvictionPolicy]
        key "flexNodesProfile": ForwardRef('MachineFlexNodesProfile', module='types')
        key "hardware": ForwardRef('MachineHardwareProfile', module='types')
        key "kubernetes": ForwardRef('MachineKubernetesProfile', module='types')
        key "localDNSProfile": ForwardRef('LocalDNSProfile', module='types')
        key "mode": Union[str, AgentPoolMode]
        key "network": ForwardRef('MachineNetworkProperties', module='types')
        key "nodeImageVersion": str
        key "operatingSystem": ForwardRef('MachineOSProfile', module='types')
        key "priority": Union[str, ScaleSetPriority]
        key "provisioningState": str
        key "resourceId": str
        key "security": ForwardRef('MachineSecurityProfile', module='types')
        key "status": ForwardRef('MachineStatus', module='types')
        billing: MachineBillingProfile
        capacityReservation: CapacityReservation
        eTag: str
        evictionPolicy: Union[str, ScaleSetEvictionPolicy]
        flexNodesProfile: MachineFlexNodesProfile
        hardware: MachineHardwareProfile
        kubernetes: MachineKubernetesProfile
        localDNSProfile: LocalDNSProfile
        mode: Union[str, AgentPoolMode]
        network: MachineNetworkProperties
        nodeImageVersion: str
        operatingSystem: MachineOSProfile
        priority: Union[str, ScaleSetPriority]
        provisioningState: str
        resourceId: str
        security: MachineSecurityProfile
        status: MachineStatus
        tags: dict[str, str]


    class azure.mgmt.containerservice.types.MachineSecurityProfile(TypedDict, total=False):
        key "enableEncryptionAtHost": bool
        key "enableSecureBoot": bool
        key "enableVTPM": bool
        key "sshAccess": Union[str, AgentPoolSSHAccess]
        enableEncryptionAtHost: bool
        enableSecureBoot: bool
        enableVTPM: bool
        sshAccess: Union[str, AgentPoolSSHAccess]


    class azure.mgmt.containerservice.types.MachineStatus(TypedDict, total=False):
        key "creationTimestamp": str
        key "driftAction": Union[str, DriftAction]
        key "driftReason": str
        key "provisioningError": ForwardRef('ErrorDetail', module='types')
        key "vmState": Union[str, VmState]
        creationTimestamp: str
        driftAction: Union[str, DriftAction]
        driftReason: str
        provisioningError: ErrorDetail
        vmState: Union[str, VmState]


    class azure.mgmt.containerservice.types.MaintenanceConfiguration(ProxyResource, total=False):
        key "id": str
        key "name": str
        key "properties": ForwardRef('MaintenanceConfigurationProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        properties: MaintenanceConfigurationProperties
        systemData: SystemData
        type: str


    class azure.mgmt.containerservice.types.MaintenanceConfigurationProperties(TypedDict, total=False):
        key "maintenanceWindow": ForwardRef('MaintenanceWindow', module='types')
        key "maintenanceWindowId": str
        maintenanceWindow: MaintenanceWindow
        maintenanceWindowId: str
        notAllowedTime: list[TimeSpan]
        timeInWeek: list[TimeInWeek]


    class azure.mgmt.containerservice.types.MaintenanceWindow(TypedDict, total=False):
        key "durationHours": Required[int]
        key "schedule": Required[Schedule]
        key "startDate": str
        key "startTime": Required[str]
        key "utcOffset": str
        durationHours: int
        notAllowedDates: list[DateSpan]
        schedule: Schedule
        startDate: str
        startTime: str
        utcOffset: str


    class azure.mgmt.containerservice.types.MaintenanceWindowResource(TrackedResource, total=False):
        key "id": str
        key "location": Required[str]
        key "name": str
        key "properties": ForwardRef('MaintenanceWindowResourceProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        location: str
        name: str
        properties: MaintenanceWindowResourceProperties
        systemData: SystemData
        tags: dict[str, str]
        type: str


    class azure.mgmt.containerservice.types.MaintenanceWindowResourceProperties(TypedDict, total=False):
        key "durationHours": Required[int]
        key "provisioningState": Union[str, ResourceProvisioningState]
        key "schedule": Required[Schedule]
        key "startDate": str
        key "startTime": Required[str]
        key "utcOffset": str
        durationHours: int
        notAllowedDates: list[DateSpan]
        provisioningState: Union[str, ResourceProvisioningState]
        schedule: Schedule
        startDate: str
        startTime: str
        utcOffset: str


    class azure.mgmt.containerservice.types.ManagedCluster(TrackedResource, total=False):
        key "eTag": str
        key "extendedLocation": ForwardRef('ExtendedLocation', module='types')
        key "id": str
        key "identity": ForwardRef('ManagedClusterIdentity', module='types')
        key "kind": str
        key "location": Required[str]
        key "name": str
        key "properties": ForwardRef('ManagedClusterProperties', module='types')
        key "sku": ForwardRef('ManagedClusterSKU', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        eTag: str
        extendedLocation: ExtendedLocation
        id: str
        identity: ManagedClusterIdentity
        kind: str
        location: str
        name: str
        properties: ManagedClusterProperties
        sku: ManagedClusterSKU
        systemData: SystemData
        tags: dict[str, str]
        type: str


    class azure.mgmt.containerservice.types.ManagedClusterAADProfile(TypedDict, total=False):
        key "clientAppID": str
        key "enableAzureRBAC": bool
        key "managed": bool
        key "serverAppID": str
        key "serverAppSecret": str
        key "tenantID": str
        adminGroupObjectIDs: list[str]
        clientAppID: str
        enableAzureRBAC: bool
        managed: bool
        serverAppID: str
        serverAppSecret: str
        tenantID: str


    class azure.mgmt.containerservice.types.ManagedClusterAIToolchainOperatorProfile(TypedDict, total=False):
        key "enabled": bool
        enabled: bool


    class azure.mgmt.containerservice.types.ManagedClusterAPIServerAccessProfile(TypedDict, total=False):
        key "disableRunCommand": bool
        key "enablePrivateCluster": bool
        key "enablePrivateClusterPublicFQDN": bool
        key "enableVnetIntegration": bool
        key "privateDNSZone": str
        key "subnetId": str
        authorizedIPRanges: list[str]
        disableRunCommand: bool
        enablePrivateCluster: bool
        enablePrivateClusterPublicFQDN: bool
        enableVnetIntegration: bool
        privateDNSZone: str
        subnetId: str


    class azure.mgmt.containerservice.types.ManagedClusterAddonProfile(TypedDict, total=False):
        key "enabled": Required[bool]
        key "identity": ForwardRef('ManagedClusterAddonProfileIdentity', module='types')
        config: dict[str, str]
        enabled: bool
        identity: ManagedClusterAddonProfileIdentity


    class azure.mgmt.containerservice.types.ManagedClusterAddonProfileIdentity(UserAssignedIdentity, total=False):
        key "clientId": str
        key "objectId": str
        key "resourceId": str
        clientId: str
        objectId: str
        resourceId: str


    class azure.mgmt.containerservice.types.ManagedClusterAgentPoolProfile(ManagedClusterAgentPoolProfileProperties, total=False):
        key "artifactStreamingProfile": ForwardRef('AgentPoolArtifactStreamingProfile', module='types')
        key "capacityReservationGroupID": str
        key "count": int
        key "creationData": ForwardRef('CreationData', module='types')
        key "currentOrchestratorVersion": str
        key "eTag": str
        key "enableAutoScaling": bool
        key "enableEncryptionAtHost": bool
        key "enableFIPS": bool
        key "enableNodePublicIP": bool
        key "enableOSDiskFullCaching": bool
        key "enableUltraSSD": bool
        key "flexNodesProfile": ForwardRef('AgentPoolFlexNodesProfile', module='types')
        key "gatewayProfile": ForwardRef('AgentPoolGatewayProfile', module='types')
        key "gpuInstanceProfile": Union[str, GPUInstanceProfile]
        key "gpuProfile": ForwardRef('GPUProfile', module='types')
        key "hostGroupID": str
        key "kubeletConfig": ForwardRef('KubeletConfig', module='types')
        key "kubeletDiskType": Union[str, KubeletDiskType]
        key "linuxOSConfig": ForwardRef('LinuxOSConfig', module='types')
        key "localDNSProfile": ForwardRef('LocalDNSProfile', module='types')
        key "maxCount": int
        key "maxPods": int
        key "messageOfTheDay": str
        key "minCount": int
        key "mode": Union[str, AgentPoolMode]
        key "name": Required[str]
        key "networkProfile": ForwardRef('AgentPoolNetworkProfile', module='types')
        key "nodeImageVersion": str
        key "nodePublicIPPrefixID": str
        key "orchestratorVersion": str
        key "osDiskSizeGB": int
        key "osDiskType": Union[str, OSDiskType]
        key "osSKU": Union[str, OSSKU]
        key "osType": Union[str, OSType]
        key "podIPAllocationMode": Union[str, PodIPAllocationMode]
        key "podSubnetID": str
        key "powerState": ForwardRef('PowerState', module='types')
        key "preparedImageSpecificationProfile": ForwardRef('PreparedImageSpecificationProfile', module='types')
        key "provisioningState": str
        key "proximityPlacementGroupID": str
        key "scaleDownMode": Union[str, ScaleDownMode]
        key "scaleSetEvictionPolicy": Union[str, ScaleSetEvictionPolicy]
        key "scaleSetPriority": Union[str, ScaleSetPriority]
        key "securityProfile": ForwardRef('AgentPoolSecurityProfile', module='types')
        key "spotMaxPrice": float
        key "status": ForwardRef('AgentPoolStatus', module='types')
        key "type": Union[str, AgentPoolType]
        key "upgradeSettings": ForwardRef('AgentPoolUpgradeSettings', module='types')
        key "upgradeSettingsBlueGreen": ForwardRef('AgentPoolBlueGreenUpgradeSettings', module='types')
        key "upgradeStrategy": Union[str, UpgradeStrategy]
        key "virtualMachinesProfile": ForwardRef('VirtualMachinesProfile', module='types')
        key "vmSize": str
        key "vnetSubnetID": str
        key "windowsProfile": ForwardRef('AgentPoolWindowsProfile', module='types')
        key "workloadRuntime": Union[str, WorkloadRuntime]
        artifactStreamingProfile: AgentPoolArtifactStreamingProfile
        availabilityZones: list[str]
        capacityReservationGroupID: str
        count: int
        creationData: CreationData
        currentOrchestratorVersion: str
        eTag: str
        enableAutoScaling: bool
        enableEncryptionAtHost: bool
        enableFIPS: bool
        enableNodePublicIP: bool
        enableOSDiskFullCaching: bool
        enableUltraSSD: bool
        flexNodesProfile: AgentPoolFlexNodesProfile
        gatewayProfile: AgentPoolGatewayProfile
        gpuInstanceProfile: Union[str, GPUInstanceProfile]
        gpuProfile: GPUProfile
        hostGroupID: str
        kubeletConfig: KubeletConfig
        kubeletDiskType: Union[str, KubeletDiskType]
        linuxOSConfig: LinuxOSConfig
        localDNSProfile: LocalDNSProfile
        maxCount: int
        maxPods: int
        messageOfTheDay: str
        minCount: int
        mode: Union[str, AgentPoolMode]
        name: str
        networkProfile: AgentPoolNetworkProfile
        nodeImageVersion: str
        nodeInitializationTaints: list[str]
        nodeLabels: dict[str, str]
        nodePublicIPPrefixID: str
        nodeTaints: list[str]
        orchestratorVersion: str
        osDiskSizeGB: int
        osDiskType: Union[str, OSDiskType]
        osSKU: Union[str, OSSKU]
        osType: Union[str, OSType]
        podIPAllocationMode: Union[str, PodIPAllocationMode]
        podSubnetID: str
        powerState: PowerState
        preparedImageSpecificationProfile: PreparedImageSpecificationProfile
        provisioningState: str
        proximityPlacementGroupID: str
        scaleDownMode: Union[str, ScaleDownMode]
        scaleSetEvictionPolicy: Union[str, ScaleSetEvictionPolicy]
        scaleSetPriority: Union[str, ScaleSetPriority]
        securityProfile: AgentPoolSecurityProfile
        spotMaxPrice: float
        status: AgentPoolStatus
        tags: dict[str, str]
        type: Union[str, AgentPoolType]
        upgradeSettings: AgentPoolUpgradeSettings
        upgradeSettingsBlueGreen: AgentPoolBlueGreenUpgradeSettings
        upgradeStrategy: Union[str, UpgradeStrategy]
        virtualMachineNodesStatus: list[VirtualMachineNodes]
        virtualMachinesProfile: VirtualMachinesProfile
        vmSize: str
        vnetSubnetID: str
        windowsProfile: AgentPoolWindowsProfile
        workloadRuntime: Union[str, WorkloadRuntime]


    class azure.mgmt.containerservice.types.ManagedClusterAgentPoolProfileProperties(TypedDict, total=False):
        key "artifactStreamingProfile": ForwardRef('AgentPoolArtifactStreamingProfile', module='types')
        key "capacityReservationGroupID": str
        key "count": int
        key "creationData": ForwardRef('CreationData', module='types')
        key "currentOrchestratorVersion": str
        key "eTag": str
        key "enableAutoScaling": bool
        key "enableEncryptionAtHost": bool
        key "enableFIPS": bool
        key "enableNodePublicIP": bool
        key "enableOSDiskFullCaching": bool
        key "enableUltraSSD": bool
        key "flexNodesProfile": ForwardRef('AgentPoolFlexNodesProfile', module='types')
        key "gatewayProfile": ForwardRef('AgentPoolGatewayProfile', module='types')
        key "gpuInstanceProfile": Union[str, GPUInstanceProfile]
        key "gpuProfile": ForwardRef('GPUProfile', module='types')
        key "hostGroupID": str
        key "kubeletConfig": ForwardRef('KubeletConfig', module='types')
        key "kubeletDiskType": Union[str, KubeletDiskType]
        key "linuxOSConfig": ForwardRef('LinuxOSConfig', module='types')
        key "localDNSProfile": ForwardRef('LocalDNSProfile', module='types')
        key "maxCount": int
        key "maxPods": int
        key "messageOfTheDay": str
        key "minCount": int
        key "mode": Union[str, AgentPoolMode]
        key "networkProfile": ForwardRef('AgentPoolNetworkProfile', module='types')
        key "nodeImageVersion": str
        key "nodePublicIPPrefixID": str
        key "orchestratorVersion": str
        key "osDiskSizeGB": int
        key "osDiskType": Union[str, OSDiskType]
        key "osSKU": Union[str, OSSKU]
        key "osType": Union[str, OSType]
        key "podIPAllocationMode": Union[str, PodIPAllocationMode]
        key "podSubnetID": str
        key "powerState": ForwardRef('PowerState', module='types')
        key "preparedImageSpecificationProfile": ForwardRef('PreparedImageSpecificationProfile', module='types')
        key "provisioningState": str
        key "proximityPlacementGroupID": str
        key "scaleDownMode": Union[str, ScaleDownMode]
        key "scaleSetEvictionPolicy": Union[str, ScaleSetEvictionPolicy]
        key "scaleSetPriority": Union[str, ScaleSetPriority]
        key "securityProfile": ForwardRef('AgentPoolSecurityProfile', module='types')
        key "spotMaxPrice": float
        key "status": ForwardRef('AgentPoolStatus', module='types')
        key "type": Union[str, AgentPoolType]
        key "upgradeSettings": ForwardRef('AgentPoolUpgradeSettings', module='types')
        key "upgradeSettingsBlueGreen": ForwardRef('AgentPoolBlueGreenUpgradeSettings', module='types')
        key "upgradeStrategy": Union[str, UpgradeStrategy]
        key "virtualMachinesProfile": ForwardRef('VirtualMachinesProfile', module='types')
        key "vmSize": str
        key "vnetSubnetID": str
        key "windowsProfile": ForwardRef('AgentPoolWindowsProfile', module='types')
        key "workloadRuntime": Union[str, WorkloadRuntime]
        artifactStreamingProfile: AgentPoolArtifactStreamingProfile
        availabilityZones: list[str]
        capacityReservationGroupID: str
        count: int
        creationData: CreationData
        currentOrchestratorVersion: str
        eTag: str
        enableAutoScaling: bool
        enableEncryptionAtHost: bool
        enableFIPS: bool
        enableNodePublicIP: bool
        enableOSDiskFullCaching: bool
        enableUltraSSD: bool
        flexNodesProfile: AgentPoolFlexNodesProfile
        gatewayProfile: AgentPoolGatewayProfile
        gpuInstanceProfile: Union[str, GPUInstanceProfile]
        gpuProfile: GPUProfile
        hostGroupID: str
        kubeletConfig: KubeletConfig
        kubeletDiskType: Union[str, KubeletDiskType]
        linuxOSConfig: LinuxOSConfig
        localDNSProfile: LocalDNSProfile
        maxCount: int
        maxPods: int
        messageOfTheDay: str
        minCount: int
        mode: Union[str, AgentPoolMode]
        networkProfile: AgentPoolNetworkProfile
        nodeImageVersion: str
        nodeInitializationTaints: list[str]
        nodeLabels: dict[str, str]
        nodePublicIPPrefixID: str
        nodeTaints: list[str]
        orchestratorVersion: str
        osDiskSizeGB: int
        osDiskType: Union[str, OSDiskType]
        osSKU: Union[str, OSSKU]
        osType: Union[str, OSType]
        podIPAllocationMode: Union[str, PodIPAllocationMode]
        podSubnetID: str
        powerState: PowerState
        preparedImageSpecificationProfile: PreparedImageSpecificationProfile
        provisioningState: str
        proximityPlacementGroupID: str
        scaleDownMode: Union[str, ScaleDownMode]
        scaleSetEvictionPolicy: Union[str, ScaleSetEvictionPolicy]
        scaleSetPriority: Union[str, ScaleSetPriority]
        securityProfile: AgentPoolSecurityProfile
        spotMaxPrice: float
        status: AgentPoolStatus
        tags: dict[str, str]
        type: Union[str, AgentPoolType]
        upgradeSettings: AgentPoolUpgradeSettings
        upgradeSettingsBlueGreen: AgentPoolBlueGreenUpgradeSettings
        upgradeStrategy: Union[str, UpgradeStrategy]
        virtualMachineNodesStatus: list[VirtualMachineNodes]
        virtualMachinesProfile: VirtualMachinesProfile
        vmSize: str
        vnetSubnetID: str
        windowsProfile: AgentPoolWindowsProfile
        workloadRuntime: Union[str, WorkloadRuntime]


    class azure.mgmt.containerservice.types.ManagedClusterAgentSandboxProfile(TypedDict, total=False):
        key "enabled": bool
        enabled: bool


    class azure.mgmt.containerservice.types.ManagedClusterAppRoutingIstio(TypedDict, total=False):
        key "mode": Union[str, GatewayAPIIstioEnabled]
        mode: Union[str, GatewayAPIIstioEnabled]


    class azure.mgmt.containerservice.types.ManagedClusterAutoUpgradeProfile(TypedDict, total=False):
        key "nodeOSUpgradeChannel": Union[str, NodeOSUpgradeChannel]
        key "upgradeChannel": Union[str, UpgradeChannel]
        nodeOSUpgradeChannel: Union[str, NodeOSUpgradeChannel]
        upgradeChannel: Union[str, UpgradeChannel]


    class azure.mgmt.containerservice.types.ManagedClusterAzureMonitorProfile(TypedDict, total=False):
        key "appMonitoring": ForwardRef('ManagedClusterAzureMonitorProfileAppMonitoring', module='types')
        key "containerInsights": ForwardRef('ManagedClusterAzureMonitorProfileContainerInsights', module='types')
        key "metrics": ForwardRef('ManagedClusterAzureMonitorProfileMetrics', module='types')
        appMonitoring: ManagedClusterAzureMonitorProfileAppMonitoring
        containerInsights: ManagedClusterAzureMonitorProfileContainerInsights
        metrics: ManagedClusterAzureMonitorProfileMetrics


    class azure.mgmt.containerservice.types.ManagedClusterAzureMonitorProfileAppMonitoring(TypedDict, total=False):
        key "autoInstrumentation": ForwardRef('ManagedClusterAzureMonitorProfileAppMonitoringAutoInstrumentation', module='types')
        key "openTelemetryLogsAndTraces": ForwardRef('ManagedClusterAzureMonitorProfileAppMonitoringOpenTelemetryLogsAndTraces', module='types')
        key "openTelemetryMetrics": ForwardRef('ManagedClusterAzureMonitorProfileAppMonitoringOpenTelemetryMetrics', module='types')
        autoInstrumentation: ManagedClusterAzureMonitorProfileAppMonitoringAutoInstrumentation
        openTelemetryLogsAndTraces: ManagedClusterAzureMonitorProfileAppMonitoringOpenTelemetryLogsAndTraces
        openTelemetryMetrics: ManagedClusterAzureMonitorProfileAppMonitoringOpenTelemetryMetrics


    class azure.mgmt.containerservice.types.ManagedClusterAzureMonitorProfileAppMonitoringAutoInstrumentation(TypedDict, total=False):
        key "enabled": bool
        enabled: bool


    class azure.mgmt.containerservice.types.ManagedClusterAzureMonitorProfileAppMonitoringOpenTelemetryLogsAndTraces(TypedDict, total=False):
        key "enabled": bool
        key "grpcPort": int
        key "httpPort": int
        enabled: bool
        grpcPort: int
        httpPort: int


    class azure.mgmt.containerservice.types.ManagedClusterAzureMonitorProfileAppMonitoringOpenTelemetryMetrics(TypedDict, total=False):
        key "enabled": bool
        key "grpcPort": int
        key "httpPort": int
        enabled: bool
        grpcPort: int
        httpPort: int


    class azure.mgmt.containerservice.types.ManagedClusterAzureMonitorProfileContainerInsights(TypedDict, total=False):
        key "containerNetworkLogs": Union[str, ContainerNetworkLogs]
        key "disablePrometheusMetricsScraping": bool
        key "enabled": bool
        key "logAnalyticsWorkspaceResourceId": str
        key "syslogPort": int
        containerNetworkLogs: Union[str, ContainerNetworkLogs]
        disablePrometheusMetricsScraping: bool
        enabled: bool
        logAnalyticsWorkspaceResourceId: str
        syslogPort: int


    class azure.mgmt.containerservice.types.ManagedClusterAzureMonitorProfileKubeStateMetrics(TypedDict, total=False):
        key "metricAnnotationsAllowList": str
        key "metricLabelsAllowlist": str
        metricAnnotationsAllowList: str
        metricLabelsAllowlist: str


    class azure.mgmt.containerservice.types.ManagedClusterAzureMonitorProfileMetrics(TypedDict, total=False):
        key "controlPlane": ForwardRef('ManagedClusterAzureMonitorProfileMetricsControlPlane', module='types')
        key "enabled": Required[bool]
        key "kubeStateMetrics": ForwardRef('ManagedClusterAzureMonitorProfileKubeStateMetrics', module='types')
        controlPlane: ManagedClusterAzureMonitorProfileMetricsControlPlane
        enabled: bool
        kubeStateMetrics: ManagedClusterAzureMonitorProfileKubeStateMetrics


    class azure.mgmt.containerservice.types.ManagedClusterAzureMonitorProfileMetricsControlPlane(TypedDict, total=False):
        key "enabled": bool
        enabled: bool


    class azure.mgmt.containerservice.types.ManagedClusterBootstrapProfile(TypedDict, total=False):
        key "artifactSource": Union[str, ArtifactSource]
        key "containerRegistryId": str
        artifactSource: Union[str, ArtifactSource]
        containerRegistryId: str


    class azure.mgmt.containerservice.types.ManagedClusterControlPlaneScalingProfile(TypedDict, total=False):
        key "scalingSize": Required[Union[str, ControlPlaneScalingSize]]
        scalingSize: Union[str, ControlPlaneScalingSize]


    class azure.mgmt.containerservice.types.ManagedClusterCostAnalysis(TypedDict, total=False):
        key "enabled": bool
        enabled: bool


    class azure.mgmt.containerservice.types.ManagedClusterHTTPProxyConfig(TypedDict, total=False):
        key "enabled": bool
        key "httpProxy": str
        key "httpsProxy": str
        key "trustedCa": str
        effectiveNoProxy: list[str]
        enabled: bool
        httpProxy: str
        httpsProxy: str
        noProxy: list[str]
        trustedCa: str


    class azure.mgmt.containerservice.types.ManagedClusterHealthMonitorProfile(TypedDict, total=False):
        key "enableContinuousControlPlaneAndAddonMonitor": bool
        key "enableOnDemandMonitor": bool
        enableContinuousControlPlaneAndAddonMonitor: bool
        enableOnDemandMonitor: bool


    class azure.mgmt.containerservice.types.ManagedClusterHostedSystemProfile(TypedDict, total=False):
        key "enabled": bool
        key "nodeSubnetID": str
        key "systemNodeSubnetID": str
        enabled: bool
        nodeSubnetID: str
        systemNodeSubnetID: str


    class azure.mgmt.containerservice.types.ManagedClusterIdentity(TypedDict, total=False):
        key "principalId": str
        key "tenantId": str
        key "type": Union[str, ResourceIdentityType]
        delegatedResources: dict[str, DelegatedResource]
        principalId: str
        tenantId: str
        type: Union[str, ResourceIdentityType]
        userAssignedIdentities: dict[str, ManagedServiceIdentityUserAssignedIdentitiesValue]


    class azure.mgmt.containerservice.types.ManagedClusterIngressDefaultDomainProfile(TypedDict, total=False):
        key "domainName": str
        key "enabled": bool
        domainName: str
        enabled: bool


    class azure.mgmt.containerservice.types.ManagedClusterIngressProfile(TypedDict, total=False):
        key "applicationLoadBalancer": ForwardRef('ManagedClusterIngressProfileApplicationLoadBalancer', module='types')
        key "gatewayAPI": ForwardRef('ManagedClusterIngressProfileGatewayConfiguration', module='types')
        key "webAppRouting": ForwardRef('ManagedClusterIngressProfileWebAppRouting', module='types')
        applicationLoadBalancer: ManagedClusterIngressProfileApplicationLoadBalancer
        gatewayAPI: ManagedClusterIngressProfileGatewayConfiguration
        webAppRouting: ManagedClusterIngressProfileWebAppRouting


    class azure.mgmt.containerservice.types.ManagedClusterIngressProfileApplicationLoadBalancer(TypedDict, total=False):
        key "enabled": bool
        key "identity": ForwardRef('UserAssignedIdentity', module='types')
        enabled: bool
        identity: UserAssignedIdentity


    class azure.mgmt.containerservice.types.ManagedClusterIngressProfileGatewayConfiguration(TypedDict, total=False):
        key "installation": Union[str, ManagedGatewayType]
        installation: Union[str, ManagedGatewayType]


    class azure.mgmt.containerservice.types.ManagedClusterIngressProfileNginx(TypedDict, total=False):
        key "defaultIngressControllerType": Union[str, NginxIngressControllerType]
        defaultIngressControllerType: Union[str, NginxIngressControllerType]


    class azure.mgmt.containerservice.types.ManagedClusterIngressProfileWebAppRouting(TypedDict, total=False):
        key "defaultDomain": ForwardRef('ManagedClusterIngressDefaultDomainProfile', module='types')
        key "enabled": bool
        key "gatewayAPIImplementations": ForwardRef('ManagedClusterWebAppRoutingGatewayAPIImplementations', module='types')
        key "identity": ForwardRef('UserAssignedIdentity', module='types')
        key "nginx": ForwardRef('ManagedClusterIngressProfileNginx', module='types')
        defaultDomain: ManagedClusterIngressDefaultDomainProfile
        dnsZoneResourceIds: list[str]
        enabled: bool
        gatewayAPIImplementations: ManagedClusterWebAppRoutingGatewayAPIImplementations
        identity: UserAssignedIdentity
        nginx: ManagedClusterIngressProfileNginx


    class azure.mgmt.containerservice.types.ManagedClusterLoadBalancerProfile(TypedDict, total=False):
        key "allocatedOutboundPorts": int
        key "backendPoolType": Union[str, BackendPoolType]
        key "clusterServiceLoadBalancerHealthProbeMode": Union[str, ClusterServiceLoadBalancerHealthProbeMode]
        key "enableMultipleStandardLoadBalancers": bool
        key "idleTimeoutInMinutes": int
        key "managedOutboundIPs": ForwardRef('ManagedClusterLoadBalancerProfileManagedOutboundIPs', module='types')
        key "outboundIPPrefixes": ForwardRef('ManagedClusterLoadBalancerProfileOutboundIPPrefixes', module='types')
        key "outboundIPs": ForwardRef('ManagedClusterLoadBalancerProfileOutboundIPs', module='types')
        allocatedOutboundPorts: int
        backendPoolType: Union[str, BackendPoolType]
        clusterServiceLoadBalancerHealthProbeMode: Union[str, ClusterServiceLoadBalancerHealthProbeMode]
        effectiveOutboundIPs: list[ResourceReference]
        enableMultipleStandardLoadBalancers: bool
        idleTimeoutInMinutes: int
        managedOutboundIPs: ManagedClusterLoadBalancerProfileManagedOutboundIPs
        outboundIPPrefixes: ManagedClusterLoadBalancerProfileOutboundIPPrefixes
        outboundIPs: ManagedClusterLoadBalancerProfileOutboundIPs


    class azure.mgmt.containerservice.types.ManagedClusterLoadBalancerProfileManagedOutboundIPs(TypedDict, total=False):
        key "count": int
        key "countIPv6": int
        count: int
        countIPv6: int


    class azure.mgmt.containerservice.types.ManagedClusterLoadBalancerProfileOutboundIPPrefixes(TypedDict, total=False):
        publicIPPrefixes: list[ResourceReference]


    class azure.mgmt.containerservice.types.ManagedClusterLoadBalancerProfileOutboundIPs(TypedDict, total=False):
        publicIPs: list[ResourceReference]


    class azure.mgmt.containerservice.types.ManagedClusterManagedOutboundIPProfile(TypedDict, total=False):
        key "count": int
        key "countIPv6": int
        count: int
        countIPv6: int


    class azure.mgmt.containerservice.types.ManagedClusterMetricsProfile(TypedDict, total=False):
        key "costAnalysis": ForwardRef('ManagedClusterCostAnalysis', module='types')
        costAnalysis: ManagedClusterCostAnalysis


    class azure.mgmt.containerservice.types.ManagedClusterNATGatewayProfile(TypedDict, total=False):
        key "idleTimeoutInMinutes": int
        key "managedOutboundIPProfile": ForwardRef('ManagedClusterManagedOutboundIPProfile', module='types')
        key "outboundIPPrefixes": ForwardRef('ManagedClusterNATGatewayProfileOutboundIpPrefixes', module='types')
        key "outboundIPs": ForwardRef('ManagedClusterNATGatewayProfileOutboundIPs', module='types')
        key "sku": Union[str, ManagedClusterNATGatewaySku]
        effectiveOutboundIPs: list[ResourceReference]
        idleTimeoutInMinutes: int
        managedOutboundIPProfile: ManagedClusterManagedOutboundIPProfile
        outboundIPPrefixes: ManagedClusterNATGatewayProfileOutboundIpPrefixes
        outboundIPs: ManagedClusterNATGatewayProfileOutboundIPs
        sku: Union[str, ManagedClusterNATGatewaySku]


    class azure.mgmt.containerservice.types.ManagedClusterNATGatewayProfileOutboundIPs(TypedDict, total=False):
        publicIPs: list[str]


    class azure.mgmt.containerservice.types.ManagedClusterNATGatewayProfileOutboundIpPrefixes(TypedDict, total=False):
        publicIPPrefixes: list[str]


    class azure.mgmt.containerservice.types.ManagedClusterNodeProvisioningProfile(TypedDict, total=False):
        key "defaultNodePools": Union[str, NodeProvisioningDefaultNodePools]
        key "mode": Union[str, NodeProvisioningMode]
        defaultNodePools: Union[str, NodeProvisioningDefaultNodePools]
        mode: Union[str, NodeProvisioningMode]


    class azure.mgmt.containerservice.types.ManagedClusterNodeResourceGroupProfile(TypedDict, total=False):
        key "restrictionLevel": Union[str, RestrictionLevel]
        restrictionLevel: Union[str, RestrictionLevel]


    class azure.mgmt.containerservice.types.ManagedClusterOIDCIssuerProfile(TypedDict, total=False):
        key "enabled": bool
        key "issuerURL": str
        enabled: bool
        issuerURL: str


    class azure.mgmt.containerservice.types.ManagedClusterPodIdentity(TypedDict, total=False):
        key "bindingSelector": str
        key "identity": Required[UserAssignedIdentity]
        key "name": Required[str]
        key "namespace": Required[str]
        key "provisioningInfo": ForwardRef('ManagedClusterPodIdentityProvisioningInfo', module='types')
        key "provisioningState": Union[str, ManagedClusterPodIdentityProvisioningState]
        bindingSelector: str
        identity: UserAssignedIdentity
        name: str
        namespace: str
        provisioningInfo: ManagedClusterPodIdentityProvisioningInfo
        provisioningState: Union[str, ManagedClusterPodIdentityProvisioningState]


    class azure.mgmt.containerservice.types.ManagedClusterPodIdentityException(TypedDict, total=False):
        key "name": Required[str]
        key "namespace": Required[str]
        key "podLabels": Required[dict[str, str]]
        name: str
        namespace: str
        podLabels: dict[str, str]


    class azure.mgmt.containerservice.types.ManagedClusterPodIdentityProfile(TypedDict, total=False):
        key "allowNetworkPluginKubenet": bool
        key "enabled": bool
        allowNetworkPluginKubenet: bool
        enabled: bool
        userAssignedIdentities: list[ManagedClusterPodIdentity]
        userAssignedIdentityExceptions: list[ManagedClusterPodIdentityException]


    class azure.mgmt.containerservice.types.ManagedClusterPodIdentityProvisioningError(TypedDict, total=False):
        key "error": ForwardRef('ManagedClusterPodIdentityProvisioningErrorBody', module='types')
        error: ManagedClusterPodIdentityProvisioningErrorBody


    class azure.mgmt.containerservice.types.ManagedClusterPodIdentityProvisioningErrorBody(TypedDict, total=False):
        key "code": str
        key "message": str
        key "target": str
        code: str
        details: list[ManagedClusterPodIdentityProvisioningErrorBody]
        message: str
        target: str


    class azure.mgmt.containerservice.types.ManagedClusterPodIdentityProvisioningInfo(TypedDict, total=False):
        key "error": ForwardRef('ManagedClusterPodIdentityProvisioningError', module='types')
        error: ManagedClusterPodIdentityProvisioningError


    class azure.mgmt.containerservice.types.ManagedClusterPodSnapshotProfile(TypedDict, total=False):
        key "enabled": bool
        enabled: bool


    class azure.mgmt.containerservice.types.ManagedClusterProperties(TypedDict, total=False):
        key "aadProfile": ForwardRef('ManagedClusterAADProfile', module='types')
        key "agentSandboxProfile": ForwardRef('ManagedClusterAgentSandboxProfile', module='types')
        key "aiToolchainOperatorProfile": ForwardRef('ManagedClusterAIToolchainOperatorProfile', module='types')
        key "apiServerAccessProfile": ForwardRef('ManagedClusterAPIServerAccessProfile', module='types')
        key "autoScalerProfile": ForwardRef('ManagedClusterPropertiesAutoScalerProfile', module='types')
        key "autoUpgradeProfile": ForwardRef('ManagedClusterAutoUpgradeProfile', module='types')
        key "azureMonitorProfile": ForwardRef('ManagedClusterAzureMonitorProfile', module='types')
        key "azurePortalFQDN": str
        key "bootstrapProfile": ForwardRef('ManagedClusterBootstrapProfile', module='types')
        key "controlPlaneScalingProfile": ForwardRef('ManagedClusterControlPlaneScalingProfile', module='types')
        key "creationData": ForwardRef('CreationData', module='types')
        key "currentKubernetesVersion": str
        key "disableLocalAccounts": bool
        key "diskEncryptionSetID": str
        key "dnsPrefix": str
        key "enableFIPS": bool
        key "enableNamespaceResources": bool
        key "enableNodeHardening": bool
        key "enableRBAC": bool
        key "fqdn": str
        key "fqdnSubdomain": str
        key "healthMonitorProfile": ForwardRef('ManagedClusterHealthMonitorProfile', module='types')
        key "hostedSystemProfile": ForwardRef('ManagedClusterHostedSystemProfile', module='types')
        key "httpProxyConfig": ForwardRef('ManagedClusterHTTPProxyConfig', module='types')
        key "ingressProfile": ForwardRef('ManagedClusterIngressProfile', module='types')
        key "kubernetesVersion": str
        key "linuxProfile": ForwardRef('ContainerServiceLinuxProfile', module='types')
        key "maxAgentPools": int
        key "metricsProfile": ForwardRef('ManagedClusterMetricsProfile', module='types')
        key "networkProfile": ForwardRef('ContainerServiceNetworkProfile', module='types')
        key "nodeDisruptionProfile": ForwardRef('NodeDisruptionProfile', module='types')
        key "nodeProvisioningProfile": ForwardRef('ManagedClusterNodeProvisioningProfile', module='types')
        key "nodeResourceGroup": str
        key "nodeResourceGroupProfile": ForwardRef('ManagedClusterNodeResourceGroupProfile', module='types')
        key "oidcIssuerProfile": ForwardRef('ManagedClusterOIDCIssuerProfile', module='types')
        key "podIdentityProfile": ForwardRef('ManagedClusterPodIdentityProfile', module='types')
        key "podSnapshotProfile": ForwardRef('ManagedClusterPodSnapshotProfile', module='types')
        key "powerState": ForwardRef('PowerState', module='types')
        key "privateFQDN": str
        key "provisioningState": str
        key "publicNetworkAccess": Union[str, PublicNetworkAccess]
        key "resourceUID": str
        key "schedulerProfile": ForwardRef('SchedulerProfile', module='types')
        key "securityProfile": ForwardRef('ManagedClusterSecurityProfile', module='types')
        key "serviceMeshProfile": ForwardRef('ServiceMeshProfile', module='types')
        key "servicePrincipalProfile": ForwardRef('ManagedClusterServicePrincipalProfile', module='types')
        key "status": ForwardRef('ManagedClusterStatus', module='types')
        key "storageProfile": ForwardRef('ManagedClusterStorageProfile', module='types')
        key "supportPlan": Union[str, KubernetesSupportPlan]
        key "upgradeSettings": ForwardRef('ClusterUpgradeSettings', module='types')
        key "windowsProfile": ForwardRef('ManagedClusterWindowsProfile', module='types')
        key "workloadAutoScalerProfile": ForwardRef('ManagedClusterWorkloadAutoScalerProfile', module='types')
        aadProfile: ManagedClusterAADProfile
        addonProfiles: dict[str, ManagedClusterAddonProfile]
        agentPoolProfiles: list[ManagedClusterAgentPoolProfile]
        agentSandboxProfile: ManagedClusterAgentSandboxProfile
        aiToolchainOperatorProfile: ManagedClusterAIToolchainOperatorProfile
        apiServerAccessProfile: ManagedClusterAPIServerAccessProfile
        autoScalerProfile: ManagedClusterPropertiesAutoScalerProfile
        autoUpgradeProfile: ManagedClusterAutoUpgradeProfile
        azureMonitorProfile: ManagedClusterAzureMonitorProfile
        azurePortalFQDN: str
        bootstrapProfile: ManagedClusterBootstrapProfile
        controlPlaneScalingProfile: ManagedClusterControlPlaneScalingProfile
        creationData: CreationData
        currentKubernetesVersion: str
        disableLocalAccounts: bool
        diskEncryptionSetID: str
        dnsPrefix: str
        enableFIPS: bool
        enableNamespaceResources: bool
        enableNodeHardening: bool
        enableRBAC: bool
        fqdn: str
        fqdnSubdomain: str
        healthMonitorProfile: ManagedClusterHealthMonitorProfile
        hostedSystemProfile: ManagedClusterHostedSystemProfile
        httpProxyConfig: ManagedClusterHTTPProxyConfig
        identityProfile: dict[str, UserAssignedIdentity]
        ingressProfile: ManagedClusterIngressProfile
        kubernetesVersion: str
        linuxProfile: ContainerServiceLinuxProfile
        maxAgentPools: int
        metricsProfile: ManagedClusterMetricsProfile
        networkProfile: ContainerServiceNetworkProfile
        nodeDisruptionProfile: NodeDisruptionProfile
        nodeProvisioningProfile: ManagedClusterNodeProvisioningProfile
        nodeResourceGroup: str
        nodeResourceGroupProfile: ManagedClusterNodeResourceGroupProfile
        oidcIssuerProfile: ManagedClusterOIDCIssuerProfile
        podIdentityProfile: ManagedClusterPodIdentityProfile
        podSnapshotProfile: ManagedClusterPodSnapshotProfile
        powerState: PowerState
        privateFQDN: str
        privateLinkResources: list[PrivateLinkResource]
        provisioningState: str
        publicNetworkAccess: Union[str, PublicNetworkAccess]
        resourceUID: str
        schedulerProfile: SchedulerProfile
        securityProfile: ManagedClusterSecurityProfile
        serviceMeshProfile: ServiceMeshProfile
        servicePrincipalProfile: ManagedClusterServicePrincipalProfile
        status: ManagedClusterStatus
        storageProfile: ManagedClusterStorageProfile
        supportPlan: Union[str, KubernetesSupportPlan]
        upgradeSettings: ClusterUpgradeSettings
        windowsProfile: ManagedClusterWindowsProfile
        workloadAutoScalerProfile: ManagedClusterWorkloadAutoScalerProfile


    class azure.mgmt.containerservice.types.ManagedClusterPropertiesAutoScalerProfile(TypedDict):
        key "balance-similar-node-groups": str
        key "daemonset-eviction-for-empty-nodes": bool
        key "daemonset-eviction-for-occupied-nodes": bool
        key "expander": Union[str, Expander]
        key "ignore-daemonsets-utilization": bool
        key "max-empty-bulk-delete": str
        key "max-graceful-termination-sec": str
        key "max-node-provision-time": str
        key "max-total-unready-percentage": str
        key "new-pod-scale-up-delay": str
        key "ok-total-unready-count": str
        key "scale-down-delay-after-add": str
        key "scale-down-delay-after-delete": str
        key "scale-down-delay-after-failure": str
        key "scale-down-unneeded-time": str
        key "scale-down-unready-time": str
        key "scale-down-utilization-threshold": str
        key "scan-interval": str
        key "skip-nodes-with-local-storage": str
        key "skip-nodes-with-system-pods": str
        balance-similar-node-groups: str
        daemonset-eviction-for-empty-nodes: bool
        daemonset-eviction-for-occupied-nodes: bool
        expander: Union[str, Expander]
        ignore-daemonsets-utilization: bool
        max-empty-bulk-delete: str
        max-graceful-termination-sec: str
        max-node-provision-time: str
        max-total-unready-percentage: str
        new-pod-scale-up-delay: str
        ok-total-unready-count: str
        scale-down-delay-after-add: str
        scale-down-delay-after-delete: str
        scale-down-delay-after-failure: str
        scale-down-unneeded-time: str
        scale-down-unready-time: str
        scale-down-utilization-threshold: str
        scan-interval: str
        skip-nodes-with-local-storage: str
        skip-nodes-with-system-pods: str


    class azure.mgmt.containerservice.types.ManagedClusterPropertiesForSnapshot(TypedDict, total=False):
        key "enableRbac": bool
        key "kubernetesVersion": str
        key "networkProfile": ForwardRef('NetworkProfileForSnapshot', module='types')
        key "sku": ForwardRef('ManagedClusterSKU', module='types')
        enableRbac: bool
        kubernetesVersion: str
        networkProfile: NetworkProfileForSnapshot
        sku: ManagedClusterSKU


    class azure.mgmt.containerservice.types.ManagedClusterSKU(TypedDict, total=False):
        key "name": Union[str, ManagedClusterSKUName]
        key "tier": Union[str, ManagedClusterSKUTier]
        name: Union[str, ManagedClusterSKUName]
        tier: Union[str, ManagedClusterSKUTier]


    class azure.mgmt.containerservice.types.ManagedClusterSecurityProfile(TypedDict, total=False):
        key "azureKeyVaultKms": ForwardRef('AzureKeyVaultKms', module='types')
        key "defender": ForwardRef('ManagedClusterSecurityProfileDefender', module='types')
        key "imageCleaner": ForwardRef('ManagedClusterSecurityProfileImageCleaner', module='types')
        key "imageIntegrity": ForwardRef('ManagedClusterSecurityProfileImageIntegrity', module='types')
        key "kubernetesResourceObjectEncryptionProfile": ForwardRef('KubernetesResourceObjectEncryptionProfile', module='types')
        key "nodeRestriction": ForwardRef('ManagedClusterSecurityProfileNodeRestriction', module='types')
        key "serviceAccountImagePullProfile": ForwardRef('ServiceAccountImagePullProfile', module='types')
        key "workloadIdentity": ForwardRef('ManagedClusterSecurityProfileWorkloadIdentity', module='types')
        azureKeyVaultKms: AzureKeyVaultKms
        customCATrustCertificates: list[str]
        defender: ManagedClusterSecurityProfileDefender
        imageCleaner: ManagedClusterSecurityProfileImageCleaner
        imageIntegrity: ManagedClusterSecurityProfileImageIntegrity
        kubernetesResourceObjectEncryptionProfile: KubernetesResourceObjectEncryptionProfile
        nodeRestriction: ManagedClusterSecurityProfileNodeRestriction
        serviceAccountImagePullProfile: ServiceAccountImagePullProfile
        workloadIdentity: ManagedClusterSecurityProfileWorkloadIdentity


    class azure.mgmt.containerservice.types.ManagedClusterSecurityProfileDefender(TypedDict, total=False):
        key "logAnalyticsWorkspaceResourceId": str
        key "securityGating": ForwardRef('ManagedClusterSecurityProfileDefenderSecurityGating', module='types')
        key "securityMonitoring": ForwardRef('ManagedClusterSecurityProfileDefenderSecurityMonitoring', module='types')
        logAnalyticsWorkspaceResourceId: str
        securityGating: ManagedClusterSecurityProfileDefenderSecurityGating
        securityMonitoring: ManagedClusterSecurityProfileDefenderSecurityMonitoring


    class azure.mgmt.containerservice.types.ManagedClusterSecurityProfileDefenderSecurityGating(TypedDict, total=False):
        key "allowSecretAccess": bool
        key "enabled": bool
        allowSecretAccess: bool
        enabled: bool
        identities: list[ManagedClusterSecurityProfileDefenderSecurityGatingIdentity]


    class azure.mgmt.containerservice.types.ManagedClusterSecurityProfileDefenderSecurityGatingIdentity(TypedDict, total=False):
        key "azureContainerRegistry": str
        key "identity": ForwardRef('UserAssignedIdentity', module='types')
        azureContainerRegistry: str
        identity: UserAssignedIdentity


    class azure.mgmt.containerservice.types.ManagedClusterSecurityProfileDefenderSecurityMonitoring(TypedDict, total=False):
        key "enabled": bool
        enabled: bool


    class azure.mgmt.containerservice.types.ManagedClusterSecurityProfileImageCleaner(TypedDict, total=False):
        key "enabled": bool
        key "intervalHours": int
        enabled: bool
        intervalHours: int


    class azure.mgmt.containerservice.types.ManagedClusterSecurityProfileImageIntegrity(TypedDict, total=False):
        key "enabled": bool
        enabled: bool


    class azure.mgmt.containerservice.types.ManagedClusterSecurityProfileNodeRestriction(TypedDict, total=False):
        key "enabled": bool
        enabled: bool


    class azure.mgmt.containerservice.types.ManagedClusterSecurityProfileWorkloadIdentity(TypedDict, total=False):
        key "enabled": bool
        enabled: bool


    class azure.mgmt.containerservice.types.ManagedClusterServicePrincipalProfile(TypedDict, total=False):
        key "clientId": Required[str]
        key "secret": str
        clientId: str
        secret: str


    class azure.mgmt.containerservice.types.ManagedClusterSnapshot(TrackedResource, total=False):
        key "id": str
        key "location": Required[str]
        key "name": str
        key "properties": ForwardRef('ManagedClusterSnapshotProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        location: str
        name: str
        properties: ManagedClusterSnapshotProperties
        systemData: SystemData
        tags: dict[str, str]
        type: str


    class azure.mgmt.containerservice.types.ManagedClusterSnapshotProperties(TypedDict, total=False):
        key "creationData": ForwardRef('CreationData', module='types')
        key "managedClusterPropertiesReadOnly": ForwardRef('ManagedClusterPropertiesForSnapshot', module='types')
        key "snapshotType": Union[str, SnapshotType]
        creationData: CreationData
        managedClusterPropertiesReadOnly: ManagedClusterPropertiesForSnapshot
        snapshotType: Union[str, SnapshotType]


    class azure.mgmt.containerservice.types.ManagedClusterStaticEgressGatewayProfile(TypedDict, total=False):
        key "enabled": bool
        enabled: bool


    class azure.mgmt.containerservice.types.ManagedClusterStatus(TypedDict, total=False):
        key "provisioningError": ForwardRef('ErrorDetail', module='types')
        provisioningError: ErrorDetail


    class azure.mgmt.containerservice.types.ManagedClusterStorageProfile(TypedDict, total=False):
        key "blobCSIDriver": ForwardRef('ManagedClusterStorageProfileBlobCSIDriver', module='types')
        key "diskCSIDriver": ForwardRef('ManagedClusterStorageProfileDiskCSIDriver', module='types')
        key "fileCSIDriver": ForwardRef('ManagedClusterStorageProfileFileCSIDriver', module='types')
        key "snapshotController": ForwardRef('ManagedClusterStorageProfileSnapshotController', module='types')
        blobCSIDriver: ManagedClusterStorageProfileBlobCSIDriver
        diskCSIDriver: ManagedClusterStorageProfileDiskCSIDriver
        fileCSIDriver: ManagedClusterStorageProfileFileCSIDriver
        snapshotController: ManagedClusterStorageProfileSnapshotController


    class azure.mgmt.containerservice.types.ManagedClusterStorageProfileBlobCSIDriver(TypedDict, total=False):
        key "enabled": bool
        enabled: bool


    class azure.mgmt.containerservice.types.ManagedClusterStorageProfileDiskCSIDriver(TypedDict, total=False):
        key "enabled": bool
        key "quickAttachDetach": ForwardRef('ManagedClusterStorageProfileDiskCSIDriverQuickAttachDetach', module='types')
        enabled: bool
        quickAttachDetach: ManagedClusterStorageProfileDiskCSIDriverQuickAttachDetach


    class azure.mgmt.containerservice.types.ManagedClusterStorageProfileDiskCSIDriverQuickAttachDetach(TypedDict, total=False):
        key "enabled": bool
        key "identity": ForwardRef('UserAssignedIdentity', module='types')
        enabled: bool
        identity: UserAssignedIdentity


    class azure.mgmt.containerservice.types.ManagedClusterStorageProfileFileCSIDriver(TypedDict, total=False):
        key "enabled": bool
        enabled: bool


    class azure.mgmt.containerservice.types.ManagedClusterStorageProfileSnapshotController(TypedDict, total=False):
        key "enabled": bool
        enabled: bool


    class azure.mgmt.containerservice.types.ManagedClusterWebAppRoutingGatewayAPIImplementations(TypedDict, total=False):
        key "appRoutingIstio": ForwardRef('ManagedClusterAppRoutingIstio', module='types')
        appRoutingIstio: ManagedClusterAppRoutingIstio


    class azure.mgmt.containerservice.types.ManagedClusterWindowsProfile(TypedDict, total=False):
        key "adminPassword": str
        key "adminUsername": Required[str]
        key "enableCSIProxy": bool
        key "gmsaProfile": ForwardRef('WindowsGmsaProfile', module='types')
        key "licenseType": Union[str, LicenseType]
        adminPassword: str
        adminUsername: str
        enableCSIProxy: bool
        gmsaProfile: WindowsGmsaProfile
        licenseType: Union[str, LicenseType]


    class azure.mgmt.containerservice.types.ManagedClusterWorkloadAutoScalerProfile(TypedDict, total=False):
        key "keda": ForwardRef('ManagedClusterWorkloadAutoScalerProfileKeda', module='types')
        key "verticalPodAutoscaler": ForwardRef('ManagedClusterWorkloadAutoScalerProfileVerticalPodAutoscaler', module='types')
        keda: ManagedClusterWorkloadAutoScalerProfileKeda
        verticalPodAutoscaler: ManagedClusterWorkloadAutoScalerProfileVerticalPodAutoscaler


    class azure.mgmt.containerservice.types.ManagedClusterWorkloadAutoScalerProfileKeda(TypedDict, total=False):
        key "enabled": Required[bool]
        enabled: bool


    class azure.mgmt.containerservice.types.ManagedClusterWorkloadAutoScalerProfileVerticalPodAutoscaler(TypedDict, total=False):
        key "addonAutoscaling": Union[str, AddonAutoscaling]
        key "enabled": Required[bool]
        addonAutoscaling: Union[str, AddonAutoscaling]
        enabled: bool


    class azure.mgmt.containerservice.types.ManagedNamespace(TrackedResource, total=False):
        key "eTag": str
        key "id": str
        key "location": Required[str]
        key "name": str
        key "properties": ForwardRef('NamespaceProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        eTag: str
        id: str
        location: str
        name: str
        properties: NamespaceProperties
        systemData: SystemData
        tags: dict[str, str]
        type: str


    class azure.mgmt.containerservice.types.ManagedServiceIdentityUserAssignedIdentitiesValue(TypedDict, total=False):
        key "clientId": str
        key "principalId": str
        clientId: str
        principalId: str


    class azure.mgmt.containerservice.types.ManualScaleProfile(TypedDict, total=False):
        key "count": int
        key "size": str
        count: int
        size: str


    class azure.mgmt.containerservice.types.MeshMembership(ProxyResource, total=False):
        key "eTag": str
        key "id": str
        key "managedBy": str
        key "name": str
        key "properties": ForwardRef('MeshMembershipProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        eTag: str
        id: str
        managedBy: str
        name: str
        properties: MeshMembershipProperties
        systemData: SystemData
        type: str


    class azure.mgmt.containerservice.types.MeshMembershipPrivateConnectProfile(TypedDict, total=False):
        key "privateIpAddress": str
        key "subnetResourceId": str
        privateIpAddress: str
        subnetResourceId: str


    class azure.mgmt.containerservice.types.MeshMembershipProperties(TypedDict, total=False):
        key "managedMeshID": Required[str]
        key "privateConnectProfile": ForwardRef('MeshMembershipPrivateConnectProfile', module='types')
        key "provisioningState": Union[str, MeshMembershipProvisioningState]
        managedMeshID: str
        privateConnectProfile: MeshMembershipPrivateConnectProfile
        provisioningState: Union[str, MeshMembershipProvisioningState]


    class azure.mgmt.containerservice.types.NamespaceProperties(TypedDict, total=False):
        key "adoptionPolicy": Union[str, AdoptionPolicy]
        key "defaultNetworkPolicy": ForwardRef('NetworkPolicies', module='types')
        key "defaultResourceQuota": ForwardRef('ResourceQuota', module='types')
        key "deletePolicy": Union[str, DeletePolicy]
        key "portalFqdn": str
        key "provisioningState": Union[str, NamespaceProvisioningState]
        adoptionPolicy: Union[str, AdoptionPolicy]
        annotations: dict[str, str]
        defaultNetworkPolicy: NetworkPolicies
        defaultResourceQuota: ResourceQuota
        deletePolicy: Union[str, DeletePolicy]
        labels: dict[str, str]
        portalFqdn: str
        provisioningState: Union[str, NamespaceProvisioningState]


    class azure.mgmt.containerservice.types.NetworkPolicies(TypedDict, total=False):
        key "egress": Union[str, PolicyRule]
        key "ingress": Union[str, PolicyRule]
        egress: Union[str, PolicyRule]
        ingress: Union[str, PolicyRule]


    class azure.mgmt.containerservice.types.NetworkProfileForSnapshot(TypedDict, total=False):
        key "loadBalancerSku": Union[str, LoadBalancerSku]
        key "networkMode": Union[str, NetworkMode]
        key "networkPlugin": Union[str, NetworkPlugin]
        key "networkPluginMode": Union[str, NetworkPluginMode]
        key "networkPolicy": Union[str, NetworkPolicy]
        loadBalancerSku: Union[str, LoadBalancerSku]
        networkMode: Union[str, NetworkMode]
        networkPlugin: Union[str, NetworkPlugin]
        networkPluginMode: Union[str, NetworkPluginMode]
        networkPolicy: Union[str, NetworkPolicy]


    class azure.mgmt.containerservice.types.NodeDisruptionProfile(TypedDict, total=False):
        key "nodeDisruptionPolicy": Union[str, NodeDisruptionPolicy]
        nodeDisruptionPolicy: Union[str, NodeDisruptionPolicy]


    class azure.mgmt.containerservice.types.NodeImageGenerateUpgradeInsightsContent(TypedDict, total=False):
        key "agentPoolName": Required[str]
        key "targetNodeImageVersion": str
        key "upgradeType": Required[Literal[UpgradeType.NODE_IMAGE]]
        agentPoolName: str
        targetNodeImageVersion: str
        upgradeType: Literal[UpgradeType.NODE_IMAGE]


    class azure.mgmt.containerservice.types.NvidiaGPUProfile(TypedDict, total=False):
        key "driverMode": Union[str, NvidiaDriverMode]
        key "managementMode": Union[str, ManagementMode]
        key "migStrategy": Union[str, MigStrategy]
        driverMode: Union[str, NvidiaDriverMode]
        managementMode: Union[str, ManagementMode]
        migProfiles: list[Union[str, GPUInstanceProfile]]
        migStrategy: Union[str, MigStrategy]


    class azure.mgmt.containerservice.types.PortRange(TypedDict, total=False):
        key "portEnd": int
        key "portStart": int
        key "protocol": Union[str, Protocol]
        portEnd: int
        portStart: int
        protocol: Union[str, Protocol]


    class azure.mgmt.containerservice.types.PowerState(TypedDict, total=False):
        key "code": Union[str, Code]
        code: Union[str, Code]


    class azure.mgmt.containerservice.types.PreparedImageSpecificationProfile(TypedDict, total=False):
        key "preparedImageSpecificationId": str
        preparedImageSpecificationId: str


    class azure.mgmt.containerservice.types.PrivateEndpoint(TypedDict, total=False):
        key "id": str
        id: str


    class azure.mgmt.containerservice.types.PrivateEndpointConnection(ProxyResource, total=False):
        key "id": str
        key "name": str
        key "properties": ForwardRef('PrivateEndpointConnectionProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        properties: PrivateEndpointConnectionProperties
        systemData: SystemData
        type: str


    class azure.mgmt.containerservice.types.PrivateEndpointConnectionProperties(TypedDict, total=False):
        key "privateEndpoint": ForwardRef('PrivateEndpoint', module='types')
        key "privateLinkServiceConnectionState": Required[PrivateLinkServiceConnectionState]
        key "provisioningState": Union[str, PrivateEndpointConnectionProvisioningState]
        privateEndpoint: PrivateEndpoint
        privateLinkServiceConnectionState: PrivateLinkServiceConnectionState
        provisioningState: Union[str, PrivateEndpointConnectionProvisioningState]


    class azure.mgmt.containerservice.types.PrivateLinkResource(TypedDict, total=False):
        key "groupId": str
        key "id": str
        key "name": str
        key "privateLinkServiceID": str
        key "type": str
        groupId: str
        id: str
        name: str
        privateLinkServiceID: str
        requiredMembers: list[str]
        type: str


    class azure.mgmt.containerservice.types.PrivateLinkServiceConnectionState(TypedDict, total=False):
        key "description": str
        key "status": Union[str, ConnectionStatus]
        description: str
        status: Union[str, ConnectionStatus]


    class azure.mgmt.containerservice.types.ProxyResource(Resource, total=False):
        key "id": str
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        systemData: SystemData
        type: str


    class azure.mgmt.containerservice.types.RebalanceLoadBalancersRequestBody(TypedDict, total=False):
        loadBalancerNames: list[str]


    class azure.mgmt.containerservice.types.RelativeMonthlySchedule(TypedDict, total=False):
        key "dayOfWeek": Required[Union[str, WeekDay]]
        key "intervalMonths": Required[int]
        key "weekIndex": Required[Union[str, Type]]
        dayOfWeek: Union[str, WeekDay]
        intervalMonths: int
        weekIndex: Union[str, Type]


    class azure.mgmt.containerservice.types.Resource(TypedDict, total=False):
        key "id": str
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        systemData: SystemData
        type: str


    class azure.mgmt.containerservice.types.ResourceQuota(TypedDict, total=False):
        key "cpuLimit": str
        key "cpuRequest": str
        key "memoryLimit": str
        key "memoryRequest": str
        cpuLimit: str
        cpuRequest: str
        memoryLimit: str
        memoryRequest: str


    class azure.mgmt.containerservice.types.ResourceReference(TypedDict, total=False):
        key "id": str
        id: str


    class azure.mgmt.containerservice.types.RunCommandRequest(TypedDict, total=False):
        key "clusterToken": str
        key "command": Required[str]
        key "context": str
        clusterToken: str
        command: str
        context: str


    class azure.mgmt.containerservice.types.ScaleProfile(TypedDict, total=False):
        autoscale: list[AutoScaleProfile]
        manual: list[ManualScaleProfile]


    class azure.mgmt.containerservice.types.Schedule(TypedDict, total=False):
        key "absoluteMonthly": ForwardRef('AbsoluteMonthlySchedule', module='types')
        key "daily": ForwardRef('DailySchedule', module='types')
        key "relativeMonthly": ForwardRef('RelativeMonthlySchedule', module='types')
        key "weekly": ForwardRef('WeeklySchedule', module='types')
        absoluteMonthly: AbsoluteMonthlySchedule
        daily: DailySchedule
        relativeMonthly: RelativeMonthlySchedule
        weekly: WeeklySchedule


    class azure.mgmt.containerservice.types.SchedulerInstanceProfile(TypedDict, total=False):
        key "schedulerConfigMode": Union[str, SchedulerConfigMode]
        schedulerConfigMode: Union[str, SchedulerConfigMode]


    class azure.mgmt.containerservice.types.SchedulerProfile(TypedDict, total=False):
        key "upstream": ForwardRef('SchedulerInstanceProfile', module='types')
        upstream: SchedulerInstanceProfile


    class azure.mgmt.containerservice.types.ServiceAccountImagePullProfile(TypedDict, total=False):
        key "defaultManagedIdentityId": str
        key "enabled": bool
        defaultManagedIdentityId: str
        enabled: bool


    class azure.mgmt.containerservice.types.ServiceMeshProfile(TypedDict, total=False):
        key "istio": ForwardRef('IstioServiceMesh', module='types')
        key "mode": Required[Union[str, ServiceMeshMode]]
        istio: IstioServiceMesh
        mode: Union[str, ServiceMeshMode]


    class azure.mgmt.containerservice.types.Snapshot(TrackedResource, total=False):
        key "id": str
        key "location": Required[str]
        key "name": str
        key "properties": ForwardRef('SnapshotProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        location: str
        name: str
        properties: SnapshotProperties
        systemData: SystemData
        tags: dict[str, str]
        type: str


    class azure.mgmt.containerservice.types.SnapshotProperties(TypedDict, total=False):
        key "creationData": ForwardRef('CreationData', module='types')
        key "enableFIPS": bool
        key "kubernetesVersion": str
        key "nodeImageVersion": str
        key "osSku": Union[str, OSSKU]
        key "osType": Union[str, OSType]
        key "snapshotType": Union[str, SnapshotType]
        key "vmSize": str
        creationData: CreationData
        enableFIPS: bool
        kubernetesVersion: str
        nodeImageVersion: str
        osSku: Union[str, OSSKU]
        osType: Union[str, OSType]
        snapshotType: Union[str, SnapshotType]
        vmSize: str


    class azure.mgmt.containerservice.types.SoftEvictionGracePeriod(TypedDict, total=False):
        key "memoryAvailable": str
        key "nodeFsAvailable": str
        key "nodeFsInodesFree": str
        memoryAvailable: str
        nodeFsAvailable: str
        nodeFsInodesFree: str


    class azure.mgmt.containerservice.types.SoftEvictionThreshold(TypedDict, total=False):
        key "memoryAvailable": str
        key "nodeFsAvailable": str
        key "nodeFsInodesFree": str
        memoryAvailable: str
        nodeFsAvailable: str
        nodeFsInodesFree: str


    class azure.mgmt.containerservice.types.SysctlConfig(TypedDict, total=False):
        key "fsAioMaxNr": int
        key "fsFileMax": int
        key "fsInotifyMaxUserWatches": int
        key "fsNrOpen": int
        key "kernelThreadsMax": int
        key "netCoreNetdevMaxBacklog": int
        key "netCoreOptmemMax": int
        key "netCoreRmemDefault": int
        key "netCoreRmemMax": int
        key "netCoreSomaxconn": int
        key "netCoreWmemDefault": int
        key "netCoreWmemMax": int
        key "netIpv4IpLocalPortRange": str
        key "netIpv4NeighDefaultGcThresh1": int
        key "netIpv4NeighDefaultGcThresh2": int
        key "netIpv4NeighDefaultGcThresh3": int
        key "netIpv4TcpFinTimeout": int
        key "netIpv4TcpKeepaliveProbes": int
        key "netIpv4TcpKeepaliveTime": int
        key "netIpv4TcpMaxSynBacklog": int
        key "netIpv4TcpMaxTwBuckets": int
        key "netIpv4TcpTwReuse": bool
        key "netIpv4TcpkeepaliveIntvl": int
        key "netNetfilterNfConntrackBuckets": int
        key "netNetfilterNfConntrackMax": int
        key "vmMaxMapCount": int
        key "vmSwappiness": int
        key "vmVfsCachePressure": int
        fsAioMaxNr: int
        fsFileMax: int
        fsInotifyMaxUserWatches: int
        fsNrOpen: int
        kernelThreadsMax: int
        netCoreNetdevMaxBacklog: int
        netCoreOptmemMax: int
        netCoreRmemDefault: int
        netCoreRmemMax: int
        netCoreSomaxconn: int
        netCoreWmemDefault: int
        netCoreWmemMax: int
        netIpv4IpLocalPortRange: str
        netIpv4NeighDefaultGcThresh1: int
        netIpv4NeighDefaultGcThresh2: int
        netIpv4NeighDefaultGcThresh3: int
        netIpv4TcpFinTimeout: int
        netIpv4TcpKeepaliveProbes: int
        netIpv4TcpKeepaliveTime: int
        netIpv4TcpMaxSynBacklog: int
        netIpv4TcpMaxTwBuckets: int
        netIpv4TcpTwReuse: bool
        netIpv4TcpkeepaliveIntvl: int
        netNetfilterNfConntrackBuckets: int
        netNetfilterNfConntrackMax: int
        vmMaxMapCount: int
        vmSwappiness: int
        vmVfsCachePressure: int


    class azure.mgmt.containerservice.types.SystemData(TypedDict, total=False):
        key "createdAt": str
        key "createdBy": str
        key "createdByType": Union[str, CreatedByType]
        key "lastModifiedAt": str
        key "lastModifiedBy": str
        key "lastModifiedByType": Union[str, CreatedByType]
        createdAt: str
        createdBy: str
        createdByType: Union[str, CreatedByType]
        lastModifiedAt: str
        lastModifiedBy: str
        lastModifiedByType: Union[str, CreatedByType]


    class azure.mgmt.containerservice.types.TagsObject(TypedDict, total=False):
        tags: dict[str, str]


    class azure.mgmt.containerservice.types.TimeInWeek(TypedDict, total=False):
        key "day": Union[str, WeekDay]
        day: Union[str, WeekDay]
        hourSlots: list[int]


    class azure.mgmt.containerservice.types.TimeSpan(TypedDict, total=False):
        key "end": str
        key "start": str
        end: str
        start: str


    class azure.mgmt.containerservice.types.TrackedResource(Resource, total=False):
        key "id": str
        key "location": Required[str]
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        location: str
        name: str
        systemData: SystemData
        tags: dict[str, str]
        type: str


    class azure.mgmt.containerservice.types.TrustedAccessRoleBinding(ProxyResource, total=False):
        key "id": str
        key "name": str
        key "properties": Required[TrustedAccessRoleBindingProperties]
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        properties: TrustedAccessRoleBindingProperties
        systemData: SystemData
        type: str


    class azure.mgmt.containerservice.types.TrustedAccessRoleBindingProperties(TypedDict, total=False):
        key "provisioningState": Union[str, TrustedAccessRoleBindingProvisioningState]
        key "roles": Required[list[str]]
        key "sourceResourceId": Required[str]
        provisioningState: Union[str, TrustedAccessRoleBindingProvisioningState]
        roles: list[str]
        sourceResourceId: str


    class azure.mgmt.containerservice.types.UpgradeGateSettings(TypedDict, total=False):
        key "enabled": bool
        enabled: bool


    class azure.mgmt.containerservice.types.UpgradeOverrideSettings(TypedDict, total=False):
        key "forceUpgrade": bool
        key "until": str
        forceUpgrade: bool
        until: str


    class azure.mgmt.containerservice.types.UpgradeType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGENT_POOL = "AgentPool"
        CONTROL_PLANE = "ControlPlane"
        CONTROL_PLANE_AND_AGENT_POOLS = "ControlPlaneAndAgentPools"
        NODE_IMAGE = "NodeImage"


    class azure.mgmt.containerservice.types.UserAssignedIdentity(TypedDict, total=False):
        key "clientId": str
        key "objectId": str
        key "resourceId": str
        clientId: str
        objectId: str
        resourceId: str


    class azure.mgmt.containerservice.types.VirtualMachineNodes(TypedDict, total=False):
        key "count": int
        key "size": str
        count: int
        size: str


    class azure.mgmt.containerservice.types.VirtualMachinesProfile(TypedDict, total=False):
        key "scale": ForwardRef('ScaleProfile', module='types')
        scale: ScaleProfile


    class azure.mgmt.containerservice.types.WeeklySchedule(TypedDict, total=False):
        key "dayOfWeek": Required[Union[str, WeekDay]]
        key "intervalWeeks": Required[int]
        dayOfWeek: Union[str, WeekDay]
        intervalWeeks: int


    class azure.mgmt.containerservice.types.WindowsGmsaProfile(TypedDict, total=False):
        key "dnsServer": str
        key "enabled": bool
        key "rootDomainName": str
        dnsServer: str
        enabled: bool
        rootDomainName: str


```