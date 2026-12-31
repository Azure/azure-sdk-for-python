```py
namespace azure.mgmt.foundrylocal

    class azure.mgmt.foundrylocal.FoundryLocalMgmtClient: implements ContextManager 
        model_deployments: ModelDeploymentsOperations
        models_services: ModelsServicesOperations
        operations: Operations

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


namespace azure.mgmt.foundrylocal.aio

    class azure.mgmt.foundrylocal.aio.FoundryLocalMgmtClient: implements AsyncContextManager 
        model_deployments: ModelDeploymentsOperations
        models_services: ModelsServicesOperations
        operations: Operations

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


namespace azure.mgmt.foundrylocal.aio.operations

    class azure.mgmt.foundrylocal.aio.operations.ModelDeploymentsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                model_deployment_name: str, 
                resource: ModelDeployment, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ModelDeployment]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                model_deployment_name: str, 
                resource: ModelDeployment, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ModelDeployment]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                model_deployment_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ModelDeployment]: ...

        @distributed_trace_async
        async def begin_delete(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                model_deployment_name: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @overload
        async def begin_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                model_deployment_name: str, 
                properties: ModelDeploymentUpdate, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ModelDeployment]: ...

        @overload
        async def begin_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                model_deployment_name: str, 
                properties: ModelDeploymentUpdate, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ModelDeployment]: ...

        @overload
        async def begin_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                model_deployment_name: str, 
                properties: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ModelDeployment]: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                model_deployment_name: str, 
                **kwargs: Any
            ) -> ModelDeployment: ...

        @distributed_trace
        def list_by_models_service(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[ModelDeployment]: ...


    class azure.mgmt.foundrylocal.aio.operations.ModelsServicesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                resource: ModelsService, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ModelsService]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                resource: ModelsService, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ModelsService]: ...

        @overload
        async def begin_create_or_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ModelsService]: ...

        @distributed_trace_async
        async def begin_delete(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                **kwargs: Any
            ) -> AsyncLROPoller[None]: ...

        @overload
        async def begin_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                properties: ModelsServiceUpdate, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ModelsService]: ...

        @overload
        async def begin_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                properties: ModelsServiceUpdate, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ModelsService]: ...

        @overload
        async def begin_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                properties: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[ModelsService]: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                **kwargs: Any
            ) -> ModelsService: ...

        @distributed_trace
        def list_by_resource_group(
                self, 
                resource_group_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[ModelsService]: ...

        @distributed_trace
        def list_by_subscription(self, **kwargs: Any) -> AsyncItemPaged[ModelsService]: ...


    class azure.mgmt.foundrylocal.aio.operations.Operations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> AsyncItemPaged[Operation]: ...


namespace azure.mgmt.foundrylocal.models

    class azure.mgmt.foundrylocal.models.ActionType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INTERNAL = "Internal"


    class azure.mgmt.foundrylocal.models.AzureMlCustomModelSource(CustomModelSource, discriminator='AzureML'):
        asset_id: Optional[str]
        kind: Literal[CustomModelSourceKind.AZURE_ML]
        model: Optional[str]
        registry: Optional[str]
        tag: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                asset_id: Optional[str] = ..., 
                model: Optional[str] = ..., 
                registry: Optional[str] = ..., 
                tag: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.CatalogModel(DeploymentModel, discriminator='Catalog'):
        asset_id: str
        kind: Literal[ModelKind.CATALOG]

        @overload
        def __init__(
                self, 
                *, 
                asset_id: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.ComputeType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CPU = "Cpu"
        GPU = "Gpu"


    class azure.mgmt.foundrylocal.models.CreatedByType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        APPLICATION = "Application"
        KEY = "Key"
        MANAGED_IDENTITY = "ManagedIdentity"
        USER = "User"


    class azure.mgmt.foundrylocal.models.CustomModel(DeploymentModel, discriminator='Custom'):
        kind: Literal[ModelKind.CUSTOM]
        source: CustomModelSource
        task: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                source: CustomModelSource, 
                task: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.CustomModelSource(_Model):
        kind: str

        @overload
        def __init__(
                self, 
                *, 
                kind: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.CustomModelSourceKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_ML = "AzureML"


    class azure.mgmt.foundrylocal.models.DeploymentModel(_Model):
        kind: str

        @overload
        def __init__(
                self, 
                *, 
                kind: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.EndpointConfig(_Model):
        exposure: Optional[Union[str, EndpointExposure]]
        host: Optional[str]
        path: Optional[str]
        rewrite_path: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                exposure: Optional[Union[str, EndpointExposure]] = ..., 
                host: Optional[str] = ..., 
                path: Optional[str] = ..., 
                rewrite_path: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.EndpointConfigUpdate(_Model):
        exposure: Optional[Union[str, EndpointExposure]]
        host: Optional[str]
        path: Optional[str]
        rewrite_path: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                exposure: Optional[Union[str, EndpointExposure]] = ..., 
                host: Optional[str] = ..., 
                path: Optional[str] = ..., 
                rewrite_path: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.EndpointExposure(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EXTERNAL = "External"
        INTERNAL = "Internal"
        NONE = "None"


    class azure.mgmt.foundrylocal.models.EppConfig(_Model):
        enabled: Optional[bool]

        @overload
        def __init__(
                self, 
                *, 
                enabled: Optional[bool] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.ErrorAdditionalInfo(_Model):
        info: Optional[Any]
        type: Optional[str]


    class azure.mgmt.foundrylocal.models.ErrorDetail(_Model):
        additional_info: Optional[list[ErrorAdditionalInfo]]
        code: Optional[str]
        details: Optional[list[ErrorDetail]]
        message: Optional[str]
        target: Optional[str]


    class azure.mgmt.foundrylocal.models.ErrorResponse(_Model):
        error: Optional[ErrorDetail]

        @overload
        def __init__(
                self, 
                *, 
                error: Optional[ErrorDetail] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.ExtendedLocation(_Model):
        name: str
        type: Union[str, ExtendedLocationType]

        @overload
        def __init__(
                self, 
                *, 
                name: str, 
                type: Union[str, ExtendedLocationType]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.ExtendedLocationType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CUSTOM_LOCATION = "CustomLocation"
        EDGE_ZONE = "EdgeZone"


    class azure.mgmt.foundrylocal.models.MaasFormat(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        OPEN_AI = "OpenAI"


    class azure.mgmt.foundrylocal.models.MaasModel(DeploymentModel, discriminator='Maas'):
        backend_ref: str
        format: Union[str, MaasFormat]
        kind: Literal[ModelKind.MAAS]
        maas_deployment_name: str
        model_name: str
        model_version: str
        sku: MaasSku

        @overload
        def __init__(
                self, 
                *, 
                backend_ref: str, 
                format: Union[str, MaasFormat], 
                maas_deployment_name: str, 
                model_name: str, 
                model_version: str, 
                sku: MaasSku
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.MaasSku(_Model):
        capacity: int
        name: str

        @overload
        def __init__(
                self, 
                *, 
                capacity: int, 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.ModelDeployment(TrackedResource):
        extended_location: ExtendedLocation
        id: str
        location: str
        name: str
        properties: ModelDeploymentProperties
        system_data: SystemData
        tags: dict[str, str]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                extended_location: ExtendedLocation, 
                location: str, 
                properties: ModelDeploymentProperties, 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.ModelDeploymentCondition(_Model):
        last_transition_time: Optional[datetime]
        message: Optional[str]
        reason: Optional[str]
        status: Union[str, ModelDeploymentConditionStatus]
        type: Union[str, ModelDeploymentConditionType]

        @overload
        def __init__(
                self, 
                *, 
                last_transition_time: Optional[datetime] = ..., 
                message: Optional[str] = ..., 
                reason: Optional[str] = ..., 
                status: Union[str, ModelDeploymentConditionStatus], 
                type: Union[str, ModelDeploymentConditionType]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.ModelDeploymentConditionStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FALSE = "False"
        TRUE = "True"
        UNKNOWN = "Unknown"


    class azure.mgmt.foundrylocal.models.ModelDeploymentConditionType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AVAILABLE = "Available"
        DEGRADED = "Degraded"
        PROGRESSING = "Progressing"


    class azure.mgmt.foundrylocal.models.ModelDeploymentPhase(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CREATING = "Creating"
        ERROR = "Error"
        PENDING = "Pending"
        RUNNING = "Running"
        STARTING = "Starting"
        TERMINATING = "Terminating"
        UPDATING = "Updating"


    class azure.mgmt.foundrylocal.models.ModelDeploymentProperties(_Model):
        compute: Optional[Union[str, ComputeType]]
        display_name: Optional[str]
        endpoint: Optional[EndpointConfig]
        model: DeploymentModel
        node_selector: Optional[dict[str, str]]
        provisioning_state: Optional[Union[str, ProvisioningState]]
        replicas: Optional[int]
        resources: Optional[ResourceRequirements]
        runtime: Optional[Union[str, RuntimeType]]
        status: Optional[ModelDeploymentStatus]
        tolerations: Optional[list[Toleration]]
        vllm_config: Optional[VllmConfig]
        workload_type: Optional[Union[str, WorkloadType]]

        @overload
        def __init__(
                self, 
                *, 
                compute: Optional[Union[str, ComputeType]] = ..., 
                display_name: Optional[str] = ..., 
                endpoint: Optional[EndpointConfig] = ..., 
                model: DeploymentModel, 
                node_selector: Optional[dict[str, str]] = ..., 
                replicas: Optional[int] = ..., 
                resources: Optional[ResourceRequirements] = ..., 
                runtime: Optional[Union[str, RuntimeType]] = ..., 
                tolerations: Optional[list[Toleration]] = ..., 
                vllm_config: Optional[VllmConfig] = ..., 
                workload_type: Optional[Union[str, WorkloadType]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.ModelDeploymentStatus(_Model):
        conditions: Optional[list[ModelDeploymentCondition]]
        effective_compute: Optional[Union[str, ComputeType]]
        effective_runtime: Optional[Union[str, RuntimeType]]
        endpoint_url: Optional[str]
        last_observed_at: Optional[datetime]
        message: Optional[str]
        phase: Optional[Union[str, ModelDeploymentPhase]]
        ready_replicas: Optional[int]
        resolved_model: Optional[ResolvedModel]

        @overload
        def __init__(
                self, 
                *, 
                conditions: Optional[list[ModelDeploymentCondition]] = ..., 
                effective_compute: Optional[Union[str, ComputeType]] = ..., 
                effective_runtime: Optional[Union[str, RuntimeType]] = ..., 
                endpoint_url: Optional[str] = ..., 
                last_observed_at: Optional[datetime] = ..., 
                message: Optional[str] = ..., 
                phase: Optional[Union[str, ModelDeploymentPhase]] = ..., 
                ready_replicas: Optional[int] = ..., 
                resolved_model: Optional[ResolvedModel] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.ModelDeploymentUpdate(_Model):
        properties: Optional[ModelDeploymentUpdateProperties]
        tags: Optional[dict[str, str]]

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[ModelDeploymentUpdateProperties] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.ModelDeploymentUpdateProperties(_Model):
        display_name: Optional[str]
        endpoint: Optional[EndpointConfigUpdate]
        node_selector: Optional[dict[str, str]]
        replicas: Optional[int]
        resources: Optional[ResourceRequirements]
        tolerations: Optional[list[Toleration]]
        vllm_config: Optional[VllmConfig]

        @overload
        def __init__(
                self, 
                *, 
                display_name: Optional[str] = ..., 
                endpoint: Optional[EndpointConfigUpdate] = ..., 
                node_selector: Optional[dict[str, str]] = ..., 
                replicas: Optional[int] = ..., 
                resources: Optional[ResourceRequirements] = ..., 
                tolerations: Optional[list[Toleration]] = ..., 
                vllm_config: Optional[VllmConfig] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.ModelKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CATALOG = "Catalog"
        CUSTOM = "Custom"
        MAAS = "Maas"


    class azure.mgmt.foundrylocal.models.ModelsService(TrackedResource):
        extended_location: ExtendedLocation
        id: str
        location: str
        name: str
        properties: Optional[ModelsServiceProperties]
        system_data: SystemData
        tags: dict[str, str]
        type: str

        @overload
        def __init__(
                self, 
                *, 
                extended_location: ExtendedLocation, 
                location: str, 
                properties: Optional[ModelsServiceProperties] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.ModelsServiceProperties(_Model):
        display_name: Optional[str]
        provisioning_state: Optional[Union[str, ProvisioningState]]
        status: Optional[ModelsServiceStatus]

        @overload
        def __init__(
                self, 
                *, 
                display_name: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.ModelsServiceStatus(_Model):
        message: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                message: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.ModelsServiceUpdate(_Model):
        properties: Optional[ModelsServiceUpdateProperties]
        tags: Optional[dict[str, str]]

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[ModelsServiceUpdateProperties] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.ModelsServiceUpdateProperties(_Model):
        display_name: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                display_name: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.Operation(_Model):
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


    class azure.mgmt.foundrylocal.models.OperationDisplay(_Model):
        description: Optional[str]
        operation: Optional[str]
        provider: Optional[str]
        resource: Optional[str]


    class azure.mgmt.foundrylocal.models.Origin(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        SYSTEM = "system"
        USER = "user"
        USER_SYSTEM = "user,system"


    class azure.mgmt.foundrylocal.models.ProvisioningState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACCEPTED = "Accepted"
        CANCELED = "Canceled"
        DELETING = "Deleting"
        FAILED = "Failed"
        PROVISIONING = "Provisioning"
        SUCCEEDED = "Succeeded"


    class azure.mgmt.foundrylocal.models.ResolvedModel(_Model):
        asset_id: Optional[str]
        name: Optional[str]
        variant: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                asset_id: Optional[str] = ..., 
                name: Optional[str] = ..., 
                variant: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.Resource(_Model):
        id: Optional[str]
        name: Optional[str]
        system_data: Optional[SystemData]
        type: Optional[str]


    class azure.mgmt.foundrylocal.models.ResourceLimits(_Model):
        cpu: Optional[str]
        gpu: Optional[int]
        memory: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                cpu: Optional[str] = ..., 
                gpu: Optional[int] = ..., 
                memory: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.ResourceRequests(_Model):
        cpu: Optional[str]
        memory: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                cpu: Optional[str] = ..., 
                memory: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.ResourceRequirements(_Model):
        limits: Optional[ResourceLimits]
        requests: Optional[ResourceRequests]

        @overload
        def __init__(
                self, 
                *, 
                limits: Optional[ResourceLimits] = ..., 
                requests: Optional[ResourceRequests] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.RuntimeType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MAAS = "Maas"
        ONNX_GENAI = "OnnxGenai"
        VLLM = "Vllm"


    class azure.mgmt.foundrylocal.models.SystemData(_Model):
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


    class azure.mgmt.foundrylocal.models.Toleration(_Model):
        effect: Union[str, TolerationEffect]
        key: str
        operator: Union[str, TolerationOperator]
        toleration_seconds: Optional[int]
        value: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                effect: Union[str, TolerationEffect], 
                key: str, 
                operator: Union[str, TolerationOperator], 
                toleration_seconds: Optional[int] = ..., 
                value: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.TolerationEffect(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        NO_EXECUTE = "NoExecute"
        NO_SCHEDULE = "NoSchedule"
        PREFER_NO_SCHEDULE = "PreferNoSchedule"


    class azure.mgmt.foundrylocal.models.TolerationOperator(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EQUAL = "Equal"
        EXISTS = "Exists"


    class azure.mgmt.foundrylocal.models.TrackedResource(Resource):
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


    class azure.mgmt.foundrylocal.models.VllmConfig(_Model):
        epp: Optional[EppConfig]
        model_cache_storage_gi: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                epp: Optional[EppConfig] = ..., 
                model_cache_storage_gi: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.foundrylocal.models.WorkloadType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        GENERATIVE = "Generative"
        PREDICTIVE = "Predictive"


namespace azure.mgmt.foundrylocal.operations

    class azure.mgmt.foundrylocal.operations.ModelDeploymentsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                model_deployment_name: str, 
                resource: ModelDeployment, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ModelDeployment]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                model_deployment_name: str, 
                resource: ModelDeployment, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ModelDeployment]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                model_deployment_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ModelDeployment]: ...

        @distributed_trace
        def begin_delete(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                model_deployment_name: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @overload
        def begin_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                model_deployment_name: str, 
                properties: ModelDeploymentUpdate, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ModelDeployment]: ...

        @overload
        def begin_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                model_deployment_name: str, 
                properties: ModelDeploymentUpdate, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ModelDeployment]: ...

        @overload
        def begin_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                model_deployment_name: str, 
                properties: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ModelDeployment]: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                model_deployment_name: str, 
                **kwargs: Any
            ) -> ModelDeployment: ...

        @distributed_trace
        def list_by_models_service(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                **kwargs: Any
            ) -> ItemPaged[ModelDeployment]: ...


    class azure.mgmt.foundrylocal.operations.ModelsServicesOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                resource: ModelsService, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ModelsService]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                resource: ModelsService, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ModelsService]: ...

        @overload
        def begin_create_or_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ModelsService]: ...

        @distributed_trace
        def begin_delete(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                **kwargs: Any
            ) -> LROPoller[None]: ...

        @overload
        def begin_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                properties: ModelsServiceUpdate, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ModelsService]: ...

        @overload
        def begin_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                properties: ModelsServiceUpdate, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ModelsService]: ...

        @overload
        def begin_update(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                properties: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[ModelsService]: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                models_service_name: str, 
                **kwargs: Any
            ) -> ModelsService: ...

        @distributed_trace
        def list_by_resource_group(
                self, 
                resource_group_name: str, 
                **kwargs: Any
            ) -> ItemPaged[ModelsService]: ...

        @distributed_trace
        def list_by_subscription(self, **kwargs: Any) -> ItemPaged[ModelsService]: ...


    class azure.mgmt.foundrylocal.operations.Operations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list(self, **kwargs: Any) -> ItemPaged[Operation]: ...


namespace azure.mgmt.foundrylocal.types

    class azure.mgmt.foundrylocal.types.AzureMlCustomModelSource(TypedDict, total=False):
        key "assetId": str
        key "kind": Required[Literal[CustomModelSourceKind.AZURE_ML]]
        key "model": str
        key "registry": str
        key "tag": str
        assetId: str
        kind: Literal[CustomModelSourceKind.AZURE_ML]
        model: str
        registry: str
        tag: str


    class azure.mgmt.foundrylocal.types.CatalogModel(TypedDict, total=False):
        key "assetId": Required[str]
        key "kind": Required[Literal[ModelKind.CATALOG]]
        assetId: str
        kind: Literal[ModelKind.CATALOG]


    class azure.mgmt.foundrylocal.types.CustomModel(TypedDict, total=False):
        key "kind": Required[Literal[ModelKind.CUSTOM]]
        key "source": Required[CustomModelSource]
        key "task": str
        kind: Literal[ModelKind.CUSTOM]
        source: CustomModelSource
        task: str


    class azure.mgmt.foundrylocal.types.CustomModelSource(TypedDict, total=False):
        key "assetId": str
        key "kind": Required[Literal[CustomModelSourceKind.AZURE_ML]]
        key "model": str
        key "registry": str
        key "tag": str
        assetId: str
        kind: Literal[CustomModelSourceKind.AZURE_ML]
        model: str
        registry: str
        tag: str


    class azure.mgmt.foundrylocal.types.CustomModelSourceKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_ML = "AzureML"


    class azure.mgmt.foundrylocal.types.EndpointConfig(TypedDict, total=False):
        key "exposure": Union[str, EndpointExposure]
        key "host": str
        key "path": str
        key "rewritePath": str
        exposure: Union[str, EndpointExposure]
        host: str
        path: str
        rewritePath: str


    class azure.mgmt.foundrylocal.types.EndpointConfigUpdate(TypedDict, total=False):
        key "exposure": Union[str, EndpointExposure]
        key "host": str
        key "path": str
        key "rewritePath": str
        exposure: Union[str, EndpointExposure]
        host: str
        path: str
        rewritePath: str


    class azure.mgmt.foundrylocal.types.EppConfig(TypedDict, total=False):
        key "enabled": bool
        enabled: bool


    class azure.mgmt.foundrylocal.types.ExtendedLocation(TypedDict, total=False):
        key "name": Required[str]
        key "type": Required[Union[str, ExtendedLocationType]]
        name: str
        type: Union[str, ExtendedLocationType]


    class azure.mgmt.foundrylocal.types.MaasModel(TypedDict, total=False):
        key "backendRef": Required[str]
        key "format": Required[Union[str, MaasFormat]]
        key "kind": Required[Literal[ModelKind.MAAS]]
        key "maasDeploymentName": Required[str]
        key "modelName": Required[str]
        key "modelVersion": Required[str]
        key "sku": Required[MaasSku]
        backendRef: str
        format: Union[str, MaasFormat]
        kind: Literal[ModelKind.MAAS]
        maasDeploymentName: str
        modelName: str
        modelVersion: str
        sku: MaasSku


    class azure.mgmt.foundrylocal.types.MaasSku(TypedDict, total=False):
        key "capacity": Required[int]
        key "name": Required[str]
        capacity: int
        name: str


    class azure.mgmt.foundrylocal.types.ModelDeployment(TrackedResource, total=False):
        key "extendedLocation": Required[ExtendedLocation]
        key "id": str
        key "location": Required[str]
        key "name": str
        key "properties": Required[ModelDeploymentProperties]
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        extendedLocation: ExtendedLocation
        id: str
        location: str
        name: str
        properties: ModelDeploymentProperties
        systemData: SystemData
        tags: dict[str, str]
        type: str


    class azure.mgmt.foundrylocal.types.ModelDeploymentCondition(TypedDict, total=False):
        key "lastTransitionTime": str
        key "message": str
        key "reason": str
        key "status": Required[Union[str, ModelDeploymentConditionStatus]]
        key "type": Required[Union[str, ModelDeploymentConditionType]]
        lastTransitionTime: str
        message: str
        reason: str
        status: Union[str, ModelDeploymentConditionStatus]
        type: Union[str, ModelDeploymentConditionType]


    class azure.mgmt.foundrylocal.types.ModelDeploymentProperties(TypedDict, total=False):
        key "compute": Union[str, ComputeType]
        key "displayName": str
        key "endpoint": ForwardRef('EndpointConfig', module='types')
        key "model": Required[DeploymentModel]
        key "provisioningState": Union[str, ProvisioningState]
        key "replicas": int
        key "resources": ForwardRef('ResourceRequirements', module='types')
        key "runtime": Union[str, RuntimeType]
        key "status": ForwardRef('ModelDeploymentStatus', module='types')
        key "vllmConfig": ForwardRef('VllmConfig', module='types')
        key "workloadType": Union[str, WorkloadType]
        compute: Union[str, ComputeType]
        displayName: str
        endpoint: EndpointConfig
        model: DeploymentModel
        nodeSelector: dict[str, str]
        provisioningState: Union[str, ProvisioningState]
        replicas: int
        resources: ResourceRequirements
        runtime: Union[str, RuntimeType]
        status: ModelDeploymentStatus
        tolerations: list[Toleration]
        vllmConfig: VllmConfig
        workloadType: Union[str, WorkloadType]


    class azure.mgmt.foundrylocal.types.ModelDeploymentStatus(TypedDict, total=False):
        key "effectiveCompute": Union[str, ComputeType]
        key "effectiveRuntime": Union[str, RuntimeType]
        key "endpointUrl": str
        key "lastObservedAt": str
        key "message": str
        key "phase": Union[str, ModelDeploymentPhase]
        key "readyReplicas": int
        key "resolvedModel": ForwardRef('ResolvedModel', module='types')
        conditions: list[ModelDeploymentCondition]
        effectiveCompute: Union[str, ComputeType]
        effectiveRuntime: Union[str, RuntimeType]
        endpointUrl: str
        lastObservedAt: str
        message: str
        phase: Union[str, ModelDeploymentPhase]
        readyReplicas: int
        resolvedModel: ResolvedModel


    class azure.mgmt.foundrylocal.types.ModelDeploymentUpdate(TypedDict, total=False):
        key "properties": ForwardRef('ModelDeploymentUpdateProperties', module='types')
        properties: ModelDeploymentUpdateProperties
        tags: dict[str, str]


    class azure.mgmt.foundrylocal.types.ModelDeploymentUpdateProperties(TypedDict, total=False):
        key "displayName": str
        key "endpoint": ForwardRef('EndpointConfigUpdate', module='types')
        key "replicas": int
        key "resources": ForwardRef('ResourceRequirements', module='types')
        key "vllmConfig": ForwardRef('VllmConfig', module='types')
        displayName: str
        endpoint: EndpointConfigUpdate
        nodeSelector: dict[str, str]
        replicas: int
        resources: ResourceRequirements
        tolerations: list[Toleration]
        vllmConfig: VllmConfig


    class azure.mgmt.foundrylocal.types.ModelKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CATALOG = "Catalog"
        CUSTOM = "Custom"
        MAAS = "Maas"


    class azure.mgmt.foundrylocal.types.ModelsService(TrackedResource, total=False):
        key "extendedLocation": Required[ExtendedLocation]
        key "id": str
        key "location": Required[str]
        key "name": str
        key "properties": ForwardRef('ModelsServiceProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        extendedLocation: ExtendedLocation
        id: str
        location: str
        name: str
        properties: ModelsServiceProperties
        systemData: SystemData
        tags: dict[str, str]
        type: str


    class azure.mgmt.foundrylocal.types.ModelsServiceProperties(TypedDict, total=False):
        key "displayName": str
        key "provisioningState": Union[str, ProvisioningState]
        key "status": ForwardRef('ModelsServiceStatus', module='types')
        displayName: str
        provisioningState: Union[str, ProvisioningState]
        status: ModelsServiceStatus


    class azure.mgmt.foundrylocal.types.ModelsServiceStatus(TypedDict, total=False):
        key "message": str
        message: str


    class azure.mgmt.foundrylocal.types.ModelsServiceUpdate(TypedDict, total=False):
        key "properties": ForwardRef('ModelsServiceUpdateProperties', module='types')
        properties: ModelsServiceUpdateProperties
        tags: dict[str, str]


    class azure.mgmt.foundrylocal.types.ModelsServiceUpdateProperties(TypedDict, total=False):
        key "displayName": str
        displayName: str


    class azure.mgmt.foundrylocal.types.ResolvedModel(TypedDict, total=False):
        key "assetId": str
        key "name": str
        key "variant": str
        assetId: str
        name: str
        variant: str


    class azure.mgmt.foundrylocal.types.Resource(TypedDict, total=False):
        key "id": str
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        systemData: SystemData
        type: str


    class azure.mgmt.foundrylocal.types.ResourceLimits(TypedDict, total=False):
        key "cpu": str
        key "gpu": int
        key "memory": str
        cpu: str
        gpu: int
        memory: str


    class azure.mgmt.foundrylocal.types.ResourceRequests(TypedDict, total=False):
        key "cpu": str
        key "memory": str
        cpu: str
        memory: str


    class azure.mgmt.foundrylocal.types.ResourceRequirements(TypedDict, total=False):
        key "limits": ForwardRef('ResourceLimits', module='types')
        key "requests": ForwardRef('ResourceRequests', module='types')
        limits: ResourceLimits
        requests: ResourceRequests


    class azure.mgmt.foundrylocal.types.SystemData(TypedDict, total=False):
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


    class azure.mgmt.foundrylocal.types.Toleration(TypedDict, total=False):
        key "effect": Required[Union[str, TolerationEffect]]
        key "key": Required[str]
        key "operator": Required[Union[str, TolerationOperator]]
        key "tolerationSeconds": int
        key "value": str
        effect: Union[str, TolerationEffect]
        key: str
        operator: Union[str, TolerationOperator]
        tolerationSeconds: int
        value: str


    class azure.mgmt.foundrylocal.types.TrackedResource(Resource, total=False):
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


    class azure.mgmt.foundrylocal.types.VllmConfig(TypedDict, total=False):
        key "epp": ForwardRef('EppConfig', module='types')
        key "modelCacheStorageGi": int
        epp: EppConfig
        modelCacheStorageGi: int


```