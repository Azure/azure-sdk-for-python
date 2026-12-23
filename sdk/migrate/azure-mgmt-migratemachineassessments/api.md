```py
namespace azure.mgmt.migratemachineassessments

    class azure.mgmt.migratemachineassessments.MigrateClient: implements ContextManager 
        assessed_machines_v2_operations: AssessedMachinesV2OperationsOperations
        machine_assessment_v2_summary_operations: MachineAssessmentV2SummaryOperationsOperations
        machine_assessments_v2_operations: MachineAssessmentsV2OperationsOperations
        machine_graph_assessment_options_operations: MachineGraphAssessmentOptionsOperationsOperations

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


namespace azure.mgmt.migratemachineassessments.aio

    class azure.mgmt.migratemachineassessments.aio.MigrateClient: implements AsyncContextManager 
        assessed_machines_v2_operations: AssessedMachinesV2OperationsOperations
        machine_assessment_v2_summary_operations: MachineAssessmentV2SummaryOperationsOperations
        machine_assessments_v2_operations: MachineAssessmentsV2OperationsOperations
        machine_graph_assessment_options_operations: MachineGraphAssessmentOptionsOperationsOperations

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


namespace azure.mgmt.migratemachineassessments.aio.operations

    class azure.mgmt.migratemachineassessments.aio.operations.AssessedMachinesV2OperationsOperations:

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
                assessed_machine_name: str, 
                **kwargs: Any
            ) -> AssessedMachineV2: ...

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
            ) -> AsyncItemPaged[AssessedMachineV2]: ...


    class azure.mgmt.migratemachineassessments.aio.operations.MachineAssessmentV2SummaryOperationsOperations:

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
            ) -> MachineAssessmentV2Summary: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[MachineAssessmentV2Summary]: ...


    class azure.mgmt.migratemachineassessments.aio.operations.MachineAssessmentsV2OperationsOperations:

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
                resource: MachineAssessmentV2, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[MachineAssessmentV2]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                resource: MachineAssessmentV2, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[MachineAssessmentV2]: ...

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
            ) -> AsyncLROPoller[MachineAssessmentV2]: ...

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
            ) -> MachineAssessmentV2: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[MachineAssessmentV2]: ...


    class azure.mgmt.migratemachineassessments.aio.operations.MachineGraphAssessmentOptionsOperationsOperations:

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
            ) -> MachineGraphAssessmentOptions: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[MachineGraphAssessmentOptions]: ...


namespace azure.mgmt.migratemachineassessments.models

    class azure.mgmt.migratemachineassessments.models.AssessedDiskDataV3(_Model):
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


    class azure.mgmt.migratemachineassessments.models.AssessedMachineExtendedDetails(_Model):
        assessed_machine_type: Optional[Union[str, AssessedMachineType]]
        boot_type: Optional[Union[str, MachineBootType]]
        description: Optional[str]
        disks: Optional[list[AssessedDiskDataV3]]
        display_name: Optional[str]
        errors: Optional[list[Error]]
        host_processor: Optional[ProcessorInfo]
        megabytes_of_memory: Optional[float]
        network_adapters: Optional[list[AssessedMachineNetworkAdaptersV3]]
        number_of_cores: Optional[int]
        operating_system_architecture: Optional[Union[str, GuestOperatingSystemArchitecture]]
        operating_system_name: Optional[str]
        operating_system_type: Optional[str]
        operating_system_version: Optional[str]
        percentage_cores_utilization: Optional[float]
        percentage_memory_utilization: Optional[float]
        product_support_status: Optional[ProductSupportStatus]

        @overload
        def __init__(
                self, 
                *, 
                host_processor: Optional[ProcessorInfo] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratemachineassessments.models.AssessedMachineNetworkAdaptersV3(_Model):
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


    class azure.mgmt.migratemachineassessments.models.AssessedMachineType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ASSESSED_MACHINE = "AssessedMachine"
        AVS_ASSESSED_MACHINE = "AvsAssessedMachine"
        SQL_ASSESSED_MACHINE = "SqlAssessedMachine"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratemachineassessments.models.AssessedMachineV2(ProxyResource):
        id: str
        name: str
        properties: Optional[AssessedMachineV2Properties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[AssessedMachineV2Properties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratemachineassessments.models.AssessedMachineV2Properties(_Model):
        created_timestamp: Optional[datetime]
        extended_details: Optional[AssessedMachineExtendedDetails]
        linkages: Optional[list[Linkages]]
        recommendations: Optional[list[MachineAssessmentRecommendation]]
        updated_timestamp: Optional[datetime]
        workload_type: Optional[Union[str, MigrateWorkloadType]]


    class azure.mgmt.migratemachineassessments.models.AssessmentDetails(_Model):
        confidence_rating_in_percentage: Optional[float]
        created_timestamp: Optional[datetime]
        prices_timestamp: Optional[datetime]
        status: Optional[Union[str, AssessmentStatus]]
        updated_timestamp: Optional[datetime]


    class azure.mgmt.migratemachineassessments.models.AssessmentSizingCriterion(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AS_ON_PREMISES = "AsOnPremises"
        PERFORMANCE_BASED = "PerformanceBased"


    class azure.mgmt.migratemachineassessments.models.AssessmentSource(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migratemachineassessments.models.AssessmentStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COMPLETED = "Completed"
        CREATED = "Created"
        DELETED = "Deleted"
        FAILED = "Failed"
        INVALID = "Invalid"
        OUT_DATED = "OutDated"
        OUT_OF_SYNC = "OutOfSync"
        RUNNING = "Running"
        UPDATED = "Updated"


    class azure.mgmt.migratemachineassessments.models.AzureCurrency(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migratemachineassessments.models.AzureDiskType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PREMIUM = "Premium"
        PREMIUM_V2 = "PremiumV2"
        STANDARD = "Standard"
        STANDARD_OR_PREMIUM = "StandardOrPremium"
        STANDARD_SSD = "StandardSSD"
        ULTRA = "Ultra"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratemachineassessments.models.AzureHybridUseBenefit(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        NO = "No"
        UNKNOWN = "Unknown"
        YES = "Yes"


    class azure.mgmt.migratemachineassessments.models.AzureLocation(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migratemachineassessments.models.AzureManagementOfferingType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AUM = "AUM"
        AZURE_BACKUP = "AzureBackup"
        AZ_MON = "AzMon"
        NO = "No"
        SCOMMI = "SCOMMI"


    class azure.mgmt.migratemachineassessments.models.AzureOffer(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migratemachineassessments.models.AzurePricingTier(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BASIC = "Basic"
        STANDARD = "Standard"


    class azure.mgmt.migratemachineassessments.models.AzureSecurityOfferingType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MDC = "MDC"
        NO = "NO"


    class azure.mgmt.migratemachineassessments.models.AzureStorageRedundancy(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        GEO_REDUNDANT = "GeoRedundant"
        LOCALLY_REDUNDANT = "LocallyRedundant"
        READ_ACCESS_GEO_REDUNDANT = "ReadAccessGeoRedundant"
        UNKNOWN = "Unknown"
        ZONE_REDUNDANT = "ZoneRedundant"


    class azure.mgmt.migratemachineassessments.models.AzureTarget(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migratemachineassessments.models.AzureVmFamily(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migratemachineassessments.models.AzureVmSecuritySuitabilityDetail(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ALL_DISK_SIZE_EXCEEDS2_TB = "AllDiskSizeExceeds2TB"
        ALL_DISK_SIZE_EXCEEDS4_TB = "AllDiskSizeExceeds4TB"
        ANY_DISK_SIZE_EXCEEDS4_TB = "AnyDiskSizeExceeds4TB"
        ANY_DISK_SIZE_EXCEEDS4_TB_CONDITIONAL = "AnyDiskSizeExceeds4TBConditional"
        BOOT_TYPE_NOT_SUPPORTED = "BootTypeNotSupported"
        DISK_SIZE2_TB_CONDITIONAL_READY_BIOS_BOOT = "DiskSize2TBConditionalReadyBiosBoot"
        DISK_SIZE_LARGE = "DiskSizeLarge"
        GUEST_OPERATING_SYSTEM_NOT_SUPPORTED = "GuestOperatingSystemNotSupported"
        NOT_APPLICABLE = "NotApplicable"
        OS_NAME_CANNOT_BE_READ = "OSNameCannotBeRead"
        OS_NOT_SUPPORTED = "OSNotSupported"
        STANDARD_CANNOT_MIGRATE_OS_NOT_SUPPORTED = "StandardCannotMigrateOSNotSupported"
        STANDARD_CAN_MIGRATE = "StandardCanMigrate"
        STANDARD_NOT_READY2_TB_BIOS_BOOT = "StandardNotReady2TBBiosBoot"
        STANDARD_NOT_READY_OS_NOT_SUPPORTED = "StandardNotReadyOSNotSupported"
        STANDARD_READY = "StandardReady"
        TVM_CANNOT_MIGRATE_OS_NOT_SUPPORTED = "TVMCannotMigrateOSNotSupported"
        TVM_CAN_MIGRATE_CONDITIONAL = "TVMCanMigrateConditional"
        TVM_NOT_READY_OS_NOT_SUPPORTED = "TVMNotReadyOSNotSupported"
        TVM_NOT_SUPPORTED_FOR_BIOS_BOOT = "TVMNotSupportedForBiosBoot"
        TVM_READY = "TVMReady"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratemachineassessments.models.AzureVmSecurityType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CVM = "CVM"
        STANDARD = "Standard"
        TVM = "TVM"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratemachineassessments.models.BillingSettings(_Model):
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


    class azure.mgmt.migratemachineassessments.models.CloudSuitabilityCommon(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CONDITIONALLY_SUITABLE = "ConditionallySuitable"
        NOT_SUITABLE = "NotSuitable"
        READINESS_UNKNOWN = "ReadinessUnknown"
        SUITABLE = "Suitable"
        SUITABLE_WITH_WARNINGS = "SuitableWithWarnings"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratemachineassessments.models.Configuration(_Model):
        azure_target: Optional[Union[str, AzureTarget]]
        sizing_criterion: Optional[Union[str, AssessmentSizingCriterion]]


    class azure.mgmt.migratemachineassessments.models.CostDetailsCommon(_Model):
        cost_detail: Optional[list[NameValuePairCostType]]
        saving_options: Optional[Union[str, SavingsOptions]]


    class azure.mgmt.migratemachineassessments.models.CostType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migratemachineassessments.models.CreatedByType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        APPLICATION = "Application"
        KEY = "Key"
        MANAGED_IDENTITY = "ManagedIdentity"
        USER = "User"


    class azure.mgmt.migratemachineassessments.models.DownloadUrl(_Model):
        assessment_report_url: str
        expiration_time: datetime


    class azure.mgmt.migratemachineassessments.models.EnvironmentType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DEV_TEST = "DevTest"
        PRODUCTION = "Production"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratemachineassessments.models.Error(_Model):
        agent_scenario: Optional[str]
        appliance_name: Optional[str]
        code: Optional[str]
        id: Optional[int]
        impacted_assessment_type: Optional[str]
        message: Optional[str]
        message_parameters: Optional[list[NameValuePair]]
        possible_causes: Optional[str]
        recommended_action: Optional[str]
        run_as_account_id: Optional[str]
        severity: Optional[str]
        summary_message: Optional[str]
        updated_time_stamp: Optional[datetime]


    class azure.mgmt.migratemachineassessments.models.ErrorAdditionalInfo(_Model):
        info: Optional[Any]
        type: Optional[str]


    class azure.mgmt.migratemachineassessments.models.ErrorDetail(_Model):
        additional_info: Optional[list[ErrorAdditionalInfo]]
        code: Optional[str]
        details: Optional[list[ErrorDetail]]
        message: Optional[str]
        target: Optional[str]


    class azure.mgmt.migratemachineassessments.models.ErrorResponse(_Model):
        error: Optional[ErrorDetail]

        @overload
        def __init__(
                self, 
                *, 
                error: Optional[ErrorDetail] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratemachineassessments.models.GuestOperatingSystemArchitecture(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        UNKNOWN = "Unknown"
        X64 = "X64"
        X86 = "X86"


    class azure.mgmt.migratemachineassessments.models.LicensingProgram(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EA = "EA"
        MCA = "MCA"
        RETAIL = "Retail"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratemachineassessments.models.LinkageKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DATABASE = "Database"
        INSTANCE = "Instance"
        MACHINE = "Machine"
        SERVER = "Server"
        UNKNOWN = "Unknown"
        WEB_APPLICATION = "WebApplication"
        WEB_SERVER = "WebServer"


    class azure.mgmt.migratemachineassessments.models.LinkageType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PARENT = "Parent"
        SOURCE = "Source"


    class azure.mgmt.migratemachineassessments.models.Linkages(_Model):
        arm_id: Optional[str]
        kind: Optional[Union[str, LinkageKind]]
        linkage_type: Optional[Union[str, LinkageType]]
        workload_name: Optional[str]


    class azure.mgmt.migratemachineassessments.models.MachineAssessmentOptionsOutboundEdgeGroup(_Model):
        azure_offer_code: list[Union[str, AzureOffer]]
        azure_vm_families: list[Union[str, AzureVmFamily]]
        azure_vm_family_categories: list[Union[str, VmFamilyCategoryItem]]
        azure_vm_security_options: Optional[list[Union[str, AzureVmSecurityType]]]
        currencies: list[Union[str, AzureCurrency]]
        licensing_program: list[Union[str, LicensingProgram]]
        premium_disk_support: list[Union[str, PremiumDiskSupport]]
        savings_options: list[Union[str, SavingsOptions]]
        target_locations: list[Union[str, AzureLocation]]
        ultra_disk_support: list[Union[str, UltraDiskSupport]]

        @overload
        def __init__(
                self, 
                *, 
                azure_offer_code: list[Union[str, AzureOffer]], 
                azure_vm_families: list[Union[str, AzureVmFamily]], 
                azure_vm_family_categories: list[Union[str, VmFamilyCategoryItem]], 
                azure_vm_security_options: Optional[list[Union[str, AzureVmSecurityType]]] = ..., 
                currencies: list[Union[str, AzureCurrency]], 
                licensing_program: list[Union[str, LicensingProgram]], 
                premium_disk_support: list[Union[str, PremiumDiskSupport]], 
                savings_options: list[Union[str, SavingsOptions]], 
                target_locations: list[Union[str, AzureLocation]], 
                ultra_disk_support: list[Union[str, UltraDiskSupport]]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratemachineassessments.models.MachineAssessmentRecommendation(_Model):
        confidence_score: Optional[float]
        configuration: Optional[Configuration]
        migration_issues: Optional[list[MigrationIssues]]
        migration_platform: Optional[Union[str, MigrationPlatform]]
        migration_suitability: Optional[MigrationSuitability]
        recommended_for: Optional[RecommendedFor]
        recommended_vm_security_type: Optional[Union[str, AzureVmSecurityType]]
        security_suitability: Optional[SecuritySuitability]
        skus: Optional[list[SkusMigrationSuitability]]
        total_cost: Optional[list[CostDetailsCommon]]
        total_savings: Optional[list[SavingsDetailsCommon]]
        vm_security_suitability_results: Optional[list[VmSecuritySuitability]]


    class azure.mgmt.migratemachineassessments.models.MachineAssessmentSettings(_Model):
        azure_disk_types: Optional[list[Union[str, AzureDiskType]]]
        azure_hybrid_use_benefit: Optional[Union[str, AzureHybridUseBenefit]]
        azure_location: Optional[str]
        azure_pricing_tier: Optional[Union[str, AzurePricingTier]]
        azure_security_offering_type: Optional[Union[str, AzureSecurityOfferingType]]
        azure_storage_redundancy: Optional[Union[str, AzureStorageRedundancy]]
        azure_vm_families: Optional[list[Union[str, AzureVmFamily]]]
        azure_vm_security_options: Optional[list[Union[str, AzureVmSecurityType]]]
        billing_settings: Optional[BillingSettings]
        currency: Optional[Union[str, AzureCurrency]]
        discount_percentage: Optional[float]
        environment_type: Optional[Union[str, EnvironmentType]]
        linux_azure_hybrid_use_benefit: Optional[Union[str, AzureHybridUseBenefit]]
        performance_data: Optional[PerformanceData]
        savings_settings: Optional[SavingsSettings]
        scaling_factor: Optional[float]
        sizing_criterion: Optional[Union[str, AssessmentSizingCriterion]]
        vm_uptime: Optional[VmUptime]

        @overload
        def __init__(
                self, 
                *, 
                azure_disk_types: Optional[list[Union[str, AzureDiskType]]] = ..., 
                azure_hybrid_use_benefit: Optional[Union[str, AzureHybridUseBenefit]] = ..., 
                azure_location: Optional[str] = ..., 
                azure_pricing_tier: Optional[Union[str, AzurePricingTier]] = ..., 
                azure_security_offering_type: Optional[Union[str, AzureSecurityOfferingType]] = ..., 
                azure_storage_redundancy: Optional[Union[str, AzureStorageRedundancy]] = ..., 
                azure_vm_families: Optional[list[Union[str, AzureVmFamily]]] = ..., 
                azure_vm_security_options: Optional[list[Union[str, AzureVmSecurityType]]] = ..., 
                billing_settings: Optional[BillingSettings] = ..., 
                currency: Optional[Union[str, AzureCurrency]] = ..., 
                discount_percentage: Optional[float] = ..., 
                environment_type: Optional[Union[str, EnvironmentType]] = ..., 
                linux_azure_hybrid_use_benefit: Optional[Union[str, AzureHybridUseBenefit]] = ..., 
                performance_data: Optional[PerformanceData] = ..., 
                savings_settings: Optional[SavingsSettings] = ..., 
                scaling_factor: Optional[float] = ..., 
                sizing_criterion: Optional[Union[str, AssessmentSizingCriterion]] = ..., 
                vm_uptime: Optional[VmUptime] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratemachineassessments.models.MachineAssessmentV2(ProxyResource):
        id: str
        name: str
        properties: Optional[MachineAssessmentV2Properties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[MachineAssessmentV2Properties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratemachineassessments.models.MachineAssessmentV2Properties(_Model):
        details: Optional[AssessmentDetails]
        provisioning_state: Optional[Union[str, ProvisioningState]]
        scope: Optional[Scope]
        settings: Optional[MachineAssessmentSettings]

        @overload
        def __init__(
                self, 
                *, 
                details: Optional[AssessmentDetails] = ..., 
                scope: Optional[Scope] = ..., 
                settings: Optional[MachineAssessmentSettings] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratemachineassessments.models.MachineAssessmentV2Summary(ProxyResource):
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


    class azure.mgmt.migratemachineassessments.models.MachineBootType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BIOS = "BIOS"
        EFI = "EFI"
        NOT_SPECIFIED = "NotSpecified"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratemachineassessments.models.MachineGraphAssessmentOptions(ProxyResource):
        id: str
        name: str
        properties: Optional[MachineGraphAssessmentOptionsProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[MachineGraphAssessmentOptionsProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratemachineassessments.models.MachineGraphAssessmentOptionsProperties(_Model):
        edges: dict[str, MachineAssessmentOptionsOutboundEdgeGroup]

        @overload
        def __init__(
                self, 
                *, 
                edges: dict[str, MachineAssessmentOptionsOutboundEdgeGroup]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratemachineassessments.models.ManagementDetails(_Model):
        name: Optional[Union[str, AzureManagementOfferingType]]
        readiness_summary: Optional[list[NameValuePairCloudSuitabilityCommon]]


    class azure.mgmt.migratemachineassessments.models.MigrateWorkloadType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DATABASE = "Database"
        HOST = "Host"
        INSTANCE = "Instance"
        MACHINE = "Machine"
        MANAGEMENT_SERVER = "ManagementServer"
        SERVER = "Server"
        UNKNOWN = "Unknown"
        WEB_APPLICATION = "WebApplication"
        WEB_SERVER = "WebServer"


    class azure.mgmt.migratemachineassessments.models.MigrationDetails(_Model):
        migration_type: Optional[Union[str, MigrationType]]
        readiness_summary: Optional[list[NameValuePairCloudSuitabilityCommon]]


    class azure.mgmt.migratemachineassessments.models.MigrationIssues(_Model):
        issue_category: Optional[Union[str, MigrationIssuesCategory]]
        issue_code: Optional[str]
        issue_description: Optional[str]
        more_information: Optional[list[MoreInformation]]
        possible_cause: Optional[str]
        recommended_actions: Optional[list[str]]


    class azure.mgmt.migratemachineassessments.models.MigrationIssuesCategory(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        INTERNAL = "Internal"
        ISSUE = "Issue"
        WARNING = "Warning"


    class azure.mgmt.migratemachineassessments.models.MigrationPlatform(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        IAA_S = "IaaS"
        PAA_S = "PaaS"
        SAA_S = "SaaS"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratemachineassessments.models.MigrationSuitability(_Model):
        readiness: Optional[Union[str, CloudSuitabilityCommon]]


    class azure.mgmt.migratemachineassessments.models.MigrationType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        REARCHITECT = "Rearchitect"
        REHOST = "Rehost"
        REPLATFORM = "Replatform"
        RETAIN = "Retain"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratemachineassessments.models.MoreInformation(_Model):
        title: str
        url: str


    class azure.mgmt.migratemachineassessments.models.NameValuePair(_Model):
        name: Optional[str]
        value: Optional[str]


    class azure.mgmt.migratemachineassessments.models.NameValuePairCloudSuitabilityCommon(_Model):
        name: Optional[Union[str, CloudSuitabilityCommon]]
        value: Optional[int]


    class azure.mgmt.migratemachineassessments.models.NameValuePairCostType(_Model):
        name: Optional[Union[str, CostType]]
        value: Optional[float]


    class azure.mgmt.migratemachineassessments.models.NameValuePairSavingsType(_Model):
        name: Optional[Union[str, SavingsType]]
        value: Optional[float]


    class azure.mgmt.migratemachineassessments.models.Percentile(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PERCENTILE50 = "Percentile50"
        PERCENTILE90 = "Percentile90"
        PERCENTILE95 = "Percentile95"
        PERCENTILE99 = "Percentile99"
        PERCENTILE_UNKNOWN = "PercentileUnknown"


    class azure.mgmt.migratemachineassessments.models.PerformanceData(_Model):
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


    class azure.mgmt.migratemachineassessments.models.PremiumDiskSupport(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        PREMIUM_DISK_NOT_SUPPORTED = "PremiumDiskNotSupported"
        PREMIUM_DISK_SUPPORTED = "PremiumDiskSupported"


    class azure.mgmt.migratemachineassessments.models.ProcessorInfo(_Model):
        name: Optional[str]
        number_of_cores_per_socket: Optional[int]
        number_of_sockets: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                name: Optional[str] = ..., 
                number_of_cores_per_socket: Optional[int] = ..., 
                number_of_sockets: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratemachineassessments.models.ProductSupportStatus(_Model):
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


    class azure.mgmt.migratemachineassessments.models.ProvisioningState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACCEPTED = "Accepted"
        CANCELED = "Canceled"
        DELETING = "Deleting"
        FAILED = "Failed"
        PROVISIONING = "Provisioning"
        SUCCEEDED = "Succeeded"
        UPDATING = "Updating"


    class azure.mgmt.migratemachineassessments.models.ProxyResource(Resource):
        id: str
        name: str
        system_data: SystemData
        type: str


    class azure.mgmt.migratemachineassessments.models.RecommendedFor(_Model):
        strategies: Optional[list[Union[str, StrategyType]]]


    class azure.mgmt.migratemachineassessments.models.Resource(_Model):
        id: Optional[str]
        name: Optional[str]
        system_data: Optional[SystemData]
        type: Optional[str]


    class azure.mgmt.migratemachineassessments.models.SavingsDetailsCommon(_Model):
        saving_options: Optional[Union[str, SavingsOptions]]
        savings_detail: Optional[list[NameValuePairSavingsType]]


    class azure.mgmt.migratemachineassessments.models.SavingsOptions(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CUSTOM_AZURE_OFFER_CODE = "CustomAzureOfferCode"
        NONE = "None"
        RI1_YEAR = "RI1Year"
        RI3_YEAR = "RI3Year"
        SAVINGS_PLAN1_YEAR = "SavingsPlan1Year"
        SAVINGS_PLAN3_YEAR = "SavingsPlan3Year"


    class azure.mgmt.migratemachineassessments.models.SavingsSettings(_Model):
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


    class azure.mgmt.migratemachineassessments.models.SavingsType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        MONTHLY_AHUB_SQL_COST_SAVINGS = "MonthlyAhubSqlCostSavings"
        MONTHLY_AZURE_HYBRID_COST_SAVINGS = "MonthlyAzureHybridCostSavings"
        MONTHLY_LINUX_AZURE_HYBRID_COST_SAVINGS = "MonthlyLinuxAzureHybridCostSavings"
        MONTHLY_VCF_BYOL_COST_DIFFERENCE = "MonthlyVcfByolCostDifference"


    class azure.mgmt.migratemachineassessments.models.Scope(_Model):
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


    class azure.mgmt.migratemachineassessments.models.ScopeType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_RESOURCE_GRAPH_QUERY = "AzureResourceGraphQuery"
        SERVER_GROUP_ID = "ServerGroupId"


    class azure.mgmt.migratemachineassessments.models.SecuritySuitability(_Model):
        readiness: Optional[Union[str, CloudSuitabilityCommon]]


    class azure.mgmt.migratemachineassessments.models.SkuDetails(_Model):
        capabilities: Optional[list[NameValuePair]]
        sku_name: Optional[str]
        sku_type: Optional[Union[str, SkuType]]
        total_cost: Optional[list[CostDetailsCommon]]
        total_savings: Optional[list[SavingsDetailsCommon]]


    class azure.mgmt.migratemachineassessments.models.SkuKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DETAILS = "Details"
        ENDPOINT = "Endpoint"


    class azure.mgmt.migratemachineassessments.models.SkuType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        APP_SERVICE_PLAN = "AppServicePlan"
        AZURE_SPRING_APPS = "AzureSpringApps"
        COMPUTE = "Compute"
        NETWORK = "Network"
        STORAGE = "Storage"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratemachineassessments.models.SkusMigrationSuitability(_Model):
        details: Optional[SkuDetails]
        display_name: Optional[str]
        id: Optional[str]
        kind: Optional[Union[str, SkuKind]]
        resource_uri: Optional[str]
        sources: Optional[list[SourceRecommendationMigrationSuitability]]
        type: Optional[Union[str, SkuType]]


    class azure.mgmt.migratemachineassessments.models.SourceDetails(_Model):
        count: Optional[int]
        platform: Optional[Union[str, MigrationPlatform]]
        source_name: Optional[Union[str, AssessmentSource]]
        source_type: Optional[Union[str, MigrateWorkloadType]]


    class azure.mgmt.migratemachineassessments.models.SourceRecommendationMigrationSuitability(_Model):
        migration_suitability: Optional[MigrationSuitability]
        name: Optional[str]


    class azure.mgmt.migratemachineassessments.models.StrategyType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COST_OPTIMIZED = "CostOptimized"
        EFFORT_OPTIMIZED = "EffortOptimized"
        PAA_S_PREFERRED = "PaaSPreferred"


    class azure.mgmt.migratemachineassessments.models.SummaryProperties(_Model):
        cost_components: Optional[list[CostDetailsCommon]]
        savings_components: Optional[list[SavingsDetailsCommon]]
        sources: Optional[list[SourceDetails]]
        summary_name: Optional[str]
        summary_type: Optional[Union[str, SummaryType]]
        target_source_mapping: Optional[list[TargetSourcePair]]
        targets: Optional[list[TargetDetails]]


    class azure.mgmt.migratemachineassessments.models.SummaryType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        STRATEGY = "Strategy"
        TARGET = "Target"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratemachineassessments.models.SystemData(_Model):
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


    class azure.mgmt.migratemachineassessments.models.TargetDetails(_Model):
        count: Optional[int]
        platform: Optional[Union[str, MigrationPlatform]]
        target_name: Optional[Union[str, AzureTarget]]
        target_type: Optional[Union[str, MigrateWorkloadType]]


    class azure.mgmt.migratemachineassessments.models.TargetSourcePair(_Model):
        confidence_score: Optional[float]
        cost_details: Optional[list[CostDetailsCommon]]
        management_details: Optional[list[ManagementDetails]]
        migration_details: Optional[MigrationDetails]
        savings_details: Optional[list[SavingsDetailsCommon]]
        source_count: Optional[int]
        source_ref: Optional[Union[str, AssessmentSource]]
        target_count: Optional[int]
        target_ref: Optional[Union[str, AzureTarget]]


    class azure.mgmt.migratemachineassessments.models.TimeRange(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CUSTOM = "Custom"
        DAY = "Day"
        MONTH = "Month"
        WEEK = "Week"


    class azure.mgmt.migratemachineassessments.models.UltraDiskSupport(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ULTRA_DISK_NOT_SUPPORTED = "UltraDiskNotSupported"
        ULTRA_DISK_SUPPORTED = "UltraDiskSupported"


    class azure.mgmt.migratemachineassessments.models.VmFamilyCategoryItem(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migratemachineassessments.models.VmSecuritySuitability(_Model):
        security_suitability: Union[str, CloudSuitabilityCommon]
        security_suitability_details: list[Union[str, AzureVmSecuritySuitabilityDetail]]
        vm_security_type: Union[str, AzureVmSecurityType]


    class azure.mgmt.migratemachineassessments.models.VmUptime(_Model):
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


namespace azure.mgmt.migratemachineassessments.operations

    class azure.mgmt.migratemachineassessments.operations.AssessedMachinesV2OperationsOperations:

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
                assessed_machine_name: str, 
                **kwargs: Any
            ) -> AssessedMachineV2: ...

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
            ) -> ItemPaged[AssessedMachineV2]: ...


    class azure.mgmt.migratemachineassessments.operations.MachineAssessmentV2SummaryOperationsOperations:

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
            ) -> MachineAssessmentV2Summary: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                **kwargs: Any
            ) -> ItemPaged[MachineAssessmentV2Summary]: ...


    class azure.mgmt.migratemachineassessments.operations.MachineAssessmentsV2OperationsOperations:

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
                resource: MachineAssessmentV2, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[MachineAssessmentV2]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                assessment_name: str, 
                resource: MachineAssessmentV2, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[MachineAssessmentV2]: ...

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
            ) -> LROPoller[MachineAssessmentV2]: ...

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
            ) -> MachineAssessmentV2: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> ItemPaged[MachineAssessmentV2]: ...


    class azure.mgmt.migratemachineassessments.operations.MachineGraphAssessmentOptionsOperationsOperations:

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
            ) -> MachineGraphAssessmentOptions: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> ItemPaged[MachineGraphAssessmentOptions]: ...


namespace azure.mgmt.migratemachineassessments.types

    class azure.mgmt.migratemachineassessments.types.AssessmentDetails(TypedDict, total=False):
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


    class azure.mgmt.migratemachineassessments.types.BillingSettings(TypedDict, total=False):
        key "licensingProgram": Union[str, LicensingProgram]
        key "subscriptionId": str
        licensingProgram: Union[str, LicensingProgram]
        subscriptionId: str


    class azure.mgmt.migratemachineassessments.types.MachineAssessmentSettings(TypedDict, total=False):
        key "azureHybridUseBenefit": Union[str, AzureHybridUseBenefit]
        key "azureLocation": str
        key "azurePricingTier": Union[str, AzurePricingTier]
        key "azureSecurityOfferingType": Union[str, AzureSecurityOfferingType]
        key "azureStorageRedundancy": Union[str, AzureStorageRedundancy]
        key "billingSettings": ForwardRef('BillingSettings', module='types')
        key "currency": Union[str, AzureCurrency]
        key "discountPercentage": float
        key "environmentType": Union[str, EnvironmentType]
        key "linuxAzureHybridUseBenefit": Union[str, AzureHybridUseBenefit]
        key "performanceData": ForwardRef('PerformanceData', module='types')
        key "savingsSettings": ForwardRef('SavingsSettings', module='types')
        key "scalingFactor": float
        key "sizingCriterion": Union[str, AssessmentSizingCriterion]
        key "vmUptime": ForwardRef('VmUptime', module='types')
        azureDiskTypes: list[Union[str, AzureDiskType]]
        azureHybridUseBenefit: Union[str, AzureHybridUseBenefit]
        azureLocation: str
        azurePricingTier: Union[str, AzurePricingTier]
        azureSecurityOfferingType: Union[str, AzureSecurityOfferingType]
        azureStorageRedundancy: Union[str, AzureStorageRedundancy]
        azureVmFamilies: list[Union[str, AzureVmFamily]]
        azureVmSecurityOptions: list[Union[str, AzureVmSecurityType]]
        billingSettings: BillingSettings
        currency: Union[str, AzureCurrency]
        discountPercentage: float
        environmentType: Union[str, EnvironmentType]
        linuxAzureHybridUseBenefit: Union[str, AzureHybridUseBenefit]
        performanceData: PerformanceData
        savingsSettings: SavingsSettings
        scalingFactor: float
        sizingCriterion: Union[str, AssessmentSizingCriterion]
        vmUptime: VmUptime


    class azure.mgmt.migratemachineassessments.types.MachineAssessmentV2(ProxyResource, total=False):
        key "id": str
        key "name": str
        key "properties": ForwardRef('MachineAssessmentV2Properties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        properties: MachineAssessmentV2Properties
        systemData: SystemData
        type: str


    class azure.mgmt.migratemachineassessments.types.MachineAssessmentV2Properties(TypedDict, total=False):
        key "details": ForwardRef('AssessmentDetails', module='types')
        key "provisioningState": Union[str, ProvisioningState]
        key "scope": ForwardRef('Scope', module='types')
        key "settings": ForwardRef('MachineAssessmentSettings', module='types')
        details: AssessmentDetails
        provisioningState: Union[str, ProvisioningState]
        scope: Scope
        settings: MachineAssessmentSettings


    class azure.mgmt.migratemachineassessments.types.PerformanceData(TypedDict, total=False):
        key "percentile": Union[str, Percentile]
        key "perfDataEndTime": str
        key "perfDataStartTime": str
        key "timeRange": Union[str, TimeRange]
        percentile: Union[str, Percentile]
        perfDataEndTime: str
        perfDataStartTime: str
        timeRange: Union[str, TimeRange]


    class azure.mgmt.migratemachineassessments.types.ProxyResource(Resource, total=False):
        key "id": str
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        systemData: SystemData
        type: str


    class azure.mgmt.migratemachineassessments.types.Resource(TypedDict, total=False):
        key "id": str
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        systemData: SystemData
        type: str


    class azure.mgmt.migratemachineassessments.types.SavingsSettings(TypedDict, total=False):
        key "azureOfferCode": Union[str, AzureOffer]
        key "savingsOptions": Union[str, SavingsOptions]
        azureOfferCode: Union[str, AzureOffer]
        savingsOptions: Union[str, SavingsOptions]


    class azure.mgmt.migratemachineassessments.types.Scope(TypedDict, total=False):
        key "azureResourceGraphQuery": str
        key "scopeType": Union[str, ScopeType]
        key "serverGroupId": str
        azureResourceGraphQuery: str
        scopeType: Union[str, ScopeType]
        serverGroupId: str


    class azure.mgmt.migratemachineassessments.types.SystemData(TypedDict, total=False):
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


    class azure.mgmt.migratemachineassessments.types.VmUptime(TypedDict, total=False):
        key "daysPerMonth": int
        key "hoursPerDay": int
        daysPerMonth: int
        hoursPerDay: int


```