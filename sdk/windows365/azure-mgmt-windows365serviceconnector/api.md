```py
namespace azure.mgmt.windows365serviceconnector

    class azure.mgmt.windows365serviceconnector.Windows365ServiceConnectorMgmtClient: implements ContextManager 
        operations: Operations
        service_connector: ServiceConnectorOperations

        def __init__(
                self, 
                credential: TokenCredential, 
                subscription_id: str, 
                base_url: Optional[str] = None, 
                *, 
                api_version: str = ..., 
                cloud_setting: Optional[AzureClouds] = ..., 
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


namespace azure.mgmt.windows365serviceconnector.aio

    class azure.mgmt.windows365serviceconnector.aio.Windows365ServiceConnectorMgmtClient: implements AsyncContextManager 
        operations: Operations
        service_connector: ServiceConnectorOperations

        def __init__(
                self, 
                credential: AsyncTokenCredential, 
                subscription_id: str, 
                base_url: Optional[str] = None, 
                *, 
                api_version: str = ..., 
                cloud_setting: Optional[AzureClouds] = ..., 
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


namespace azure.mgmt.windows365serviceconnector.aio.operations

    class azure.mgmt.windows365serviceconnector.aio.operations.Operations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> AsyncItemPaged[Operation]: ...


    class azure.mgmt.windows365serviceconnector.aio.operations.ServiceConnectorOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def create_or_update(
                self, 
                resource_group_name: str, 
                service_connector_name: str, 
                resource: ServiceConnector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ServiceConnector: ...

        @overload
        async def create_or_update(
                self, 
                resource_group_name: str, 
                service_connector_name: str, 
                resource: ServiceConnector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ServiceConnector: ...

        @overload
        async def create_or_update(
                self, 
                resource_group_name: str, 
                service_connector_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ServiceConnector: ...

        @distributed_trace_async
        async def delete(
                self, 
                resource_group_name: str, 
                service_connector_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                service_connector_name: str, 
                **kwargs: Any
            ) -> ServiceConnector: ...

        @distributed_trace
        def list_by_resource_group(
                self, 
                resource_group_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[ServiceConnector]: ...

        @distributed_trace
        def list_by_subscription(self, **kwargs: Any) -> AsyncItemPaged[ServiceConnector]: ...

        @overload
        async def update(
                self, 
                resource_group_name: str, 
                service_connector_name: str, 
                properties: ServiceConnectorUpdate, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ServiceConnector: ...

        @overload
        async def update(
                self, 
                resource_group_name: str, 
                service_connector_name: str, 
                properties: ServiceConnectorUpdate, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ServiceConnector: ...

        @overload
        async def update(
                self, 
                resource_group_name: str, 
                service_connector_name: str, 
                properties: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ServiceConnector: ...


namespace azure.mgmt.windows365serviceconnector.models

    class azure.mgmt.windows365serviceconnector.models.ActionType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INTERNAL = "Internal"


    class azure.mgmt.windows365serviceconnector.models.CreatedByType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        APPLICATION = "Application"
        KEY = "Key"
        MANAGED_IDENTITY = "ManagedIdentity"
        USER = "User"


    class azure.mgmt.windows365serviceconnector.models.ErrorAdditionalInfo(_Model):
        info: Optional[Any]
        type: Optional[str]


    class azure.mgmt.windows365serviceconnector.models.ErrorDetail(_Model):
        additional_info: Optional[list[ErrorAdditionalInfo]]
        code: Optional[str]
        details: Optional[list[ErrorDetail]]
        message: Optional[str]
        target: Optional[str]


    class azure.mgmt.windows365serviceconnector.models.ErrorResponse(_Model):
        error: Optional[ErrorDetail]

        @overload
        def __init__(
                self, 
                *, 
                error: Optional[ErrorDetail] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.windows365serviceconnector.models.ManagedServiceIdentity(_Model):
        principal_id: Optional[str]
        tenant_id: Optional[str]
        type: Union[str, ManagedServiceIdentityType]
        user_assigned_identities: Optional[dict[str, UserAssignedIdentity]]

        @overload
        def __init__(
                self, 
                *, 
                type: Union[str, ManagedServiceIdentityType], 
                user_assigned_identities: Optional[dict[str, UserAssignedIdentity]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.windows365serviceconnector.models.ManagedServiceIdentityType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        NONE = "None"
        SYSTEM_ASSIGNED = "SystemAssigned"
        SYSTEM_ASSIGNED_USER_ASSIGNED = "SystemAssigned,UserAssigned"
        USER_ASSIGNED = "UserAssigned"


    class azure.mgmt.windows365serviceconnector.models.Operation(_Model):
        action_type: Optional[Union[str, ActionType]]
        display: Optional[OperationDisplay]
        is_data_action: Optional[bool]
        name: Optional[str]
        origin: Optional[Union[str, Origin]]

        @overload
        def __init__(
                self, 
                *, 
                display: Optional[OperationDisplay] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.windows365serviceconnector.models.OperationDisplay(_Model):
        description: Optional[str]
        operation: Optional[str]
        provider: Optional[str]
        resource: Optional[str]


    class azure.mgmt.windows365serviceconnector.models.Origin(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        SYSTEM = "system"
        USER = "user"
        USER_SYSTEM = "user,system"


    class azure.mgmt.windows365serviceconnector.models.Resource(_Model):
        id: Optional[str]
        name: Optional[str]
        system_data: Optional[SystemData]
        type: Optional[str]


    class azure.mgmt.windows365serviceconnector.models.ResourceProvisioningState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CANCELED = "Canceled"
        FAILED = "Failed"
        SUCCEEDED = "Succeeded"


    class azure.mgmt.windows365serviceconnector.models.ServiceConnector(TrackedResource):
        id: str
        identity: Optional[ManagedServiceIdentity]
        location: str
        name: str
        properties: Optional[ServiceConnectorProperties]
        system_data: SystemData
        tags: dict[str, str]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                identity: Optional[ManagedServiceIdentity] = ..., 
                location: str, 
                properties: Optional[ServiceConnectorProperties] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.windows365serviceconnector.models.ServiceConnectorProperties(_Model):
        provisioning_state: Optional[Union[str, ResourceProvisioningState]]
        target_resource_identity_mappings: Optional[list[TargetResourceIdentityMapping]]

        @overload
        def __init__(
                self, 
                *, 
                target_resource_identity_mappings: Optional[list[TargetResourceIdentityMapping]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.windows365serviceconnector.models.ServiceConnectorUpdate(_Model):
        identity: Optional[ManagedServiceIdentity]
        properties: Optional[ServiceConnectorUpdateProperties]
        tags: Optional[dict[str, str]]

        @overload
        def __init__(
                self, 
                *, 
                identity: Optional[ManagedServiceIdentity] = ..., 
                properties: Optional[ServiceConnectorUpdateProperties] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.windows365serviceconnector.models.ServiceConnectorUpdateProperties(_Model):
        target_resource_identity_mappings: Optional[list[TargetResourceIdentityMapping]]

        @overload
        def __init__(
                self, 
                *, 
                target_resource_identity_mappings: Optional[list[TargetResourceIdentityMapping]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.windows365serviceconnector.models.SystemData(_Model):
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


    class azure.mgmt.windows365serviceconnector.models.TargetResourceIdentityMapping(_Model):
        principal_id: str
        target_resource_id: str

        @overload
        def __init__(
                self, 
                *, 
                principal_id: str, 
                target_resource_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.windows365serviceconnector.models.TrackedResource(Resource):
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


    class azure.mgmt.windows365serviceconnector.models.UserAssignedIdentity(_Model):
        client_id: Optional[str]
        principal_id: Optional[str]


namespace azure.mgmt.windows365serviceconnector.operations

    class azure.mgmt.windows365serviceconnector.operations.Operations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> ItemPaged[Operation]: ...


    class azure.mgmt.windows365serviceconnector.operations.ServiceConnectorOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def create_or_update(
                self, 
                resource_group_name: str, 
                service_connector_name: str, 
                resource: ServiceConnector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ServiceConnector: ...

        @overload
        def create_or_update(
                self, 
                resource_group_name: str, 
                service_connector_name: str, 
                resource: ServiceConnector, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ServiceConnector: ...

        @overload
        def create_or_update(
                self, 
                resource_group_name: str, 
                service_connector_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ServiceConnector: ...

        @distributed_trace
        def delete(
                self, 
                resource_group_name: str, 
                service_connector_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                service_connector_name: str, 
                **kwargs: Any
            ) -> ServiceConnector: ...

        @distributed_trace
        def list_by_resource_group(
                self, 
                resource_group_name: str, 
                **kwargs: Any
            ) -> ItemPaged[ServiceConnector]: ...

        @distributed_trace
        def list_by_subscription(self, **kwargs: Any) -> ItemPaged[ServiceConnector]: ...

        @overload
        def update(
                self, 
                resource_group_name: str, 
                service_connector_name: str, 
                properties: ServiceConnectorUpdate, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ServiceConnector: ...

        @overload
        def update(
                self, 
                resource_group_name: str, 
                service_connector_name: str, 
                properties: ServiceConnectorUpdate, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ServiceConnector: ...

        @overload
        def update(
                self, 
                resource_group_name: str, 
                service_connector_name: str, 
                properties: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> ServiceConnector: ...


namespace azure.mgmt.windows365serviceconnector.types

    class azure.mgmt.windows365serviceconnector.types.ManagedServiceIdentity(TypedDict, total=False):
        key "principalId": str
        key "tenantId": str
        key "type": Required[Union[str, ManagedServiceIdentityType]]
        principalId: str
        tenantId: str
        type: Union[str, ManagedServiceIdentityType]
        userAssignedIdentities: dict[str, UserAssignedIdentity]


    class azure.mgmt.windows365serviceconnector.types.Resource(TypedDict, total=False):
        key "id": str
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        systemData: SystemData
        type: str


    class azure.mgmt.windows365serviceconnector.types.ServiceConnector(TrackedResource):
        key "id": str
        key "identity": ForwardRef('ManagedServiceIdentity', module='types')
        key "location": Required[str]
        key "name": str
        key "properties": ForwardRef('ServiceConnectorProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        identity: ManagedServiceIdentity
        location: str
        name: str
        properties: ServiceConnectorProperties
        systemData: SystemData
        tags: dict[str, str]
        type: str


    class azure.mgmt.windows365serviceconnector.types.ServiceConnectorProperties(TypedDict, total=False):
        key "provisioningState": Union[str, ResourceProvisioningState]
        provisioningState: Union[str, ResourceProvisioningState]
        targetResourceIdentityMappings: list[TargetResourceIdentityMapping]


    class azure.mgmt.windows365serviceconnector.types.ServiceConnectorUpdate(TypedDict, total=False):
        key "identity": ForwardRef('ManagedServiceIdentity', module='types')
        key "properties": ForwardRef('ServiceConnectorUpdateProperties', module='types')
        identity: ManagedServiceIdentity
        properties: ServiceConnectorUpdateProperties
        tags: dict[str, str]


    class azure.mgmt.windows365serviceconnector.types.ServiceConnectorUpdateProperties(TypedDict, total=False):
        targetResourceIdentityMappings: list[TargetResourceIdentityMapping]


    class azure.mgmt.windows365serviceconnector.types.SystemData(TypedDict, total=False):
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


    class azure.mgmt.windows365serviceconnector.types.TargetResourceIdentityMapping(TypedDict, total=False):
        key "principalId": Required[str]
        key "targetResourceId": Required[str]
        principalId: str
        targetResourceId: str


    class azure.mgmt.windows365serviceconnector.types.TrackedResource(Resource):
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


    class azure.mgmt.windows365serviceconnector.types.UserAssignedIdentity(TypedDict, total=False):
        key "clientId": str
        key "principalId": str
        clientId: str
        principalId: str


```