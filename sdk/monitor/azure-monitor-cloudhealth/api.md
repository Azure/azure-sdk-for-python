```py
namespace azure.monitor.cloudhealth

    class azure.monitor.cloudhealth.DataPlaneClient(_GeneratedDataPlaneClient): implements ContextManager 
        data_annotations: DataAnnotationsOperations
        entity: EntityOperations
        entity_health_analysis: EntityHealthAnalysisOperations
        entity_health_state_history: EntityHealthStateHistoryOperations
        entity_transition_history: EntityTransitionHistoryOperations
        health_report_ingestion: HealthReportIngestionOperations
        model: ModelOperations
        signal_history: SignalHistoryOperations

        def __init__(
                self, 
                endpoint: str, 
                credential: TokenCredential, 
                *, 
                api_version: str = ..., 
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


namespace azure.monitor.cloudhealth.aio

    class azure.monitor.cloudhealth.aio.DataPlaneClient(_GeneratedDataPlaneClient): implements AsyncContextManager 
        data_annotations: DataAnnotationsOperations
        entity: EntityOperations
        entity_health_analysis: EntityHealthAnalysisOperations
        entity_health_state_history: EntityHealthStateHistoryOperations
        entity_transition_history: EntityTransitionHistoryOperations
        health_report_ingestion: HealthReportIngestionOperations
        model: ModelOperations
        signal_history: SignalHistoryOperations

        def __init__(
                self, 
                endpoint: str, 
                credential: AsyncTokenCredential, 
                *, 
                api_version: str = ..., 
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


namespace azure.monitor.cloudhealth.aio.operations

    class azure.monitor.cloudhealth.aio.operations.DataAnnotationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list(
                self, 
                entity_name: str, 
                *, 
                end_at: Optional[datetime] = ..., 
                max_page_size: Optional[int] = ..., 
                next_marker: Optional[str] = ..., 
                start_at: Optional[datetime] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[DataAnnotation]: ...


    class azure.monitor.cloudhealth.aio.operations.EntityHealthAnalysisOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get_health_analysis(
                self, 
                entity_name: str, 
                *, 
                end_at: Optional[datetime] = ..., 
                lookbacks: List[str], 
                timestamp: Optional[datetime] = ..., 
                **kwargs: Any
            ) -> EntityHealthAnalysisQueryResult: ...


    class azure.monitor.cloudhealth.aio.operations.EntityHealthStateHistoryOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list(
                self, 
                entity_name: str, 
                *, 
                end_at: Optional[datetime] = ..., 
                max_page_size: Optional[int] = ..., 
                next_marker: Optional[str] = ..., 
                start_at: Optional[datetime] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[EntityHealthStatePeriod]: ...


    class azure.monitor.cloudhealth.aio.operations.EntityOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def get(
                self, 
                entity_name: str, 
                *, 
                timestamp: Optional[datetime] = ..., 
                **kwargs: Any
            ) -> EntityDiagnosticSnapshot: ...

        @distributed_trace
        def list_diagnosis(
                self, 
                entity_name: str, 
                *, 
                max_depth: Optional[int] = ..., 
                next_marker: Optional[str] = ..., 
                timestamp: Optional[datetime] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[EntityDiagnosisFragment]: ...


    class azure.monitor.cloudhealth.aio.operations.EntityTransitionHistoryOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list(
                self, 
                entity_name: str, 
                *, 
                end_at: Optional[datetime] = ..., 
                max_page_size: Optional[int] = ..., 
                next_marker: Optional[str] = ..., 
                start_at: Optional[datetime] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[HealthStateTransition]: ...


    class azure.monitor.cloudhealth.aio.operations.HealthReportIngestionOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        async def ingest_health_report(
                self, 
                entity_name: str, 
                body: HealthReportPayload, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> IngestHealthReportResult: ...

        @overload
        async def ingest_health_report(
                self, 
                entity_name: str, 
                body: HealthReportPayload, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> IngestHealthReportResult: ...

        @overload
        async def ingest_health_report(
                self, 
                entity_name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> IngestHealthReportResult: ...


    class azure.monitor.cloudhealth.aio.operations.ModelOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace_async
        async def status(self, **kwargs: Any) -> QueryEchoResult: ...


    class azure.monitor.cloudhealth.aio.operations.SignalHistoryOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list(
                self, 
                entity_name: str, 
                signal_name: str, 
                *, 
                end_at: Optional[datetime] = ..., 
                max_page_size: Optional[int] = ..., 
                next_marker: Optional[str] = ..., 
                start_at: Optional[datetime] = ..., 
                **kwargs: Any
            ) -> AsyncItemPaged[SignalHistoryDataPoint]: ...


namespace azure.monitor.cloudhealth.models

    class azure.monitor.cloudhealth.models.AggregationType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BEST_OF = "BestOf"
        MAX_NOT_HEALTHY = "MaxNotHealthy"
        MIN_HEALTHY = "MinHealthy"
        WORST_OF = "WorstOf"


    class azure.monitor.cloudhealth.models.AggregationUnit(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ABSOLUTE = "Absolute"
        PERCENTAGE = "Percentage"


    class azure.monitor.cloudhealth.models.DataAnnotation(_Model):
        annotation_details: Optional[dict[str, str]]
        annotation_id: str
        created_at: datetime
        description: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                annotation_details: Optional[dict[str, str]] = ..., 
                annotation_id: str, 
                created_at: datetime, 
                description: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityDiagnosisAggregationBound(_Model):
        inclusive: bool
        value: float

        @overload
        def __init__(
                self, 
                *, 
                inclusive: bool, 
                value: float
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityDiagnosisAggregationCalculation(_Model):
        classification_band: Optional[EntityDiagnosisAggregationClassificationBand]
        metric: Union[str, EntityDiagnosisAggregationMetric]
        unit: Optional[Union[str, AggregationUnit]]
        value: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                classification_band: Optional[EntityDiagnosisAggregationClassificationBand] = ..., 
                metric: Union[str, EntityDiagnosisAggregationMetric], 
                unit: Optional[Union[str, AggregationUnit]] = ..., 
                value: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityDiagnosisAggregationClassificationBand(_Model):
        lower_bound: Optional[EntityDiagnosisAggregationBound]
        upper_bound: Optional[EntityDiagnosisAggregationBound]

        @overload
        def __init__(
                self, 
                *, 
                lower_bound: Optional[EntityDiagnosisAggregationBound] = ..., 
                upper_bound: Optional[EntityDiagnosisAggregationBound] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityDiagnosisAggregationEvidence(_Model):
        calculation: Optional[EntityDiagnosisAggregationCalculation]
        effective_aggregation: EntityDiagnosticEffectiveAggregation
        health_state: Union[str, HealthState]
        input_counts: EntityDiagnosisAggregationInputCounts

        @overload
        def __init__(
                self, 
                *, 
                calculation: Optional[EntityDiagnosisAggregationCalculation] = ..., 
                effective_aggregation: EntityDiagnosticEffectiveAggregation, 
                health_state: Union[str, HealthState], 
                input_counts: EntityDiagnosisAggregationInputCounts
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityDiagnosisAggregationInputCounts(_Model):
        degraded: int
        evaluated: int
        healthy: int
        total: int
        unhealthy: int
        unknown: int

        @overload
        def __init__(
                self, 
                *, 
                degraded: int, 
                evaluated: int, 
                healthy: int, 
                total: int, 
                unhealthy: int, 
                unknown: int
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityDiagnosisAggregationMetric(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        BEST_INPUT_HEALTH_STATE = "BestInputHealthState"
        HEALTHY_INPUTS = "HealthyInputs"
        NOT_HEALTHY_INPUTS = "NotHealthyInputs"
        WORST_INPUT_HEALTH_STATE = "WorstInputHealthState"


    class azure.monitor.cloudhealth.models.EntityDiagnosisDependencyBoundary(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CYCLE = "Cycle"
        DEFERRED = "Deferred"
        HEALTH_UNKNOWN = "HealthUnknown"
        MAX_DEPTH = "MaxDepth"
        SHARED = "Shared"
        UNAVAILABLE = "Unavailable"


    class azure.monitor.cloudhealth.models.EntityDiagnosisDependencyEvidence(_Model):
        azure_resource_id: Optional[str]
        boundary: Optional[Union[str, EntityDiagnosisDependencyBoundary]]
        contributed_health_state: Union[str, HealthState]
        entity_name: str

        @overload
        def __init__(
                self, 
                *, 
                azure_resource_id: Optional[str] = ..., 
                boundary: Optional[Union[str, EntityDiagnosisDependencyBoundary]] = ..., 
                contributed_health_state: Union[str, HealthState], 
                entity_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityDiagnosisDeterminingInputCategory(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DEPENDENCY = "Dependency"
        SIGNAL = "Signal"
        SIGNAL_GROUP = "SignalGroup"


    class azure.monitor.cloudhealth.models.EntityDiagnosisEntityEvidence(_Model):
        dependencies: list[EntityDiagnosisDependencyEvidence]
        dependency_aggregation: Optional[EntityDiagnosisAggregationEvidence]
        determining_input_categories: list[Union[str, EntityDiagnosisDeterminingInputCategory]]
        health_state: Union[str, HealthState]
        last_health_transition_at: Optional[datetime]
        outcome: Union[str, EntityDiagnosisOutcome]
        signal_group_aggregations: list[EntityDiagnosisSignalGroupAggregationEvidence]
        signals: list[EntityDiagnosisSignalEvidence]

        @overload
        def __init__(
                self, 
                *, 
                dependencies: list[EntityDiagnosisDependencyEvidence], 
                dependency_aggregation: Optional[EntityDiagnosisAggregationEvidence] = ..., 
                determining_input_categories: list[Union[str, EntityDiagnosisDeterminingInputCategory]], 
                health_state: Union[str, HealthState], 
                last_health_transition_at: Optional[datetime] = ..., 
                outcome: Union[str, EntityDiagnosisOutcome], 
                signal_group_aggregations: list[EntityDiagnosisSignalGroupAggregationEvidence], 
                signals: list[EntityDiagnosisSignalEvidence]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityDiagnosisFragment(_Model):
        azure_resource_id: Optional[str]
        contributed_health_state: Optional[Union[str, HealthState]]
        entity_name: str
        evidence: EntityDiagnosisEntityEvidence
        non_contributing_dependency_names: list[str]
        parent_entity_name: Optional[str]
        tags: Optional[dict[str, str]]

        @overload
        def __init__(
                self, 
                *, 
                azure_resource_id: Optional[str] = ..., 
                contributed_health_state: Optional[Union[str, HealthState]] = ..., 
                entity_name: str, 
                evidence: EntityDiagnosisEntityEvidence, 
                non_contributing_dependency_names: list[str], 
                parent_entity_name: Optional[str] = ..., 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityDiagnosisOutcome(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AGGREGATION_ONLY = "AggregationOnly"
        CONTRIBUTING_INPUTS_AND_AGGREGATION = "ContributingInputsAndAggregation"
        EVALUATION_PENDING = "EvaluationPending"
        HEALTH_UNKNOWN = "HealthUnknown"
        NO_ACTIVE_DEGRADATION = "NoActiveDegradation"


    class azure.monitor.cloudhealth.models.EntityDiagnosisSignalEvidence(_Model):
        health_state: Union[str, HealthState]
        history: Optional[EntityDiagnosisSignalHistory]
        kind: Union[str, EntityDiagnosisSignalKind]
        signal_name: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                health_state: Union[str, HealthState], 
                history: Optional[EntityDiagnosisSignalHistory] = ..., 
                kind: Union[str, EntityDiagnosisSignalKind], 
                signal_name: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityDiagnosisSignalGroupAggregationEvidence(_Model):
        aggregation: EntityDiagnosisAggregationEvidence
        name: str

        @overload
        def __init__(
                self, 
                *, 
                aggregation: EntityDiagnosisAggregationEvidence, 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityDiagnosisSignalHistory(_Model):
        status: Union[str, EntityDiagnosisSignalHistoryStatus]
        truncated: bool
        value: list[EntityDiagnosisSignalHistoryPoint]

        @overload
        def __init__(
                self, 
                *, 
                status: Union[str, EntityDiagnosisSignalHistoryStatus], 
                truncated: bool, 
                value: list[EntityDiagnosisSignalHistoryPoint]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityDiagnosisSignalHistoryPoint(_Model):
        health_state: Union[str, HealthState]
        occurred_at: datetime
        value: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                health_state: Union[str, HealthState], 
                occurred_at: datetime, 
                value: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityDiagnosisSignalHistoryStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        AVAILABLE = "Available"
        BUDGET_LIMITED = "BudgetLimited"
        UNAVAILABLE = "Unavailable"


    class azure.monitor.cloudhealth.models.EntityDiagnosisSignalKind(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        NESTED_HEALTH_MODEL = "NestedHealthModel"
        SIGNAL = "Signal"
        UNRESOLVED_SIGNAL = "UnresolvedSignal"


    class azure.monitor.cloudhealth.models.EntityDiagnosticAggregationConfiguration(_Model):
        aggregation_type: Union[str, AggregationType]
        degraded_threshold: Optional[float]
        ignore_unknown: bool
        unhealthy_threshold: Optional[float]
        unit: Optional[Union[str, AggregationUnit]]

        @overload
        def __init__(
                self, 
                *, 
                aggregation_type: Union[str, AggregationType], 
                degraded_threshold: Optional[float] = ..., 
                ignore_unknown: bool, 
                unhealthy_threshold: Optional[float] = ..., 
                unit: Optional[Union[str, AggregationUnit]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityDiagnosticAggregationResolution(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CONFIGURED = "Configured"
        FALLBACK = "Fallback"
        IMPLICIT_DEFAULT = "ImplicitDefault"


    class azure.monitor.cloudhealth.models.EntityDiagnosticDefaultError(_Model):
        error: ODataV4Format

        @overload
        def __init__(
                self, 
                *, 
                error: ODataV4Format
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityDiagnosticEffectiveAggregation(_Model):
        configuration: EntityDiagnosticAggregationConfiguration
        resolution: Union[str, EntityDiagnosticAggregationResolution]

        @overload
        def __init__(
                self, 
                *, 
                configuration: EntityDiagnosticAggregationConfiguration, 
                resolution: Union[str, EntityDiagnosticAggregationResolution]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityDiagnosticHealthInput(_Model):
        effective_health_state: Union[str, HealthState]
        name: str

        @overload
        def __init__(
                self, 
                *, 
                effective_health_state: Union[str, HealthState], 
                name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityDiagnosticSignalAggregationGroup(_Model):
        aggregated_health_state: Union[str, HealthState]
        effective_aggregation: EntityDiagnosticEffectiveAggregation
        members: list[str]
        name: str
        unresolved_members: list[str]

        @overload
        def __init__(
                self, 
                *, 
                aggregated_health_state: Union[str, HealthState], 
                effective_aggregation: EntityDiagnosticEffectiveAggregation, 
                members: list[str], 
                name: str, 
                unresolved_members: list[str]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityDiagnosticSnapshot(_Model):
        dependency_inputs: list[EntityDiagnosticHealthInput]
        effective_dependency_aggregation: EntityDiagnosticEffectiveAggregation
        entity_name: str
        health_state: Union[str, HealthState]
        impact: Union[str, EntityImpact]
        last_health_transition_at: Optional[datetime]
        last_health_transition_reason: Optional[Union[str, EntityTransitionReason]]
        signal_aggregation_groups: list[EntityDiagnosticSignalAggregationGroup]
        signal_inputs: list[EntityDiagnosticHealthInput]
        tags: Optional[dict[str, str]]

        @overload
        def __init__(
                self, 
                *, 
                dependency_inputs: list[EntityDiagnosticHealthInput], 
                effective_dependency_aggregation: EntityDiagnosticEffectiveAggregation, 
                health_state: Union[str, HealthState], 
                impact: Union[str, EntityImpact], 
                last_health_transition_at: Optional[datetime] = ..., 
                last_health_transition_reason: Optional[Union[str, EntityTransitionReason]] = ..., 
                signal_aggregation_groups: list[EntityDiagnosticSignalAggregationGroup], 
                signal_inputs: list[EntityDiagnosticHealthInput], 
                tags: Optional[dict[str, str]] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityHealthAnalysisQueryResult(_Model):
        value: list[EntityHealthAnalysisResult]

        @overload
        def __init__(
                self, 
                *, 
                value: list[EntityHealthAnalysisResult]
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityHealthAnalysisResult(_Model):
        end_at: datetime
        lookback: timedelta
        objective: EntityHealthObjectiveAnalysis
        start_at: datetime
        state_durations: EntityHealthStateDurations

        @overload
        def __init__(
                self, 
                *, 
                end_at: datetime, 
                lookback: timedelta, 
                objective: EntityHealthObjectiveAnalysis, 
                start_at: datetime, 
                state_durations: EntityHealthStateDurations
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityHealthObjectiveAnalysis(_Model):
        actual_non_healthy_duration: timedelta
        actual_non_healthy_percent: Optional[float]
        allowed_non_healthy_duration: Optional[timedelta]
        allowed_non_healthy_percent: Optional[float]
        evaluation_status: Union[str, EntityHealthObjectiveEvaluationStatus]
        exceeded_non_healthy_duration: Optional[timedelta]
        exceeded_non_healthy_percent: Optional[float]
        health_objective: Optional[float]
        is_met: Optional[bool]
        timestamp: datetime

        @overload
        def __init__(
                self, 
                *, 
                actual_non_healthy_duration: timedelta, 
                actual_non_healthy_percent: Optional[float] = ..., 
                allowed_non_healthy_duration: Optional[timedelta] = ..., 
                allowed_non_healthy_percent: Optional[float] = ..., 
                evaluation_status: Union[str, EntityHealthObjectiveEvaluationStatus], 
                exceeded_non_healthy_duration: Optional[timedelta] = ..., 
                exceeded_non_healthy_percent: Optional[float] = ..., 
                health_objective: Optional[float] = ..., 
                is_met: Optional[bool] = ..., 
                timestamp: datetime
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityHealthObjectiveEvaluationStatus(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        COMPLETE = "Complete"
        INSUFFICIENT_COVERAGE = "InsufficientCoverage"
        NOT_CONFIGURED = "NotConfigured"


    class azure.monitor.cloudhealth.models.EntityHealthStateDurations(_Model):
        degraded: timedelta
        healthy: timedelta
        unhealthy: timedelta
        unknown: timedelta

        @overload
        def __init__(
                self, 
                *, 
                degraded: timedelta, 
                healthy: timedelta, 
                unhealthy: timedelta, 
                unknown: timedelta
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityHealthStatePeriod(_Model):
        end_at: Optional[datetime]
        health_state: Union[str, HealthState]
        start_at: Optional[datetime]

        @overload
        def __init__(
                self, 
                *, 
                end_at: Optional[datetime] = ..., 
                health_state: Union[str, HealthState], 
                start_at: Optional[datetime] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.EntityImpact(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        LIMITED = "Limited"
        STANDARD = "Standard"
        SUPPRESSED = "Suppressed"


    class azure.monitor.cloudhealth.models.EntityTransitionReason(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        CHILD_ENTITY_DELETION = "ChildEntityDeletion"
        CHILD_ENTITY_TRANSITION = "ChildEntityTransition"
        DEPENDENCY_CONFIG_CHANGED = "DependencyConfigChanged"
        SIGNAL_AGGREGATION_CONFIG_CHANGED = "SignalAggregationConfigChanged"
        SIGNAL_DELETION = "SignalDeletion"
        SIGNAL_EXPIRATION = "SignalExpiration"
        SIGNAL_TRANSITION = "SignalTransition"


    class azure.monitor.cloudhealth.models.HealthReportEvaluationRule(_Model):
        degraded_rule: Optional[ThresholdRule]
        unhealthy_rule: ThresholdRule

        @overload
        def __init__(
                self, 
                *, 
                degraded_rule: Optional[ThresholdRule] = ..., 
                unhealthy_rule: ThresholdRule
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.HealthReportPayload(_Model):
        additional_context: Optional[str]
        display_name: Optional[str]
        evaluation_rules: Optional[HealthReportEvaluationRule]
        expires_in_minutes: Optional[int]
        health_state: Union[str, HealthState]
        signal_name: str
        value: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                additional_context: Optional[str] = ..., 
                display_name: Optional[str] = ..., 
                evaluation_rules: Optional[HealthReportEvaluationRule] = ..., 
                expires_in_minutes: Optional[int] = ..., 
                health_state: Union[str, HealthState], 
                signal_name: str, 
                value: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.HealthState(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DEGRADED = "Degraded"
        HEALTHY = "Healthy"
        UNHEALTHY = "Unhealthy"
        UNKNOWN = "Unknown"


    class azure.monitor.cloudhealth.models.HealthStateTransition(_Model):
        new_state: Union[str, HealthState]
        occurred_at: datetime
        previous_state: Union[str, HealthState]
        reason: Optional[str]

        @overload
        def __init__(
                self, 
                *, 
                new_state: Union[str, HealthState], 
                occurred_at: datetime, 
                previous_state: Union[str, HealthState], 
                reason: Optional[str] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.IngestHealthReportResult(_Model):
        accepted: bool

        @overload
        def __init__(
                self, 
                *, 
                accepted: bool
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.PayloadTooLargeError(_Model):
        error: ODataV4Format

        @overload
        def __init__(
                self, 
                *, 
                error: ODataV4Format
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.QueryEchoResult(_Model):
        health_model_exists: bool
        health_model_state: Optional[Union[str, HealthState]]
        root_entity_name: str

        @overload
        def __init__(
                self, 
                *, 
                health_model_exists: bool, 
                health_model_state: Optional[Union[str, HealthState]] = ..., 
                root_entity_name: str
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.RepeatabilityResult(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        ACCEPTED = "accepted"
        REJECTED = "rejected"


    class azure.monitor.cloudhealth.models.ServiceUnavailableError(_Model):
        error: ODataV4Format

        @overload
        def __init__(
                self, 
                *, 
                error: ODataV4Format
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.SignalHistoryDataPoint(_Model):
        additional_context: Optional[str]
        health_state: Union[str, HealthState]
        occurred_at: datetime
        value: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                additional_context: Optional[str] = ..., 
                health_state: Union[str, HealthState], 
                occurred_at: datetime, 
                value: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.SignalOperator(str, Enum, metaclass=CaseInsensitiveEnumMeta):
        DYNAMIC = "Dynamic"
        EQUAL = "Equal"
        GREATER_THAN = "GreaterThan"
        GREATER_THAN_OR_EQUAL = "GreaterThanOrEqual"
        LESS_THAN = "LessThan"
        LESS_THAN_OR_EQUAL = "LessThanOrEqual"
        NOT_EQUAL = "NotEqual"


    class azure.monitor.cloudhealth.models.ThresholdRule(_Model):
        operator: Union[str, SignalOperator]
        threshold: Optional[float]

        @overload
        def __init__(
                self, 
                *, 
                operator: Union[str, SignalOperator], 
                threshold: Optional[float] = ...
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.TooManyRequestsError(_Model):
        error: ODataV4Format

        @overload
        def __init__(
                self, 
                *, 
                error: ODataV4Format
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


    class azure.monitor.cloudhealth.models.UnsupportedMediaTypeError(_Model):
        error: ODataV4Format

        @overload
        def __init__(
                self, 
                *, 
                error: ODataV4Format
            ) -> None: ...

        @overload
        def __init__(self, mapping: Mapping[str, Any]) -> None: ...


namespace azure.monitor.cloudhealth.operations

    class azure.monitor.cloudhealth.operations.DataAnnotationsOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list(
                self, 
                entity_name: str, 
                *, 
                end_at: Optional[datetime] = ..., 
                max_page_size: Optional[int] = ..., 
                next_marker: Optional[str] = ..., 
                start_at: Optional[datetime] = ..., 
                **kwargs: Any
            ) -> ItemPaged[DataAnnotation]: ...


    class azure.monitor.cloudhealth.operations.EntityHealthAnalysisOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get_health_analysis(
                self, 
                entity_name: str, 
                *, 
                end_at: Optional[datetime] = ..., 
                lookbacks: List[str], 
                timestamp: Optional[datetime] = ..., 
                **kwargs: Any
            ) -> EntityHealthAnalysisQueryResult: ...


    class azure.monitor.cloudhealth.operations.EntityHealthStateHistoryOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list(
                self, 
                entity_name: str, 
                *, 
                end_at: Optional[datetime] = ..., 
                max_page_size: Optional[int] = ..., 
                next_marker: Optional[str] = ..., 
                start_at: Optional[datetime] = ..., 
                **kwargs: Any
            ) -> ItemPaged[EntityHealthStatePeriod]: ...


    class azure.monitor.cloudhealth.operations.EntityOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def get(
                self, 
                entity_name: str, 
                *, 
                timestamp: Optional[datetime] = ..., 
                **kwargs: Any
            ) -> EntityDiagnosticSnapshot: ...

        @distributed_trace
        def list_diagnosis(
                self, 
                entity_name: str, 
                *, 
                max_depth: Optional[int] = ..., 
                next_marker: Optional[str] = ..., 
                timestamp: Optional[datetime] = ..., 
                **kwargs: Any
            ) -> ItemPaged[EntityDiagnosisFragment]: ...


    class azure.monitor.cloudhealth.operations.EntityTransitionHistoryOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list(
                self, 
                entity_name: str, 
                *, 
                end_at: Optional[datetime] = ..., 
                max_page_size: Optional[int] = ..., 
                next_marker: Optional[str] = ..., 
                start_at: Optional[datetime] = ..., 
                **kwargs: Any
            ) -> ItemPaged[HealthStateTransition]: ...


    class azure.monitor.cloudhealth.operations.HealthReportIngestionOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @overload
        def ingest_health_report(
                self, 
                entity_name: str, 
                body: HealthReportPayload, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> IngestHealthReportResult: ...

        @overload
        def ingest_health_report(
                self, 
                entity_name: str, 
                body: HealthReportPayload, 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> IngestHealthReportResult: ...

        @overload
        def ingest_health_report(
                self, 
                entity_name: str, 
                body: IO[bytes], 
                *, 
                content_type: str = "application/json", 
                **kwargs: Any
            ) -> IngestHealthReportResult: ...


    class azure.monitor.cloudhealth.operations.ModelOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def status(self, **kwargs: Any) -> QueryEchoResult: ...


    class azure.monitor.cloudhealth.operations.SignalHistoryOperations:

        def __init__(
                self, 
                *args, 
                **kwargs
            ) -> None: ...

        @distributed_trace
        def list(
                self, 
                entity_name: str, 
                signal_name: str, 
                *, 
                end_at: Optional[datetime] = ..., 
                max_page_size: Optional[int] = ..., 
                next_marker: Optional[str] = ..., 
                start_at: Optional[datetime] = ..., 
                **kwargs: Any
            ) -> ItemPaged[SignalHistoryDataPoint]: ...


namespace azure.monitor.cloudhealth.types

    class azure.monitor.cloudhealth.types.HealthReportEvaluationRule(TypedDict, total=False):
        key "degradedRule": ForwardRef('ThresholdRule', module='types')
        key "unhealthyRule": Required[ThresholdRule]
        degradedRule: ThresholdRule
        unhealthyRule: ThresholdRule


    class azure.monitor.cloudhealth.types.HealthReportPayload(TypedDict, total=False):
        key "additionalContext": str
        key "displayName": str
        key "evaluationRules": ForwardRef('HealthReportEvaluationRule', module='types')
        key "expiresInMinutes": int
        key "healthState": Required[Union[str, HealthState]]
        key "signalName": Required[str]
        key "value": float
        additionalContext: str
        displayName: str
        evaluationRules: HealthReportEvaluationRule
        expiresInMinutes: int
        healthState: Union[str, HealthState]
        signalName: str
        value: float


    class azure.monitor.cloudhealth.types.ThresholdRule(TypedDict, total=False):
        key "operator": Required[Union[str, SignalOperator]]
        key "threshold": float
        operator: Union[str, SignalOperator]
        threshold: float


```