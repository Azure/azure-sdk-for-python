```py
namespace azure.mgmt.migrateaksassessments

    class azure.mgmt.migrateaksassessments.MigrateClient: implements ContextManager 
        aks_assessment_operations: AKSAssessmentOperationsOperations
        aks_cluster_operations: AKSClusterOperationsOperations
        aks_cost_detail_operations: AKSCostDetailOperationsOperations
        aks_options_operations: AKSOptionsOperationsOperations
        aks_summary_operations: AKSSummaryOperationsOperations
        assessed_web_application_operations: AssessedWebApplicationOperationsOperations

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


namespace azure.mgmt.migrateaksassessments.aio

    class azure.mgmt.migrateaksassessments.aio.MigrateClient: implements AsyncContextManager 
        aks_assessment_operations: AKSAssessmentOperationsOperations
        aks_cluster_operations: AKSClusterOperationsOperations
        aks_cost_detail_operations: AKSCostDetailOperationsOperations
        aks_options_operations: AKSOptionsOperationsOperations
        aks_summary_operations: AKSSummaryOperationsOperations
        assessed_web_application_operations: AssessedWebApplicationOperationsOperations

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


namespace azure.mgmt.migrateaksassessments.aio.operations

    class azure.mgmt.migrateaksassessments.aio.operations.AKSAssessmentOperationsOperations:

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
                resource: AKSAssessment, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[AKSAssessment]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                resource: AKSAssessment, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[AKSAssessment]: ...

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
            ) -> AsyncLROPoller[AKSAssessment]: ...

        @distributed_trace_async
        async def begin_download_url(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                body: Any, 
                **kwargs: Any
            ) -> AsyncLROPoller[DownloadUrl]: ...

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
            ) -> AKSAssessment: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[AKSAssessment]: ...


    class azure.mgmt.migrateaksassessments.aio.operations.AKSClusterOperationsOperations:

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
                cluster_name: str, 
                **kwargs: Any
            ) -> AKSCluster: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[AKSCluster]: ...


    class azure.mgmt.migrateaksassessments.aio.operations.AKSCostDetailOperationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[AKSCostDetail]: ...


    class azure.mgmt.migrateaksassessments.aio.operations.AKSOptionsOperationsOperations:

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
                assessment_options_name: str, 
                **kwargs: Any
            ) -> AKSAssessmentOptions: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[AKSAssessmentOptions]: ...


    class azure.mgmt.migrateaksassessments.aio.operations.AKSSummaryOperationsOperations:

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
            ) -> AKSSummary: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[AKSSummary]: ...


    class azure.mgmt.migrateaksassessments.aio.operations.AssessedWebApplicationOperationsOperations:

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
                assessed_workload: str, 
                **kwargs: Any
            ) -> AssessedWebApplication: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[AssessedWebApplication]: ...


namespace azure.mgmt.migrateaksassessments.models

    class azure.mgmt.migrateaksassessments.models.AKSAssessment(ProxyResource):
        id: str
        name: str
        properties: Optional[AKSAssessmentProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[AKSAssessmentProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migrateaksassessments.models.AKSAssessmentOptions(ProxyResource):
        id: str
        name: str
        properties: Optional[AKSAssessmentOptionsProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[AKSAssessmentOptionsProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migrateaksassessments.models.AKSAssessmentOptionsOutboundEdgeGroup(_Model):
        categories: list[Union[str, AzureVmCategory]]
        consolidations: list[Union[str, ConsolidationType]]
        currencies: list[Union[str, AzureCurrency]]
        licensing_program: list[Union[str, LicensingProgram]]
        savings_options: list[Union[str, SavingsOptions]]
        target_locations: list[Union[str, AzureLocation]]
        tiers: list[Union[str, PricingTier]]

        @overload
        def __init__(
                self, 
                *, 
                categories: list[Union[str, AzureVmCategory]], 
                consolidations: list[Union[str, ConsolidationType]], 
                currencies: list[Union[str, AzureCurrency]], 
                licensing_program: list[Union[str, LicensingProgram]], 
                savings_options: list[Union[str, SavingsOptions]], 
                target_locations: list[Union[str, AzureLocation]], 
                tiers: list[Union[str, PricingTier]]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migrateaksassessments.models.AKSAssessmentOptionsProperties(_Model):
        edges: dict[str, AKSAssessmentOptionsOutboundEdgeGroup]


    class azure.mgmt.migrateaksassessments.models.AKSAssessmentProperties(_Model):
        details: Optional[AssessmentDetails]
        provisioning_state: Optional[Union[str, ProvisioningState]]
        scope: Optional[Scope]
        settings: Optional[AKSAssessmentSettings]

        @overload
        def __init__(
                self, 
                *, 
                details: Optional[AssessmentDetails] = ..., 
                scope: Optional[Scope] = ..., 
                settings: Optional[AKSAssessmentSettings] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migrateaksassessments.models.AKSAssessmentSettings(_Model):
        azure_location: Optional[str]
        billing_settings: Optional[BillingSettings]
        category: Union[str, AzureVmCategory]
        consolidation: Union[str, ConsolidationType]
        currency: Optional[Union[str, AzureCurrency]]
        discount_percentage: Optional[float]
        environment_type: Optional[Union[str, EnvironmentType]]
        performance_data: Optional[PerformanceData]
        pricing_tier: Union[str, PricingTier]
        savings_settings: Optional[SavingsSettings]
        scaling_factor: Optional[float]
        sizing_criterion: Optional[Union[str, AssessmentSizingCriterion]]

        @overload
        def __init__(
                self, 
                *, 
                azure_location: Optional[str] = ..., 
                billing_settings: Optional[BillingSettings] = ..., 
                category: Union[str, AzureVmCategory], 
                consolidation: Union[str, ConsolidationType], 
                currency: Optional[Union[str, AzureCurrency]] = ..., 
                discount_percentage: Optional[float] = ..., 
                environment_type: Optional[Union[str, EnvironmentType]] = ..., 
                performance_data: Optional[PerformanceData] = ..., 
                pricing_tier: Union[str, PricingTier], 
                savings_settings: Optional[SavingsSettings] = ..., 
                scaling_factor: Optional[float] = ..., 
                sizing_criterion: Optional[Union[str, AssessmentSizingCriterion]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migrateaksassessments.models.AKSCluster(ProxyResource):
        id: str
        name: str
        properties: Optional[AKSClusterProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[AKSClusterProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migrateaksassessments.models.AKSClusterProperties(_Model):
        monthly_cost: float
        node_pools: list[NodePool]
        pod_count: int
        region: str
        system_node_count: int
        system_node_pool_count: int
        user_node_count: int
        user_node_pool_count: int


    class azure.mgmt.migrateaksassessments.models.AKSCostDetail(ProxyResource):
        id: str
        name: str
        properties: Optional[AKSCostDetailProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[AKSCostDetailProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migrateaksassessments.models.AKSCostDetailProperties(_Model):
        arm_sku_name: str
        cluster_name: str
        id: str
        mode: Union[str, NodePoolMode]
        monthly_cost: float
        name: str
        node_count: int
        os_type: Union[str, OSType]
        pod_approx_monthly_cost: float
        pod_count: int


    class azure.mgmt.migrateaksassessments.models.AKSSummary(ProxyResource):
        id: str
        name: str
        properties: Optional[AKSSummaryProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[AKSSummaryProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migrateaksassessments.models.AKSSummaryProperties(_Model):
        cost_components: Optional[list[CostDetailsCommon]]
        machine_count: int
        savings_components: Optional[list[SavingsDetailsCommon]]
        sources: Optional[list[SourceDetails]]
        summary_name: Optional[str]
        summary_type: Optional[Union[str, SummaryType]]
        target_source_mapping: Optional[list[TargetSourcePair]]
        targets: Optional[list[TargetDetails]]
        web_app_count: int
        web_server_count: int


    class azure.mgmt.migrateaksassessments.models.AssessedWebApplication(ProxyResource):
        id: str
        name: str
        properties: Optional[AssessedWebApplicationProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[AssessedWebApplicationProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migrateaksassessments.models.AssessedWebApplicationProperties(_Model):
        linkages: Optional[list[Linkages]]
        recommendation_result: RecommendationResult
        recommendations: Optional[list[RecommendationsMigrationIssuesMigrationSuitabilitySkus]]
        web_app_type: Union[str, WebServerType]
        workload_type: Optional[Union[str, MigrateWorkloadType]]

        @overload
        def __init__(
                self, 
                *, 
                recommendation_result: RecommendationResult, 
                web_app_type: Union[str, WebServerType]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migrateaksassessments.models.AssessmentDetails(_Model):
        confidence_rating_in_percentage: Optional[float]
        created_timestamp: Optional[datetime]
        prices_timestamp: Optional[datetime]
        status: Optional[Union[str, AssessmentStatus]]
        updated_timestamp: Optional[datetime]


    class azure.mgmt.migrateaksassessments.models.AssessmentSizingCriterion(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AS_ON_PREMISES = "AsOnPremises"
        PERFORMANCE_BASED = "PerformanceBased"


    class azure.mgmt.migrateaksassessments.models.AssessmentSource(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migrateaksassessments.models.AssessmentStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COMPLETED = "Completed"
        CREATED = "Created"
        DELETED = "Deleted"
        FAILED = "Failed"
        INVALID = "Invalid"
        OUT_DATED = "OutDated"
        OUT_OF_SYNC = "OutOfSync"
        RUNNING = "Running"
        UPDATED = "Updated"


    class azure.mgmt.migrateaksassessments.models.AzureCurrency(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ARS = "ARS"
        AUD = "AUD"
        BRL = "BRL"
        CAD = "CAD"
        CHF = "CHF"
        CNY = "CNY"
        DKK = "DKK"
        EUR = "EUR"
        GBP = "GBP"
        HKD = "HKD"
        IDR = "IDR"
        INR = "INR"
        JPY = "JPY"
        KRW = "KRW"
        MXN = "MXN"
        MYR = "MYR"
        NOK = "NOK"
        NZD = "NZD"
        RUB = "RUB"
        SAR = "SAR"
        SEK = "SEK"
        TRY = "TRY"
        TWD = "TWD"
        UNKNOWN = "Unknown"
        USD = "USD"
        ZAR = "ZAR"


    class azure.mgmt.migrateaksassessments.models.AzureLocation(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUSTRALIA_CENTRAL = "AustraliaCentral"
        AUSTRALIA_CENTRAL2 = "AustraliaCentral2"
        AUSTRALIA_EAST = "AustraliaEast"
        AUSTRALIA_SOUTHEAST = "AustraliaSoutheast"
        BRAZIL_SOUTH = "BrazilSouth"
        CANADA_CENTRAL = "CanadaCentral"
        CANADA_EAST = "CanadaEast"
        CENTRAL_INDIA = "CentralIndia"
        CENTRAL_US = "CentralUs"
        CHINA_EAST = "ChinaEast"
        CHINA_EAST2 = "ChinaEast2"
        CHINA_NORTH = "ChinaNorth"
        CHINA_NORTH2 = "ChinaNorth2"
        EAST_ASIA = "EastAsia"
        EAST_US = "EastUs"
        EAST_US2 = "EastUs2"
        FRANCE_CENTRAL = "FranceCentral"
        FRANCE_SOUTH = "FranceSouth"
        GERMANY_CENTRAL = "GermanyCentral"
        GERMANY_NORTH = "GermanyNorth"
        GERMANY_NORTHEAST = "GermanyNortheast"
        GERMANY_WEST_CENTRAL = "GermanyWestCentral"
        ISRAEL_CENTRAL = "IsraelCentral"
        ITALY_NORTH = "ItalyNorth"
        JAPAN_EAST = "JapanEast"
        JAPAN_WEST = "JapanWest"
        JIO_INDIA_WEST = "JioIndiaWest"
        KOREA_CENTRAL = "KoreaCentral"
        KOREA_SOUTH = "KoreaSouth"
        MEXICO_CENTRAL = "MexicoCentral"
        NEW_ZEALAND_NORTH = "NewZealandNorth"
        NORTH_CENTRAL_US = "NorthCentralUs"
        NORTH_EUROPE = "NorthEurope"
        NORWAY_EAST = "NorwayEast"
        NORWAY_WEST = "NorwayWest"
        POLAND_CENTRAL = "PolandCentral"
        QATAR_CENTRAL = "QatarCentral"
        SOUTHEAST_ASIA = "SoutheastAsia"
        SOUTH_AFRICA_NORTH = "SouthAfricaNorth"
        SOUTH_AFRICA_WEST = "SouthAfricaWest"
        SOUTH_CENTRAL_US = "SouthCentralUs"
        SOUTH_INDIA = "SouthIndia"
        SPAIN_CENTRAL = "SpainCentral"
        SWEDEN_CENTRAL = "SwedenCentral"
        SWITZERLAND_NORTH = "SwitzerlandNorth"
        SWITZERLAND_WEST = "SwitzerlandWest"
        UAE_CENTRAL = "UAECentral"
        UAE_NORTH = "UAENorth"
        UK_SOUTH = "UkSouth"
        UK_WEST = "UkWest"
        UNKNOWN = "Unknown"
        US_DO_D_CENTRAL = "USDoDCentral"
        US_DO_D_EAST = "USDoDEast"
        US_GOV_ARIZONA = "USGovArizona"
        US_GOV_IOWA = "USGovIowa"
        US_GOV_TEXAS = "USGovTexas"
        US_GOV_VIRGINIA = "USGovVirginia"
        US_NAT_EAST = "UsNatEast"
        US_NAT_WEST = "UsNatWest"
        US_SEC_CENTRAL = "UsSecCentral"
        US_SEC_EAST = "UsSecEast"
        US_SEC_WEST = "UsSecWest"
        WEST_CENTRAL_US = "WestCentralUs"
        WEST_EUROPE = "WestEurope"
        WEST_INDIA = "WestIndia"
        WEST_US = "WestUs"
        WEST_US2 = "WestUs2"


    class azure.mgmt.migrateaksassessments.models.AzureManagementOfferingType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUM = "AUM"
        AZURE_BACKUP = "AzureBackup"
        AZ_MON = "AzMon"
        NO = "No"
        SCOMMI = "SCOMMI"


    class azure.mgmt.migrateaksassessments.models.AzureOffer(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EA = "EA"
        MSAZR0003_P = "MSAZR0003P"
        MSAZR0023_P = "MSAZR0023P"
        MSAZRUSGOV0003_P = "MSAZRUSGOV0003P"
        MSMCAZR0044_P = "MSMCAZR0044P"
        MSMCAZR0059_P = "MSMCAZR0059P"
        MSMCAZR0060_P = "MSMCAZR0060P"
        MSMCAZR0063_P = "MSMCAZR0063P"
        SAVINGS_PLAN1_YEAR = "SavingsPlan1Year"
        SAVINGS_PLAN3_YEAR = "SavingsPlan3Year"
        UNKNOWN = "Unknown"


    class azure.mgmt.migrateaksassessments.models.AzureTarget(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migrateaksassessments.models.AzureVmCategory(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ALL = "All"
        COMPUTE_OPTIMIZED = "ComputeOptimized"
        GENERAL_PURPOSE = "GeneralPurpose"
        GPU_OPTIMIZED = "GpuOptimized"
        HIGH_PERFORMANCE_COMPUTE = "HighPerformanceCompute"
        ISOLATED = "Isolated"
        MEMORY_OPTIMIZED = "MemoryOptimized"
        STORAGE_OPTIMIZED = "StorageOptimized"


    class azure.mgmt.migrateaksassessments.models.BillingSettings(_Model):
        licensing_program: Optional[Union[str, LicensingProgram]]
        subscription_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                licensing_program: Optional[Union[str, LicensingProgram]] = ..., 
                subscription_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migrateaksassessments.models.CloudSuitabilityCommon(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CONDITIONALLY_SUITABLE = "ConditionallySuitable"
        NOT_SUITABLE = "NotSuitable"
        READINESS_UNKNOWN = "ReadinessUnknown"
        SUITABLE = "Suitable"
        SUITABLE_WITH_WARNINGS = "SuitableWithWarnings"
        UNKNOWN = "Unknown"


    class azure.mgmt.migrateaksassessments.models.ComputeResource(_Model):
        cores: float
        memory: float


    class azure.mgmt.migrateaksassessments.models.Configuration(_Model):
        azure_target: Optional[Union[str, AzureTarget]]
        sizing_criterion: Optional[Union[str, AssessmentSizingCriterion]]


    class azure.mgmt.migrateaksassessments.models.ConsolidationType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AS_ON_SOURCE = "AsOnSource"
        FULL = "Full"


    class azure.mgmt.migrateaksassessments.models.CostDetailsCommon(_Model):
        cost_detail: Optional[list[NameValuePairCostType]]
        saving_options: Optional[Union[str, SavingsOptions]]


    class azure.mgmt.migrateaksassessments.models.CostType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migrateaksassessments.models.CreatedByType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        APPLICATION = "Application"
        KEY = "Key"
        MANAGED_IDENTITY = "ManagedIdentity"
        USER = "User"


    class azure.mgmt.migrateaksassessments.models.DownloadUrl(_Model):
        assessment_report_url: str
        expiration_time: datetime


    class azure.mgmt.migrateaksassessments.models.EnvironmentType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DEV_TEST = "DevTest"
        PRODUCTION = "Production"
        UNKNOWN = "Unknown"


    class azure.mgmt.migrateaksassessments.models.ErrorAdditionalInfo(_Model):
        info: Optional[Any]
        type: Optional[str]


    class azure.mgmt.migrateaksassessments.models.ErrorDetail(_Model):
        additional_info: Optional[list[ErrorAdditionalInfo]]
        code: Optional[str]
        details: Optional[list[ErrorDetail]]
        message: Optional[str]
        target: Optional[str]


    class azure.mgmt.migrateaksassessments.models.ErrorResponse(_Model):
        error: Optional[ErrorDetail]

        @overload
        def __init__(
                self, 
                *, 
                error: Optional[ErrorDetail] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migrateaksassessments.models.LicensingProgram(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EA = "EA"
        MCA = "MCA"
        RETAIL = "Retail"
        UNKNOWN = "Unknown"


    class azure.mgmt.migrateaksassessments.models.LinkageKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DATABASE = "Database"
        INSTANCE = "Instance"
        MACHINE = "Machine"
        SERVER = "Server"
        UNKNOWN = "Unknown"
        WEB_APPLICATION = "WebApplication"
        WEB_SERVER = "WebServer"


    class azure.mgmt.migrateaksassessments.models.LinkageType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PARENT = "Parent"
        SOURCE = "Source"


    class azure.mgmt.migrateaksassessments.models.Linkages(_Model):
        arm_id: Optional[str]
        kind: Optional[Union[str, LinkageKind]]
        linkage_type: Optional[Union[str, LinkageType]]
        workload_name: Optional[str]


    class azure.mgmt.migrateaksassessments.models.ManagementDetails(_Model):
        name: Optional[Union[str, AzureManagementOfferingType]]
        readiness_summary: Optional[list[NameValuePairCloudSuitabilityCommon]]


    class azure.mgmt.migrateaksassessments.models.MigrateWorkloadType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DATABASE = "Database"
        HOST = "Host"
        INSTANCE = "Instance"
        MACHINE = "Machine"
        MANAGEMENT_SERVER = "ManagementServer"
        SERVER = "Server"
        UNKNOWN = "Unknown"
        WEB_APPLICATION = "WebApplication"
        WEB_SERVER = "WebServer"


    class azure.mgmt.migrateaksassessments.models.MigrationDetails(_Model):
        migration_type: Optional[Union[str, MigrationType]]
        readiness_summary: Optional[list[NameValuePairCloudSuitabilityCommon]]


    class azure.mgmt.migrateaksassessments.models.MigrationIssues(_Model):
        issue_category: Optional[Union[str, MigrationIssuesCategory]]
        issue_code: Optional[str]
        issue_description: Optional[str]
        more_information: Optional[list[MoreInformation]]
        possible_cause: Optional[str]
        recommended_actions: Optional[list[str]]


    class azure.mgmt.migrateaksassessments.models.MigrationIssuesCategory(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INTERNAL = "Internal"
        ISSUE = "Issue"
        WARNING = "Warning"


    class azure.mgmt.migrateaksassessments.models.MigrationPlatform(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IAA_S = "IaaS"
        PAA_S = "PaaS"
        SAA_S = "SaaS"
        UNKNOWN = "Unknown"


    class azure.mgmt.migrateaksassessments.models.MigrationSuitability(_Model):
        readiness: Optional[Union[str, CloudSuitabilityCommon]]


    class azure.mgmt.migrateaksassessments.models.MigrationType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        REARCHITECT = "Rearchitect"
        REHOST = "Rehost"
        REPLATFORM = "Replatform"
        RETAIN = "Retain"
        UNKNOWN = "Unknown"


    class azure.mgmt.migrateaksassessments.models.MoreInformation(_Model):
        title: str
        url: str


    class azure.mgmt.migrateaksassessments.models.NameValuePair(_Model):
        name: Optional[str]
        value: Optional[str]


    class azure.mgmt.migrateaksassessments.models.NameValuePairCloudSuitabilityCommon(_Model):
        name: Optional[Union[str, CloudSuitabilityCommon]]
        value: Optional[int]


    class azure.mgmt.migrateaksassessments.models.NameValuePairCostType(_Model):
        name: Optional[Union[str, CostType]]
        value: Optional[float]


    class azure.mgmt.migrateaksassessments.models.NameValuePairSavingsType(_Model):
        name: Optional[Union[str, SavingsType]]
        value: Optional[float]


    class azure.mgmt.migrateaksassessments.models.NodePool(_Model):
        arm_sku_name: str
        cluster_name: str
        id: str
        mode: Union[str, NodePoolMode]
        monthly_cost: float
        name: str
        node_count: int
        os_type: Union[str, OSType]
        pod_approx_monthly_cost: float
        pod_count: int


    class azure.mgmt.migrateaksassessments.models.NodePoolMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        SYSTEM = "System"
        USER = "User"


    class azure.mgmt.migrateaksassessments.models.OSType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        LINUX = "Linux"
        WINDOWS = "Windows"


    class azure.mgmt.migrateaksassessments.models.Percentile(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PERCENTILE50 = "Percentile50"
        PERCENTILE90 = "Percentile90"
        PERCENTILE95 = "Percentile95"
        PERCENTILE99 = "Percentile99"
        PERCENTILE_UNKNOWN = "PercentileUnknown"


    class azure.mgmt.migrateaksassessments.models.PerformanceData(_Model):
        percentile: Optional[Union[str, Percentile]]
        perf_data_end_time: Optional[datetime]
        perf_data_start_time: Optional[datetime]
        time_range: Optional[Union[str, TimeRange]]

        @overload
        def __init__(
                self, 
                *, 
                percentile: Optional[Union[str, Percentile]] = ..., 
                perf_data_end_time: Optional[datetime] = ..., 
                perf_data_start_time: Optional[datetime] = ..., 
                time_range: Optional[Union[str, TimeRange]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migrateaksassessments.models.PricingTier(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FREE = "Free"
        STANDARD = "Standard"


    class azure.mgmt.migrateaksassessments.models.ProvisioningState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACCEPTED = "Accepted"
        CANCELED = "Canceled"
        DELETING = "Deleting"
        FAILED = "Failed"
        PROVISIONING = "Provisioning"
        SUCCEEDED = "Succeeded"
        UPDATING = "Updating"


    class azure.mgmt.migrateaksassessments.models.ProxyResource(Resource):
        id: str
        name: str
        system_data: SystemData
        type: str


    class azure.mgmt.migrateaksassessments.models.RecommendationResult(_Model):
        cluster_name: str
        limit: ComputeResource
        request: ComputeResource


    class azure.mgmt.migrateaksassessments.models.RecommendationsMigrationIssuesMigrationSuitabilitySkus(_Model):
        confidence_score: Optional[float]
        configuration: Optional[Configuration]
        migration_issues: Optional[list[MigrationIssues]]
        migration_platform: Optional[Union[str, MigrationPlatform]]
        migration_suitability: Optional[MigrationSuitability]
        recommended_for: Optional[RecommendedFor]
        security_suitability: Optional[SecuritySuitability]
        skus: Optional[list[SkusMigrationSuitability]]
        total_cost: Optional[list[CostDetailsCommon]]
        total_savings: Optional[list[SavingsDetailsCommon]]


    class azure.mgmt.migrateaksassessments.models.RecommendedFor(_Model):
        strategies: Optional[list[Union[str, StrategyType]]]


    class azure.mgmt.migrateaksassessments.models.Resource(_Model):
        id: Optional[str]
        name: Optional[str]
        system_data: Optional[SystemData]
        type: Optional[str]


    class azure.mgmt.migrateaksassessments.models.SavingsDetailsCommon(_Model):
        saving_options: Optional[Union[str, SavingsOptions]]
        savings_detail: Optional[list[NameValuePairSavingsType]]


    class azure.mgmt.migrateaksassessments.models.SavingsOptions(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CUSTOM_AZURE_OFFER_CODE = "CustomAzureOfferCode"
        NONE = "None"
        RI1_YEAR = "RI1Year"
        RI3_YEAR = "RI3Year"
        SAVINGS_PLAN1_YEAR = "SavingsPlan1Year"
        SAVINGS_PLAN3_YEAR = "SavingsPlan3Year"


    class azure.mgmt.migrateaksassessments.models.SavingsSettings(_Model):
        azure_offer_code: Optional[Union[str, AzureOffer]]
        savings_options: Optional[Union[str, SavingsOptions]]

        @overload
        def __init__(
                self, 
                *, 
                azure_offer_code: Optional[Union[str, AzureOffer]] = ..., 
                savings_options: Optional[Union[str, SavingsOptions]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migrateaksassessments.models.SavingsType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MONTHLY_AHUB_SQL_COST_SAVINGS = "MonthlyAhubSqlCostSavings"
        MONTHLY_AZURE_HYBRID_COST_SAVINGS = "MonthlyAzureHybridCostSavings"
        MONTHLY_LINUX_AZURE_HYBRID_COST_SAVINGS = "MonthlyLinuxAzureHybridCostSavings"
        MONTHLY_VCF_BYOL_COST_DIFFERENCE = "MonthlyVcfByolCostDifference"


    class azure.mgmt.migrateaksassessments.models.Scope(_Model):
        azure_resource_graph_query: Optional[str]
        scope_type: Optional[Union[str, ScopeType]]
        server_group_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                azure_resource_graph_query: Optional[str] = ..., 
                scope_type: Optional[Union[str, ScopeType]] = ..., 
                server_group_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migrateaksassessments.models.ScopeType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_RESOURCE_GRAPH_QUERY = "AzureResourceGraphQuery"
        SERVER_GROUP_ID = "ServerGroupId"


    class azure.mgmt.migrateaksassessments.models.SecuritySuitability(_Model):
        readiness: Optional[Union[str, CloudSuitabilityCommon]]


    class azure.mgmt.migrateaksassessments.models.SkuDetails(_Model):
        capabilities: Optional[list[NameValuePair]]
        sku_name: Optional[str]
        sku_type: Optional[Union[str, SkuType]]
        total_cost: Optional[list[CostDetailsCommon]]
        total_savings: Optional[list[SavingsDetailsCommon]]


    class azure.mgmt.migrateaksassessments.models.SkuKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DETAILS = "Details"
        ENDPOINT = "Endpoint"


    class azure.mgmt.migrateaksassessments.models.SkuType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        APP_SERVICE_PLAN = "AppServicePlan"
        AZURE_SPRING_APPS = "AzureSpringApps"
        COMPUTE = "Compute"
        NETWORK = "Network"
        STORAGE = "Storage"
        UNKNOWN = "Unknown"


    class azure.mgmt.migrateaksassessments.models.SkusMigrationSuitability(_Model):
        details: Optional[SkuDetails]
        display_name: Optional[str]
        id: Optional[str]
        kind: Optional[Union[str, SkuKind]]
        resource_uri: Optional[str]
        sources: Optional[list[SourceRecommendationMigrationSuitability]]
        type: Optional[Union[str, SkuType]]


    class azure.mgmt.migrateaksassessments.models.SourceDetails(_Model):
        count: Optional[int]
        platform: Optional[Union[str, MigrationPlatform]]
        source_name: Optional[Union[str, AssessmentSource]]
        source_type: Optional[Union[str, MigrateWorkloadType]]


    class azure.mgmt.migrateaksassessments.models.SourceRecommendationMigrationSuitability(_Model):
        migration_suitability: Optional[MigrationSuitability]
        name: Optional[str]


    class azure.mgmt.migrateaksassessments.models.StrategyType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COST_OPTIMIZED = "CostOptimized"
        EFFORT_OPTIMIZED = "EffortOptimized"
        PAA_S_PREFERRED = "PaaSPreferred"


    class azure.mgmt.migrateaksassessments.models.SummaryType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        STRATEGY = "Strategy"
        TARGET = "Target"
        UNKNOWN = "Unknown"


    class azure.mgmt.migrateaksassessments.models.SystemData(_Model):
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


    class azure.mgmt.migrateaksassessments.models.TargetDetails(_Model):
        count: Optional[int]
        platform: Optional[Union[str, MigrationPlatform]]
        target_name: Optional[Union[str, AzureTarget]]
        target_type: Optional[Union[str, MigrateWorkloadType]]


    class azure.mgmt.migrateaksassessments.models.TargetSourcePair(_Model):
        confidence_score: Optional[float]
        cost_details: Optional[list[CostDetailsCommon]]
        management_details: Optional[list[ManagementDetails]]
        migration_details: Optional[MigrationDetails]
        savings_details: Optional[list[SavingsDetailsCommon]]
        source_count: Optional[int]
        source_ref: Optional[Union[str, AssessmentSource]]
        target_count: Optional[int]
        target_ref: Optional[Union[str, AzureTarget]]


    class azure.mgmt.migrateaksassessments.models.TimeRange(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CUSTOM = "Custom"
        DAY = "Day"
        MONTH = "Month"
        WEEK = "Week"


    class azure.mgmt.migrateaksassessments.models.WebServerType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IIS = "IIS"
        TOMCAT = "Tomcat"
        UNKNOWN = "Unknown"


namespace azure.mgmt.migrateaksassessments.operations

    class azure.mgmt.migrateaksassessments.operations.AKSAssessmentOperationsOperations:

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
                resource: AKSAssessment, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[AKSAssessment]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                resource: AKSAssessment, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[AKSAssessment]: ...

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
            ) -> LROPoller[AKSAssessment]: ...

        @distributed_trace
        def begin_download_url(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                body: Any, 
                **kwargs: Any
            ) -> LROPoller[DownloadUrl]: ...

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
            ) -> AKSAssessment: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> ItemPaged[AKSAssessment]: ...


    class azure.mgmt.migrateaksassessments.operations.AKSClusterOperationsOperations:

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
                cluster_name: str, 
                **kwargs: Any
            ) -> AKSCluster: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> ItemPaged[AKSCluster]: ...


    class azure.mgmt.migrateaksassessments.operations.AKSCostDetailOperationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> ItemPaged[AKSCostDetail]: ...


    class azure.mgmt.migrateaksassessments.operations.AKSOptionsOperationsOperations:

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
                assessment_options_name: str, 
                **kwargs: Any
            ) -> AKSAssessmentOptions: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> ItemPaged[AKSAssessmentOptions]: ...


    class azure.mgmt.migrateaksassessments.operations.AKSSummaryOperationsOperations:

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
            ) -> AKSSummary: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> ItemPaged[AKSSummary]: ...


    class azure.mgmt.migrateaksassessments.operations.AssessedWebApplicationOperationsOperations:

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
                assessed_workload: str, 
                **kwargs: Any
            ) -> AssessedWebApplication: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> ItemPaged[AssessedWebApplication]: ...


namespace azure.mgmt.migrateaksassessments.types

    class azure.mgmt.migrateaksassessments.types.AKSAssessment(ProxyResource, total=False):
        key "id": str
        key "name": str
        key "properties": ForwardRef('AKSAssessmentProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        properties: AKSAssessmentProperties
        systemData: SystemData
        type: str


    class azure.mgmt.migrateaksassessments.types.AKSAssessmentProperties(TypedDict, total=False):
        key "details": ForwardRef('AssessmentDetails', module='types')
        key "provisioningState": Union[str, ProvisioningState]
        key "scope": ForwardRef('Scope', module='types')
        key "settings": ForwardRef('AKSAssessmentSettings', module='types')
        details: AssessmentDetails
        provisioningState: Union[str, ProvisioningState]
        scope: Scope
        settings: AKSAssessmentSettings


    class azure.mgmt.migrateaksassessments.types.AKSAssessmentSettings(TypedDict, total=False):
        key "azureLocation": str
        key "billingSettings": ForwardRef('BillingSettings', module='types')
        key "category": Required[Union[str, AzureVmCategory]]
        key "consolidation": Required[Union[str, ConsolidationType]]
        key "currency": Union[str, AzureCurrency]
        key "discountPercentage": float
        key "environmentType": Union[str, EnvironmentType]
        key "performanceData": ForwardRef('PerformanceData', module='types')
        key "pricingTier": Required[Union[str, PricingTier]]
        key "savingsSettings": ForwardRef('SavingsSettings', module='types')
        key "scalingFactor": float
        key "sizingCriterion": Union[str, AssessmentSizingCriterion]
        azureLocation: str
        billingSettings: BillingSettings
        category: Union[str, AzureVmCategory]
        consolidation: Union[str, ConsolidationType]
        currency: Union[str, AzureCurrency]
        discountPercentage: float
        environmentType: Union[str, EnvironmentType]
        performanceData: PerformanceData
        pricingTier: Union[str, PricingTier]
        savingsSettings: SavingsSettings
        scalingFactor: float
        sizingCriterion: Union[str, AssessmentSizingCriterion]


    class azure.mgmt.migrateaksassessments.types.AssessmentDetails(TypedDict, total=False):
        key "confidenceRatingInPercentage": float
        key "createdTimestamp": str
        key "pricesTimestamp": str
        key "status": Union[str, AssessmentStatus]
        key "updatedTimestamp": str
        confidenceRatingInPercentage: float
        createdTimestamp: str
        pricesTimestamp: str
        status: Union[str, AssessmentStatus]
        updatedTimestamp: str


    class azure.mgmt.migrateaksassessments.types.BillingSettings(TypedDict, total=False):
        key "licensingProgram": Union[str, LicensingProgram]
        key "subscriptionId": str
        licensingProgram: Union[str, LicensingProgram]
        subscriptionId: str


    class azure.mgmt.migrateaksassessments.types.PerformanceData(TypedDict, total=False):
        key "percentile": Union[str, Percentile]
        key "perfDataEndTime": str
        key "perfDataStartTime": str
        key "timeRange": Union[str, TimeRange]
        percentile: Union[str, Percentile]
        perfDataEndTime: str
        perfDataStartTime: str
        timeRange: Union[str, TimeRange]


    class azure.mgmt.migrateaksassessments.types.ProxyResource(Resource, total=False):
        key "id": str
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        systemData: SystemData
        type: str


    class azure.mgmt.migrateaksassessments.types.Resource(TypedDict, total=False):
        key "id": str
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        systemData: SystemData
        type: str


    class azure.mgmt.migrateaksassessments.types.SavingsSettings(TypedDict, total=False):
        key "azureOfferCode": Union[str, AzureOffer]
        key "savingsOptions": Union[str, SavingsOptions]
        azureOfferCode: Union[str, AzureOffer]
        savingsOptions: Union[str, SavingsOptions]


    class azure.mgmt.migrateaksassessments.types.Scope(TypedDict, total=False):
        key "azureResourceGraphQuery": str
        key "scopeType": Union[str, ScopeType]
        key "serverGroupId": str
        azureResourceGraphQuery: str
        scopeType: Union[str, ScopeType]
        serverGroupId: str


    class azure.mgmt.migrateaksassessments.types.SystemData(TypedDict, total=False):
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