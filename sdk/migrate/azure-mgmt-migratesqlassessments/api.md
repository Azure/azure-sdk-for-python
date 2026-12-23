```py
namespace azure.mgmt.migratesqlassessments

    class azure.mgmt.migratesqlassessments.MigrateClient: implements ContextManager 
        assessed_sql_database_v3_operations: AssessedSqlDatabaseV3OperationsOperations
        assessed_sql_instance_v3_operations: AssessedSqlInstanceV3OperationsOperations
        assessed_sql_machines_v3_operations: AssessedSqlMachinesV3OperationsOperations
        sql_assessment_v3_operations: SqlAssessmentV3OperationsOperations
        sql_assessment_v3_summary_operations: SqlAssessmentV3SummaryOperationsOperations
        sql_graph_assessment_options_operations: SqlGraphAssessmentOptionsOperationsOperations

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


namespace azure.mgmt.migratesqlassessments.aio

    class azure.mgmt.migratesqlassessments.aio.MigrateClient: implements AsyncContextManager 
        assessed_sql_database_v3_operations: AssessedSqlDatabaseV3OperationsOperations
        assessed_sql_instance_v3_operations: AssessedSqlInstanceV3OperationsOperations
        assessed_sql_machines_v3_operations: AssessedSqlMachinesV3OperationsOperations
        sql_assessment_v3_operations: SqlAssessmentV3OperationsOperations
        sql_assessment_v3_summary_operations: SqlAssessmentV3SummaryOperationsOperations
        sql_graph_assessment_options_operations: SqlGraphAssessmentOptionsOperationsOperations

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


namespace azure.mgmt.migratesqlassessments.aio.operations

    class azure.mgmt.migratesqlassessments.aio.operations.AssessedSqlDatabaseV3OperationsOperations:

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
                assessed_sql_database_name: str, 
                **kwargs: Any
            ) -> AssessedSqlDatabaseV3: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                *, 
                continuation_token_parameter: Optional[str] = ..., 
                filter: Optional[str] = ..., 
                page_size: Optional[int] = ..., 
                total_record_count: Optional[int] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[AssessedSqlDatabaseV3]: ...


    class azure.mgmt.migratesqlassessments.aio.operations.AssessedSqlInstanceV3OperationsOperations:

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
                assessed_sql_instance_name: str, 
                **kwargs: Any
            ) -> AssessedSqlInstanceV3: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                *, 
                continuation_token_parameter: Optional[str] = ..., 
                filter: Optional[str] = ..., 
                page_size: Optional[int] = ..., 
                total_record_count: Optional[int] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[AssessedSqlInstanceV3]: ...


    class azure.mgmt.migratesqlassessments.aio.operations.AssessedSqlMachinesV3OperationsOperations:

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
                assessed_sql_machine_name: str, 
                **kwargs: Any
            ) -> AssessedSqlMachineV3: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                *, 
                continuation_token_parameter: Optional[str] = ..., 
                filter: Optional[str] = ..., 
                page_size: Optional[int] = ..., 
                total_record_count: Optional[int] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[AssessedSqlMachineV3]: ...


    class azure.mgmt.migratesqlassessments.aio.operations.SqlAssessmentV3OperationsOperations:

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
                resource: SqlAssessmentV3, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[SqlAssessmentV3]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                resource: SqlAssessmentV3, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[SqlAssessmentV3]: ...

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
            ) -> AsyncLROPoller[SqlAssessmentV3]: ...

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
            ) -> SqlAssessmentV3: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[SqlAssessmentV3]: ...


    class azure.mgmt.migratesqlassessments.aio.operations.SqlAssessmentV3SummaryOperationsOperations:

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
            ) -> SqlAssessmentV3Summary: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[SqlAssessmentV3Summary]: ...


    class azure.mgmt.migratesqlassessments.aio.operations.SqlGraphAssessmentOptionsOperationsOperations:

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
            ) -> SqlGraphAssessmentOptions: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[SqlGraphAssessmentOptions]: ...


namespace azure.mgmt.migratesqlassessments.models

    class azure.mgmt.migratesqlassessments.models.AssessedMachineType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ASSESSED_MACHINE = "AssessedMachine"
        AVS_ASSESSED_MACHINE = "AvsAssessedMachine"
        SQL_ASSESSED_MACHINE = "SqlAssessedMachine"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratesqlassessments.models.AssessedSqlDatabaseV3(ProxyResource):
        id: str
        name: str
        properties: Optional[AssessedSqlDatabaseV3Properties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[AssessedSqlDatabaseV3Properties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.AssessedSqlDatabaseV3Properties(_Model):
        created_timestamp: Optional[datetime]
        extended_details: Optional[SqlDbExtendedDetails]
        linkages: Optional[list[Linkages]]
        recommendations: Optional[list[SqlEntityRecommendations]]
        updated_timestamp: Optional[datetime]
        workload_type: Optional[Union[str, MigrateWorkloadType]]


    class azure.mgmt.migratesqlassessments.models.AssessedSqlDiskDataV3(_Model):
        display_name: Optional[str]
        gigabytes_provisioned: Optional[float]
        megabytes_per_second_of_read: Optional[float]
        megabytes_per_second_of_write: Optional[float]
        name: Optional[str]
        number_of_read_operations_per_second: Optional[float]
        number_of_write_operations_per_second: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                gigabytes_provisioned: Optional[float] = ..., 
                megabytes_per_second_of_read: Optional[float] = ..., 
                megabytes_per_second_of_write: Optional[float] = ..., 
                number_of_read_operations_per_second: Optional[float] = ..., 
                number_of_write_operations_per_second: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.AssessedSqlInstanceDatabaseSummary(_Model):
        largest_database_size_in_mb: Optional[float]
        number_of_user_databases: Optional[int]
        total_database_size_in_mb: Optional[float]
        total_discovered_user_databases: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                largest_database_size_in_mb: Optional[float] = ..., 
                number_of_user_databases: Optional[int] = ..., 
                total_database_size_in_mb: Optional[float] = ..., 
                total_discovered_user_databases: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.AssessedSqlInstanceDiskDetails(_Model):
        disk_id: Optional[str]
        disk_size_in_mb: Optional[float]
        megabytes_per_second_of_read: Optional[float]
        megabytes_per_second_of_write: Optional[float]
        number_of_read_operations_per_second: Optional[float]
        number_of_write_operations_per_second: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                disk_id: Optional[str] = ..., 
                disk_size_in_mb: Optional[float] = ..., 
                megabytes_per_second_of_read: Optional[float] = ..., 
                megabytes_per_second_of_write: Optional[float] = ..., 
                number_of_read_operations_per_second: Optional[float] = ..., 
                number_of_write_operations_per_second: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.AssessedSqlInstanceStorageDetails(_Model):
        disk_size_in_mb: Optional[float]
        megabytes_per_second_of_read: Optional[float]
        megabytes_per_second_of_write: Optional[float]
        number_of_read_operations_per_second: Optional[float]
        number_of_write_operations_per_second: Optional[float]
        storage_type: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                disk_size_in_mb: Optional[float] = ..., 
                megabytes_per_second_of_read: Optional[float] = ..., 
                megabytes_per_second_of_write: Optional[float] = ..., 
                number_of_read_operations_per_second: Optional[float] = ..., 
                number_of_write_operations_per_second: Optional[float] = ..., 
                storage_type: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.AssessedSqlInstanceV3(ProxyResource):
        id: str
        name: str
        properties: Optional[AssessedSqlInstanceV3Properties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[AssessedSqlInstanceV3Properties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.AssessedSqlInstanceV3Properties(_Model):
        created_timestamp: Optional[datetime]
        extended_details: Optional[SqlInstanceExtendedDetails]
        linkages: Optional[list[Linkages]]
        recommendations: Optional[list[SqlEntityRecommendations]]
        updated_timestamp: Optional[datetime]
        workload_type: Optional[Union[str, MigrateWorkloadType]]


    class azure.mgmt.migratesqlassessments.models.AssessedSqlMachineV3(ProxyResource):
        id: str
        name: str
        properties: Optional[AssessedSqlMachineV3Properties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[AssessedSqlMachineV3Properties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.AssessedSqlMachineV3Properties(_Model):
        assessed_machine_type: Optional[Union[str, AssessedMachineType]]
        created_timestamp: Optional[datetime]
        extended_details: Optional[SqlMachineExtendedDetails]
        linkages: Optional[list[Linkages]]
        recommendations: Optional[list[SqlMachineRecommendations]]
        updated_timestamp: Optional[datetime]
        workload_type: Optional[Union[str, MigrateWorkloadType]]


    class azure.mgmt.migratesqlassessments.models.AssessedSqlNetworkAdaptersV3(_Model):
        display_name: Optional[str]
        ip_addresses: Optional[list[str]]
        mac_address: Optional[str]
        megabytes_per_second_recieved: Optional[float]
        megabytes_per_second_transmitted: Optional[float]
        name: Optional[str]
        net_gigabytes_transmitted_per_month: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                mac_address: Optional[str] = ..., 
                megabytes_per_second_recieved: Optional[float] = ..., 
                megabytes_per_second_transmitted: Optional[float] = ..., 
                net_gigabytes_transmitted_per_month: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.AssessmentDetails(_Model):
        confidence_rating_in_percentage: Optional[float]
        created_timestamp: Optional[datetime]
        prices_timestamp: Optional[datetime]
        status: Optional[Union[str, AssessmentStatus]]
        updated_timestamp: Optional[datetime]


    class azure.mgmt.migratesqlassessments.models.AssessmentSizingCriterion(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AS_ON_PREMISES = "AsOnPremises"
        PERFORMANCE_BASED = "PerformanceBased"


    class azure.mgmt.migratesqlassessments.models.AssessmentSource(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migratesqlassessments.models.AssessmentStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COMPLETED = "Completed"
        CREATED = "Created"
        DELETED = "Deleted"
        FAILED = "Failed"
        INVALID = "Invalid"
        OUT_DATED = "OutDated"
        OUT_OF_SYNC = "OutOfSync"
        RUNNING = "Running"
        UPDATED = "Updated"


    class azure.mgmt.migratesqlassessments.models.AsyncCommitModeIntent(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DISASTER_RECOVERY = "DisasterRecovery"
        HIGH_AVAILABILITY = "HighAvailability"
        NONE = "None"


    class azure.mgmt.migratesqlassessments.models.AzureCurrency(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migratesqlassessments.models.AzureLocation(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migratesqlassessments.models.AzureManagementOfferingType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUM = "AUM"
        AZURE_BACKUP = "AzureBackup"
        AZ_MON = "AzMon"
        NO = "No"
        SCOMMI = "SCOMMI"


    class azure.mgmt.migratesqlassessments.models.AzureOffer(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migratesqlassessments.models.AzureSecurityOfferingType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MDC = "MDC"
        NO = "NO"


    class azure.mgmt.migratesqlassessments.models.AzureSqlDataBaseType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTOMATIC = "Automatic"
        ELASTIC_POOL = "ElasticPool"
        SINGLE_DATABASE = "SingleDatabase"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratesqlassessments.models.AzureSqlInstanceType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTOMATIC = "Automatic"
        INSTANCE_POOLS = "InstancePools"
        SINGLE_INSTANCE = "SingleInstance"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratesqlassessments.models.AzureSqlPurchaseModel(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DTU = "DTU"
        UNKNOWN = "Unknown"
        V_CORE = "VCore"


    class azure.mgmt.migratesqlassessments.models.AzureSqlServiceTier(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTOMATIC = "Automatic"
        BUSINESS_CRITICAL = "BusinessCritical"
        GENERAL_PURPOSE = "GeneralPurpose"
        HYPER_SCALE = "HyperScale"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratesqlassessments.models.AzureSqlServiceTierV3(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        SQL_SERVICE_AUTOMATIC = "SqlService_Automatic"
        SQL_SERVICE_BUSINESS_CRITICAL = "SqlService_BusinessCritical"
        SQL_SERVICE_GENERAL_PURPOSE = "SqlService_GeneralPurpose"
        SQL_SERVICE_HYPER_SCALE = "SqlService_HyperScale"
        SQL_SERVICE_UNKNOWN = "SqlService_Unknown"


    class azure.mgmt.migratesqlassessments.models.AzureTarget(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migratesqlassessments.models.AzureVmFamily(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AV2_SERIES = "Av2_series"
        BASIC_A0_A4 = "Basic_A0_A4"
        DADSV5_SERIES = "Dadsv5_series"
        DASV4_SERIES = "Dasv4_series"
        DASV5_SERIES = "Dasv5_series"
        DAV4_SERIES = "Dav4_series"
        DC_SERIES = "DC_Series"
        DDSV4_SERIES = "Ddsv4_series"
        DDSV5_SERIES = "Ddsv5_series"
        DDV4_SERIES = "Ddv4_series"
        DDV5_SERIES = "Ddv5_series"
        DSV3_SERIES = "Dsv3_series"
        DSV4_SERIES = "Dsv4_series"
        DSV5_SERIES = "Dsv5_series"
        DS_SERIES = "DS_series"
        DV2_SERIES = "Dv2_series"
        DV3_SERIES = "Dv3_series"
        DV4_SERIES = "Dv4_series"
        DV5_SERIES = "Dv5_series"
        D_SERIES = "D_series"
        D_SV2_SERIES = "DSv2_series"
        EADSV5_SERIES = "Eadsv5_series"
        EASV4_SERIES = "Easv4_series"
        EASV5_SERIES = "Easv5_series"
        EAV4_SERIES = "Eav4_series"
        EBDSV5_SERIES = "Ebdsv5_series"
        EBSV5_SERIES = "Ebsv5_series"
        EDSV4_SERIES = "Edsv4_series"
        EDSV5_SERIES = "Edsv5_series"
        EDV4_SERIES = "Edv4_series"
        EDV5_SERIES = "Edv5_series"
        ESV3_SERIES = "Esv3_series"
        ESV4_SERIES = "Esv4_series"
        ESV5_SERIES = "Esv5_series"
        EV3_SERIES = "Ev3_series"
        EV4_SERIES = "Ev4_series"
        EV5_SERIES = "Ev5_series"
        FSV2_SERIES = "Fsv2_series"
        FS_SERIES = "Fs_series"
        F_SERIES = "F_series"
        GS_SERIES = "GS_series"
        G_SERIES = "G_series"
        H_SERIES = "H_series"
        LSV2_SERIES = "Lsv2_series"
        LS_SERIES = "Ls_series"
        MDSV2_SERIES = "Mdsv2_series"
        MSV2_SERIES = "Msv2_series"
        MV2_SERIES = "Mv2_series"
        M_SERIES = "M_series"
        STANDARD_A0_A7 = "Standard_A0_A7"
        STANDARD_A8_A11 = "Standard_A8_A11"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratesqlassessments.models.BillingSettings(_Model):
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


    class azure.mgmt.migratesqlassessments.models.CloudSuitabilityCommon(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CONDITIONALLY_SUITABLE = "ConditionallySuitable"
        NOT_SUITABLE = "NotSuitable"
        READINESS_UNKNOWN = "ReadinessUnknown"
        SUITABLE = "Suitable"
        SUITABLE_WITH_WARNINGS = "SuitableWithWarnings"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratesqlassessments.models.CompatibilityLevel(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COMPAT_LEVEL100 = "CompatLevel100"
        COMPAT_LEVEL110 = "CompatLevel110"
        COMPAT_LEVEL120 = "CompatLevel120"
        COMPAT_LEVEL130 = "CompatLevel130"
        COMPAT_LEVEL140 = "CompatLevel140"
        COMPAT_LEVEL150 = "CompatLevel150"
        COMPAT_LEVEL80 = "CompatLevel80"
        COMPAT_LEVEL90 = "CompatLevel90"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratesqlassessments.models.ComputeTier(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTOMATIC = "Automatic"
        PROVISIONED = "Provisioned"
        SERVERLESS = "Serverless"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratesqlassessments.models.Configuration(_Model):
        azure_target: Optional[Union[str, AzureTarget]]
        sizing_criterion: Optional[Union[str, AssessmentSizingCriterion]]


    class azure.mgmt.migratesqlassessments.models.CostDetailsCommon(_Model):
        cost_detail: Optional[list[NameValuePairCostType]]
        saving_options: Optional[Union[str, SavingsOptions]]


    class azure.mgmt.migratesqlassessments.models.CostType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migratesqlassessments.models.CreatedByType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        APPLICATION = "Application"
        KEY = "Key"
        MANAGED_IDENTITY = "ManagedIdentity"
        USER = "User"


    class azure.mgmt.migratesqlassessments.models.DownloadUrl(_Model):
        assessment_report_url: str
        expiration_time: datetime


    class azure.mgmt.migratesqlassessments.models.EntityUptime(_Model):
        days_per_month: Optional[int]
        hours_per_day: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                days_per_month: Optional[int] = ..., 
                hours_per_day: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.EnvironmentType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DEV_TEST = "DevTest"
        PRODUCTION = "Production"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratesqlassessments.models.ErrorAdditionalInfo(_Model):
        info: Optional[Any]
        type: Optional[str]


    class azure.mgmt.migratesqlassessments.models.ErrorDetail(_Model):
        additional_info: Optional[list[ErrorAdditionalInfo]]
        code: Optional[str]
        details: Optional[list[ErrorDetail]]
        message: Optional[str]
        target: Optional[str]


    class azure.mgmt.migratesqlassessments.models.ErrorResponse(_Model):
        error: Optional[ErrorDetail]

        @overload
        def __init__(
                self, 
                *, 
                error: Optional[ErrorDetail] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.GuestOperatingSystemArchitecture(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        UNKNOWN = "Unknown"
        X64 = "X64"
        X86 = "X86"


    class azure.mgmt.migratesqlassessments.models.HardwareGeneration(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUTOMATIC = "Automatic"
        DC_SERIES = "DC_series"
        FSV2_SERIES = "Fsv2_series"
        GEN5 = "Gen5"
        M_SERIES = "M_series"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratesqlassessments.models.ImpactedAssessmentObject(_Model):
        object_name: Optional[str]
        object_type: Optional[str]


    class azure.mgmt.migratesqlassessments.models.LicensingProgram(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EA = "EA"
        MCA = "MCA"
        RETAIL = "Retail"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratesqlassessments.models.LinkageKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DATABASE = "Database"
        INSTANCE = "Instance"
        MACHINE = "Machine"
        SERVER = "Server"
        UNKNOWN = "Unknown"
        WEB_APPLICATION = "WebApplication"
        WEB_SERVER = "WebServer"


    class azure.mgmt.migratesqlassessments.models.LinkageType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PARENT = "Parent"
        SOURCE = "Source"


    class azure.mgmt.migratesqlassessments.models.Linkages(_Model):
        arm_id: Optional[str]
        kind: Optional[Union[str, LinkageKind]]
        linkage_type: Optional[Union[str, LinkageType]]
        workload_name: Optional[str]


    class azure.mgmt.migratesqlassessments.models.MachineBootType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BIOS = "BIOS"
        EFI = "EFI"
        NOT_SPECIFIED = "NotSpecified"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratesqlassessments.models.ManagementDetails(_Model):
        name: Optional[Union[str, AzureManagementOfferingType]]
        readiness_summary: Optional[list[NameValuePairCloudSuitabilityCommon]]


    class azure.mgmt.migratesqlassessments.models.MigrateWorkloadType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DATABASE = "Database"
        HOST = "Host"
        INSTANCE = "Instance"
        MACHINE = "Machine"
        MANAGEMENT_SERVER = "ManagementServer"
        SERVER = "Server"
        UNKNOWN = "Unknown"
        WEB_APPLICATION = "WebApplication"
        WEB_SERVER = "WebServer"


    class azure.mgmt.migratesqlassessments.models.MigrationDetails(_Model):
        migration_type: Optional[Union[str, MigrationType]]
        readiness_summary: Optional[list[NameValuePairCloudSuitabilityCommon]]


    class azure.mgmt.migratesqlassessments.models.MigrationGuidelineContext(_Model):
        context_key: Optional[str]
        context_value: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                context_key: Optional[str] = ..., 
                context_value: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.MigrationIssues(_Model):
        issue_category: Optional[Union[str, MigrationIssuesCategory]]
        issue_code: Optional[str]
        issue_description: Optional[str]
        more_information: Optional[list[MoreInformation]]
        possible_cause: Optional[str]
        recommended_actions: Optional[list[str]]


    class azure.mgmt.migratesqlassessments.models.MigrationIssuesCategory(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INTERNAL = "Internal"
        ISSUE = "Issue"
        WARNING = "Warning"


    class azure.mgmt.migratesqlassessments.models.MigrationPlatform(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IAA_S = "IaaS"
        PAA_S = "PaaS"
        SAA_S = "SaaS"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratesqlassessments.models.MigrationSuitability(_Model):
        readiness: Optional[Union[str, CloudSuitabilityCommon]]


    class azure.mgmt.migratesqlassessments.models.MigrationType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        REARCHITECT = "Rearchitect"
        REHOST = "Rehost"
        REPLATFORM = "Replatform"
        RETAIN = "Retain"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratesqlassessments.models.MoreInformation(_Model):
        title: str
        url: str


    class azure.mgmt.migratesqlassessments.models.MultiSubnetIntent(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DISASTER_RECOVERY = "DisasterRecovery"
        HIGH_AVAILABILITY = "HighAvailability"
        NONE = "None"


    class azure.mgmt.migratesqlassessments.models.NameValuePair(_Model):
        name: Optional[str]
        value: Optional[str]


    class azure.mgmt.migratesqlassessments.models.NameValuePairCloudSuitabilityCommon(_Model):
        name: Optional[Union[str, CloudSuitabilityCommon]]
        value: Optional[int]


    class azure.mgmt.migratesqlassessments.models.NameValuePairCostType(_Model):
        name: Optional[Union[str, CostType]]
        value: Optional[float]


    class azure.mgmt.migratesqlassessments.models.NameValuePairSavingsType(_Model):
        name: Optional[Union[str, SavingsType]]
        value: Optional[float]


    class azure.mgmt.migratesqlassessments.models.OsLicense(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        NO = "No"
        UNKNOWN = "Unknown"
        YES = "Yes"


    class azure.mgmt.migratesqlassessments.models.Percentile(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PERCENTILE50 = "Percentile50"
        PERCENTILE90 = "Percentile90"
        PERCENTILE95 = "Percentile95"
        PERCENTILE99 = "Percentile99"
        PERCENTILE_UNKNOWN = "PercentileUnknown"


    class azure.mgmt.migratesqlassessments.models.PerformanceData(_Model):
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


    class azure.mgmt.migratesqlassessments.models.PremiumDiskSupport(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PREMIUM_DISK_NOT_SUPPORTED = "PremiumDiskNotSupported"
        PREMIUM_DISK_SUPPORTED = "PremiumDiskSupported"


    class azure.mgmt.migratesqlassessments.models.ProductSupportStatus(_Model):
        current_esu_year: Optional[str]
        current_version: Optional[str]
        esu_status: Optional[str]
        eta: Optional[int]
        extended_security_update_year1_end_date: Optional[datetime]
        extended_security_update_year2_end_date: Optional[datetime]
        extended_security_update_year3_end_date: Optional[datetime]
        extended_support_end_date: Optional[datetime]
        mainstream_end_date: Optional[datetime]
        service_pack_status: Optional[str]
        support_status: Optional[str]


    class azure.mgmt.migratesqlassessments.models.ProvisioningState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACCEPTED = "Accepted"
        CANCELED = "Canceled"
        DELETING = "Deleting"
        FAILED = "Failed"
        PROVISIONING = "Provisioning"
        SUCCEEDED = "Succeeded"
        UPDATING = "Updating"


    class azure.mgmt.migratesqlassessments.models.ProxyResource(Resource):
        id: str
        name: str
        system_data: SystemData
        type: str


    class azure.mgmt.migratesqlassessments.models.RecommendedFor(_Model):
        strategies: Optional[list[Union[str, StrategyType]]]


    class azure.mgmt.migratesqlassessments.models.Resource(_Model):
        id: Optional[str]
        name: Optional[str]
        system_data: Optional[SystemData]
        type: Optional[str]


    class azure.mgmt.migratesqlassessments.models.SavingsDetailsCommon(_Model):
        saving_options: Optional[Union[str, SavingsOptions]]
        savings_detail: Optional[list[NameValuePairSavingsType]]


    class azure.mgmt.migratesqlassessments.models.SavingsOptions(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CUSTOM_AZURE_OFFER_CODE = "CustomAzureOfferCode"
        NONE = "None"
        RI1_YEAR = "RI1Year"
        RI3_YEAR = "RI3Year"
        SAVINGS_PLAN1_YEAR = "SavingsPlan1Year"
        SAVINGS_PLAN3_YEAR = "SavingsPlan3Year"


    class azure.mgmt.migratesqlassessments.models.SavingsSettings(_Model):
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


    class azure.mgmt.migratesqlassessments.models.SavingsType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MONTHLY_AHUB_SQL_COST_SAVINGS = "MonthlyAhubSqlCostSavings"
        MONTHLY_AZURE_HYBRID_COST_SAVINGS = "MonthlyAzureHybridCostSavings"
        MONTHLY_LINUX_AZURE_HYBRID_COST_SAVINGS = "MonthlyLinuxAzureHybridCostSavings"
        MONTHLY_VCF_BYOL_COST_DIFFERENCE = "MonthlyVcfByolCostDifference"


    class azure.mgmt.migratesqlassessments.models.Scope(_Model):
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


    class azure.mgmt.migratesqlassessments.models.ScopeType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_RESOURCE_GRAPH_QUERY = "AzureResourceGraphQuery"
        SERVER_GROUP_ID = "ServerGroupId"


    class azure.mgmt.migratesqlassessments.models.SecuritySuitability(_Model):
        readiness: Optional[Union[str, CloudSuitabilityCommon]]


    class azure.mgmt.migratesqlassessments.models.SkuDetails(_Model):
        capabilities: Optional[list[NameValuePair]]
        sku_name: Optional[str]
        sku_type: Optional[Union[str, SkuType]]
        total_cost: Optional[list[CostDetailsCommon]]
        total_savings: Optional[list[SavingsDetailsCommon]]


    class azure.mgmt.migratesqlassessments.models.SkuKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DETAILS = "Details"
        ENDPOINT = "Endpoint"


    class azure.mgmt.migratesqlassessments.models.SkuReplicationMode(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACTIVE_GEO_REPLICATION = "ActiveGeoReplication"
        FAILOVER_GROUP_INSTANCE = "FailoverGroupInstance"
        NOT_APPLICABLE = "NotApplicable"


    class azure.mgmt.migratesqlassessments.models.SkuType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        APP_SERVICE_PLAN = "AppServicePlan"
        AZURE_SPRING_APPS = "AzureSpringApps"
        COMPUTE = "Compute"
        NETWORK = "Network"
        STORAGE = "Storage"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratesqlassessments.models.SkusMigrationSuitability(_Model):
        details: Optional[SkuDetails]
        display_name: Optional[str]
        id: Optional[str]
        kind: Optional[Union[str, SkuKind]]
        resource_uri: Optional[str]
        sources: Optional[list[SourceRecommendationMigrationSuitability]]
        type: Optional[Union[str, SkuType]]


    class azure.mgmt.migratesqlassessments.models.SourceDetails(_Model):
        count: Optional[int]
        platform: Optional[Union[str, MigrationPlatform]]
        source_name: Optional[Union[str, AssessmentSource]]
        source_type: Optional[Union[str, MigrateWorkloadType]]


    class azure.mgmt.migratesqlassessments.models.SourceRecommendationMigrationSuitability(_Model):
        migration_suitability: Optional[MigrationSuitability]
        name: Optional[str]


    class azure.mgmt.migratesqlassessments.models.SqlAssessmentMigrationIssue(_Model):
        impacted_objects: Optional[list[ImpactedAssessmentObject]]
        issue_category: Optional[Union[str, MigrationIssuesCategory]]
        issue_code: Optional[str]
        issue_description: Optional[str]
        more_information: Optional[list[MoreInformation]]
        possible_cause: Optional[str]
        recommended_actions: Optional[list[str]]


    class azure.mgmt.migratesqlassessments.models.SqlAssessmentOptionsOutboundEdgeGroup(_Model):
        azure_offer_code: list[Union[str, AzureOffer]]
        azure_offer_code_for_vm: list[Union[str, AzureOffer]]
        azure_vm_families: list[Union[str, AzureVmFamily]]
        azure_vm_family_categories: list[Union[str, VmFamilyCategoryItem]]
        compute_tiers: list[Union[str, ComputeTier]]
        currencies: list[Union[str, AzureCurrency]]
        hardware_generations: list[Union[str, HardwareGeneration]]
        licensing_program: list[Union[str, LicensingProgram]]
        premium_disk_support: list[Union[str, PremiumDiskSupport]]
        savings_options: list[Union[str, SavingsOptions]]
        service_tiers: list[Union[str, AzureSqlServiceTier]]
        target_locations: list[Union[str, AzureLocation]]
        target_types: list[Union[str, TargetType]]

        @overload
        def __init__(
                self, 
                *, 
                azure_offer_code: list[Union[str, AzureOffer]], 
                azure_offer_code_for_vm: list[Union[str, AzureOffer]], 
                azure_vm_families: list[Union[str, AzureVmFamily]], 
                azure_vm_family_categories: list[Union[str, VmFamilyCategoryItem]], 
                compute_tiers: list[Union[str, ComputeTier]], 
                currencies: list[Union[str, AzureCurrency]], 
                hardware_generations: list[Union[str, HardwareGeneration]], 
                licensing_program: list[Union[str, LicensingProgram]], 
                premium_disk_support: list[Union[str, PremiumDiskSupport]], 
                savings_options: list[Union[str, SavingsOptions]], 
                service_tiers: list[Union[str, AzureSqlServiceTier]], 
                target_locations: list[Union[str, AzureLocation]], 
                target_types: list[Union[str, TargetType]]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.SqlAssessmentSettings(_Model):
        async_commit_mode_intent: Optional[Union[str, AsyncCommitModeIntent]]
        azure_location: Optional[str]
        azure_security_offering_type: Optional[Union[str, AzureSecurityOfferingType]]
        azure_sql_database_settings: Optional[SqlDbSettingsV3]
        azure_sql_managed_instance_settings: Optional[SqlMiSettingsV3]
        azure_sql_vm_settings: Optional[SqlVmSettings]
        billing_settings: Optional[BillingSettings]
        currency: Optional[Union[str, AzureCurrency]]
        disaster_recovery_location: Optional[Union[str, AzureLocation]]
        discount_percentage: Optional[float]
        enable_hadr_assessment: Optional[bool]
        entity_uptime: Optional[EntityUptime]
        environment_type: Optional[Union[str, EnvironmentType]]
        is_internet_access_available: Optional[bool]
        multi_subnet_intent: Optional[Union[str, MultiSubnetIntent]]
        os_license: Optional[Union[str, OsLicense]]
        performance_data: Optional[PerformanceData]
        preferred_targets: Optional[list[Union[str, AzureTarget]]]
        savings_settings: Optional[SavingsSettings]
        scaling_factor: Optional[float]
        sizing_criterion: Optional[Union[str, AssessmentSizingCriterion]]
        sql_server_license: Optional[Union[str, SqlServerLicense]]

        @overload
        def __init__(
                self, 
                *, 
                async_commit_mode_intent: Optional[Union[str, AsyncCommitModeIntent]] = ..., 
                azure_location: Optional[str] = ..., 
                azure_security_offering_type: Optional[Union[str, AzureSecurityOfferingType]] = ..., 
                azure_sql_database_settings: Optional[SqlDbSettingsV3] = ..., 
                azure_sql_managed_instance_settings: Optional[SqlMiSettingsV3] = ..., 
                azure_sql_vm_settings: Optional[SqlVmSettings] = ..., 
                billing_settings: Optional[BillingSettings] = ..., 
                currency: Optional[Union[str, AzureCurrency]] = ..., 
                disaster_recovery_location: Optional[Union[str, AzureLocation]] = ..., 
                discount_percentage: Optional[float] = ..., 
                enable_hadr_assessment: Optional[bool] = ..., 
                entity_uptime: Optional[EntityUptime] = ..., 
                environment_type: Optional[Union[str, EnvironmentType]] = ..., 
                is_internet_access_available: Optional[bool] = ..., 
                multi_subnet_intent: Optional[Union[str, MultiSubnetIntent]] = ..., 
                os_license: Optional[Union[str, OsLicense]] = ..., 
                performance_data: Optional[PerformanceData] = ..., 
                preferred_targets: Optional[list[Union[str, AzureTarget]]] = ..., 
                savings_settings: Optional[SavingsSettings] = ..., 
                scaling_factor: Optional[float] = ..., 
                sizing_criterion: Optional[Union[str, AssessmentSizingCriterion]] = ..., 
                sql_server_license: Optional[Union[str, SqlServerLicense]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.SqlAssessmentV3(ProxyResource):
        id: str
        name: str
        properties: Optional[SqlAssessmentV3Properties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[SqlAssessmentV3Properties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.SqlAssessmentV3Properties(_Model):
        details: Optional[AssessmentDetails]
        fallback_machine_assessment_arm_id: Optional[str]
        provisioning_state: Optional[Union[str, ProvisioningState]]
        scope: Optional[Scope]
        settings: Optional[SqlAssessmentSettings]

        @overload
        def __init__(
                self, 
                *, 
                details: Optional[AssessmentDetails] = ..., 
                fallback_machine_assessment_arm_id: Optional[str] = ..., 
                scope: Optional[Scope] = ..., 
                settings: Optional[SqlAssessmentSettings] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.SqlAssessmentV3Summary(ProxyResource):
        id: str
        name: str
        properties: Optional[SummaryProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[SummaryProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.SqlAvailabilityGroupDataOverview(_Model):
        availability_group_id: Optional[str]
        availability_group_name: Optional[str]
        sql_availability_group_entity_id: Optional[str]
        sql_availability_group_sds_arm_id: Optional[str]
        sql_availability_replica_id: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                availability_group_id: Optional[str] = ..., 
                availability_group_name: Optional[str] = ..., 
                sql_availability_group_entity_id: Optional[str] = ..., 
                sql_availability_group_sds_arm_id: Optional[str] = ..., 
                sql_availability_replica_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.SqlAvailabilityReplicaSummary(_Model):
        number_of_asynchronous_non_read_replicas: Optional[int]
        number_of_asynchronous_read_replicas: Optional[int]
        number_of_primary_replicas: Optional[int]
        number_of_synchronous_non_read_replicas: Optional[int]
        number_of_synchronous_read_replicas: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                number_of_asynchronous_non_read_replicas: Optional[int] = ..., 
                number_of_asynchronous_read_replicas: Optional[int] = ..., 
                number_of_primary_replicas: Optional[int] = ..., 
                number_of_synchronous_non_read_replicas: Optional[int] = ..., 
                number_of_synchronous_read_replicas: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.SqlDbExtendedDetails(_Model):
        buffer_cache_size_in_mb: Optional[float]
        compatibility_level: Optional[Union[str, CompatibilityLevel]]
        database_size_in_mb: Optional[float]
        is_clustered: Optional[bool]
        is_database_highly_available: Optional[bool]
        is_high_availability_enabled: Optional[bool]
        linked_availability_group_overview: Optional[SqlAvailabilityGroupDataOverview]
        megabytes_per_second_of_read: Optional[float]
        megabytes_per_second_of_write: Optional[float]
        number_of_read_operations_per_second: Optional[float]
        number_of_write_operations_per_second: Optional[float]
        percentage_cores_utilization: Optional[float]
        product_support_status: Optional[ProductSupportStatus]
        sql_edition: str
        sql_version: str

        @overload
        def __init__(
                self, 
                *, 
                is_clustered: Optional[bool] = ..., 
                is_high_availability_enabled: Optional[bool] = ..., 
                sql_edition: str, 
                sql_version: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.SqlDbSettingsV3(_Model):
        azure_sql_compute_tier: Optional[Union[str, ComputeTier]]
        azure_sql_data_base_type: Optional[Union[str, AzureSqlDataBaseType]]
        azure_sql_purchase_model: Optional[Union[str, AzureSqlPurchaseModel]]
        azure_sql_service_tier: Optional[Union[str, AzureSqlServiceTierV3]]

        @overload
        def __init__(
                self, 
                *, 
                azure_sql_compute_tier: Optional[Union[str, ComputeTier]] = ..., 
                azure_sql_data_base_type: Optional[Union[str, AzureSqlDataBaseType]] = ..., 
                azure_sql_purchase_model: Optional[Union[str, AzureSqlPurchaseModel]] = ..., 
                azure_sql_service_tier: Optional[Union[str, AzureSqlServiceTierV3]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.SqlEntityRecommendations(_Model):
        confidence_score: Optional[float]
        configuration: Optional[Configuration]
        fallback_machine_assessment_arm_id: Optional[str]
        migration_guidelines: Optional[list[SqlMigrationGuideline]]
        migration_issues: Optional[list[SqlAssessmentMigrationIssue]]
        migration_platform: Optional[Union[str, MigrationPlatform]]
        migration_suitability: Optional[MigrationSuitability]
        migration_target_platform: Optional[Union[str, TargetType]]
        recommendation_reasonings: Optional[list[SqlRecommendationReasoning]]
        recommended_for: Optional[RecommendedFor]
        security_suitability: Optional[SecuritySuitability]
        should_provision_replicas: Optional[bool]
        sku_replication_mode: Optional[Union[str, SkuReplicationMode]]
        skus: Optional[list[SkusMigrationSuitability]]
        total_cost: Optional[list[CostDetailsCommon]]
        total_savings: Optional[list[SavingsDetailsCommon]]

        @overload
        def __init__(
                self, 
                *, 
                fallback_machine_assessment_arm_id: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.SqlFCIMetadata(_Model):
        fci_shared_disk_count: Optional[int]
        is_multi_subnet: Optional[bool]
        state: Optional[Union[str, SqlFCIMetadataState]]

        @overload
        def __init__(
                self, 
                *, 
                fci_shared_disk_count: Optional[int] = ..., 
                is_multi_subnet: Optional[bool] = ..., 
                state: Optional[Union[str, SqlFCIMetadataState]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.SqlFCIMetadataState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FAILED = "Failed"
        INHERITED = "Inherited"
        INITIALIZING = "Initializing"
        OFFLINE = "Offline"
        OFFLINE_PENDING = "OfflinePending"
        ONLINE = "Online"
        ONLINE_PENDING = "OnlinePending"
        PENDING = "Pending"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratesqlassessments.models.SqlGraphAssessmentOptions(ProxyResource):
        id: str
        name: str
        properties: Optional[SqlGraphAssessmentOptionsProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[SqlGraphAssessmentOptionsProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.SqlGraphAssessmentOptionsProperties(_Model):
        edges: dict[str, SqlAssessmentOptionsOutboundEdgeGroup]

        @overload
        def __init__(
                self, 
                *, 
                edges: dict[str, SqlAssessmentOptionsOutboundEdgeGroup]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.SqlInstanceExtendedDetails(_Model):
        availability_replica_summary: Optional[SqlAvailabilityReplicaSummary]
        database_summary: Optional[AssessedSqlInstanceDatabaseSummary]
        fci_metadata: Optional[SqlFCIMetadata]
        has_scan_occurred: Optional[bool]
        is_clustered: Optional[bool]
        is_high_availability_enabled: Optional[bool]
        logical_disks: Optional[list[AssessedSqlInstanceDiskDetails]]
        memory_in_use_in_mb: Optional[float]
        number_of_cores_allocated: Optional[int]
        percentage_cores_utilization: Optional[float]
        product_support_status: Optional[ProductSupportStatus]
        recommended_target_reasonings: Optional[list[SqlRecommendationReasoning]]
        sql_edition: Optional[str]
        sql_version: Optional[str]
        storage_type_based_details: Optional[list[AssessedSqlInstanceStorageDetails]]


    class azure.mgmt.migratesqlassessments.models.SqlMachineExtendedDetails(_Model):
        bios_guid: Optional[str]
        boot_type: Optional[Union[str, MachineBootType]]
        description: Optional[str]
        disks: Optional[list[AssessedSqlDiskDataV3]]
        display_name: Optional[str]
        fqdn: Optional[str]
        megabytes_of_memory: Optional[float]
        network_adapters: Optional[list[AssessedSqlNetworkAdaptersV3]]
        number_of_cores: Optional[int]
        operating_system_architecture: Optional[Union[str, GuestOperatingSystemArchitecture]]
        operating_system_name: Optional[str]
        operating_system_type: Optional[str]
        operating_system_version: Optional[str]
        percentage_cores_utilization: Optional[float]
        percentage_memory_utilization: Optional[float]
        product_support_status: Optional[ProductSupportStatus]


    class azure.mgmt.migratesqlassessments.models.SqlMachineRecommendations(_Model):
        confidence_score: Optional[float]
        configuration: Optional[Configuration]
        migration_guidelines: Optional[list[SqlMigrationGuideline]]
        migration_issues: Optional[list[MigrationIssues]]
        migration_platform: Optional[Union[str, MigrationPlatform]]
        migration_suitability: Optional[MigrationSuitability]
        recommended_for: Optional[RecommendedFor]
        security_suitability: Optional[SecuritySuitability]
        skus: Optional[list[SkusMigrationSuitability]]
        total_cost: Optional[list[CostDetailsCommon]]
        total_savings: Optional[list[SavingsDetailsCommon]]


    class azure.mgmt.migratesqlassessments.models.SqlMiSettingsV3(_Model):
        azure_sql_instance_type: Optional[Union[str, AzureSqlInstanceType]]
        azure_sql_service_tier: Optional[Union[str, AzureSqlServiceTierV3]]

        @overload
        def __init__(
                self, 
                *, 
                azure_sql_instance_type: Optional[Union[str, AzureSqlInstanceType]] = ..., 
                azure_sql_service_tier: Optional[Union[str, AzureSqlServiceTierV3]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.SqlMigrationGuideline(_Model):
        guideline_id: Optional[str]
        migration_guideline_category: Optional[Union[str, SqlMigrationGuidelineCategory]]
        migration_guideline_context: Optional[list[MigrationGuidelineContext]]

        @overload
        def __init__(
                self, 
                *, 
                guideline_id: Optional[str] = ..., 
                migration_guideline_category: Optional[Union[str, SqlMigrationGuidelineCategory]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.SqlMigrationGuidelineCategory(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AVAILABILITY_GROUP_GUIDELINE = "AvailabilityGroupGuideline"
        FAILOVER_CLUTER_INSTANCE_GUIDE_LINE = "FailoverCluterInstanceGuideLine"
        GENERAL = "General"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratesqlassessments.models.SqlRecommendationReasoning(_Model):
        context_parameters: Optional[list[SqlRecommendationReasoningContext]]
        reasoning_category: Optional[str]
        reasoning_id: Optional[str]
        reasoning_string: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                reasoning_category: Optional[str] = ..., 
                reasoning_id: Optional[str] = ..., 
                reasoning_string: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.SqlRecommendationReasoningContext(_Model):
        context_key: Optional[str]
        context_value: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                context_key: Optional[str] = ..., 
                context_value: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.SqlServerLicense(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        NO = "No"
        UNKNOWN = "Unknown"
        YES = "Yes"


    class azure.mgmt.migratesqlassessments.models.SqlVmSettings(_Model):
        instance_series: Optional[list[Union[str, AzureVmFamily]]]

        @overload
        def __init__(
                self, 
                *, 
                instance_series: Optional[list[Union[str, AzureVmFamily]]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratesqlassessments.models.StrategyType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COST_OPTIMIZED = "CostOptimized"
        EFFORT_OPTIMIZED = "EffortOptimized"
        PAA_S_PREFERRED = "PaaSPreferred"


    class azure.mgmt.migratesqlassessments.models.SummaryProperties(_Model):
        cost_components: Optional[list[CostDetailsCommon]]
        savings_components: Optional[list[SavingsDetailsCommon]]
        sources: Optional[list[SourceDetails]]
        summary_name: Optional[str]
        summary_type: Optional[Union[str, SummaryType]]
        target_source_mapping: Optional[list[TargetSourcePair]]
        targets: Optional[list[TargetDetails]]


    class azure.mgmt.migratesqlassessments.models.SummaryType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        STRATEGY = "Strategy"
        TARGET = "Target"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratesqlassessments.models.SystemData(_Model):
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


    class azure.mgmt.migratesqlassessments.models.TargetDetails(_Model):
        count: Optional[int]
        platform: Optional[Union[str, MigrationPlatform]]
        target_name: Optional[Union[str, AzureTarget]]
        target_type: Optional[Union[str, MigrateWorkloadType]]


    class azure.mgmt.migratesqlassessments.models.TargetSourcePair(_Model):
        confidence_score: Optional[float]
        cost_details: Optional[list[CostDetailsCommon]]
        management_details: Optional[list[ManagementDetails]]
        migration_details: Optional[MigrationDetails]
        savings_details: Optional[list[SavingsDetailsCommon]]
        source_count: Optional[int]
        source_ref: Optional[Union[str, AssessmentSource]]
        target_count: Optional[int]
        target_ref: Optional[Union[str, AzureTarget]]


    class azure.mgmt.migratesqlassessments.models.TargetType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_SQL_DATABASE = "AzureSqlDatabase"
        AZURE_SQL_MANAGED_INSTANCE = "AzureSqlManagedInstance"
        AZURE_SQL_VIRTUAL_MACHINE = "AzureSqlVirtualMachine"
        AZURE_VIRTUAL_MACHINE = "AzureVirtualMachine"
        RECOMMENDED = "Recommended"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratesqlassessments.models.TimeRange(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CUSTOM = "Custom"
        DAY = "Day"
        MONTH = "Month"
        WEEK = "Week"


    class azure.mgmt.migratesqlassessments.models.VmFamilyCategoryItem(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COMPUTE_OPTIMIZED = "ComputeOptimized"
        CONFIDENTIAL = "Confidential"
        GENERAL_PURPOSE = "GeneralPurpose"
        GPU_OPTIMIZED = "GpuOptimized"
        HIGH_PERFORMANCE_COMPUTE = "HighPerformanceCompute"
        MEMORY_OPTIMIZED = "MemoryOptimized"
        STORAGE_OPTIMIZED = "StorageOptimized"
        SUPPORTS_PREMIUM_STORAGE = "SupportsPremiumStorage"
        SUPPORTS_ULTRA_DISK_STORAGE = "SupportsUltraDiskStorage"
        UNKNOWN = "Unknown"


namespace azure.mgmt.migratesqlassessments.operations

    class azure.mgmt.migratesqlassessments.operations.AssessedSqlDatabaseV3OperationsOperations:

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
                assessed_sql_database_name: str, 
                **kwargs: Any
            ) -> AssessedSqlDatabaseV3: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                *, 
                continuation_token_parameter: Optional[str] = ..., 
                filter: Optional[str] = ..., 
                page_size: Optional[int] = ..., 
                total_record_count: Optional[int] = ..., 
                **kwargs: Any
            ) -> ItemPaged[AssessedSqlDatabaseV3]: ...


    class azure.mgmt.migratesqlassessments.operations.AssessedSqlInstanceV3OperationsOperations:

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
                assessed_sql_instance_name: str, 
                **kwargs: Any
            ) -> AssessedSqlInstanceV3: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                *, 
                continuation_token_parameter: Optional[str] = ..., 
                filter: Optional[str] = ..., 
                page_size: Optional[int] = ..., 
                total_record_count: Optional[int] = ..., 
                **kwargs: Any
            ) -> ItemPaged[AssessedSqlInstanceV3]: ...


    class azure.mgmt.migratesqlassessments.operations.AssessedSqlMachinesV3OperationsOperations:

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
                assessed_sql_machine_name: str, 
                **kwargs: Any
            ) -> AssessedSqlMachineV3: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                *, 
                continuation_token_parameter: Optional[str] = ..., 
                filter: Optional[str] = ..., 
                page_size: Optional[int] = ..., 
                total_record_count: Optional[int] = ..., 
                **kwargs: Any
            ) -> ItemPaged[AssessedSqlMachineV3]: ...


    class azure.mgmt.migratesqlassessments.operations.SqlAssessmentV3OperationsOperations:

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
                resource: SqlAssessmentV3, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[SqlAssessmentV3]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                resource: SqlAssessmentV3, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[SqlAssessmentV3]: ...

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
            ) -> LROPoller[SqlAssessmentV3]: ...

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
            ) -> SqlAssessmentV3: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> ItemPaged[SqlAssessmentV3]: ...


    class azure.mgmt.migratesqlassessments.operations.SqlAssessmentV3SummaryOperationsOperations:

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
            ) -> SqlAssessmentV3Summary: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> ItemPaged[SqlAssessmentV3Summary]: ...


    class azure.mgmt.migratesqlassessments.operations.SqlGraphAssessmentOptionsOperationsOperations:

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
            ) -> SqlGraphAssessmentOptions: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> ItemPaged[SqlGraphAssessmentOptions]: ...


namespace azure.mgmt.migratesqlassessments.types

    class azure.mgmt.migratesqlassessments.types.AssessmentDetails(TypedDict, total=False):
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


    class azure.mgmt.migratesqlassessments.types.BillingSettings(TypedDict, total=False):
        key "licensingProgram": Union[str, LicensingProgram]
        key "subscriptionId": str
        licensingProgram: Union[str, LicensingProgram]
        subscriptionId: str


    class azure.mgmt.migratesqlassessments.types.EntityUptime(TypedDict, total=False):
        key "daysPerMonth": int
        key "hoursPerDay": int
        daysPerMonth: int
        hoursPerDay: int


    class azure.mgmt.migratesqlassessments.types.PerformanceData(TypedDict, total=False):
        key "percentile": Union[str, Percentile]
        key "perfDataEndTime": str
        key "perfDataStartTime": str
        key "timeRange": Union[str, TimeRange]
        percentile: Union[str, Percentile]
        perfDataEndTime: str
        perfDataStartTime: str
        timeRange: Union[str, TimeRange]


    class azure.mgmt.migratesqlassessments.types.ProxyResource(Resource, total=False):
        key "id": str
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        systemData: SystemData
        type: str


    class azure.mgmt.migratesqlassessments.types.Resource(TypedDict, total=False):
        key "id": str
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        systemData: SystemData
        type: str


    class azure.mgmt.migratesqlassessments.types.SavingsSettings(TypedDict, total=False):
        key "azureOfferCode": Union[str, AzureOffer]
        key "savingsOptions": Union[str, SavingsOptions]
        azureOfferCode: Union[str, AzureOffer]
        savingsOptions: Union[str, SavingsOptions]


    class azure.mgmt.migratesqlassessments.types.Scope(TypedDict, total=False):
        key "azureResourceGraphQuery": str
        key "scopeType": Union[str, ScopeType]
        key "serverGroupId": str
        azureResourceGraphQuery: str
        scopeType: Union[str, ScopeType]
        serverGroupId: str


    class azure.mgmt.migratesqlassessments.types.SqlAssessmentSettings(TypedDict, total=False):
        key "asyncCommitModeIntent": Union[str, AsyncCommitModeIntent]
        key "azureLocation": str
        key "azureSecurityOfferingType": Union[str, AzureSecurityOfferingType]
        key "azureSqlDatabaseSettings": ForwardRef('SqlDbSettingsV3', module='types')
        key "azureSqlManagedInstanceSettings": ForwardRef('SqlMiSettingsV3', module='types')
        key "azureSqlVmSettings": ForwardRef('SqlVmSettings', module='types')
        key "billingSettings": ForwardRef('BillingSettings', module='types')
        key "currency": Union[str, AzureCurrency]
        key "disasterRecoveryLocation": Union[str, AzureLocation]
        key "discountPercentage": float
        key "enableHadrAssessment": bool
        key "entityUptime": ForwardRef('EntityUptime', module='types')
        key "environmentType": Union[str, EnvironmentType]
        key "isInternetAccessAvailable": bool
        key "multiSubnetIntent": Union[str, MultiSubnetIntent]
        key "osLicense": Union[str, OsLicense]
        key "performanceData": ForwardRef('PerformanceData', module='types')
        key "savingsSettings": ForwardRef('SavingsSettings', module='types')
        key "scalingFactor": float
        key "sizingCriterion": Union[str, AssessmentSizingCriterion]
        key "sqlServerLicense": Union[str, SqlServerLicense]
        asyncCommitModeIntent: Union[str, AsyncCommitModeIntent]
        azureLocation: str
        azureSecurityOfferingType: Union[str, AzureSecurityOfferingType]
        azureSqlDatabaseSettings: SqlDbSettingsV3
        azureSqlManagedInstanceSettings: SqlMiSettingsV3
        azureSqlVmSettings: SqlVmSettings
        billingSettings: BillingSettings
        currency: Union[str, AzureCurrency]
        disasterRecoveryLocation: Union[str, AzureLocation]
        discountPercentage: float
        enableHadrAssessment: bool
        entityUptime: EntityUptime
        environmentType: Union[str, EnvironmentType]
        isInternetAccessAvailable: bool
        multiSubnetIntent: Union[str, MultiSubnetIntent]
        osLicense: Union[str, OsLicense]
        performanceData: PerformanceData
        preferredTargets: list[Union[str, AzureTarget]]
        savingsSettings: SavingsSettings
        scalingFactor: float
        sizingCriterion: Union[str, AssessmentSizingCriterion]
        sqlServerLicense: Union[str, SqlServerLicense]


    class azure.mgmt.migratesqlassessments.types.SqlAssessmentV3(ProxyResource, total=False):
        key "id": str
        key "name": str
        key "properties": ForwardRef('SqlAssessmentV3Properties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        properties: SqlAssessmentV3Properties
        systemData: SystemData
        type: str


    class azure.mgmt.migratesqlassessments.types.SqlAssessmentV3Properties(TypedDict, total=False):
        key "details": ForwardRef('AssessmentDetails', module='types')
        key "fallbackMachineAssessmentArmId": str
        key "provisioningState": Union[str, ProvisioningState]
        key "scope": ForwardRef('Scope', module='types')
        key "settings": ForwardRef('SqlAssessmentSettings', module='types')
        details: AssessmentDetails
        fallbackMachineAssessmentArmId: str
        provisioningState: Union[str, ProvisioningState]
        scope: Scope
        settings: SqlAssessmentSettings


    class azure.mgmt.migratesqlassessments.types.SqlDbSettingsV3(TypedDict, total=False):
        key "azureSqlComputeTier": Union[str, ComputeTier]
        key "azureSqlDataBaseType": Union[str, AzureSqlDataBaseType]
        key "azureSqlPurchaseModel": Union[str, AzureSqlPurchaseModel]
        key "azureSqlServiceTier": Union[str, AzureSqlServiceTierV3]
        azureSqlComputeTier: Union[str, ComputeTier]
        azureSqlDataBaseType: Union[str, AzureSqlDataBaseType]
        azureSqlPurchaseModel: Union[str, AzureSqlPurchaseModel]
        azureSqlServiceTier: Union[str, AzureSqlServiceTierV3]


    class azure.mgmt.migratesqlassessments.types.SqlMiSettingsV3(TypedDict, total=False):
        key "azureSqlInstanceType": Union[str, AzureSqlInstanceType]
        key "azureSqlServiceTier": Union[str, AzureSqlServiceTierV3]
        azureSqlInstanceType: Union[str, AzureSqlInstanceType]
        azureSqlServiceTier: Union[str, AzureSqlServiceTierV3]


    class azure.mgmt.migratesqlassessments.types.SqlVmSettings(TypedDict, total=False):
        instanceSeries: list[Union[str, AzureVmFamily]]


    class azure.mgmt.migratesqlassessments.types.SystemData(TypedDict, total=False):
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