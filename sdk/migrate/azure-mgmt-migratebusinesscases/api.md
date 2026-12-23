```py
namespace azure.mgmt.migratebusinesscases

    class azure.mgmt.migratebusinesscases.MigrateClient: implements ContextManager 
        business_case_avs_summary_operations: BusinessCaseAvsSummaryOperationsOperations
        business_case_iaas_summary_operations: BusinessCaseIaasSummaryOperationsOperations
        business_case_operations: BusinessCaseOperationsOperations
        business_case_overview_summary_operations: BusinessCaseOverviewSummaryOperationsOperations
        business_case_paas_summary_operations: BusinessCasePaasSummaryOperationsOperations
        evaluated_avs_machines_operations: EvaluatedAvsMachinesOperationsOperations
        evaluated_machines_operations: EvaluatedMachinesOperationsOperations
        evaluated_sql_entities_operations: EvaluatedSqlEntitiesOperationsOperations
        evaluated_web_apps_operations: EvaluatedWebAppsOperationsOperations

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


namespace azure.mgmt.migratebusinesscases.aio

    class azure.mgmt.migratebusinesscases.aio.MigrateClient: implements AsyncContextManager 
        business_case_avs_summary_operations: BusinessCaseAvsSummaryOperationsOperations
        business_case_iaas_summary_operations: BusinessCaseIaasSummaryOperationsOperations
        business_case_operations: BusinessCaseOperationsOperations
        business_case_overview_summary_operations: BusinessCaseOverviewSummaryOperationsOperations
        business_case_paas_summary_operations: BusinessCasePaasSummaryOperationsOperations
        evaluated_avs_machines_operations: EvaluatedAvsMachinesOperationsOperations
        evaluated_machines_operations: EvaluatedMachinesOperationsOperations
        evaluated_sql_entities_operations: EvaluatedSqlEntitiesOperationsOperations
        evaluated_web_apps_operations: EvaluatedWebAppsOperationsOperations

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


namespace azure.mgmt.migratebusinesscases.aio.operations

    class azure.mgmt.migratebusinesscases.aio.operations.BusinessCaseAvsSummaryOperationsOperations:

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
                business_case_name: str, 
                avs_summary_name: str, 
                **kwargs: Any
            ) -> AvsSummary: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[AvsSummary]: ...


    class azure.mgmt.migratebusinesscases.aio.operations.BusinessCaseIaasSummaryOperationsOperations:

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
                business_case_name: str, 
                iaas_summary_name: str, 
                **kwargs: Any
            ) -> IaasSummary: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[IaasSummary]: ...


    class azure.mgmt.migratebusinesscases.aio.operations.BusinessCaseOperationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def begin_compare_summary(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                body: Any, 
                **kwargs: Any
            ) -> AsyncLROPoller[CompareSummary]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                resource: BusinessCase, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[BusinessCase]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                resource: BusinessCase, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[BusinessCase]: ...

        @overload
        async def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> AsyncLROPoller[BusinessCase]: ...

        @distributed_trace_async
        async def begin_get_report_download_url(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                body: Any, 
                **kwargs: Any
            ) -> AsyncLROPoller[ReportDownloadUrl]: ...

        @distributed_trace_async
        async def delete(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                **kwargs: Any
            ) -> BusinessCase: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[BusinessCase]: ...


    class azure.mgmt.migratebusinesscases.aio.operations.BusinessCaseOverviewSummaryOperationsOperations:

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
                business_case_name: str, 
                overview_summary_name: str, 
                **kwargs: Any
            ) -> OverviewSummary: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[OverviewSummary]: ...


    class azure.mgmt.migratebusinesscases.aio.operations.BusinessCasePaasSummaryOperationsOperations:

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
                business_case_name: str, 
                paas_summary_name: str, 
                **kwargs: Any
            ) -> PaasSummary: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                **kwargs: Any
            ) -> AsyncItemPaged[PaasSummary]: ...


    class azure.mgmt.migratebusinesscases.aio.operations.EvaluatedAvsMachinesOperationsOperations:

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
                business_case_name: str, 
                evaluated_avs_machine_name: str, 
                **kwargs: Any
            ) -> EvaluatedAvsMachine: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                *, 
                continuation_token_parameter: Optional[str] = ..., 
                filter: Optional[str] = ..., 
                page_size: Optional[int] = ..., 
                total_record_count: Optional[int] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[EvaluatedAvsMachine]: ...


    class azure.mgmt.migratebusinesscases.aio.operations.EvaluatedMachinesOperationsOperations:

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
                business_case_name: str, 
                evaluated_machine_name: str, 
                **kwargs: Any
            ) -> EvaluatedMachine: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                *, 
                continuation_token_parameter: Optional[str] = ..., 
                filter: Optional[str] = ..., 
                page_size: Optional[int] = ..., 
                total_record_count: Optional[int] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[EvaluatedMachine]: ...


    class azure.mgmt.migratebusinesscases.aio.operations.EvaluatedSqlEntitiesOperationsOperations:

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
                business_case_name: str, 
                evaluated_sql_entity_name: str, 
                **kwargs: Any
            ) -> EvaluatedSqlEntity: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                *, 
                continuation_token_parameter: Optional[str] = ..., 
                filter: Optional[str] = ..., 
                page_size: Optional[int] = ..., 
                total_record_count: Optional[int] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[EvaluatedSqlEntity]: ...


    class azure.mgmt.migratebusinesscases.aio.operations.EvaluatedWebAppsOperationsOperations:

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
                business_case_name: str, 
                evaluated_web_app_name: str, 
                **kwargs: Any
            ) -> EvaluatedWebApp: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                *, 
                continuation_token_parameter: Optional[str] = ..., 
                filter: Optional[str] = ..., 
                page_size: Optional[int] = ..., 
                total_record_count: Optional[int] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[EvaluatedWebApp]: ...


namespace azure.mgmt.migratebusinesscases.models

    class azure.mgmt.migratebusinesscases.models.AppServiceSku(_Model):
        cost: Optional[float]
        count: Optional[int]
        sku_name: Optional[str]


    class azure.mgmt.migratebusinesscases.models.AvsErrorDetail(_Model):
        code: str
        message: str


    class azure.mgmt.migratebusinesscases.models.AvsNodeSummary(_Model):
        avs_node_cost_details: Optional[CostDetails]
        cores: Optional[int]
        errors: Optional[list[AvsErrorDetail]]
        estimated_cost: Optional[float]
        estimated_cost_by_recommended_offer: Optional[list[EstimatedCostByOffer]]
        estimated_cost_with_vcf_byol: Optional[float]
        estimated_external_storage: Optional[list[EstimatedExternalStorage]]
        estimated_network: Optional[list[EstimatedNetwork]]
        memory_gb: Optional[float]
        os_licensing_cost: Optional[float]
        recommended_avs_node_type_summary: Optional[list[RecommendedAvsNodeTypeSummary]]
        servers_suitable_for_migration: Optional[int]
        total_number_of_servers: Optional[int]


    class azure.mgmt.migratebusinesscases.models.AvsSummary(ProxyResource):
        id: str
        name: str
        properties: Optional[AvsSummaryProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[AvsSummaryProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.AvsSummaryProperties(_Model):
        azure_avs_summary: Optional[AzureAvsSummary]
        on_premises_avs_summary: Optional[OnPremisesIaasSummary]


    class azure.mgmt.migratebusinesscases.models.AzureAppServiceContainerSummary(_Model):
        distribution_by_app: Optional[list[WebAppDistribution]]
        distribution_by_sku: Optional[list[WebAppTargetSku]]
        estimated_cost_by_offer: Optional[list[EstimatedCostByOffer]]


    class azure.mgmt.migratebusinesscases.models.AzureAppServiceSummary(_Model):
        distribution_by_app: Optional[list[WebAppDistribution]]
        distribution_by_sku: Optional[list[AppServiceSku]]
        estimated_cost_by_offer: Optional[list[EstimatedCostByOffer]]


    class azure.mgmt.migratebusinesscases.models.AzureArcManagementSettings(_Model):
        monitoring_settings: AzureArcMonitoringSettings

        @overload
        def __init__(
                self, 
                *, 
                monitoring_settings: AzureArcMonitoringSettings
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.AzureArcMonitoringSettings(_Model):
        alert_rules_count: int
        logs_volume_in_gb: float

        @overload
        def __init__(
                self, 
                *, 
                alert_rules_count: int, 
                logs_volume_in_gb: float
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.AzureArcSettings(_Model):
        azure_arc_state: Union[str, AzureArcState]
        labor_cost_percentage: Optional[float]
        management_settings: Optional[AzureArcManagementSettings]

        @overload
        def __init__(
                self, 
                *, 
                azure_arc_state: Union[str, AzureArcState], 
                labor_cost_percentage: Optional[float] = ..., 
                management_settings: Optional[AzureArcManagementSettings] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.AzureArcState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DISABLED = "Disabled"
        ENABLED = "Enabled"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratebusinesscases.models.AzureAvsSummary(_Model):
        avs_cost_details: Optional[CostDetails]
        avs_node_summary: Optional[AvsNodeSummary]
        azure_avs_sustainability_details: Optional[CarbonEmissionsDetails]
        year_on_year_estimates: Optional[YearOnYearEstimates]


    class azure.mgmt.migratebusinesscases.models.AzureIaasSqlSummary(_Model):
        azure_sql_cost_details: Optional[CostDetails]
        cost_by_storage_type: Optional[list[CostByStorageType]]
        estimated_cost: Optional[float]
        estimated_cost_by_recommended_offer: Optional[list[EstimatedCostByOffer]]
        os_licensing_cost: Optional[float]
        recommended_vm_family_summary: Optional[list[RecommendedVmFamilySummary]]
        suitable_sql_entities: Optional[int]
        total_sql_entities: Optional[int]


    class azure.mgmt.migratebusinesscases.models.AzureIaasSummary(_Model):
        azure_iaas_cost_details: Optional[CostDetails]
        azure_iaas_sql_summary: Optional[AzureIaasSqlSummary]
        azure_iaas_sustainability_details: Optional[CarbonEmissionsDetails]
        azure_iaas_vm_summary: Optional[AzureIaasVmSummary]
        year_on_year_estimates: Optional[YearOnYearEstimates]


    class azure.mgmt.migratebusinesscases.models.AzureIaasVmSummary(_Model):
        azure_vm_cost_details: Optional[CostDetails]
        cores: Optional[int]
        cost_by_storage_type: Optional[list[CostByStorageType]]
        estimated_cost: Optional[float]
        estimated_cost_by_recommended_offer: Optional[list[EstimatedCostByOffer]]
        memory_gb: Optional[float]
        os_licensing_cost: Optional[float]
        recommended_vm_family_summary: Optional[list[RecommendedVmFamilySummary]]
        servers_suitable_for_migration: Optional[int]
        total_number_of_servers: Optional[int]


    class azure.mgmt.migratebusinesscases.models.AzureKubernetesServiceSummary(_Model):
        distribution_by_app: Optional[list[WebAppDistribution]]
        distribution_by_sku: Optional[list[WebAppTargetSku]]
        estimated_cost_by_offer: Optional[list[EstimatedCostByOffer]]


    class azure.mgmt.migratebusinesscases.models.AzurePaasSummary(_Model):
        azure_app_service_container_summary: Optional[AzureAppServiceContainerSummary]
        azure_app_service_summary: Optional[AzureAppServiceSummary]
        azure_kubernetes_service_summary: Optional[AzureKubernetesServiceSummary]
        azure_paas_sustainability_details: Optional[CarbonEmissionsDetails]
        azure_sql_summary: Optional[AzureSqlSummary]
        cores: Optional[int]
        estimated_cost_by_target: Optional[EstimatedCostByTarget]
        estimated_sql_server_licensing_cost: Optional[float]
        memory: Optional[float]
        storage: Optional[float]
        suitable_sql_entities: Optional[int]
        suitable_web_apps: Optional[int]
        total_azure_paas_cost: Optional[CostDetails]
        total_sql_entities: Optional[int]
        total_web_apps: Optional[int]


    class azure.mgmt.migratebusinesscases.models.AzureSettings(_Model):
        avs_labor_cost_percentage: Optional[float]
        business_case_type: Optional[Union[str, MigrationStrategy]]
        comfort_factor: Optional[float]
        currency: Union[str, BusinessCaseCurrency]
        discount_percentage: Optional[float]
        iaas_labor_cost_percentage: Optional[float]
        infrastructure_growth_rate: Optional[float]
        network_cost_percentage: Optional[float]
        paas_labor_cost_percentage: Optional[float]
        per_year_migration_completion_percentage: Optional[list[NameValuePair]]
        performance_data_end_time: Optional[datetime]
        performance_data_start_time: Optional[datetime]
        performance_utilization_percentile: Optional[float]
        savings_option: Optional[Union[str, SavingsOption]]
        target_location: str
        wacc: Optional[float]
        workload_discovery_source: Optional[Union[str, DiscoverySource]]

        @overload
        def __init__(
                self, 
                *, 
                avs_labor_cost_percentage: Optional[float] = ..., 
                business_case_type: Optional[Union[str, MigrationStrategy]] = ..., 
                comfort_factor: Optional[float] = ..., 
                currency: Union[str, BusinessCaseCurrency], 
                discount_percentage: Optional[float] = ..., 
                iaas_labor_cost_percentage: Optional[float] = ..., 
                infrastructure_growth_rate: Optional[float] = ..., 
                network_cost_percentage: Optional[float] = ..., 
                paas_labor_cost_percentage: Optional[float] = ..., 
                per_year_migration_completion_percentage: Optional[list[NameValuePair]] = ..., 
                performance_data_end_time: Optional[datetime] = ..., 
                performance_data_start_time: Optional[datetime] = ..., 
                performance_utilization_percentile: Optional[float] = ..., 
                savings_option: Optional[Union[str, SavingsOption]] = ..., 
                target_location: str, 
                wacc: Optional[float] = ..., 
                workload_discovery_source: Optional[Union[str, DiscoverySource]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.AzureSqlSummary(_Model):
        distribution_by_service_tier: Optional[list[SqlServiceTier]]
        distribution_by_service_tier_for_sql_db: Optional[list[SqlServiceTier]]
        distribution_by_service_tier_for_sql_mi: Optional[list[SqlServiceTier]]
        estimated_cost_by_offer: Optional[list[EstimatedCostByOffer]]


    class azure.mgmt.migratebusinesscases.models.BusinessCase(ProxyResource):
        id: str
        name: str
        properties: Optional[BusinessCaseProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[BusinessCaseProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.BusinessCaseCurrency(str, Enum, metaclass=CaseInsensitiveEnumMeta):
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


    class azure.mgmt.migratebusinesscases.models.BusinessCaseProperties(_Model):
        business_case_scope: Optional[BusinessCaseScope]
        provisioning_state: Optional[Union[str, ProvisioningState]]
        report_status_details: Optional[list[ReportDetails]]
        settings: Optional[Settings]
        state: Optional[Union[str, BusinessCaseState]]

        @overload
        def __init__(
                self, 
                *, 
                settings: Optional[Settings] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.BusinessCaseScope(_Model):
        azure_resource_graph_query: Optional[str]
        scope_type: Union[str, ScopeType]


    class azure.mgmt.migratebusinesscases.models.BusinessCaseState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COMPLETED = "Completed"
        FAILED = "Failed"
        INVALID = "Invalid"
        IN_PROGRESS = "InProgress"
        OUT_DATED = "OutDated"
        OUT_OF_SYNC = "OutOfSync"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratebusinesscases.models.CarbonEmissionsDetails(_Model):
        scope1: CarbonEmissionsScopeDetails
        scope2: CarbonEmissionsScopeDetails
        scope3: CarbonEmissionsScopeDetails


    class azure.mgmt.migratebusinesscases.models.CarbonEmissionsScopeDetails(_Model):
        compute: float
        storage: float


    class azure.mgmt.migratebusinesscases.models.CompareSummary(_Model):
        azure_arc_enabled_on_premises_cost_details: Optional[CostDetails]
        azure_avs_carbon_emissions_details: Optional[CarbonEmissionsDetails]
        azure_avs_cost_details: Optional[CostDetails]
        azure_iaas_carbon_emissions_details: Optional[CarbonEmissionsDetails]
        azure_iaas_cost_details: Optional[CostDetails]
        azure_paas_carbon_emissions_details: Optional[CarbonEmissionsDetails]
        azure_paas_cost_details: Optional[CostDetails]
        future_azure_arc_enabled_on_premises_cost_details: Optional[CostDetails]
        future_cost_details: Optional[CostDetails]
        on_premises_avs_carbon_emissions_details: Optional[CarbonEmissionsDetails]
        on_premises_avs_cost_details: Optional[CostDetails]
        on_premises_avs_decommissioned_carbon_emissions_details: Optional[CarbonEmissionsDetails]
        on_premises_avs_decommissioned_cost_details: Optional[CostDetails]
        on_premises_iaas_carbon_emissions_details: Optional[CarbonEmissionsDetails]
        on_premises_iaas_cost_details: Optional[CostDetails]
        on_premises_iaas_decommissioned_carbon_emissions_details: Optional[CarbonEmissionsDetails]
        on_premises_iaas_decommissioned_cost_details: Optional[CostDetails]
        on_premises_paas_carbon_emissions_details: Optional[CarbonEmissionsDetails]
        on_premises_paas_cost_details: Optional[CostDetails]
        on_premises_paas_decommissioned_carbon_emissions_details: Optional[CarbonEmissionsDetails]
        on_premises_paas_decommissioned_cost_details: Optional[CostDetails]


    class azure.mgmt.migratebusinesscases.models.ComputeSettings(_Model):
        compute_hardware_maintenance_cost: float
        cpu_oversubscription_ratio: float
        hyperthread_core_to_memory_ratio: float
        price: float
        rhel_linux_server_licensing: LinuxServerLicensingSettings
        sql_server_licensing: list[SqlServerLicensingSettings]
        suse_linux_server_licensing: LinuxServerLicensingSettings
        virtualization_software_settings: VirtualizationSoftwareSettings
        vm_oversubscription_ratio: float
        windows_server_licensing: WindowsServerLicensingSettings

        @overload
        def __init__(
                self, 
                *, 
                compute_hardware_maintenance_cost: float, 
                cpu_oversubscription_ratio: float, 
                hyperthread_core_to_memory_ratio: float, 
                price: float, 
                rhel_linux_server_licensing: LinuxServerLicensingSettings, 
                sql_server_licensing: list[SqlServerLicensingSettings], 
                suse_linux_server_licensing: LinuxServerLicensingSettings, 
                virtualization_software_settings: VirtualizationSoftwareSettings, 
                vm_oversubscription_ratio: float, 
                windows_server_licensing: WindowsServerLicensingSettings
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.CostByStorageType(_Model):
        cost: Optional[float]
        storage_type: Optional[str]


    class azure.mgmt.migratebusinesscases.models.CostDetails(_Model):
        ahub_savings: Optional[float]
        compute_cost: Optional[float]
        esu_savings: Optional[float]
        facilities_cost: Optional[float]
        it_labor_cost: Optional[float]
        linux_ahub_savings: Optional[float]
        management_cost_details: Optional[ManagementCostDetails]
        network_cost: Optional[float]
        security_cost: Optional[float]
        storage_cost: Optional[float]


    class azure.mgmt.migratebusinesscases.models.CreatedByType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        APPLICATION = "Application"
        KEY = "Key"
        MANAGED_IDENTITY = "ManagedIdentity"
        USER = "User"


    class azure.mgmt.migratebusinesscases.models.DiscoverySource(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        APPLIANCE = "Appliance"
        IMPORT = "Import"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratebusinesscases.models.DistributionByOperatingSystem(_Model):
        count: Optional[int]
        os_classification_type: Optional[str]


    class azure.mgmt.migratebusinesscases.models.DistributionByType(_Model):
        count: Optional[int]
        type: Optional[str]


    class azure.mgmt.migratebusinesscases.models.DistributionByVirtualization(_Model):
        count: Optional[int]
        virtualization_type: Optional[str]


    class azure.mgmt.migratebusinesscases.models.ErrorAdditionalInfo(_Model):
        info: Optional[Any]
        type: Optional[str]


    class azure.mgmt.migratebusinesscases.models.ErrorDetail(_Model):
        additional_info: Optional[list[ErrorAdditionalInfo]]
        code: Optional[str]
        details: Optional[list[ErrorDetail]]
        message: Optional[str]
        target: Optional[str]


    class azure.mgmt.migratebusinesscases.models.ErrorResponse(_Model):
        error: Optional[ErrorDetail]

        @overload
        def __init__(
                self, 
                *, 
                error: Optional[ErrorDetail] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.EstimatedCostByOffer(_Model):
        cost: Optional[float]
        offer_name: Optional[str]


    class azure.mgmt.migratebusinesscases.models.EstimatedCostByTarget(_Model):
        app_service_container_cost: Optional[float]
        app_service_cost: Optional[float]
        azure_kubernetes_service_cost: Optional[float]
        azure_sql_db_cost: Optional[float]
        azure_sql_mi_cost: Optional[float]


    class azure.mgmt.migratebusinesscases.models.EstimatedExternalStorage(_Model):
        storage_type: Optional[Union[str, ExternalStorageType]]
        storage_utilization: Optional[float]
        total_storage_cost: Optional[float]
        total_storage_in_gb: Optional[float]


    class azure.mgmt.migratebusinesscases.models.EstimatedNetwork(_Model):
        cost: Optional[float]
        sku_type: Optional[Union[str, NetworkSkuType]]


    class azure.mgmt.migratebusinesscases.models.EvaluatedAvsMachine(ProxyResource):
        id: str
        name: str
        properties: Optional[EvaluatedAvsMachineProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[EvaluatedAvsMachineProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.EvaluatedAvsMachineProperties(_Model):
        activity_state: Optional[str]
        machine_id: Optional[str]
        operating_system_name: Optional[str]
        qualifying_offer: Optional[str]
        ready_for_migration: Optional[str]
        recommended_azure_target: Optional[str]
        server_name: Optional[str]
        support_status: Optional[Union[str, SupportabilityStatus]]
        virtualization_type: Optional[str]


    class azure.mgmt.migratebusinesscases.models.EvaluatedMachine(ProxyResource):
        id: str
        name: str
        properties: Optional[EvaluatedMachineProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[EvaluatedMachineProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.EvaluatedMachineProperties(_Model):
        activity_state: Optional[str]
        machine_id: Optional[str]
        operating_system_name: Optional[str]
        qualifying_offer: Optional[str]
        ready_for_migration: Optional[str]
        recommended_azure_target: Optional[str]
        server_name: Optional[str]
        support_status: Optional[Union[str, SupportabilityStatus]]
        virtualization_type: Optional[str]


    class azure.mgmt.migratebusinesscases.models.EvaluatedSqlEntity(ProxyResource):
        id: str
        name: str
        properties: Optional[EvaluatedSqlEntityProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[EvaluatedSqlEntityProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.EvaluatedSqlEntityProperties(_Model):
        activity_state: Optional[str]
        db_count: Optional[int]
        qualifying_offer: Optional[str]
        ready_for_migration: Optional[str]
        recommended_azure_target: Optional[str]
        server_name: Optional[str]
        sql_edition: Optional[str]
        sql_version: Optional[str]
        support_status: Optional[Union[str, SupportabilityStatus]]
        virtualization_type: Optional[str]


    class azure.mgmt.migratebusinesscases.models.EvaluatedWebApp(ProxyResource):
        id: str
        name: str
        properties: Optional[EvaluatedWebAppProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[EvaluatedWebAppProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.EvaluatedWebAppProperties(_Model):
        activity_state: Optional[str]
        ready_for_migration: Optional[str]
        recommended_azure_sku_name: Optional[str]
        recommended_azure_sku_size: Optional[str]
        recommended_azure_target: Optional[str]
        server_name: Optional[str]
        workload: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                activity_state: Optional[str] = ..., 
                ready_for_migration: Optional[str] = ..., 
                recommended_azure_sku_name: Optional[str] = ..., 
                recommended_azure_sku_size: Optional[str] = ..., 
                recommended_azure_target: Optional[str] = ..., 
                server_name: Optional[str] = ..., 
                workload: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.ExternalStorageType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ANF_PREMIUM = "AnfPremium"
        ANF_STANDARD = "AnfStandard"
        ANF_ULTRA = "AnfUltra"
        AZURE_ELASTIC_SAN_BASE = "AzureElasticSanBase"
        AZURE_ELASTIC_SAN_CAPACITY = "AzureElasticSanCapacity"
        NONE = "None"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratebusinesscases.models.FacilitySettings(_Model):
        facilities_cost_per_kwh: Optional[float]
        power_utilization_efficiency: float

        @overload
        def __init__(
                self, 
                *, 
                facilities_cost_per_kwh: Optional[float] = ..., 
                power_utilization_efficiency: float
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.FttAndRaidLevel(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        FTT1_RAID1 = "Ftt1Raid1"
        FTT1_RAID5 = "Ftt1Raid5"
        FTT2_RAID1 = "Ftt2Raid1"
        FTT2_RAID6 = "Ftt2Raid6"
        FTT3_RAID1 = "Ftt3Raid1"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratebusinesscases.models.HyperVLicenseType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DATACENTRE = "Datacentre"
        STANDARD = "Standard"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratebusinesscases.models.HypervLicense(_Model):
        license_cost: float
        license_type: Union[str, HyperVLicenseType]

        @overload
        def __init__(
                self, 
                *, 
                license_cost: float, 
                license_type: Union[str, HyperVLicenseType]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.HypervVirtualizationManagementSettings(_Model):
        license_and_support_list: list[HypervLicense]
        number_of_physical_cores_per_license: int
        software_assurance_cost: float

        @overload
        def __init__(
                self, 
                *, 
                license_and_support_list: list[HypervLicense], 
                number_of_physical_cores_per_license: int, 
                software_assurance_cost: float
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.IaasOsDistribution(_Model):
        linux: Optional[int]
        other: Optional[int]
        windows: Optional[int]


    class azure.mgmt.migratebusinesscases.models.IaasOsLicensingDetails(_Model):
        decomission_cost: Optional[float]
        os_type: Optional[str]
        total_cost: Optional[float]


    class azure.mgmt.migratebusinesscases.models.IaasSummary(ProxyResource):
        id: str
        name: str
        properties: Optional[IaasSummaryProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[IaasSummaryProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.IaasSummaryProperties(_Model):
        azure_iaas_summary: Optional[AzureIaasSummary]
        on_premises_iaas_summary: Optional[OnPremisesIaasSummary]


    class azure.mgmt.migratebusinesscases.models.LaborSettings(_Model):
        hourly_admin_cost: float
        physical_servers_per_admin: int
        virtual_machines_per_admin: int

        @overload
        def __init__(
                self, 
                *, 
                hourly_admin_cost: float, 
                physical_servers_per_admin: int, 
                virtual_machines_per_admin: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.LinuxServerLicensingSettings(_Model):
        license_cost: float

        @overload
        def __init__(
                self, 
                *, 
                license_cost: float
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.ManagementCostComponent(_Model):
        name: Union[str, ManagementCostComponentName]
        value: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                name: Union[str, ManagementCostComponentName], 
                value: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.ManagementCostComponentName(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_ARC_MONITORING_COST = "AzureArcMonitoringCost"
        AZURE_ARC_PATCHING_COST = "AzureArcPatchingCost"
        AZURE_DATA_PROTECTION_COST = "AzureDataProtectionCost"
        AZURE_MONITORING_COST = "AzureMonitoringCost"
        AZURE_PATCHING_COST = "AzurePatchingCost"
        OTHER_DATA_PROTECTION_COST = "OtherDataProtectionCost"
        OTHER_MONITORING_COST = "OtherMonitoringCost"
        OTHER_PATCHING_COST = "OtherPatchingCost"
        SYSTEM_CENTER_LICENSE_COST = "SystemCenterLicenseCost"
        THIRD_PARTY_MANAGEMENT_COST = "ThirdPartyManagementCost"
        UNKNOWN = "Unknown"
        V_SPHERE_MANAGEMENT_COST = "VSphereManagementCost"


    class azure.mgmt.migratebusinesscases.models.ManagementCostDetails(_Model):
        management_cost: Optional[float]
        management_cost_components: Optional[list[ManagementCostComponent]]


    class azure.mgmt.migratebusinesscases.models.ManagementSettings(_Model):
        hyperv_virtualization_management_settings: HypervVirtualizationManagementSettings
        other_management_costs_settings: OtherManagementCostsSettings
        third_party_management_settings: ThirdPartyManagementSettings

        @overload
        def __init__(
                self, 
                *, 
                hyperv_virtualization_management_settings: HypervVirtualizationManagementSettings, 
                other_management_costs_settings: OtherManagementCostsSettings, 
                third_party_management_settings: ThirdPartyManagementSettings
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.MigrationStrategy(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AVS_ONLY = "AVSOnly"
        IAA_S_ONLY = "IaaSOnly"
        OPTIMIZE_FOR_COST = "OptimizeForCost"
        OPTIMIZE_FOR_PAAS = "OptimizeForPaas"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratebusinesscases.models.NameValuePair(_Model):
        name: Optional[str]
        value: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                name: Optional[str] = ..., 
                value: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.NameValuePair1(_Model):
        name: Optional[str]
        value: Optional[int]

        @overload
        def __init__(
                self, 
                *, 
                name: Optional[str] = ..., 
                value: Optional[int] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.NetworkSettings(_Model):
        average_cost_per_cabinet: float
        maintenance_cost_percentage: float
        physical_servers_per_cabinet: int

        @overload
        def __init__(
                self, 
                *, 
                average_cost_per_cabinet: float, 
                maintenance_cost_percentage: float, 
                physical_servers_per_cabinet: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.NetworkSkuType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_PRIVATE_LINK_EGRESS = "AzurePrivateLinkEgress"
        AZURE_PRIVATE_LINK_END_POINT = "AzurePrivateLinkEndPoint"
        AZURE_PRIVATE_LINK_INGRESS = "AzurePrivateLinkIngress"
        EXPRESS_ROUTE_ULTRA = "ExpressRouteUltra"
        NONE = "None"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratebusinesscases.models.OnPremiseSettings(_Model):
        compute_settings: ComputeSettings
        facility_settings: FacilitySettings
        labor_settings: LaborSettings
        management_settings: Optional[ManagementSettings]
        network_settings: NetworkSettings
        security_settings: SecuritySettings
        storage_settings: StorageSettings

        @overload
        def __init__(
                self, 
                *, 
                compute_settings: ComputeSettings, 
                facility_settings: FacilitySettings, 
                labor_settings: LaborSettings, 
                management_settings: Optional[ManagementSettings] = ..., 
                network_settings: NetworkSettings, 
                security_settings: SecuritySettings, 
                storage_settings: StorageSettings
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.OnPremisesIaasSummary(_Model):
        cores: Optional[int]
        cpu_utilization: Optional[float]
        distribution_by_operating_system: Optional[list[DistributionByOperatingSystem]]
        distribution_by_operating_system_version: Optional[list[DistributionByType]]
        distribution_by_sql_edition: Optional[list[DistributionByType]]
        distribution_by_sql_version: Optional[list[DistributionByType]]
        distribution_by_virtualization: Optional[list[DistributionByVirtualization]]
        iaas_os_support_status_distribution: Optional[SupportStatusDistribution]
        iaas_sql_support_status_distribution: Optional[SupportStatusDistribution]
        memory_gb: Optional[float]
        memory_utilization: Optional[float]
        on_premises_iaas_cost_details: Optional[CostDetails]
        on_premises_iaas_cost_for_decommissioned: Optional[CostDetails]
        on_premises_iaas_decommissioned_sustainability_details: Optional[CarbonEmissionsDetails]
        on_premises_iaas_sustainability_details: Optional[CarbonEmissionsDetails]
        on_premises_utilization_data: Optional[UtilizationData]
        os_licensing_details: Optional[list[IaasOsLicensingDetails]]
        os_service_pack_insight: Optional[ServicePackInsight]
        servers: Optional[int]
        sql_service_pack_insight: Optional[ServicePackInsight]
        storage_utilization: Optional[float]


    class azure.mgmt.migratebusinesscases.models.OnPremisesPaasLicensingCost(_Model):
        decomission_server_cost: Optional[float]
        total_cost: Optional[float]
        version: Optional[str]


    class azure.mgmt.migratebusinesscases.models.OnPremisesPaasSummary(_Model):
        cpu_utilization: Optional[float]
        memory_utilization: Optional[float]
        on_premises_paas_cost_for_decommisioned: Optional[CostDetails]
        on_premises_paas_decommissioned_sustainability_details: Optional[CarbonEmissionsDetails]
        on_premises_paas_licensing_cost: Optional[OnPremisesPaasLicensingCost]
        on_premises_paas_sustainability_details: Optional[CarbonEmissionsDetails]
        on_premises_sql_summary: Optional[OnPremisesSqlSummary]
        on_premises_web_app_summary: Optional[OnPremisesWebAppSummary]
        os_service_pack_insight: Optional[ServicePackInsight]
        os_support_status_distribution: Optional[SupportStatusDistribution]
        sql_service_pack_insight: Optional[ServicePackInsight]
        sql_support_status_distribution: Optional[SupportStatusDistribution]
        total_on_premises_paas_cost: Optional[CostDetails]
        total_servers: Optional[int]


    class azure.mgmt.migratebusinesscases.models.OnPremisesSqlSummary(_Model):
        distribution_by_sql_edition: Optional[list[DistributionByType]]
        distribution_by_sql_version: Optional[list[SqlVersionDetails]]
        sql_databases: Optional[int]
        sql_instances: Optional[int]
        sql_on_premises_utilization_data: Optional[UtilizationData]


    class azure.mgmt.migratebusinesscases.models.OnPremisesWebAppSummary(_Model):
        number_of_web_applications: Optional[int]
        number_of_web_apps_per_type: Optional[list[NameValuePair1]]
        number_of_web_servers: Optional[int]


    class azure.mgmt.migratebusinesscases.models.OtherManagementCostsSettings(_Model):
        data_protection_cost_per_server_per_year: float
        monitoring_cost_per_server_per_year: float
        patching_cost_per_server_per_year: float

        @overload
        def __init__(
                self, 
                *, 
                data_protection_cost_per_server_per_year: float, 
                monitoring_cost_per_server_per_year: float, 
                patching_cost_per_server_per_year: float
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.OverviewSummary(ProxyResource):
        id: str
        name: str
        properties: Optional[OverviewSummaryProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[OverviewSummaryProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.OverviewSummaryProperties(_Model):
        azure_arc_enabled_on_premises_cost: Optional[float]
        azure_arc_services_cost: Optional[float]
        esu_savings_for4_years: Optional[float]
        future_azure_arc_enabled_on_premises_cost: Optional[float]
        future_azure_arc_services_cost: Optional[float]
        future_azure_iaas_cost: Optional[float]
        future_azure_paas_cost: Optional[float]
        future_cost_including_azure_arc: Optional[float]
        future_esu_savings_for4_years_including_azure_arc: Optional[float]
        future_management_cost_savings_including_azure_arc: Optional[float]
        future_security_cost_savings_including_azure_arc: Optional[float]
        iaas_os_distribution: Optional[IaasOsDistribution]
        linux_ahub_savings: Optional[float]
        management_cost_savings: Optional[float]
        os_support_status_distribution: Optional[SupportStatusDistribution]
        paas_distribution: Optional[PaasDistribution]
        security_cost_savings: Optional[float]
        servers_discovered: Optional[ServersDiscovered]
        sql_ahub_savings: Optional[float]
        sql_support_status_distribution: Optional[SupportStatusDistribution]
        total_azure_avs_cost: Optional[float]
        total_azure_cost: Optional[float]
        total_azure_iaas_cost: Optional[float]
        total_azure_paas_cost: Optional[float]
        total_azure_sustainability_details: CarbonEmissionsDetails
        total_on_premises_cost: Optional[float]
        total_on_premises_sustainability_details: CarbonEmissionsDetails
        utilization_data: Optional[UtilizationData]
        windows_ahub_savings: Optional[float]
        year_on_year_estimates: Optional[YearOnYearEstimates]


    class azure.mgmt.migratebusinesscases.models.PaasDistribution(_Model):
        iis_web_servers: Optional[int]
        sql_servers: Optional[int]
        web_app_distribution: Optional[list[NameValuePair1]]


    class azure.mgmt.migratebusinesscases.models.PaasSummary(ProxyResource):
        id: str
        name: str
        properties: Optional[PaasSummaryProperties]
        system_data: SystemData
        type: str

        @overload
        def __init__(
                self, 
                *, 
                properties: Optional[PaasSummaryProperties] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.PaasSummaryProperties(_Model):
        azure: Optional[AzurePaasSummary]
        on_premises: Optional[OnPremisesPaasSummary]


    class azure.mgmt.migratebusinesscases.models.ProvisioningState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACCEPTED = "Accepted"
        CANCELED = "Canceled"
        DELETING = "Deleting"
        FAILED = "Failed"
        PROVISIONING = "Provisioning"
        SUCCEEDED = "Succeeded"
        UPDATING = "Updating"


    class azure.mgmt.migratebusinesscases.models.ProxyResource(Resource):
        id: str
        name: str
        system_data: SystemData
        type: str


    class azure.mgmt.migratebusinesscases.models.RecommendedAvsNodeTypeSummary(_Model):
        avs_node_type: Optional[str]
        failures_to_tolerate_and_raid_level: Optional[Union[str, FttAndRaidLevel]]
        number_of_nodes: Optional[int]


    class azure.mgmt.migratebusinesscases.models.RecommendedVmFamilySummary(_Model):
        azure_vm_family: Optional[str]
        number_of_machines: Optional[int]


    class azure.mgmt.migratebusinesscases.models.ReportDetails(_Model):
        report_status: Optional[Union[str, ReportStatus]]
        report_type: Optional[Union[str, ReportType]]


    class azure.mgmt.migratebusinesscases.models.ReportDownloadUrl(_Model):
        business_case_report_url: Optional[str]
        expiration_time: Optional[datetime]


    class azure.mgmt.migratebusinesscases.models.ReportStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COMPLETED = "Completed"
        FAILED = "Failed"
        IN_PROGRESS = "InProgress"
        NONE = "None"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratebusinesscases.models.ReportType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EXCEL = "Excel"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratebusinesscases.models.Resource(_Model):
        id: Optional[str]
        name: Optional[str]
        system_data: Optional[SystemData]
        type: Optional[str]


    class azure.mgmt.migratebusinesscases.models.SavingsOption(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        RI3_YEAR = "RI3Year"
        SAVINGS_PLAN3_YEAR = "SavingsPlan3Year"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratebusinesscases.models.ScopeType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AZURE_RESOURCE_GRAPH_QUERY = "AzureResourceGraphQuery"
        DATACENTER = "Datacenter"


    class azure.mgmt.migratebusinesscases.models.SecuritySettings(_Model):
        server_security_cost_per_server_per_year: float
        sql_server_security_cost_per_server_per_year: float

        @overload
        def __init__(
                self, 
                *, 
                server_security_cost_per_server_per_year: float, 
                sql_server_security_cost_per_server_per_year: float
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.ServersDiscovered(_Model):
        hyper_v: Optional[int]
        not_applicable: Optional[int]
        physical: Optional[int]
        vm_ware: Optional[int]


    class azure.mgmt.migratebusinesscases.models.ServicePackInsight(_Model):
        patched: Optional[int]
        unknown_service_pack: Optional[int]
        unpatched: Optional[int]


    class azure.mgmt.migratebusinesscases.models.Settings(_Model):
        azure_arc_settings: Optional[AzureArcSettings]
        azure_settings: AzureSettings
        on_premise_settings: Optional[OnPremiseSettings]

        @overload
        def __init__(
                self, 
                *, 
                azure_arc_settings: Optional[AzureArcSettings] = ..., 
                azure_settings: AzureSettings, 
                on_premise_settings: Optional[OnPremiseSettings] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.SqlServerLicenseType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ENTERPRISE = "Enterprise"
        STANDARD = "Standard"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratebusinesscases.models.SqlServerLicensingSettings(_Model):
        license_cost: float
        software_assurance_cost: float
        version: Union[str, SqlServerLicenseType]

        @overload
        def __init__(
                self, 
                *, 
                license_cost: float, 
                software_assurance_cost: float, 
                version: Union[str, SqlServerLicenseType]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.SqlServiceTier(_Model):
        service_tier_name: Optional[str]
        service_tier_number: Optional[float]


    class azure.mgmt.migratebusinesscases.models.SqlVersionDetails(_Model):
        number_of_instances: Optional[int]
        sql_version: Optional[str]


    class azure.mgmt.migratebusinesscases.models.StorageSettings(_Model):
        cost_per_gb_per_year: float
        maintainance_cost_percentage_to_acquisition_cost: float

        @overload
        def __init__(
                self, 
                *, 
                cost_per_gb_per_year: float, 
                maintainance_cost_percentage_to_acquisition_cost: float
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.SupportStatusDistribution(_Model):
        extended: Optional[int]
        main_stream: Optional[int]
        out_of_support: Optional[int]
        unknown_support: Optional[int]


    class azure.mgmt.migratebusinesscases.models.SupportabilityStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        EXTENDED = "Extended"
        MAINSTREAM = "Mainstream"
        OUT_OF_SUPPORT = "OutOfSupport"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratebusinesscases.models.SystemData(_Model):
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


    class azure.mgmt.migratebusinesscases.models.ThirdPartyManagementSettings(_Model):
        license_cost: float
        support_cost: float

        @overload
        def __init__(
                self, 
                *, 
                license_cost: float, 
                support_cost: float
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.UtilizationData(_Model):
        number_of_active_entities: Optional[int]
        number_of_decommision_entities: Optional[int]
        number_of_inactive_entities: Optional[int]
        number_of_unknown_entities: Optional[int]


    class azure.mgmt.migratebusinesscases.models.VirtualizationSoftwareSettings(_Model):
        v_mware_cloud_foundation_license_cost: float

        @overload
        def __init__(
                self, 
                *, 
                v_mware_cloud_foundation_license_cost: float
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.WebAppDistribution(_Model):
        number_of_web_apps: Optional[float]
        web_app_type: Optional[Union[str, WebAppTypes]]


    class azure.mgmt.migratebusinesscases.models.WebAppTargetSku(_Model):
        cost: Optional[float]
        count: Optional[int]
        sku_name: Optional[str]


    class azure.mgmt.migratebusinesscases.models.WebAppTypes(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ASPNET = "ASPNET"
        JAVA = "Java"
        UNKNOWN = "Unknown"


    class azure.mgmt.migratebusinesscases.models.WindowsServerLicensingSettings(_Model):
        license_cost: float
        licenses_per_core: int
        software_assurance_cost: float

        @overload
        def __init__(
                self, 
                *, 
                license_cost: float, 
                licenses_per_core: int, 
                software_assurance_cost: float
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.Year(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        YEAR0 = "Year0"
        YEAR1 = "Year1"
        YEAR2 = "Year2"
        YEAR3 = "Year3"


    class azure.mgmt.migratebusinesscases.models.YearOnYearCost(_Model):
        cost: Optional[float]
        year: Union[str, Year]

        @overload
        def __init__(
                self, 
                *, 
                cost: Optional[float] = ..., 
                year: Union[str, Year]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.YearOnYearEmissions(_Model):
        emissions: Optional[float]
        year: Union[str, Year]

        @overload
        def __init__(
                self, 
                *, 
                emissions: Optional[float] = ..., 
                year: Union[str, Year]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.mgmt.migratebusinesscases.models.YearOnYearEstimates(_Model):
        azure_arc_enabled_on_premises_cost: Optional[list[YearOnYearCost]]
        azure_capex_cost: Optional[list[YearOnYearCost]]
        azure_cost: Optional[list[YearOnYearCost]]
        azure_emissions_estimates: Optional[list[YearOnYearEmissions]]
        azure_opex_cost: Optional[list[YearOnYearCost]]
        future_azure_arc_enabled_on_premises_esu_cost: Optional[list[YearOnYearCost]]
        future_cost: Optional[list[YearOnYearCost]]
        future_on_premises_esu_cost: Optional[list[YearOnYearCost]]
        on_premises_capex_cost: Optional[list[YearOnYearCost]]
        on_premises_cost: Optional[list[YearOnYearCost]]
        on_premises_emissions_estimates: Optional[list[YearOnYearEmissions]]
        on_premises_opex_cost: Optional[list[YearOnYearCost]]
        payback_period: Optional[int]
        savings: Optional[list[YearOnYearCost]]


namespace azure.mgmt.migratebusinesscases.operations

    class azure.mgmt.migratebusinesscases.operations.BusinessCaseAvsSummaryOperationsOperations:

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
                business_case_name: str, 
                avs_summary_name: str, 
                **kwargs: Any
            ) -> AvsSummary: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                **kwargs: Any
            ) -> ItemPaged[AvsSummary]: ...


    class azure.mgmt.migratebusinesscases.operations.BusinessCaseIaasSummaryOperationsOperations:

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
                business_case_name: str, 
                iaas_summary_name: str, 
                **kwargs: Any
            ) -> IaasSummary: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                **kwargs: Any
            ) -> ItemPaged[IaasSummary]: ...


    class azure.mgmt.migratebusinesscases.operations.BusinessCaseOperationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def begin_compare_summary(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                body: Any, 
                **kwargs: Any
            ) -> LROPoller[CompareSummary]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                resource: BusinessCase, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[BusinessCase]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                resource: BusinessCase, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[BusinessCase]: ...

        @overload
        def begin_create(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                resource: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> LROPoller[BusinessCase]: ...

        @distributed_trace
        def begin_get_report_download_url(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                body: Any, 
                **kwargs: Any
            ) -> LROPoller[ReportDownloadUrl]: ...

        @distributed_trace
        def delete(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                **kwargs: Any
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                **kwargs: Any
            ) -> BusinessCase: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                **kwargs: Any
            ) -> ItemPaged[BusinessCase]: ...


    class azure.mgmt.migratebusinesscases.operations.BusinessCaseOverviewSummaryOperationsOperations:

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
                business_case_name: str, 
                overview_summary_name: str, 
                **kwargs: Any
            ) -> OverviewSummary: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                **kwargs: Any
            ) -> ItemPaged[OverviewSummary]: ...


    class azure.mgmt.migratebusinesscases.operations.BusinessCasePaasSummaryOperationsOperations:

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
                business_case_name: str, 
                paas_summary_name: str, 
                **kwargs: Any
            ) -> PaasSummary: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                **kwargs: Any
            ) -> ItemPaged[PaasSummary]: ...


    class azure.mgmt.migratebusinesscases.operations.EvaluatedAvsMachinesOperationsOperations:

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
                business_case_name: str, 
                evaluated_avs_machine_name: str, 
                **kwargs: Any
            ) -> EvaluatedAvsMachine: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                *, 
                continuation_token_parameter: Optional[str] = ..., 
                filter: Optional[str] = ..., 
                page_size: Optional[int] = ..., 
                total_record_count: Optional[int] = ..., 
                **kwargs: Any
            ) -> ItemPaged[EvaluatedAvsMachine]: ...


    class azure.mgmt.migratebusinesscases.operations.EvaluatedMachinesOperationsOperations:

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
                business_case_name: str, 
                evaluated_machine_name: str, 
                **kwargs: Any
            ) -> EvaluatedMachine: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                *, 
                continuation_token_parameter: Optional[str] = ..., 
                filter: Optional[str] = ..., 
                page_size: Optional[int] = ..., 
                total_record_count: Optional[int] = ..., 
                **kwargs: Any
            ) -> ItemPaged[EvaluatedMachine]: ...


    class azure.mgmt.migratebusinesscases.operations.EvaluatedSqlEntitiesOperationsOperations:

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
                business_case_name: str, 
                evaluated_sql_entity_name: str, 
                **kwargs: Any
            ) -> EvaluatedSqlEntity: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                *, 
                continuation_token_parameter: Optional[str] = ..., 
                filter: Optional[str] = ..., 
                page_size: Optional[int] = ..., 
                total_record_count: Optional[int] = ..., 
                **kwargs: Any
            ) -> ItemPaged[EvaluatedSqlEntity]: ...


    class azure.mgmt.migratebusinesscases.operations.EvaluatedWebAppsOperationsOperations:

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
                business_case_name: str, 
                evaluated_web_app_name: str, 
                **kwargs: Any
            ) -> EvaluatedWebApp: ...

        @distributed_trace
        def list_by_parent(
                self, 
                resource_group_name: str, 
                project_name: str, 
                business_case_name: str, 
                *, 
                continuation_token_parameter: Optional[str] = ..., 
                filter: Optional[str] = ..., 
                page_size: Optional[int] = ..., 
                total_record_count: Optional[int] = ..., 
                **kwargs: Any
            ) -> ItemPaged[EvaluatedWebApp]: ...


namespace azure.mgmt.migratebusinesscases.types

    class azure.mgmt.migratebusinesscases.types.AzureArcManagementSettings(TypedDict, total=False):
        key "monitoringSettings": Required[AzureArcMonitoringSettings]
        monitoringSettings: AzureArcMonitoringSettings


    class azure.mgmt.migratebusinesscases.types.AzureArcMonitoringSettings(TypedDict, total=False):
        key "alertRulesCount": Required[int]
        key "logsVolumeInGB": Required[float]
        alertRulesCount: int
        logsVolumeInGB: float


    class azure.mgmt.migratebusinesscases.types.AzureArcSettings(TypedDict, total=False):
        key "azureArcState": Required[Union[str, AzureArcState]]
        key "laborCostPercentage": float
        key "managementSettings": ForwardRef('AzureArcManagementSettings', module='types')
        azureArcState: Union[str, AzureArcState]
        laborCostPercentage: float
        managementSettings: AzureArcManagementSettings


    class azure.mgmt.migratebusinesscases.types.AzureSettings(TypedDict, total=False):
        key "avsLaborCostPercentage": float
        key "businessCaseType": Union[str, MigrationStrategy]
        key "comfortFactor": float
        key "currency": Required[Union[str, BusinessCaseCurrency]]
        key "discountPercentage": float
        key "iaasLaborCostPercentage": float
        key "infrastructureGrowthRate": float
        key "networkCostPercentage": float
        key "paasLaborCostPercentage": float
        key "performanceDataEndTime": str
        key "performanceDataStartTime": str
        key "performanceUtilizationPercentile": float
        key "savingsOption": Union[str, SavingsOption]
        key "targetLocation": Required[str]
        key "wacc": float
        key "workloadDiscoverySource": Union[str, DiscoverySource]
        avsLaborCostPercentage: float
        businessCaseType: Union[str, MigrationStrategy]
        comfortFactor: float
        currency: Union[str, BusinessCaseCurrency]
        discountPercentage: float
        iaasLaborCostPercentage: float
        infrastructureGrowthRate: float
        networkCostPercentage: float
        paasLaborCostPercentage: float
        perYearMigrationCompletionPercentage: list[NameValuePair]
        performanceDataEndTime: str
        performanceDataStartTime: str
        performanceUtilizationPercentile: float
        savingsOption: Union[str, SavingsOption]
        targetLocation: str
        wacc: float
        workloadDiscoverySource: Union[str, DiscoverySource]


    class azure.mgmt.migratebusinesscases.types.BusinessCase(ProxyResource, total=False):
        key "id": str
        key "name": str
        key "properties": ForwardRef('BusinessCaseProperties', module='types')
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        properties: BusinessCaseProperties
        systemData: SystemData
        type: str


    class azure.mgmt.migratebusinesscases.types.BusinessCaseProperties(TypedDict, total=False):
        key "businessCaseScope": ForwardRef('BusinessCaseScope', module='types')
        key "provisioningState": Union[str, ProvisioningState]
        key "settings": ForwardRef('Settings', module='types')
        key "state": Union[str, BusinessCaseState]
        businessCaseScope: BusinessCaseScope
        provisioningState: Union[str, ProvisioningState]
        reportStatusDetails: list[ReportDetails]
        settings: Settings
        state: Union[str, BusinessCaseState]


    class azure.mgmt.migratebusinesscases.types.BusinessCaseScope(TypedDict, total=False):
        key "azureResourceGraphQuery": str
        key "scopeType": Required[Union[str, ScopeType]]
        azureResourceGraphQuery: str
        scopeType: Union[str, ScopeType]


    class azure.mgmt.migratebusinesscases.types.ComputeSettings(TypedDict, total=False):
        key "computeHardwareMaintenanceCost": Required[float]
        key "cpuOversubscriptionRatio": Required[float]
        key "hyperthreadCoreToMemoryRatio": Required[float]
        key "price": Required[float]
        key "rhelLinuxServerLicensing": Required[LinuxServerLicensingSettings]
        key "sqlServerLicensing": Required[list[SqlServerLicensingSettings]]
        key "suseLinuxServerLicensing": Required[LinuxServerLicensingSettings]
        key "virtualizationSoftwareSettings": Required[VirtualizationSoftwareSettings]
        key "vmOversubscriptionRatio": Required[float]
        key "windowsServerLicensing": Required[WindowsServerLicensingSettings]
        computeHardwareMaintenanceCost: float
        cpuOversubscriptionRatio: float
        hyperthreadCoreToMemoryRatio: float
        price: float
        rhelLinuxServerLicensing: LinuxServerLicensingSettings
        sqlServerLicensing: list[SqlServerLicensingSettings]
        suseLinuxServerLicensing: LinuxServerLicensingSettings
        virtualizationSoftwareSettings: VirtualizationSoftwareSettings
        vmOversubscriptionRatio: float
        windowsServerLicensing: WindowsServerLicensingSettings


    class azure.mgmt.migratebusinesscases.types.FacilitySettings(TypedDict, total=False):
        key "facilitiesCostPerKwh": float
        key "powerUtilizationEfficiency": Required[float]
        facilitiesCostPerKwh: float
        powerUtilizationEfficiency: float


    class azure.mgmt.migratebusinesscases.types.HypervLicense(TypedDict, total=False):
        key "licenseCost": Required[float]
        key "licenseType": Required[Union[str, HyperVLicenseType]]
        licenseCost: float
        licenseType: Union[str, HyperVLicenseType]


    class azure.mgmt.migratebusinesscases.types.HypervVirtualizationManagementSettings(TypedDict, total=False):
        key "licenseAndSupportList": Required[list[HypervLicense]]
        key "numberOfPhysicalCoresPerLicense": Required[int]
        key "softwareAssuranceCost": Required[float]
        licenseAndSupportList: list[HypervLicense]
        numberOfPhysicalCoresPerLicense: int
        softwareAssuranceCost: float


    class azure.mgmt.migratebusinesscases.types.LaborSettings(TypedDict, total=False):
        key "hourlyAdminCost": Required[float]
        key "physicalServersPerAdmin": Required[int]
        key "virtualMachinesPerAdmin": Required[int]
        hourlyAdminCost: float
        physicalServersPerAdmin: int
        virtualMachinesPerAdmin: int


    class azure.mgmt.migratebusinesscases.types.LinuxServerLicensingSettings(TypedDict, total=False):
        key "licenseCost": Required[float]
        licenseCost: float


    class azure.mgmt.migratebusinesscases.types.ManagementSettings(TypedDict, total=False):
        key "hypervVirtualizationManagementSettings": Required[HypervVirtualizationManagementSettings]
        key "otherManagementCostsSettings": Required[OtherManagementCostsSettings]
        key "thirdPartyManagementSettings": Required[ThirdPartyManagementSettings]
        hypervVirtualizationManagementSettings: HypervVirtualizationManagementSettings
        otherManagementCostsSettings: OtherManagementCostsSettings
        thirdPartyManagementSettings: ThirdPartyManagementSettings


    class azure.mgmt.migratebusinesscases.types.NameValuePair(TypedDict, total=False):
        key "name": str
        key "value": float
        name: str
        value: float


    class azure.mgmt.migratebusinesscases.types.NetworkSettings(TypedDict, total=False):
        key "averageCostPerCabinet": Required[float]
        key "maintenanceCostPercentage": Required[float]
        key "physicalServersPerCabinet": Required[int]
        averageCostPerCabinet: float
        maintenanceCostPercentage: float
        physicalServersPerCabinet: int


    class azure.mgmt.migratebusinesscases.types.OnPremiseSettings(TypedDict, total=False):
        key "computeSettings": Required[ComputeSettings]
        key "facilitySettings": Required[FacilitySettings]
        key "laborSettings": Required[LaborSettings]
        key "managementSettings": ForwardRef('ManagementSettings', module='types')
        key "networkSettings": Required[NetworkSettings]
        key "securitySettings": Required[SecuritySettings]
        key "storageSettings": Required[StorageSettings]
        computeSettings: ComputeSettings
        facilitySettings: FacilitySettings
        laborSettings: LaborSettings
        managementSettings: ManagementSettings
        networkSettings: NetworkSettings
        securitySettings: SecuritySettings
        storageSettings: StorageSettings


    class azure.mgmt.migratebusinesscases.types.OtherManagementCostsSettings(TypedDict, total=False):
        key "dataProtectionCostPerServerPerYear": Required[float]
        key "monitoringCostPerServerPerYear": Required[float]
        key "patchingCostPerServerPerYear": Required[float]
        dataProtectionCostPerServerPerYear: float
        monitoringCostPerServerPerYear: float
        patchingCostPerServerPerYear: float


    class azure.mgmt.migratebusinesscases.types.ProxyResource(Resource, total=False):
        key "id": str
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        systemData: SystemData
        type: str


    class azure.mgmt.migratebusinesscases.types.ReportDetails(TypedDict, total=False):
        key "reportStatus": Union[str, ReportStatus]
        key "reportType": Union[str, ReportType]
        reportStatus: Union[str, ReportStatus]
        reportType: Union[str, ReportType]


    class azure.mgmt.migratebusinesscases.types.Resource(TypedDict, total=False):
        key "id": str
        key "name": str
        key "systemData": ForwardRef('SystemData', module='types')
        key "type": str
        id: str
        name: str
        systemData: SystemData
        type: str


    class azure.mgmt.migratebusinesscases.types.SecuritySettings(TypedDict, total=False):
        key "serverSecurityCostPerServerPerYear": Required[float]
        key "sqlServerSecurityCostPerServerPerYear": Required[float]
        serverSecurityCostPerServerPerYear: float
        sqlServerSecurityCostPerServerPerYear: float


    class azure.mgmt.migratebusinesscases.types.Settings(TypedDict, total=False):
        key "azureArcSettings": ForwardRef('AzureArcSettings', module='types')
        key "azureSettings": Required[AzureSettings]
        key "onPremiseSettings": ForwardRef('OnPremiseSettings', module='types')
        azureArcSettings: AzureArcSettings
        azureSettings: AzureSettings
        onPremiseSettings: OnPremiseSettings


    class azure.mgmt.migratebusinesscases.types.SqlServerLicensingSettings(TypedDict, total=False):
        key "licenseCost": Required[float]
        key "softwareAssuranceCost": Required[float]
        key "version": Required[Union[str, SqlServerLicenseType]]
        licenseCost: float
        softwareAssuranceCost: float
        version: Union[str, SqlServerLicenseType]


    class azure.mgmt.migratebusinesscases.types.StorageSettings(TypedDict, total=False):
        key "costPerGbPerYear": Required[float]
        key "maintainanceCostPercentageToAcquisitionCost": Required[float]
        costPerGbPerYear: float
        maintainanceCostPercentageToAcquisitionCost: float


    class azure.mgmt.migratebusinesscases.types.SystemData(TypedDict, total=False):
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


    class azure.mgmt.migratebusinesscases.types.ThirdPartyManagementSettings(TypedDict, total=False):
        key "licenseCost": Required[float]
        key "supportCost": Required[float]
        licenseCost: float
        supportCost: float


    class azure.mgmt.migratebusinesscases.types.VirtualizationSoftwareSettings(TypedDict, total=False):
        key "vMwareCloudFoundationLicenseCost": Required[float]
        vMwareCloudFoundationLicenseCost: float


    class azure.mgmt.migratebusinesscases.types.WindowsServerLicensingSettings(TypedDict, total=False):
        key "licenseCost": Required[float]
        key "licensesPerCore": Required[int]
        key "softwareAssuranceCost": Required[float]
        licenseCost: float
        licensesPerCore: int
        softwareAssuranceCost: float


```