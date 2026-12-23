```py
namespace azure.mgmt.migratewebappassessments

    class azure.mgmt.migratewebappassessments.MigrateClient: implements ContextManager 
        assessed_web_apps_v3_operations: AssessedWebAppsV3OperationsOperations
        web_app_assessment_v3_operations: WebAppAssessmentV3OperationsOperations
        web_app_assessment_v3_summary_operations: WebAppAssessmentV3SummaryOperationsOperations
        web_app_graph_assessment_options_operations: WebAppGraphAssessmentOptionsOperationsOperations
        web_app_service_plans_operations: WebAppServicePlansOperationsOperations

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


namespace azure.mgmt.migratewebappassessments.aio

    class azure.mgmt.migratewebappassessments.aio.MigrateClient: implements AsyncContextManager 
        assessed_web_apps_v3_operations: AssessedWebAppsV3OperationsOperations
        web_app_assessment_v3_operations: WebAppAssessmentV3OperationsOperations
        web_app_assessment_v3_summary_operations: WebAppAssessmentV3SummaryOperationsOperations
        web_app_graph_assessment_options_operations: WebAppGraphAssessmentOptionsOperationsOperations
        web_app_service_plans_operations: WebAppServicePlansOperationsOperations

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


namespace azure.mgmt.migratewebappassessments.aio.operations

    class azure.mgmt.migratewebappassessments.aio.operations.AssessedWebAppsV3OperationsOperations:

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
                assessed_web_app_name: str, 
                **kwargs: Any
            ) -> AssessedWebAppV3: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[AssessedWebAppV3]: ...


    class azure.mgmt.migratewebappassessments.aio.operations.WebAppAssessmentV3OperationsOperations:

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
                resource: WebAppAssessmentV3, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[WebAppAssessmentV3]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                resource: WebAppAssessmentV3, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[WebAppAssessmentV3]: ...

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
            ) -> AsyncLROPoller[WebAppAssessmentV3]: ...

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
            ) -> WebAppAssessmentV3: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[WebAppAssessmentV3]: ...


    class azure.mgmt.migratewebappassessments.aio.operations.WebAppAssessmentV3SummaryOperationsOperations:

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
            ) -> WebAppAssessmentV3Summary: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[WebAppAssessmentV3Summary]: ...


    class azure.mgmt.migratewebappassessments.aio.operations.WebAppGraphAssessmentOptionsOperationsOperations:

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
                **kwargs: Any
            ) -> WepAppGraphAssessmentOptions: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[WepAppGraphAssessmentOptions]: ...


    class azure.mgmt.migratewebappassessments.aio.operations.WebAppServicePlansOperationsOperations:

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
                service_plan_name: str, 
                **kwargs: Any
            ) -> WebAppServicePlanV3: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[WebAppServicePlanV3]: ...


namespace azure.mgmt.migratewebappassessments.models

    class azure.mgmt.migratewebappassessments.models.AppSvcContainerSettings(_Model):
        isolation_required: bool

        @overload
        def __init__(
                self, 
                *, 
                isolation_required: bool
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratewebappassessments.models.AppSvcNativeSettings(_Model):
        isolation_required: bool

        @overload
        def __init__(
                self, 
                *, 
                isolation_required: bool
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratewebappassessments.models.AssessedWebAppV3(ProxyResource):
        id: str
        name: str
        properties: Optional[AssessedWebAppV3Properties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[AssessedWebAppV3Properties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratewebappassessments.models.AssessedWebAppV3Properties(_Model):
        created_timestamp: str
        linkages: Optional[list[Linkages]]
        recommendations: Optional[list[RecommendationsMigrationIssuesMigrationSuitabilitySkus]]
        updated_timestamp: str
        web_app_type: Union[str, WebServerType]
        workload_type: Optional[Union[str, MigrateWorkloadType]]

        @overload
        def __init__(
                self, 
                *, 
                created_timestamp: str, 
                updated_timestamp: str, 
                web_app_type: Union[str, WebServerType]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratewebappassessments.models.AssessmentDetails(_Model):
        confidence_rating_in_percentage: Optional[float]
        created_timestamp: Optional[datetime]
        prices_timestamp: Optional[datetime]
        status: Optional[Union[str, AssessmentStatus]]
        updated_timestamp: Optional[datetime]


    class azure.mgmt.migratewebappassessments.models.AssessmentSizingCriterion(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AS_ON_PREMISES = "AsOnPremises"
        PERFORMANCE_BASED = "PerformanceBased"


    class azure.mgmt.migratewebappassessments.models.AssessmentSource(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migratewebappassessments.models.AssessmentStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COMPLETED = "Completed"
        CREATED = "Created"
        DELETED = "Deleted"
        FAILED = "Failed"
        INVALID = "Invalid"
        OUT_DATED = "OutDated"
        OUT_OF_SYNC = "OutOfSync"
        RUNNING = "Running"
        UPDATED = "Updated"


    class azure.mgmt.migratewebappassessments.models.AzureCurrency(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migratewebappassessments.models.AzureLocation(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migratewebappassessments.models.AzureManagementOfferingType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUM = "AUM"
        AZURE_BACKUP = "AzureBackup"
        AZ_MON = "AzMon"
        NO = "No"
        SCOMMI = "SCOMMI"


    class azure.mgmt.migratewebappassessments.models.AzureOffer(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migratewebappassessments.models.AzureSecurityOfferingType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MDC = "MDC"
        NO = "NO"


    class azure.mgmt.migratewebappassessments.models.AzureTarget(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migratewebappassessments.models.AzureWebAppTier(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BASIC = "Basic"
        FREE = "Free"
        ISOLATED = "Isolated"
        PREMIUM = "Premium"
        PREMIUM_V2 = "PremiumV2"
        SHARED = "Shared"
        STANDARD = "Standard"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratewebappassessments.models.BillingSettings(_Model):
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


    class azure.mgmt.migratewebappassessments.models.CloudSuitabilityCommon(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CONDITIONALLY_SUITABLE = "ConditionallySuitable"
        NOT_SUITABLE = "NotSuitable"
        READINESS_UNKNOWN = "ReadinessUnknown"
        SUITABLE = "Suitable"
        SUITABLE_WITH_WARNINGS = "SuitableWithWarnings"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratewebappassessments.models.Configuration(_Model):
        azure_target: Optional[Union[str, AzureTarget]]
        sizing_criterion: Optional[Union[str, AssessmentSizingCriterion]]


    class azure.mgmt.migratewebappassessments.models.CostComponent(_Model):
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


    class azure.mgmt.migratewebappassessments.models.CostComponentName(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MONTHLY_AVS_NODE_COST = "MonthlyAvsNodeCost"
        MONTHLY_AZURE_HYBRID_COST_SAVINGS = "MonthlyAzureHybridCostSavings"
        MONTHLY_EXTERNAL_STORAGE_COST = "MonthlyExternalStorageCost"
        MONTHLY_LINUX_AZURE_HYBRID_COST_SAVINGS = "MonthlyLinuxAzureHybridCostSavings"
        MONTHLY_NETWORK_COST = "MonthlyNetworkCost"
        MONTHLY_PREMIUM_V2_STORAGE_COST = "MonthlyPremiumV2StorageCost"
        MONTHLY_SECURITY_COST = "MonthlySecurityCost"
        MONTHLY_VCF_BYOL_COST_DIFFERENCE = "MonthlyVcfByolCostDifference"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratewebappassessments.models.CostDetailsCommon(_Model):
        cost_detail: Optional[list[NameValuePairCostType]]
        saving_options: Optional[Union[str, SavingsOptions]]


    class azure.mgmt.migratewebappassessments.models.CostType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migratewebappassessments.models.CreatedByType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        APPLICATION = "Application"
        KEY = "Key"
        MANAGED_IDENTITY = "ManagedIdentity"
        USER = "User"


    class azure.mgmt.migratewebappassessments.models.DiscoveredEntityLightSummary(_Model):
        number_of_machines: int
        number_of_servers: int
        number_of_web_apps: int

        @overload
        def __init__(
                self, 
                *, 
                number_of_machines: int, 
                number_of_servers: int, 
                number_of_web_apps: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratewebappassessments.models.DownloadUrl(_Model):
        assessment_report_url: str
        expiration_time: datetime


    class azure.mgmt.migratewebappassessments.models.EnvironmentType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DEV_TEST = "DevTest"
        PRODUCTION = "Production"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratewebappassessments.models.ErrorAdditionalInfo(_Model):
        info: Optional[Any]
        type: Optional[str]


    class azure.mgmt.migratewebappassessments.models.ErrorDetail(_Model):
        additional_info: Optional[list[ErrorAdditionalInfo]]
        code: Optional[str]
        details: Optional[list[ErrorDetail]]
        message: Optional[str]
        target: Optional[str]


    class azure.mgmt.migratewebappassessments.models.ErrorResponse(_Model):
        error: Optional[ErrorDetail]

        @overload
        def __init__(
                self, 
                *, 
                error: Optional[ErrorDetail] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratewebappassessments.models.LicensingProgram(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EA = "EA"
        MCA = "MCA"
        RETAIL = "Retail"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratewebappassessments.models.LinkageKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DATABASE = "Database"
        INSTANCE = "Instance"
        MACHINE = "Machine"
        SERVER = "Server"
        UNKNOWN = "Unknown"
        WEB_APPLICATION = "WebApplication"
        WEB_SERVER = "WebServer"


    class azure.mgmt.migratewebappassessments.models.LinkageType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PARENT = "Parent"
        SOURCE = "Source"


    class azure.mgmt.migratewebappassessments.models.Linkages(_Model):
        arm_id: Optional[str]
        kind: Optional[Union[str, LinkageKind]]
        linkage_type: Optional[Union[str, LinkageType]]
        workload_name: Optional[str]


    class azure.mgmt.migratewebappassessments.models.ManagementDetails(_Model):
        name: Optional[Union[str, AzureManagementOfferingType]]
        readiness_summary: Optional[list[NameValuePairCloudSuitabilityCommon]]


    class azure.mgmt.migratewebappassessments.models.MigrateWorkloadType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DATABASE = "Database"
        HOST = "Host"
        INSTANCE = "Instance"
        MACHINE = "Machine"
        MANAGEMENT_SERVER = "ManagementServer"
        SERVER = "Server"
        UNKNOWN = "Unknown"
        WEB_APPLICATION = "WebApplication"
        WEB_SERVER = "WebServer"


    class azure.mgmt.migratewebappassessments.models.MigrationDetails(_Model):
        migration_type: Optional[Union[str, MigrationType]]
        readiness_summary: Optional[list[NameValuePairCloudSuitabilityCommon]]


    class azure.mgmt.migratewebappassessments.models.MigrationIssues(_Model):
        issue_category: Optional[Union[str, MigrationIssuesCategory]]
        issue_code: Optional[str]
        issue_description: Optional[str]
        more_information: Optional[list[MoreInformation]]
        possible_cause: Optional[str]
        recommended_actions: Optional[list[str]]


    class azure.mgmt.migratewebappassessments.models.MigrationIssuesCategory(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INTERNAL = "Internal"
        ISSUE = "Issue"
        WARNING = "Warning"


    class azure.mgmt.migratewebappassessments.models.MigrationPlatform(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IAA_S = "IaaS"
        PAA_S = "PaaS"
        SAA_S = "SaaS"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratewebappassessments.models.MigrationSuitability(_Model):
        readiness: Optional[Union[str, CloudSuitabilityCommon]]


    class azure.mgmt.migratewebappassessments.models.MigrationType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        REARCHITECT = "Rearchitect"
        REHOST = "Rehost"
        REPLATFORM = "Replatform"
        RETAIN = "Retain"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratewebappassessments.models.MoreInformation(_Model):
        title: str
        url: str


    class azure.mgmt.migratewebappassessments.models.NameValuePair(_Model):
        name: Optional[str]
        value: Optional[str]


    class azure.mgmt.migratewebappassessments.models.NameValuePairCloudSuitabilityCommon(_Model):
        name: Optional[Union[str, CloudSuitabilityCommon]]
        value: Optional[int]


    class azure.mgmt.migratewebappassessments.models.NameValuePairCostType(_Model):
        name: Optional[Union[str, CostType]]
        value: Optional[float]


    class azure.mgmt.migratewebappassessments.models.NameValuePairSavingsType(_Model):
        name: Optional[Union[str, SavingsType]]
        value: Optional[float]


    class azure.mgmt.migratewebappassessments.models.Percentile(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PERCENTILE50 = "Percentile50"
        PERCENTILE90 = "Percentile90"
        PERCENTILE95 = "Percentile95"
        PERCENTILE99 = "Percentile99"
        PERCENTILE_UNKNOWN = "PercentileUnknown"


    class azure.mgmt.migratewebappassessments.models.PerformanceData(_Model):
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


    class azure.mgmt.migratewebappassessments.models.ProvisioningState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACCEPTED = "Accepted"
        CANCELED = "Canceled"
        DELETING = "Deleting"
        FAILED = "Failed"
        PROVISIONING = "Provisioning"
        SUCCEEDED = "Succeeded"
        UPDATING = "Updating"


    class azure.mgmt.migratewebappassessments.models.ProxyResource(Resource):
        id: str
        name: str
        system_data: SystemData
        type: str


    class azure.mgmt.migratewebappassessments.models.RecommendationsMigrationIssuesMigrationSuitabilitySkus(_Model):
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


    class azure.mgmt.migratewebappassessments.models.RecommendedFor(_Model):
        strategies: Optional[list[Union[str, StrategyType]]]


    class azure.mgmt.migratewebappassessments.models.Resource(_Model):
        id: Optional[str]
        name: Optional[str]
        system_data: Optional[SystemData]
        type: Optional[str]


    class azure.mgmt.migratewebappassessments.models.SavingsDetailsCommon(_Model):
        saving_options: Optional[Union[str, SavingsOptions]]
        savings_detail: Optional[list[NameValuePairSavingsType]]


    class azure.mgmt.migratewebappassessments.models.SavingsOptions(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CUSTOM_AZURE_OFFER_CODE = "CustomAzureOfferCode"
        NONE = "None"
        RI1_YEAR = "RI1Year"
        RI3_YEAR = "RI3Year"
        SAVINGS_PLAN1_YEAR = "SavingsPlan1Year"
        SAVINGS_PLAN3_YEAR = "SavingsPlan3Year"


    class azure.mgmt.migratewebappassessments.models.SavingsSettings(_Model):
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


    class azure.mgmt.migratewebappassessments.models.SavingsType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MONTHLY_AHUB_SQL_COST_SAVINGS = "MonthlyAhubSqlCostSavings"
        MONTHLY_AZURE_HYBRID_COST_SAVINGS = "MonthlyAzureHybridCostSavings"
        MONTHLY_LINUX_AZURE_HYBRID_COST_SAVINGS = "MonthlyLinuxAzureHybridCostSavings"
        MONTHLY_VCF_BYOL_COST_DIFFERENCE = "MonthlyVcfByolCostDifference"


    class azure.mgmt.migratewebappassessments.models.Scope(_Model):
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


    class azure.mgmt.migratewebappassessments.models.ScopeType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_RESOURCE_GRAPH_QUERY = "AzureResourceGraphQuery"
        SERVER_GROUP_ID = "ServerGroupId"


    class azure.mgmt.migratewebappassessments.models.SecuritySuitability(_Model):
        readiness: Optional[Union[str, CloudSuitabilityCommon]]


    class azure.mgmt.migratewebappassessments.models.SkuDetails(_Model):
        capabilities: Optional[list[NameValuePair]]
        sku_name: Optional[str]
        sku_type: Optional[Union[str, SkuType]]
        total_cost: Optional[list[CostDetailsCommon]]
        total_savings: Optional[list[SavingsDetailsCommon]]


    class azure.mgmt.migratewebappassessments.models.SkuKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DETAILS = "Details"
        ENDPOINT = "Endpoint"


    class azure.mgmt.migratewebappassessments.models.SkuType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        APP_SERVICE_PLAN = "AppServicePlan"
        AZURE_SPRING_APPS = "AzureSpringApps"
        COMPUTE = "Compute"
        NETWORK = "Network"
        STORAGE = "Storage"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratewebappassessments.models.SkusMigrationSuitability(_Model):
        details: Optional[SkuDetails]
        display_name: Optional[str]
        id: Optional[str]
        kind: Optional[Union[str, SkuKind]]
        resource_uri: Optional[str]
        sources: Optional[list[SourceRecommendationMigrationSuitability]]
        type: Optional[Union[str, SkuType]]


    class azure.mgmt.migratewebappassessments.models.SourceDetails(_Model):
        count: Optional[int]
        platform: Optional[Union[str, MigrationPlatform]]
        source_name: Optional[Union[str, AssessmentSource]]
        source_type: Optional[Union[str, MigrateWorkloadType]]


    class azure.mgmt.migratewebappassessments.models.SourceRecommendationMigrationSuitability(_Model):
        migration_suitability: Optional[MigrationSuitability]
        name: Optional[str]


    class azure.mgmt.migratewebappassessments.models.StrategyType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COST_OPTIMIZED = "CostOptimized"
        EFFORT_OPTIMIZED = "EffortOptimized"
        PAA_S_PREFERRED = "PaaSPreferred"


    class azure.mgmt.migratewebappassessments.models.SummaryType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        STRATEGY = "Strategy"
        TARGET = "Target"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratewebappassessments.models.SystemData(_Model):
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


    class azure.mgmt.migratewebappassessments.models.TargetDetails(_Model):
        count: Optional[int]
        platform: Optional[Union[str, MigrationPlatform]]
        target_name: Optional[Union[str, AzureTarget]]
        target_type: Optional[Union[str, MigrateWorkloadType]]


    class azure.mgmt.migratewebappassessments.models.TargetSourcePair(_Model):
        confidence_score: Optional[float]
        cost_details: Optional[list[CostDetailsCommon]]
        management_details: Optional[list[ManagementDetails]]
        migration_details: Optional[MigrationDetails]
        savings_details: Optional[list[SavingsDetailsCommon]]
        source_count: Optional[int]
        source_ref: Optional[Union[str, AssessmentSource]]
        target_count: Optional[int]
        target_ref: Optional[Union[str, AzureTarget]]


    class azure.mgmt.migratewebappassessments.models.TimeRange(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CUSTOM = "Custom"
        DAY = "Day"
        MONTH = "Month"
        WEEK = "Week"


    class azure.mgmt.migratewebappassessments.models.WebAppAssessmentSettings(_Model):
        app_svc_container_settings: AppSvcContainerSettings
        app_svc_native_settings: AppSvcNativeSettings
        azure_location: Optional[str]
        azure_security_offering_type: Union[str, AzureSecurityOfferingType]
        billing_settings: Optional[BillingSettings]
        currency: Optional[Union[str, AzureCurrency]]
        discount_percentage: Optional[float]
        environment_type: Optional[Union[str, EnvironmentType]]
        performance_data: Optional[PerformanceData]
        savings_settings: Optional[SavingsSettings]
        scaling_factor: Optional[float]
        sizing_criterion: Optional[Union[str, AssessmentSizingCriterion]]

        @overload
        def __init__(
                self, 
                *, 
                app_svc_container_settings: AppSvcContainerSettings, 
                app_svc_native_settings: AppSvcNativeSettings, 
                azure_location: Optional[str] = ..., 
                azure_security_offering_type: Union[str, AzureSecurityOfferingType], 
                billing_settings: Optional[BillingSettings] = ..., 
                currency: Optional[Union[str, AzureCurrency]] = ..., 
                discount_percentage: Optional[float] = ..., 
                environment_type: Optional[Union[str, EnvironmentType]] = ..., 
                performance_data: Optional[PerformanceData] = ..., 
                savings_settings: Optional[SavingsSettings] = ..., 
                scaling_factor: Optional[float] = ..., 
                sizing_criterion: Optional[Union[str, AssessmentSizingCriterion]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratewebappassessments.models.WebAppAssessmentV3(ProxyResource):
        id: str
        name: str
        properties: Optional[WebAppAssessmentV3Properties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[WebAppAssessmentV3Properties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratewebappassessments.models.WebAppAssessmentV3Properties(_Model):
        details: Optional[AssessmentDetails]
        fallback_machine_assessment_arm_id: Optional[str]
        provisioning_state: Optional[Union[str, ProvisioningState]]
        scope: Optional[Scope]
        settings: Optional[WebAppAssessmentSettings]

        @overload
        def __init__(
                self, 
                *, 
                details: Optional[AssessmentDetails] = ..., 
                fallback_machine_assessment_arm_id: Optional[str] = ..., 
                scope: Optional[Scope] = ..., 
                settings: Optional[WebAppAssessmentSettings] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratewebappassessments.models.WebAppAssessmentV3Summary(ProxyResource):
        id: str
        name: str
        properties: Optional[WebAppSummaryProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[WebAppSummaryProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratewebappassessments.models.WebAppServicePlanV3(ProxyResource):
        id: str
        name: str
        properties: Optional[WebAppServicePlanV3Properties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[WebAppServicePlanV3Properties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratewebappassessments.models.WebAppServicePlanV3Properties(_Model):
        cores: int
        cost_components: list[CostComponent]
        created_timestamp: datetime
        monthly_cost: float
        number_of_web_apps: int
        ram: float
        scale_out_instances: int
        storage: float
        updated_timestamp: datetime
        web_app_service_plan_name: str
        web_app_sku_name: str
        web_app_sku_size: str
        web_app_target_type: Union[str, WebAppTargetType]
        web_app_type: Union[str, WebServerType]


    class azure.mgmt.migratewebappassessments.models.WebAppSummaryProperties(_Model):
        cost_components: Optional[list[CostDetailsCommon]]
        discovered_entity_light_summary: Optional[DiscoveredEntityLightSummary]
        savings_components: Optional[list[SavingsDetailsCommon]]
        sources: Optional[list[SourceDetails]]
        summary_name: Optional[str]
        summary_type: Optional[Union[str, SummaryType]]
        target_source_mapping: Optional[list[TargetSourcePair]]
        targets: Optional[list[TargetDetails]]


    class azure.mgmt.migratewebappassessments.models.WebAppTargetType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_APP_SERVICE = "AzureAppService"
        AZURE_APP_SERVICE_CONTAINER = "AzureAppServiceContainer"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratewebappassessments.models.WebServerType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IIS = "IIS"
        TOMCAT = "Tomcat"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratewebappassessments.models.WepAppAssessmentOptionsOutboundEdgeGroup(_Model):
        currencies: list[Union[str, AzureCurrency]]
        licensing_program: list[Union[str, LicensingProgram]]
        savings_options: list[Union[str, SavingsOptions]]
        target_locations: list[Union[str, AzureLocation]]
        web_app_tier: list[Union[str, AzureWebAppTier]]

        @overload
        def __init__(
                self, 
                *, 
                currencies: list[Union[str, AzureCurrency]], 
                licensing_program: list[Union[str, LicensingProgram]], 
                savings_options: list[Union[str, SavingsOptions]], 
                target_locations: list[Union[str, AzureLocation]], 
                web_app_tier: list[Union[str, AzureWebAppTier]]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratewebappassessments.models.WepAppGraphAssessmentOptions(ProxyResource):
        id: str
        name: str
        properties: Optional[WepAppGraphAssessmentOptionsProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[WepAppGraphAssessmentOptionsProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratewebappassessments.models.WepAppGraphAssessmentOptionsProperties(_Model):
        edges: dict[str, WepAppAssessmentOptionsOutboundEdgeGroup]

        @overload
        def __init__(
                self, 
                *, 
                edges: dict[str, WepAppAssessmentOptionsOutboundEdgeGroup]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


namespace azure.mgmt.migratewebappassessments.operations

    class azure.mgmt.migratewebappassessments.operations.AssessedWebAppsV3OperationsOperations:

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
                assessed_web_app_name: str, 
                **kwargs: Any
            ) -> AssessedWebAppV3: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> ItemPaged[AssessedWebAppV3]: ...


    class azure.mgmt.migratewebappassessments.operations.WebAppAssessmentV3OperationsOperations:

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
                resource: WebAppAssessmentV3, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[WebAppAssessmentV3]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                resource: WebAppAssessmentV3, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[WebAppAssessmentV3]: ...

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
            ) -> LROPoller[WebAppAssessmentV3]: ...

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
            ) -> WebAppAssessmentV3: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> ItemPaged[WebAppAssessmentV3]: ...


    class azure.mgmt.migratewebappassessments.operations.WebAppAssessmentV3SummaryOperationsOperations:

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
            ) -> WebAppAssessmentV3Summary: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> ItemPaged[WebAppAssessmentV3Summary]: ...


    class azure.mgmt.migratewebappassessments.operations.WebAppGraphAssessmentOptionsOperationsOperations:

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
                **kwargs: Any
            ) -> WepAppGraphAssessmentOptions: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> ItemPaged[WepAppGraphAssessmentOptions]: ...


    class azure.mgmt.migratewebappassessments.operations.WebAppServicePlansOperationsOperations:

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
                service_plan_name: str, 
                **kwargs: Any
            ) -> WebAppServicePlanV3: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> ItemPaged[WebAppServicePlanV3]: ...


namespace azure.mgmt.migratewebappassessments.types

    class azure.mgmt.migratewebappassessments.types.AppSvcContainerSettings(TypedDict, total=False):
        key "isolationRequired": Required[bool]
        isolationRequired: bool


    class azure.mgmt.migratewebappassessments.types.AppSvcNativeSettings(TypedDict, total=False):
        key "isolationRequired": Required[bool]
        isolationRequired: bool


    class azure.mgmt.migratewebappassessments.types.AssessmentDetails(TypedDict, total=False):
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


    class azure.mgmt.migratewebappassessments.types.BillingSettings(TypedDict, total=False):
        key "licensingProgram": Union[str, LicensingProgram]
        key "subscriptionId": str
        licensingProgram: Union[str, LicensingProgram]
        subscriptionId: str


    class azure.mgmt.migratewebappassessments.types.PerformanceData(TypedDict, total=False):
        key "percentile": Union[str, Percentile]
        key "perfDataEndTime": str
        key "perfDataStartTime": str
        key "timeRange": Union[str, TimeRange]
        percentile: Union[str, Percentile]
        perfDataEndTime: str
        perfDataStartTime: str
        timeRange: Union[str, TimeRange]


    class azure.mgmt.migratewebappassessments.types.ProxyResource(Resource, total=False):
        key "id": str
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        systemData: SystemData
        type: str


    class azure.mgmt.migratewebappassessments.types.Resource(TypedDict, total=False):
        key "id": str
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        systemData: SystemData
        type: str


    class azure.mgmt.migratewebappassessments.types.SavingsSettings(TypedDict, total=False):
        key "azureOfferCode": Union[str, AzureOffer]
        key "savingsOptions": Union[str, SavingsOptions]
        azureOfferCode: Union[str, AzureOffer]
        savingsOptions: Union[str, SavingsOptions]


    class azure.mgmt.migratewebappassessments.types.Scope(TypedDict, total=False):
        key "azureResourceGraphQuery": str
        key "scopeType": Union[str, ScopeType]
        key "serverGroupId": str
        azureResourceGraphQuery: str
        scopeType: Union[str, ScopeType]
        serverGroupId: str


    class azure.mgmt.migratewebappassessments.types.SystemData(TypedDict, total=False):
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


    class azure.mgmt.migratewebappassessments.types.WebAppAssessmentSettings(TypedDict, total=False):
        key "appSvcContainerSettings": Required[AppSvcContainerSettings]
        key "appSvcNativeSettings": Required[AppSvcNativeSettings]
        key "azureLocation": str
        key "azureSecurityOfferingType": Required[Union[str, AzureSecurityOfferingType]]
        key "billingSettings": ForwardRef('BillingSettings', module='types')
        key "currency": Union[str, AzureCurrency]
        key "discountPercentage": float
        key "environmentType": Union[str, EnvironmentType]
        key "performanceData": ForwardRef('PerformanceData', module='types')
        key "savingsSettings": ForwardRef('SavingsSettings', module='types')
        key "scalingFactor": float
        key "sizingCriterion": Union[str, AssessmentSizingCriterion]
        appSvcContainerSettings: AppSvcContainerSettings
        appSvcNativeSettings: AppSvcNativeSettings
        azureLocation: str
        azureSecurityOfferingType: Union[str, AzureSecurityOfferingType]
        billingSettings: BillingSettings
        currency: Union[str, AzureCurrency]
        discountPercentage: float
        environmentType: Union[str, EnvironmentType]
        performanceData: PerformanceData
        savingsSettings: SavingsSettings
        scalingFactor: float
        sizingCriterion: Union[str, AssessmentSizingCriterion]


    class azure.mgmt.migratewebappassessments.types.WebAppAssessmentV3(ProxyResource, total=False):
        key "id": str
        key "name": str
        key "properties": ForwardRef('WebAppAssessmentV3Properties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        properties: WebAppAssessmentV3Properties
        systemData: SystemData
        type: str


    class azure.mgmt.migratewebappassessments.types.WebAppAssessmentV3Properties(TypedDict, total=False):
        key "details": ForwardRef('AssessmentDetails', module='types')
        key "fallbackMachineAssessmentArmId": str
        key "provisioningState": Union[str, ProvisioningState]
        key "scope": ForwardRef('Scope', module='types')
        key "settings": ForwardRef('WebAppAssessmentSettings', module='types')
        details: AssessmentDetails
        fallbackMachineAssessmentArmId: str
        provisioningState: Union[str, ProvisioningState]
        scope: Scope
        settings: WebAppAssessmentSettings


```