```py
namespace azure.mgmt.migratewebappcompoundassessments

    class azure.mgmt.migratewebappcompoundassessments.MigrateClient: implements ContextManager 
        compound_assessment_operations: CompoundAssessmentOperationsOperations
        compound_assessment_summary_operations: CompoundAssessmentSummaryOperationsOperations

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


namespace azure.mgmt.migratewebappcompoundassessments.aio

    class azure.mgmt.migratewebappcompoundassessments.aio.MigrateClient: implements AsyncContextManager 
        compound_assessment_operations: CompoundAssessmentOperationsOperations
        compound_assessment_summary_operations: CompoundAssessmentSummaryOperationsOperations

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


namespace azure.mgmt.migratewebappcompoundassessments.aio.operations

    class azure.mgmt.migratewebappcompoundassessments.aio.operations.CompoundAssessmentOperationsOperations:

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
                compound_assessment_name: str, 
                resource: CompoundAssessment, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[CompoundAssessment]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                compound_assessment_name: str, 
                resource: CompoundAssessment, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[CompoundAssessment]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                compound_assessment_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[CompoundAssessment]: ...

        @distributed_trace_async
        async def begin_download_url(
                self, 
                resource_group_name: str, 
                project_name: str, 
                compound_assessment_name: str, 
                body: Any, 
                **kwargs: Any
            ) -> AsyncLROPoller[DownloadUrl]: ...

        @distributed_trace_async
        async def delete(
                self, 
                resource_group_name: str, 
                project_name: str, 
                compound_assessment_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                project_name: str, 
                compound_assessment_name: str, 
                **kwargs: Any
            ) -> CompoundAssessment: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[CompoundAssessment]: ...


    class azure.mgmt.migratewebappcompoundassessments.aio.operations.CompoundAssessmentSummaryOperationsOperations:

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
                compound_assessment_name: str, 
                summary_name: str, 
                **kwargs: Any
            ) -> WebAppCompoundAssessmentSummary: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                compound_assessment_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[WebAppCompoundAssessmentSummary]: ...


namespace azure.mgmt.migratewebappcompoundassessments.models

    class azure.mgmt.migratewebappcompoundassessments.models.AssessmentSource(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IIS = "IIS"
        MACHINE = "Machine"
        MY_SQL_SERVER = "MySQLServer"
        ORACLE_DATABASE = "OracleDatabase"
        ORACLE_SERVER = "OracleServer"
        SAP_INSTANCE = "SAPInstance"
        SPRINGBOOT_APPLICATION = "SpringbootApplication"
        SQL_DATABASE = "SqlDatabase"
        SQL_INSTANCE = "SqlInstance"
        TOM_CAT = "TomCat"
        UNKNOWN = "Unknown"
        WEB_APPS = "WebApps"


    class azure.mgmt.migratewebappcompoundassessments.models.AssessmentStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COMPLETED = "Completed"
        CREATED = "Created"
        DELETED = "Deleted"
        FAILED = "Failed"
        INVALID = "Invalid"
        OUT_DATED = "OutDated"
        OUT_OF_SYNC = "OutOfSync"
        RUNNING = "Running"
        UPDATED = "Updated"


    class azure.mgmt.migratewebappcompoundassessments.models.AzureManagementOfferingType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUM = "AUM"
        AZURE_BACKUP = "AzureBackup"
        AZ_MON = "AzMon"
        NO = "No"
        SCOMMI = "SCOMMI"


    class azure.mgmt.migratewebappcompoundassessments.models.AzureTarget(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AKS = "AKS"
        AVS = "Avs"
        AZURE_APP_SERVICE = "AzureAppService"
        AZURE_APP_SERVICE_CONTAINER = "AzureAppServiceContainer"
        AZURE_SPRING_APPS = "AzureSpringApps"
        AZURE_SQLVM = "AzureSQLVM"
        AZURE_VM = "AzureVM"
        FLEX_SERVER_PG = "FlexServerPG"
        MY_SQL_AZURE_FLEX_SERVER = "MySQLAzureFlexServer"
        ORACLE_IAAS_VM = "OracleIaasVM"
        SAP_AZURE_INSTANCE = "SAPAzureInstance"
        SQL_DATABASE = "SqlDatabase"
        SQL_MI = "SqlMI"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratewebappcompoundassessments.models.CloudSuitabilityCommon(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CONDITIONALLY_SUITABLE = "ConditionallySuitable"
        NOT_SUITABLE = "NotSuitable"
        READINESS_UNKNOWN = "ReadinessUnknown"
        SUITABLE = "Suitable"
        SUITABLE_WITH_WARNINGS = "SuitableWithWarnings"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratewebappcompoundassessments.models.CompoundAssessment(ProxyResource):
        id: str
        name: str
        properties: Optional[CompoundAssessmentProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[CompoundAssessmentProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratewebappcompoundassessments.models.CompoundAssessmentDetails(_Model):
        created_timestamp: Optional[datetime]
        status: Union[str, AssessmentStatus]
        updated_timestamp: Optional[datetime]

        @overload
        def __init__(
                self, 
                *, 
                created_timestamp: Optional[datetime] = ..., 
                status: Union[str, AssessmentStatus], 
                updated_timestamp: Optional[datetime] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratewebappcompoundassessments.models.CompoundAssessmentProperties(_Model):
        details: Optional[CompoundAssessmentDetails]
        fallback_machine_assessment_arm_id: Optional[str]
        provisioning_state: Optional[Union[str, ProvisioningState]]
        target_assessment_arm_ids: TargetAssessmentArmIds

        @overload
        def __init__(
                self, 
                *, 
                fallback_machine_assessment_arm_id: Optional[str] = ..., 
                target_assessment_arm_ids: TargetAssessmentArmIds
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratewebappcompoundassessments.models.CostDetailsCommon(_Model):
        cost_detail: Optional[list[NameValuePairCostType]]
        saving_options: Optional[Union[str, SavingsOptions]]


    class azure.mgmt.migratewebappcompoundassessments.models.CostType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DATA_PROTECTION_SERVICE = "DataProtectionService"
        MONITORING_SERVICE = "MonitoringService"
        MONTHLY_AVS_EXTERNAL_STORAGE_COST = "MonthlyAvsExternalStorageCost"
        MONTHLY_AVS_NETWORK_COST = "MonthlyAvsNetworkCost"
        MONTHLY_AVS_NODE_COST = "MonthlyAvsNodeCost"
        MONTHLY_AZURE_HYBRID_COST = "MonthlyAzureHybridCost"
        MONTHLY_BANDWIDTH_COST = "MonthlyBandwidthCost"
        MONTHLY_COMPUTE_COST = "MonthlyComputeCost"
        MONTHLY_LICENSING_COST = "MonthlyLicensingCost"
        MONTHLY_LINUX_AZURE_HYBRID_COST = "MonthlyLinuxAzureHybridCost"
        MONTHLY_MANAGEMENT_COST = "MonthlyManagementCost"
        MONTHLY_PREMIUM_STORAGE_COST = "MonthlyPremiumStorageCost"
        MONTHLY_PREMIUM_V2_STORAGE_COST = "MonthlyPremiumV2StorageCost"
        MONTHLY_SECURITY_COST = "MonthlySecurityCost"
        MONTHLY_STANDARD_HDD_STORAGE_COST = "MonthlyStandardHddStorageCost"
        MONTHLY_STANDARD_SSD_STORAGE_COST = "MonthlyStandardSsdStorageCost"
        MONTHLY_STORAGE_COST = "MonthlyStorageCost"
        MONTHLY_ULTRA_DISK_COST = "MonthlyUltraDiskCost"
        MONTHLY_ULTRA_STORAGE_COST = "MonthlyUltraStorageCost"
        PATCHING_SERVICE = "PatchingService"
        TOTAL_MONTHLY_COST = "TotalMonthlyCost"


    class azure.mgmt.migratewebappcompoundassessments.models.CreatedByType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        APPLICATION = "Application"
        KEY = "Key"
        MANAGED_IDENTITY = "ManagedIdentity"
        USER = "User"


    class azure.mgmt.migratewebappcompoundassessments.models.DiscoveredLightSummary(_Model):
        number_of_servers: int
        number_of_web_apps: int
        number_of_web_apps_per_type: Optional[list[WebAppsPerType]]
        number_of_web_servers: int
        number_of_web_servers_per_type: Optional[list[WebServersPerType]]

        @overload
        def __init__(
                self, 
                *, 
                number_of_servers: int, 
                number_of_web_apps: int, 
                number_of_web_apps_per_type: Optional[list[WebAppsPerType]] = ..., 
                number_of_web_servers: int, 
                number_of_web_servers_per_type: Optional[list[WebServersPerType]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratewebappcompoundassessments.models.DownloadUrl(_Model):
        assessment_report_url: str
        expiration_time: datetime


    class azure.mgmt.migratewebappcompoundassessments.models.ErrorAdditionalInfo(_Model):
        info: Optional[Any]
        type: Optional[str]


    class azure.mgmt.migratewebappcompoundassessments.models.ErrorDetail(_Model):
        additional_info: Optional[list[ErrorAdditionalInfo]]
        code: Optional[str]
        details: Optional[list[ErrorDetail]]
        message: Optional[str]
        target: Optional[str]


    class azure.mgmt.migratewebappcompoundassessments.models.ErrorResponse(_Model):
        error: Optional[ErrorDetail]

        @overload
        def __init__(
                self, 
                *, 
                error: Optional[ErrorDetail] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratewebappcompoundassessments.models.ManagementDetails(_Model):
        name: Optional[Union[str, AzureManagementOfferingType]]
        readiness_summary: Optional[list[NameValuePairCloudSuitabilityCommon]]


    class azure.mgmt.migratewebappcompoundassessments.models.MigrateWorkloadType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DATABASE = "Database"
        HOST = "Host"
        INSTANCE = "Instance"
        MACHINE = "Machine"
        MANAGEMENT_SERVER = "ManagementServer"
        SERVER = "Server"
        UNKNOWN = "Unknown"
        WEB_APPLICATION = "WebApplication"
        WEB_SERVER = "WebServer"


    class azure.mgmt.migratewebappcompoundassessments.models.MigrationDetails(_Model):
        migration_type: Optional[Union[str, MigrationType]]
        readiness_summary: Optional[list[NameValuePairCloudSuitabilityCommon]]


    class azure.mgmt.migratewebappcompoundassessments.models.MigrationPlatform(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IAA_S = "IaaS"
        PAA_S = "PaaS"
        SAA_S = "SaaS"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratewebappcompoundassessments.models.MigrationType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        REARCHITECT = "Rearchitect"
        REHOST = "Rehost"
        REPLATFORM = "Replatform"
        RETAIN = "Retain"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratewebappcompoundassessments.models.NameValuePairCloudSuitabilityCommon(_Model):
        name: Optional[Union[str, CloudSuitabilityCommon]]
        value: Optional[int]


    class azure.mgmt.migratewebappcompoundassessments.models.NameValuePairCostType(_Model):
        name: Optional[Union[str, CostType]]
        value: Optional[float]


    class azure.mgmt.migratewebappcompoundassessments.models.NameValuePairSavingsType(_Model):
        name: Optional[Union[str, SavingsType]]
        value: Optional[float]


    class azure.mgmt.migratewebappcompoundassessments.models.ProvisioningState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACCEPTED = "Accepted"
        CANCELED = "Canceled"
        DELETING = "Deleting"
        FAILED = "Failed"
        PROVISIONING = "Provisioning"
        SUCCEEDED = "Succeeded"
        UPDATING = "Updating"


    class azure.mgmt.migratewebappcompoundassessments.models.ProxyResource(Resource):
        id: str
        name: str
        system_data: SystemData
        type: str


    class azure.mgmt.migratewebappcompoundassessments.models.Resource(_Model):
        id: Optional[str]
        name: Optional[str]
        system_data: Optional[SystemData]
        type: Optional[str]


    class azure.mgmt.migratewebappcompoundassessments.models.SavingsDetailsCommon(_Model):
        saving_options: Optional[Union[str, SavingsOptions]]
        savings_detail: Optional[list[NameValuePairSavingsType]]


    class azure.mgmt.migratewebappcompoundassessments.models.SavingsOptions(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CUSTOM_AZURE_OFFER_CODE = "CustomAzureOfferCode"
        NONE = "None"
        RI1_YEAR = "RI1Year"
        RI3_YEAR = "RI3Year"
        SAVINGS_PLAN1_YEAR = "SavingsPlan1Year"
        SAVINGS_PLAN3_YEAR = "SavingsPlan3Year"


    class azure.mgmt.migratewebappcompoundassessments.models.SavingsType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MONTHLY_AHUB_SQL_COST_SAVINGS = "MonthlyAhubSqlCostSavings"
        MONTHLY_AZURE_HYBRID_COST_SAVINGS = "MonthlyAzureHybridCostSavings"
        MONTHLY_LINUX_AZURE_HYBRID_COST_SAVINGS = "MonthlyLinuxAzureHybridCostSavings"
        MONTHLY_VCF_BYOL_COST_DIFFERENCE = "MonthlyVcfByolCostDifference"


    class azure.mgmt.migratewebappcompoundassessments.models.SourceDetails(_Model):
        count: Optional[int]
        platform: Optional[Union[str, MigrationPlatform]]
        source_name: Optional[Union[str, AssessmentSource]]
        source_type: Optional[Union[str, MigrateWorkloadType]]


    class azure.mgmt.migratewebappcompoundassessments.models.SummaryType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        STRATEGY = "Strategy"
        TARGET = "Target"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratewebappcompoundassessments.models.SystemData(_Model):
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


    class azure.mgmt.migratewebappcompoundassessments.models.TargetAssessmentArmIds(_Model):
        aks: Optional[str]
        azure_app_service: Optional[str]
        azure_app_service_container: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                aks: Optional[str] = ..., 
                azure_app_service: Optional[str] = ..., 
                azure_app_service_container: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratewebappcompoundassessments.models.TargetDetails(_Model):
        count: Optional[int]
        platform: Optional[Union[str, MigrationPlatform]]
        target_name: Optional[Union[str, AzureTarget]]
        target_type: Optional[Union[str, MigrateWorkloadType]]


    class azure.mgmt.migratewebappcompoundassessments.models.TargetSourcePair(_Model):
        confidence_score: Optional[float]
        cost_details: Optional[list[CostDetailsCommon]]
        management_details: Optional[list[ManagementDetails]]
        migration_details: Optional[MigrationDetails]
        savings_details: Optional[list[SavingsDetailsCommon]]
        source_count: Optional[int]
        source_ref: Optional[Union[str, AssessmentSource]]
        target_count: Optional[int]
        target_ref: Optional[Union[str, AzureTarget]]


    class azure.mgmt.migratewebappcompoundassessments.models.WebAppCompoundAssessmentSummary(ProxyResource):
        id: str
        name: str
        properties: Optional[WebAppCompoundAssessmentSummaryProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[WebAppCompoundAssessmentSummaryProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratewebappcompoundassessments.models.WebAppCompoundAssessmentSummaryProperties(_Model):
        assessment_name: Optional[str]
        cost_components: Optional[list[CostDetailsCommon]]
        discovered_light_summary: Optional[DiscoveredLightSummary]
        savings_components: Optional[list[SavingsDetailsCommon]]
        sources: Optional[list[SourceDetails]]
        summary_name: Optional[str]
        summary_type: Optional[Union[str, SummaryType]]
        target_source_mapping: Optional[list[TargetSourcePair]]
        targets: Optional[list[TargetDetails]]

        @overload
        def __init__(
                self, 
                *, 
                assessment_name: Optional[str] = ..., 
                discovered_light_summary: Optional[DiscoveredLightSummary] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratewebappcompoundassessments.models.WebAppType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ASPNET = "ASP.Net"
        JAVA = "Java"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratewebappcompoundassessments.models.WebAppsPerType(_Model):
        count: int
        web_app_type: Union[str, WebAppType]

        @overload
        def __init__(
                self, 
                *, 
                count: int, 
                web_app_type: Union[str, WebAppType]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratewebappcompoundassessments.models.WebServerType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IIS = "IIS"
        TOMCAT = "Tomcat"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratewebappcompoundassessments.models.WebServersPerType(_Model):
        count: int
        web_server_type: Union[str, WebServerType]

        @overload
        def __init__(
                self, 
                *, 
                count: int, 
                web_server_type: Union[str, WebServerType]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


namespace azure.mgmt.migratewebappcompoundassessments.operations

    class azure.mgmt.migratewebappcompoundassessments.operations.CompoundAssessmentOperationsOperations:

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
                compound_assessment_name: str, 
                resource: CompoundAssessment, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[CompoundAssessment]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                compound_assessment_name: str, 
                resource: CompoundAssessment, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[CompoundAssessment]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                compound_assessment_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[CompoundAssessment]: ...

        @distributed_trace
        def begin_download_url(
                self, 
                resource_group_name: str, 
                project_name: str, 
                compound_assessment_name: str, 
                body: Any, 
                **kwargs: Any
            ) -> LROPoller[DownloadUrl]: ...

        @distributed_trace
        def delete(
                self, 
                resource_group_name: str, 
                project_name: str, 
                compound_assessment_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                project_name: str, 
                compound_assessment_name: str, 
                **kwargs: Any
            ) -> CompoundAssessment: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> ItemPaged[CompoundAssessment]: ...


    class azure.mgmt.migratewebappcompoundassessments.operations.CompoundAssessmentSummaryOperationsOperations:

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
                compound_assessment_name: str, 
                summary_name: str, 
                **kwargs: Any
            ) -> WebAppCompoundAssessmentSummary: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                compound_assessment_name: str, 
                **kwargs: Any
            ) -> ItemPaged[WebAppCompoundAssessmentSummary]: ...


namespace azure.mgmt.migratewebappcompoundassessments.types

    class azure.mgmt.migratewebappcompoundassessments.types.CompoundAssessment(ProxyResource, total=False):
        key "id": str
        key "name": str
        key "properties": ForwardRef('CompoundAssessmentProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        properties: CompoundAssessmentProperties
        systemData: SystemData
        type: str


    class azure.mgmt.migratewebappcompoundassessments.types.CompoundAssessmentDetails(TypedDict, total=False):
        key "createdTimestamp": str
        key "status": Required[Union[str, AssessmentStatus]]
        key "updatedTimestamp": str
        createdTimestamp: str
        status: Union[str, AssessmentStatus]
        updatedTimestamp: str


    class azure.mgmt.migratewebappcompoundassessments.types.CompoundAssessmentProperties(TypedDict, total=False):
        key "details": ForwardRef('CompoundAssessmentDetails', module='types')
        key "fallbackMachineAssessmentArmId": str
        key "provisioningState": Union[str, ProvisioningState]
        key "targetAssessmentArmIds": Required[TargetAssessmentArmIds]
        details: CompoundAssessmentDetails
        fallbackMachineAssessmentArmId: str
        provisioningState: Union[str, ProvisioningState]
        targetAssessmentArmIds: TargetAssessmentArmIds


    class azure.mgmt.migratewebappcompoundassessments.types.ProxyResource(Resource, total=False):
        key "id": str
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        systemData: SystemData
        type: str


    class azure.mgmt.migratewebappcompoundassessments.types.Resource(TypedDict, total=False):
        key "id": str
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        systemData: SystemData
        type: str


    class azure.mgmt.migratewebappcompoundassessments.types.SystemData(TypedDict, total=False):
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


    class azure.mgmt.migratewebappcompoundassessments.types.TargetAssessmentArmIds(TypedDict, total=False):
        key "aks": str
        key "azureAppService": str
        key "azureAppServiceContainer": str
        aks: str
        azureAppService: str
        azureAppServiceContainer: str


```