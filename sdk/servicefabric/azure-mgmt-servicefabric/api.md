```py
namespace azure.mgmt.servicefabric

    class azure.mgmt.servicefabric.ServiceFabricManagementClient: implements ContextManager 
        application_type_versions: ApplicationTypeVersionsOperations
        application_types: ApplicationTypesOperations
        applications: ApplicationsOperations
        cluster_versions: ClusterVersionsOperations
        clusters: ClustersOperations
        operations: Operations
        services: ServicesOperations
        unsupported_vm_sizes: UnsupportedVmSizesOperations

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


namespace azure.mgmt.servicefabric.aio

    class azure.mgmt.servicefabric.aio.ServiceFabricManagementClient: implements AsyncContextManager 
        application_type_versions: ApplicationTypeVersionsOperations
        application_types: ApplicationTypesOperations
        applications: ApplicationsOperations
        cluster_versions: ClusterVersionsOperations
        clusters: ClustersOperations
        operations: Operations
        services: ServicesOperations
        unsupported_vm_sizes: UnsupportedVmSizesOperations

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


namespace azure.mgmt.servicefabric.aio.operations

    class azure.mgmt.servicefabric.aio.operations.ApplicationTypeVersionsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_type_name: str, 
                version: str, 
                parameters: ApplicationTypeVersionResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ApplicationTypeVersionResource]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_type_name: str, 
                version: str, 
                parameters: ApplicationTypeVersionResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ApplicationTypeVersionResource]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_type_name: str, 
                version: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ApplicationTypeVersionResource]: ...

        @distributed_trace_async
        async def begin_delete(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_type_name: str, 
                version: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_type_name: str, 
                version: str, 
                **kwargs: Any
            ) -> ApplicationTypeVersionResource: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_type_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[ApplicationTypeVersionResource]: ...


    class azure.mgmt.servicefabric.aio.operations.ApplicationTypesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def begin_delete(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_type_name: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @overload
        async def create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_type_name: str, 
                parameters: ApplicationTypeResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ApplicationTypeResource: ...

        @overload
        async def create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_type_name: str, 
                parameters: ApplicationTypeResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ApplicationTypeResource: ...

        @overload
        async def create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_type_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ApplicationTypeResource: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_type_name: str, 
                **kwargs: Any
            ) -> ApplicationTypeResource: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[ApplicationTypeResource]: ...


    class azure.mgmt.servicefabric.aio.operations.ApplicationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                parameters: ApplicationResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ApplicationResource]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                parameters: ApplicationResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ApplicationResource]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ApplicationResource]: ...

        @distributed_trace_async
        async def begin_delete(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @overload
        async def begin_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                parameters: ApplicationResourceUpdate, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ApplicationResource]: ...

        @overload
        async def begin_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                parameters: ApplicationResourceUpdate, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ApplicationResource]: ...

        @overload
        async def begin_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ApplicationResource]: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                **kwargs: Any
            ) -> ApplicationResource: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[ApplicationResource]: ...


    class azure.mgmt.servicefabric.aio.operations.ClusterVersionsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                location: str, 
                cluster_version: str, 
                **kwargs: Any
            ) -> ClusterCodeVersionsListResult: ...

        @distributed_trace_async
        async def get_by_environment(
                self, 
                location: str, 
                environment: Union[str, ClusterVersionsEnvironment], 
                cluster_version: str, 
                **kwargs: Any
            ) -> ClusterCodeVersionsListResult: ...

        @distributed_trace_async
        async def list(
                self, 
                location: str, 
                **kwargs: Any
            ) -> ClusterCodeVersionsListResult: ...

        @distributed_trace_async
        async def list_by_environment(
                self, 
                location: str, 
                environment: Union[str, ClusterVersionsEnvironment], 
                **kwargs: Any
            ) -> ClusterCodeVersionsListResult: ...


    class azure.mgmt.servicefabric.aio.operations.ClustersOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                parameters: Cluster, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[Cluster]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                parameters: Cluster, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[Cluster]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[Cluster]: ...

        @overload
        async def begin_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                parameters: ClusterUpdateParameters, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[Cluster]: ...

        @overload
        async def begin_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                parameters: ClusterUpdateParameters, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[Cluster]: ...

        @overload
        async def begin_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[Cluster]: ...

        @distributed_trace_async
        async def delete(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                **kwargs: Any
            ) -> Cluster: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> AsyncItemPaged[Cluster]: ...

        @distributed_trace
        def list_by_resource_group(
                self, 
                resource_group_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[Cluster]: ...

        @overload
        async def list_upgradable_versions(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                versions_description: Optional[UpgradableVersionsDescription] = None, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UpgradableVersionPathResult: ...

        @overload
        async def list_upgradable_versions(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                versions_description: Optional[UpgradableVersionsDescription] = None, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UpgradableVersionPathResult: ...

        @overload
        async def list_upgradable_versions(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                versions_description: Optional[IO[bytes]] = None, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UpgradableVersionPathResult: ...


    class azure.mgmt.servicefabric.aio.operations.Operations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> AsyncItemPaged[OperationResult]: ...


    class azure.mgmt.servicefabric.aio.operations.ServicesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                service_name: str, 
                parameters: ServiceResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ServiceResource]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                service_name: str, 
                parameters: ServiceResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ServiceResource]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                service_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ServiceResource]: ...

        @distributed_trace_async
        async def begin_delete(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                service_name: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @overload
        async def begin_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                service_name: str, 
                parameters: ServiceResourceUpdate, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ServiceResource]: ...

        @overload
        async def begin_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                service_name: str, 
                parameters: ServiceResourceUpdate, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ServiceResource]: ...

        @overload
        async def begin_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                service_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ServiceResource]: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                service_name: str, 
                **kwargs: Any
            ) -> ServiceResource: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[ServiceResource]: ...


    class azure.mgmt.servicefabric.aio.operations.UnsupportedVmSizesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                location: str, 
                vm_size: str, 
                **kwargs: Any
            ) -> VMSizeResource: ...

        @distributed_trace
        def list(
                self, 
                location: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[VMSizeResource]: ...


namespace azure.mgmt.servicefabric.models

    class azure.mgmt.servicefabric.models.AddOnFeatures(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BACKUP_RESTORE_SERVICE = "BackupRestoreService"
        DNS_SERVICE = "DnsService"
        REPAIR_MANAGER = "RepairManager"
        RESOURCE_MONITOR_SERVICE = "ResourceMonitorService"


    class azure.mgmt.servicefabric.models.ApplicationDeltaHealthPolicy(_Model):
        default_service_type_delta_health_policy: Optional[ServiceTypeDeltaHealthPolicy]
        service_type_delta_health_policies: Optional[dict[str, ServiceTypeDeltaHealthPolicy]]

        @overload
        def __init__(
                self, 
                *, 
                default_service_type_delta_health_policy: Optional[ServiceTypeDeltaHealthPolicy] = ..., 
                service_type_delta_health_policies: Optional[dict[str, ServiceTypeDeltaHealthPolicy]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ApplicationHealthPolicy(_Model):
        default_service_type_health_policy: Optional[ServiceTypeHealthPolicy]
        service_type_health_policies: Optional[dict[str, ServiceTypeHealthPolicy]]

        @overload
        def __init__(
                self, 
                *, 
                default_service_type_health_policy: Optional[ServiceTypeHealthPolicy] = ..., 
                service_type_health_policies: Optional[dict[str, ServiceTypeHealthPolicy]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ApplicationMetricDescription(_Model):
        maximum_capacity: Optional[int]
        name: Optional[str]
        reservation_capacity: Optional[int]
        total_application_capacity: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                maximum_capacity: Optional[int] = ..., 
                name: Optional[str] = ..., 
                reservation_capacity: Optional[int] = ..., 
                total_application_capacity: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ApplicationResource(ArmProxyResource):
        etag: Optional[str]
        id: str
        identity: Optional[ManagedIdentity]
        location: Optional[str]
        name: str
        properties: Optional[ApplicationResourceProperties]
        system_data: SystemData
        tags: Optional[dict[str, str]]
        type: str

        def __getattr__(self, name: str) -> Any: ...

        @overload
        def __init__(
                self, 
                *, 
                identity: Optional[ManagedIdentity] = ..., 
                location: Optional[str] = ..., 
                properties: Optional[ApplicationResourceProperties] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...

        def __setattr__(
                self, 
                key: str, 
                value: Any
            ) -> None: ...


    class azure.mgmt.servicefabric.models.ApplicationResourceProperties(ApplicationResourceUpdateProperties):
        managed_identities: list[ApplicationUserAssignedIdentity]
        maximum_nodes: int
        metrics: list[ApplicationMetricDescription]
        minimum_nodes: int
        parameters: dict[str, str]
        provisioning_state: Optional[str]
        remove_application_capacity: bool
        type_name: Optional[str]
        type_version: str
        upgrade_policy: ApplicationUpgradePolicy

        @overload
        def __init__(
                self, 
                *, 
                managed_identities: Optional[list[ApplicationUserAssignedIdentity]] = ..., 
                maximum_nodes: Optional[int] = ..., 
                metrics: Optional[list[ApplicationMetricDescription]] = ..., 
                minimum_nodes: Optional[int] = ..., 
                parameters: Optional[dict[str, str]] = ..., 
                remove_application_capacity: Optional[bool] = ..., 
                type_name: Optional[str] = ..., 
                type_version: Optional[str] = ..., 
                upgrade_policy: Optional[ApplicationUpgradePolicy] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ApplicationResourceUpdate(PatchProxyResource):
        etag: str
        id: str
        location: str
        name: str
        properties: Optional[ApplicationResourceUpdateProperties]
        system_data: SystemData
        tags: dict[str, str]
        type: str

        def __getattr__(self, name: str) -> Any: ...

        @overload
        def __init__(
                self, 
                *, 
                location: Optional[str] = ..., 
                properties: Optional[ApplicationResourceUpdateProperties] = ..., 
                system_data: Optional[SystemData] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...

        def __setattr__(
                self, 
                key: str, 
                value: Any
            ) -> None: ...


    class azure.mgmt.servicefabric.models.ApplicationResourceUpdateProperties(_Model):
        managed_identities: Optional[list[ApplicationUserAssignedIdentity]]
        maximum_nodes: Optional[int]
        metrics: Optional[list[ApplicationMetricDescription]]
        minimum_nodes: Optional[int]
        parameters: Optional[dict[str, str]]
        remove_application_capacity: Optional[bool]
        type_version: Optional[str]
        upgrade_policy: Optional[ApplicationUpgradePolicy]

        @overload
        def __init__(
                self, 
                *, 
                managed_identities: Optional[list[ApplicationUserAssignedIdentity]] = ..., 
                maximum_nodes: Optional[int] = ..., 
                metrics: Optional[list[ApplicationMetricDescription]] = ..., 
                minimum_nodes: Optional[int] = ..., 
                parameters: Optional[dict[str, str]] = ..., 
                remove_application_capacity: Optional[bool] = ..., 
                type_version: Optional[str] = ..., 
                upgrade_policy: Optional[ApplicationUpgradePolicy] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ApplicationTypeResource(ArmProxyResource):
        etag: Optional[str]
        id: str
        location: Optional[str]
        name: str
        properties: Optional[ApplicationTypeResourceProperties]
        system_data: SystemData
        tags: Optional[dict[str, str]]
        type: str

        def __getattr__(self, name: str) -> Any: ...

        @overload
        def __init__(
                self, 
                *, 
                location: Optional[str] = ..., 
                properties: Optional[ApplicationTypeResourceProperties] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...

        def __setattr__(
                self, 
                key: str, 
                value: Any
            ) -> None: ...


    class azure.mgmt.servicefabric.models.ApplicationTypeResourceProperties(_Model):
        provisioning_state: Optional[str]


    class azure.mgmt.servicefabric.models.ApplicationTypeVersionResource(ArmProxyResource):
        etag: Optional[str]
        id: str
        location: Optional[str]
        name: str
        properties: Optional[ApplicationTypeVersionResourceProperties]
        system_data: SystemData
        tags: Optional[dict[str, str]]
        type: str

        def __getattr__(self, name: str) -> Any: ...

        @overload
        def __init__(
                self, 
                *, 
                location: Optional[str] = ..., 
                properties: Optional[ApplicationTypeVersionResourceProperties] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...

        def __setattr__(
                self, 
                key: str, 
                value: Any
            ) -> None: ...


    class azure.mgmt.servicefabric.models.ApplicationTypeVersionResourceProperties(_Model):
        app_package_url: str
        default_parameter_list: Optional[dict[str, str]]
        provisioning_state: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                app_package_url: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ApplicationTypeVersionsCleanupPolicy(_Model):
        max_unused_versions_to_keep: int

        @overload
        def __init__(
                self, 
                *, 
                max_unused_versions_to_keep: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ApplicationUpgradePolicy(_Model):
        application_health_policy: Optional[ArmApplicationHealthPolicy]
        force_restart: Optional[bool]
        recreate_application: Optional[bool]
        rolling_upgrade_monitoring_policy: Optional[ArmRollingUpgradeMonitoringPolicy]
        upgrade_mode: Optional[Union[str, RollingUpgradeMode]]
        upgrade_replica_set_check_timeout: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                application_health_policy: Optional[ArmApplicationHealthPolicy] = ..., 
                force_restart: Optional[bool] = ..., 
                recreate_application: Optional[bool] = ..., 
                rolling_upgrade_monitoring_policy: Optional[ArmRollingUpgradeMonitoringPolicy] = ..., 
                upgrade_mode: Optional[Union[str, RollingUpgradeMode]] = ..., 
                upgrade_replica_set_check_timeout: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ApplicationUserAssignedIdentity(_Model):
        name: str
        principal_id: str

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                principal_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ArmApplicationHealthPolicy(_Model):
        consider_warning_as_error: Optional[bool]
        default_service_type_health_policy: Optional[ArmServiceTypeHealthPolicy]
        max_percent_unhealthy_deployed_applications: Optional[int]
        service_type_health_policy_map: Optional[dict[str, ArmServiceTypeHealthPolicy]]

        @overload
        def __init__(
                self, 
                *, 
                consider_warning_as_error: Optional[bool] = ..., 
                default_service_type_health_policy: Optional[ArmServiceTypeHealthPolicy] = ..., 
                max_percent_unhealthy_deployed_applications: Optional[int] = ..., 
                service_type_health_policy_map: Optional[dict[str, ArmServiceTypeHealthPolicy]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ArmProxyResource(Resource):
        id: str
        name: str
        system_data: SystemData
        type: str


    class azure.mgmt.servicefabric.models.ArmRollingUpgradeMonitoringPolicy(_Model):
        failure_action: Optional[Union[str, ArmUpgradeFailureAction]]
        health_check_retry_timeout: Optional[str]
        health_check_stable_duration: Optional[str]
        health_check_wait_duration: Optional[str]
        upgrade_domain_timeout: Optional[str]
        upgrade_timeout: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                failure_action: Optional[Union[str, ArmUpgradeFailureAction]] = ..., 
                health_check_retry_timeout: Optional[str] = ..., 
                health_check_stable_duration: Optional[str] = ..., 
                health_check_wait_duration: Optional[str] = ..., 
                upgrade_domain_timeout: Optional[str] = ..., 
                upgrade_timeout: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ArmServicePackageActivationMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EXCLUSIVE_PROCESS = "ExclusiveProcess"
        SHARED_PROCESS = "SharedProcess"


    class azure.mgmt.servicefabric.models.ArmServiceTypeHealthPolicy(_Model):
        max_percent_unhealthy_partitions_per_service: Optional[int]
        max_percent_unhealthy_replicas_per_partition: Optional[int]
        max_percent_unhealthy_services: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                max_percent_unhealthy_partitions_per_service: Optional[int] = ..., 
                max_percent_unhealthy_replicas_per_partition: Optional[int] = ..., 
                max_percent_unhealthy_services: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ArmUpgradeFailureAction(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MANUAL = "Manual"
        ROLLBACK = "Rollback"


    class azure.mgmt.servicefabric.models.AvailableOperationDisplay(_Model):
        description: Optional[str]
        operation: Optional[str]
        provider: Optional[str]
        resource: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                operation: Optional[str] = ..., 
                provider: Optional[str] = ..., 
                resource: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.AzureActiveDirectory(_Model):
        client_application: Optional[str]
        cluster_application: Optional[str]
        tenant_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                client_application: Optional[str] = ..., 
                cluster_application: Optional[str] = ..., 
                tenant_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.CertificateDescription(_Model):
        thumbprint: str
        thumbprint_secondary: Optional[str]
        x509_store_name: Optional[Union[str, StoreName]]

        @overload
        def __init__(
                self, 
                *, 
                thumbprint: str, 
                thumbprint_secondary: Optional[str] = ..., 
                x509_store_name: Optional[Union[str, StoreName]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ClientCertificateCommonName(_Model):
        certificate_common_name: str
        certificate_issuer_thumbprint: str
        is_admin: bool

        @overload
        def __init__(
                self, 
                *, 
                certificate_common_name: str, 
                certificate_issuer_thumbprint: str, 
                is_admin: bool
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ClientCertificateThumbprint(_Model):
        certificate_thumbprint: str
        is_admin: bool

        @overload
        def __init__(
                self, 
                *, 
                certificate_thumbprint: str, 
                is_admin: bool
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.Cluster(TrackedResource):
        etag: Optional[str]
        id: str
        location: str
        name: str
        properties: Optional[ClusterProperties]
        system_data: SystemData
        tags: dict[str, str]
        type: str

        def __getattr__(self, name: str) -> Any: ...

        @overload
        def __init__(
                self, 
                *, 
                location: str, 
                properties: Optional[ClusterProperties] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...

        def __setattr__(
                self, 
                key: str, 
                value: Any
            ) -> None: ...


    class azure.mgmt.servicefabric.models.ClusterCodeVersionsListResult(_Model):
        next_link: Optional[str]
        value: list[ClusterCodeVersionsResult]

        @overload
        def __init__(
                self, 
                *, 
                next_link: Optional[str] = ..., 
                value: list[ClusterCodeVersionsResult]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ClusterCodeVersionsResult(_Model):
        id: Optional[str]
        name: Optional[str]
        properties: Optional[ClusterVersionDetails]
        type: Optional[str]

        def __getattr__(self, name: str) -> Any: ...

        @overload
        def __init__(
                self, 
                *, 
                id: Optional[str] = ..., 
                name: Optional[str] = ..., 
                properties: Optional[ClusterVersionDetails] = ..., 
                type: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...

        def __setattr__(
                self, 
                key: str, 
                value: Any
            ) -> None: ...


    class azure.mgmt.servicefabric.models.ClusterEnvironment(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        LINUX = "Linux"
        WINDOWS = "Windows"


    class azure.mgmt.servicefabric.models.ClusterHealthPolicy(_Model):
        application_health_policies: Optional[dict[str, ApplicationHealthPolicy]]
        max_percent_unhealthy_applications: Optional[int]
        max_percent_unhealthy_nodes: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                application_health_policies: Optional[dict[str, ApplicationHealthPolicy]] = ..., 
                max_percent_unhealthy_applications: Optional[int] = ..., 
                max_percent_unhealthy_nodes: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ClusterProperties(_Model):
        add_on_features: Optional[list[Union[str, AddOnFeatures]]]
        application_type_versions_cleanup_policy: Optional[ApplicationTypeVersionsCleanupPolicy]
        available_cluster_versions: Optional[list[ClusterVersionDetails]]
        azure_active_directory: Optional[AzureActiveDirectory]
        certificate: Optional[CertificateDescription]
        certificate_common_names: Optional[ServerCertificateCommonNames]
        client_certificate_common_names: Optional[list[ClientCertificateCommonName]]
        client_certificate_thumbprints: Optional[list[ClientCertificateThumbprint]]
        cluster_code_version: Optional[str]
        cluster_endpoint: Optional[str]
        cluster_id: Optional[str]
        cluster_state: Optional[Union[str, ClusterState]]
        diagnostics_storage_account_config: Optional[DiagnosticsStorageAccountConfig]
        enable_http_gateway_exclusive_auth_mode: Optional[bool]
        event_store_service_enabled: Optional[bool]
        fabric_settings: Optional[list[SettingsSectionDescription]]
        infrastructure_service_manager: Optional[bool]
        management_endpoint: str
        node_types: list[NodeTypeDescription]
        notifications: Optional[list[Notification]]
        provisioning_state: Optional[Union[str, ProvisioningState]]
        reliability_level: Optional[Union[str, ReliabilityLevel]]
        reverse_proxy_certificate: Optional[CertificateDescription]
        reverse_proxy_certificate_common_names: Optional[ServerCertificateCommonNames]
        sf_zonal_upgrade_mode: Optional[Union[str, SfZonalUpgradeMode]]
        upgrade_description: Optional[ClusterUpgradePolicy]
        upgrade_mode: Optional[Union[str, UpgradeMode]]
        upgrade_pause_end_timestamp_utc: Optional[datetime]
        upgrade_pause_start_timestamp_utc: Optional[datetime]
        upgrade_wave: Optional[Union[str, ClusterUpgradeCadence]]
        vm_image: Optional[str]
        vmss_zonal_upgrade_mode: Optional[Union[str, VmssZonalUpgradeMode]]
        wave_upgrade_paused: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                add_on_features: Optional[list[Union[str, AddOnFeatures]]] = ..., 
                application_type_versions_cleanup_policy: Optional[ApplicationTypeVersionsCleanupPolicy] = ..., 
                azure_active_directory: Optional[AzureActiveDirectory] = ..., 
                certificate: Optional[CertificateDescription] = ..., 
                certificate_common_names: Optional[ServerCertificateCommonNames] = ..., 
                client_certificate_common_names: Optional[list[ClientCertificateCommonName]] = ..., 
                client_certificate_thumbprints: Optional[list[ClientCertificateThumbprint]] = ..., 
                cluster_code_version: Optional[str] = ..., 
                diagnostics_storage_account_config: Optional[DiagnosticsStorageAccountConfig] = ..., 
                enable_http_gateway_exclusive_auth_mode: Optional[bool] = ..., 
                event_store_service_enabled: Optional[bool] = ..., 
                fabric_settings: Optional[list[SettingsSectionDescription]] = ..., 
                infrastructure_service_manager: Optional[bool] = ..., 
                management_endpoint: str, 
                node_types: list[NodeTypeDescription], 
                notifications: Optional[list[Notification]] = ..., 
                reliability_level: Optional[Union[str, ReliabilityLevel]] = ..., 
                reverse_proxy_certificate: Optional[CertificateDescription] = ..., 
                reverse_proxy_certificate_common_names: Optional[ServerCertificateCommonNames] = ..., 
                sf_zonal_upgrade_mode: Optional[Union[str, SfZonalUpgradeMode]] = ..., 
                upgrade_description: Optional[ClusterUpgradePolicy] = ..., 
                upgrade_mode: Optional[Union[str, UpgradeMode]] = ..., 
                upgrade_pause_end_timestamp_utc: Optional[datetime] = ..., 
                upgrade_pause_start_timestamp_utc: Optional[datetime] = ..., 
                upgrade_wave: Optional[Union[str, ClusterUpgradeCadence]] = ..., 
                vm_image: Optional[str] = ..., 
                vmss_zonal_upgrade_mode: Optional[Union[str, VmssZonalUpgradeMode]] = ..., 
                wave_upgrade_paused: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ClusterPropertiesUpdateParameters(_Model):
        add_on_features: Optional[list[Union[str, AddOnFeatures]]]
        application_type_versions_cleanup_policy: Optional[ApplicationTypeVersionsCleanupPolicy]
        certificate: Optional[CertificateDescription]
        certificate_common_names: Optional[ServerCertificateCommonNames]
        client_certificate_common_names: Optional[list[ClientCertificateCommonName]]
        client_certificate_thumbprints: Optional[list[ClientCertificateThumbprint]]
        cluster_code_version: Optional[str]
        enable_http_gateway_exclusive_auth_mode: Optional[bool]
        event_store_service_enabled: Optional[bool]
        fabric_settings: Optional[list[SettingsSectionDescription]]
        infrastructure_service_manager: Optional[bool]
        node_types: Optional[list[NodeTypeDescription]]
        notifications: Optional[list[Notification]]
        reliability_level: Optional[Union[str, ReliabilityLevel]]
        reverse_proxy_certificate: Optional[CertificateDescription]
        sf_zonal_upgrade_mode: Optional[Union[str, SfZonalUpgradeMode]]
        upgrade_description: Optional[ClusterUpgradePolicy]
        upgrade_mode: Optional[Union[str, UpgradeMode]]
        upgrade_pause_end_timestamp_utc: Optional[datetime]
        upgrade_pause_start_timestamp_utc: Optional[datetime]
        upgrade_wave: Optional[Union[str, ClusterUpgradeCadence]]
        vmss_zonal_upgrade_mode: Optional[Union[str, VmssZonalUpgradeMode]]
        wave_upgrade_paused: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                add_on_features: Optional[list[Union[str, AddOnFeatures]]] = ..., 
                application_type_versions_cleanup_policy: Optional[ApplicationTypeVersionsCleanupPolicy] = ..., 
                certificate: Optional[CertificateDescription] = ..., 
                certificate_common_names: Optional[ServerCertificateCommonNames] = ..., 
                client_certificate_common_names: Optional[list[ClientCertificateCommonName]] = ..., 
                client_certificate_thumbprints: Optional[list[ClientCertificateThumbprint]] = ..., 
                cluster_code_version: Optional[str] = ..., 
                enable_http_gateway_exclusive_auth_mode: Optional[bool] = ..., 
                event_store_service_enabled: Optional[bool] = ..., 
                fabric_settings: Optional[list[SettingsSectionDescription]] = ..., 
                infrastructure_service_manager: Optional[bool] = ..., 
                node_types: Optional[list[NodeTypeDescription]] = ..., 
                notifications: Optional[list[Notification]] = ..., 
                reliability_level: Optional[Union[str, ReliabilityLevel]] = ..., 
                reverse_proxy_certificate: Optional[CertificateDescription] = ..., 
                sf_zonal_upgrade_mode: Optional[Union[str, SfZonalUpgradeMode]] = ..., 
                upgrade_description: Optional[ClusterUpgradePolicy] = ..., 
                upgrade_mode: Optional[Union[str, UpgradeMode]] = ..., 
                upgrade_pause_end_timestamp_utc: Optional[datetime] = ..., 
                upgrade_pause_start_timestamp_utc: Optional[datetime] = ..., 
                upgrade_wave: Optional[Union[str, ClusterUpgradeCadence]] = ..., 
                vmss_zonal_upgrade_mode: Optional[Union[str, VmssZonalUpgradeMode]] = ..., 
                wave_upgrade_paused: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ClusterState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTO_SCALE = "AutoScale"
        BASELINE_UPGRADE = "BaselineUpgrade"
        DEPLOYING = "Deploying"
        ENFORCING_CLUSTER_VERSION = "EnforcingClusterVersion"
        READY = "Ready"
        UPDATING_INFRASTRUCTURE = "UpdatingInfrastructure"
        UPDATING_USER_CERTIFICATE = "UpdatingUserCertificate"
        UPDATING_USER_CONFIGURATION = "UpdatingUserConfiguration"
        UPGRADE_SERVICE_UNREACHABLE = "UpgradeServiceUnreachable"
        WAITING_FOR_NODES = "WaitingForNodes"


    class azure.mgmt.servicefabric.models.ClusterUpdateParameters(_Model):
        properties: Optional[ClusterPropertiesUpdateParameters]
        tags: Optional[dict[str, str]]

        def __getattr__(self, name: str) -> Any: ...

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[ClusterPropertiesUpdateParameters] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...

        def __setattr__(
                self, 
                key: str, 
                value: Any
            ) -> None: ...


    class azure.mgmt.servicefabric.models.ClusterUpgradeCadence(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        WAVE0 = "Wave0"
        WAVE1 = "Wave1"
        WAVE2 = "Wave2"


    class azure.mgmt.servicefabric.models.ClusterUpgradeDeltaHealthPolicy(_Model):
        application_delta_health_policies: Optional[dict[str, ApplicationDeltaHealthPolicy]]
        max_percent_delta_unhealthy_applications: int
        max_percent_delta_unhealthy_nodes: int
        max_percent_upgrade_domain_delta_unhealthy_nodes: int

        @overload
        def __init__(
                self, 
                *, 
                application_delta_health_policies: Optional[dict[str, ApplicationDeltaHealthPolicy]] = ..., 
                max_percent_delta_unhealthy_applications: int, 
                max_percent_delta_unhealthy_nodes: int, 
                max_percent_upgrade_domain_delta_unhealthy_nodes: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ClusterUpgradePolicy(_Model):
        delta_health_policy: Optional[ClusterUpgradeDeltaHealthPolicy]
        force_restart: Optional[bool]
        health_check_retry_timeout: str
        health_check_stable_duration: str
        health_check_wait_duration: str
        health_policy: ClusterHealthPolicy
        upgrade_domain_timeout: str
        upgrade_replica_set_check_timeout: str
        upgrade_timeout: str

        @overload
        def __init__(
                self, 
                *, 
                delta_health_policy: Optional[ClusterUpgradeDeltaHealthPolicy] = ..., 
                force_restart: Optional[bool] = ..., 
                health_check_retry_timeout: str, 
                health_check_stable_duration: str, 
                health_check_wait_duration: str, 
                health_policy: ClusterHealthPolicy, 
                upgrade_domain_timeout: str, 
                upgrade_replica_set_check_timeout: str, 
                upgrade_timeout: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ClusterVersionDetails(_Model):
        code_version: Optional[str]
        environment: Optional[Union[str, ClusterEnvironment]]
        support_expiry_utc: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                code_version: Optional[str] = ..., 
                environment: Optional[Union[str, ClusterEnvironment]] = ..., 
                support_expiry_utc: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ClusterVersionsEnvironment(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        LINUX = "Linux"
        WINDOWS = "Windows"


    class azure.mgmt.servicefabric.models.CreatedByType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        APPLICATION = "Application"
        KEY = "Key"
        MANAGED_IDENTITY = "ManagedIdentity"
        USER = "User"


    class azure.mgmt.servicefabric.models.DiagnosticsStorageAccountConfig(_Model):
        blob_endpoint: str
        protected_account_key_name: str
        protected_account_key_name2: Optional[str]
        queue_endpoint: str
        storage_account_name: str
        table_endpoint: str

        @overload
        def __init__(
                self, 
                *, 
                blob_endpoint: str, 
                protected_account_key_name: str, 
                protected_account_key_name2: Optional[str] = ..., 
                queue_endpoint: str, 
                storage_account_name: str, 
                table_endpoint: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.DurabilityLevel(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BRONZE = "Bronze"
        GOLD = "Gold"
        SILVER = "Silver"


    class azure.mgmt.servicefabric.models.EndpointRangeDescription(_Model):
        end_port: int
        start_port: int

        @overload
        def __init__(
                self, 
                *, 
                end_port: int, 
                start_port: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ErrorModel(_Model):
        error: Optional[ErrorModelError]

        @overload
        def __init__(
                self, 
                *, 
                error: Optional[ErrorModelError] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ErrorModelError(_Model):
        code: Optional[str]
        message: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                code: Optional[str] = ..., 
                message: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ManagedIdentity(_Model):
        principal_id: Optional[str]
        tenant_id: Optional[str]
        type: Optional[Union[str, ManagedIdentityType]]
        user_assigned_identities: Optional[dict[str, UserAssignedIdentity]]

        @overload
        def __init__(
                self, 
                *, 
                type: Optional[Union[str, ManagedIdentityType]] = ..., 
                user_assigned_identities: Optional[dict[str, UserAssignedIdentity]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ManagedIdentityType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        NONE = "None"
        SYSTEM_ASSIGNED = "SystemAssigned"
        SYSTEM_ASSIGNED_USER_ASSIGNED = "SystemAssigned, UserAssigned"
        USER_ASSIGNED = "UserAssigned"


    class azure.mgmt.servicefabric.models.MoveCost(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        HIGH = "High"
        LOW = "Low"
        MEDIUM = "Medium"
        ZERO = "Zero"


    class azure.mgmt.servicefabric.models.NamedPartitionSchemeDescription(PartitionSchemeDescription, discriminator='Named'):
        count: int
        names: list[str]
        partition_scheme: Literal[PartitionScheme.NAMED]

        @overload
        def __init__(
                self, 
                *, 
                count: int, 
                names: list[str]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.NodeTypeDescription(_Model):
        application_ports: Optional[EndpointRangeDescription]
        capacities: Optional[dict[str, str]]
        client_connection_endpoint_port: int
        durability_level: Optional[Union[str, DurabilityLevel]]
        ephemeral_ports: Optional[EndpointRangeDescription]
        http_gateway_endpoint_port: int
        http_gateway_token_auth_endpoint_port: Optional[int]
        is_primary: bool
        is_stateless: Optional[bool]
        multiple_availability_zones: Optional[bool]
        name: str
        placement_properties: Optional[dict[str, str]]
        reverse_proxy_endpoint_port: Optional[int]
        vm_instance_count: int

        @overload
        def __init__(
                self, 
                *, 
                application_ports: Optional[EndpointRangeDescription] = ..., 
                capacities: Optional[dict[str, str]] = ..., 
                client_connection_endpoint_port: int, 
                durability_level: Optional[Union[str, DurabilityLevel]] = ..., 
                ephemeral_ports: Optional[EndpointRangeDescription] = ..., 
                http_gateway_endpoint_port: int, 
                http_gateway_token_auth_endpoint_port: Optional[int] = ..., 
                is_primary: bool, 
                is_stateless: Optional[bool] = ..., 
                multiple_availability_zones: Optional[bool] = ..., 
                name: str, 
                placement_properties: Optional[dict[str, str]] = ..., 
                reverse_proxy_endpoint_port: Optional[int] = ..., 
                vm_instance_count: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.Notification(_Model):
        is_enabled: bool
        notification_category: Union[str, NotificationCategory]
        notification_level: Union[str, NotificationLevel]
        notification_targets: list[NotificationTarget]

        @overload
        def __init__(
                self, 
                *, 
                is_enabled: bool, 
                notification_category: Union[str, NotificationCategory], 
                notification_level: Union[str, NotificationLevel], 
                notification_targets: list[NotificationTarget]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.NotificationCategory(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        WAVE_PROGRESS = "WaveProgress"


    class azure.mgmt.servicefabric.models.NotificationChannel(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EMAIL_SUBSCRIPTION = "EmailSubscription"
        EMAIL_USER = "EmailUser"


    class azure.mgmt.servicefabric.models.NotificationLevel(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ALL = "All"
        CRITICAL = "Critical"


    class azure.mgmt.servicefabric.models.NotificationTarget(_Model):
        notification_channel: Union[str, NotificationChannel]
        receivers: list[str]

        @overload
        def __init__(
                self, 
                *, 
                notification_channel: Union[str, NotificationChannel], 
                receivers: list[str]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.OperationResult(_Model):
        display: Optional[AvailableOperationDisplay]
        is_data_action: Optional[bool]
        name: Optional[str]
        next_link: Optional[str]
        origin: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                display: Optional[AvailableOperationDisplay] = ..., 
                is_data_action: Optional[bool] = ..., 
                name: Optional[str] = ..., 
                next_link: Optional[str] = ..., 
                origin: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.PartitionScheme(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INVALID = "Invalid"
        NAMED = "Named"
        SINGLETON = "Singleton"
        UNIFORM_INT64_RANGE = "UniformInt64Range"


    class azure.mgmt.servicefabric.models.PartitionSchemeDescription(_Model):
        partition_scheme: str

        @overload
        def __init__(
                self, 
                *, 
                partition_scheme: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.PatchProxyResource(_Model):
        etag: Optional[str]
        id: Optional[str]
        location: Optional[str]
        name: Optional[str]
        system_data: Optional[SystemData]
        tags: Optional[dict[str, str]]
        type: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                location: Optional[str] = ..., 
                system_data: Optional[SystemData] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ProvisioningState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CANCELED = "Canceled"
        FAILED = "Failed"
        SUCCEEDED = "Succeeded"
        UPDATING = "Updating"


    class azure.mgmt.servicefabric.models.ReliabilityLevel(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BRONZE = "Bronze"
        GOLD = "Gold"
        NONE = "None"
        PLATINUM = "Platinum"
        SILVER = "Silver"


    class azure.mgmt.servicefabric.models.Resource(_Model):
        id: Optional[str]
        name: Optional[str]
        system_data: Optional[SystemData]
        type: Optional[str]


    class azure.mgmt.servicefabric.models.RollingUpgradeMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INVALID = "Invalid"
        MONITORED = "Monitored"
        UNMONITORED_AUTO = "UnmonitoredAuto"
        UNMONITORED_MANUAL = "UnmonitoredManual"


    class azure.mgmt.servicefabric.models.ServerCertificateCommonName(_Model):
        certificate_common_name: str
        certificate_issuer_thumbprint: str

        @overload
        def __init__(
                self, 
                *, 
                certificate_common_name: str, 
                certificate_issuer_thumbprint: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ServerCertificateCommonNames(_Model):
        common_names: Optional[list[ServerCertificateCommonName]]
        x509_store_name: Optional[Union[str, StoreName]]

        @overload
        def __init__(
                self, 
                *, 
                common_names: Optional[list[ServerCertificateCommonName]] = ..., 
                x509_store_name: Optional[Union[str, StoreName]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ServiceCorrelationDescription(_Model):
        scheme: Union[str, ServiceCorrelationScheme]
        service_name: str

        @overload
        def __init__(
                self, 
                *, 
                scheme: Union[str, ServiceCorrelationScheme], 
                service_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ServiceCorrelationScheme(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AFFINITY = "Affinity"
        ALIGNED_AFFINITY = "AlignedAffinity"
        INVALID = "Invalid"
        NON_ALIGNED_AFFINITY = "NonAlignedAffinity"


    class azure.mgmt.servicefabric.models.ServiceKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INVALID = "Invalid"
        STATEFUL = "Stateful"
        STATELESS = "Stateless"


    class azure.mgmt.servicefabric.models.ServiceLoadMetricDescription(_Model):
        default_load: Optional[int]
        name: str
        primary_default_load: Optional[int]
        secondary_default_load: Optional[int]
        weight: Optional[Union[str, ServiceLoadMetricWeight]]

        @overload
        def __init__(
                self, 
                *, 
                default_load: Optional[int] = ..., 
                name: str, 
                primary_default_load: Optional[int] = ..., 
                secondary_default_load: Optional[int] = ..., 
                weight: Optional[Union[str, ServiceLoadMetricWeight]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ServiceLoadMetricWeight(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        HIGH = "High"
        LOW = "Low"
        MEDIUM = "Medium"
        ZERO = "Zero"


    class azure.mgmt.servicefabric.models.ServicePlacementPolicyDescription(_Model):
        type: Union[str, ServicePlacementPolicyType]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ServicePlacementPolicyType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INVALID = "Invalid"
        INVALID_DOMAIN = "InvalidDomain"
        NON_PARTIALLY_PLACE_SERVICE = "NonPartiallyPlaceService"
        PREFERRED_PRIMARY_DOMAIN = "PreferredPrimaryDomain"
        REQUIRED_DOMAIN = "RequiredDomain"
        REQUIRED_DOMAIN_DISTRIBUTION = "RequiredDomainDistribution"


    class azure.mgmt.servicefabric.models.ServiceResource(ArmProxyResource):
        etag: Optional[str]
        id: str
        location: Optional[str]
        name: str
        properties: Optional[ServiceResourceProperties]
        system_data: SystemData
        tags: Optional[dict[str, str]]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                location: Optional[str] = ..., 
                properties: Optional[ServiceResourceProperties] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ServiceResourceProperties(ServiceResourcePropertiesBase):
        correlation_scheme: list[ServiceCorrelationDescription]
        default_move_cost: Union[str, MoveCost]
        partition_description: Optional[PartitionSchemeDescription]
        placement_constraints: str
        provisioning_state: Optional[str]
        service_dns_name: Optional[str]
        service_kind: str
        service_load_metrics: list[ServiceLoadMetricDescription]
        service_package_activation_mode: Optional[Union[str, ArmServicePackageActivationMode]]
        service_placement_policies: list[ServicePlacementPolicyDescription]
        service_type_name: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                correlation_scheme: Optional[list[ServiceCorrelationDescription]] = ..., 
                default_move_cost: Optional[Union[str, MoveCost]] = ..., 
                partition_description: Optional[PartitionSchemeDescription] = ..., 
                placement_constraints: Optional[str] = ..., 
                service_dns_name: Optional[str] = ..., 
                service_kind: str, 
                service_load_metrics: Optional[list[ServiceLoadMetricDescription]] = ..., 
                service_package_activation_mode: Optional[Union[str, ArmServicePackageActivationMode]] = ..., 
                service_placement_policies: Optional[list[ServicePlacementPolicyDescription]] = ..., 
                service_type_name: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ServiceResourcePropertiesBase(_Model):
        correlation_scheme: Optional[list[ServiceCorrelationDescription]]
        default_move_cost: Optional[Union[str, MoveCost]]
        placement_constraints: Optional[str]
        service_load_metrics: Optional[list[ServiceLoadMetricDescription]]
        service_placement_policies: Optional[list[ServicePlacementPolicyDescription]]

        @overload
        def __init__(
                self, 
                *, 
                correlation_scheme: Optional[list[ServiceCorrelationDescription]] = ..., 
                default_move_cost: Optional[Union[str, MoveCost]] = ..., 
                placement_constraints: Optional[str] = ..., 
                service_load_metrics: Optional[list[ServiceLoadMetricDescription]] = ..., 
                service_placement_policies: Optional[list[ServicePlacementPolicyDescription]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ServiceResourceUpdate(PatchProxyResource):
        etag: str
        id: str
        location: str
        name: str
        properties: Optional[ServiceResourceUpdateProperties]
        system_data: SystemData
        tags: dict[str, str]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                location: Optional[str] = ..., 
                properties: Optional[ServiceResourceUpdateProperties] = ..., 
                system_data: Optional[SystemData] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ServiceResourceUpdateProperties(ServiceResourcePropertiesBase):
        correlation_scheme: list[ServiceCorrelationDescription]
        default_move_cost: Union[str, MoveCost]
        placement_constraints: str
        service_kind: str
        service_load_metrics: list[ServiceLoadMetricDescription]
        service_placement_policies: list[ServicePlacementPolicyDescription]

        @overload
        def __init__(
                self, 
                *, 
                correlation_scheme: Optional[list[ServiceCorrelationDescription]] = ..., 
                default_move_cost: Optional[Union[str, MoveCost]] = ..., 
                placement_constraints: Optional[str] = ..., 
                service_kind: str, 
                service_load_metrics: Optional[list[ServiceLoadMetricDescription]] = ..., 
                service_placement_policies: Optional[list[ServicePlacementPolicyDescription]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ServiceTypeDeltaHealthPolicy(_Model):
        max_percent_delta_unhealthy_services: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                max_percent_delta_unhealthy_services: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.ServiceTypeHealthPolicy(_Model):
        max_percent_unhealthy_services: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                max_percent_unhealthy_services: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.SettingsParameterDescription(_Model):
        name: str
        value: str

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                value: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.SettingsSectionDescription(_Model):
        name: str
        parameters: list[SettingsParameterDescription]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                parameters: list[SettingsParameterDescription]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.SfZonalUpgradeMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        HIERARCHICAL = "Hierarchical"
        PARALLEL = "Parallel"


    class azure.mgmt.servicefabric.models.SingletonPartitionSchemeDescription(PartitionSchemeDescription, discriminator='Singleton'):
        partition_scheme: Literal[PartitionScheme.SINGLETON]

        @overload
        def __init__(self) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.StatefulServiceProperties(ServiceResourceProperties, discriminator='Stateful'):
        correlation_scheme: list[ServiceCorrelationDescription]
        default_move_cost: Union[str, MoveCost]
        has_persisted_state: Optional[bool]
        min_replica_set_size: Optional[int]
        partition_description: PartitionSchemeDescription
        placement_constraints: str
        provisioning_state: str
        quorum_loss_wait_duration: Optional[datetime]
        replica_restart_wait_duration: Optional[datetime]
        service_dns_name: str
        service_kind: Literal[ServiceKind.STATEFUL]
        service_load_metrics: list[ServiceLoadMetricDescription]
        service_package_activation_mode: Union[str, ArmServicePackageActivationMode]
        service_placement_policies: list[ServicePlacementPolicyDescription]
        service_type_name: str
        stand_by_replica_keep_duration: Optional[datetime]
        target_replica_set_size: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                correlation_scheme: Optional[list[ServiceCorrelationDescription]] = ..., 
                default_move_cost: Optional[Union[str, MoveCost]] = ..., 
                has_persisted_state: Optional[bool] = ..., 
                min_replica_set_size: Optional[int] = ..., 
                partition_description: Optional[PartitionSchemeDescription] = ..., 
                placement_constraints: Optional[str] = ..., 
                quorum_loss_wait_duration: Optional[datetime] = ..., 
                replica_restart_wait_duration: Optional[datetime] = ..., 
                service_dns_name: Optional[str] = ..., 
                service_load_metrics: Optional[list[ServiceLoadMetricDescription]] = ..., 
                service_package_activation_mode: Optional[Union[str, ArmServicePackageActivationMode]] = ..., 
                service_placement_policies: Optional[list[ServicePlacementPolicyDescription]] = ..., 
                service_type_name: Optional[str] = ..., 
                stand_by_replica_keep_duration: Optional[datetime] = ..., 
                target_replica_set_size: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.StatefulServiceUpdateProperties(ServiceResourceUpdateProperties, discriminator='Stateful'):
        correlation_scheme: list[ServiceCorrelationDescription]
        default_move_cost: Union[str, MoveCost]
        min_replica_set_size: Optional[int]
        placement_constraints: str
        quorum_loss_wait_duration: Optional[datetime]
        replica_restart_wait_duration: Optional[datetime]
        service_kind: Literal[ServiceKind.STATEFUL]
        service_load_metrics: list[ServiceLoadMetricDescription]
        service_placement_policies: list[ServicePlacementPolicyDescription]
        stand_by_replica_keep_duration: Optional[datetime]
        target_replica_set_size: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                correlation_scheme: Optional[list[ServiceCorrelationDescription]] = ..., 
                default_move_cost: Optional[Union[str, MoveCost]] = ..., 
                min_replica_set_size: Optional[int] = ..., 
                placement_constraints: Optional[str] = ..., 
                quorum_loss_wait_duration: Optional[datetime] = ..., 
                replica_restart_wait_duration: Optional[datetime] = ..., 
                service_load_metrics: Optional[list[ServiceLoadMetricDescription]] = ..., 
                service_placement_policies: Optional[list[ServicePlacementPolicyDescription]] = ..., 
                stand_by_replica_keep_duration: Optional[datetime] = ..., 
                target_replica_set_size: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.StatelessServiceProperties(ServiceResourceProperties, discriminator='Stateless'):
        correlation_scheme: list[ServiceCorrelationDescription]
        default_move_cost: Union[str, MoveCost]
        instance_close_delay_duration: Optional[str]
        instance_count: Optional[int]
        min_instance_count: Optional[int]
        min_instance_percentage: Optional[bytes]
        partition_description: PartitionSchemeDescription
        placement_constraints: str
        provisioning_state: str
        service_dns_name: str
        service_kind: Literal[ServiceKind.STATELESS]
        service_load_metrics: list[ServiceLoadMetricDescription]
        service_package_activation_mode: Union[str, ArmServicePackageActivationMode]
        service_placement_policies: list[ServicePlacementPolicyDescription]
        service_type_name: str

        @overload
        def __init__(
                self, 
                *, 
                correlation_scheme: Optional[list[ServiceCorrelationDescription]] = ..., 
                default_move_cost: Optional[Union[str, MoveCost]] = ..., 
                instance_close_delay_duration: Optional[str] = ..., 
                instance_count: Optional[int] = ..., 
                min_instance_count: Optional[int] = ..., 
                min_instance_percentage: Optional[bytes] = ..., 
                partition_description: Optional[PartitionSchemeDescription] = ..., 
                placement_constraints: Optional[str] = ..., 
                service_dns_name: Optional[str] = ..., 
                service_load_metrics: Optional[list[ServiceLoadMetricDescription]] = ..., 
                service_package_activation_mode: Optional[Union[str, ArmServicePackageActivationMode]] = ..., 
                service_placement_policies: Optional[list[ServicePlacementPolicyDescription]] = ..., 
                service_type_name: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.StatelessServiceUpdateProperties(ServiceResourceUpdateProperties, discriminator='Stateless'):
        correlation_scheme: list[ServiceCorrelationDescription]
        default_move_cost: Union[str, MoveCost]
        instance_close_delay_duration: Optional[str]
        instance_count: Optional[int]
        placement_constraints: str
        service_kind: Literal[ServiceKind.STATELESS]
        service_load_metrics: list[ServiceLoadMetricDescription]
        service_placement_policies: list[ServicePlacementPolicyDescription]

        @overload
        def __init__(
                self, 
                *, 
                correlation_scheme: Optional[list[ServiceCorrelationDescription]] = ..., 
                default_move_cost: Optional[Union[str, MoveCost]] = ..., 
                instance_close_delay_duration: Optional[str] = ..., 
                instance_count: Optional[int] = ..., 
                placement_constraints: Optional[str] = ..., 
                service_load_metrics: Optional[list[ServiceLoadMetricDescription]] = ..., 
                service_placement_policies: Optional[list[ServicePlacementPolicyDescription]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.StoreName(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ADDRESS_BOOK = "AddressBook"
        AUTH_ROOT = "AuthRoot"
        CERTIFICATE_AUTHORITY = "CertificateAuthority"
        DISALLOWED = "Disallowed"
        MY = "My"
        ROOT = "Root"
        TRUSTED_PEOPLE = "TrustedPeople"
        TRUSTED_PUBLISHER = "TrustedPublisher"


    class azure.mgmt.servicefabric.models.SystemData(_Model):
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


    class azure.mgmt.servicefabric.models.TrackedResource(Resource):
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


    class azure.mgmt.servicefabric.models.UniformInt64RangePartitionSchemeDescription(PartitionSchemeDescription, discriminator='UniformInt64Range'):
        count: int
        high_key: str
        low_key: str
        partition_scheme: Literal[PartitionScheme.UNIFORM_INT64_RANGE]

        @overload
        def __init__(
                self, 
                *, 
                count: int, 
                high_key: str, 
                low_key: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.UpgradableVersionPathResult(_Model):
        supported_path: Optional[list[str]]

        @overload
        def __init__(
                self, 
                *, 
                supported_path: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.UpgradableVersionsDescription(_Model):
        target_version: str

        @overload
        def __init__(
                self, 
                *, 
                target_version: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.servicefabric.models.UpgradeMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTOMATIC = "Automatic"
        MANUAL = "Manual"


    class azure.mgmt.servicefabric.models.UserAssignedIdentity(_Model):
        client_id: Optional[str]
        principal_id: Optional[str]


    class azure.mgmt.servicefabric.models.VMSize(_Model):
        size: Optional[str]


    class azure.mgmt.servicefabric.models.VMSizeResource(ArmProxyResource):
        id: str
        name: str
        properties: Optional[VMSize]
        system_data: SystemData
        type: str


    class azure.mgmt.servicefabric.models.VmssZonalUpgradeMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        HIERARCHICAL = "Hierarchical"
        PARALLEL = "Parallel"


namespace azure.mgmt.servicefabric.operations

    class azure.mgmt.servicefabric.operations.ApplicationTypeVersionsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_type_name: str, 
                version: str, 
                parameters: ApplicationTypeVersionResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ApplicationTypeVersionResource]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_type_name: str, 
                version: str, 
                parameters: ApplicationTypeVersionResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ApplicationTypeVersionResource]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_type_name: str, 
                version: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ApplicationTypeVersionResource]: ...

        @distributed_trace
        def begin_delete(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_type_name: str, 
                version: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_type_name: str, 
                version: str, 
                **kwargs: Any
            ) -> ApplicationTypeVersionResource: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_type_name: str, 
                **kwargs: Any
            ) -> ItemPaged[ApplicationTypeVersionResource]: ...


    class azure.mgmt.servicefabric.operations.ApplicationTypesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def begin_delete(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_type_name: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @overload
        def create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_type_name: str, 
                parameters: ApplicationTypeResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ApplicationTypeResource: ...

        @overload
        def create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_type_name: str, 
                parameters: ApplicationTypeResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ApplicationTypeResource: ...

        @overload
        def create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_type_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ApplicationTypeResource: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_type_name: str, 
                **kwargs: Any
            ) -> ApplicationTypeResource: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                **kwargs: Any
            ) -> ItemPaged[ApplicationTypeResource]: ...


    class azure.mgmt.servicefabric.operations.ApplicationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                parameters: ApplicationResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ApplicationResource]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                parameters: ApplicationResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ApplicationResource]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ApplicationResource]: ...

        @distributed_trace
        def begin_delete(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @overload
        def begin_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                parameters: ApplicationResourceUpdate, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ApplicationResource]: ...

        @overload
        def begin_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                parameters: ApplicationResourceUpdate, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ApplicationResource]: ...

        @overload
        def begin_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ApplicationResource]: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                **kwargs: Any
            ) -> ApplicationResource: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                **kwargs: Any
            ) -> ItemPaged[ApplicationResource]: ...


    class azure.mgmt.servicefabric.operations.ClusterVersionsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                location: str, 
                cluster_version: str, 
                **kwargs: Any
            ) -> ClusterCodeVersionsListResult: ...

        @distributed_trace
        def get_by_environment(
                self, 
                location: str, 
                environment: Union[str, ClusterVersionsEnvironment], 
                cluster_version: str, 
                **kwargs: Any
            ) -> ClusterCodeVersionsListResult: ...

        @distributed_trace
        def list(
                self, 
                location: str, 
                **kwargs: Any
            ) -> ClusterCodeVersionsListResult: ...

        @distributed_trace
        def list_by_environment(
                self, 
                location: str, 
                environment: Union[str, ClusterVersionsEnvironment], 
                **kwargs: Any
            ) -> ClusterCodeVersionsListResult: ...


    class azure.mgmt.servicefabric.operations.ClustersOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                parameters: Cluster, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[Cluster]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                parameters: Cluster, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[Cluster]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[Cluster]: ...

        @overload
        def begin_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                parameters: ClusterUpdateParameters, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[Cluster]: ...

        @overload
        def begin_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                parameters: ClusterUpdateParameters, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[Cluster]: ...

        @overload
        def begin_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[Cluster]: ...

        @distributed_trace
        def delete(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                **kwargs: Any
            ) -> Cluster: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> ItemPaged[Cluster]: ...

        @distributed_trace
        def list_by_resource_group(
                self, 
                resource_group_name: str, 
                **kwargs: Any
            ) -> ItemPaged[Cluster]: ...

        @overload
        def list_upgradable_versions(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                versions_description: Optional[UpgradableVersionsDescription] = None, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UpgradableVersionPathResult: ...

        @overload
        def list_upgradable_versions(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                versions_description: Optional[UpgradableVersionsDescription] = None, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UpgradableVersionPathResult: ...

        @overload
        def list_upgradable_versions(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                versions_description: Optional[IO[bytes]] = None, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> UpgradableVersionPathResult: ...


    class azure.mgmt.servicefabric.operations.Operations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> ItemPaged[OperationResult]: ...


    class azure.mgmt.servicefabric.operations.ServicesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                service_name: str, 
                parameters: ServiceResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ServiceResource]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                service_name: str, 
                parameters: ServiceResource, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ServiceResource]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                service_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ServiceResource]: ...

        @distributed_trace
        def begin_delete(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                service_name: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @overload
        def begin_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                service_name: str, 
                parameters: ServiceResourceUpdate, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ServiceResource]: ...

        @overload
        def begin_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                service_name: str, 
                parameters: ServiceResourceUpdate, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ServiceResource]: ...

        @overload
        def begin_update(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                service_name: str, 
                parameters: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ServiceResource]: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                service_name: str, 
                **kwargs: Any
            ) -> ServiceResource: ...

        @distributed_trace
        def list(
                self, 
                resource_group_name: str, 
                cluster_name: str, 
                application_name: str, 
                **kwargs: Any
            ) -> ItemPaged[ServiceResource]: ...


    class azure.mgmt.servicefabric.operations.UnsupportedVmSizesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                location: str, 
                vm_size: str, 
                **kwargs: Any
            ) -> VMSizeResource: ...

        @distributed_trace
        def list(
                self, 
                location: str, 
                **kwargs: Any
            ) -> ItemPaged[VMSizeResource]: ...


namespace azure.mgmt.servicefabric.types

    class azure.mgmt.servicefabric.types.ApplicationDeltaHealthPolicy(TypedDict, total=False):
        key "defaultServiceTypeDeltaHealthPolicy": ForwardRef('ServiceTypeDeltaHealthPolicy', module='types')
        defaultServiceTypeDeltaHealthPolicy: ServiceTypeDeltaHealthPolicy
        serviceTypeDeltaHealthPolicies: dict[str, ServiceTypeDeltaHealthPolicy]


    class azure.mgmt.servicefabric.types.ApplicationHealthPolicy(TypedDict, total=False):
        key "defaultServiceTypeHealthPolicy": ForwardRef('ServiceTypeHealthPolicy', module='types')
        defaultServiceTypeHealthPolicy: ServiceTypeHealthPolicy
        serviceTypeHealthPolicies: dict[str, ServiceTypeHealthPolicy]


    class azure.mgmt.servicefabric.types.ApplicationMetricDescription(TypedDict, total=False):
        key "maximumCapacity": int
        key "name": str
        key "reservationCapacity": int
        key "totalApplicationCapacity": int
        maximumCapacity: int
        name: str
        reservationCapacity: int
        totalApplicationCapacity: int


    class azure.mgmt.servicefabric.types.ApplicationResource(ArmProxyResource, total=False):
        key "etag": str
        key "id": str
        key "identity": ForwardRef('ManagedIdentity', module='types')
        key "location": str
        key "name": str
        key "properties": ForwardRef('ApplicationResourceProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        etag: str
        id: str
        identity: ManagedIdentity
        location: str
        name: str
        properties: ApplicationResourceProperties
        systemData: SystemData
        tags: dict[str, str]
        type: str


    class azure.mgmt.servicefabric.types.ApplicationResourceProperties(ApplicationResourceUpdateProperties, total=False):
        key "maximumNodes": int
        key "minimumNodes": int
        key "provisioningState": str
        key "removeApplicationCapacity": bool
        key "typeName": str
        key "typeVersion": str
        key "upgradePolicy": ForwardRef('ApplicationUpgradePolicy', module='types')
        managedIdentities: list[ApplicationUserAssignedIdentity]
        maximumNodes: int
        metrics: list[ApplicationMetricDescription]
        minimumNodes: int
        parameters: dict[str, str]
        provisioningState: str
        removeApplicationCapacity: bool
        typeName: str
        typeVersion: str
        upgradePolicy: ApplicationUpgradePolicy


    class azure.mgmt.servicefabric.types.ApplicationResourceUpdate(PatchProxyResource, total=False):
        key "etag": str
        key "id": str
        key "location": str
        key "name": str
        key "properties": ForwardRef('ApplicationResourceUpdateProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        etag: str
        id: str
        location: str
        name: str
        properties: ApplicationResourceUpdateProperties
        systemData: SystemData
        tags: dict[str, str]
        type: str


    class azure.mgmt.servicefabric.types.ApplicationResourceUpdateProperties(TypedDict, total=False):
        key "maximumNodes": int
        key "minimumNodes": int
        key "removeApplicationCapacity": bool
        key "typeVersion": str
        key "upgradePolicy": ForwardRef('ApplicationUpgradePolicy', module='types')
        managedIdentities: list[ApplicationUserAssignedIdentity]
        maximumNodes: int
        metrics: list[ApplicationMetricDescription]
        minimumNodes: int
        parameters: dict[str, str]
        removeApplicationCapacity: bool
        typeVersion: str
        upgradePolicy: ApplicationUpgradePolicy


    class azure.mgmt.servicefabric.types.ApplicationTypeResource(ArmProxyResource, total=False):
        key "etag": str
        key "id": str
        key "location": str
        key "name": str
        key "properties": ForwardRef('ApplicationTypeResourceProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        etag: str
        id: str
        location: str
        name: str
        properties: ApplicationTypeResourceProperties
        systemData: SystemData
        tags: dict[str, str]
        type: str


    class azure.mgmt.servicefabric.types.ApplicationTypeResourceProperties(TypedDict, total=False):
        key "provisioningState": str
        provisioningState: str


    class azure.mgmt.servicefabric.types.ApplicationTypeVersionResource(ArmProxyResource, total=False):
        key "etag": str
        key "id": str
        key "location": str
        key "name": str
        key "properties": ForwardRef('ApplicationTypeVersionResourceProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        etag: str
        id: str
        location: str
        name: str
        properties: ApplicationTypeVersionResourceProperties
        systemData: SystemData
        tags: dict[str, str]
        type: str


    class azure.mgmt.servicefabric.types.ApplicationTypeVersionResourceProperties(TypedDict, total=False):
        key "appPackageUrl": Required[str]
        key "provisioningState": str
        appPackageUrl: str
        defaultParameterList: dict[str, str]
        provisioningState: str


    class azure.mgmt.servicefabric.types.ApplicationTypeVersionsCleanupPolicy(TypedDict, total=False):
        key "maxUnusedVersionsToKeep": Required[int]
        maxUnusedVersionsToKeep: int


    class azure.mgmt.servicefabric.types.ApplicationUpgradePolicy(TypedDict, total=False):
        key "applicationHealthPolicy": ForwardRef('ArmApplicationHealthPolicy', module='types')
        key "forceRestart": bool
        key "recreateApplication": bool
        key "rollingUpgradeMonitoringPolicy": ForwardRef('ArmRollingUpgradeMonitoringPolicy', module='types')
        key "upgradeMode": Union[str, RollingUpgradeMode]
        key "upgradeReplicaSetCheckTimeout": str
        applicationHealthPolicy: ArmApplicationHealthPolicy
        forceRestart: bool
        recreateApplication: bool
        rollingUpgradeMonitoringPolicy: ArmRollingUpgradeMonitoringPolicy
        upgradeMode: Union[str, RollingUpgradeMode]
        upgradeReplicaSetCheckTimeout: str


    class azure.mgmt.servicefabric.types.ApplicationUserAssignedIdentity(TypedDict, total=False):
        key "name": Required[str]
        key "principalId": Required[str]
        name: str
        principalId: str


    class azure.mgmt.servicefabric.types.ArmApplicationHealthPolicy(TypedDict, total=False):
        key "considerWarningAsError": bool
        key "defaultServiceTypeHealthPolicy": ForwardRef('ArmServiceTypeHealthPolicy', module='types')
        key "maxPercentUnhealthyDeployedApplications": int
        considerWarningAsError: bool
        defaultServiceTypeHealthPolicy: ArmServiceTypeHealthPolicy
        maxPercentUnhealthyDeployedApplications: int
        serviceTypeHealthPolicyMap: dict[str, ArmServiceTypeHealthPolicy]


    class azure.mgmt.servicefabric.types.ArmProxyResource(Resource, total=False):
        key "id": str
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        systemData: SystemData
        type: str


    class azure.mgmt.servicefabric.types.ArmRollingUpgradeMonitoringPolicy(TypedDict, total=False):
        key "failureAction": Union[str, ArmUpgradeFailureAction]
        key "healthCheckRetryTimeout": str
        key "healthCheckStableDuration": str
        key "healthCheckWaitDuration": str
        key "upgradeDomainTimeout": str
        key "upgradeTimeout": str
        failureAction: Union[str, ArmUpgradeFailureAction]
        healthCheckRetryTimeout: str
        healthCheckStableDuration: str
        healthCheckWaitDuration: str
        upgradeDomainTimeout: str
        upgradeTimeout: str


    class azure.mgmt.servicefabric.types.ArmServiceTypeHealthPolicy(TypedDict, total=False):
        key "maxPercentUnhealthyPartitionsPerService": int
        key "maxPercentUnhealthyReplicasPerPartition": int
        key "maxPercentUnhealthyServices": int
        maxPercentUnhealthyPartitionsPerService: int
        maxPercentUnhealthyReplicasPerPartition: int
        maxPercentUnhealthyServices: int


    class azure.mgmt.servicefabric.types.AzureActiveDirectory(TypedDict, total=False):
        key "clientApplication": str
        key "clusterApplication": str
        key "tenantId": str
        clientApplication: str
        clusterApplication: str
        tenantId: str


    class azure.mgmt.servicefabric.types.CertificateDescription(TypedDict, total=False):
        key "thumbprint": Required[str]
        key "thumbprintSecondary": str
        key "x509StoreName": Union[str, StoreName]
        thumbprint: str
        thumbprintSecondary: str
        x509StoreName: Union[str, StoreName]


    class azure.mgmt.servicefabric.types.ClientCertificateCommonName(TypedDict, total=False):
        key "certificateCommonName": Required[str]
        key "certificateIssuerThumbprint": Required[str]
        key "isAdmin": Required[bool]
        certificateCommonName: str
        certificateIssuerThumbprint: str
        isAdmin: bool


    class azure.mgmt.servicefabric.types.ClientCertificateThumbprint(TypedDict, total=False):
        key "certificateThumbprint": Required[str]
        key "isAdmin": Required[bool]
        certificateThumbprint: str
        isAdmin: bool


    class azure.mgmt.servicefabric.types.Cluster(TrackedResource, total=False):
        key "etag": str
        key "id": str
        key "location": Required[str]
        key "name": str
        key "properties": ForwardRef('ClusterProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        etag: str
        id: str
        location: str
        name: str
        properties: ClusterProperties
        systemData: SystemData
        tags: dict[str, str]
        type: str


    class azure.mgmt.servicefabric.types.ClusterHealthPolicy(TypedDict, total=False):
        key "maxPercentUnhealthyApplications": int
        key "maxPercentUnhealthyNodes": int
        applicationHealthPolicies: dict[str, ApplicationHealthPolicy]
        maxPercentUnhealthyApplications: int
        maxPercentUnhealthyNodes: int


    class azure.mgmt.servicefabric.types.ClusterProperties(TypedDict, total=False):
        key "applicationTypeVersionsCleanupPolicy": ForwardRef('ApplicationTypeVersionsCleanupPolicy', module='types')
        key "azureActiveDirectory": ForwardRef('AzureActiveDirectory', module='types')
        key "certificate": ForwardRef('CertificateDescription', module='types')
        key "certificateCommonNames": ForwardRef('ServerCertificateCommonNames', module='types')
        key "clusterCodeVersion": str
        key "clusterEndpoint": str
        key "clusterId": str
        key "clusterState": Union[str, ClusterState]
        key "diagnosticsStorageAccountConfig": ForwardRef('DiagnosticsStorageAccountConfig', module='types')
        key "enableHttpGatewayExclusiveAuthMode": bool
        key "eventStoreServiceEnabled": bool
        key "infrastructureServiceManager": bool
        key "managementEndpoint": Required[str]
        key "nodeTypes": Required[list[NodeTypeDescription]]
        key "provisioningState": Union[str, ProvisioningState]
        key "reliabilityLevel": Union[str, ReliabilityLevel]
        key "reverseProxyCertificate": ForwardRef('CertificateDescription', module='types')
        key "reverseProxyCertificateCommonNames": ForwardRef('ServerCertificateCommonNames', module='types')
        key "sfZonalUpgradeMode": Union[str, SfZonalUpgradeMode]
        key "upgradeDescription": ForwardRef('ClusterUpgradePolicy', module='types')
        key "upgradeMode": Union[str, UpgradeMode]
        key "upgradePauseEndTimestampUtc": str
        key "upgradePauseStartTimestampUtc": str
        key "upgradeWave": Union[str, ClusterUpgradeCadence]
        key "vmImage": str
        key "vmssZonalUpgradeMode": Union[str, VmssZonalUpgradeMode]
        key "waveUpgradePaused": bool
        addOnFeatures: list[Union[str, AddOnFeatures]]
        applicationTypeVersionsCleanupPolicy: ApplicationTypeVersionsCleanupPolicy
        availableClusterVersions: list[ClusterVersionDetails]
        azureActiveDirectory: AzureActiveDirectory
        certificate: CertificateDescription
        certificateCommonNames: ServerCertificateCommonNames
        clientCertificateCommonNames: list[ClientCertificateCommonName]
        clientCertificateThumbprints: list[ClientCertificateThumbprint]
        clusterCodeVersion: str
        clusterEndpoint: str
        clusterId: str
        clusterState: Union[str, ClusterState]
        diagnosticsStorageAccountConfig: DiagnosticsStorageAccountConfig
        enableHttpGatewayExclusiveAuthMode: bool
        eventStoreServiceEnabled: bool
        fabricSettings: list[SettingsSectionDescription]
        infrastructureServiceManager: bool
        managementEndpoint: str
        nodeTypes: list[NodeTypeDescription]
        notifications: list[Notification]
        provisioningState: Union[str, ProvisioningState]
        reliabilityLevel: Union[str, ReliabilityLevel]
        reverseProxyCertificate: CertificateDescription
        reverseProxyCertificateCommonNames: ServerCertificateCommonNames
        sfZonalUpgradeMode: Union[str, SfZonalUpgradeMode]
        upgradeDescription: ClusterUpgradePolicy
        upgradeMode: Union[str, UpgradeMode]
        upgradePauseEndTimestampUtc: str
        upgradePauseStartTimestampUtc: str
        upgradeWave: Union[str, ClusterUpgradeCadence]
        vmImage: str
        vmssZonalUpgradeMode: Union[str, VmssZonalUpgradeMode]
        waveUpgradePaused: bool


    class azure.mgmt.servicefabric.types.ClusterPropertiesUpdateParameters(TypedDict, total=False):
        key "applicationTypeVersionsCleanupPolicy": ForwardRef('ApplicationTypeVersionsCleanupPolicy', module='types')
        key "certificate": ForwardRef('CertificateDescription', module='types')
        key "certificateCommonNames": ForwardRef('ServerCertificateCommonNames', module='types')
        key "clusterCodeVersion": str
        key "enableHttpGatewayExclusiveAuthMode": bool
        key "eventStoreServiceEnabled": bool
        key "infrastructureServiceManager": bool
        key "reliabilityLevel": Union[str, ReliabilityLevel]
        key "reverseProxyCertificate": ForwardRef('CertificateDescription', module='types')
        key "sfZonalUpgradeMode": Union[str, SfZonalUpgradeMode]
        key "upgradeDescription": ForwardRef('ClusterUpgradePolicy', module='types')
        key "upgradeMode": Union[str, UpgradeMode]
        key "upgradePauseEndTimestampUtc": str
        key "upgradePauseStartTimestampUtc": str
        key "upgradeWave": Union[str, ClusterUpgradeCadence]
        key "vmssZonalUpgradeMode": Union[str, VmssZonalUpgradeMode]
        key "waveUpgradePaused": bool
        addOnFeatures: list[Union[str, AddOnFeatures]]
        applicationTypeVersionsCleanupPolicy: ApplicationTypeVersionsCleanupPolicy
        certificate: CertificateDescription
        certificateCommonNames: ServerCertificateCommonNames
        clientCertificateCommonNames: list[ClientCertificateCommonName]
        clientCertificateThumbprints: list[ClientCertificateThumbprint]
        clusterCodeVersion: str
        enableHttpGatewayExclusiveAuthMode: bool
        eventStoreServiceEnabled: bool
        fabricSettings: list[SettingsSectionDescription]
        infrastructureServiceManager: bool
        nodeTypes: list[NodeTypeDescription]
        notifications: list[Notification]
        reliabilityLevel: Union[str, ReliabilityLevel]
        reverseProxyCertificate: CertificateDescription
        sfZonalUpgradeMode: Union[str, SfZonalUpgradeMode]
        upgradeDescription: ClusterUpgradePolicy
        upgradeMode: Union[str, UpgradeMode]
        upgradePauseEndTimestampUtc: str
        upgradePauseStartTimestampUtc: str
        upgradeWave: Union[str, ClusterUpgradeCadence]
        vmssZonalUpgradeMode: Union[str, VmssZonalUpgradeMode]
        waveUpgradePaused: bool


    class azure.mgmt.servicefabric.types.ClusterUpdateParameters(TypedDict, total=False):
        key "properties": ForwardRef('ClusterPropertiesUpdateParameters', module='types')
        properties: ClusterPropertiesUpdateParameters
        tags: dict[str, str]


    class azure.mgmt.servicefabric.types.ClusterUpgradeDeltaHealthPolicy(TypedDict, total=False):
        key "maxPercentDeltaUnhealthyApplications": Required[int]
        key "maxPercentDeltaUnhealthyNodes": Required[int]
        key "maxPercentUpgradeDomainDeltaUnhealthyNodes": Required[int]
        applicationDeltaHealthPolicies: dict[str, ApplicationDeltaHealthPolicy]
        maxPercentDeltaUnhealthyApplications: int
        maxPercentDeltaUnhealthyNodes: int
        maxPercentUpgradeDomainDeltaUnhealthyNodes: int


    class azure.mgmt.servicefabric.types.ClusterUpgradePolicy(TypedDict, total=False):
        key "deltaHealthPolicy": ForwardRef('ClusterUpgradeDeltaHealthPolicy', module='types')
        key "forceRestart": bool
        key "healthCheckRetryTimeout": Required[str]
        key "healthCheckStableDuration": Required[str]
        key "healthCheckWaitDuration": Required[str]
        key "healthPolicy": Required[ClusterHealthPolicy]
        key "upgradeDomainTimeout": Required[str]
        key "upgradeReplicaSetCheckTimeout": Required[str]
        key "upgradeTimeout": Required[str]
        deltaHealthPolicy: ClusterUpgradeDeltaHealthPolicy
        forceRestart: bool
        healthCheckRetryTimeout: str
        healthCheckStableDuration: str
        healthCheckWaitDuration: str
        healthPolicy: ClusterHealthPolicy
        upgradeDomainTimeout: str
        upgradeReplicaSetCheckTimeout: str
        upgradeTimeout: str


    class azure.mgmt.servicefabric.types.ClusterVersionDetails(TypedDict, total=False):
        key "codeVersion": str
        key "environment": Union[str, ClusterEnvironment]
        key "supportExpiryUtc": str
        codeVersion: str
        environment: Union[str, ClusterEnvironment]
        supportExpiryUtc: str


    class azure.mgmt.servicefabric.types.DiagnosticsStorageAccountConfig(TypedDict, total=False):
        key "blobEndpoint": Required[str]
        key "protectedAccountKeyName": Required[str]
        key "protectedAccountKeyName2": str
        key "queueEndpoint": Required[str]
        key "storageAccountName": Required[str]
        key "tableEndpoint": Required[str]
        blobEndpoint: str
        protectedAccountKeyName: str
        protectedAccountKeyName2: str
        queueEndpoint: str
        storageAccountName: str
        tableEndpoint: str


    class azure.mgmt.servicefabric.types.EndpointRangeDescription(TypedDict, total=False):
        key "endPort": Required[int]
        key "startPort": Required[int]
        endPort: int
        startPort: int


    class azure.mgmt.servicefabric.types.ManagedIdentity(TypedDict, total=False):
        key "principalId": str
        key "tenantId": str
        key "type": Union[str, ManagedIdentityType]
        principalId: str
        tenantId: str
        type: Union[str, ManagedIdentityType]
        userAssignedIdentities: dict[str, UserAssignedIdentity]


    class azure.mgmt.servicefabric.types.NamedPartitionSchemeDescription(TypedDict, total=False):
        key "count": Required[int]
        key "names": Required[list[str]]
        key "partitionScheme": Required[Literal[PartitionScheme.NAMED]]
        count: int
        names: list[str]
        partitionScheme: Literal[PartitionScheme.NAMED]


    class azure.mgmt.servicefabric.types.NodeTypeDescription(TypedDict, total=False):
        key "applicationPorts": ForwardRef('EndpointRangeDescription', module='types')
        key "clientConnectionEndpointPort": Required[int]
        key "durabilityLevel": Union[str, DurabilityLevel]
        key "ephemeralPorts": ForwardRef('EndpointRangeDescription', module='types')
        key "httpGatewayEndpointPort": Required[int]
        key "httpGatewayTokenAuthEndpointPort": int
        key "isPrimary": Required[bool]
        key "isStateless": bool
        key "multipleAvailabilityZones": bool
        key "name": Required[str]
        key "reverseProxyEndpointPort": int
        key "vmInstanceCount": Required[int]
        applicationPorts: EndpointRangeDescription
        capacities: dict[str, str]
        clientConnectionEndpointPort: int
        durabilityLevel: Union[str, DurabilityLevel]
        ephemeralPorts: EndpointRangeDescription
        httpGatewayEndpointPort: int
        httpGatewayTokenAuthEndpointPort: int
        isPrimary: bool
        isStateless: bool
        multipleAvailabilityZones: bool
        name: str
        placementProperties: dict[str, str]
        reverseProxyEndpointPort: int
        vmInstanceCount: int


    class azure.mgmt.servicefabric.types.Notification(TypedDict, total=False):
        key "isEnabled": Required[bool]
        key "notificationCategory": Required[Union[str, NotificationCategory]]
        key "notificationLevel": Required[Union[str, NotificationLevel]]
        key "notificationTargets": Required[list[NotificationTarget]]
        isEnabled: bool
        notificationCategory: Union[str, NotificationCategory]
        notificationLevel: Union[str, NotificationLevel]
        notificationTargets: list[NotificationTarget]


    class azure.mgmt.servicefabric.types.NotificationTarget(TypedDict, total=False):
        key "notificationChannel": Required[Union[str, NotificationChannel]]
        key "receivers": Required[list[str]]
        notificationChannel: Union[str, NotificationChannel]
        receivers: list[str]


    class azure.mgmt.servicefabric.types.PartitionScheme(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INVALID = "Invalid"
        NAMED = "Named"
        SINGLETON = "Singleton"
        UNIFORM_INT64_RANGE = "UniformInt64Range"


    class azure.mgmt.servicefabric.types.PatchProxyResource(TypedDict, total=False):
        key "etag": str
        key "id": str
        key "location": str
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        etag: str
        id: str
        location: str
        name: str
        systemData: SystemData
        tags: dict[str, str]
        type: str


    class azure.mgmt.servicefabric.types.Resource(TypedDict, total=False):
        key "id": str
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        systemData: SystemData
        type: str


    class azure.mgmt.servicefabric.types.ServerCertificateCommonName(TypedDict, total=False):
        key "certificateCommonName": Required[str]
        key "certificateIssuerThumbprint": Required[str]
        certificateCommonName: str
        certificateIssuerThumbprint: str


    class azure.mgmt.servicefabric.types.ServerCertificateCommonNames(TypedDict, total=False):
        key "x509StoreName": Union[str, StoreName]
        commonNames: list[ServerCertificateCommonName]
        x509StoreName: Union[str, StoreName]


    class azure.mgmt.servicefabric.types.ServiceCorrelationDescription(TypedDict, total=False):
        key "scheme": Required[Union[str, ServiceCorrelationScheme]]
        key "serviceName": Required[str]
        scheme: Union[str, ServiceCorrelationScheme]
        serviceName: str


    class azure.mgmt.servicefabric.types.ServiceKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INVALID = "Invalid"
        STATEFUL = "Stateful"
        STATELESS = "Stateless"


    class azure.mgmt.servicefabric.types.ServiceLoadMetricDescription(TypedDict, total=False):
        key "defaultLoad": int
        key "name": Required[str]
        key "primaryDefaultLoad": int
        key "secondaryDefaultLoad": int
        key "weight": Union[str, ServiceLoadMetricWeight]
        defaultLoad: int
        name: str
        primaryDefaultLoad: int
        secondaryDefaultLoad: int
        weight: Union[str, ServiceLoadMetricWeight]


    class azure.mgmt.servicefabric.types.ServicePlacementPolicyDescription(TypedDict, total=False):
        key "type": Required[Union[str, ServicePlacementPolicyType]]
        type: Union[str, ServicePlacementPolicyType]


    class azure.mgmt.servicefabric.types.ServiceResource(ArmProxyResource, total=False):
        key "etag": str
        key "id": str
        key "location": str
        key "name": str
        key "properties": ForwardRef('ServiceResourceProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        etag: str
        id: str
        location: str
        name: str
        properties: ServiceResourceProperties
        systemData: SystemData
        tags: dict[str, str]
        type: str


    class azure.mgmt.servicefabric.types.ServiceResourcePropertiesBase(TypedDict, total=False):
        key "defaultMoveCost": Union[str, MoveCost]
        key "placementConstraints": str
        correlationScheme: list[ServiceCorrelationDescription]
        defaultMoveCost: Union[str, MoveCost]
        placementConstraints: str
        serviceLoadMetrics: list[ServiceLoadMetricDescription]
        servicePlacementPolicies: list[ServicePlacementPolicyDescription]


    class azure.mgmt.servicefabric.types.ServiceResourceUpdate(PatchProxyResource, total=False):
        key "etag": str
        key "id": str
        key "location": str
        key "name": str
        key "properties": ForwardRef('ServiceResourceUpdateProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        etag: str
        id: str
        location: str
        name: str
        properties: ServiceResourceUpdateProperties
        systemData: SystemData
        tags: dict[str, str]
        type: str


    class azure.mgmt.servicefabric.types.ServiceTypeDeltaHealthPolicy(TypedDict, total=False):
        key "maxPercentDeltaUnhealthyServices": int
        maxPercentDeltaUnhealthyServices: int


    class azure.mgmt.servicefabric.types.ServiceTypeHealthPolicy(TypedDict, total=False):
        key "maxPercentUnhealthyServices": int
        maxPercentUnhealthyServices: int


    class azure.mgmt.servicefabric.types.SettingsParameterDescription(TypedDict, total=False):
        key "name": Required[str]
        key "value": Required[str]
        name: str
        value: str


    class azure.mgmt.servicefabric.types.SettingsSectionDescription(TypedDict, total=False):
        key "name": Required[str]
        key "parameters": Required[list[SettingsParameterDescription]]
        name: str
        parameters: list[SettingsParameterDescription]


    class azure.mgmt.servicefabric.types.SingletonPartitionSchemeDescription(TypedDict, total=False):
        key "partitionScheme": Required[Literal[PartitionScheme.SINGLETON]]
        partitionScheme: Literal[PartitionScheme.SINGLETON]


    class azure.mgmt.servicefabric.types.StatefulServiceProperties(TypedDict, total=False):
        key "defaultMoveCost": Union[str, MoveCost]
        key "hasPersistedState": bool
        key "minReplicaSetSize": int
        key "partitionDescription": ForwardRef('PartitionSchemeDescription', module='types')
        key "placementConstraints": str
        key "provisioningState": str
        key "quorumLossWaitDuration": str
        key "replicaRestartWaitDuration": str
        key "serviceDnsName": str
        key "serviceKind": Required[Literal[ServiceKind.STATEFUL]]
        key "servicePackageActivationMode": Union[str, ArmServicePackageActivationMode]
        key "serviceTypeName": str
        key "standByReplicaKeepDuration": str
        key "targetReplicaSetSize": int
        correlationScheme: list[ServiceCorrelationDescription]
        defaultMoveCost: Union[str, MoveCost]
        hasPersistedState: bool
        minReplicaSetSize: int
        partitionDescription: PartitionSchemeDescription
        placementConstraints: str
        provisioningState: str
        quorumLossWaitDuration: str
        replicaRestartWaitDuration: str
        serviceDnsName: str
        serviceKind: Literal[ServiceKind.STATEFUL]
        serviceLoadMetrics: list[ServiceLoadMetricDescription]
        servicePackageActivationMode: Union[str, ArmServicePackageActivationMode]
        servicePlacementPolicies: list[ServicePlacementPolicyDescription]
        serviceTypeName: str
        standByReplicaKeepDuration: str
        targetReplicaSetSize: int


    class azure.mgmt.servicefabric.types.StatefulServiceUpdateProperties(TypedDict, total=False):
        key "defaultMoveCost": Union[str, MoveCost]
        key "minReplicaSetSize": int
        key "placementConstraints": str
        key "quorumLossWaitDuration": str
        key "replicaRestartWaitDuration": str
        key "serviceKind": Required[Literal[ServiceKind.STATEFUL]]
        key "standByReplicaKeepDuration": str
        key "targetReplicaSetSize": int
        correlationScheme: list[ServiceCorrelationDescription]
        defaultMoveCost: Union[str, MoveCost]
        minReplicaSetSize: int
        placementConstraints: str
        quorumLossWaitDuration: str
        replicaRestartWaitDuration: str
        serviceKind: Literal[ServiceKind.STATEFUL]
        serviceLoadMetrics: list[ServiceLoadMetricDescription]
        servicePlacementPolicies: list[ServicePlacementPolicyDescription]
        standByReplicaKeepDuration: str
        targetReplicaSetSize: int


    class azure.mgmt.servicefabric.types.StatelessServiceProperties(TypedDict, total=False):
        key "defaultMoveCost": Union[str, MoveCost]
        key "instanceCloseDelayDuration": str
        key "instanceCount": int
        key "minInstanceCount": int
        key "minInstancePercentage": str
        key "partitionDescription": ForwardRef('PartitionSchemeDescription', module='types')
        key "placementConstraints": str
        key "provisioningState": str
        key "serviceDnsName": str
        key "serviceKind": Required[Literal[ServiceKind.STATELESS]]
        key "servicePackageActivationMode": Union[str, ArmServicePackageActivationMode]
        key "serviceTypeName": str
        correlationScheme: list[ServiceCorrelationDescription]
        defaultMoveCost: Union[str, MoveCost]
        instanceCloseDelayDuration: str
        instanceCount: int
        minInstanceCount: int
        minInstancePercentage: str
        partitionDescription: PartitionSchemeDescription
        placementConstraints: str
        provisioningState: str
        serviceDnsName: str
        serviceKind: Literal[ServiceKind.STATELESS]
        serviceLoadMetrics: list[ServiceLoadMetricDescription]
        servicePackageActivationMode: Union[str, ArmServicePackageActivationMode]
        servicePlacementPolicies: list[ServicePlacementPolicyDescription]
        serviceTypeName: str


    class azure.mgmt.servicefabric.types.StatelessServiceUpdateProperties(TypedDict, total=False):
        key "defaultMoveCost": Union[str, MoveCost]
        key "instanceCloseDelayDuration": str
        key "instanceCount": int
        key "placementConstraints": str
        key "serviceKind": Required[Literal[ServiceKind.STATELESS]]
        correlationScheme: list[ServiceCorrelationDescription]
        defaultMoveCost: Union[str, MoveCost]
        instanceCloseDelayDuration: str
        instanceCount: int
        placementConstraints: str
        serviceKind: Literal[ServiceKind.STATELESS]
        serviceLoadMetrics: list[ServiceLoadMetricDescription]
        servicePlacementPolicies: list[ServicePlacementPolicyDescription]


    class azure.mgmt.servicefabric.types.SystemData(TypedDict, total=False):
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


    class azure.mgmt.servicefabric.types.TrackedResource(Resource, total=False):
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


    class azure.mgmt.servicefabric.types.UniformInt64RangePartitionSchemeDescription(TypedDict, total=False):
        key "count": Required[int]
        key "highKey": Required[str]
        key "lowKey": Required[str]
        key "partitionScheme": Required[Literal[PartitionScheme.UNIFORM_INT64_RANGE]]
        count: int
        highKey: str
        lowKey: str
        partitionScheme: Literal[PartitionScheme.UNIFORM_INT64_RANGE]


    class azure.mgmt.servicefabric.types.UpgradableVersionsDescription(TypedDict, total=False):
        key "targetVersion": Required[str]
        targetVersion: str


    class azure.mgmt.servicefabric.types.UserAssignedIdentity(TypedDict, total=False):
        key "clientId": str
        key "principalId": str
        clientId: str
        principalId: str


```