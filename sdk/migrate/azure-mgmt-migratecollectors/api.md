```py
namespace azure.mgmt.migratecollectors

    class azure.mgmt.migratecollectors.MigrateClient: implements ContextManager 
        hyperv_collectors_operations: HypervCollectorsOperationsOperations
        import_collectors_operations: ImportCollectorsOperationsOperations
        import_sql_collector_operations: ImportSqlCollectorOperationsOperations
        server_collectors_operations: ServerCollectorsOperationsOperations
        sql_collector_operations: SqlCollectorOperationsOperations
        vmware_collectors_operations: VmwareCollectorsOperationsOperations
        web_app_collector_operations: WebAppCollectorOperationsOperations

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


namespace azure.mgmt.migratecollectors.aio

    class azure.mgmt.migratecollectors.aio.MigrateClient: implements AsyncContextManager 
        hyperv_collectors_operations: HypervCollectorsOperationsOperations
        import_collectors_operations: ImportCollectorsOperationsOperations
        import_sql_collector_operations: ImportSqlCollectorOperationsOperations
        server_collectors_operations: ServerCollectorsOperationsOperations
        sql_collector_operations: SqlCollectorOperationsOperations
        vmware_collectors_operations: VmwareCollectorsOperationsOperations
        web_app_collector_operations: WebAppCollectorOperationsOperations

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


namespace azure.mgmt.migratecollectors.aio.operations

    class azure.mgmt.migratecollectors.aio.operations.HypervCollectorsOperationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                hyperv_collector_name: str, 
                resource: HypervCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[HypervCollector]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                hyperv_collector_name: str, 
                resource: HypervCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[HypervCollector]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                hyperv_collector_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[HypervCollector]: ...

        @distributed_trace_async
        async def delete(
                self, 
                resource_group_name: str, 
                project_name: str, 
                hyperv_collector_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                project_name: str, 
                hyperv_collector_name: str, 
                **kwargs: Any
            ) -> HypervCollector: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[HypervCollector]: ...


    class azure.mgmt.migratecollectors.aio.operations.ImportCollectorsOperationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                import_collector_name: str, 
                resource: ImportCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ImportCollector]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                import_collector_name: str, 
                resource: ImportCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ImportCollector]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                import_collector_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ImportCollector]: ...

        @distributed_trace_async
        async def delete(
                self, 
                resource_group_name: str, 
                project_name: str, 
                import_collector_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                project_name: str, 
                import_collector_name: str, 
                **kwargs: Any
            ) -> ImportCollector: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[ImportCollector]: ...


    class azure.mgmt.migratecollectors.aio.operations.ImportSqlCollectorOperationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                import_sql_collectors_name: str, 
                resource: ImportSqlCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ImportSqlCollector]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                import_sql_collectors_name: str, 
                resource: ImportSqlCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ImportSqlCollector]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                import_sql_collectors_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ImportSqlCollector]: ...

        @distributed_trace_async
        async def delete(
                self, 
                resource_group_name: str, 
                project_name: str, 
                import_sql_collectors_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                project_name: str, 
                import_sql_collectors_name: str, 
                **kwargs: Any
            ) -> ImportSqlCollector: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[ImportSqlCollector]: ...


    class azure.mgmt.migratecollectors.aio.operations.ServerCollectorsOperationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                server_collector_name: str, 
                resource: ServerCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ServerCollector]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                server_collector_name: str, 
                resource: ServerCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ServerCollector]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                server_collector_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ServerCollector]: ...

        @distributed_trace_async
        async def delete(
                self, 
                resource_group_name: str, 
                project_name: str, 
                server_collector_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                project_name: str, 
                server_collector_name: str, 
                **kwargs: Any
            ) -> ServerCollector: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[ServerCollector]: ...


    class azure.mgmt.migratecollectors.aio.operations.SqlCollectorOperationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                collector_name: str, 
                resource: SqlCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[SqlCollector]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                collector_name: str, 
                resource: SqlCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[SqlCollector]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                collector_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[SqlCollector]: ...

        @distributed_trace_async
        async def delete(
                self, 
                resource_group_name: str, 
                project_name: str, 
                collector_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                project_name: str, 
                collector_name: str, 
                **kwargs: Any
            ) -> SqlCollector: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[SqlCollector]: ...


    class azure.mgmt.migratecollectors.aio.operations.VmwareCollectorsOperationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                vm_ware_collector_name: str, 
                resource: VmwareCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[VmwareCollector]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                vm_ware_collector_name: str, 
                resource: VmwareCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[VmwareCollector]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                vm_ware_collector_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[VmwareCollector]: ...

        @distributed_trace_async
        async def delete(
                self, 
                resource_group_name: str, 
                project_name: str, 
                vm_ware_collector_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                project_name: str, 
                vm_ware_collector_name: str, 
                **kwargs: Any
            ) -> VmwareCollector: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[VmwareCollector]: ...


    class azure.mgmt.migratecollectors.aio.operations.WebAppCollectorOperationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                collector_name: str, 
                resource: WebAppCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[WebAppCollector]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                collector_name: str, 
                resource: WebAppCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[WebAppCollector]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                collector_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[WebAppCollector]: ...

        @distributed_trace_async
        async def delete(
                self, 
                resource_group_name: str, 
                project_name: str, 
                collector_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                project_name: str, 
                collector_name: str, 
                **kwargs: Any
            ) -> WebAppCollector: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[WebAppCollector]: ...


namespace azure.mgmt.migratecollectors.models

    class azure.mgmt.migratecollectors.models.CollectorAgentPropertiesBase(_Model):
        id: Optional[str]
        last_heartbeat_utc: Optional[datetime]
        spn_details: Optional[CollectorAgentSpnPropertiesBase]
        version: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                id: Optional[str] = ..., 
                last_heartbeat_utc: Optional[datetime] = ..., 
                spn_details: Optional[CollectorAgentSpnPropertiesBase] = ..., 
                version: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratecollectors.models.CollectorAgentSpnPropertiesBase(_Model):
        application_id: Optional[str]
        audience: Optional[str]
        authority: Optional[str]
        object_id: Optional[str]
        tenant_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                application_id: Optional[str] = ..., 
                audience: Optional[str] = ..., 
                authority: Optional[str] = ..., 
                object_id: Optional[str] = ..., 
                tenant_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratecollectors.models.CollectorPropertiesBase(_Model):
        created_timestamp: Optional[datetime]
        discovery_site_id: Optional[str]
        provisioning_state: Optional[Union[str, ProvisioningState]]
        updated_timestamp: Optional[datetime]

        @overload
        def __init__(
                self, 
                *, 
                discovery_site_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratecollectors.models.CollectorPropertiesBaseWithAgent(_Model):
        agent_properties: Optional[CollectorAgentPropertiesBase]
        created_timestamp: Optional[datetime]
        discovery_site_id: Optional[str]
        provisioning_state: Optional[Union[str, ProvisioningState]]
        updated_timestamp: Optional[datetime]

        @overload
        def __init__(
                self, 
                *, 
                agent_properties: Optional[CollectorAgentPropertiesBase] = ..., 
                discovery_site_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratecollectors.models.CreatedByType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        APPLICATION = "Application"
        KEY = "Key"
        MANAGED_IDENTITY = "ManagedIdentity"
        USER = "User"


    class azure.mgmt.migratecollectors.models.ErrorAdditionalInfo(_Model):
        info: Optional[Any]
        type: Optional[str]


    class azure.mgmt.migratecollectors.models.ErrorDetail(_Model):
        additional_info: Optional[list[ErrorAdditionalInfo]]
        code: Optional[str]
        details: Optional[list[ErrorDetail]]
        message: Optional[str]
        target: Optional[str]


    class azure.mgmt.migratecollectors.models.ErrorResponse(_Model):
        error: Optional[ErrorDetail]

        @overload
        def __init__(
                self, 
                *, 
                error: Optional[ErrorDetail] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratecollectors.models.HypervCollector(ProxyResource):
        id: str
        name: str
        properties: Optional[CollectorPropertiesBaseWithAgent]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[CollectorPropertiesBaseWithAgent] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratecollectors.models.ImportCollector(ProxyResource):
        id: str
        name: str
        properties: Optional[CollectorPropertiesBase]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[CollectorPropertiesBase] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratecollectors.models.ImportSqlCollector(ProxyResource):
        id: str
        name: str
        properties: Optional[ImportSqlCollectorProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[ImportSqlCollectorProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratecollectors.models.ImportSqlCollectorProperties(_Model):
        created_timestamp: Optional[datetime]
        discovery_site_id: Optional[str]
        provisioning_state: Optional[Union[str, ProvisioningState]]
        updated_timestamp: Optional[datetime]

        @overload
        def __init__(
                self, 
                *, 
                discovery_site_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratecollectors.models.ProvisioningState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACCEPTED = "Accepted"
        CANCELED = "Canceled"
        DELETING = "Deleting"
        FAILED = "Failed"
        PROVISIONING = "Provisioning"
        SUCCEEDED = "Succeeded"
        UPDATING = "Updating"


    class azure.mgmt.migratecollectors.models.ProxyResource(Resource):
        id: str
        name: str
        system_data: SystemData
        type: str


    class azure.mgmt.migratecollectors.models.Resource(_Model):
        id: Optional[str]
        name: Optional[str]
        system_data: Optional[SystemData]
        type: Optional[str]


    class azure.mgmt.migratecollectors.models.ServerCollector(ProxyResource):
        id: str
        name: str
        properties: Optional[CollectorPropertiesBaseWithAgent]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[CollectorPropertiesBaseWithAgent] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratecollectors.models.SqlCollector(ProxyResource):
        id: str
        name: str
        properties: Optional[CollectorPropertiesBaseWithAgent]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[CollectorPropertiesBaseWithAgent] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratecollectors.models.SystemData(_Model):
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


    class azure.mgmt.migratecollectors.models.VmwareCollector(ProxyResource):
        id: str
        name: str
        properties: Optional[CollectorPropertiesBaseWithAgent]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[CollectorPropertiesBaseWithAgent] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratecollectors.models.WebAppCollector(ProxyResource):
        id: str
        name: str
        properties: Optional[CollectorPropertiesBaseWithAgent]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[CollectorPropertiesBaseWithAgent] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


namespace azure.mgmt.migratecollectors.operations

    class azure.mgmt.migratecollectors.operations.HypervCollectorsOperationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                hyperv_collector_name: str, 
                resource: HypervCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[HypervCollector]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                hyperv_collector_name: str, 
                resource: HypervCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[HypervCollector]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                hyperv_collector_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[HypervCollector]: ...

        @distributed_trace
        def delete(
                self, 
                resource_group_name: str, 
                project_name: str, 
                hyperv_collector_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                project_name: str, 
                hyperv_collector_name: str, 
                **kwargs: Any
            ) -> HypervCollector: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> ItemPaged[HypervCollector]: ...


    class azure.mgmt.migratecollectors.operations.ImportCollectorsOperationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                import_collector_name: str, 
                resource: ImportCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ImportCollector]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                import_collector_name: str, 
                resource: ImportCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ImportCollector]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                import_collector_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ImportCollector]: ...

        @distributed_trace
        def delete(
                self, 
                resource_group_name: str, 
                project_name: str, 
                import_collector_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                project_name: str, 
                import_collector_name: str, 
                **kwargs: Any
            ) -> ImportCollector: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> ItemPaged[ImportCollector]: ...


    class azure.mgmt.migratecollectors.operations.ImportSqlCollectorOperationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                import_sql_collectors_name: str, 
                resource: ImportSqlCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ImportSqlCollector]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                import_sql_collectors_name: str, 
                resource: ImportSqlCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ImportSqlCollector]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                import_sql_collectors_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ImportSqlCollector]: ...

        @distributed_trace
        def delete(
                self, 
                resource_group_name: str, 
                project_name: str, 
                import_sql_collectors_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                project_name: str, 
                import_sql_collectors_name: str, 
                **kwargs: Any
            ) -> ImportSqlCollector: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> ItemPaged[ImportSqlCollector]: ...


    class azure.mgmt.migratecollectors.operations.ServerCollectorsOperationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                server_collector_name: str, 
                resource: ServerCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ServerCollector]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                server_collector_name: str, 
                resource: ServerCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ServerCollector]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                server_collector_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ServerCollector]: ...

        @distributed_trace
        def delete(
                self, 
                resource_group_name: str, 
                project_name: str, 
                server_collector_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                project_name: str, 
                server_collector_name: str, 
                **kwargs: Any
            ) -> ServerCollector: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> ItemPaged[ServerCollector]: ...


    class azure.mgmt.migratecollectors.operations.SqlCollectorOperationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                collector_name: str, 
                resource: SqlCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[SqlCollector]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                collector_name: str, 
                resource: SqlCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[SqlCollector]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                collector_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[SqlCollector]: ...

        @distributed_trace
        def delete(
                self, 
                resource_group_name: str, 
                project_name: str, 
                collector_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                project_name: str, 
                collector_name: str, 
                **kwargs: Any
            ) -> SqlCollector: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> ItemPaged[SqlCollector]: ...


    class azure.mgmt.migratecollectors.operations.VmwareCollectorsOperationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                vm_ware_collector_name: str, 
                resource: VmwareCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[VmwareCollector]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                vm_ware_collector_name: str, 
                resource: VmwareCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[VmwareCollector]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                vm_ware_collector_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[VmwareCollector]: ...

        @distributed_trace
        def delete(
                self, 
                resource_group_name: str, 
                project_name: str, 
                vm_ware_collector_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                project_name: str, 
                vm_ware_collector_name: str, 
                **kwargs: Any
            ) -> VmwareCollector: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> ItemPaged[VmwareCollector]: ...


    class azure.mgmt.migratecollectors.operations.WebAppCollectorOperationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                collector_name: str, 
                resource: WebAppCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[WebAppCollector]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                collector_name: str, 
                resource: WebAppCollector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[WebAppCollector]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                collector_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[WebAppCollector]: ...

        @distributed_trace
        def delete(
                self, 
                resource_group_name: str, 
                project_name: str, 
                collector_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                project_name: str, 
                collector_name: str, 
                **kwargs: Any
            ) -> WebAppCollector: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> ItemPaged[WebAppCollector]: ...


namespace azure.mgmt.migratecollectors.types

    class azure.mgmt.migratecollectors.types.CollectorAgentPropertiesBase(TypedDict, total=False):
        key "id": str
        key "lastHeartbeatUtc": str
        key "spnDetails": ForwardRef('CollectorAgentSpnPropertiesBase', module='types')
        key "version": str
        id: str
        lastHeartbeatUtc: str
        spnDetails: CollectorAgentSpnPropertiesBase
        version: str


    class azure.mgmt.migratecollectors.types.CollectorAgentSpnPropertiesBase(TypedDict, total=False):
        key "applicationId": str
        key "audience": str
        key "authority": str
        key "objectId": str
        key "tenantId": str
        applicationId: str
        audience: str
        authority: str
        objectId: str
        tenantId: str


    class azure.mgmt.migratecollectors.types.CollectorPropertiesBase(TypedDict, total=False):
        key "createdTimestamp": str
        key "discoverySiteId": str
        key "provisioningState": Union[str, ProvisioningState]
        key "updatedTimestamp": str
        createdTimestamp: str
        discoverySiteId: str
        provisioningState: Union[str, ProvisioningState]
        updatedTimestamp: str


    class azure.mgmt.migratecollectors.types.CollectorPropertiesBaseWithAgent(TypedDict, total=False):
        key "agentProperties": ForwardRef('CollectorAgentPropertiesBase', module='types')
        key "createdTimestamp": str
        key "discoverySiteId": str
        key "provisioningState": Union[str, ProvisioningState]
        key "updatedTimestamp": str
        agentProperties: CollectorAgentPropertiesBase
        createdTimestamp: str
        discoverySiteId: str
        provisioningState: Union[str, ProvisioningState]
        updatedTimestamp: str


    class azure.mgmt.migratecollectors.types.HypervCollector(ProxyResource, total=False):
        key "id": str
        key "name": str
        key "properties": ForwardRef('CollectorPropertiesBaseWithAgent', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        properties: CollectorPropertiesBaseWithAgent
        systemData: SystemData
        type: str


    class azure.mgmt.migratecollectors.types.ImportCollector(ProxyResource, total=False):
        key "id": str
        key "name": str
        key "properties": ForwardRef('CollectorPropertiesBase', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        properties: CollectorPropertiesBase
        systemData: SystemData
        type: str


    class azure.mgmt.migratecollectors.types.ImportSqlCollector(ProxyResource, total=False):
        key "id": str
        key "name": str
        key "properties": ForwardRef('ImportSqlCollectorProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        properties: ImportSqlCollectorProperties
        systemData: SystemData
        type: str


    class azure.mgmt.migratecollectors.types.ImportSqlCollectorProperties(TypedDict, total=False):
        key "createdTimestamp": str
        key "discoverySiteId": str
        key "provisioningState": Union[str, ProvisioningState]
        key "updatedTimestamp": str
        createdTimestamp: str
        discoverySiteId: str
        provisioningState: Union[str, ProvisioningState]
        updatedTimestamp: str


    class azure.mgmt.migratecollectors.types.ProxyResource(Resource, total=False):
        key "id": str
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        systemData: SystemData
        type: str


    class azure.mgmt.migratecollectors.types.Resource(TypedDict, total=False):
        key "id": str
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        systemData: SystemData
        type: str


    class azure.mgmt.migratecollectors.types.ServerCollector(ProxyResource, total=False):
        key "id": str
        key "name": str
        key "properties": ForwardRef('CollectorPropertiesBaseWithAgent', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        properties: CollectorPropertiesBaseWithAgent
        systemData: SystemData
        type: str


    class azure.mgmt.migratecollectors.types.SqlCollector(ProxyResource, total=False):
        key "id": str
        key "name": str
        key "properties": ForwardRef('CollectorPropertiesBaseWithAgent', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        properties: CollectorPropertiesBaseWithAgent
        systemData: SystemData
        type: str


    class azure.mgmt.migratecollectors.types.SystemData(TypedDict, total=False):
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


    class azure.mgmt.migratecollectors.types.VmwareCollector(ProxyResource, total=False):
        key "id": str
        key "name": str
        key "properties": ForwardRef('CollectorPropertiesBaseWithAgent', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        properties: CollectorPropertiesBaseWithAgent
        systemData: SystemData
        type: str


    class azure.mgmt.migratecollectors.types.WebAppCollector(ProxyResource, total=False):
        key "id": str
        key "name": str
        key "properties": ForwardRef('CollectorPropertiesBaseWithAgent', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        properties: CollectorPropertiesBaseWithAgent
        systemData: SystemData
        type: str


```