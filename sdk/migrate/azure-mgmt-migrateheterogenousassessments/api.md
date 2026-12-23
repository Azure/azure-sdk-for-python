```py
namespace azure.mgmt.migrateheterogenousassessments

    class azure.mgmt.migrateheterogenousassessments.MigrateClient: implements ContextManager 
        heterogeneous_assessment_operations: HeterogeneousAssessmentOperationsOperations
        heterogeneous_assessment_summary_operations: HeterogeneousAssessmentSummaryOperationsOperations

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


namespace azure.mgmt.migrateheterogenousassessments.aio

    class azure.mgmt.migrateheterogenousassessments.aio.MigrateClient: implements AsyncContextManager 
        heterogeneous_assessment_operations: HeterogeneousAssessmentOperationsOperations
        heterogeneous_assessment_summary_operations: HeterogeneousAssessmentSummaryOperationsOperations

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


namespace azure.mgmt.migrateheterogenousassessments.aio.operations

    class azure.mgmt.migrateheterogenousassessments.aio.operations.HeterogeneousAssessmentOperationsOperations:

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
                assessment_name: str, 
                resource: HeterogeneousAssessment, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[HeterogeneousAssessment]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                resource: HeterogeneousAssessment, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[HeterogeneousAssessment]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[HeterogeneousAssessment]: ...

        @distributed_trace_async
        async def delete(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> HeterogeneousAssessment: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[HeterogeneousAssessment]: ...


    class azure.mgmt.migrateheterogenousassessments.aio.operations.HeterogeneousAssessmentSummaryOperationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                summary_name: str, 
                **kwargs: Any
            ) -> HeterogeneousAssessmentSummary: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[HeterogeneousAssessmentSummary]: ...


namespace azure.mgmt.migrateheterogenousassessments.models

    class azure.mgmt.migrateheterogenousassessments.models.AssessmentSizingCriterion(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AS_ON_PREMISES = "AsOnPremises"
        PERFORMANCE_BASED = "PerformanceBased"


    class azure.mgmt.migrateheterogenousassessments.models.AssessmentStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COMPLETED = "Completed"
        CREATED = "Created"
        DELETED = "Deleted"
        FAILED = "Failed"
        INVALID = "Invalid"
        OUT_DATED = "OutDated"
        OUT_OF_SYNC = "OutOfSync"
        RUNNING = "Running"
        UPDATED = "Updated"


    class azure.mgmt.migrateheterogenousassessments.models.CloudSuitabilityCommon(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CONDITIONALLY_SUITABLE = "ConditionallySuitable"
        NOT_SUITABLE = "NotSuitable"
        READINESS_UNKNOWN = "ReadinessUnknown"
        SUITABLE = "Suitable"
        SUITABLE_WITH_WARNINGS = "SuitableWithWarnings"
        UNKNOWN = "Unknown"


    class azure.mgmt.migrateheterogenousassessments.models.CostComponent(_Model):
        description: Optional[str]
        name: Optional[Union[str, CostComponentName]]
        value: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                value: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migrateheterogenousassessments.models.CostComponentName(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MONTHLY_AVS_NODE_COST = "MonthlyAvsNodeCost"
        MONTHLY_AZURE_HYBRID_COST_SAVINGS = "MonthlyAzureHybridCostSavings"
        MONTHLY_EXTERNAL_STORAGE_COST = "MonthlyExternalStorageCost"
        MONTHLY_LINUX_AZURE_HYBRID_COST_SAVINGS = "MonthlyLinuxAzureHybridCostSavings"
        MONTHLY_NETWORK_COST = "MonthlyNetworkCost"
        MONTHLY_PREMIUM_V2_STORAGE_COST = "MonthlyPremiumV2StorageCost"
        MONTHLY_SECURITY_COST = "MonthlySecurityCost"
        MONTHLY_VCF_BYOL_COST_DIFFERENCE = "MonthlyVcfByolCostDifference"
        UNKNOWN = "Unknown"


    class azure.mgmt.migrateheterogenousassessments.models.CreatedByType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        APPLICATION = "Application"
        KEY = "Key"
        MANAGED_IDENTITY = "ManagedIdentity"
        USER = "User"


    class azure.mgmt.migrateheterogenousassessments.models.ErrorAdditionalInfo(_Model):
        info: Optional[Any]
        type: Optional[str]


    class azure.mgmt.migrateheterogenousassessments.models.ErrorDetail(_Model):
        additional_info: Optional[list[ErrorAdditionalInfo]]
        code: Optional[str]
        details: Optional[list[ErrorDetail]]
        message: Optional[str]
        target: Optional[str]


    class azure.mgmt.migrateheterogenousassessments.models.ErrorResponse(_Model):
        error: Optional[ErrorDetail]

        @overload
        def __init__(
                self, 
                *, 
                error: Optional[ErrorDetail] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migrateheterogenousassessments.models.HeterogeneousAssessment(ProxyResource):
        id: str
        name: str
        properties: Optional[HeterogeneousAssessmentProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[HeterogeneousAssessmentProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migrateheterogenousassessments.models.HeterogeneousAssessmentProperties(_Model):
        assessment_arm_ids: Optional[list[str]]
        azure_location: Optional[str]
        confidence_rating_in_percentage: Optional[float]
        last_calculated_on: Optional[datetime]
        provisioning_state: Optional[Union[str, ProvisioningState]]
        schema_version: Optional[str]
        sizing_criterion: Optional[Union[str, AssessmentSizingCriterion]]
        status: Optional[Union[str, AssessmentStatus]]

        @overload
        def __init__(
                self, 
                *, 
                assessment_arm_ids: Optional[list[str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migrateheterogenousassessments.models.HeterogeneousAssessmentSummary(ProxyResource):
        id: str
        name: str
        properties: Optional[HeterogeneousAssessmentSummaryProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[HeterogeneousAssessmentSummaryProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migrateheterogenousassessments.models.HeterogeneousAssessmentSummaryProperties(_Model):
        assessment_name: Optional[str]
        confidence_score: Optional[float]
        cost_components: Optional[list[CostComponent]]
        migration_paths: Optional[list[MigrationTypeSummaries]]
        readiness_summary: Optional[list[NameValuePairCloudSuitabilityCommon]]
        saving_component: Optional[list[SavingComponent]]
        summary_type: Optional[Union[str, SummaryType]]


    class azure.mgmt.migrateheterogenousassessments.models.MigrationPlatform(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IAA_S = "IaaS"
        PAA_S = "PaaS"
        SAA_S = "SaaS"
        UNKNOWN = "Unknown"


    class azure.mgmt.migrateheterogenousassessments.models.MigrationType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        REARCHITECT = "Rearchitect"
        REHOST = "Rehost"
        REPLATFORM = "Replatform"
        RETAIN = "Retain"
        UNKNOWN = "Unknown"


    class azure.mgmt.migrateheterogenousassessments.models.MigrationTypeSummaries(_Model):
        migration_type: Optional[Union[str, MigrationType]]
        platform: Optional[Union[str, MigrationPlatform]]
        readiness_summary: Optional[list[NameValuePairCloudSuitabilityCommon]]


    class azure.mgmt.migrateheterogenousassessments.models.NameValuePairCloudSuitabilityCommon(_Model):
        name: Optional[Union[str, CloudSuitabilityCommon]]
        value: Optional[int]


    class azure.mgmt.migrateheterogenousassessments.models.ProvisioningState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACCEPTED = "Accepted"
        CANCELED = "Canceled"
        DELETING = "Deleting"
        FAILED = "Failed"
        PROVISIONING = "Provisioning"
        SUCCEEDED = "Succeeded"
        UPDATING = "Updating"


    class azure.mgmt.migrateheterogenousassessments.models.ProxyResource(Resource):
        id: str
        name: str
        system_data: SystemData
        type: str


    class azure.mgmt.migrateheterogenousassessments.models.Resource(_Model):
        id: Optional[str]
        name: Optional[str]
        system_data: Optional[SystemData]
        type: Optional[str]


    class azure.mgmt.migrateheterogenousassessments.models.SavingComponent(_Model):
        description: Optional[str]
        name: Optional[Union[str, SavingComponentName]]
        value: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                description: Optional[str] = ..., 
                value: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migrateheterogenousassessments.models.SavingComponentName(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MONTHLY_AZURE_HYBRID_COST_SAVINGS = "MonthlyAzureHybridCostSavings"
        MONTHLY_LINUX_AZURE_HYBRID_COST_SAVINGS = "MonthlyLinuxAzureHybridCostSavings"


    class azure.mgmt.migrateheterogenousassessments.models.SummaryType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        STRATEGY = "Strategy"
        TARGET = "Target"
        UNKNOWN = "Unknown"


    class azure.mgmt.migrateheterogenousassessments.models.SystemData(_Model):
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


namespace azure.mgmt.migrateheterogenousassessments.operations

    class azure.mgmt.migrateheterogenousassessments.operations.HeterogeneousAssessmentOperationsOperations:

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
                assessment_name: str, 
                resource: HeterogeneousAssessment, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[HeterogeneousAssessment]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                resource: HeterogeneousAssessment, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[HeterogeneousAssessment]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[HeterogeneousAssessment]: ...

        @distributed_trace
        def delete(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> HeterogeneousAssessment: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> ItemPaged[HeterogeneousAssessment]: ...


    class azure.mgmt.migrateheterogenousassessments.operations.HeterogeneousAssessmentSummaryOperationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                summary_name: str, 
                **kwargs: Any
            ) -> HeterogeneousAssessmentSummary: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> ItemPaged[HeterogeneousAssessmentSummary]: ...


namespace azure.mgmt.migrateheterogenousassessments.types

    class azure.mgmt.migrateheterogenousassessments.types.HeterogeneousAssessment(ProxyResource, total=False):
        key "id": str
        key "name": str
        key "properties": ForwardRef('HeterogeneousAssessmentProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        properties: HeterogeneousAssessmentProperties
        systemData: SystemData
        type: str


    class azure.mgmt.migrateheterogenousassessments.types.HeterogeneousAssessmentProperties(TypedDict, total=False):
        key "azureLocation": str
        key "confidenceRatingInPercentage": float
        key "lastCalculatedOn": str
        key "provisioningState": Union[str, ProvisioningState]
        key "schemaVersion": str
        key "sizingCriterion": Union[str, AssessmentSizingCriterion]
        key "status": Union[str, AssessmentStatus]
        assessmentArmIds: list[str]
        azureLocation: str
        confidenceRatingInPercentage: float
        lastCalculatedOn: str
        provisioningState: Union[str, ProvisioningState]
        schemaVersion: str
        sizingCriterion: Union[str, AssessmentSizingCriterion]
        status: Union[str, AssessmentStatus]


    class azure.mgmt.migrateheterogenousassessments.types.ProxyResource(Resource, total=False):
        key "id": str
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        systemData: SystemData
        type: str


    class azure.mgmt.migrateheterogenousassessments.types.Resource(TypedDict, total=False):
        key "id": str
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        systemData: SystemData
        type: str


    class azure.mgmt.migrateheterogenousassessments.types.SystemData(TypedDict, total=False):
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


```